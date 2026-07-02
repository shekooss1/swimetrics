"""
Technique Scoring Engine
------------------------
Converts biomechanics features (extracted from a pose sequence) into 0-100
scores across six technique dimensions plus a weighted overall score.

Two scoring primitives are used:
  * gaussian_score   — peaks at the biomechanically optimal value and decays
                       symmetrically away from it (good for "target" quantities
                       like takeoff angle, kick amplitude).
  * threshold_score  — linear penalty once a value crosses a biomechanical
                       limit (good for one-sided faults like knee over-bend).

All optima, tolerances, weights and limits are named constants / config fields
— no inline magic numbers. Missing features degrade gracefully to a neutral
sub-score rather than crashing.

Feature dictionary contract (all optional; absent → neutral):
  Streamline:  torso_arm_angle_deg, hip_width_symmetry, shoulder_alignment_deg
  Kick:        kick_amplitude_norm, kick_frequency_hz, knee_bend_peak_deg,
               kick_symmetry
  Undulation:  wave_phase_coherence, undulation_origin (0=shoulders..1=hips)
  Start:       reaction_time_s, takeoff_angle_deg, entry_angle_deg,
               breakout_distance_m
  Turn:        wall_contact_time_s, pushoff_velocity_ms, turn_breakout_streamline
  Race:        stroke_rate_cv, speed_decay_pct, pacing_consistency
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Optional

SCORE_MIN = 0.0
SCORE_MAX = 100.0
NEUTRAL_SCORE = 60.0   # used when a feature needed for a sub-score is missing


# ---------------------------------------------------------------------------
# Scoring primitives
# ---------------------------------------------------------------------------

def gaussian_score(value: float, optimal: float, tolerance: float) -> float:
    """
    Score peaking at `optimal`, decaying with a Gaussian of width `tolerance`.
    tolerance ≈ the deviation at which the score falls to ~60.
    """
    if tolerance <= 0:
        return SCORE_MAX if value == optimal else SCORE_MIN
    z = (value - optimal) / tolerance
    return float(SCORE_MAX * math.exp(-0.5 * z * z))


def threshold_score(
    value: float, limit: float, slope: float, exceed_above: bool = True
) -> float:
    """
    Full marks while on the good side of `limit`; linear penalty beyond it.
    `slope` = points lost per unit past the limit. If exceed_above, values
    above the limit are penalised (e.g. knee bend too large); else below.
    """
    over = (value - limit) if exceed_above else (limit - value)
    if over <= 0:
        return SCORE_MAX
    return _clamp(SCORE_MAX - slope * over)


def range_score(value: float, low: float, high: float, falloff: float) -> float:
    """Full marks inside [low, high]; Gaussian falloff outside the band."""
    if low <= value <= high:
        return SCORE_MAX
    nearest = low if value < low else high
    return gaussian_score(value, nearest, falloff)


def _clamp(x: float) -> float:
    return max(SCORE_MIN, min(SCORE_MAX, x))


# ---------------------------------------------------------------------------
# Biomechanical optima / limits (literature- and coaching-informed defaults)
# ---------------------------------------------------------------------------

@dataclass
class ScoringConstants:
    # --- Streamline -------------------------------------------------------
    streamline_torso_arm_optimal_deg: float = 180.0   # fully extended overhead
    streamline_torso_arm_tol_deg: float = 15.0
    shoulder_align_tol_deg: float = 8.0               # 0° = perfectly level
    hip_symmetry_tol: float = 0.10                    # 0 = perfectly symmetric

    # --- Kick -------------------------------------------------------------
    kick_amplitude_optimal: float = 0.45   # monofin vertical disp / body length
    kick_amplitude_tol: float = 0.15
    kick_freq_optimal_hz: float = 2.2      # elite dolphin-kick cadence band
    kick_freq_tol_hz: float = 0.6
    knee_bend_limit_deg: float = 120.0     # > this at peak = over-bend (penalty)
    knee_bend_slope: float = 1.2           # pts lost per degree past limit
    kick_symmetry_tol: float = 0.12        # 0 = identical L/R

    # --- Undulation -------------------------------------------------------
    # origin: 0 = wave starts at shoulders (bad), 1 = starts at hips (good)
    undulation_origin_optimal: float = 1.0
    undulation_origin_tol: float = 0.35
    phase_coherence_tol: float = 0.25      # 1 = perfectly propagating wave

    # --- Start ------------------------------------------------------------
    reaction_time_optimal_s: float = 0.65
    reaction_time_tol_s: float = 0.20
    takeoff_angle_low_deg: float = 15.0    # optimal takeoff band 15-20°
    takeoff_angle_high_deg: float = 20.0
    takeoff_falloff_deg: float = 8.0
    entry_angle_optimal_deg: float = 30.0  # clean low-splash entry
    entry_angle_tol_deg: float = 10.0
    breakout_distance_optimal_m: float = 12.0
    breakout_distance_tol_m: float = 3.0

    # --- Turn -------------------------------------------------------------
    wall_contact_optimal_s: float = 0.30
    wall_contact_tol_s: float = 0.12
    pushoff_velocity_optimal_ms: float = 2.8
    pushoff_velocity_tol_ms: float = 0.7
    turn_streamline_tol: float = 0.20      # 1 = perfect post-turn streamline

    # --- Race -------------------------------------------------------------
    stroke_rate_cv_limit: float = 0.08     # coeff. of variation; > = inconsistent
    stroke_rate_cv_slope: float = 400.0
    speed_decay_limit_pct: float = 8.0     # acceptable end-race slowdown
    speed_decay_slope: float = 6.0
    pacing_tol: float = 0.20               # 1 = perfectly even pacing


# ---------------------------------------------------------------------------
# Sub-component weights (configurable)
# ---------------------------------------------------------------------------

@dataclass
class ScoringWeights:
    streamline: Dict[str, float] = field(default_factory=lambda: {
        "torso_arm": 0.45, "hip_symmetry": 0.25, "shoulder_align": 0.30})
    kick: Dict[str, float] = field(default_factory=lambda: {
        "amplitude": 0.30, "frequency": 0.25, "knee_bend": 0.25, "symmetry": 0.20})
    undulation: Dict[str, float] = field(default_factory=lambda: {
        "origin": 0.55, "coherence": 0.45})
    start: Dict[str, float] = field(default_factory=lambda: {
        "reaction": 0.25, "takeoff": 0.30, "entry": 0.20, "breakout": 0.25})
    turn: Dict[str, float] = field(default_factory=lambda: {
        "contact": 0.30, "pushoff": 0.40, "streamline": 0.30})
    race: Dict[str, float] = field(default_factory=lambda: {
        "stroke_consistency": 0.35, "speed_decay": 0.35, "pacing": 0.30})

    # Weighting of each dimension into the overall score.
    overall: Dict[str, float] = field(default_factory=lambda: {
        "streamline": 0.20, "kick": 0.22, "undulation": 0.18,
        "start": 0.13, "turn": 0.12, "race": 0.15})


# ---------------------------------------------------------------------------
# Result container
# ---------------------------------------------------------------------------

@dataclass
class ScoreResult:
    streamline_score: float
    kick_score: float
    undulation_score: float
    start_score: float
    turn_score: float
    race_score: float
    overall_score: float
    # breakdown[dimension] -> {sub_component: score}; explains what drove each.
    breakdown: Dict[str, Dict[str, float]] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, float]:
        return {
            "streamline": self.streamline_score,
            "kick": self.kick_score,
            "undulation": self.undulation_score,
            "start": self.start_score,
            "turn": self.turn_score,
            "race": self.race_score,
            "overall": self.overall_score,
        }


# ---------------------------------------------------------------------------
# Scorer
# ---------------------------------------------------------------------------

class TechniqueScorer:
    """Maps a biomechanics feature dict to a `ScoreResult`."""

    def __init__(
        self,
        constants: Optional[ScoringConstants] = None,
        weights: Optional[ScoringWeights] = None,
    ):
        self.c = constants or ScoringConstants()
        self.w = weights or ScoringWeights()

    # ------------------------------------------------------------------

    def score(self, f: Dict[str, float]) -> ScoreResult:
        breakdown: Dict[str, Dict[str, float]] = {}

        streamline = self._streamline(f, breakdown)
        kick = self._kick(f, breakdown)
        undulation = self._undulation(f, breakdown)
        start = self._start(f, breakdown)
        turn = self._turn(f, breakdown)
        race = self._race(f, breakdown)

        dims = {"streamline": streamline, "kick": kick, "undulation": undulation,
                "start": start, "turn": turn, "race": race}
        overall = self._weighted(dims, self.w.overall)
        breakdown["overall"] = dict(dims)

        return ScoreResult(streamline, kick, undulation, start, turn, race,
                           round(overall, 1), breakdown)

    # ------------------------------------------------------------------
    # Dimension scorers
    # ------------------------------------------------------------------

    def _streamline(self, f, bd) -> float:
        c = self.c
        sub = {
            "torso_arm": gaussian_score(
                _get(f, "torso_arm_angle_deg", c.streamline_torso_arm_optimal_deg),
                c.streamline_torso_arm_optimal_deg, c.streamline_torso_arm_tol_deg),
            # hip_width_symmetry: 0 ideal → score against optimal 0.
            "hip_symmetry": gaussian_score(
                _get(f, "hip_width_symmetry", 0.0), 0.0, c.hip_symmetry_tol),
            "shoulder_align": gaussian_score(
                _get(f, "shoulder_alignment_deg", 0.0), 0.0, c.shoulder_align_tol_deg),
        }
        return self._finalise("streamline", sub, self.w.streamline, bd)

    def _kick(self, f, bd) -> float:
        c = self.c
        sub = {
            "amplitude": gaussian_score(
                _get(f, "kick_amplitude_norm", c.kick_amplitude_optimal),
                c.kick_amplitude_optimal, c.kick_amplitude_tol),
            "frequency": gaussian_score(
                _get(f, "kick_frequency_hz", c.kick_freq_optimal_hz),
                c.kick_freq_optimal_hz, c.kick_freq_tol_hz),
            # Knee over-bend kills propulsion — one-sided penalty above limit.
            "knee_bend": threshold_score(
                _get(f, "knee_bend_peak_deg", c.knee_bend_limit_deg),
                c.knee_bend_limit_deg, c.knee_bend_slope, exceed_above=True),
            "symmetry": gaussian_score(
                _get(f, "kick_symmetry", 0.0), 0.0, c.kick_symmetry_tol),
        }
        return self._finalise("kick", sub, self.w.kick, bd)

    def _undulation(self, f, bd) -> float:
        c = self.c
        sub = {
            "origin": gaussian_score(
                _get(f, "undulation_origin", c.undulation_origin_optimal),
                c.undulation_origin_optimal, c.undulation_origin_tol),
            "coherence": gaussian_score(
                _get(f, "wave_phase_coherence", 1.0), 1.0, c.phase_coherence_tol),
        }
        return self._finalise("undulation", sub, self.w.undulation, bd)

    def _start(self, f, bd) -> float:
        c = self.c
        sub = {
            "reaction": gaussian_score(
                _get(f, "reaction_time_s", c.reaction_time_optimal_s),
                c.reaction_time_optimal_s, c.reaction_time_tol_s),
            "takeoff": range_score(
                _get(f, "takeoff_angle_deg", c.takeoff_angle_low_deg),
                c.takeoff_angle_low_deg, c.takeoff_angle_high_deg, c.takeoff_falloff_deg),
            "entry": gaussian_score(
                _get(f, "entry_angle_deg", c.entry_angle_optimal_deg),
                c.entry_angle_optimal_deg, c.entry_angle_tol_deg),
            "breakout": gaussian_score(
                _get(f, "breakout_distance_m", c.breakout_distance_optimal_m),
                c.breakout_distance_optimal_m, c.breakout_distance_tol_m),
        }
        return self._finalise("start", sub, self.w.start, bd)

    def _turn(self, f, bd) -> float:
        c = self.c
        sub = {
            "contact": gaussian_score(
                _get(f, "wall_contact_time_s", c.wall_contact_optimal_s),
                c.wall_contact_optimal_s, c.wall_contact_tol_s),
            "pushoff": gaussian_score(
                _get(f, "pushoff_velocity_ms", c.pushoff_velocity_optimal_ms),
                c.pushoff_velocity_optimal_ms, c.pushoff_velocity_tol_ms),
            "streamline": gaussian_score(
                _get(f, "turn_breakout_streamline", 1.0), 1.0, c.turn_streamline_tol),
        }
        return self._finalise("turn", sub, self.w.turn, bd)

    def _race(self, f, bd) -> float:
        c = self.c
        sub = {
            "stroke_consistency": threshold_score(
                _get(f, "stroke_rate_cv", 0.0),
                c.stroke_rate_cv_limit, c.stroke_rate_cv_slope, exceed_above=True),
            "speed_decay": threshold_score(
                _get(f, "speed_decay_pct", 0.0),
                c.speed_decay_limit_pct, c.speed_decay_slope, exceed_above=True),
            "pacing": gaussian_score(
                _get(f, "pacing_consistency", 1.0), 1.0, c.pacing_tol),
        }
        return self._finalise("race", sub, self.w.race, bd)

    # ------------------------------------------------------------------

    def _finalise(self, name, sub, weights, bd) -> float:
        bd[name] = {k: round(v, 1) for k, v in sub.items()}
        return round(self._weighted(sub, weights), 1)

    @staticmethod
    def _weighted(sub: Dict[str, float], weights: Dict[str, float]) -> float:
        total_w = sum(weights.get(k, 0.0) for k in sub)
        if total_w == 0:
            return NEUTRAL_SCORE
        return sum(sub[k] * weights.get(k, 0.0) for k in sub) / total_w


def _get(f: Dict[str, float], key: str, neutral_value: float) -> float:
    """Fetch a feature, or substitute the value that yields a neutral score."""
    v = f.get(key)
    return float(v) if v is not None else float(neutral_value)
