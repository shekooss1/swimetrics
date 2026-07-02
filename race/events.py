"""
Race Event Data Model
=====================
Plain dataclasses describing everything a coach marks (or the AI auto-detects)
for one race. Every class supports `to_dict()` / `from_dict()` so the whole
race round-trips cleanly to JSON for the web GUI and for saved libraries.

All timestamps are in **video time** (seconds from the start of the clip). The
race clock is anchored by `RaceData.start_video_time_s` (the start signal /
gun); race time = video_time - start_video_time_s.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Dict, List, Optional, Any


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class Stroke(str, Enum):
    FREESTYLE = "freestyle"
    BACKSTROKE = "backstroke"
    BREASTSTROKE = "breaststroke"
    BUTTERFLY = "butterfly"
    MEDLEY = "medley"
    MONOFIN = "monofin"        # finswimming surface / apnea
    BIFINS = "bi-fins"         # finswimming bi-fins

    @property
    def is_finswimming(self) -> bool:
        return self in (Stroke.MONOFIN, Stroke.BIFINS)


class Course(str, Enum):
    LCM = "LCM"    # long course metres (50 m pool)
    SCM = "SCM"    # short course metres (25 m pool)
    SCY = "SCY"    # short course yards (25 yd pool)

    @property
    def pool_length_m(self) -> float:
        return {"LCM": 50.0, "SCM": 25.0, "SCY": 22.86}[self.value]


# ---------------------------------------------------------------------------
# Marked events
# ---------------------------------------------------------------------------

@dataclass
class Marker:
    """A distance-marker crossing (e.g. the swimmer's head crosses the 15 m line)."""
    distance_m: float
    video_time_s: float
    label: Optional[str] = None
    auto: bool = False          # True if auto-detected (vs hand-marked)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Marker":
        return cls(
            distance_m=float(d["distance_m"]),
            video_time_s=float(d["video_time_s"]),
            label=d.get("label"),
            auto=bool(d.get("auto", False)),
        )


@dataclass
class StrokeEvent:
    """A single stroke timestamp (one arm entry / one kick cycle apex)."""
    video_time_s: float
    auto: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "StrokeEvent":
        return cls(video_time_s=float(d["video_time_s"]), auto=bool(d.get("auto", False)))


@dataclass
class LengthStrokeCount:
    """Stroke count recorded for one pool length."""
    length_index: int           # 1-based
    count: int
    breakout_distance_m: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "LengthStrokeCount":
        return cls(
            length_index=int(d["length_index"]),
            count=int(d["count"]),
            breakout_distance_m=_opt_float(d.get("breakout_distance_m")),
        )


@dataclass
class DiveStart:
    """
    Dive-start frame marks (absolute video times) + measured distances.
    Durations (reaction/flight/entry/breakout) are *derived* in analysis.py so
    the marks remain the single source of truth.
    """
    gun_time_s: Optional[float] = None            # start signal
    first_movement_time_s: Optional[float] = None # first visible movement
    leave_block_time_s: Optional[float] = None    # feet leave the block
    hands_entry_time_s: Optional[float] = None     # hands break the water
    full_entry_time_s: Optional[float] = None      # whole body submerged
    breakout_time_s: Optional[float] = None        # first stroke after surfacing
    entry_distance_m: Optional[float] = None        # hands entry distance from wall
    breakout_distance_m: Optional[float] = None
    underwater_kicks: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "DiveStart":
        return cls(
            gun_time_s=_opt_float(d.get("gun_time_s")),
            first_movement_time_s=_opt_float(d.get("first_movement_time_s")),
            leave_block_time_s=_opt_float(d.get("leave_block_time_s")),
            hands_entry_time_s=_opt_float(d.get("hands_entry_time_s")),
            full_entry_time_s=_opt_float(d.get("full_entry_time_s")),
            breakout_time_s=_opt_float(d.get("breakout_time_s")),
            entry_distance_m=_opt_float(d.get("entry_distance_m")),
            breakout_distance_m=_opt_float(d.get("breakout_distance_m")),
            underwater_kicks=_opt_int(d.get("underwater_kicks")),
        )


@dataclass
class TurnEvent:
    """Frame marks around one wall turn (absolute video times) + measured distances."""
    length_index: int                              # length being finished at this turn
    last_stroke_time_s: Optional[float] = None
    wall_contact_time_s: Optional[float] = None    # hands/feet touch the wall
    push_off_time_s: Optional[float] = None        # feet leave the wall
    breakout_time_s: Optional[float] = None        # first stroke after the turn
    turn_in_distance_m: float = 5.0                 # zone analysed before the wall
    turn_out_distance_m: float = 5.0                # zone analysed after the wall
    breakout_distance_m: Optional[float] = None
    underwater_kicks: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "TurnEvent":
        return cls(
            length_index=int(d["length_index"]),
            last_stroke_time_s=_opt_float(d.get("last_stroke_time_s")),
            wall_contact_time_s=_opt_float(d.get("wall_contact_time_s")),
            push_off_time_s=_opt_float(d.get("push_off_time_s")),
            breakout_time_s=_opt_float(d.get("breakout_time_s")),
            turn_in_distance_m=float(d.get("turn_in_distance_m", 5.0)),
            turn_out_distance_m=float(d.get("turn_out_distance_m", 5.0)),
            breakout_distance_m=_opt_float(d.get("breakout_distance_m")),
            underwater_kicks=_opt_int(d.get("underwater_kicks")),
        )


# ---------------------------------------------------------------------------
# Race configuration + container
# ---------------------------------------------------------------------------

@dataclass
class RaceConfig:
    swimmer: str = "Unknown"
    stroke: Stroke = Stroke.FREESTYLE
    course: Course = Course.LCM
    distance_m: float = 50.0
    race_date: str = ""
    event_name: str = ""

    @property
    def pool_length_m(self) -> float:
        return self.course.pool_length_m

    @property
    def num_lengths(self) -> int:
        return max(1, round(self.distance_m / self.pool_length_m))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "swimmer": self.swimmer,
            "stroke": self.stroke.value,
            "course": self.course.value,
            "distance_m": self.distance_m,
            "race_date": self.race_date,
            "event_name": self.event_name,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RaceConfig":
        return cls(
            swimmer=d.get("swimmer", "Unknown"),
            stroke=Stroke(d.get("stroke", "freestyle")),
            course=Course(d.get("course", "LCM")),
            distance_m=float(d.get("distance_m", 50.0)),
            race_date=d.get("race_date", ""),
            event_name=d.get("event_name", ""),
        )


@dataclass
class RaceData:
    config: RaceConfig = field(default_factory=RaceConfig)
    start_video_time_s: float = 0.0       # gun / race-clock zero, in video time
    markers: List[Marker] = field(default_factory=list)
    strokes: List[StrokeEvent] = field(default_factory=list)
    length_counts: List[LengthStrokeCount] = field(default_factory=list)
    dive: Optional[DiveStart] = None
    turns: List[TurnEvent] = field(default_factory=list)
    fps: float = 30.0

    # ---- convenience ----------------------------------------------------

    def sorted_markers(self) -> List[Marker]:
        return sorted(self.markers, key=lambda m: m.distance_m)

    def race_time(self, video_time_s: float) -> float:
        return video_time_s - self.start_video_time_s

    # ---- serialization --------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        return {
            "config": self.config.to_dict(),
            "start_video_time_s": self.start_video_time_s,
            "markers": [m.to_dict() for m in self.markers],
            "strokes": [s.to_dict() for s in self.strokes],
            "length_counts": [c.to_dict() for c in self.length_counts],
            "dive": self.dive.to_dict() if self.dive else None,
            "turns": [t.to_dict() for t in self.turns],
            "fps": self.fps,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RaceData":
        return cls(
            config=RaceConfig.from_dict(d.get("config", {})),
            start_video_time_s=float(d.get("start_video_time_s", 0.0)),
            markers=[Marker.from_dict(m) for m in d.get("markers", [])],
            strokes=[StrokeEvent.from_dict(s) for s in d.get("strokes", [])],
            length_counts=[LengthStrokeCount.from_dict(c) for c in d.get("length_counts", [])],
            dive=DiveStart.from_dict(d["dive"]) if d.get("dive") else None,
            turns=[TurnEvent.from_dict(t) for t in d.get("turns", [])],
            fps=float(d.get("fps", 30.0)),
        )


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _opt_float(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _opt_int(v: Any) -> Optional[int]:
    if v is None or v == "":
        return None
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None
