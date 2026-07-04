#!/usr/bin/env python3
"""
Local Coaching Narrator
=======================
Turns a rule-based coaching report (from finswim_coach.build_finswim_coaching)
into a short, plain-language note — WITHOUT any external API. The paragraph is
assembled entirely from the measured numbers already in the report, so it is
deterministic and can only ever state what the pipeline actually measured.

    from coaching.narrate import build_narrative
    note = build_narrative(coaching)   # -> {"text": "...", "source": "local-template"}

Run standalone for a self-test:
    python coaching/narrate.py
"""
from __future__ import annotations

from typing import Dict, List, Optional

SOURCE = "local-template"


def _scored_dims(coaching: Dict) -> List[Dict]:
    return [d for d in coaching.get("dimensions", []) if d.get("score") is not None]


def _first_clause(fault: str) -> str:
    """The headline half of a fault sentence (before the ' - ' explanation)."""
    return fault.split(" - ")[0].strip().rstrip(".")


def build_narrative(coaching: Dict) -> Dict:
    """Assemble a coaching paragraph from the measured report. Always grounded."""
    overall = coaching.get("overall_score")
    if overall is None:
        return {
            "text": ("There aren't enough clear keypoints in this clip to score "
                     "your technique. Film a side-on pass with the swimmer "
                     "well-lit and fully in frame, then analyse again."),
            "source": SOURCE,
        }

    band = coaching.get("band", "")
    parts: List[str] = [
        f"On the camera-facing side your technique scores {overall:.0f}/100"
        + (f" — {band}." if band else ".")
    ]

    # Strength: the highest-scoring measured dimension.
    scored = _scored_dims(coaching)
    if scored:
        best = max(scored, key=lambda d: d["score"])
        if best["score"] >= 75:
            parts.append(
                f"Your {best['name']} is the standout at {best['score']:.0f}/100.")

    # Top fix: the worst-first fault, plus the drill prescribed for it.
    faults = coaching.get("faults", [])
    drills = coaching.get("drills", [])
    if faults:
        parts.append("The biggest thing to work on is " + _first_clause(faults[0]).lower() + ".")
        if drills:
            d0 = drills[0]
            reps = f" ({d0['reps']})" if d0.get("reps") else ""
            parts.append(f"Drill it with \"{d0['name']}\"{reps}: {d0.get('cue', '').rstrip('.')}.")
    else:
        parts.append("No major faults were flagged — keep reinforcing the shape you have.")

    return {"text": " ".join(parts), "source": SOURCE}


def _numbers_are_grounded(coaching: Dict, text: str) -> bool:
    """Sanity guard for the self-test: every number in the note must appear in
    the source report (rounding allowed)."""
    import re
    allowed = set()

    def walk(v):
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            allowed.add(round(float(v)))
        elif isinstance(v, str):
            for m in re.findall(r"-?\d+(?:\.\d+)?", v):
                allowed.add(round(float(m)))
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)

    walk(coaching)
    allowed |= {0, 1, 2, 3, 100}
    for m in re.findall(r"-?\d+(?:\.\d+)?", text):
        n = round(float(m))
        if n not in allowed and not any(abs(n - a) <= 1 for a in allowed):
            return False
    return True


if __name__ == "__main__":
    from finswim_coach import build_finswim_coaching  # type: ignore

    demo = {
        "detection_rate_pct": 100.0, "kick_rate_per_min": 147.0,
        "body_pitch": {"absmean": 4.0, "n": 120},
        "fin_amplitude_torsolen": 0.31,
        "angles": {
            "R elbow": {"mean": 168, "p10": 159, "n": 110, "conf": 0.62},
            "R knee":  {"mean": 156, "p10": 118, "n": 105, "conf": 0.55},
        },
    }
    coaching = build_finswim_coaching(demo)
    note = build_narrative(coaching)
    print(note["text"])
    print("\ngrounded (every number is measured):", _numbers_are_grounded(coaching, note["text"]))
    print("empty clip:", build_narrative(build_finswim_coaching({}))["text"][:60], "...")
