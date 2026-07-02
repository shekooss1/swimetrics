"""
Training Configuration
----------------------
Dataclass-based hyperparameter configuration for the FINSWIM-20 pose training
pipeline. Covers backend selection, optimisation schedule, augmentation flags,
VRAM-aware batch-size recommendations, dataset paths, checkpointing, and the
PCK evaluation threshold.

All tunables live here — downstream training scripts read fields off these
dataclasses rather than hardcoding numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# VRAM-aware batch-size recommendation table
# ---------------------------------------------------------------------------
# Conservative training-time batch sizes for a 4 GB RTX 2050 at fp16, imgsz 640.
# Training memory is dominated by activations + optimiser state, so these are
# much smaller than inference batch sizes.
RECOMMENDED_BATCH: Dict[str, int] = {
    # YOLOv8 pose variants
    "yolov8n-pose": 16,
    "yolov8s-pose": 8,
    "yolov8m-pose": 4,
    "yolov8l-pose": 2,
    # RTMPose variants (smaller input, fits more)
    "rtmpose-t":    32,
    "rtmpose-s":    24,
    "rtmpose-m":    12,
    "rtmpose-l":    6,
}

# Drop batch by this factor when training on CPU (avoid thrashing RAM).
CPU_BATCH_DIVISOR = 4
MIN_BATCH = 1

# PCK: a predicted keypoint is "correct" if within
# PCK_ALPHA * torso_diameter of ground truth. 0.05 is the standard strict value.
DEFAULT_PCK_ALPHA = 0.05


# ---------------------------------------------------------------------------
# Augmentation configuration
# ---------------------------------------------------------------------------

@dataclass
class AugmentationConfig:
    """
    Augmentation toggles + magnitudes. The underwater-specific augmentations
    (color jitter, blur) are crucial for finswimming footage, which has heavy
    blue/green casts, particulate haze, and motion blur from fast kicks.
    """
    horizontal_flip: bool = True
    flip_prob: float = 0.5
    # NB: a horizontal flip must also swap left/right keypoint indices — the
    # dataset is responsible for applying FLIP_PAIRS when this is enabled.

    brightness_contrast: bool = True
    brightness_limit: float = 0.2
    contrast_limit: float = 0.2

    underwater_color_jitter: bool = True   # simulate blue/green water tint
    hue_shift_limit: int = 12              # degrees
    sat_shift_limit: int = 25
    val_shift_limit: int = 20

    gaussian_blur: bool = True             # particulate haze / motion blur
    blur_limit: int = 5                    # max odd kernel size
    blur_prob: float = 0.25

    random_crop: bool = True
    crop_scale: Tuple[float, float] = (0.8, 1.0)

    # Affine — small rotation/scale/translation; keypoints are warped too.
    affine: bool = True
    rotate_limit: int = 10                 # degrees; pool footage is near-level
    scale_limit: float = 0.1
    translate_limit: float = 0.1

    # Vertical flip is intentionally disabled — swimmers have a fixed dorsal-up
    # orientation underwater, so flipping vertically produces invalid poses.
    vertical_flip: bool = False


# ---------------------------------------------------------------------------
# Learning-rate schedule configuration
# ---------------------------------------------------------------------------

@dataclass
class LRScheduleConfig:
    lr0: float = 1e-3                 # initial learning rate
    lrf: float = 1e-2                # final LR factor (lr_final = lr0 * lrf)
    scheduler: str = "cosine"        # "cosine" | "step" | "linear"
    warmup_epochs: int = 3
    warmup_momentum: float = 0.8
    momentum: float = 0.937
    weight_decay: float = 5e-4
    # Used only when scheduler == "step"
    step_milestones: Tuple[int, ...] = (60, 80)
    step_gamma: float = 0.1


# ---------------------------------------------------------------------------
# Dataset paths
# ---------------------------------------------------------------------------

@dataclass
class DatasetPaths:
    root: str = "data/finswim20"
    train_yaml: str = "data/finswim20/train.yaml"
    val_yaml: str = "data/finswim20/val.yaml"
    test_yaml: str = "data/finswim20/test.yaml"
    # CVAT COCO-format annotation JSONs (used by the PyTorch Dataset path).
    coco_train_json: str = "data/finswim20/annotations/train.json"
    coco_val_json: str = "data/finswim20/annotations/val.json"
    images_dir: str = "data/finswim20/images"
    stats_cache: str = "data/finswim20/dataset_stats.json"


# ---------------------------------------------------------------------------
# Top-level training config
# ---------------------------------------------------------------------------

@dataclass
class TrainingConfig:
    # --- Model selection ---------------------------------------------------
    backend: str = "yolov8"               # "yolov8" | "rtmpose"
    model_variant: str = "yolov8m-pose"   # key into RECOMMENDED_BATCH / VRAM table
    pretrained: bool = True               # warm-start from COCO weights
    num_keypoints: int = 20               # FINSWIM-20

    # --- Image / batch -----------------------------------------------------
    imgsz: int = 640
    batch_size: Optional[int] = None      # None → auto from RECOMMENDED_BATCH
    epochs: int = 100
    device: str = "cuda"                  # "cuda" | "cpu"
    half: bool = True
    workers: int = 4

    # --- Optimisation ------------------------------------------------------
    lr_schedule: LRScheduleConfig = field(default_factory=LRScheduleConfig)
    optimizer: str = "AdamW"              # "AdamW" | "SGD"

    # --- Augmentation ------------------------------------------------------
    augmentation: AugmentationConfig = field(default_factory=AugmentationConfig)

    # --- Dataset -----------------------------------------------------------
    paths: DatasetPaths = field(default_factory=DatasetPaths)
    # Fraction of venues held out for validation under venue-aware splitting.
    val_venue_fraction: float = 0.2
    split_seed: int = 42

    # --- Checkpointing / early stop ---------------------------------------
    output_dir: str = "runs/finswim20_pose"
    run_name: str = "exp"
    checkpoint_interval: int = 10         # save every N epochs
    save_best: bool = True
    early_stopping: bool = True
    early_stopping_patience: int = 20     # epochs without val improvement
    early_stopping_metric: str = "pck"    # "pck" | "loss"

    # --- Evaluation --------------------------------------------------------
    pck_alpha: float = DEFAULT_PCK_ALPHA  # 0.05 * torso_diameter
    eval_interval: int = 1                # validate every N epochs

    # ------------------------------------------------------------------
    # Derived / convenience
    # ------------------------------------------------------------------

    def resolved_batch_size(self) -> int:
        """Return the configured batch size, or a VRAM-aware recommendation."""
        if self.batch_size is not None:
            return max(MIN_BATCH, self.batch_size)
        batch = RECOMMENDED_BATCH.get(self.model_variant, 4)
        if self.device == "cpu":
            batch = max(MIN_BATCH, batch // CPU_BATCH_DIVISOR)
        return batch

    def run_dir(self) -> Path:
        return Path(self.output_dir) / self.run_name

    def to_dict(self) -> dict:
        return asdict(self)

    def validate(self) -> None:
        """Sanity-check the config; raise on impossible combinations."""
        if self.backend not in ("yolov8", "rtmpose"):
            raise ValueError(f"Unknown backend: {self.backend!r}")
        if self.num_keypoints != 20:
            raise ValueError("FINSWIM-20 pipeline requires num_keypoints == 20")
        if not (0.0 < self.val_venue_fraction < 1.0):
            raise ValueError("val_venue_fraction must be in (0, 1)")
        if self.pck_alpha <= 0:
            raise ValueError("pck_alpha must be positive")
