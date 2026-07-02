"""
FINSWIM-20 Keypoint Schema
--------------------------
20-point skeleton designed for finswimming biomechanics.
Covers the full kinematic chain: head → torso → limbs → monofin tip.

Keypoint index layout (matches COCO ordering where overlap exists):
  0  nose
  1  left_eye
  2  right_eye
  3  left_ear
  4  right_ear
  5  left_shoulder
  6  right_shoulder
  7  left_elbow
  8  right_elbow
  9  left_wrist
  10 right_wrist
  11 left_hip
  12 right_hip
  13 left_knee
  14 right_knee
  15 left_ankle
  16 right_ankle
  17 monofin_left_tip     (custom — left edge of monofin blade tip)
  18 monofin_right_tip    (custom — right edge of monofin blade tip)
  19 monofin_center_tip   (custom — geometric center of monofin tip)
"""

from dataclasses import dataclass, field
from enum import IntEnum
from typing import List, Tuple


# ---------------------------------------------------------------------------
# Keypoint index enum
# ---------------------------------------------------------------------------

class KP(IntEnum):
    NOSE            = 0
    LEFT_EYE        = 1
    RIGHT_EYE       = 2
    LEFT_EAR        = 3
    RIGHT_EAR       = 4
    LEFT_SHOULDER   = 5
    RIGHT_SHOULDER  = 6
    LEFT_ELBOW      = 7
    RIGHT_ELBOW     = 8
    LEFT_WRIST      = 9
    RIGHT_WRIST     = 10
    LEFT_HIP        = 11
    RIGHT_HIP       = 12
    LEFT_KNEE       = 13
    RIGHT_KNEE      = 14
    LEFT_ANKLE      = 15
    RIGHT_ANKLE     = 16
    MONOFIN_LEFT    = 17
    MONOFIN_RIGHT   = 18
    MONOFIN_CENTER  = 19


NUM_KEYPOINTS = 20
KEYPOINT_NAMES: List[str] = [kp.name.lower() for kp in KP]


# ---------------------------------------------------------------------------
# Visibility flag convention (mirrors COCO)
# ---------------------------------------------------------------------------
# 0 = not labeled / not in frame
# 1 = labeled but occluded
# 2 = labeled and visible

VIS_NOT_LABELED = 0
VIS_OCCLUDED    = 1
VIS_VISIBLE     = 2


# ---------------------------------------------------------------------------
# Skeleton connections (parent → child) for drawing and angle computation
# ---------------------------------------------------------------------------

SKELETON: List[Tuple[int, int]] = [
    # Head chain
    (KP.NOSE,          KP.LEFT_EYE),
    (KP.NOSE,          KP.RIGHT_EYE),
    (KP.LEFT_EYE,      KP.LEFT_EAR),
    (KP.RIGHT_EYE,     KP.RIGHT_EAR),

    # Shoulder girdle
    (KP.LEFT_EAR,      KP.LEFT_SHOULDER),
    (KP.RIGHT_EAR,     KP.RIGHT_SHOULDER),
    (KP.LEFT_SHOULDER, KP.RIGHT_SHOULDER),

    # Left arm
    (KP.LEFT_SHOULDER, KP.LEFT_ELBOW),
    (KP.LEFT_ELBOW,    KP.LEFT_WRIST),

    # Right arm
    (KP.RIGHT_SHOULDER, KP.RIGHT_ELBOW),
    (KP.RIGHT_ELBOW,    KP.RIGHT_WRIST),

    # Torso
    (KP.LEFT_SHOULDER,  KP.LEFT_HIP),
    (KP.RIGHT_SHOULDER, KP.RIGHT_HIP),
    (KP.LEFT_HIP,       KP.RIGHT_HIP),

    # Left leg
    (KP.LEFT_HIP,   KP.LEFT_KNEE),
    (KP.LEFT_KNEE,  KP.LEFT_ANKLE),

    # Right leg
    (KP.RIGHT_HIP,   KP.RIGHT_KNEE),
    (KP.RIGHT_KNEE,  KP.RIGHT_ANKLE),

    # Ankles to monofin
    (KP.LEFT_ANKLE,     KP.MONOFIN_LEFT),
    (KP.RIGHT_ANKLE,    KP.MONOFIN_RIGHT),
    (KP.MONOFIN_LEFT,   KP.MONOFIN_CENTER),
    (KP.MONOFIN_RIGHT,  KP.MONOFIN_CENTER),
]


# ---------------------------------------------------------------------------
# Segment groups — used by biomechanics engine for angle / length extraction
# ---------------------------------------------------------------------------

SEGMENTS = {
    # Torso axis: hip midpoint → shoulder midpoint
    "torso":           (KP.LEFT_HIP,      KP.LEFT_SHOULDER),

    # Upper leg segments
    "left_thigh":      (KP.LEFT_HIP,      KP.LEFT_KNEE),
    "right_thigh":     (KP.RIGHT_HIP,     KP.RIGHT_KNEE),

    # Lower leg segments
    "left_shank":      (KP.LEFT_KNEE,     KP.LEFT_ANKLE),
    "right_shank":     (KP.RIGHT_KNEE,    KP.RIGHT_ANKLE),

    # Monofin blade
    "monofin_blade":   (KP.MONOFIN_LEFT,  KP.MONOFIN_RIGHT),

    # Monofin tip relative to ankles (undulation lever arm)
    "left_fin_arm":    (KP.LEFT_ANKLE,    KP.MONOFIN_CENTER),
    "right_fin_arm":   (KP.RIGHT_ANKLE,   KP.MONOFIN_CENTER),

    # Streamline arms
    "left_arm":        (KP.LEFT_SHOULDER, KP.LEFT_WRIST),
    "right_arm":       (KP.RIGHT_SHOULDER, KP.RIGHT_WRIST),
}


# ---------------------------------------------------------------------------
# Joint groups for per-region scoring
# ---------------------------------------------------------------------------

JOINT_GROUPS = {
    "streamline": [
        KP.LEFT_SHOULDER, KP.RIGHT_SHOULDER,
        KP.LEFT_ELBOW,    KP.RIGHT_ELBOW,
        KP.LEFT_WRIST,    KP.RIGHT_WRIST,
        KP.LEFT_HIP,      KP.RIGHT_HIP,
    ],
    "kick": [
        KP.LEFT_HIP,      KP.RIGHT_HIP,
        KP.LEFT_KNEE,     KP.RIGHT_KNEE,
        KP.LEFT_ANKLE,    KP.RIGHT_ANKLE,
        KP.MONOFIN_LEFT,  KP.MONOFIN_RIGHT, KP.MONOFIN_CENTER,
    ],
    "undulation": [
        KP.LEFT_SHOULDER, KP.RIGHT_SHOULDER,
        KP.LEFT_HIP,      KP.RIGHT_HIP,
        KP.LEFT_KNEE,     KP.RIGHT_KNEE,
        KP.LEFT_ANKLE,    KP.RIGHT_ANKLE,
        KP.MONOFIN_CENTER,
    ],
    "head": [
        KP.NOSE, KP.LEFT_EYE, KP.RIGHT_EYE, KP.LEFT_EAR, KP.RIGHT_EAR,
    ],
}


# ---------------------------------------------------------------------------
# Biomechanical landmark helpers
# ---------------------------------------------------------------------------

def hip_midpoint_idx() -> Tuple[int, int]:
    """Returns the two hip keypoint indices whose midpoint forms the hip center."""
    return (KP.LEFT_HIP, KP.RIGHT_HIP)


def shoulder_midpoint_idx() -> Tuple[int, int]:
    """Returns the two shoulder keypoint indices whose midpoint forms the shoulder center."""
    return (KP.LEFT_SHOULDER, KP.RIGHT_SHOULDER)


def ankle_midpoint_idx() -> Tuple[int, int]:
    """Returns the two ankle keypoint indices whose midpoint is used for fin attachment."""
    return (KP.LEFT_ANKLE, KP.RIGHT_ANKLE)


# ---------------------------------------------------------------------------
# COCO-17 → FINSWIM-20 mapping
# Pretrained COCO models output 17 kps; indices 17–19 must be predicted by
# the custom fine-tuned head.
# ---------------------------------------------------------------------------

COCO_TO_FINSWIM: dict = {
    0: 0, 1: 1, 2: 2, 3: 3, 4: 4,
    5: 5, 6: 6, 7: 7, 8: 8, 9: 9, 10: 10,
    11: 11, 12: 12, 13: 13, 14: 14, 15: 15, 16: 16,
    # 17, 18, 19 are custom — not in COCO
}

CUSTOM_KEYPOINTS = [KP.MONOFIN_LEFT, KP.MONOFIN_RIGHT, KP.MONOFIN_CENTER]


# ---------------------------------------------------------------------------
# Color palette for visualisation (BGR, OpenCV convention)
# ---------------------------------------------------------------------------

KP_COLORS = {
    KP.NOSE:           (255, 255, 255),
    KP.LEFT_EYE:       (0,   255, 255),
    KP.RIGHT_EYE:      (0,   255, 255),
    KP.LEFT_EAR:       (0,   200, 255),
    KP.RIGHT_EAR:      (0,   200, 255),
    KP.LEFT_SHOULDER:  (0,   128, 255),
    KP.RIGHT_SHOULDER: (0,   128, 255),
    KP.LEFT_ELBOW:     (0,   64,  255),
    KP.RIGHT_ELBOW:    (0,   64,  255),
    KP.LEFT_WRIST:     (0,   0,   255),
    KP.RIGHT_WRIST:    (0,   0,   255),
    KP.LEFT_HIP:       (255, 128, 0),
    KP.RIGHT_HIP:      (255, 128, 0),
    KP.LEFT_KNEE:      (255, 64,  0),
    KP.RIGHT_KNEE:     (255, 64,  0),
    KP.LEFT_ANKLE:     (255, 0,   0),
    KP.RIGHT_ANKLE:    (255, 0,   0),
    KP.MONOFIN_LEFT:   (0,   255, 0),
    KP.MONOFIN_RIGHT:  (0,   255, 0),
    KP.MONOFIN_CENTER: (0,   200, 0),
}

LIMB_COLORS = [
    (200, 200, 200),  # head
    (200, 200, 200),
    (200, 200, 200),
    (200, 200, 200),
    (0,   128, 255),  # shoulders
    (0,   128, 255),
    (255, 255, 0),
    (0,   64,  255),  # arms
    (0,   64,  255),
    (0,   64,  255),
    (0,   64,  255),
    (255, 128, 0),    # torso
    (255, 128, 0),
    (255, 200, 0),
    (255, 64,  0),    # legs
    (255, 0,   0),
    (255, 64,  0),
    (255, 0,   0),
    (0,   255, 0),    # monofin
    (0,   255, 0),
    (0,   200, 0),
    (0,   200, 0),
]
