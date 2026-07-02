"""
Race Library + Progress
=======================
Persists analysed races to disk (one JSON file per race) so a coach can build a
history per swimmer and track progress across sessions.

    from race.library import save_race, list_races, get_race, delete_race, progress
    entry = save_race(race_dict)
    history = list_races(swimmer="cameron mcevoy")
    prog = progress("cameron mcevoy")

Storage: <project>/library/*.json. Each file holds the full RaceData plus a
cached summary + coaching scores for fast listing.
"""

from __future__ import annotations

import json
import os
import time
from typing import Dict, List, Optional

from .events import RaceData
from .report import analyze

LIB_DIR = os.environ.get(
    "SWIMAI_LIBRARY",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "library"),
)
os.makedirs(LIB_DIR, exist_ok=True)


def _safe(s: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in (s or ""))[:60]


def _coaching_scores(race: RaceData) -> Dict[str, float]:
    # Imported lazily to avoid any import cycle at module load.
    from coaching.race_coach import build_coaching
    try:
        return build_coaching(race).get("scores", {})
    except Exception:
        return {}


def _summarise(race: RaceData, rep: Dict) -> Dict:
    s = rep["summary"]
    return {
        "swimmer": race.config.swimmer,
        "event": s["event"],
        "stroke": race.config.stroke.value,
        "course": race.config.course.value,
        "distance_m": race.config.distance_m,
        "race_date": race.config.race_date,
        "final_time_s": s["final_time_s"],
        "final_time": s["final_time"],
        "avg_velocity_ms": s["average_velocity_ms"],
    }


def save_race(race_dict: Dict, race_id: Optional[str] = None) -> Dict:
    """Persist a race; returns the stored entry (with id + summary + scores)."""
    race = RaceData.from_dict(race_dict)
    rep = analyze(race).to_dict()
    summary = _summarise(race, rep)
    scores = _coaching_scores(race)
    if not race_id:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        race_id = f"{_safe(race.config.swimmer)}_{_safe(race.config.race_date or stamp)}_{stamp}"
    entry = {
        "id": race_id,
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "summary": summary,
        "scores": scores,
        "race": race_dict,
    }
    with open(os.path.join(LIB_DIR, race_id + ".json"), "w") as fh:
        json.dump(entry, fh, indent=2)
    return entry


def _load(path: str) -> Optional[Dict]:
    try:
        with open(path) as fh:
            return json.load(fh)
    except Exception:
        return None


def list_races(swimmer: Optional[str] = None) -> List[Dict]:
    """Lightweight list (id + summary + scores), newest race-date first."""
    out = []
    for fn in os.listdir(LIB_DIR):
        if not fn.endswith(".json"):
            continue
        e = _load(os.path.join(LIB_DIR, fn))
        if not e:
            continue
        if swimmer and e["summary"]["swimmer"].lower() != swimmer.lower():
            continue
        out.append({"id": e["id"], "saved_at": e.get("saved_at"),
                    "summary": e["summary"], "scores": e.get("scores", {})})
    out.sort(key=lambda e: (e["summary"].get("race_date") or "", e.get("saved_at") or ""),
             reverse=True)
    return out


def get_race(race_id: str) -> Optional[Dict]:
    return _load(os.path.join(LIB_DIR, _safe(race_id) + ".json"))


def delete_race(race_id: str) -> bool:
    path = os.path.join(LIB_DIR, _safe(race_id) + ".json")
    if os.path.exists(path):
        os.remove(path)
        return True
    return False


def swimmers() -> List[str]:
    names = {e["summary"]["swimmer"] for e in list_races()}
    return sorted(names)


def progress(swimmer: str) -> Dict:
    """
    Per-swimmer progress: chronological sessions with final time + overall score,
    personal best, and simple trends (improvement = first - latest).
    """
    races = list_races(swimmer)
    # chronological (oldest first) for trend reading
    races = sorted(races, key=lambda e: (e["summary"].get("race_date") or "",
                                         e.get("saved_at") or ""))
    sessions = []
    for e in races:
        sm = e["summary"]
        sessions.append({
            "id": e["id"],
            "date": sm.get("race_date") or e.get("saved_at", "")[:10],
            "event": sm["event"],
            "final_time_s": sm["final_time_s"],
            "final_time": sm["final_time"],
            "overall": e.get("scores", {}).get("overall"),
        })
    times = [(s["date"], s["final_time_s"]) for s in sessions if s["final_time_s"]]
    pb = min((t for _, t in times), default=None)
    pb_date = next((d for d, t in times if t == pb), None) if pb is not None else None
    improvement = None
    if len(times) >= 2:
        improvement = round(times[0][1] - times[-1][1], 2)   # +ve = got faster
    # per-dimension score series
    dims = ["streamline", "kick", "undulation", "start", "turn", "race", "overall"]
    score_series = {d: [(s["date"], e.get("scores", {}).get(d))
                        for s, e in zip(sessions, races) if e.get("scores", {}).get(d) is not None]
                    for d in dims}
    score_series = {d: v for d, v in score_series.items() if v}
    return {
        "swimmer": swimmer,
        "sessions": sessions,
        "personal_best_s": pb,
        "personal_best": None if pb is None else _fmt(pb),
        "personal_best_date": pb_date,
        "improvement_s": improvement,
        "score_series": score_series,
        "count": len(sessions),
    }


def _fmt(s: float) -> str:
    m = int(abs(s) // 60)
    return f"{'-' if s < 0 else ''}{m}:{abs(s) - m * 60:05.2f}"
