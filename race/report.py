"""
Race Report Assembly
====================
Combines every analysis section into one `RaceReport` (raw numbers + display
strings + a structured dict for the GUI/PDF). This is the single object the
web app, the PDF exporter and the AI coach all consume.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .events import RaceData
from . import analysis as A


@dataclass
class RaceReport:
    config: Dict[str, Any]
    markers: List[Dict]
    cumulative_25: List[Dict]
    segments_25: List[Dict]
    segments_50: List[Dict]
    incremental: List[Dict]
    velocity_series: List[Dict]
    stroke_counts: Dict
    stroke_rate: Dict
    stroke_length: Dict
    dive: Optional[Dict]
    turns: Dict
    race_features: Dict[str, float]
    summary: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "config": self.config,
            "markers": self.markers,
            "cumulative_25": self.cumulative_25,
            "segments_25": self.segments_25,
            "segments_50": self.segments_50,
            "incremental": self.incremental,
            "velocity_series": self.velocity_series,
            "stroke_counts": self.stroke_counts,
            "stroke_rate": self.stroke_rate,
            "stroke_length": self.stroke_length,
            "dive": self.dive,
            "turns": self.turns,
            "race_features": self.race_features,
            "summary": self.summary,
        }


def _summary(race: RaceData, markers: List[Dict], incremental: List[Dict]) -> Dict[str, Any]:
    final_time = markers[-1]["race_time_s"] if markers else None
    avg_velocity = None
    if final_time and final_time > 0:
        avg_velocity = round(race.config.distance_m / final_time, 3)
    velocities = [r["velocity_ms"] for r in incremental if r["velocity_ms"]]
    return {
        "swimmer": race.config.swimmer,
        "event": race.config.event_name or
                 f"{race.config.distance_m:g}m {race.config.stroke.value.title()} "
                 f"({race.config.course.value})",
        "final_time_s": final_time,
        "final_time": A.format_time(final_time),
        "average_velocity_ms": avg_velocity,
        "top_velocity_ms": round(max(velocities), 3) if velocities else None,
    }


def build_report(race: RaceData) -> RaceReport:
    """Compute every section of the report from a RaceData."""
    markers = A.markers_table(race)
    incremental = A.incremental_splits(race)
    return RaceReport(
        config=race.config.to_dict(),
        markers=markers,
        cumulative_25=A.cumulative_splits(race, 25.0),
        segments_25=A.segment_splits(race, 25.0),
        segments_50=A.segment_splits(race, 50.0),
        incremental=incremental,
        velocity_series=A.velocity_series(race),
        stroke_counts=A.stroke_counts(race),
        stroke_rate=A.stroke_rate_segments(race),
        stroke_length=A.stroke_length_segments(race),
        dive=A.dive_metrics(race),
        turns=A.turn_metrics(race),
        race_features=A.race_quality_features(race),
        summary=_summary(race, markers, incremental),
    )


# Alias used across the codebase / API.
analyze = build_report
