#!/usr/bin/env python3
"""
Finswim Technique Coach
=======================
Turns the per-frame pose measurements produced by analyze_finswim.py into a
coaching report you can act on: a score per technique dimension, the specific
faults that pulled each score down, and matched drills from coaching/drills.py.

Design choices (so a coach can trust the numbers):
  * Camera-facing side only. In a side-on monofin shot the far arm/leg is hidden
    behind the body, so its keypoints are guesses. We score the side with the
    higher keypoint confidence and flag the other as "not assessed".
  * Every score states WHY (the measured angle and the target band).
  * Conservative: when a measurement is missing or low-confidence we leave that
    dimension unscored rather than inventing a flattering number.

Input contract (dict from analyze_finswim.py):
  {
    "detection_rate_pct": float,
    "kick_count": int, "kick_rate_per_min": float|None,
    "body_pitch": {"mean":float,"absmean":float,"std":float,"n":int},
    "fin_amplitude_torsolen": float|None,
    "angles": { "<label>": {"mean":..,"std":..,"p10":..,"p90":..,"n":..,"conf":..}, ... }
  }

Run standalone for a self-test:
    python coaching/finswim_coach.py
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

try:                                    # part of the coaching package
    from .drills import filter_drills, drills_for_dimension
except ImportError:                     # allow `python finswim_coach.py`
    from drills import filter_drills, drills_for_dimension


# --- small math helpers -----------------------------------------------------
def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def _lin(x: float, x0: float, s0: float, x1: float, s1: float) -> float:
    """Linear map of x from [x0,x1] onto score [s0,s1], clamped to the ends."""
    if x1 == x0:
        return s0
    t = _clamp((x - x0) / (x1 - x0), 0.0, 1.0)
    return s0 + t * (s1 - s0)


def _combine(parts: List[Tuple[Optional[float], float]]) -> Optional[float]:
    parts = [(s, w) for s, w in parts if s is not None]
    if not parts:
        return None
    wsum = sum(w for _, w in parts) or 1.0
    return sum(s * w for s, w in parts) / wsum


def _rating(score: Optional[float]) -> str:
    if score is None:
        return "n/a"
    return "good" if score >= 75 else "watch" if score >= 55 else "needs work"


# --- side selection ---------------------------------------------------------
def _best_side(angles: Dict[str, dict], left_lab: str, right_lab: str):
    """Return (label, stats) for the higher-confidence side, or None."""
    cands = []
    for lab in (left_lab, right_lab):
        s = angles.get(lab)
        if s and s.get("n", 0) >= 3 and s.get("conf", 0) >= 0.30:
            cands.append((lab, s))
    if not cands:
        return None
    cands.sort(key=lambda kv: kv[1].get("conf", 0.0), reverse=True)
    return cands[0]


# --- per-dimension scorers --------------------------------------------------
def _dim_streamline(m: Dict) -> Dict:
    """Arm extension overhead + how flat the body rides."""
    angles = m.get("angles", {})
    elbow = _best_side(angles, "L elbow", "R elbow")
    shoulder = _best_side(angles, "L shoulder", "R shoulder")
    pitch = m.get("body_pitch") or {}
    pitch_abs = pitch.get("absmean")

    arm_val = elbow[1]["mean"] if elbow else (shoulder[1]["mean"] if shoulder else None)
    arm_score = _lin(arm_val, 140, 20, 172, 100) if arm_val is not None else None

    pitch_score = None
    if pitch_abs is not None:
        if pitch_abs <= 6:
            pitch_score = 100.0
        elif pitch_abs <= 18:
            pitch_score = _lin(pitch_abs, 6, 90, 18, 45)
        else:
            pitch_score = _lin(pitch_abs, 18, 45, 32, 10)

    score = _combine([(arm_score, 0.5), (pitch_score, 0.5)])

    faults, why = [], []
    if arm_val is not None:
        why.append(f"arm line {arm_val:.0f}deg (target >=170)")
        if arm_val < 162:
            faults.append(f"Arms not fully locked overhead (elbow ~{arm_val:.0f}deg, want >=170deg) "
                          f"- bent arms widen the front profile and add drag.")
    if pitch_abs is not None:
        why.append(f"body tilt {pitch_abs:.0f}deg off flat (target <=8)")
        if pitch_abs > 12:
            faults.append(f"Body riding ~{pitch_abs:.0f}deg off horizontal - swimming slightly "
                          f"up/down-hill costs streamline.")
    return {"name": "streamline", "score": score, "rating": _rating(score),
            "why": "; ".join(why) or "no streamline keypoints", "faults": faults}


def _dim_kick(m: Dict) -> Dict:
    """Knee mechanics: monofin wants long legs with a whip, not knee cycling."""
    angles = m.get("angles", {})
    knee = _best_side(angles, "L knee", "R knee")
    kp10 = knee[1].get("p10") if knee else None      # most-bent point in the cycle
    rate = m.get("kick_rate_per_min")

    score, faults, why = None, [], []
    if kp10 is not None:
        if kp10 >= 150:
            score = _lin(kp10, 150, 100, 178, 82)    # ideal band; very stiff scores a touch less
        elif kp10 >= 135:
            score = _lin(kp10, 135, 80, 150, 100)
        elif kp10 >= 120:
            score = _lin(kp10, 120, 55, 135, 80)
        elif kp10 >= 105:
            score = _lin(kp10, 105, 35, 120, 55)
        else:
            score = _lin(kp10, 80, 15, 105, 35)
        why.append(f"peak knee bend {kp10:.0f}deg (cycling if <120, stiff if >175)")
        if kp10 < 125:
            faults.append(f"Knees over-bending on the kick (down to ~{kp10:.0f}deg) - you're "
                          f"pedalling/cycling instead of whipping the fin from the hips.")
        elif kp10 > 175:
            faults.append(f"Legs staying very straight (knee ~{kp10:.0f}deg) - little load on the "
                          f"fin; allow a touch more knee bend to snap it.")
    if rate:
        why.append(f"kick rate ~{rate:.0f}/min")
    return {"name": "kick", "score": score, "rating": _rating(score),
            "why": "; ".join(why) or "no leg keypoints", "faults": faults}


def _dim_undulation(m: Dict) -> Dict:
    """Body-wave amplitude from the fin's vertical travel (a proxy - flagged low-conf)."""
    amp = m.get("fin_amplitude_torsolen")
    score, faults, why = None, [], []
    if amp is not None:
        if amp < 0.15:
            score = _lin(amp, 0.05, 20, 0.15, 55)
            faults.append(f"Very small body wave (fin travel ~{amp:.2f} torso-lengths) - propulsion "
                          f"looks knee/ankle-driven; build the wave from the hips for more amplitude.")
        elif amp <= 0.35:
            score = _lin(amp, 0.15, 55, 0.35, 100)
        elif amp <= 0.55:
            score = 100.0
        elif amp <= 0.9:
            score = _lin(amp, 0.55, 100, 0.9, 60)
        else:
            score = _lin(amp, 0.9, 60, 1.3, 30)
            faults.append(f"Very large undulation (~{amp:.2f} torso-lengths) - big amplitude can leak "
                          f"energy; aim for a tighter, faster wave.")
        why.append(f"fin amplitude ~{amp:.2f} torso-len (proxy; target ~0.25-0.55)")
    return {"name": "undulation", "score": score, "rating": _rating(score),
            "why": "; ".join(why) or "fin amplitude not measured",
            "faults": faults, "low_confidence": True}


def _symmetry_notes(m: Dict) -> List[str]:
    angles = m.get("angles", {})
    out = []
    for l, r, nm in (("L knee", "R knee", "knee"),
                     ("L elbow", "R elbow", "elbow"),
                     ("L hip", "R hip", "hip")):
        ls, rs = angles.get(l), angles.get(r)
        if (ls and rs and ls.get("conf", 0) >= 0.40 and rs.get("conf", 0) >= 0.40
                and ls.get("n", 0) >= 3 and rs.get("n", 0) >= 3):
            diff = abs(ls["mean"] - rs["mean"])
            if diff >= 25:
                out.append(f"L/R {nm} differ by ~{diff:.0f}deg (L {ls['mean']:.0f}deg vs "
                           f"R {rs['mean']:.0f}deg) - possible asymmetry; confirm from a head-on "
                           f"or below-water angle.")
    if not out:
        out.append("Side-on view: the far-side arm/leg is hidden behind the body, so left/right "
                   "balance can't be measured from this clip. Film head-on or from below the lane "
                   "to assess symmetry.")
    return out


# --- public API -------------------------------------------------------------
def build_finswim_coaching(m: Dict) -> Dict:
    dims = [_dim_streamline(m), _dim_kick(m), _dim_undulation(m)]
    weights = {"streamline": 0.35, "kick": 0.40, "undulation": 0.25}

    scored = [(d["name"], d["score"]) for d in dims if d["score"] is not None]
    overall = None
    if scored:
        wsum = sum(weights[n] for n, _ in scored) or 1.0
        overall = round(sum(s * weights[n] for n, s in scored) / wsum, 1)
    band = (None if overall is None else
            "excellent" if overall >= 85 else "strong" if overall >= 72 else
            "developing" if overall >= 58 else "early-stage")

    order = sorted([d for d in dims if d["score"] is not None], key=lambda d: d["score"])
    faults = [f for d in order for f in d["faults"]]
    strengths = [f"{d['name'].capitalize()} is solid ({d['score']:.0f}/100)."
                 for d in dims if d["score"] is not None and d["score"] >= 78]

    weak = [d["name"] for d in order if d["score"] is not None and d["score"] < 72]
    drills, used = [], set()
    for dim in weak:
        cands = filter_drills(dimension=dim, stroke="monofin") or drills_for_dimension(dim)
        for dr in cands[:2]:
            if dr.name in used:
                continue
            used.add(dr.name)
            drills.append({"name": dr.name, "cue": dr.video_cue, "reps": dr.reps_or_duration,
                           "equipment": dr.equipment.value, "difficulty": dr.difficulty.value,
                           "category": dr.category.value, "targets": list(dr.targets),
                           "evidence": dr.evidence, "for": dim})

    det = m.get("detection_rate_pct")
    cnote = ("First-pass read from your trained model, camera-facing side only. Treat the numbers "
             "as directional, not lab-grade - the keypoints still wander a few pixels. More "
             "labelled frames of this pool/angle will tighten them.")
    if det is not None:
        cnote = f"Swimmer detected in {det:.0f}% of frames. " + cnote

    return {"overall_score": overall, "band": band,
            "dimensions": dims, "faults": faults, "strengths": strengths,
            "symmetry_notes": _symmetry_notes(m), "drills": drills,
            "confidence_note": cnote, "summary": _summary(overall, band, faults)}


def _summary(overall, band, faults) -> str:
    if overall is None:
        return "Not enough confident keypoints to score technique on this clip."
    s = [f"Technique {overall:.0f}/100 ({band}) on the camera-facing side."]
    s.append("Top fix: " + faults[0] if faults
             else "No major faults flagged - keep reinforcing the current shape.")
    return " ".join(s)


def render_report(r: Dict) -> str:
    L = ["# Finswim technique report\n"]
    if r["overall_score"] is not None:
        L.append(f"**Overall (visible side): {r['overall_score']:.0f}/100 - {r['band']}**\n")
    L.append(r["summary"] + "\n")
    L.append("## Scores by dimension\n")
    for d in r["dimensions"]:
        sc = "n/a" if d["score"] is None else f"{d['score']:.0f}/100"
        lc = " _(low-confidence proxy)_" if d.get("low_confidence") else ""
        L.append(f"- **{d['name'].capitalize()}** - {sc} ({d['rating']}){lc}: {d['why']}")
    if r["faults"]:
        L.append("\n## Faults (worst first)\n")
        L += [f"- {f}" for f in r["faults"]]
    if r["strengths"]:
        L.append("\n## Strengths\n")
        L += [f"- {s}" for s in r["strengths"]]
    L.append("\n## Symmetry\n")
    L += [f"- {s}" for s in r["symmetry_notes"]]
    if r["drills"]:
        L.append("\n## Prescribed drills\n")
        for d in r["drills"]:
            L.append(f"- **{d['name']}** ({d['for']}) - {d['cue']} "
                     f"_({d['reps']}, {d['equipment']}, {d['difficulty']})_")
    L.append("\n---\n_" + r["confidence_note"] + "_")
    return "\n".join(L)


def card_lines(r: Dict) -> List[str]:
    """Short lines for the on-video coaching card."""
    out = []
    if r["overall_score"] is not None:
        out.append(f"TECHNIQUE {r['overall_score']:.0f}/100  ({r['band']})")
    for d in r["dimensions"]:
        if d["score"] is not None:
            out.append(f"{d['name'][:11]:<11} {d['score']:>3.0f}/100  {d['rating']}")
    if r["faults"]:
        out.append("")
        for f in r["faults"][:2]:
            out.append("! " + f.split(" - ")[0][:52])
    return out


if __name__ == "__main__":
    # Self-test: synthetic metrics incl. the occluded far-side case (L hip/knee
    # low confidence) to prove we score the visible side and flag the rest.
    demo = {
        "detection_rate_pct": 100.0, "kick_count": 21, "kick_rate_per_min": 147.0,
        "body_pitch": {"mean": 2.0, "absmean": 4.0, "std": 9.0, "n": 120},
        "fin_amplitude_torsolen": 0.31,
        "angles": {
            "R elbow":    {"mean": 168, "std": 6,  "p10": 159, "p90": 176, "n": 110, "conf": 0.62},
            "R shoulder": {"mean": 171, "std": 8,  "p10": 150, "p90": 179, "n": 108, "conf": 0.60},
            "R hip":      {"mean": 171, "std": 7,  "p10": 160, "p90": 179, "n": 105, "conf": 0.55},
            "R knee":     {"mean": 156, "std": 12, "p10": 118, "p90": 175, "n": 105, "conf": 0.55},
            "R ankle":    {"mean": 165, "std": 10, "p10": 150, "p90": 178, "n": 100, "conf": 0.50},
            "L knee":     {"mean": 60,  "std": 20, "p10": 35,  "p90": 95,  "n": 40,  "conf": 0.18},
            "L hip":      {"mean": 70,  "std": 18, "p10": 45,  "p90": 100, "n": 38,  "conf": 0.16},
        },
    }
    rep = build_finswim_coaching(demo)
    print(render_report(rep))
    print("\n--- on-video card ---")
    print("\n".join(card_lines(rep)))
