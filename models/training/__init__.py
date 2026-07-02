"""
SWIMAI training subpackage
--------------------------
Training configuration and the FINSWIM-20 PyTorch Dataset.

The dataset imports torch lazily/guarded, so importing config never requires
a torch install.
"""

from .config import (
    TrainingConfig,
    AugmentationConfig,
    LRScheduleConfig,
    DatasetPaths,
    RECOMMENDED_BATCH,
    DEFAULT_PCK_ALPHA,
)
from .dataset import (
    FinSwimDataset,
    Sample,
    DatasetStats,
    KeypointAugmentor,
    FLIP_PAIRS,
    parse_coco_keypoints,
    venue_aware_split,
    compute_dataset_stats,
)

__all__ = [
    "TrainingConfig", "AugmentationConfig", "LRScheduleConfig", "DatasetPaths",
    "RECOMMENDED_BATCH", "DEFAULT_PCK_ALPHA",
    "FinSwimDataset", "Sample", "DatasetStats", "KeypointAugmentor",
    "FLIP_PAIRS", "parse_coco_keypoints", "venue_aware_split",
    "compute_dataset_stats",
]
