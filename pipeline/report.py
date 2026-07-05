"""
Stages 5 & 6 - drill recommendation + natural-language coaching
===============================================================
Stage 5: map each fault to concrete drills, reusing the existing 58-drill
catalogue in coaching/drills.py (fault.dimension -> drill targets).
Stage 6: build an LLM prompt from the structured findings; you supply your own
LLM callable so no API key is baked in. Without one it returns the prompt.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Callable, Dict, List, Optional

from .thresholds import sources_for

# coaching/drills.py lives one level up; make it importable when run from anywhere
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from coaching.drills import filter_drills, drills_for_dimension
except Exception:                              # pragma: no cover
    filter_drills = drills_for_dimension = None

# discipline -> drill stroke tag used by coaching/drills.py
_STROKE = {"monofin": "monofin", "bifins": "bifins", "freestyle": "free"}
_SEV_ORDER = {"fault": 0, "watch": 1, "info": 2}


def drills_for_fault(fault, discipline, n=2) -> List:
    if filter_drills is None:
        return []
    stroke = _STROKE.get(discipline)
    cands = filter_drills(dimension=fault.dimension, stroke=stroke) \
        or drills_for_dimension(fault.dimension)
    return cands[:n]


def _fault_dict(f) -> Dict:
    return {"key": f.key, "label": f.label, "dimension": f.dimension,
            "severity": f.severity, "measured": f.measured, "target": f.target,
            "message": f.message, "confidence": f.confidence, "phase": f.phase}


def build_report(discipline, faults, meta: Optional[Dict] = None) -> Dict:
    faults_sorted = sorted(faults, key=lambda f: _SEV_ORDER.get(f.severity, 3))
    used, drills = set(), []
    for f in faults_sorted:
        for d in drills_for_fault(f, discipline):
            if d.name in used:
                continue
            used.add(d.name)
            drills.append({"name": d.name, "cue": d.video_cue, "reps": d.reps_or_duration,
                           "for": f.key, "equipment": d.equipment.value,
                           "difficulty": d.difficulty.value})
    return {"discipline": discipline, "meta": meta or {},
            "faults": [_fault_dict(f) for f in faults_sorted], "drills": drills,
            "references": sources_for(discipline)}


def render_text(report: Dict) -> str:
    L = [f"# {report['discipline'].capitalize()} technique report", ""]
    m = report.get("meta") or {}
    if m:
        L.append(f"_{m.get('frames', '?')} frames, {m.get('cycles', '?')} cycles, "
                 f"{m.get('duration_s', '?')} s analysed._\n")
    faults = report["faults"]
    if not faults:
        L.append("No faults flagged against the current thresholds - a clean swim on the "
                 "measured features.")
    for f in faults:
        tag = {"fault": "FAULT", "watch": "watch", "info": "info"}[f["severity"]]
        lc = " (low-confidence proxy)" if f["confidence"] == "low" else ""
        L.append(f"- [{tag}] {f['label']}{lc}: {f['message']}  "
                 f"(measured {f['measured']}, target {f['target']})")
    if report["drills"]:
        L.append("\n## Drills")
        for d in report["drills"]:
            L.append(f"- {d['name']} - {d['cue']}  ({d['reps']}, {d['equipment']})")
    if report.get("references"):
        L.append("\n## Reference ranges")
        for r in report["references"]:
            L.append(f"- {r}")
    return "\n".join(L)


# --- Stage 6: LLM coaching narrative ---------------------------------------
def build_llm_prompt(report: Dict, swimmer: str = "the swimmer") -> str:
    return (
        "You are an encouraging, expert swim/finswimming coach. Using ONLY the "
        "structured findings below, write a short personalised coaching report "
        f"(120-180 words) for {swimmer}. Open with a genuine strength, explain "
        "each fault in plain language and why it matters, then give the top two "
        "drills as concrete next steps. Warm and specific; no jargon dumps; do "
        "not invent measurements not present in the data.\n\n"
        "FINDINGS (JSON):\n" + json.dumps(report, indent=2, default=str))


def generate_coaching_text(report: Dict,
                           llm_call: Optional[Callable[[str], str]] = None,
                           swimmer: str = "the swimmer") -> Dict:
    """Stage 6. Pass llm_call=fn(prompt)->str to use your own model; otherwise
    returns the prompt so you can send it wherever you like."""
    prompt = build_llm_prompt(report, swimmer)
    if llm_call is None:
        return {"prompt": prompt, "text": None,
                "note": "No llm_call supplied - send `prompt` to your LLM to get the narrative."}
    return {"prompt": prompt, "text": llm_call(prompt)}
