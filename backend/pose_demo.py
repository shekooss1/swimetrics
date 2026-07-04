"""
Demo pose generator
--------------------
Produces a synthetic side-on monofin-swimmer skeleton the frontend can draw over
an uploaded clip, so the pose overlay is visible even without the trained model
(demo mode). It is a procedural travelling body-wave — clearly NOT tracking the
real swimmer — so the UI must label it as illustrative.

Coordinates are normalised to 0..1 of the video frame (x = along the lane,
y = vertical), which the frontend maps onto the letter-boxed <video> box. Uses
the FINSWIM-20 keypoint indices + SKELETON edges from models/keypoints.py so the
shape matches the real pipeline's schema.
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, List

# The pipeline puts swimAi/ on sys.path at runtime; add it here too so this
# module also runs standalone (python backend/pose_demo.py).
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from models.keypoints import KEYPOINT_NAMES, SKELETON, NUM_KEYPOINTS

# Base position of each keypoint along the body (x) with a small static vertical
# offset (y), indexed by FINSWIM-20 order. The swimmer lies horizontal: monofin
# on the left (x~0.08), head + extended streamline arms on the right (x~0.9).
# (base_x, y_offset)
_LAYOUT: List[tuple] = [
    (0.72, -0.010),  # 0  nose
    (0.735, -0.015),  # 1  left_eye
    (0.735, -0.005),  # 2  right_eye
    (0.700, -0.015),  # 3  left_ear
    (0.700, -0.005),  # 4  right_ear
    (0.620, -0.020),  # 5  left_shoulder
    (0.630, 0.020),  # 6  right_shoulder
    (0.780, -0.030),  # 7  left_elbow
    (0.790, 0.010),  # 8  right_elbow
    (0.920, -0.035),  # 9  left_wrist
    (0.930, 0.005),  # 10 right_wrist
    (0.450, -0.022),  # 11 left_hip
    (0.460, 0.022),  # 12 right_hip
    (0.310, -0.020),  # 13 left_knee
    (0.300, 0.028),  # 14 right_knee
    (0.190, -0.018),  # 15 left_ankle
    (0.180, 0.026),  # 16 right_ankle
    (0.100, -0.045),  # 17 monofin_left_tip
    (0.100, 0.045),  # 18 monofin_right_tip
    (0.080, 0.000),  # 19 monofin_center_tip
]


def _amp(x: float) -> float:
    """Undulation amplitude grows toward the fin (tail whips most)."""
    return 0.03 + 0.14 * (1.0 - x)


def _pose_at(t: float, f_hz: float) -> List[List[float]]:
    """One frame of 20 [x, y, visibility] points at time t."""
    pts: List[List[float]] = []
    for base_x, y_off in _LAYOUT:
        # Travelling wave along the body: phase advances with time and lags
        # from head toward the fin (smaller x -> later phase -> a whip).
        phase = 2 * math.pi * f_hz * t - 1.15 * (base_x * 2 * math.pi)
        y = 0.5 + y_off + _amp(base_x) * math.sin(phase)
        pts.append([round(base_x, 4), round(y, 4), 2.0])
    assert len(pts) == NUM_KEYPOINTS
    return pts


def demo_pose(meta: Dict) -> Dict:
    """Build a demo pose overlay spanning the uploaded clip's duration."""
    duration = float(meta.get("duration") or 0.0)
    duration = min(60.0, duration if duration > 0.5 else 5.0)

    fps_out = 12.0 if duration <= 16.0 else max(4.0, 200.0 / duration)
    n = max(4, min(240, int(round(duration * fps_out))))
    f_hz = 1.2  # kick cycles per second

    frames = []
    for i in range(n):
        t = duration * i / (n - 1) if n > 1 else 0.0
        frames.append({"t": round(t, 3), "points": _pose_at(t, f_hz)})

    return {
        "fps": round(fps_out, 2),
        "width": int(meta.get("width") or 1280),
        "height": int(meta.get("height") or 720),
        "keypointNames": KEYPOINT_NAMES,
        "skeleton": [[int(a), int(b)] for a, b in SKELETON],
        "frames": frames,
        "demo": True,
    }


if __name__ == "__main__":
    p = demo_pose({"duration": 4.0, "width": 1920, "height": 1080})
    print(f"frames={len(p['frames'])} fps={p['fps']} edges={len(p['skeleton'])} "
          f"kps={len(p['keypointNames'])}")
    print("frame0 first 3 pts:", p["frames"][0]["points"][:3])
