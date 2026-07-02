"""
Tracking-Overlay Data
=====================
Runs the trained pose model (best.pt) on a video and returns, per sampled frame,
the swimmer's keypoints, the tracked bounding box, and a small live-metrics HUD
as plain JSON — the data the web UI draws as a skeleton + tracking-box overlay on
top of the playing video.

This is the browser-interactive twin of analyze_finswim.py's annotated.mp4: same
model, same 17-point schema, same temporal smoother, but instead of burning the
skeleton into a re-encoded video we ship the coordinates so the front-end can
draw them on a <canvas> synced to playback (scrubbable, toggleable, no re-encode).

    from race.track_overlay import track_video
    data = track_video("uploads/clip.mp4", weights="best.pt", sample_every=2)
    # -> {"fps":.., "width":.., "height":.., "names":[...], "skeleton":[[i,j]..],
    #     "frames":[{"t":.., "box":[x1,y1,x2,y2], "track_id":.., "conf":..,
    #                "kp":[[x,y,conf]..], "angles":{..}, "kicks":..}, ..]}
"""

from __future__ import annotations

import os
import sys
import threading
from typing import Dict, Optional

# analyze_finswim.py lives at the project root; reuse its schema + smoother so the
# overlay matches the CLI output point-for-point instead of re-deriving it.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Loading YOLO weights (and, on GPU, building the CUDA context + cuDNN autotune)
# costs several seconds and is paid on *every* request otherwise. Cache one model
# per (weights, device) so that warmup is paid once; the lock also serialises
# inference, since Ultralytics predict isn't guaranteed thread-safe and this is a
# single-coach local server.
_MODEL_CACHE: Dict[tuple, object] = {}
_MODEL_LOCK = threading.Lock()


def _get_model(weights: str, device: Optional[str]):
    key = (os.path.abspath(weights), str(device))
    model = _MODEL_CACHE.get(key)
    if model is None:
        from ultralytics import YOLO
        model = YOLO(weights)
        if device not in (None, "", "cpu"):
            try:
                model.to(device if str(device).startswith("cuda") else f"cuda:{device}")
            except Exception:
                pass
        _MODEL_CACHE[key] = model
    return model


def prewarm(weights: str = "best.pt", device: Optional[str] = None) -> bool:
    """
    Load the model and run one dummy inference so the first real /api/track
    request is fast (weights load + CUDA context + cuDNN autotune are all paid
    here). Safe to call from a background thread; returns False if it can't run
    (weights missing, ultralytics not installed) instead of raising.
    """
    try:
        import numpy as np
        if not os.path.exists(weights):
            return False
        model = _get_model(weights, device)
        with _MODEL_LOCK:
            model.predict(np.zeros((640, 640, 3), dtype="uint8"),
                          conf=0.25, device=device, verbose=False)
        return True
    except Exception:
        return False


def track_video(
    video_path: str,
    weights: str = "best.pt",
    device: Optional[str] = None,
    conf: float = 0.25,
    sample_every: int = 2,
    max_frames: Optional[int] = None,
    smooth: bool = True,
) -> Dict:
    """Run pose on `video_path` and return per-frame overlay data (see module doc)."""
    import cv2
    import numpy as np
    import analyze_finswim as af   # NAMES, SKELETON, ANGLES, N, THR, KPSmoother, angle

    if not os.path.exists(weights):
        raise FileNotFoundError(f"weights not found: {weights}")
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"video not found: {video_path}")

    THR = af.THR
    model = _get_model(weights, device)
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    diag = (W * W + H * H) ** 0.5
    step = max(1, int(sample_every))
    smoother = af.KPSmoother(len(af.NAMES)) if smooth else None

    frames = []
    idx = 0
    kicks_live = 0
    fin_hist = []
    while True:
        ok, frame = cap.read()
        if not ok or (max_frames and idx >= max_frames):
            break
        if idx % step == 0:
            with _MODEL_LOCK:
                r = model.predict(frame, conf=conf, device=device, verbose=False)[0]
            rec = {"t": round(idx / fps, 3), "frame": idx,
                   "box": None, "track_id": None, "conf": None,
                   "kp": None, "angles": {}, "kicks": kicks_live}
            if r.keypoints is not None and len(r.keypoints) > 0:
                bi = 0
                if r.boxes is not None and len(r.boxes) > 0:
                    confs = r.boxes.conf.cpu().numpy()
                    bi = int(np.argmax(confs))
                    xyxy = r.boxes.xyxy.cpu().numpy()[bi]
                    rec["box"] = [round(float(v), 1) for v in xyxy]
                    rec["conf"] = round(float(confs[bi]), 3)
                    rec["track_id"] = (int(r.boxes.id.cpu().numpy()[bi])
                                       if r.boxes.id is not None else 1)
                kp = r.keypoints.xy.cpu().numpy()[bi]
                kc = (r.keypoints.conf.cpu().numpy()[bi]
                      if r.keypoints.conf is not None else np.ones(len(kp)))
                if smoother is not None:
                    kp, kc = smoother.update(kp, kc, diag)

                rec["kp"] = [[round(float(kp[i][0]), 1), round(float(kp[i][1]), 1),
                              round(float(kc[i]), 3)] for i in range(len(kp))]

                # joint angles for the HUD (same set the coaching report uses)
                for lab, ia, ib, ic in af.ANGLES:
                    if min(kc[ia], kc[ib], kc[ic]) >= THR:
                        a = af.angle(kp[ia], kp[ib], kp[ic])
                        if a is not None:
                            rec["angles"][lab] = a

                # live kick count — identical rule to analyze_finswim.py
                cf = af.N["center_fin"]
                if kc[cf] >= THR:
                    fy = float(kp[cf][1])
                elif kc[11] >= THR and kc[12] >= THR:
                    fy = float((kp[11][1] + kp[12][1]) / 2)
                else:
                    fy = None
                if fy is not None:
                    fin_hist.append(fy)
                    if len(fin_hist) >= 3:
                        x, y, z = fin_hist[-3:]
                        if y < x and y <= z and (max(fin_hist) - min(fin_hist)) > 4:
                            kicks_live += 1
                rec["kicks"] = kicks_live
            frames.append(rec)
        idx += 1
    cap.release()

    detected = sum(1 for f in frames if f.get("box"))
    return {
        "fps": fps, "width": W, "height": H,
        "names": af.NAMES,
        "skeleton": [[int(i), int(j)] for i, j in af.SKELETON],
        "thr": THR,
        "sample_every": step,
        "processed": len(frames),
        "detected": detected,
        "detection_rate_pct": round(100.0 * detected / len(frames), 1) if frames else 0.0,
        "frames": frames,
    }
