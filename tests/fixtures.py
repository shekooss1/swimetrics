"""
Test fixtures
=============
Real and synthetic races used to verify the engine.

`mcevoy_50_free()` encodes the raw inputs from the uploaded MyRaceData report,
anchored on the report's authoritative race times (the 21.38 result is in the
title). Implied video times match the printed ones within 0.01 s (display
rounding).
"""

from __future__ import annotations

from race.events import (
    RaceData, RaceConfig, Stroke, Course,
    Marker, StrokeEvent, LengthStrokeCount, DiveStart, TurnEvent,
)

START_VIDEO_TIME = 13.00          # PDF: Start marker video time -> race 0:00.00


def mcevoy_50_free() -> RaceData:
    cfg = RaceConfig(
        swimmer="cameron mcevoy",
        stroke=Stroke.FREESTYLE,
        course=Course.LCM,
        distance_m=50.0,
        race_date="2025-11-30",
        event_name="50m Freestyle (LCM) cameron mcevoy 30/11/25 21.38",
    )
    g = START_VIDEO_TIME
    markers = [
        Marker(15.0, g + 5.13),    # PDF video 18.13 / race 0:05.13
        Marker(25.0, g + 9.55),    # PDF video 22.56 / race 0:09.55
        Marker(35.0, g + 14.20),   # PDF video 27.20 / race 0:14.20
        Marker(45.0, g + 19.04),   # PDF video 32.04 / race 0:19.04
        Marker(50.0, g + 21.38),   # PDF video 34.39 / race 0:21.38
    ]
    dive = DiveStart(
        gun_time_s=g,
        first_movement_time_s=g + 0.57,        # reaction = 0.57
        hands_entry_time_s=g + 1.30,           # entry    = 1.30
        leave_block_time_s=g + 1.30 - 0.35,    # flight   = 0.35
        breakout_time_s=g + 3.47,              # breakout = 3.47
        entry_distance_m=3.79,
        breakout_distance_m=None,
        underwater_kicks=4,
    )
    length_counts = [LengthStrokeCount(length_index=1, count=35)]
    return RaceData(config=cfg, start_video_time_s=g, markers=markers,
                    length_counts=length_counts, dive=dive, fps=50.0)


PDF_EXPECTED = {
    "marker_race_times": {15: 5.13, 25: 9.55, 35: 14.20, 45: 19.04, 50: 21.38},
    "incremental_velocity": {15: 2.923, 25: 2.261, 35: 2.154, 45: 2.064},
    "segment_25": {"0m–25m": 9.55, "25m–50m": 11.83},
    "dive": {"reaction": 0.57, "flight": 0.35, "entry": 1.30, "breakout": 3.47,
             "entry_distance": 3.79, "underwater_kicks": 4},
}


def synthetic_100_free_with_turn() -> RaceData:
    cfg = RaceConfig(swimmer="Test Swimmer", stroke=Stroke.FREESTYLE,
                     course=Course.SCM, distance_m=100.0, event_name="100m Free (SCM)")
    gun = 10.0
    markers = [
        Marker(25.0, gun + 12.5),
        Marker(50.0, gun + 25.0),
        Marker(75.0, gun + 37.5),
        Marker(100.0, gun + 50.0),
    ]
    strokes = [StrokeEvent(video_time_s=gun + 2.0 + i * 1.0) for i in range(48)]
    turns = [TurnEvent(length_index=1, wall_contact_time_s=gun + 24.6,
                       push_off_time_s=gun + 25.0, breakout_time_s=gun + 27.0,
                       breakout_distance_m=6.0, underwater_kicks=5)]
    counts = [LengthStrokeCount(1, 24, breakout_distance_m=6.0),
              LengthStrokeCount(2, 26, breakout_distance_m=5.0)]
    return RaceData(config=cfg, start_video_time_s=gun, markers=markers,
                    strokes=strokes, length_counts=counts, turns=turns, fps=30.0)


def synthetic_50_monofin() -> RaceData:
    cfg = RaceConfig(swimmer="Fin Tester", stroke=Stroke.MONOFIN,
                     course=Course.LCM, distance_m=50.0, event_name="50m Monofin (LCM)")
    gun = 5.0
    markers = [Marker(15.0, gun + 3.9), Marker(25.0, gun + 6.6), Marker(35.0, gun + 9.4),
               Marker(45.0, gun + 12.3), Marker(50.0, gun + 13.8)]
    dive = DiveStart(gun_time_s=gun, first_movement_time_s=gun + 0.62,
                     leave_block_time_s=gun + 0.95, hands_entry_time_s=gun + 1.25,
                     breakout_time_s=gun + 4.1, entry_distance_m=3.4, underwater_kicks=8)
    return RaceData(config=cfg, start_video_time_s=gun, markers=markers,
                    dive=dive, fps=50.0)
