#!/usr/bin/env python3
"""
SWIM AI — Self-Check / Verification
===================================
Run any time to confirm the analysis engine is working correctly:

    python verify.py

1. Reproduces the uploaded MyRaceData report (Cameron McEvoy 50m free) from its
   raw inputs and compares every published number side-by-side.
2. Runs controlled synthetic checks (stroke rate, stroke length, turns, time
   formatting, JSON round-trip) with exact expected values.
3. Prints a clear PASS/FAIL summary. Non-zero exit code if anything fails.
"""

from __future__ import annotations
import sys

from race import RaceData, analyze, format_time, parse_time
from tests.fixtures import (
    mcevoy_50_free, PDF_EXPECTED,
    synthetic_100_free_with_turn, synthetic_50_monofin,
)

_TTY = sys.stdout.isatty()
GREEN = "\033[92m" if _TTY else ""
RED = "\033[91m" if _TTY else ""
DIM = "\033[2m" if _TTY else ""
BOLD = "\033[1m" if _TTY else ""
RST = "\033[0m" if _TTY else ""
_passed = 0
_failed = 0


def check(name, got, expected, tol=None):
    global _passed, _failed
    if tol is not None and got is not None and expected is not None:
        ok = abs(float(got) - float(expected)) <= tol
        detail = f"got {got}  expected {expected}  (+/-{tol})"
    else:
        ok = got == expected
        detail = f"got {got!r}  expected {expected!r}"
    if ok:
        _passed += 1
        print(f"  {GREEN}OK{RST} {name:<34} {DIM}{detail}{RST}")
    else:
        _failed += 1
        print(f"  {RED}XX {name:<34} {detail}{RST}")


def header(title):
    print(f"\n{BOLD}{title}{RST}")
    print("-" * 64)


def verify_pdf_reproduction():
    header("1. Reproducing the uploaded MyRaceData report (McEvoy 50m free)")
    rep = analyze(mcevoy_50_free()).to_dict()

    print(f"{DIM}  Marker race times (video - start):{RST}")
    rt = {int(r["distance_m"]): r["race_time_s"] for r in rep["markers"] if r["distance_m"] > 0}
    for d, exp in PDF_EXPECTED["marker_race_times"].items():
        check(f"{d}m race time = {format_time(exp)}", rt.get(d), exp, tol=0.01)

    print(f"{DIM}  Segment velocities (distance / split):{RST}")
    vel = {int(r["distance_m"]): r["velocity_ms"] for r in rep["incremental"] if r["velocity_ms"]}
    for d, exp in PDF_EXPECTED["incremental_velocity"].items():
        check(f"{d}m velocity = {exp} m/s", vel.get(d), exp, tol=0.02)

    print(f"{DIM}  25m segment splits:{RST}")
    seg = {r["segment"]: r["split_s"] for r in rep["segments_25"]}
    for label, exp in PDF_EXPECTED["segment_25"].items():
        check(f"{label} = {format_time(exp)}", seg.get(label), exp, tol=0.01)

    print(f"{DIM}  Dive-start derived metrics:{RST}")
    d = rep["dive"]; pe = PDF_EXPECTED["dive"]
    check("reaction time = 0.57 s", d["reaction_time_s"], pe["reaction"], tol=0.005)
    check("flight time = 0.35 s", d["flight_time_s"], pe["flight"], tol=0.005)
    check("entry time = 1.30 s", d["entry_time_s"], pe["entry"], tol=0.005)
    check("breakout time = 3.47 s", d["breakout_time_s"], pe["breakout"], tol=0.005)
    check("entry distance = 3.79 m", d["entry_distance_m"], pe["entry_distance"], tol=0.005)
    check("underwater kicks = 4", d["underwater_kicks"], pe["underwater_kicks"])

    print(f"{DIM}  Stroke count + final time:{RST}")
    check("total strokes = 35", rep["stroke_counts"]["total"], 35)
    check("final time = 0:21.38", rep["summary"]["final_time"], "0:21.38")
    print(f"{DIM}  Note: the report's final 45->50m velocity (1.938 m/s) is a "
          f"MyRaceData display\n  quirk; the engine uses standard distance/split "
          f"= 2.14 m/s.{RST}")


def verify_synthetic():
    header("2. Controlled synthetic checks (exact expected values)")
    rep = analyze(synthetic_100_free_with_turn()).to_dict()

    print(f"{DIM}  Stroke rate - one stroke every 1.0 s => 60.0/min:{RST}")
    sr = rep["stroke_rate"]
    for row in sr["per_segment"]:
        check(f"{row['segment']} rate", row["rate_per_min"], 60.0, tol=0.05)
    check("average rate = 60.0", sr["summary"]["average"], 60.0, tol=0.05)
    check("filled 4/4 segments", sr["summary"]["filled"], 4)

    print(f"{DIM}  Stroke length (m/stroke):{RST}")
    sl = {r["length_index"]: r["stroke_length_m"] for r in rep["stroke_length"]["per_length"]}
    check("length 1 = (25-6)/24", sl.get(1), round(19 / 24, 2), tol=0.005)
    check("length 2 = (25-5)/26", sl.get(2), round(20 / 26, 2), tol=0.005)

    print(f"{DIM}  Turn analysis (5 m in + 5 m out):{RST}")
    turns = rep["turns"]
    check("turn available", turns["available"], True)
    if turns["available"]:
        t0 = turns["turns"][0]
        check("turn time = 5.00 s", t0["turn_time_s"], 5.00, tol=0.02)
        check("wall contact = 0.40 s", t0["wall_contact_s"], 0.40, tol=0.02)

    print(f"{DIM}  Velocity-based race features:{RST}")
    feats = rep["race_features"]
    check("pacing ~ 1.0 (even pace)", feats.get("pacing_consistency"), 1.0, tol=0.02)
    check("speed_decay ~ 0%", feats.get("speed_decay_pct"), 0.0, tol=0.5)


def verify_helpers():
    header("3. Helpers + serialization + finswimming")
    check("format_time(21.38)", format_time(21.38), "0:21.38")
    check("format_time(75.5)", format_time(75.5), "1:15.50")
    check("format_time(None)", format_time(None), "—")
    check("parse_time('1:15.50')", parse_time("1:15.50"), 75.5, tol=1e-9)
    check("parse_time('21.38')", parse_time("21.38"), 21.38, tol=1e-9)

    restored = RaceData.from_dict(mcevoy_50_free().to_dict())
    check("JSON round-trip final time", analyze(restored).to_dict()["summary"]["final_time"], "0:21.38")

    fin = analyze(synthetic_50_monofin()).to_dict()
    check("finswimming analyses", fin["summary"]["final_time"], "0:13.80")
    check("turns unavailable for 50m", fin["turns"]["available"], False)


def main():
    print(f"{BOLD}SWIM AI - Engine Self-Check{RST}")
    verify_pdf_reproduction()
    verify_synthetic()
    verify_helpers()
    print("\n" + "=" * 64)
    total = _passed + _failed
    if _failed == 0:
        print(f"{GREEN}{BOLD}ALL {total} CHECKS PASSED{RST} - engine reproduces the report.")
    else:
        print(f"{RED}{BOLD}{_failed}/{total} CHECKS FAILED{RST}")
    print("=" * 64)
    return 1 if _failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
