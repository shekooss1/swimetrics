"""
SWIMAI coaching package
-----------------------
Technique scoring, rule-based feedback, drill database and the AICoach
orchestrator. Pure-Python — no ML runtime dependencies.
"""

from .scorer import (
    TechniqueScorer,
    ScoreResult,
    ScoringConstants,
    ScoringWeights,
    gaussian_score,
    threshold_score,
    range_score,
)
from .feedback import (
    FeedbackGenerator,
    FeedbackReport,
    FeedbackRule,
    DimensionFeedback,
    RULES,
)
from .drills import (
    Drill,
    Category,
    Equipment,
    Difficulty,
    DRILLS,
    DRILLS_BY_NAME,
    drills_for_dimension,
    drills_by_category,
    filter_drills,
)
from .coach import (
    AICoach,
    CoachingReport,
    DrillPlan,
    DrillPlanItem,
    ProgressSummary,
    ComparisonResult,
    BENCHMARKS,
)

__all__ = [
    # scoring
    "TechniqueScorer", "ScoreResult", "ScoringConstants", "ScoringWeights",
    "gaussian_score", "threshold_score", "range_score",
    # feedback
    "FeedbackGenerator", "FeedbackReport", "FeedbackRule", "DimensionFeedback",
    "RULES",
    # drills
    "Drill", "Category", "Equipment", "Difficulty", "DRILLS", "DRILLS_BY_NAME",
    "drills_for_dimension", "drills_by_category", "filter_drills",
    # coach
    "AICoach", "CoachingReport", "DrillPlan", "DrillPlanItem",
    "ProgressSummary", "ComparisonResult", "BENCHMARKS",
]
