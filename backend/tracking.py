"""
Tracking-overlay adapter
------------------------
Produces the per-frame keypoint data the frontend draws as a body-part / skeleton
overlay on the playing video (the feature that lived in the old app/ GUI).

`run_tracking()` uses the real trained model via race.track_overlay.track_video
when best.pt is present; otherwise it synthesizes a plausible side-on swimmer so
the body-part points still render on the site (clearly flagged demo=True).

Output schema matches race/track_overlay.track_video():
  { fps, width, height, names:[...17], skeleton:[[i,j]...], thr, sample_every,
    processed, detected, detection_rate_pct, demo, frames:[
      {t, frame, box:[x1,y1,x2,y2], track_id, conf, kp:[[x,y,conf]...17],
       angles:{"R knee":..}, kicks} ] }
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Reuse the exact schema (names, skeleton, indices, angle sets) so the demo and
# the real path are indistinguishable to the frontend.
import analyze_finswim as af  # noqa: E402

_DEFAULT_WEIGHTS = (
    os.getenv("FINSWIM_WEIGHTS", "best.pt") if os.path.isabs(os.getenv("FINSWIM_WEIGHTS", "best.pt"))
    else os.path.join(ROOT, os.getenv("FINSWIM_WEIGHTS", "best.pt"))
)


def run_tracking(
    video_path: str,
    sample_every: int = 2,
    device: Optional[str] = None,
) -> Dict:
    """Real pose tracking if weights exist, else a labelled demo overlay."""
    if os.path.exists(_DEFAULT_WEIGHTS):
        from race.track_overlay import track_video
        data = track_video(video_path, weights=_DEFAULT_WEIGHTS,
                           device=device, sample_every=sample_every)
        data["demo"] = False
        return data
    return _demo_track_data(video_path, sample_every)


# ---------------------------------------------------------------------------
# Demo overlay — a synthetic side-on monofin swimmer doing a body undulation.
# ---------------------------------------------------------------------------

# Base position of each keypoint along the body: x as a fraction of width
# (head/hands to the right, fins to the left) and a small L/R vertical offset
# (px) so both sides are visible on an otherwise side-on view.
_BASE = {
    "nose":       (0.74, 0.0),
    "chest":      (0.64, 0.0),
    "l_shoulder": (0.69, 6.0), "r_shoulder": (0.70, -6.0),
    "l_elbow":    (0.79, 8.0), "r_elbow":    (0.80, -8.0),
    "l_wrist":    (0.885, 9.0), "r_wrist":   (0.89, -9.0),
    "l_hip":      (0.50, 6.0), "r_hip":      (0.505, -6.0),
    "l_knee":     (0.37, 7.0), "r_knee":     (0.36, -7.0),
    "l_ankle":    (0.25, 8.0), "r_ankle":    (0.24, -8.0),
    "left_fin":   (0.155, 9.0), "right_fin": (0.15, -9.0),
    "center_fin": (0.15, 0.0),
}


def _demo_track_data(video_path: str, sample_every: int) -> Dict:
    import numpy as np

    fps, W, H, total = _probe(video_path)
    step = max(1, int(sample_every))
    n_sampled = min(max(total // step, 1), 600)  # cap work

    names = af.NAMES
    centerline = H * 0.5
    freq = 1.1  # undulation cycles per second

    frames: List[Dict] = []
    for k in range(n_sampled):
        frame_idx = k * step
        t = frame_idx / fps
        kp: List[List[float]] = [[0.0, 0.0, 0.0] for _ in names]

        for name, (xf, dy) in _BASE.items():
            i = af.N[name]
            x = xf * W
            # Amplitude grows toward the fins (head barely moves, fins sweep).
            amp = 0.11 * H * (0.15 + 0.85 * (1.0 - xf))
            # Wave travels head -> fin: farther from the head (smaller xf) lags.
            phase = 2 * math.pi * (freq * t - 1.0 * (1.0 - xf))
            y = centerline + dy + amp * math.sin(phase)
            kp[i] = [round(x, 1), round(y, 1), 0.92]

        # HUD angles (same labels the real overlay shows), computed from the
        # generated points so they animate consistently.
        angles: Dict[str, float] = {}
        for lab, ia, ib, ic in af.ANGLES:
            a = af.angle(np.array(kp[ia][:2]), np.array(kp[ib][:2]), np.array(kp[ic][:2]))
            if a is not None:
                angles[lab] = a

        xs = [p[0] for p in kp]
        ys = [p[1] for p in kp]
        margin = 0.03 * W
        box = [round(min(xs) - margin, 1), round(min(ys) - margin, 1),
               round(max(xs) + margin, 1), round(max(ys) + margin, 1)]

        frames.append({
            "t": round(t, 3), "frame": frame_idx,
            "box": box, "track_id": 1, "conf": 0.9,
            "kp": kp, "angles": angles,
            "kicks": int(t * freq),  # ~one kick per undulation cycle
        })

    return {
        "fps": fps, "width": W, "height": H,
        "names": names,
        "skeleton": [[int(i), int(j)] for i, j in af.SKELETON],
        "thr": af.THR,
        "sample_every": step,
        "processed": len(frames),
        "detected": len(frames),
        "detection_rate_pct": 100.0,
        "demo": True,
        "frames": frames,
    }


def _probe(video_path: str):
    """Read fps/size/frame-count; fall back to sane defaults if OpenCV can't."""
    try:
        import cv2
        cap = cv2.VideoCapture(video_path)
        if cap.isOpened():
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1280
            H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 720
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or int(fps * 4)
            cap.release()
            return float(fps), W, H, max(total, 8)
        cap.release()
    except Exception:
        pass
    return 30.0, 1280, 720, 120
