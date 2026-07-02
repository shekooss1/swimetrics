"""
Pose Estimator
--------------
Unified pose estimation wrapper that produces FINSWIM-20 keypoints from a
swimmer ROI (or full frame). Supports two interchangeable backends:

  * "yolov8"  — wraps ultralytics.YOLO pose models. Outputs 17 COCO keypoints;
                the 3 custom monofin keypoints (17-19) are emitted as zeros
                (confidence 0) until a fine-tuned 20-kp head is available.
                Recommended for the MVP. VRAM ≈ 750 MB (fp16).

  * "rtmpose" — loads an exported RTMPose `.onnx` model and runs it through
                onnxruntime. Higher precision, the target for the final
                system. Reshapes SimCC / heatmap output to FINSWIM-20.
                VRAM ≈ 600-1200 MB depending on the model variant.

Both backends return a uniform `PoseResult`. Backend selection is via
`PoseEstimatorConfig(backend=...)`.

VRAM budget (RTX 2050, 4 GB): the pose model must coexist with the YOLOv8m
detector (~750 MB). `_check_vram()` warns when the remaining budget is tight.

Heavy deps (torch / ultralytics / onnxruntime) are imported lazily and guarded
so importing this module never hard-fails on a machine without them.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np

from .keypoints import (
    NUM_KEYPOINTS,
    COCO_TO_FINSWIM,
    CUSTOM_KEYPOINTS,
    SKELETON,
    KP_COLORS,
    LIMB_COLORS,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Named constants (no magic numbers downstream)
# ---------------------------------------------------------------------------

# Per-model approximate fp16 VRAM cost in MB. Used by the budget check.
POSE_VRAM_MB = {
    "yolov8n-pose": 250,
    "yolov8s-pose": 400,
    "yolov8m-pose": 750,
    "yolov8l-pose": 1200,
    "rtmpose-t":    300,
    "rtmpose-s":    500,
    "rtmpose-m":    800,
    "rtmpose-l":    1200,
}

# Total board budget and the slice already reserved by the detector.
TOTAL_VRAM_BUDGET_MB    = 4096      # RTX 2050
DETECTOR_RESERVED_MB    = 750       # YOLOv8m detector @ fp16
VRAM_TIGHT_MARGIN_MB    = 300       # warn if free headroom falls under this

# RTMPose preprocessing defaults (COCO ImageNet normalisation).
RTM_MEAN = np.array([123.675, 116.28, 103.53], dtype=np.float32)
RTM_STD  = np.array([58.395, 57.12, 57.375],   dtype=np.float32)
RTM_INPUT_W = 192
RTM_INPUT_H = 256

# Drawing
KP_RADIUS       = 3
LIMB_THICKNESS  = 2
MIN_DRAW_SCORE  = 0.30   # don't draw keypoints below this confidence


# ---------------------------------------------------------------------------
# Output data class
# ---------------------------------------------------------------------------

@dataclass
class PoseResult:
    """Pose estimate for a single swimmer in a single frame (FINSWIM-20)."""
    keypoints: np.ndarray       # shape (20, 2) — pixel (x, y) in original frame
    scores: np.ndarray          # shape (20,)   — per-keypoint confidence [0, 1]
    bbox_xyxy: np.ndarray       # shape (4,)    — bbox the pose was estimated in
    track_id: int = -1
    frame_idx: int = 0

    def __post_init__(self) -> None:
        # Defensive shape normalisation so downstream code can rely on it.
        self.keypoints = np.asarray(self.keypoints, dtype=np.float32).reshape(NUM_KEYPOINTS, 2)
        self.scores    = np.asarray(self.scores, dtype=np.float32).reshape(NUM_KEYPOINTS)
        self.bbox_xyxy = np.asarray(self.bbox_xyxy, dtype=np.float32).reshape(4)

    @property
    def has_monofin(self) -> bool:
        """True if any custom monofin keypoint was actually predicted."""
        return bool(np.any(self.scores[list(map(int, CUSTOM_KEYPOINTS))] > MIN_DRAW_SCORE))

    def valid_mask(self, thresh: float = MIN_DRAW_SCORE) -> np.ndarray:
        """Boolean mask of keypoints above a confidence threshold."""
        return self.scores >= thresh


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

@dataclass
class PoseEstimatorConfig:
    backend: str = "yolov8"          # "yolov8" | "rtmpose"

    # YOLOv8-Pose
    yolo_model: str = "yolov8m-pose.pt"
    conf_thresh: float = 0.30

    # RTMPose (ONNX)
    onnx_path: Optional[str] = None  # required when backend == "rtmpose"
    rtm_variant: str = "rtmpose-m"   # only used for VRAM accounting / logging

    # Shared
    device: str = "cuda"             # "cuda" | "cpu"
    half: bool = True                # fp16 on GPU (YOLO backend)
    imgsz: int = 640                 # YOLO inference size
    roi_pad_pct: float = 0.20        # pad the detector bbox before cropping so
                                      # limbs extending past a tight box (e.g. a
                                      # recovering arm during stroke) aren't cut off

    def vram_key(self) -> str:
        if self.backend == "yolov8":
            return Path(self.yolo_model).stem
        return self.rtm_variant


# ---------------------------------------------------------------------------
# Main estimator
# ---------------------------------------------------------------------------

class PoseEstimator:
    """
    Backend-agnostic FINSWIM-20 pose estimator.

    Usage
    -----
    est = PoseEstimator(PoseEstimatorConfig(backend="yolov8"))
    est.load()
    result = est.estimate(frame, bbox_xyxy=det.bbox_xyxy, track_id=det.track_id)
    annotated = est.draw_pose(frame, result)
    """

    def __init__(self, config: Optional[PoseEstimatorConfig] = None):
        self.cfg = config or PoseEstimatorConfig()
        self._model = None           # ultralytics.YOLO instance
        self._session = None         # onnxruntime.InferenceSession
        self._loaded = False

    # ------------------------------------------------------------------
    # VRAM accounting
    # ------------------------------------------------------------------

    def _check_vram(self) -> None:
        """Warn (don't crash) if the pose model risks blowing the budget."""
        cost = POSE_VRAM_MB.get(self.cfg.vram_key(), 800)
        free_budget = TOTAL_VRAM_BUDGET_MB - DETECTOR_RESERVED_MB

        try:
            import torch  # type: ignore
            if torch.cuda.is_available() and self.cfg.device != "cpu":
                free_b, _ = torch.cuda.mem_get_info()
                free_budget = free_b // (1024 * 1024)
        except Exception:
            pass  # fall back to the static budget estimate

        headroom = free_budget - cost
        if headroom < VRAM_TIGHT_MARGIN_MB:
            logger.warning(
                "VRAM tight: pose model '%s' needs ~%d MB, only ~%d MB free "
                "(headroom %d MB). Consider a smaller variant or fp16, or run "
                "the detector and pose models sequentially.",
                self.cfg.vram_key(), cost, free_budget, headroom,
            )
        else:
            logger.info("Pose VRAM OK: ~%d MB needed, ~%d MB free.", cost, free_budget)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def load(self) -> None:
        """Load the selected backend into memory, with CPU fallback on OOM."""
        self._check_vram()
        if self.cfg.backend == "yolov8":
            self._load_yolov8()
        elif self.cfg.backend == "rtmpose":
            self._load_rtmpose()
        else:
            raise ValueError(f"Unknown pose backend: {self.cfg.backend!r}")
        self._loaded = True

    def _load_yolov8(self) -> None:
        try:
            from ultralytics import YOLO  # type: ignore
        except ImportError as e:
            raise ImportError(
                "YOLOv8 pose backend requires ultralytics. "
                "Install with: pip install ultralytics"
            ) from e

        logger.info("Loading YOLOv8 pose model: %s", self.cfg.yolo_model)
        self._model = YOLO(self.cfg.yolo_model)

        if self.cfg.device != "cpu":
            try:
                import torch  # type: ignore
                if torch.cuda.is_available():
                    self._model.to(self.cfg.device)
                    if self.cfg.half:
                        self._model.model.half()
                        logger.info("YOLOv8 pose running at fp16 on %s", self.cfg.device)
                else:
                    logger.warning("CUDA unavailable — pose backend on CPU.")
                    self.cfg.device = "cpu"
            except Exception as e:  # e.g. CUDA OOM moving to device
                logger.warning("GPU load failed (%s) — falling back to CPU.", e)
                self.cfg.device = "cpu"
                self.cfg.half = False

    def _load_rtmpose(self) -> None:
        if not self.cfg.onnx_path or not Path(self.cfg.onnx_path).exists():
            raise FileNotFoundError(
                "RTMPose backend requires a valid onnx_path in the config "
                f"(got {self.cfg.onnx_path!r})."
            )
        try:
            import onnxruntime as ort  # type: ignore
        except ImportError as e:
            raise ImportError(
                "RTMPose backend requires onnxruntime. Install with: "
                "pip install onnxruntime-gpu  (or onnxruntime for CPU-only)"
            ) from e

        providers = (
            ["CUDAExecutionProvider", "CPUExecutionProvider"]
            if self.cfg.device != "cpu"
            else ["CPUExecutionProvider"]
        )
        logger.info("Loading RTMPose ONNX: %s (providers=%s)",
                    self.cfg.onnx_path, providers)
        try:
            self._session = ort.InferenceSession(self.cfg.onnx_path, providers=providers)
        except Exception as e:
            logger.warning("CUDA ONNX session failed (%s) — falling back to CPU.", e)
            self._session = ort.InferenceSession(
                self.cfg.onnx_path, providers=["CPUExecutionProvider"]
            )
            self.cfg.device = "cpu"

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    def estimate(
        self,
        frame: np.ndarray,
        bbox_xyxy: Optional[np.ndarray] = None,
        track_id: int = -1,
        frame_idx: int = 0,
    ) -> Optional[PoseResult]:
        """
        Estimate FINSWIM-20 keypoints for one swimmer.

        Parameters
        ----------
        frame      : full BGR frame.
        bbox_xyxy  : optional ROI [x1, y1, x2, y2]. If None, the full frame is
                     used (YOLO) or its center crop (RTMPose).
        track_id   : identity carried through from the detector.
        frame_idx  : source frame index.

        Returns
        -------
        PoseResult, or None if no pose was found.
        """
        if not self._loaded:
            raise RuntimeError("Call load() before estimate().")

        if self.cfg.backend == "yolov8":
            return self._estimate_yolov8(frame, bbox_xyxy, track_id, frame_idx)
        return self._estimate_rtmpose(frame, bbox_xyxy, track_id, frame_idx)

    # --- YOLOv8 path ---------------------------------------------------

    def _estimate_yolov8(
        self,
        frame: np.ndarray,
        bbox_xyxy: Optional[np.ndarray],
        track_id: int,
        frame_idx: int,
    ) -> Optional[PoseResult]:
        # Crop to a *padded* ROI so the pose model sees a bit of margin around
        # the detector box — a tight crop clips hands/feet the moment a limb
        # extends past the bbox (very common mid-stroke), which is a common
        # source of keypoints silently disappearing or snapping elsewhere.
        # Remember the offset to map keypoints back into full-frame pixels.
        if bbox_xyxy is not None:
            padded = self._pad_bbox(bbox_xyxy, frame.shape, self.cfg.roi_pad_pct)
            x1, y1, x2, y2 = self._clip_bbox(padded, frame.shape)
            roi = frame[y1:y2, x1:x2]
            offset = np.array([x1, y1], dtype=np.float32)
        else:
            roi = frame
            offset = np.array([0.0, 0.0], dtype=np.float32)
            x1, y1, x2, y2 = 0, 0, frame.shape[1], frame.shape[0]

        if roi.size == 0:
            return None

        try:
            results = self._model.predict(
                source=roi,
                conf=self.cfg.conf_thresh,
                imgsz=self.cfg.imgsz,
                device=self.cfg.device,
                half=self.cfg.half and self.cfg.device != "cpu",
                verbose=False,
            )
        except RuntimeError as e:
            # Classic CUDA OOM — degrade to CPU and retry once.
            if "out of memory" in str(e).lower():
                logger.warning("CUDA OOM in pose inference — retrying on CPU.")
                self.cfg.device = "cpu"
                self.cfg.half = False
                results = self._model.predict(
                    source=roi, conf=self.cfg.conf_thresh,
                    imgsz=self.cfg.imgsz, device="cpu", verbose=False,
                )
            else:
                raise

        r = results[0]
        if r.keypoints is None or len(r.keypoints) == 0:
            return None

        # Pick the most confident detection inside the ROI.
        kp_xy = r.keypoints.xy.cpu().numpy()        # (n, 17, 2)
        kp_cf = (
            r.keypoints.conf.cpu().numpy()           # (n, 17)
            if r.keypoints.conf is not None
            else np.ones(kp_xy.shape[:2], dtype=np.float32)
        )
        best = int(np.argmax(kp_cf.mean(axis=1)))
        coco_xy = kp_xy[best]                         # (17, 2) in ROI coords
        coco_cf = kp_cf[best]                         # (17,)

        keypoints, scores = self._coco_to_finswim(coco_xy, coco_cf, offset)
        bbox = np.array([x1, y1, x2, y2], dtype=np.float32)
        return PoseResult(keypoints, scores, bbox, track_id, frame_idx)

    # --- RTMPose path --------------------------------------------------

    def _estimate_rtmpose(
        self,
        frame: np.ndarray,
        bbox_xyxy: Optional[np.ndarray],
        track_id: int,
        frame_idx: int,
    ) -> Optional[PoseResult]:
        if bbox_xyxy is None:
            h, w = frame.shape[:2]
            bbox_xyxy = np.array([0, 0, w, h], dtype=np.float32)
        padded = self._pad_bbox(bbox_xyxy, frame.shape, self.cfg.roi_pad_pct)
        x1, y1, x2, y2 = self._clip_bbox(padded, frame.shape)
        roi = frame[y1:y2, x1:x2]
        if roi.size == 0:
            return None

        inp, center, scale = self._rtm_preprocess(roi)
        out_name = self._session.get_inputs()[0].name
        try:
            outputs = self._session.run(None, {out_name: inp})
        except Exception as e:
            logger.error("RTMPose inference failed: %s", e)
            return None

        # Map model output (SimCC or raw coords) back to ROI then to frame.
        roi_xy, roi_cf = self._rtm_decode(outputs, center, scale, roi.shape[:2])
        offset = np.array([x1, y1], dtype=np.float32)
        keypoints, scores = self._coco_to_finswim(roi_xy, roi_cf, offset)
        bbox = np.array([x1, y1, x2, y2], dtype=np.float32)
        return PoseResult(keypoints, scores, bbox, track_id, frame_idx)

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _pad_bbox(bbox: np.ndarray, shape: Tuple[int, ...], pad_pct: float) -> np.ndarray:
        """Expand an xyxy box by `pad_pct` of its own width/height on each side."""
        x1, y1, x2, y2 = np.asarray(bbox, dtype=np.float32)
        pad_x = (x2 - x1) * pad_pct
        pad_y = (y2 - y1) * pad_pct
        return np.array([x1 - pad_x, y1 - pad_y, x2 + pad_x, y2 + pad_y], dtype=np.float32)

    @staticmethod
    def _clip_bbox(bbox: np.ndarray, shape: Tuple[int, ...]) -> Tuple[int, int, int, int]:
        h, w = shape[:2]
        x1, y1, x2, y2 = bbox.astype(int)
        x1 = max(0, min(x1, w - 1))
        y1 = max(0, min(y1, h - 1))
        x2 = max(x1 + 1, min(x2, w))
        y2 = max(y1 + 1, min(y2, h))
        return x1, y1, x2, y2

    @staticmethod
    def _coco_to_finswim(
        coco_xy: np.ndarray,
        coco_cf: np.ndarray,
        offset: np.ndarray,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Expand 17 COCO keypoints to the FINSWIM-20 layout. The 3 custom monofin
        keypoints are left as zeros with zero confidence until a fine-tuned
        20-kp head fills them in.
        """
        keypoints = np.zeros((NUM_KEYPOINTS, 2), dtype=np.float32)
        scores    = np.zeros((NUM_KEYPOINTS,),   dtype=np.float32)
        for coco_idx, fs_idx in COCO_TO_FINSWIM.items():
            keypoints[fs_idx] = coco_xy[coco_idx] + offset
            scores[fs_idx]    = float(coco_cf[coco_idx])
        return keypoints, scores

    def _rtm_preprocess(
        self, roi: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Resize/normalise ROI to RTMPose input; return tensor + affine params."""
        h, w = roi.shape[:2]
        center = np.array([w / 2.0, h / 2.0], dtype=np.float32)
        scale  = np.array([w, h], dtype=np.float32)

        resized = cv2.resize(roi, (RTM_INPUT_W, RTM_INPUT_H), interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32)
        rgb = (rgb - RTM_MEAN) / RTM_STD
        tensor = np.transpose(rgb, (2, 0, 1))[None]  # (1, 3, H, W)
        return tensor.astype(np.float32), center, scale

    def _rtm_decode(
        self,
        outputs: list,
        center: np.ndarray,
        scale: np.ndarray,
        roi_hw: Tuple[int, int],
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Decode RTMPose output into ROI-pixel keypoints + scores.

        Handles two common export formats:
          * SimCC: two tensors (simcc_x, simcc_y) — argmax along each axis.
          * Plain coords: a single (1, K, 2 or 3) tensor already in input space.
        """
        roi_h, roi_w = roi_hw
        if len(outputs) >= 2 and outputs[0].ndim == 3:
            simcc_x, simcc_y = outputs[0][0], outputs[1][0]   # (K, Wx), (K, Wy)
            x_idx = np.argmax(simcc_x, axis=1).astype(np.float32)
            y_idx = np.argmax(simcc_y, axis=1).astype(np.float32)
            cf = (simcc_x.max(axis=1) + simcc_y.max(axis=1)) / 2.0
            # SimCC bins are split_ratio * input size; rescale to input px.
            x_px = x_idx / simcc_x.shape[1] * RTM_INPUT_W
            y_px = y_idx / simcc_y.shape[1] * RTM_INPUT_H
        else:
            coords = outputs[0][0]                            # (K, 2|3)
            x_px, y_px = coords[:, 0], coords[:, 1]
            cf = coords[:, 2] if coords.shape[1] > 2 else np.ones(len(coords), np.float32)

        # Input-space (192x256) → ROI-space px.
        x_roi = x_px / RTM_INPUT_W * roi_w
        y_roi = y_px / RTM_INPUT_H * roi_h
        roi_xy = np.stack([x_roi, y_roi], axis=1).astype(np.float32)
        return roi_xy, cf.astype(np.float32)

    # ------------------------------------------------------------------
    # Visualisation
    # ------------------------------------------------------------------

    def draw_pose(
        self,
        frame: np.ndarray,
        result: PoseResult,
        draw_bbox: bool = True,
    ) -> np.ndarray:
        """Render the FINSWIM-20 skeleton with the palette from keypoints.py."""
        out = frame.copy()
        kps = result.keypoints
        scr = result.scores

        # Limbs first so joints sit on top.
        for i, (a, b) in enumerate(SKELETON):
            if scr[int(a)] < MIN_DRAW_SCORE or scr[int(b)] < MIN_DRAW_SCORE:
                continue
            pa = tuple(kps[int(a)].astype(int))
            pb = tuple(kps[int(b)].astype(int))
            color = LIMB_COLORS[i] if i < len(LIMB_COLORS) else (200, 200, 200)
            cv2.line(out, pa, pb, color, LIMB_THICKNESS, cv2.LINE_AA)

        # Joints.
        for idx in range(NUM_KEYPOINTS):
            if scr[idx] < MIN_DRAW_SCORE:
                continue
            x, y = kps[idx].astype(int)
            color = KP_COLORS.get(idx, (255, 255, 255))
            cv2.circle(out, (x, y), KP_RADIUS, color, -1, cv2.LINE_AA)

        if draw_bbox:
            x1, y1, x2, y2 = result.bbox_xyxy.astype(int)
            cv2.rectangle(out, (x1, y1), (x2, y2), (0, 200, 255), 1)
            cv2.putText(out, f"#{result.track_id}", (x1, max(0, y1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 255), 1, cv2.LINE_AA)
        return out
