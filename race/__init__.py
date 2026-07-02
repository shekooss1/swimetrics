"""
Race Analysis Package
=====================
Reproduces (and extends) the MyRaceData-style race report: distance-marker
splits, per-segment velocities, stroke count/rate/length, dive-start metrics
and turn metrics — for pool swimming (free/back/breast/fly) and finswimming
(monofin/bi-fins).

Public API
----------
    from race import RaceData, RaceConfig, build_report, analyze
    report = analyze(race_data)          # -> RaceReport (all sections)

The data model (events.py) is plain dataclasses with to_dict/from_dict so the
web GUI can round-trip everything as JSON. The analysis (analysis.py) is pure,
dependency-free math that is unit-tested against the real numbers in the
uploaded Cameron McEvoy 50m freestyle report.
"""

from .events import (
    Stroke, Course, Marker, StrokeEvent, LengthStrokeCount,
    DiveStart, TurnEvent, RaceConfig, RaceData,
)
from .report import RaceReport, build_report, analyze
from .analysis import format_time, parse_time

__all__ = [
    "Stroke", "Course", "Marker", "StrokeEvent", "LengthStrokeCount",
    "DiveStart", "TurnEvent", "RaceConfig", "RaceData",
    "RaceReport", "build_report", "analyze",
    "format_time", "parse_time",
]
