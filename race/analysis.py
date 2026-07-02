"""
Race Analysis Math
==================
Pure, dependency-free functions that turn marked events into the numbers shown
in a MyRaceData report. Every function is deterministic and unit-tested against
the real figures in the uploaded Cameron McEvoy 50 m freestyle report.

Conventions
-----------
* race_time(t) = video_time - start_video_time_s
* segment velocity = segment_distance / segment_time   (m/s)
* stroke rate is reported in strokes per minute (the report's "cyc/m" column);
  1 "cycle" = 1 marked stroke event.
* All times are seconds; helpers format/parse the M:SS.xx display style.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .events import RaceData, Marker, Stroke


# ---------------------------------------------------------------------------
# Time formatting (matches the report: "0:21.38", "1:04.07")
# ---------------------------------------------------------------------------

def format_time(seconds: Optional[float]) -> str:
    """Format seconds as M:SS.xx. None -> em dash."""
    if seconds is None:
        return "—"
    sign = "-" if seconds < 0 else ""
    s = abs(float(seconds))
    minutes = int(s // 60)
    rem = s - minutes * 60
    return f"{sign}{minutes}:{rem:05.2f}"


def parse_time(text: str) -> Optional[float]:
    """Parse 'M:SS.xx' or plain seconds into float seconds."""
    if text is None:
        return None
    text = str(text).strip()
    if text in ("", "—", "-"):
        return None
    try:
        if ":" in text:
            mm, ss = text.split(":", 1)
            return int(mm) * 60 + float(ss)
        return float(text)
    except ValueError:
        return None


def _round(x: Optional[float], n: int = 2) -> Optional[float]:
    return None if x is None else round(float(x), n)


# ---------------------------------------------------------------------------
# Distance <-> race-time curve (piecewise-linear over markers)
# ---------------------------------------------------------------------------

def distance_time_curve(race: RaceData) -> List[Tuple[float, float]]:
    """
    Sorted (distance_m, race_time_s) anchor points: an implicit (0, 0) start
    plus every marker. Used to interpolate the race time at any distance.
    """
    pts: Dict[float, float] = {0.0: 0.0}
    for m in race.markers:
        pts[float(m.distance_m)] = race.race_time(m.video_time_s)
    return sorted(pts.items(), key=lambda kv: kv[0])


def race_time_at_distance(race: RaceData, distance_m: float) -> Optional[float]:
    """Race time when the swimmer reaches `distance_m`, linearly interpolated."""
    curve = distance_time_curve(race)
    if len(curve) < 2:
        return None
    if distance_m <= curve[0][0]:
        return curve[0][1]
    for (d0, t0), (d1, t1) in zip(curve, curve[1:]):
        if d0 <= distance_m <= d1:
            if d1 == d0:
                return t1
            frac = (distance_m - d0) / (d1 - d0)
            return t0 + frac * (t1 - t0)
    # Extrapolate beyond the last marker using the final segment velocity.
    (d0, t0), (d1, t1) = curve[-2], curve[-1]
    if d1 == d0:
        return t1
    slope = (t1 - t0) / (d1 - d0)
    return t1 + slope * (distance_m - d1)


# ---------------------------------------------------------------------------
# Markers & race time
# ---------------------------------------------------------------------------

def markers_table(race: RaceData) -> List[Dict]:
    """Rows of {label, distance_m, video_time_s, race_time_s} incl. the Start."""
    rows: List[Dict] = [{
        "label": "Start", "distance_m": 0.0,
        "video_time_s": _round(race.start_video_time_s),
        "race_time_s": 0.0,
    }]
    for m in race.sorted_markers():
        if m.distance_m == 0:
            continue
        rows.append({
            "label": m.label or f"{m.distance_m:g}m",
            "distance_m": float(m.distance_m),
            "video_time_s": _round(m.video_time_s),
            "race_time_s": _round(race.race_time(m.video_time_s)),
        })
    return rows


# ---------------------------------------------------------------------------
# Cumulative & segment splits
# ---------------------------------------------------------------------------

def cumulative_splits(race: RaceData, step_m: float = 25.0) -> List[Dict]:
    """Cumulative race time at every `step_m` up to the race distance."""
    total = race.config.distance_m
    out: List[Dict] = []
    d = step_m
    while d <= total + 1e-6:
        t = race_time_at_distance(race, d)
        out.append({"distance_m": round(d, 2), "race_time_s": _round(t)})
        d += step_m
    return out


def segment_splits(race: RaceData, segment_m: float = 25.0) -> List[Dict]:
    """Split time for each consecutive `segment_m` block (0-25, 25-50, ...)."""
    total = race.config.distance_m
    out: List[Dict] = []
    start = 0.0
    while start < total - 1e-6:
        end = min(start + segment_m, total)
        t0 = race_time_at_distance(race, start)
        t1 = race_time_at_distance(race, end)
        split = (t1 - t0) if (t0 is not None and t1 is not None) else None
        out.append({
            "segment": f"{start:g}m–{end:g}m",
            "start_m": round(start, 2), "end_m": round(end, 2),
            "split_s": _round(split),
        })
        start = end
    return out


# ---------------------------------------------------------------------------
# Incremental splits & velocity (per marker)
# ---------------------------------------------------------------------------

def incremental_splits(race: RaceData) -> List[Dict]:
    """
    For each marker in order: the split since the previous anchor, the segment
    distance covered, and the average velocity (m/s) over that segment.
    Mirrors the report's "Incremental Splits & Velocity" table.
    """
    curve = distance_time_curve(race)            # includes (0, 0)
    rows: List[Dict] = [{
        "label": "Start", "distance_m": 0.0,
        "split_s": 0.0, "segment_distance_m": 0.0, "velocity_ms": None,
    }]
    for (d0, t0), (d1, t1) in zip(curve, curve[1:]):
        seg_d = d1 - d0
        seg_t = t1 - t0
        vel = (seg_d / seg_t) if seg_t > 0 else None
        label = f"{d1:g}m split"
        rows.append({
            "label": label, "distance_m": d1,
            "split_s": _round(seg_t), "segment_distance_m": round(seg_d, 2),
            "velocity_ms": _round(vel, 3),
        })
    return rows


def velocity_series(race: RaceData) -> List[Dict]:
    """Compact {label, distance_m, velocity_ms} list for charting."""
    return [
        {"label": r["label"].replace(" split", ""),
         "distance_m": r["distance_m"], "velocity_ms": r["velocity_ms"]}
        for r in incremental_splits(race) if r["velocity_ms"] is not None
    ]


# ---------------------------------------------------------------------------
# Stroke data
# ---------------------------------------------------------------------------

def stroke_counts(race: RaceData) -> Dict:
    """Per-length stroke counts, total and average per length."""
    rows = [{"length_index": c.length_index, "count": c.count,
             "breakout_distance_m": c.breakout_distance_m}
            for c in sorted(race.length_counts, key=lambda c: c.length_index)]
    total = sum(c.count for c in race.length_counts)
    avg = (total / len(race.length_counts)) if race.length_counts else None
    return {"per_length": rows, "total": total, "average_per_length": _round(avg, 1)}


def stroke_rate_segments(race: RaceData) -> Dict:
    """
    Stroke rate (strokes per minute) within each marker-to-marker segment, from
    the timestamps of marked stroke events. Returns per-segment rows plus
    average / range / filled-count summary.
    """
    curve = distance_time_curve(race)
    stroke_times = sorted(race.race_time(s.video_time_s) for s in race.strokes)
    rows: List[Dict] = []
    rates: List[float] = []
    filled = 0
    n_segments = max(0, len(curve) - 1)

    for (d0, t0), (d1, t1) in zip(curve, curve[1:]):
        in_seg = [t for t in stroke_times if t0 < t <= t1 + 1e-9]
        rate: Optional[float] = None
        if len(in_seg) >= 2:
            # Mean instantaneous rate from inter-stroke intervals (robust).
            intervals = [b - a for a, b in zip(in_seg, in_seg[1:]) if b > a]
            if intervals:
                mean_interval = sum(intervals) / len(intervals)
                rate = 60.0 / mean_interval if mean_interval > 0 else None
        elif len(in_seg) == 1 and (t1 - t0) > 0:
            # Fall back to count/duration if only one stroke lands in-segment.
            rate = None
        if rate is not None:
            rates.append(rate)
            filled += 1
        rows.append({
            "segment": f"{d0:g}–{d1:g}m",
            "start_m": d0, "end_m": d1,
            "rate_per_min": _round(rate, 1),
        })

    summary = {
        "average": _round(sum(rates) / len(rates), 1) if rates else None,
        "min": _round(min(rates), 1) if rates else None,
        "max": _round(max(rates), 1) if rates else None,
        "filled": filled,
        "segments": n_segments,
    }
    return {"per_segment": rows, "summary": summary}


def stroke_length_segments(race: RaceData) -> Dict:
    """
    Distance per stroke (m/stroke) per length, from per-length stroke counts and
    the effective swimming distance (length minus breakout distance when known).
    """
    pool = race.config.pool_length_m
    rows: List[Dict] = []
    values: List[float] = []
    for c in sorted(race.length_counts, key=lambda c: c.length_index):
        eff = pool - (c.breakout_distance_m or 0.0)
        spl: Optional[float] = None
        if c.count and c.count > 0 and c.breakout_distance_m is not None:
            spl = eff / c.count
            values.append(spl)
        rows.append({
            "length_index": c.length_index,
            "stroke_length_m": _round(spl, 2),
        })
    avg = (sum(values) / len(values)) if values else None
    return {"per_length": rows, "average": _round(avg, 2)}


# ---------------------------------------------------------------------------
# Dive start
# ---------------------------------------------------------------------------

def dive_metrics(race: RaceData) -> Optional[Dict]:
    """
    Derive reaction / flight / entry / breakout durations from the dive frame
    marks. Durations are computed from absolute marks so they stay consistent.
    """
    d = race.dive
    if d is None:
        return None

    def diff(a: Optional[float], b: Optional[float]) -> Optional[float]:
        return None if (a is None or b is None) else (a - b)

    reaction = diff(d.first_movement_time_s, d.gun_time_s)
    flight = diff(d.hands_entry_time_s, d.leave_block_time_s)
    entry = diff(d.hands_entry_time_s, d.gun_time_s)
    breakout = diff(d.breakout_time_s, d.gun_time_s)

    return {
        "reaction_time_s": _round(reaction),
        "flight_time_s": _round(flight),
        "entry_time_s": _round(entry),
        "breakout_time_s": _round(breakout),
        "entry_distance_m": _round(d.entry_distance_m),
        "breakout_distance_m": _round(d.breakout_distance_m),
        "underwater_kicks": d.underwater_kicks,
    }


# ---------------------------------------------------------------------------
# Turns
# ---------------------------------------------------------------------------

def turn_metrics(race: RaceData) -> Dict:
    """
    Per-turn timing. Returns {available, turns:[...]}. For races with no turn
    (e.g. 50 m LCM) `available` is False so the report can mirror the original
    ("Turn analysis is unavailable for this event.").
    """
    if race.config.num_lengths < 2:
        return {"available": False, "reason": "Single-length race — no turns.", "turns": []}
    if not race.turns:
        return {"available": False, "reason": "No turn events recorded.", "turns": []}

    rows: List[Dict] = []
    for t in sorted(race.turns, key=lambda x: x.length_index):
        def rt(v):
            return None if v is None else race.race_time(v)

        wall = rt(t.wall_contact_time_s)
        push = rt(t.push_off_time_s)
        last = rt(t.last_stroke_time_s)
        brk = rt(t.breakout_time_s)
        wall_contact = (push - wall) if (push is not None and wall is not None) else None
        # Turn time over the in+out zone (e.g. 5 m in + 5 m out).
        in_d = t.turn_in_distance_m
        out_d = t.turn_out_distance_m
        wall_distance = race.config.pool_length_m * t.length_index
        t_in = race_time_at_distance(race, wall_distance - in_d)
        t_out = race_time_at_distance(race, wall_distance + out_d)
        turn_time = (t_out - t_in) if (t_in is not None and t_out is not None) else None
        rows.append({
            "length_index": t.length_index,
            "turn_time_s": _round(turn_time),
            "wall_contact_s": _round(wall_contact),
            "breakout_distance_m": _round(t.breakout_distance_m),
            "underwater_kicks": t.underwater_kicks,
            "in_distance_m": in_d, "out_distance_m": out_d,
        })
    return {"available": True, "turns": rows}


# ---------------------------------------------------------------------------
# Race-quality features (fed into the technique scorer / AI coach)
# ---------------------------------------------------------------------------

def race_quality_features(race: RaceData) -> Dict[str, float]:
    """
    Derive the race-dimension biomechanics features the scorer understands:
      * speed_decay_pct      — drop from fastest to slowest swimming segment
      * pacing_consistency   — 1 - coefficient of variation of segment velocity
      * stroke_rate_cv       — coefficient of variation of stroke rate
    Plus dive/turn features when available. Absent inputs are simply omitted so
    the scorer degrades gracefully.
    """
    feats: Dict[str, float] = {}

    # Velocity-based features (skip the 0->first-marker dive segment, which is
    # dominated by the start, not swimming speed).
    vels = [r["velocity_ms"] for r in incremental_splits(race)[2:]
            if r["velocity_ms"]]
    if len(vels) >= 2:
        vmax, vmin = max(vels), min(vels)
        feats["speed_decay_pct"] = round((vmax - vmin) / vmax * 100.0, 2)
        mean_v = sum(vels) / len(vels)
        if mean_v > 0:
            var = sum((v - mean_v) ** 2 for v in vels) / len(vels)
            cv = (var ** 0.5) / mean_v
            feats["pacing_consistency"] = round(max(0.0, 1.0 - cv), 3)

    sr = stroke_rate_segments(race)["per_segment"]
    rates = [r["rate_per_min"] for r in sr if r["rate_per_min"]]
    if len(rates) >= 2:
        mean_r = sum(rates) / len(rates)
        if mean_r > 0:
            var = sum((r - mean_r) ** 2 for r in rates) / len(rates)
            feats["stroke_rate_cv"] = round((var ** 0.5) / mean_r, 3)

    dive = dive_metrics(race)
    if dive:
        if dive["reaction_time_s"] is not None:
            feats["reaction_time_s"] = dive["reaction_time_s"]
        if dive["breakout_distance_m"] is not None:
            feats["breakout_distance_m"] = dive["breakout_distance_m"]

    # Turn features (avg over recorded turns).
    tm = turn_metrics(race)
    if tm.get("available"):
        wc = [t["wall_contact_s"] for t in tm["turns"] if t["wall_contact_s"] is not None]
        if wc:
            feats["wall_contact_time_s"] = round(sum(wc) / len(wc), 3)
        # Push-off velocity estimate from the out-zone of each turn.
        pv = []
        for t in race.turns:
            if t.push_off_time_s is None:
                continue
            wall_d = race.config.pool_length_m * t.length_index
            t_push = race.race_time(t.push_off_time_s)
            t_out = race_time_at_distance(race, wall_d + t.turn_out_distance_m)
            if t_out is not None and t_out > t_push:
                pv.append(t.turn_out_distance_m / (t_out - t_push))
        if pv:
            feats["pushoff_velocity_ms"] = round(sum(pv) / len(pv), 3)

    return feats
