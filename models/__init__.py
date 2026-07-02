"""
SWIMAI models package
---------------------
Detection, pose estimation and the FINSWIM-20 keypoint schema.

Heavy dependencies (torch / ultralytics / onnxruntime) are imported lazily
inside the relevant classes, so importing this package is always safe.
"""

from .keypoints import (
    KP,
    NUM_KEYPOINTS,
    KEYPOINT_NAMES,
    SKELETON,
    SEGMENTS,
    JOINT_GROUPS,
    CUSTOM_KEYPOINTS,
    COCO_TO_FINSWIM,
    KP_COLORS,
    LIMB_COLORS,
    VIS_NOT_LABELED,
    VIS_OCCLUDED,
    VIS_VISIBLE,
)
from .swimmer_detector import SwimmerDetector, DetectorConfig, Detection
from .pose_estimator import PoseEstimator, PoseEstimatorConfig, PoseResult

__all__ = [
    # schema
    "KP", "NUM_KEYPOINTS", "KEYPOINT_NAMES", "SKELETON", "SEGMENTS",
    "JOINT_GROUPS", "CUSTOM_KEYPOINTS", "COCO_TO_FINSWIM",
    "KP_COLORS", "LIMB_COLORS",
    "VIS_NOT_LABELED", "VIS_OCCLUDED", "VIS_VISIBLE",
    # detection
    "SwimmerDetector", "DetectorConfig", "Detection",
    # pose
    "PoseEstimator", "PoseEstimatorConfig", "PoseResult",
]
