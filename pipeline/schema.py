"""
Stage 0 - shared data contract
==============================
Everything downstream speaks these types. Pure-python (no numpy needed) so the
segmentation/feature/fault/report stages can be unit-tested without the model.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple


class Discipline(str, Enum):
    MONOFIN = "monofin"       # underwater undulation + streamline; no arm cycle
    BIFINS = "bifins"         # freestyle arm stroke + flutter, with fins
    FREESTYLE = "freestyle"   # pool freestyle, no fins


# Your trained model's 17-keypoint order (must match the Roboflow labelling).
KEYPOINTS = ["nose", "l_shoulder", "r_shoulder", "l_elbow", "r_elbow", "l_wrist",
             "r_wrist", "l_hip", "r_hip", "l_knee", "r_knee", "l_ankle", "r_ankle",
             "right_fin", "left_fin", "center_fin", "chest"]
IDX = {n: i for i, n in enumerate(KEYPOINTS)}
DEFAULT_CONF = 0.30

# Joint angle definitions: name -> (point_a, vertex_b, point_c); angle is at b.
ANGLES = {
    "l_elbow":   ("l_shoulder", "l_elbow", "l_wrist"),
    "r_elbow":   ("r_shoulder", "r_elbow", "r_wrist"),
    "l_shoulder": ("l_hip", "l_shoulder", "l_elbow"),
    "r_shoulder": ("r_hip", "r_shoulder", "r_elbow"),
    "l_hip":     ("l_shoulder", "l_hip", "l_knee"),
    "r_hip":     ("r_shoulder", "r_hip", "r_knee"),
    "l_knee":    ("l_hip", "l_knee", "l_ankle"),
    "r_knee":    ("r_hip", "r_knee", "r_ankle"),
    "l_ankle":   ("l_knee", "l_ankle", "left_fin"),
    "r_ankle":   ("r_knee", "r_ankle", "right_fin"),
}


def angle_at(a, b, c) -> Optional[float]:
    """Interior angle ABC (degrees) at vertex b. Points are (x, y) or None."""
    if a is None or b is None or c is None:
        return None
    v1 = (a[0] - b[0], a[1] - b[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    n1 = math.hypot(*v1)
    n2 = math.hypot(*v2)
    if n1 == 0 or n2 == 0:
        return None
    cos = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
    return round(math.degrees(math.acos(cos)), 1)


@dataclass
class KeypointFrame:
    """One analysed frame: xy is (17,2), conf is (17,) - list or numpy array."""
    idx: int
    t: float
    xy: object
    conf: object

    def pt(self, name: str, thr: float = DEFAULT_CONF):
        i = IDX[name]
        if float(self.conf[i]) < thr:
            return None
        return (float(self.xy[i][0]), float(self.xy[i][1]))


@dataclass
class Cycle:
    """A repeating unit. kind='kick' (monofin) or 'stroke' (arm disciplines).
    phases maps a phase name to an inclusive (start_idx, end_idx) frame span."""
    kind: str
    start_i: int
    end_i: int
    phases: Dict[str, Tuple[int, int]] = field(default_factory=dict)


@dataclass
class Fault:
    key: str                 # stable id, e.g. 'free_dropped_elbow_r'
    label: str               # short human label
    dimension: str           # maps to a coaching.drills dimension for drill lookup
    discipline: str
    severity: str            # 'fault' | 'watch' | 'info'
    measured: Optional[float]
    target: str              # human-readable target band
    message: str
    confidence: str = "med"  # 'low' for camera-dependent proxy metrics
    phase: Optional[str] = None
