"""
Stage 1 - pose estimation
=========================
Thin wrapper over YOUR trained YOLO-pose model. Yields KeypointFrame objects,
reusing the KPSmoother from analyze_finswim.py so smoothing behaviour matches
the standalone runner. Needs ultralytics + opencv on the machine that runs it
(your GPU box); the rest of the pipeline is pure-python and needs neither.
"""
from __future__ import annotations

import os
import sys
from typing import Iterator, Optional

from .schema import KeypointFrame, KEYPOINTS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class YoloPose:
    def __init__(self, weights: str, device: Optional[str] = None, conf: float = 0.25,
                 smooth: bool = True, alpha: float = 0.45):
        self.weights = weights
        self.device = device
        self.conf = conf
        self.smooth = smooth
        self.alpha = alpha
        self._model = None

    def _load(self):
        from ultralytics import YOLO
        if not os.path.exists(self.weights):
            raise FileNotFoundError(f"weights not found: {self.weights}")
        self._model = YOLO(self.weights)

    def frames(self, video: str, sample_every: int = 2,
               max_frames: Optional[int] = None) -> Iterator[KeypointFrame]:
        import cv2
        import numpy as np
        from analyze_finswim import KPSmoother          # reuse the exact smoother
        if self._model is None:
            self._load()
        if not os.path.exists(video):
            raise FileNotFoundError(f"video not found: {video}")
        cap = cv2.VideoCapture(video)
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        diag = (W * W + H * H) ** 0.5
        sm = KPSmoother(len(KEYPOINTS), alpha=self.alpha) if self.smooth else None
        i = 0
        step = max(1, sample_every)
        while True:
            ok, frame = cap.read()
            if not ok or (max_frames and i >= max_frames):
                break
            if i % step == 0:
                r = self._model.predict(frame, conf=self.conf, device=self.device,
                                        verbose=False)[0]
                if r.keypoints is not None and len(r.keypoints) > 0:
                    bi = 0
                    if r.boxes is not None and len(r.boxes) > 0:
                        bi = int(np.argmax(r.boxes.conf.cpu().numpy()))
                    kp = r.keypoints.xy.cpu().numpy()[bi]
                    kc = (r.keypoints.conf.cpu().numpy()[bi]
                          if r.keypoints.conf is not None else np.ones(len(kp)))
                    if sm is not None:
                        kp, kc = sm.update(kp, kc, diag)
                    yield KeypointFrame(i, i / fps, kp, kc)
            i += 1
        cap.release()
