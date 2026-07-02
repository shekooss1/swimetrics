"""
Swimmer Detector
----------------
YOLOv8-based swimmer bounding box detector.

Responsibilities:
  - Detect swimmer bounding boxes in a frame
  - Track swimmers across frames (ByteTrack via Ultralytics)
  - Crop and pad ROIs for downstream pose estimation
  - Expose a fine-tuning interface for custom swimmer-class data

Default behaviour: uses the COCO-pretrained YOLOv8 person class (class 0).
After you collect swimmer-specific annotations, call fine_tune() to adapt the
head to a single "swimmer" class that handles partial occlusion, underwater
glare, and lane-rope clutter.

VRAM budget: YOLOv8m ≈ 1.5 GB at fp16 on RTX 2050.
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class Detection:
    """Single swimmer detection for one frame."""
    track_id: int               # -1 if tracking is disabled
    bbox_xyxy: np.ndarray       # [x1, y1, x2, y2] in pixel coords
    confidence: float
    frame_idx: int

    @property
    def width(self) -> int:
        return int(self.bbox_xyxy[2] - self.bbox_xyxy[0])

    @property
    def height(self) -> int:
        return int(self.bbox_xyxy[3] - self.bbox_xyxy[1])

    @property
    def area(self) -> int:
        return self.width * self.height

    @property
    def center_xy(self) -> Tuple[float, float]:
        return (
            (self.bbox_xyxy[0] + self.bbox_xyxy[2]) / 2,
            (self.bbox_xyxy[1] + self.bbox_xyxy[3]) / 2,
        )

    def crop(self, frame: np.ndarray, pad_pct: float = 0.15) -> np.ndarray:
        """Return a padded crop of the swimmer from the frame."""
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = self.bbox_xyxy.astype(int)
        pad_x = int((x2 - x1) * pad_pct)
        pad_y = int((y2 - y1) * pad_pct)
        x1 = max(0, x1 - pad_x)
        y1 = max(0, y1 - pad_y)
        x2 = min(w, x2 + pad_x)
        y2 = min(h, y2 + pad_y)
        return frame[y1:y2, x1:x2]


# ---------------------------------------------------------------------------
# Detector config
# ---------------------------------------------------------------------------

@dataclass
class DetectorConfig:
    model_size: str = "m"           # n / s / m / l — balances speed vs accuracy
    conf_thresh: float = 0.40       # lower is better for occluded swimmers
    iou_thresh: float  = 0.45
    imgsz: int = 640
    device: str = "cuda"            # "cuda" | "cpu" | "0"
    half: bool = True               # fp16 on GPU
    tracker: str = "bytetrack.yaml" # Ultralytics built-in tracker config
    max_disappeared: int = 30       # frames before track is dropped
    person_class_id: int = 0        # COCO person class; 0 after fine-tuning on swimmer


# ---------------------------------------------------------------------------
# Main detector class
# ---------------------------------------------------------------------------

class SwimmerDetector:
    """
    Wraps Ultralytics YOLOv8 for swimmer detection and tracking.

    Usage
    -----
    detector = SwimmerDetector()
    detector.load()                          # loads model
    dets = detector.detect(frame, track=True)
    roi   = dets[0].crop(frame)
    """

    def __init__(self, config: Optional[DetectorConfig] = None,
                 weights_path: Optional[str] = None):
        self.cfg = config or DetectorConfig()
        self.weights_path = weights_path  # None → download pretrained
        self._model = None
        self._frame_idx = 0

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def load(self) -> None:
        """Load model weights into GPU memory."""
        try:
            from ultralytics import YOLO  # type: ignore
        except ImportError:
            raise ImportError("pip install ultralytics")

        if self.weights_path and Path(self.weights_path).exists():
            logger.info(f"Loading custom swimmer weights: {self.weights_path}")
            self._model = YOLO(self.weights_path)
        else:
            model_name = f"yolov8{self.cfg.model_size}.pt"
            logger.info(f"Loading pretrained {model_name} (COCO person class)")
            self._model = YOLO(model_name)

        if self.cfg.device != "cpu":
            import torch
            if torch.cuda.is_available():
                self._model.to(self.cfg.device)
                if self.cfg.half:
                    self._model.model.half()
                    logger.info("Running YOLOv8 at fp16")
            else:
                logger.warning("CUDA not available — falling back to CPU")
                self.cfg.device = "cpu"

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    def detect(
        self,
        frame: np.ndarray,
        track: bool = True,
    ) -> List[Detection]:
        """
        Run detection (and optionally tracking) on a single BGR frame.

        Parameters
        ----------
        frame   : BGR numpy array from OpenCV
        track   : enable ByteTrack identity assignment across frames

        Returns
        -------
        List[Detection] sorted by confidence descending.
        """
        if self._model is None:
            raise RuntimeError("Call load() before detect()")

        results = self._model.track(
            source=frame,
            conf=self.cfg.conf_thresh,
            iou=self.cfg.iou_thresh,
            imgsz=self.cfg.imgsz,
            device=self.cfg.device,
            half=self.cfg.half,
            classes=[self.cfg.person_class_id],
            persist=True,           # keep track state between calls
            tracker=self.cfg.tracker,
            verbose=False,
        ) if track else self._model.predict(
            source=frame,
            conf=self.cfg.conf_thresh,
            iou=self.cfg.iou_thresh,
            imgsz=self.cfg.imgsz,
            device=self.cfg.device,
            half=self.cfg.half,
            classes=[self.cfg.person_class_id],
            verbose=False,
        )

        detections: List[Detection] = []
        r = results[0]
        if r.boxes is None:
            self._frame_idx += 1
            return detections

        boxes_xyxy = r.boxes.xyxy.cpu().numpy()
        confs      = r.boxes.conf.cpu().numpy()
        track_ids  = (
            r.boxes.id.cpu().numpy().astype(int)
            if r.boxes.id is not None else
            [-1] * len(boxes_xyxy)
        )

        for bbox, conf, tid in zip(boxes_xyxy, confs, track_ids):
            detections.append(Detection(
                track_id  = int(tid),
                bbox_xyxy = bbox,
                confidence= float(conf),
                frame_idx = self._frame_idx,
            ))

        self._frame_idx += 1
        return sorted(detections, key=lambda d: d.confidence, reverse=True)

    def detect_best(self, frame: np.ndarray) -> Optional[Detection]:
        """Return the highest-confidence swimmer, or None if none found."""
        dets = self.detect(frame, track=True)
        return dets[0] if dets else None

    # ------------------------------------------------------------------
    # Batch / video processing
    # ------------------------------------------------------------------

    def process_video(
        self,
        video_path: str,
        output_path: Optional[str] = None,
        draw: bool = False,
    ):
        """
        Generator — yields (frame_idx, frame, List[Detection]) for every frame.

        If output_path is set, writes an annotated video.
        """
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise FileNotFoundError(f"Cannot open video: {video_path}")

        writer = None
        if output_path:
            fps  = cap.get(cv2.CAP_PROP_FPS)
            w    = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h    = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            writer = cv2.VideoWriter(
                output_path,
                cv2.VideoWriter_fourcc(*"mp4v"),
                fps, (w, h)
            )

        frame_idx = 0
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            dets = self.detect(frame, track=True)
            if draw:
                frame = self._draw(frame, dets)
            if writer:
                writer.write(frame)
            yield frame_idx, frame, dets
            frame_idx += 1

        cap.release()
        if writer:
            writer.release()

    # ------------------------------------------------------------------
    # Fine-tuning interface
    # ------------------------------------------------------------------

    def fine_tune(
        self,
        data_yaml: str,
        epochs: int = 50,
        imgsz: int = 640,
        batch: int = 8,
        lr0: float = 0.001,
        output_dir: str = "runs/swimmer_detector",
        resume: bool = False,
    ) -> str:
        """
        Fine-tune the detector on swimmer-specific YOLO-format data.

        Parameters
        ----------
        data_yaml   : path to dataset YAML (train/val/test splits + class names)
        epochs      : training epochs
        imgsz       : training image size
        batch       : batch size (keep ≤8 for 4 GB VRAM)
        lr0         : initial learning rate
        output_dir  : where to save weights + metrics
        resume      : resume from last checkpoint

        Returns
        -------
        Path to best.pt weights file.
        """
        if self._model is None:
            self.load()

        results = self._model.train(
            data=data_yaml,
            epochs=epochs,
            imgsz=imgsz,
            batch=batch,
            lr0=lr0,
            project=output_dir,
            name="swimmer_det",
            resume=resume,
            device=self.cfg.device,
            half=self.cfg.half,
            workers=4,
            # Augmentation — important for underwater variability
            hsv_h=0.015,   # colour shift simulates water tint
            hsv_s=0.3,
            hsv_v=0.4,
            flipud=0.0,    # never flip vertically — swimmers are always upright
            fliplr=0.5,
            mosaic=0.5,
        )

        best = Path(output_dir) / "swimmer_det" / "weights" / "best.pt"
        logger.info(f"Fine-tuning complete. Best weights: {best}")
        return str(best)

    # ------------------------------------------------------------------
    # Visualisation
    # ------------------------------------------------------------------

    def _draw(self, frame: np.ndarray, dets: List[Detection]) -> np.ndarray:
        out = frame.copy()
        for d in dets:
            x1, y1, x2, y2 = d.bbox_xyxy.astype(int)
            color = (0, 200, 255)
            cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
            label = f"#{d.track_id}  {d.confidence:.2f}"
            cv2.putText(out, label, (x1, y1 - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
        return out

    # ------------------------------------------------------------------
    # VRAM estimate
    # ------------------------------------------------------------------

    @staticmethod
    def vram_estimate_mb(model_size: str = "m", half: bool = True) -> int:
        """Rough VRAM usage in MB at the given size + precision."""
        base = {"n": 300, "s": 600, "m": 1500, "l": 2500, "x": 4000}
        mb = base.get(model_size, 1500)
        return mb // 2 if half else mb
