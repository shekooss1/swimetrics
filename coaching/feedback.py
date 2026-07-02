"""
Feedback Generation
-------------------
Turns a `ScoreResult` (and the raw biomechanics features behind it) into
structured, actionable coaching feedback.

Design: a small rule engine. Each `FeedbackRule` carries a predicate over the
feature dict plus score context, and a payload (observation / diagnosis /
coaching cue / drill name). Rules fire independently; fired rules are ranked by
impact (score deficit x dimension weight) to surface the top priorities.

This keeps coaching logic declarative and extensible — add a rule, not a string.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from .scorer import ScoreResult, ScoringWeights, ScoringConstants
from .drills import DRILLS_BY_NAME

# Score above which a dimension is considered a strength worth praising.
POSITIVE_THRESHOLD = 75.0
# Score below which a dimension is flagged as needing work.
DEFICIT_THRESHOLD = 70.0
MAX_PRIORITY_ISSUES = 3


# ---------------------------------------------------------------------------
# Feedback data classes
# ---------------------------------------------------------------------------

@dataclass
class DimensionFeedback:
    observation: str        # what was seen ("hips dropping below the line")
    diagnosis: str          # why it matters / root cause
    cue: str                # short actionable coaching cue
    drill_name: str         # recommended drill (key into DRILLS_BY_NAME)
    score: float = 0.0


@dataclass
class FeedbackReport:
    priority_issues: List[str]
    per_dimension: Dict[str, DimensionFeedback]
    positive_notes: List[str]
    session_summary: str


# ---------------------------------------------------------------------------
# Rule definition
# ---------------------------------------------------------------------------

@dataclass
class FeedbackRule:
    key: str
    dimension: str                                   # which score dimension it maps to
    # condition receives (features, scores) and returns True when the fault is present.
    condition: Callable[[Dict[str, float], ScoreResult], bool]
    observation: str
    diagnosis: str
    cue: str
    drill_name: str

    def fires(self, features: Dict[str, float], scores: ScoreResult) -> bool:
        try:
            return bool(self.condition(features, scores))
        except Exception:
            return False  # missing feature → rule simply doesn't fire


def _feat(f: Dict[str, float], key: str, default: float) -> float:
    v = f.get(key)
    return float(v) if v is not None else float(default)


# ---------------------------------------------------------------------------
# Rule library
# ---------------------------------------------------------------------------
# Thresholds intentionally mirror ScoringConstants so feedback and scoring agree.
_C = ScoringConstants()

RULES: List[FeedbackRule] = [
    # --- Head position --------------------------------------------------
    FeedbackRule(
        "head_high", "streamline",
        lambda f, s: _feat(f, "head_pitch_deg", 0.0) > 12.0,
        observation="Head is lifted, breaking the line at the neck.",
        diagnosis="A raised head drops the hips and adds frontal drag, "
                  "scrubbing speed off every metre.",
        cue="Hide your head between your arms and look straight down.",
        drill_name="Superman Float",
    ),
    # --- Streamline break at hips --------------------------------------
    FeedbackRule(
        "hip_drop", "streamline",
        lambda f, s: _feat(f, "torso_arm_angle_deg",
                           _C.streamline_torso_arm_optimal_deg)
                     < _C.streamline_torso_arm_optimal_deg - 20.0,
        observation="The body line bends at the hips during the glide.",
        diagnosis="A piked or sagging hip line greatly increases drag and "
                  "wastes the speed earned off the wall.",
        cue="Squeeze glutes and press the chest to flatten one long line.",
        drill_name="Streamline Glide Holds",
    ),
    FeedbackRule(
        "shoulder_unlevel", "streamline",
        lambda f, s: abs(_feat(f, "shoulder_alignment_deg", 0.0)) > 10.0,
        observation="Shoulders are rolling unlevel through the glide.",
        diagnosis="Asymmetric shoulders twist the torso and create a "
                  "snaking path that lengthens the swim.",
        cue="Stack hands and keep both shoulders pressed evenly forward.",
        drill_name="Streamline Kick on Side",
    ),
    # --- Knee over-bend -------------------------------------------------
    FeedbackRule(
        "knee_overbend", "kick",
        lambda f, s: _feat(f, "knee_bend_peak_deg",
                           _C.knee_bend_limit_deg) > _C.knee_bend_limit_deg,
        observation="Knees bend excessively at the bottom of the kick.",
        diagnosis="Over-bending turns the dolphin kick into a bicycle motion, "
                  "stalling fin propulsion and adding drag.",
        cue="Kick from the hips with long legs; let the fin do the whipping.",
        drill_name="Knee-Tap Kick Check",
    ),
    # --- Monofin amplitude too small -----------------------------------
    FeedbackRule(
        "amplitude_small", "kick",
        lambda f, s: _feat(f, "kick_amplitude_norm",
                           _C.kick_amplitude_optimal)
                     < _C.kick_amplitude_optimal - _C.kick_amplitude_tol,
        observation="Kick amplitude is shallow; the fin barely sweeps.",
        diagnosis="A small amplitude leaves propulsive surface unused, capping "
                  "top speed.",
        cue="Make a bigger, slower arc with the fin from hips to toes.",
        drill_name="Vertical Monofin Kicking",
    ),
    # --- Monofin amplitude too large -----------------------------------
    FeedbackRule(
        "amplitude_large", "kick",
        lambda f, s: _feat(f, "kick_amplitude_norm",
                           _C.kick_amplitude_optimal)
                     > _C.kick_amplitude_optimal + _C.kick_amplitude_tol,
        observation="Kick amplitude is oversized and slow.",
        diagnosis="Too large a sweep drops cadence and creates separation drag "
                  "at the extremes of the kick.",
        cue="Tighten the kick range and lift your tempo.",
        drill_name="Tempo Trainer Kick",
    ),
    # --- Undulation starting at shoulders vs hips ----------------------
    FeedbackRule(
        "wave_from_shoulders", "undulation",
        lambda f, s: _feat(f, "undulation_origin",
                           _C.undulation_origin_optimal) < 0.5,
        observation="The body wave is initiated from the shoulders.",
        diagnosis="A shoulder-led wave dissipates before reaching the fin, "
                  "wasting energy in the upper body.",
        cue="Start the wave at the hips and let it roll down to the fin.",
        drill_name="Hip-Initiated Body Wave",
    ),
    FeedbackRule(
        "wave_incoherent", "undulation",
        lambda f, s: _feat(f, "wave_phase_coherence", 1.0)
                     < 1.0 - _C.phase_coherence_tol,
        observation="The undulation breaks up rather than propagating cleanly.",
        diagnosis="Poor phase coherence means segments fire out of sequence, "
                  "cancelling propulsion.",
        cue="Move in sequence: shoulders, hips, knees, fin — one ripple.",
        drill_name="Segmented Wave Count",
    ),
    # --- Kick asymmetry -------------------------------------------------
    FeedbackRule(
        "kick_asymmetry", "kick",
        lambda f, s: abs(_feat(f, "kick_symmetry", 0.0)) > _C.kick_symmetry_tol,
        observation="Left and right kick effort are noticeably uneven.",
        diagnosis="Asymmetric kicking pushes the body off-line and loads one "
                  "leg, inviting fatigue and a curved path.",
        cue="Feel both legs reaching the same depth with equal snap.",
        drill_name="Bi-Fin Symmetry Kick",
    ),
    # --- Entry angle on start ------------------------------------------
    FeedbackRule(
        "entry_steep", "start",
        lambda f, s: _feat(f, "entry_angle_deg", _C.entry_angle_optimal_deg)
                     > _C.entry_angle_optimal_deg + _C.entry_angle_tol_deg,
        observation="Entry into the water is too steep.",
        diagnosis="A steep entry sends momentum downward and forces a long "
                  "climb back to depth, killing start speed.",
        cue="Aim through one hole — reach long and flatten the entry line.",
        drill_name="Block Start Entries",
    ),
    FeedbackRule(
        "takeoff_flat_or_high", "start",
        lambda f, s: not (_C.takeoff_angle_low_deg
                          <= _feat(f, "takeoff_angle_deg",
                                   _C.takeoff_angle_low_deg)
                          <= _C.takeoff_angle_high_deg),
        observation="Takeoff trajectory is outside the optimal 15-20 degree band.",
        diagnosis="Too high wastes time airborne; too flat sacrifices distance "
                  "— both cost the start.",
        cue="Drive forward and slightly down, not up off the block.",
        drill_name="Takeoff Angle Box Jumps (Dry)",
    ),
    # --- Breakout too short --------------------------------------------
    FeedbackRule(
        "breakout_short", "start",
        lambda f, s: _feat(f, "breakout_distance_m",
                           _C.breakout_distance_optimal_m)
                     < _C.breakout_distance_optimal_m - _C.breakout_distance_tol_m,
        observation="Surfacing happens early; the breakout is short.",
        diagnosis="The underwater phase is the fastest part of the race — "
                  "surfacing early forfeits free speed.",
        cue="Hold the streamline and ride the underwater dolphin further.",
        drill_name="Streamline Entry + Breakout",
    ),
    # --- Turn faults ----------------------------------------------------
    FeedbackRule(
        "slow_wall_contact", "turn",
        lambda f, s: _feat(f, "wall_contact_time_s", _C.wall_contact_optimal_s)
                     > _C.wall_contact_optimal_s + 2 * _C.wall_contact_tol_s,
        observation="Feet linger on the wall during the turn.",
        diagnosis="Long wall contact bleeds momentum and time at every turn.",
        cue="Plant and explode — feet leave the wall the instant they touch.",
        drill_name="Fast-Feet Wall Turns",
    ),
    FeedbackRule(
        "weak_pushoff", "turn",
        lambda f, s: _feat(f, "pushoff_velocity_ms", _C.pushoff_velocity_optimal_ms)
                     < _C.pushoff_velocity_optimal_ms - _C.pushoff_velocity_tol_ms,
        observation="Push-off velocity off the wall is low.",
        diagnosis="A weak push gives away the speed advantage a turn should "
                  "create.",
        cue="Push into an already-tight streamline with full leg drive.",
        drill_name="Push-Off Velocity Turns",
    ),
    # --- Race faults ----------------------------------------------------
    FeedbackRule(
        "speed_decay", "race",
        lambda f, s: _feat(f, "speed_decay_pct", 0.0) > _C.speed_decay_limit_pct,
        observation="Speed drops markedly over the back half of the race.",
        diagnosis="Excess decay points to pacing or conditioning gaps that "
                  "cost the finish.",
        cue="Hold kick amplitude as cadence rises — finish, don't fade.",
        drill_name="Tempo Trainer Kick",
    ),
    FeedbackRule(
        "stroke_inconsistent", "race",
        lambda f, s: _feat(f, "stroke_rate_cv", 0.0) > _C.stroke_rate_cv_limit,
        observation="Kick/stroke rate is inconsistent across the race.",
        diagnosis="Rate variability disrupts rhythm and efficiency.",
        cue="Lock a repeatable cadence and let speed come from amplitude.",
        drill_name="Tempo Trainer Kick",
    ),
]


# ---------------------------------------------------------------------------
# Feedback generator
# ---------------------------------------------------------------------------

class FeedbackGenerator:
    """Runs the rule engine over features + scores to build a FeedbackReport."""

    def __init__(
        self,
        rules: Optional[List[FeedbackRule]] = None,
        weights: Optional[ScoringWeights] = None,
    ):
        self.rules = rules or RULES
        self.weights = weights or ScoringWeights()

    def generate(
        self, features: Dict[str, float], scores: ScoreResult
    ) -> FeedbackReport:
        score_map = scores.as_dict()
        fired = [r for r in self.rules if r.fires(features, scores)]

        # Per-dimension: keep the most impactful fired rule per dimension.
        per_dim: Dict[str, DimensionFeedback] = {}
        impact: Dict[str, float] = {}
        for r in fired:
            dim_score = score_map.get(r.dimension, 60.0)
            w = self.weights.overall.get(r.dimension, 0.1)
            # Impact = how far below "perfect" x how much the dimension counts.
            rule_impact = (100.0 - dim_score) * w
            if r.dimension not in impact or rule_impact > impact[r.dimension]:
                impact[r.dimension] = rule_impact
                per_dim[r.dimension] = DimensionFeedback(
                    observation=r.observation,
                    diagnosis=r.diagnosis,
                    cue=r.cue,
                    drill_name=r.drill_name,
                    score=round(dim_score, 1),
                )

        priority_issues = self._priorities(per_dim, impact)
        positive_notes = self._positives(score_map)
        summary = self._summary(score_map, priority_issues, positive_notes)

        return FeedbackReport(
            priority_issues=priority_issues,
            per_dimension=per_dim,
            positive_notes=positive_notes,
            session_summary=summary,
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _priorities(
        per_dim: Dict[str, DimensionFeedback], impact: Dict[str, float]
    ) -> List[str]:
        ranked = sorted(impact.items(), key=lambda kv: kv[1], reverse=True)
        out: List[str] = []
        for dim, _ in ranked[:MAX_PRIORITY_ISSUES]:
            fb = per_dim[dim]
            out.append(f"{dim.capitalize()}: {fb.observation} -> {fb.cue}")
        return out

    @staticmethod
    def _positives(score_map: Dict[str, float]) -> List[str]:
        labels = {
            "streamline": "Streamline is tight and low-drag.",
            "kick": "Kick is powerful and well-shaped.",
            "undulation": "Body wave propagates cleanly from the hips.",
            "start": "Start is sharp and well-angled.",
            "turn": "Turns are fast and explosive.",
            "race": "Pacing and rate are well controlled.",
        }
        return [labels[d] for d, sc in score_map.items()
                if d != "overall" and sc > POSITIVE_THRESHOLD and d in labels]

    @staticmethod
    def _summary(
        score_map: Dict[str, float],
        priorities: List[str],
        positives: List[str],
    ) -> str:
        overall = score_map.get("overall", 0.0)
        band = ("excellent" if overall >= 85 else
                "strong" if overall >= 75 else
                "developing" if overall >= 60 else
                "early-stage")
        parts = [f"Overall technique is {band} ({overall:.0f}/100)."]
        if positives:
            parts.append("Strengths: " + positives[0].lower().rstrip("."))
        if priorities:
            top = priorities[0].split("->")[0].strip().rstrip(".")
            parts.append(f"Top focus: {top.lower()}.")
        else:
            parts.append("No major faults flagged this session.")
        return " ".join(parts)
