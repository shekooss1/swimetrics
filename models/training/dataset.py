"""
FinSwim Dataset
---------------
PyTorch Dataset for FINSWIM-20 pose training.

Features
  * Loads images + CVAT-exported COCO-format keypoint annotations.
  * Returns (image_tensor, keypoints_tensor, visibility_tensor, bbox_tensor).
  * Configurable augmentations that correctly warp keypoint coordinates
    (affine, flip with L/R swap, crop, underwater color/blur jitter).
  * Tolerates missing monofin keypoints (17-19) in early annotations by masking
    them out (visibility 0) instead of erroring.
  * Venue-aware train/val split — every image from one venue lands in a single
    split, so the validation set never leaks footage from a training venue.
  * Computes + caches per-dataset mean/std for normalisation.

torch is imported lazily and guarded so the module imports cleanly without it.
"""

from __future__ import annotations

import json
import logging
import random
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from ..keypoints import NUM_KEYPOINTS, KP, CUSTOM_KEYPOINTS, VIS_NOT_LABELED, VIS_VISIBLE
from .config import TrainingConfig, AugmentationConfig

logger = logging.getLogger(__name__)

try:
    import torch
    from torch.utils.data import Dataset
    _TORCH = True
except ImportError:  # pragma: no cover - environment dependent
    torch = None  # type: ignore

    class Dataset:  # minimal stand-in so the class body still defines
        pass

    _TORCH = False
    logger.warning(
        "torch not installed — FinSwimDataset is import-safe but non-functional. "
        "Install with: pip install torch torchvision"
    )


# ---------------------------------------------------------------------------
# Left/right keypoint pairs — swapped when an image is horizontally flipped.
# ---------------------------------------------------------------------------

FLIP_PAIRS: List[Tuple[int, int]] = [
    (KP.LEFT_EYE,      KP.RIGHT_EYE),
    (KP.LEFT_EAR,      KP.RIGHT_EAR),
    (KP.LEFT_SHOULDER, KP.RIGHT_SHOULDER),
    (KP.LEFT_ELBOW,    KP.RIGHT_ELBOW),
    (KP.LEFT_WRIST,    KP.RIGHT_WRIST),
    (KP.LEFT_HIP,      KP.RIGHT_HIP),
    (KP.LEFT_KNEE,     KP.RIGHT_KNEE),
    (KP.LEFT_ANKLE,    KP.RIGHT_ANKLE),
    (KP.MONOFIN_LEFT,  KP.MONOFIN_RIGHT),
    # MONOFIN_CENTER and NOSE are on the midline — unchanged by flip.
]

# Default normalisation if no cached stats yet (ImageNet, 0-1 scale).
DEFAULT_MEAN = [0.485, 0.456, 0.406]
DEFAULT_STD  = [0.229, 0.224, 0.225]

PIXEL_MAX = 255.0


# ---------------------------------------------------------------------------
# Sample container
# ---------------------------------------------------------------------------

@dataclass
class Sample:
    """One annotation record parsed from the COCO JSON."""
    image_path: str
    keypoints: np.ndarray   # (20, 2) pixel coords; zeros where unlabeled
    visibility: np.ndarray  # (20,) COCO vis flags 0/1/2
    bbox_xyxy: np.ndarray   # (4,)
    venue: str
    image_id: int


# ---------------------------------------------------------------------------
# Dataset statistics helper
# ---------------------------------------------------------------------------

@dataclass
class DatasetStats:
    mean: List[float]
    std: List[float]
    num_images: int

    def to_json(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(self.__dict__, indent=2))

    @classmethod
    def from_json(cls, path: str) -> "DatasetStats":
        data = json.loads(Path(path).read_text())
        return cls(**data)


def compute_dataset_stats(
    samples: List[Sample],
    cache_path: Optional[str] = None,
    sample_limit: int = 500,
) -> DatasetStats:
    """
    Compute per-channel mean/std over (a subset of) the dataset, normalised to
    [0, 1]. Cached to JSON so it only runs once per dataset.
    """
    if cache_path and Path(cache_path).exists():
        logger.info("Loading cached dataset stats from %s", cache_path)
        return DatasetStats.from_json(cache_path)

    subset = samples if len(samples) <= sample_limit else random.sample(samples, sample_limit)
    # Online accumulation to avoid loading every image into memory at once.
    psum = np.zeros(3, dtype=np.float64)
    psum_sq = np.zeros(3, dtype=np.float64)
    npix = 0
    for s in subset:
        img = cv2.imread(s.image_path)
        if img is None:
            continue
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB).astype(np.float64) / PIXEL_MAX
        flat = rgb.reshape(-1, 3)
        psum += flat.sum(axis=0)
        psum_sq += (flat ** 2).sum(axis=0)
        npix += flat.shape[0]

    if npix == 0:
        logger.warning("No readable images for stats — using ImageNet defaults.")
        stats = DatasetStats(DEFAULT_MEAN, DEFAULT_STD, 0)
    else:
        mean = psum / npix
        var = np.maximum(psum_sq / npix - mean ** 2, 1e-8)
        stats = DatasetStats(mean.tolist(), np.sqrt(var).tolist(), len(subset))

    if cache_path:
        stats.to_json(cache_path)
    return stats


# ---------------------------------------------------------------------------
# COCO parsing + venue-aware split
# ---------------------------------------------------------------------------

def _venue_of(file_name: str, fallback: str) -> str:
    """
    Derive a venue id from the image path. Convention: the first path component
    (or filename prefix before '__') names the venue, e.g.
    "cairo_pool/clip12/frame_004.jpg" → "cairo_pool". Falls back to the parent
    directory name when no convention matches.
    """
    p = Path(file_name)
    if "__" in p.name:
        return p.name.split("__", 1)[0]
    parts = p.parts
    if len(parts) >= 2:
        return parts[0]
    return fallback


def parse_coco_keypoints(coco_json: str, images_root: str) -> List[Sample]:
    """Parse a CVAT-exported COCO keypoints JSON into Sample records."""
    data = json.loads(Path(coco_json).read_text())
    images = {img["id"]: img for img in data["images"]}
    samples: List[Sample] = []

    for ann in data.get("annotations", []):
        if "keypoints" not in ann:
            continue
        img_meta = images.get(ann["image_id"])
        if img_meta is None:
            continue

        raw = np.array(ann["keypoints"], dtype=np.float32)
        n_provided = raw.size // 3
        kxy = np.zeros((NUM_KEYPOINTS, 2), dtype=np.float32)
        vis = np.zeros((NUM_KEYPOINTS,), dtype=np.int64)

        # Copy whatever the annotation provides; remaining (e.g. monofin) stay 0.
        triplets = raw.reshape(n_provided, 3)
        for i in range(min(n_provided, NUM_KEYPOINTS)):
            kxy[i] = triplets[i, :2]
            vis[i] = int(triplets[i, 2])

        # Custom monofin keypoints absent in early annotations → masked out.
        for c in CUSTOM_KEYPOINTS:
            if int(c) >= n_provided:
                vis[int(c)] = VIS_NOT_LABELED

        # bbox: COCO stores [x, y, w, h]; convert to xyxy.
        if "bbox" in ann and ann["bbox"]:
            x, y, w, h = ann["bbox"]
            bbox = np.array([x, y, x + w, y + h], dtype=np.float32)
        else:
            labeled = kxy[vis > 0]
            if labeled.size:
                bbox = np.array([labeled[:, 0].min(), labeled[:, 1].min(),
                                 labeled[:, 0].max(), labeled[:, 1].max()], dtype=np.float32)
            else:
                bbox = np.array([0, 0, img_meta["width"], img_meta["height"]], dtype=np.float32)

        file_name = img_meta["file_name"]
        image_path = str(Path(images_root) / file_name)
        venue = _venue_of(file_name, fallback=Path(images_root).name)
        samples.append(Sample(image_path, kxy, vis, bbox, venue, ann["image_id"]))

    logger.info("Parsed %d annotated samples from %s", len(samples), coco_json)
    return samples


def venue_aware_split(
    samples: List[Sample],
    val_fraction: float,
    seed: int,
) -> Tuple[List[Sample], List[Sample]]:
    """
    Split samples so that all images from a given venue go to the same split.
    This prevents the model from memorising venue-specific lighting/backgrounds
    and inflating validation scores.
    """
    by_venue: Dict[str, List[Sample]] = defaultdict(list)
    for s in samples:
        by_venue[s.venue].append(s)

    venues = sorted(by_venue.keys())
    rng = random.Random(seed)
    rng.shuffle(venues)

    n_val_venues = max(1, round(len(venues) * val_fraction))
    val_venues = set(venues[:n_val_venues])

    train, val = [], []
    for v, group in by_venue.items():
        (val if v in val_venues else train).extend(group)

    logger.info(
        "Venue-aware split: %d venues → %d train (%d imgs) / %d val (%d imgs)",
        len(venues), len(venues) - n_val_venues, len(train), n_val_venues, len(val),
    )
    return train, val


# ---------------------------------------------------------------------------
# Augmentation that respects keypoints
# ---------------------------------------------------------------------------

class KeypointAugmentor:
    """
    Applies image augmentations while keeping keypoint coordinates consistent.
    Implemented with OpenCV so there is no hard albumentations dependency.
    """

    def __init__(self, cfg: AugmentationConfig, train: bool = True):
        self.cfg = cfg
        self.train = train

    def __call__(
        self, img: np.ndarray, kxy: np.ndarray, vis: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        if not self.train:
            return img, kxy, vis
        kxy = kxy.copy()
        vis = vis.copy()

        if self.cfg.horizontal_flip and random.random() < self.cfg.flip_prob:
            img, kxy = self._hflip(img, kxy)
            vis = self._swap_lr(vis)

        if self.cfg.affine and random.random() < 0.5:
            img, kxy = self._affine(img, kxy)

        if self.cfg.random_crop and random.random() < 0.5:
            img, kxy = self._random_crop(img, kxy)

        if self.cfg.brightness_contrast:
            img = self._brightness_contrast(img)

        if self.cfg.underwater_color_jitter:
            img = self._underwater_jitter(img)

        if self.cfg.gaussian_blur and random.random() < self.cfg.blur_prob:
            img = self._blur(img)

        # Mark keypoints knocked outside the frame as not-visible.
        h, w = img.shape[:2]
        out = (kxy[:, 0] < 0) | (kxy[:, 0] >= w) | (kxy[:, 1] < 0) | (kxy[:, 1] >= h)
        vis[out] = VIS_NOT_LABELED
        return img, kxy, vis

    # --- geometric (must warp keypoints) ------------------------------

    def _hflip(self, img: np.ndarray, kxy: np.ndarray):
        w = img.shape[1]
        img = cv2.flip(img, 1)
        kxy[:, 0] = w - 1 - kxy[:, 0]
        return img, kxy

    @staticmethod
    def _swap_lr(vis: np.ndarray) -> np.ndarray:
        for a, b in FLIP_PAIRS:
            vis[[int(a), int(b)]] = vis[[int(b), int(a)]]
        return vis

    def _affine(self, img: np.ndarray, kxy: np.ndarray):
        h, w = img.shape[:2]
        cx, cy = w / 2.0, h / 2.0
        angle = random.uniform(-self.cfg.rotate_limit, self.cfg.rotate_limit)
        scale = 1.0 + random.uniform(-self.cfg.scale_limit, self.cfg.scale_limit)
        M = cv2.getRotationMatrix2D((cx, cy), angle, scale)
        # Translation
        M[0, 2] += random.uniform(-self.cfg.translate_limit, self.cfg.translate_limit) * w
        M[1, 2] += random.uniform(-self.cfg.translate_limit, self.cfg.translate_limit) * h
        img = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_REFLECT_101)
        # Warp keypoints by the same affine matrix.
        ones = np.ones((kxy.shape[0], 1), dtype=np.float32)
        pts = np.hstack([kxy, ones])               # (20, 3)
        kxy = (M @ pts.T).T.astype(np.float32)     # (20, 2)
        return img, kxy

    def _random_crop(self, img: np.ndarray, kxy: np.ndarray):
        h, w = img.shape[:2]
        scale = random.uniform(*self.cfg.crop_scale)
        ch, cw = int(h * scale), int(w * scale)
        y0 = random.randint(0, h - ch)
        x0 = random.randint(0, w - cw)
        img = img[y0:y0 + ch, x0:x0 + cw]
        kxy[:, 0] -= x0
        kxy[:, 1] -= y0
        return img, kxy

    # --- photometric (keypoints unchanged) ----------------------------

    def _brightness_contrast(self, img: np.ndarray) -> np.ndarray:
        alpha = 1.0 + random.uniform(-self.cfg.contrast_limit, self.cfg.contrast_limit)
        beta = random.uniform(-self.cfg.brightness_limit, self.cfg.brightness_limit) * PIXEL_MAX
        return cv2.convertScaleAbs(img, alpha=alpha, beta=beta)

    def _underwater_jitter(self, img: np.ndarray) -> np.ndarray:
        """Shift HSV to mimic blue/green water tint and color absorption."""
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.int16)
        hsv[..., 0] = (hsv[..., 0] + random.randint(
            -self.cfg.hue_shift_limit, self.cfg.hue_shift_limit)) % 180
        hsv[..., 1] = np.clip(hsv[..., 1] + random.randint(
            -self.cfg.sat_shift_limit, self.cfg.sat_shift_limit), 0, 255)
        hsv[..., 2] = np.clip(hsv[..., 2] + random.randint(
            -self.cfg.val_shift_limit, self.cfg.val_shift_limit), 0, 255)
        return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    def _blur(self, img: np.ndarray) -> np.ndarray:
        k = random.choice([j for j in range(3, self.cfg.blur_limit + 1, 2)] or [3])
        return cv2.GaussianBlur(img, (k, k), 0)


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------

class FinSwimDataset(Dataset):
    """
    PyTorch Dataset over FINSWIM-20 keypoint annotations.

    Returns per item:
      image_tensor  : (3, H, W) float, normalised
      keypoints     : (20, 2) float, pixel coords in the (possibly resized) image
      visibility    : (20,) long, COCO vis flags (0 masks missing/monofin)
      bbox          : (4,) float, xyxy
    """

    def __init__(
        self,
        samples: List[Sample],
        cfg: TrainingConfig,
        train: bool = True,
        stats: Optional[DatasetStats] = None,
    ):
        if not _TORCH:
            raise ImportError(
                "FinSwimDataset requires torch. Install: pip install torch torchvision"
            )
        self.samples = samples
        self.cfg = cfg
        self.train = train
        self.augmentor = KeypointAugmentor(cfg.augmentation, train=train)
        self.imgsz = cfg.imgsz

        self.stats = stats or compute_dataset_stats(samples, cfg.paths.stats_cache)
        self.mean = np.array(self.stats.mean, dtype=np.float32)
        self.std = np.array(self.stats.std, dtype=np.float32)

    # ------------------------------------------------------------------

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int):
        s = self.samples[idx]
        img = cv2.imread(s.image_path)
        if img is None:
            # Graceful degradation: emit a black frame with all kps masked out
            # rather than crashing a whole training run on one bad file.
            logger.warning("Unreadable image %s — returning masked blank.", s.image_path)
            img = np.zeros((self.imgsz, self.imgsz, 3), dtype=np.uint8)
            kxy = np.zeros((NUM_KEYPOINTS, 2), dtype=np.float32)
            vis = np.zeros((NUM_KEYPOINTS,), dtype=np.int64)
            bbox = np.array([0, 0, self.imgsz, self.imgsz], dtype=np.float32)
            return self._to_tensors(img, kxy, vis, bbox)

        kxy = s.keypoints.copy()
        vis = s.visibility.copy()
        bbox = s.bbox_xyxy.copy()

        img, kxy, vis = self.augmentor(img, kxy, vis)
        img, kxy, bbox = self._resize(img, kxy, bbox)
        return self._to_tensors(img, kxy, vis, bbox)

    # ------------------------------------------------------------------

    def _resize(self, img: np.ndarray, kxy: np.ndarray, bbox: np.ndarray):
        h, w = img.shape[:2]
        sx, sy = self.imgsz / w, self.imgsz / h
        img = cv2.resize(img, (self.imgsz, self.imgsz), interpolation=cv2.INTER_LINEAR)
        kxy = kxy.copy()
        kxy[:, 0] *= sx
        kxy[:, 1] *= sy
        bbox = bbox.copy()
        bbox[[0, 2]] *= sx
        bbox[[1, 3]] *= sy
        return img, kxy, bbox

    def _to_tensors(self, img, kxy, vis, bbox):
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB).astype(np.float32) / PIXEL_MAX
        rgb = (rgb - self.mean) / self.std
        img_t = torch.from_numpy(np.transpose(rgb, (2, 0, 1)).copy())
        return (
            img_t.float(),
            torch.from_numpy(kxy).float(),
            torch.from_numpy(vis).long(),
            torch.from_numpy(bbox).float(),
        )

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def build_train_val(
        cls, cfg: TrainingConfig
    ) -> Tuple["FinSwimDataset", "FinSwimDataset"]:
        """
        Parse the COCO annotations, perform a venue-aware split, compute stats
        on the train split, and return (train_ds, val_ds).
        """
        samples = parse_coco_keypoints(cfg.paths.coco_train_json, cfg.paths.images_dir)
        train_s, val_s = venue_aware_split(samples, cfg.val_venue_fraction, cfg.split_seed)
        # Stats computed on train only — no val leakage into normalisation.
        stats = compute_dataset_stats(train_s, cfg.paths.stats_cache)
        train_ds = cls(train_s, cfg, train=True, stats=stats)
        val_ds = cls(val_s, cfg, train=False, stats=stats)
        return train_ds, val_ds
