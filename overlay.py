"""
Video Overlay
=============
Draws everything onto each video frame: the swimmer skeleton, every stroke joint
angle (shoulder / elbow / hip / knee, left & right), the body-line pitch, the fin
angle, plus a HUD panel listing all features (depth, velocity, kick count/rate,
DPS, angles). Used by analyze_video.py (pose path) and the classical-CV path.

A feature slot that isn't available shows "—", so the overlay always displays the
full set — joint angles fill in once a pose model is producing keypoints.
"""

from __future__ import annotations

import cv2
import numpy as np

try:
    from models.keypoints import KP, SKELETON
    _HAVE_KP = True
except Exception:                      # keypoints schema optional
    _HAVE_KP = False

# Colors (BGR)
C_SKEL = (0, 220, 255)
C_JOINT = (0, 0, 255)
C_TEXT = (255, 255, 255)
C_AXIS = (0, 255, 120)
C_PANEL = (20, 30, 45)
C_ACCENT = (255, 180, 0)

# Stroke-angle definitions: name -> (a, vertex b, c). Angle is measured at b.
if _HAVE_KP:
    ANGLE_DEFS = [
        ("L elbow",    (KP.LEFT_SHOULDER,  KP.LEFT_ELBOW,    KP.LEFT_WRIST)),
        ("R elbow",    (KP.RIGHT_SHOULDER, KP.RIGHT_ELBOW,   KP.RIGHT_WRIST)),
        ("L shoulder", (KP.LEFT_HIP,       KP.LEFT_SHOULDER, KP.LEFT_ELBOW)),
        ("R shoulder", (KP.RIGHT_HIP,      KP.RIGHT_SHOULDER,KP.RIGHT_ELBOW)),
        ("L hip",      (KP.LEFT_SHOULDER,  KP.LEFT_HIP,      KP.LEFT_KNEE)),
        ("R hip",      (KP.RIGHT_SHOULDER, KP.RIGHT_HIP,     KP.RIGHT_KNEE)),
        ("L knee",     (KP.LEFT_HIP,       KP.LEFT_KNEE,     KP.LEFT_ANKLE)),
        ("R knee",     (KP.RIGHT_HIP,      KP.RIGHT_KNEE,    KP.RIGHT_ANKLE)),
    ]
else:
    ANGLE_DEFS = []


def joint_angle(a, b, c) -> float:
    """Interior angle ABC in degrees (vertex at b)."""
    a, b, c = np.asarray(a, float), np.asarray(b, float), np.asarray(c, float)
    v1, v2 = a - b, c - b
    n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
    if n1 == 0 or n2 == 0:
        return float("nan")
    cosang = np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0)
    return float(np.degrees(np.arccos(cosang)))


def compute_stroke_angles(kps, scores, thr: float = 0.3) -> dict:
    """All defined joint angles; None where a keypoint is missing/low-confidence."""
    out = {}
    for name, (ia, ib, ic) in ANGLE_DEFS:
        if min(scores[int(ia)], scores[int(ib)], scores[int(ic)]) >= thr:
            ang = joint_angle(kps[int(ia)], kps[int(ib)], kps[int(ic)])
            out[name] = None if ang != ang else round(ang, 1)
        else:
            out[name] = None
    return out


def draw_skeleton_angles(frame, kps, scores, thr: float = 0.3):
    """Draw the FINSWIM-20 skeleton and label each stroke angle at its joint."""
    if not _HAVE_KP:
        return frame
    for a, b in SKELETON:
        a, b = int(a), int(b)
        if scores[a] >= thr and scores[b] >= thr:
            pa = tuple(np.int32(kps[a])); pb = tuple(np.int32(kps[b]))
            cv2.line(frame, pa, pb, C_SKEL, 2, cv2.LINE_AA)
    for i in range(len(kps)):
        if scores[i] >= thr:
            cv2.circle(frame, tuple(np.int32(kps[i])), 4, C_JOINT, -1, cv2.LINE_AA)
    for name, (ia, ib, ic) in ANGLE_DEFS:
        ia, ib, ic = int(ia), int(ib), int(ic)
        if min(scores[ia], scores[ib], scores[ic]) >= thr:
            ang = joint_angle(kps[ia], kps[ib], kps[ic])
            if ang == ang:
                x, y = np.int32(kps[ib])
                cv2.putText(frame, f"{ang:.0f}", (x + 6, y - 6),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, C_ACCENT, 2, cv2.LINE_AA)
    return frame


def draw_body_axis(frame, p1, p2, angle_deg=None):
    cv2.line(frame, tuple(np.int32(p1)), tuple(np.int32(p2)), C_AXIS, 2, cv2.LINE_AA)
    if angle_deg is not None:
        mx = int((p1[0] + p2[0]) / 2); my = int((p1[1] + p2[1]) / 2)
        cv2.putText(frame, f"{angle_deg:+.1f} deg", (mx + 6, my - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, C_AXIS, 2, cv2.LINE_AA)
    return frame


def _fmt(v, unit=""):
    if v is None or (isinstance(v, float) and v != v):
        return "—"
    if isinstance(v, float):
        return f"{v:.1f}{unit}"
    return f"{v}{unit}"


def draw_hud(frame, features: dict, title: str = "SWIM AI", x: int = 12, y: int = 12,
             w: int = 270):
    """Translucent panel listing every feature (value or — when unavailable)."""
    rows = list(features.items())
    h = 30 + 20 * len(rows)
    over = frame.copy()
    cv2.rectangle(over, (x, y), (x + w, y + h), C_PANEL, -1)
    cv2.addWeighted(over, 0.62, frame, 0.38, 0, frame)
    cv2.rectangle(frame, (x, y), (x + w, y + h), C_ACCENT, 1)
    cv2.putText(frame, title, (x + 10, y + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                C_ACCENT, 2, cv2.LINE_AA)
    yy = y + 42
    for k, v in rows:
        cv2.putText(frame, f"{k}", (x + 10, yy), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                    (170, 190, 210), 1, cv2.LINE_AA)
        cv2.putText(frame, _fmt(v), (x + w - 96, yy), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    C_TEXT, 1, cv2.LINE_AA)
        yy += 20
    return frame


def feature_dict(body_pitch=None, depth_m=None, velocity=None, kick_count=None,
                 kick_rate=None, dps=None, angles: dict | None = None) -> dict:
    """Ordered HUD feature set; pass what you have, the rest show as —."""
    d = {
        "Body pitch": None if body_pitch is None else float(body_pitch),
        "Depth (m)": None if depth_m is None else float(depth_m),
        "Velocity (m/s)": None if velocity is None else float(velocity),
        "Kick count": kick_count,
        "Kick rate /min": None if kick_rate is None else float(kick_rate),
        "Dist / kick (m)": None if dps is None else float(dps),
    }
    for nm in ("L shoulder", "R shoulder", "L elbow", "R elbow",
               "L hip", "R hip", "L knee", "R knee"):
        d[nm] = (angles or {}).get(nm)
    return d
