"""
AI Coach Orchestrator
---------------------
Top-level coaching interface. Combines the scorer, feedback rule engine and
drill database into one object, and adds the longitudinal features a coach
needs: session-over-session progress deltas, trend/plateau detection, drill-plan
generation, and benchmarking against elite/national references.

Pure-Python, no heavy deps — safe to import anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from .scorer import TechniqueScorer, ScoreResult, ScoringWeights, ScoringConstants
from .feedback import FeedbackGenerator, FeedbackReport
from .drills import (
    Drill, Difficulty, Equipment, Category,
    filter_drills, drills_for_dimension, DRILLS_BY_NAME,
)

# Benchmark reference profiles: dimension -> target score.
# sf = surface (bi-fins/swimmer-style), bf = bi-fins, plus a national average.
BENCHMARKS: Dict[str, Dict[str, float]] = {
    "elite_sf": {
        "streamline": 92, "kick": 94, "undulation": 90,
        "start": 90, "turn": 91, "race": 92, "overall": 92,
    },
    "elite_bf": {
        "streamline": 90, "kick": 91, "undulation": 88,
        "start": 89, "turn": 90, "race": 90, "overall": 90,
    },
    "national_avg": {
        "streamline": 78, "kick": 80, "undulation": 75,
        "start": 76, "turn": 77, "race": 78, "overall": 77,
    },
}

# Progress-trend thresholds (points per session).
IMPROVING_DELTA = 1.5
DECLINING_DELTA = -1.5
PLATEAU_BAND = 1.0           # |slope| under this over the window = plateau
PLATEAU_MIN_SESSIONS = 3

# Drill-plan budgeting.
DEFAULT_DRILL_MINUTES = 8    # assumed time cost per drill block
WARMUP_MINUTES = 10
COOLDOWN_MINUTES = 5


# ---------------------------------------------------------------------------
# Result containers
# ---------------------------------------------------------------------------

@dataclass
class DrillPlanItem:
    drill: Drill
    rationale: str            # which weakness it addresses
    est_minutes: int


@dataclass
class DrillPlan:
    items: List[DrillPlanItem]
    total_minutes: int
    session_length_min: int

    def drill_names(self) -> List[str]:
        return [i.drill.name for i in self.items]


@dataclass
class ProgressSummary:
    per_dimension_slope: Dict[str, float]    # avg pts change per session
    trends: Dict[str, str]                    # "improving"|"declining"|"plateau"|"stable"
    plateaued_dimensions: List[str]
    fastest_improving: Optional[str]
    sessions_analysed: int


@dataclass
class ComparisonResult:
    benchmark: str
    gaps: Dict[str, float]                    # benchmark - athlete (positive = behind)
    closest_dimension: Optional[str]
    largest_gap_dimension: Optional[str]
    pct_of_benchmark: float                   # athlete overall / benchmark overall


@dataclass
class CoachingReport:
    timestamp: str
    scores: ScoreResult
    feedback: FeedbackReport
    drill_plan: Optional[DrillPlan]
    progress_delta: Dict[str, float]          # vs previous session (empty if none)
    benchmark: Optional[ComparisonResult] = None


# ---------------------------------------------------------------------------
# AICoach
# ---------------------------------------------------------------------------

class AICoach:
    """Single entry point combining scoring, feedback and drill planning."""

    def __init__(
        self,
        scorer: Optional[TechniqueScorer] = None,
        feedback: Optional[FeedbackGenerator] = None,
        weights: Optional[ScoringWeights] = None,
    ):
        self.weights = weights or ScoringWeights()
        self.scorer = scorer or TechniqueScorer(weights=self.weights)
        self.feedback = feedback or FeedbackGenerator(weights=self.weights)

    # ------------------------------------------------------------------
    # Primary analysis
    # ------------------------------------------------------------------

    def analyze_session(
        self,
        biomechanics_features: Dict[str, float],
        athlete_history: Optional[List[Dict]] = None,
        session_length_min: int = 60,
        benchmark: Optional[str] = None,
        default_difficulty: Difficulty = Difficulty.INTERMEDIATE,
    ) -> CoachingReport:
        """
        Score one session, generate feedback + a drill plan, and compute the
        delta versus the previous session in `athlete_history`.

        athlete_history entries are expected to be dicts containing a
        "scores" mapping (as produced by ScoreResult.as_dict()).
        """
        scores = self.scorer.score(biomechanics_features)
        report_fb = self.feedback.generate(biomechanics_features, scores)

        progress_delta = self._delta_vs_last(scores, athlete_history)

        # Build a default drill plan immediately so the report is self-contained.
        plan = self.generate_drill_plan(
            CoachingReport(
                timestamp="", scores=scores, feedback=report_fb,
                drill_plan=None, progress_delta=progress_delta,
            ),
            session_length_min,
            difficulty=default_difficulty,
        )

        comparison = (
            self.compare_to_benchmark_scores(scores, benchmark)
            if benchmark else None
        )

        return CoachingReport(
            timestamp=datetime.utcnow().isoformat(timespec="seconds"),
            scores=scores,
            feedback=report_fb,
            drill_plan=plan,
            progress_delta=progress_delta,
            benchmark=comparison,
        )

    # ------------------------------------------------------------------
    # Drill plan
    # ------------------------------------------------------------------

    def generate_drill_plan(
        self,
        report: CoachingReport,
        session_length_min: int,
        difficulty: Difficulty = Difficulty.INTERMEDIATE,
        equipment: Optional[Equipment] = None,
    ) -> DrillPlan:
        """
        Pick drills targeting the weakest dimensions, fitting within the
        available pool time (after warmup/cooldown). Weakest dimension gets
        priority and may receive more than one drill.
        """
        budget = max(0, session_length_min - WARMUP_MINUTES - COOLDOWN_MINUTES)
        max_drills = max(1, budget // DEFAULT_DRILL_MINUTES)

        # Rank dimensions worst-first by score (skip "overall").
        ranked = sorted(
            ((d, s) for d, s in report.scores.as_dict().items() if d != "overall"),
            key=lambda kv: kv[1],
        )

        items: List[DrillPlanItem] = []
        used: set[str] = set()
        for dim, sc in ranked:
            if len(items) >= max_drills:
                break
            candidates = self._select_drills(dim, difficulty, equipment)
            for drill in candidates:
                if drill.name in used:
                    continue
                items.append(DrillPlanItem(
                    drill=drill,
                    rationale=f"Targets {dim} (current score {sc:.0f}/100).",
                    est_minutes=DEFAULT_DRILL_MINUTES,
                ))
                used.add(drill.name)
                break  # one drill per dimension on the first pass
            if len(items) >= max_drills:
                break

        total = WARMUP_MINUTES + COOLDOWN_MINUTES + sum(i.est_minutes for i in items)
        return DrillPlan(items, total, session_length_min)

    def _select_drills(
        self,
        dimension: str,
        difficulty: Difficulty,
        equipment: Optional[Equipment],
    ) -> List[Drill]:
        # Prefer exact difficulty + equipment; relax gracefully if none match.
        for diff in (difficulty, None):
            res = filter_drills(dimension=dimension, difficulty=diff, equipment=equipment)
            if res:
                return res
        return drills_for_dimension(dimension)

    # ------------------------------------------------------------------
    # Progress tracking
    # ------------------------------------------------------------------

    def track_progress(
        self, history: List[CoachingReport]
    ) -> ProgressSummary:
        """
        Detect per-dimension trends across a sequence of reports (oldest→newest):
        improving, declining, plateau, or stable, using a simple least-squares
        slope in points-per-session.
        """
        if len(history) < 2:
            return ProgressSummary({}, {}, [], None, len(history))

        dims = [d for d in history[-1].scores.as_dict() if d != "overall"]
        dims.append("overall")
        slopes: Dict[str, float] = {}
        trends: Dict[str, str] = {}
        plateaued: List[str] = []

        for dim in dims:
            series = [r.scores.as_dict().get(dim, 0.0) for r in history]
            slope = _lsq_slope(series)
            slopes[dim] = round(slope, 2)

            if slope >= IMPROVING_DELTA:
                trends[dim] = "improving"
            elif slope <= DECLINING_DELTA:
                trends[dim] = "declining"
            elif (abs(slope) < PLATEAU_BAND
                  and len(series) >= PLATEAU_MIN_SESSIONS):
                trends[dim] = "plateau"
                plateaued.append(dim)
            else:
                trends[dim] = "stable"

        # Fastest improver among the technique dimensions (exclude overall).
        tech = {d: s for d, s in slopes.items() if d != "overall"}
        fastest = max(tech, key=tech.get) if tech and max(tech.values()) > 0 else None

        return ProgressSummary(slopes, trends, plateaued, fastest, len(history))

    # ------------------------------------------------------------------
    # Benchmarking
    # ------------------------------------------------------------------

    def compare_to_benchmark(
        self, report: CoachingReport, benchmark: str
    ) -> ComparisonResult:
        return self.compare_to_benchmark_scores(report.scores, benchmark)

    def compare_to_benchmark_scores(
        self, scores: ScoreResult, benchmark: str
    ) -> ComparisonResult:
        if benchmark not in BENCHMARKS:
            raise ValueError(
                f"Unknown benchmark {benchmark!r}; choose from {list(BENCHMARKS)}"
            )
        ref = BENCHMARKS[benchmark]
        athlete = scores.as_dict()
        gaps = {d: round(ref[d] - athlete.get(d, 0.0), 1)
                for d in ref if d != "overall"}

        closest = min(gaps, key=gaps.get) if gaps else None
        largest = max(gaps, key=gaps.get) if gaps else None
        pct = (athlete.get("overall", 0.0) / ref["overall"] * 100.0
               if ref["overall"] else 0.0)

        return ComparisonResult(
            benchmark=benchmark,
            gaps=gaps,
            closest_dimension=closest,
            largest_gap_dimension=largest,
            pct_of_benchmark=round(pct, 1),
        )

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @staticmethod
    def _delta_vs_last(
        scores: ScoreResult, history: Optional[List[Dict]]
    ) -> Dict[str, float]:
        if not history:
            return {}
        last = history[-1]
        last_scores = last.get("scores", {}) if isinstance(last, dict) else {}
        cur = scores.as_dict()
        return {d: round(cur[d] - last_scores.get(d, cur[d]), 1) for d in cur}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _lsq_slope(y: List[float]) -> float:
    """Least-squares slope of y against index 0..n-1 (points per session)."""
    n = len(y)
    if n < 2:
        return 0.0
    xs = list(range(n))
    mean_x = sum(xs) / n
    mean_y = sum(y) / n
    num = sum((xs[i] - mean_x) * (y[i] - mean_y) for i in range(n))
    den = sum((x - mean_x) ** 2 for x in xs)
    return num / den if den else 0.0
