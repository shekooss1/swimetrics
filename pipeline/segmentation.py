"""
Stage 2 - cycle / phase segmentation
====================================
Monofin has NO arm-stroke cycle, so we segment by KICK cycle (fin down-beats).
Freestyle / bi-fins segment by ARM-STROKE cycle from the wrist's vertical
oscillation. Stroke phases (entry/catch/pull/push/recovery) are assigned as
fractional spans of each cycle - a documented first approximation for the MVP;
refine later with hand-speed reversal once you validate against your footage.
"""
from __future__ import annotations

from typing import List

from .schema import Cycle
from .features import fin_y, wrist_series, torso_len


def _local_minima(series, prom: float) -> List[int]:
    """Frame indices at local minima of value, with a prominence gate.
    series: [(frame_idx, value|None)]. (Image y grows downward, so a minimum in
    y = the highest point = fin down-beat bottom / wrist recovery apex.)"""
    pts = [(i, v) for i, v in series if v is not None]
    out = []
    for k in range(1, len(pts) - 1):
        i, v = pts[k]
        if v <= pts[k - 1][1] and v < pts[k + 1][1]:
            left = max(x for _, x in pts[max(0, k - 5):k])
            right = max(x for _, x in pts[k + 1:k + 6])
            if min(left, right) - v >= prom:
                out.append(i)
    return out


def _scale_prom(frames, thr, frac, floor):
    tls = [t for t in (torso_len(f, thr) for f in frames) if t]
    scale = sorted(tls)[len(tls) // 2] if tls else None
    return max(floor, frac * scale) if scale else floor


def segment_kick_cycles(frames: List, thr: float = 0.30) -> List[Cycle]:
    """One cycle per fin down-beat-to-down-beat, split into down/up beats."""
    series = [(f.idx, fin_y(f, thr)) for f in frames]
    prom = _scale_prom(frames, thr, 0.06, 4.0)
    bottoms = _local_minima([(i, (-v if v is not None else None)) for i, v in series], prom)
    # note: we inverted so 'minima of -y' = maxima of y = the LOW point of the fin
    cycles = []
    for a, b in zip(bottoms, bottoms[1:]):
        mid = (a + b) // 2
        cycles.append(Cycle("kick", a, b, {"downbeat": (a, mid), "upbeat": (mid, b)}))
    return cycles


def segment_stroke_cycles(frames: List, side: str = "r", thr: float = 0.30) -> List[Cycle]:
    """One cycle per recovery apex (wrist highest = min y), split into phases."""
    yser = [(i, (p[1] if p else None)) for i, p in wrist_series(frames, side, thr)]
    prom = _scale_prom(frames, thr, 0.10, 6.0)
    apexes = _local_minima(yser, prom)
    cycles = []
    for a, b in zip(apexes, apexes[1:]):
        span = b - a

        def q(f0, f1):
            return (a + int(span * f0), a + int(span * f1))

        cycles.append(Cycle("stroke", a, b, {
            "entry": q(0.00, 0.15), "catch": q(0.15, 0.40), "pull": q(0.40, 0.60),
            "push": q(0.60, 0.80), "recovery": q(0.80, 1.00)}))
    return cycles
