"""
Stage 3 - feature extraction
============================
Pure functions over KeypointFrame(s). No numpy required. Camera geometry is
2D side-on, so anything that truly needs 3D (body roll) is returned as a clearly
labelled proxy and flagged low-confidence downstream.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional

from .schema import ANGLES, angle_at, DEFAULT_CONF


def frame_angles(f, thr: float = DEFAULT_CONF) -> Dict[str, Optional[float]]:
    """All defined joint angles for one frame (None where keypoints are missing)."""
    return {name: angle_at(f.pt(a, thr), f.pt(b, thr), f.pt(c, thr))
            for name, (a, b, c) in ANGLES.items()}


def body_pitch(f, thr: float = DEFAULT_CONF) -> Optional[float]:
    """Chest -> hip-midpoint line vs horizontal (deg). 0 = flat."""
    chest, lh, rh = f.pt("chest", thr), f.pt("l_hip", thr), f.pt("r_hip", thr)
    if not (chest and lh and rh):
        return None
    hip = ((lh[0] + rh[0]) / 2, (lh[1] + rh[1]) / 2)
    return round(math.degrees(math.atan2(hip[1] - chest[1], abs(hip[0] - chest[0]) + 1e-6)), 1)


def body_roll_proxy(f, thr: float = DEFAULT_CONF) -> Optional[float]:
    """PROXY (low confidence): from a side view, roll shows as the two shoulders
    separating vertically. Returns the shoulder-line tilt in deg. Best measured
    from head-on; treat as indicative only."""
    ls, rs = f.pt("l_shoulder", thr), f.pt("r_shoulder", thr)
    if not (ls and rs):
        return None
    return round(math.degrees(math.atan2(abs(ls[1] - rs[1]), abs(ls[0] - rs[0]) + 1e-6)), 1)


def torso_len(f, thr: float = DEFAULT_CONF) -> Optional[float]:
    """Shoulder-mid to hip-mid distance (px); falls back to chest->hip-mid."""
    ls, rs = f.pt("l_shoulder", thr), f.pt("r_shoulder", thr)
    lh, rh = f.pt("l_hip", thr), f.pt("r_hip", thr)
    if ls and rs and lh and rh:
        sm = ((ls[0] + rs[0]) / 2, (ls[1] + rs[1]) / 2)
        hm = ((lh[0] + rh[0]) / 2, (lh[1] + rh[1]) / 2)
        return math.hypot(sm[0] - hm[0], sm[1] - hm[1])
    ch = f.pt("chest", thr)
    if ch and lh and rh:
        hm = ((lh[0] + rh[0]) / 2, (lh[1] + rh[1]) / 2)
        return math.hypot(ch[0] - hm[0], ch[1] - hm[1])
    return None


def fin_y(f, thr: float = DEFAULT_CONF) -> Optional[float]:
    """Vertical position of the fin (center_fin, else ankle midpoint)."""
    cf = f.pt("center_fin", thr)
    if cf:
        return cf[1]
    la, ra = f.pt("l_ankle", thr), f.pt("r_ankle", thr)
    if la and ra:
        return (la[1] + ra[1]) / 2
    return None


def wrist_series(frames: List, side: str, thr: float = DEFAULT_CONF):
    """[(frame_idx, (x,y)|None)] for one wrist - input to stroke segmentation."""
    key = f"{side}_wrist"
    return [(f.idx, f.pt(key, thr)) for f in frames]


def stat(values: List[Optional[float]]) -> Optional[Dict]:
    """mean/min/max/p10/p90/n over non-None values (pure python)."""
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)

    def pct(p):
        k = (n - 1) * p
        lo = int(k)
        hi = min(lo + 1, n - 1)
        return s[lo] + (s[hi] - s[lo]) * (k - lo)

    return {"mean": sum(vals) / n, "min": s[0], "max": s[-1],
            "p10": pct(0.10), "p90": pct(0.90), "n": n}


def fin_amplitude_torsolen(frames: List, thr: float = DEFAULT_CONF) -> Optional[float]:
    """Peak-to-peak fin travel (p90-p10) normalised by median torso length."""
    ys = [fin_y(f, thr) for f in frames]
    tls = [t for t in (torso_len(f, thr) for f in frames) if t]
    ampstat = stat(ys)
    if ampstat is None or ampstat["n"] < 5 or not tls:
        return None
    scale = sorted(tls)[len(tls) // 2]
    return (ampstat["p90"] - ampstat["p10"]) / scale if scale else None
