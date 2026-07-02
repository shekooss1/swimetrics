"""
Race Coach
==========
The "strong AI assist" layer: turns a RaceData (and optional pose-derived
biomechanics features) into a complete, stroke-aware coaching package —
technique scores, prioritised faults, targeted drills, a benchmark comparison
and a plain-language summary.

This is what the GUI shows and the PDF embeds. It reuses the existing scoring /
feedback / drill engine and adds race-awareness + stroke-aware drill picking.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from race.events import RaceData, Stroke
from race.analysis import race_quality_features

from .scorer import TechniqueScorer, ScoringWeights
from .feedback import FeedbackGenerator, DEFICIT_THRESHOLD
from .drills import filter_drills, Difficulty, Drill
from .coach import AICoach, BENCHMARKS


# race.events.Stroke  ->  drill stroke tag
_STROKE_TAG = {
    Stroke.FREESTYLE: "free",
    Stroke.BACKSTROKE: "back",
    Stroke.BREASTSTROKE: "breast",
    Stroke.BUTTERFLY: "fly",
    Stroke.MONOFIN: "monofin",
    Stroke.BIFINS: "bifins",
    Stroke.MEDLEY: None,        # all strokes
}

# Default benchmark per discipline.
_DEFAULT_BENCHMARK = {True: "elite_bf", False: "national_avg"}  # keyed by is_fin

# Which feature keys substantively inform each scored dimension. A dimension is
# only reported when at least one of its features is present (otherwise the
# scorer would read "missing" as "optimal" and inflate the score to ~100).
DIMENSION_FEATURES = {
    "streamline": ["torso_arm_angle_deg", "hip_width_symmetry", "shoulder_alignment_deg"],
    "kick": ["kick_amplitude_norm", "kick_frequency_hz", "knee_bend_peak_deg", "kick_symmetry"],
    "undulation": ["wave_phase_coherence", "undulation_origin"],
    "start": ["reaction_time_s", "takeoff_angle_deg", "entry_angle_deg", "breakout_distance_m"],
    "turn": ["wall_contact_time_s", "pushoff_velocity_ms", "turn_breakout_streamline"],
    "race": ["stroke_rate_cv", "speed_decay_pct", "pacing_consistency"],
}


def assessed_dimensions(feats: dict) -> list:
    """Dimensions with at least one supporting feature present."""
    return [dim for dim, keys in DIMENSION_FEATURES.items()
            if any(k in feats for k in keys)]



def stroke_tag(stroke: Stroke) -> Optional[str]:
    return _STROKE_TAG.get(stroke)


def _drill_dict(drill: Drill, rationale: str) -> Dict:
    return {
        "name": drill.name,
        "rationale": rationale,
        "cue": drill.video_cue,
        "category": drill.category.value,
        "equipment": drill.equipment.value,
        "difficulty": drill.difficulty.value,
        "reps": drill.reps_or_duration,
        "targets": list(drill.targets),
        "strokes": list(drill.strokes),
    }


def pick_drills(
    weak_dimensions: List[str],
    stroke: Stroke,
    difficulty: Optional[Difficulty] = None,
    per_dimension: int = 2,
    max_total: int = 6,
) -> List[Dict]:
    """Stroke-aware drill picks for the weakest dimensions (worst first)."""
    tag = stroke_tag(stroke)
    out: List[Dict] = []
    used = set()
    for dim, score in weak_dimensions:
        # Prefer the requested difficulty + this stroke; relax gracefully.
        candidates: List[Drill] = []
        for diff in (difficulty, None):
            for strk in (tag, None):
                candidates = filter_drills(dimension=dim, difficulty=diff, stroke=strk)
                if candidates:
                    break
            if candidates:
                break
        picked = 0
        for d in candidates:
            if d.name in used:
                continue
            out.append(_drill_dict(d, f"Targets {dim} (score {score:.0f}/100)."))
            used.add(d.name)
            picked += 1
            if picked >= per_dimension or len(out) >= max_total:
                break
        if len(out) >= max_total:
            break
    return out


def build_coaching(
    race: RaceData,
    pose_features: Optional[Dict[str, float]] = None,
    benchmark: Optional[str] = None,
    difficulty: Optional[Difficulty] = None,
    weights: Optional[ScoringWeights] = None,
) -> Dict:
    """
    Full coaching package for one race.

    pose_features : optional biomechanics features from the pose pipeline
                    (streamline/kick/undulation angles etc.). When absent, only
                    the race + start/turn dimensions are strongly informed and
                    the rest fall back to neutral.
    """
    weights = weights or ScoringWeights()
    feats: Dict[str, float] = {}
    if pose_features:
        feats.update(pose_features)
    feats.update(race_quality_features(race))   # race features take precedence

    scorer = TechniqueScorer(weights=weights)
    scores = scorer.score(feats)
    fb = FeedbackGenerator(weights=weights).generate(feats, scores)

    assessed = assessed_dimensions(feats)
    full_map = scores.as_dict()
    # Only report dimensions we actually measured.
    score_map = {d: full_map[d] for d in assessed}
    # Recompute overall as the weighted mean over assessed dimensions only.
    if assessed:
        ow = weights.overall
        wsum = sum(ow.get(d, 0.0) for d in assessed) or 1.0
        score_map["overall"] = round(
            sum(full_map[d] * ow.get(d, 0.0) for d in assessed) / wsum, 1)

    weak = sorted(((d, s) for d, s in score_map.items()
                   if d != "overall" and s < DEFICIT_THRESHOLD),
                  key=lambda kv: kv[1])
    if not weak:
        weak = sorted(((d, s) for d, s in score_map.items() if d != "overall"),
                      key=lambda kv: kv[1])[:2]

    drills = pick_drills(weak, race.config.stroke, difficulty=difficulty)

    # Build honest summary / positives / priorities from assessed dims only.
    _LABELS = {
        "streamline": "streamline is tight and low-drag",
        "kick": "kick is powerful and well-shaped",
        "undulation": "the body wave propagates cleanly from the hips",
        "start": "the start is sharp and well-angled",
        "turn": "turns are fast and explosive",
        "race": "pacing and rate are well controlled",
    }
    assessed_only = {d: v for d, v in score_map.items() if d != "overall"}
    overall = score_map.get("overall", 0.0)
    band = ("excellent" if overall >= 85 else "strong" if overall >= 75 else
            "developing" if overall >= 60 else "early-stage")
    positives = [_LABELS[d].capitalize() + "." for d, v in assessed_only.items()
                 if v > 75 and d in _LABELS]
    priorities = [pi for pi in fb.priority_issues
                  if pi.split(":")[0].strip().lower() in assessed_only]
    parts = [f"Assessed dimensions ({', '.join(assessed_only)}) average "
             f"{overall:.0f}/100 — {band}."]
    if positives:
        parts.append("Strength: " + positives[0].rstrip("."). lower() + ".")
    if priorities:
        parts.append("Top focus: " + priorities[0].split("->")[0].split(":", 1)[1].strip().rstrip(".").lower() + ".")
    if pose_features is None:
        parts.append("Add video pose analysis to score streamline, kick, "
                     "undulation and turn technique.")
    summary = " ".join(parts)

    bench = benchmark or _DEFAULT_BENCHMARK[race.config.stroke.is_finswimming]
    comparison = None
    if bench in BENCHMARKS:
        comparison = AICoach().compare_to_benchmark_scores(scores, bench).__dict__

    return {
        "scores": {k: round(v, 1) for k, v in score_map.items()},
        "not_assessed": [d for d in DIMENSION_FEATURES if d not in assessed],
        "priority_issues": priorities,
        "positive_notes": positives,
        "drills": drills,
        "summary": summary,
        "benchmark": comparison,
        "features_used": feats,
        "score_breakdown": scores.breakdown,
    }
