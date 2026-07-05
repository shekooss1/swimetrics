#!/usr/bin/env python3
"""
Finswim analysis with YOUR trained pose model (17-keypoint schema)
==================================================================
Loads your trained best.pt, runs pose on a video, draws the skeleton + the joint
angles you choose on each frame, smooths the keypoints over time so they stop
jittering, counts kicks from the fin oscillation, and turns it all into a
coaching report (scores + faults + drills) written next to the video.

    pip install ultralytics
    python analyze_finswim.py "C:\\Swimming-analysis\\ai\\videos\\surface_2.mp4" --weights best.pt
    # GPU: add  --device 0      faster CPU: add  --sample-every 3

Choose what to draw with --show (comma list). Tokens:
    all                         (default) every keypoint + angle
    right | left                one whole side
    arms | legs | fins | core   a body region
    a keypoint name             nose chest r_elbow l_knee center_fin ...
    an angle name               "R knee"  "L elbow"   (quote it - it has a space)
  e.g.  --show right                     only right-side points + right angles
        --show "chest,r_knee,R knee"     chest dot, right-knee dot, right-knee angle
        --show legs,fins                 just the kicking chain
  (Angles are always computed for the coaching report; --show only changes what
   is DRAWN on the video.)

Your 17-keypoint order (must match how you labelled in Roboflow):
  0 nose 1 l_shoulder 2 r_shoulder 3 l_elbow 4 r_elbow 5 l_wrist 6 r_wrist
  7 l_hip 8 r_hip 9 l_knee 10 r_knee 11 l_ankle 12 r_ankle
  13 right_fin 14 left_fin 15 center_fin 16 chest
Outputs land in ./finswim_out/ : annotated.mp4, frame_*.jpg, metrics.json,
coaching.json, coaching_report.md, coaching_card.jpg
"""
from __future__ import annotations
import argparse, json, math, os, sys

# ---- your schema ----------------------------------------------------------
NAMES = ["nose", "l_shoulder", "r_shoulder", "l_elbow", "r_elbow", "l_wrist",
         "r_wrist", "l_hip", "r_hip", "l_knee", "r_knee", "l_ankle", "r_ankle",
         "right_fin", "left_fin", "center_fin", "chest"]
N = {n: i for i, n in enumerate(NAMES)}
SKELETON = [(0, 16), (16, 1), (16, 2), (1, 2), (1, 3), (3, 5), (2, 4), (4, 6),
            (1, 7), (2, 8), (7, 8), (7, 9), (9, 11), (8, 10), (10, 12),
            (11, 14), (12, 13), (14, 15), (13, 15)]
# Joint angles to measure: (label, a, vertex b, c) - angle at b.
ANGLES = [
    ("L elbow", 1, 3, 5), ("R elbow", 2, 4, 6),
    ("L shoulder", 7, 1, 3), ("R shoulder", 8, 2, 4),
    ("L hip", 1, 7, 9), ("R hip", 2, 8, 10),
    ("L knee", 7, 9, 11), ("R knee", 8, 10, 12),
    ("L ankle", 9, 11, 14), ("R ankle", 10, 12, 13),
]
THR = 0.30      # min keypoint confidence to use a point

# Named groups for --show
GROUPS = {
    "right": ["r_shoulder", "r_elbow", "r_wrist", "r_hip", "r_knee", "r_ankle", "right_fin"],
    "left":  ["l_shoulder", "l_elbow", "l_wrist", "l_hip", "l_knee", "l_ankle", "left_fin"],
    "arms":  ["l_shoulder", "r_shoulder", "l_elbow", "r_elbow", "l_wrist", "r_wrist"],
    "legs":  ["l_hip", "r_hip", "l_knee", "r_knee", "l_ankle", "r_ankle"],
    "fins":  ["right_fin", "left_fin", "center_fin"],
    "core":  ["nose", "chest", "l_hip", "r_hip"],
}
_LABELSET = {lab.lower(): (lab, a, b, c) for lab, a, b, c in ANGLES}

# optional coaching layer (analysis still runs if the package isn't importable)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from coaching.finswim_coach import build_finswim_coaching, render_report, card_lines
except Exception:                                        # pragma: no cover
    build_finswim_coaching = render_report = card_lines = None


def parse_show(spec):
    """Return (set_of_keypoint_indices, set_of_angle_labels) from a --show spec."""
    all_k = set(range(len(NAMES)))
    all_a = set(lab for lab, *_ in ANGLES)
    if not spec or spec.strip().lower() in ("all", "everything", ""):
        return all_k, all_a
    kpts, explicit_angles = set(), set()
    for raw in spec.split(","):
        t = raw.strip().lower()
        if not t:
            continue
        if t in GROUPS:
            kpts.update(N[n] for n in GROUPS[t])
        elif t in N:
            kpts.add(N[t])
        elif t in _LABELSET:
            lab, a, b, c = _LABELSET[t]
            kpts.update((a, b, c))
            explicit_angles.add(lab)
        else:
            print(f"  (ignoring unknown --show token: {raw.strip()!r})")
    if not kpts and not explicit_angles:
        return all_k, all_a
    angles = {lab for lab, a, b, c in ANGLES if {a, b, c} <= kpts} | explicit_angles
    return kpts, angles


def angle(a, b, c):
    import numpy as np
    v1, v2 = a - b, c - b
    n1, n2 = (v1 @ v1) ** .5, (v2 @ v2) ** .5
    if n1 == 0 or n2 == 0:
        return None
    cosv = max(-1.0, min(1.0, float(v1 @ v2) / (n1 * n2)))
    return round(math.degrees(math.acos(cosv)), 1)


class KPSmoother:
    """Per-keypoint EMA smoothing + confidence gating + teleport rejection.

    Keeps a short memory so a point that blinks out for a few frames doesn't make
    the skeleton flicker, and drops points that vanish for longer or jump
    implausibly far (the off-body 'ghost' detections)."""
    def __init__(self, n, alpha=0.45, thr=THR, max_hold=6, max_jump_frac=0.18):
        self.n = n
        self.alpha = alpha
        self.thr = thr
        self.max_hold = max_hold
        self.max_jump_frac = max_jump_frac
        self.pos = [None] * n
        self.conf = [0.0] * n
        self.miss = [0] * n

    def update(self, kp, kc, diag):
        import numpy as np
        out_pos = np.zeros((self.n, 2), dtype=float)
        out_conf = np.zeros(self.n, dtype=float)
        max_jump = self.max_jump_frac * diag
        for i in range(self.n):
            ok = kc[i] >= self.thr
            if ok and self.pos[i] is not None:
                jump = float(((kp[i] - self.pos[i]) ** 2).sum()) ** 0.5
                if jump > max_jump:
                    ok = False                       # implausible jump -> distrust
            if ok:
                if self.pos[i] is None:
                    self.pos[i] = kp[i].astype(float).copy()
                else:
                    self.pos[i] = self.alpha * kp[i] + (1 - self.alpha) * self.pos[i]
                self.conf[i] = float(kc[i])
                self.miss[i] = 0
            else:
                self.miss[i] += 1
                if self.pos[i] is not None and self.miss[i] <= self.max_hold:
                    self.conf[i] *= 0.6              # hold last position, fade confidence
                else:
                    self.pos[i] = None
                    self.conf[i] = 0.0
            if self.pos[i] is not None:
                out_pos[i] = self.pos[i]
            out_conf[i] = self.conf[i]
        return out_pos, out_conf


def count_kicks(fin_y, scale):
    """Count fin down-beats (one per kick cycle) from the vertical fin track."""
    import numpy as np
    ys = [y for y in fin_y if y is not None]
    if len(ys) < 5:
        return 0, None
    arr = np.array(ys, dtype=float)
    prom = max(3.0, 0.06 * scale) if scale else 4.0
    kicks = 0
    for i in range(1, len(arr) - 1):
        if arr[i] <= arr[i - 1] and arr[i] < arr[i + 1]:
            left = arr[max(0, i - 5):i]
            right = arr[i + 1:i + 6]
            lmax = left.max() if left.size else arr[i]
            rmax = right.max() if right.size else arr[i]
            if min(lmax, rmax) - arr[i] >= prom:
                kicks += 1
    amp = float(np.percentile(arr, 90) - np.percentile(arr, 10))
    return kicks, amp


def analyze_finswim_video(
    video_path: str,
    weights: str = "best.pt",
    device=None,
    sample_every: int = 2,
    conf: float = 0.25,
    max_frames=None,
    smooth: bool = True,
    smooth_alpha: float = 0.45,
):
    """Headless inference — run the trained pose model over a video and return
    the same `measurements` dict that main() feeds to build_finswim_coaching(),
    without drawing or writing any output files.

    This is the reusable entry point for the FastAPI backend. It mirrors the
    measurement extraction in main() (angles, body pitch, kick count/amplitude,
    detection rate) but skips all rendering, so no GUI/OpenCV-writer is needed.

    Raises FileNotFoundError if the weights or video are missing, and
    RuntimeError if the ML dependencies (ultralytics/torch/opencv) are absent.
    """
    try:
        import cv2
        import numpy as np
        from ultralytics import YOLO
    except Exception as e:                                   # pragma: no cover
        raise RuntimeError(
            f"ML dependencies unavailable ({e}). Install with: pip install ultralytics"
        ) from e

    if not os.path.exists(weights):
        raise FileNotFoundError(f"weights not found: {weights}")
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"video not found: {video_path}")

    model = YOLO(weights)
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise FileNotFoundError(f"cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    diag = (W * W + H * H) ** 0.5
    step = max(1, sample_every)

    smoother = KPSmoother(len(NAMES), alpha=smooth_alpha) if smooth else None
    idx = processed = detected = 0
    fin_y = []
    scales = []
    agg = {lab: [] for lab, *_ in ANGLES}
    pitches = []
    pose_frames = []          # per-frame keypoints (normalised) for the GUI overlay

    while True:
        ok, frame = cap.read()
        if not ok or (max_frames and idx >= max_frames):
            break
        if idx % step == 0:
            processed += 1
            r = model.predict(frame, conf=conf, device=device, verbose=False)[0]
            if r.keypoints is not None and len(r.keypoints) > 0:
                bi = 0
                if r.boxes is not None and len(r.boxes) > 0:
                    bi = int(np.argmax(r.boxes.conf.cpu().numpy()))
                kp = r.keypoints.xy.cpu().numpy()[bi]                 # (17,2)
                kc = (r.keypoints.conf.cpu().numpy()[bi]
                      if r.keypoints.conf is not None else np.ones(len(kp)))
                if smoother is not None:
                    kp, kc = smoother.update(kp, kc, diag)
                detected += 1

                # per-frame skeleton for the web overlay: normalise to 0..1 of
                # the frame; points below the confidence gate get visibility 0 so
                # the overlay skips them instead of drawing a jittery ghost.
                if W and H:
                    pts = []
                    for i in range(len(kp)):
                        cv = float(kc[i])
                        pts.append([round(float(kp[i][0]) / W, 4),
                                    round(float(kp[i][1]) / H, 4),
                                    round(cv if cv >= THR else 0.0, 3)])
                    pose_frames.append({"t": round(idx / fps, 3) if fps else 0.0,
                                        "points": pts})

                # joint angles (confidence-gated)
                for lab, ia, ib, ic in ANGLES:
                    mn = min(kc[ia], kc[ib], kc[ic])
                    if mn >= THR:
                        ang = angle(kp[ia], kp[ib], kp[ic])
                        if ang is not None:
                            agg[lab].append((ang, float(mn)))

                # body pitch: chest -> hip midpoint vs horizontal
                if kc[N["chest"]] >= THR and kc[N["l_hip"]] >= THR and kc[N["r_hip"]] >= THR:
                    hipm = (kp[N["l_hip"]] + kp[N["r_hip"]]) / 2
                    d = hipm - kp[N["chest"]]
                    pitches.append(round(math.degrees(math.atan2(d[1], abs(d[0]) + 1e-6)), 1))

                # body scale (shoulder-mid -> hip-mid) for amplitude normalisation
                sc = None
                if kc[1] >= THR and kc[2] >= THR and kc[7] >= THR and kc[8] >= THR:
                    sm = (kp[1] + kp[2]) / 2
                    hm = (kp[7] + kp[8]) / 2
                    sc = float(((sm - hm) ** 2).sum()) ** 0.5
                elif kc[N["chest"]] >= THR and kc[7] >= THR and kc[8] >= THR:
                    hm = (kp[7] + kp[8]) / 2
                    sc = float(((kp[N["chest"]] - hm) ** 2).sum()) ** 0.5
                scales.append(sc)

                # fin vertical position for kick/amplitude (fallback: ankle mid)
                if kc[N["center_fin"]] >= THR:
                    fin_y.append(float(kp[N["center_fin"]][1]))
                elif kc[11] >= THR and kc[12] >= THR:
                    fin_y.append(float((kp[11][1] + kp[12][1]) / 2))
                else:
                    fin_y.append(None)
        idx += 1
    cap.release()

    dur = idx / fps if fps else 0
    rate = 100.0 * detected / processed if processed else 0
    sc_vals = [s for s in scales if s]
    scale_med = float(np.median(sc_vals)) if sc_vals else None
    kicks_pp, amp_px = count_kicks(fin_y, scale_med)
    fin_amp_torso = (amp_px / scale_med) if (amp_px and scale_med) else None

    def stats(vc):
        aa = np.array([v for v, _ in vc], dtype=float)
        cc = np.array([c for _, c in vc], dtype=float)
        return {"mean": float(aa.mean()), "std": float(aa.std()),
                "p10": float(np.percentile(aa, 10)), "p90": float(np.percentile(aa, 90)),
                "n": int(aa.size), "conf": float(cc.mean())}

    angles_stats = {lab: stats(v) for lab, v in agg.items() if v}
    if pitches:
        pj = np.array(pitches, dtype=float)
        body_pitch = {"mean": float(pj.mean()), "absmean": float(np.abs(pj).mean()),
                      "std": float(pj.std()), "n": int(pj.size)}
    else:
        body_pitch = {}

    # Keep the overlay payload bounded on long clips by striding frames.
    if len(pose_frames) > 500:
        s = len(pose_frames) / 500.0
        pose_frames = [pose_frames[int(i * s)] for i in range(500)]
    pose = {
        "fps": round(fps, 2) if fps else 0.0,
        "width": W, "height": H,
        "keypointNames": list(NAMES),
        "skeleton": [[int(a), int(b)] for a, b in SKELETON],
        "frames": pose_frames,
        "demo": False,
    }

    return {
        "detection_rate_pct": round(rate, 1),
        "frames_processed": processed,
        "frames_with_swimmer": detected,
        "kick_count": kicks_pp,
        "kick_rate_per_min": round(kicks_pp / dur * 60, 1) if dur else None,
        "body_pitch": body_pitch,
        "fin_amplitude_torsolen": round(fin_amp_torso, 3) if fin_amp_torso else None,
        "angles": angles_stats,
        "pose": pose,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--weights", default="best.pt")
    ap.add_argument("--device", default=None, help="0 for GPU, cpu for CPU")
    ap.add_argument("--sample-every", type=int, default=2)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--max-frames", type=int, default=None)
    ap.add_argument("--show", default="all", help="which points/angles to draw (see header)")
    ap.add_argument("--no-smooth", action="store_true", help="disable temporal smoothing")
    ap.add_argument("--smooth-alpha", type=float, default=0.45,
                    help="EMA factor 0..1 (lower = smoother)")
    ap.add_argument("--view", action="store_true",
                    help="play a live window while the model runs (q quit, space pause)")
    ap.add_argument("--view-scale", type=float, default=None,
                    help="scale the live window (default: fit to ~1280px wide)")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "finswim_out"))
    a = ap.parse_args()

    try:
        import cv2
        import numpy as np
        from ultralytics import YOLO
    except Exception as e:
        print(f"ERROR: need ultralytics + opencv ({e}). Run: pip install ultralytics")
        return 2
    if not os.path.exists(a.weights):
        print(f"ERROR: weights not found: {a.weights} (did you rename 'best .pt' -> 'best.pt'?)")
        return 2
    if not os.path.exists(a.video):
        print(f"ERROR: video not found: {a.video}")
        return 2

    show_kpts, show_angles = parse_show(a.show)
    show_pitch = {N["chest"], N["l_hip"], N["r_hip"]} <= show_kpts
    os.makedirs(a.out, exist_ok=True)
    model = YOLO(a.weights)

    cap = cv2.VideoCapture(a.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    diag = (W * W + H * H) ** 0.5
    step = max(1, a.sample_every)
    writer = cv2.VideoWriter(os.path.join(a.out, "annotated.mp4"),
                             cv2.VideoWriter_fourcc(*"mp4v"), max(1.0, fps / step), (W, H))

    smoother = None if a.no_smooth else KPSmoother(len(NAMES), alpha=a.smooth_alpha)
    view_ok = bool(a.view)
    win = "SWIM AI - live (q quit, space pause)"
    if view_ok and a.view_scale is None:
        a.view_scale = min(1.0, 1280.0 / W) if W else 1.0
    idx = processed = detected = saved = kicks_live = 0
    fin_hist, fin_y, scales = [], [], []
    agg = {lab: [] for lab, *_ in ANGLES}
    pitches = []
    print(f"[1/2] Running your model on {os.path.basename(a.video)}  (showing: {a.show}"
          f"{', smoothing on' if smoother else ', smoothing OFF'}) ...")
    if view_ok:
        print("      live view on - watch the window; press q to quit, space to pause.")
    while True:
        ok, frame = cap.read()
        if not ok or (a.max_frames and idx >= a.max_frames):
            break
        if idx % step == 0:
            processed += 1
            r = model.predict(frame, conf=a.conf, device=a.device, verbose=False)[0]
            ann = frame
            if r.keypoints is not None and len(r.keypoints) > 0:
                bi = 0
                if r.boxes is not None and len(r.boxes) > 0:
                    bi = int(np.argmax(r.boxes.conf.cpu().numpy()))
                kp = r.keypoints.xy.cpu().numpy()[bi]                  # (17,2)
                kc = (r.keypoints.conf.cpu().numpy()[bi]
                      if r.keypoints.conf is not None else np.ones(len(kp)))
                if smoother is not None:
                    kp, kc = smoother.update(kp, kc, diag)
                detected += 1
                ann = draw(frame.copy(), kp, kc, agg, pitches,
                           show_kpts, show_angles, show_pitch, cv2, np)
                # body scale (shoulder-mid -> hip-mid) for amplitude normalisation
                sc = None
                if kc[1] >= THR and kc[2] >= THR and kc[7] >= THR and kc[8] >= THR:
                    sm = (kp[1] + kp[2]) / 2; hm = (kp[7] + kp[8]) / 2
                    sc = float(((sm - hm) ** 2).sum()) ** 0.5
                elif kc[N["chest"]] >= THR and kc[7] >= THR and kc[8] >= THR:
                    hm = (kp[7] + kp[8]) / 2
                    sc = float(((kp[N["chest"]] - hm) ** 2).sum()) ** 0.5
                scales.append(sc)
                # fin vertical position for kick/amplitude (fallback: ankle mid)
                if kc[N["center_fin"]] >= THR:
                    fy = float(kp[N["center_fin"]][1])
                elif kc[11] >= THR and kc[12] >= THR:
                    fy = float((kp[11][1] + kp[12][1]) / 2)
                else:
                    fy = None
                fin_y.append(fy)
                if fy is not None:
                    fin_hist.append(fy)
                    if len(fin_hist) >= 3:
                        x, y, z = fin_hist[-3:]
                        if y < x and y <= z and (max(fin_hist) - min(fin_hist)) > 4:
                            kicks_live += 1
                cv2.putText(ann, f"kicks~{kicks_live}", (12, H - 16),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
                if saved < 8 and detected % 4 == 0:
                    cv2.imwrite(os.path.join(a.out, f"frame_{idx:05d}.jpg"), ann)
                    saved += 1
            writer.write(ann)
            if view_ok:
                view_ok, quit_now = show_frame(ann, cv2, a.view_scale, win)
                if quit_now:
                    print("      stopped by user (q) - finalising what was processed so far.")
                    break
        idx += 1
    cap.release()
    if a.view:
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass

    dur = idx / fps if fps else 0
    rate = 100.0 * detected / processed if processed else 0
    sc_vals = [s for s in scales if s]
    scale_med = float(np.median(sc_vals)) if sc_vals else None
    kicks_pp, amp_px = count_kicks(fin_y, scale_med)
    kicks_final = kicks_pp or kicks_live
    fin_amp_torso = (amp_px / scale_med) if (amp_px and scale_med) else None

    def stats(vc):
        aa = np.array([v for v, _ in vc], dtype=float)
        cc = np.array([c for _, c in vc], dtype=float)
        return {"mean": float(aa.mean()), "std": float(aa.std()),
                "p10": float(np.percentile(aa, 10)), "p90": float(np.percentile(aa, 90)),
                "n": int(aa.size), "conf": float(cc.mean())}
    angles_stats = {lab: stats(v) for lab, v in agg.items() if v}
    if pitches:
        pj = np.array(pitches, dtype=float)
        body_pitch = {"mean": float(pj.mean()), "absmean": float(np.abs(pj).mean()),
                      "std": float(pj.std()), "n": int(pj.size)}
    else:
        body_pitch = {}

    measurements = {
        "detection_rate_pct": round(rate, 1),
        "kick_count": kicks_final,
        "kick_rate_per_min": round(kicks_final / dur * 60, 1) if dur else None,
        "body_pitch": body_pitch,
        "fin_amplitude_torsolen": round(fin_amp_torso, 3) if fin_amp_torso else None,
        "angles": angles_stats,
    }
    summary = {
        "video": os.path.basename(a.video),
        "frames_processed": processed, "frames_with_swimmer": detected,
        "detection_rate_pct": round(rate, 1),
        "kick_count": kicks_final,
        "kick_rate_per_min": measurements["kick_rate_per_min"],
        "mean_body_pitch_deg": round(body_pitch["mean"], 1) if body_pitch else None,
        "fin_amplitude_torsolen": measurements["fin_amplitude_torsolen"],
        "mean_angles_deg": {lab: round(s["mean"], 1) for lab, s in angles_stats.items()},
    }
    json.dump(summary, open(os.path.join(a.out, "metrics.json"), "w"), indent=2)

    # ---- coaching ----
    report = None
    if build_finswim_coaching is not None:
        try:
            report = build_finswim_coaching(measurements)
            json.dump(report, open(os.path.join(a.out, "coaching.json"), "w"), indent=2)
            with open(os.path.join(a.out, "coaching_report.md"), "w", encoding="utf-8") as fh:
                fh.write(render_report(report))
        except Exception as e:
            print("  (coaching step skipped:", e, ")")
            report = None

    # ---- plain-language coaching note (local, no external API) ----
    if report is not None:
        try:
            from coaching.narrate import build_narrative
            note = build_narrative(report)
            with open(os.path.join(a.out, "coaching_note.txt"), "w", encoding="utf-8") as fh:
                fh.write(note["text"] + "\n")
            report["coaching_note"] = note["text"]
        except Exception as e:
            print("  (coaching note step skipped:", e, ")")

    # burn a coaching card onto the end of the video + save it as an image
    if report is not None and card_lines is not None:
        card = render_card(np.zeros((H, W, 3), np.uint8), report, cv2)
        cv2.imwrite(os.path.join(a.out, "coaching_card.jpg"), card)
        for _ in range(int(max(1.0, fps / step) * 2)):
            writer.write(card)
    writer.release()

    print(f"[2/2] Done. swimmer detected in {detected}/{processed} frames ({rate:.0f}%).")
    print(json.dumps(summary, indent=2))
    if report is not None:
        print("\n=== COACHING (camera-facing side) ===")
        print(report["summary"])
        for d in report["dimensions"]:
            sc = "n/a" if d["score"] is None else f"{d['score']:.0f}/100"
            print(f"  {d['name']:<11} {sc:<8} {d['rating']}")
        if report["faults"]:
            print(" Faults:")
            for f in report["faults"]:
                print("   -", f)
        if report["drills"]:
            print(" Drills:")
            for dr in report["drills"]:
                print(f"   - {dr['name']} ({dr['for']}) - {dr['reps']}")
        if report.get("coaching_note"):
            print("\n --- Coaching note ---")
            print(" " + report["coaching_note"].replace("\n", "\n "))
        print(f" Full report: {os.path.join(a.out, 'coaching_report.md')}")
    print(f"\nOpen {a.out}/annotated.mp4  (skeleton + angles + coaching card).")
    if rate < 40:
        print("Low detection - the model may need more/clearer labelled frames of this footage.")
    return 0


def draw(frame, kp, kc, agg, pitches, show_kpts, show_angles, show_pitch, cv2, np):
    # skeleton (only between selected, confident points)
    for i, j in SKELETON:
        if i in show_kpts and j in show_kpts and kc[i] >= THR and kc[j] >= THR:
            cv2.line(frame, tuple(kp[i].astype(int)), tuple(kp[j].astype(int)),
                     (0, 220, 255), 2, cv2.LINE_AA)
    for i in range(len(kp)):
        if i in show_kpts and kc[i] >= THR:
            cv2.circle(frame, tuple(kp[i].astype(int)), 4, (0, 0, 255), -1, cv2.LINE_AA)
    # joint angles: compute ALL (coaching uses them), draw only the selected ones
    rows = []
    for lab, ia, ib, ic in ANGLES:
        mn = min(kc[ia], kc[ib], kc[ic])
        if mn >= THR:
            ang = angle(kp[ia], kp[ib], kp[ic])
            if ang is not None:
                agg[lab].append((ang, float(mn)))
                if lab in show_angles:
                    x, y = kp[ib].astype(int)
                    cv2.putText(frame, f"{ang:.0f}", (int(x) + 6, int(y) - 6),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 180, 0), 2, cv2.LINE_AA)
                    rows.append((lab, ang))
    # body pitch: chest -> hip midpoint vs horizontal (always recorded)
    if kc[N["chest"]] >= THR and kc[N["l_hip"]] >= THR and kc[N["r_hip"]] >= THR:
        hipm = (kp[N["l_hip"]] + kp[N["r_hip"]]) / 2
        d = hipm - kp[N["chest"]]
        pitch = round(math.degrees(math.atan2(d[1], abs(d[0]) + 1e-6)), 1)
        pitches.append(pitch)
        if show_pitch:
            rows.insert(0, ("Body pitch", pitch))
    # HUD panel (only what you chose to show)
    if rows:
        x0, y0, w = 10, 10, 220
        over = frame.copy()
        cv2.rectangle(over, (x0, y0), (x0 + w, y0 + 24 + 18 * len(rows)), (20, 30, 45), -1)
        cv2.addWeighted(over, 0.6, frame, 0.4, 0, frame)
        cv2.putText(frame, "SWIM AI", (x0 + 8, y0 + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (255, 180, 0), 2, cv2.LINE_AA)
        yy = y0 + 40
        for lab, val in rows:
            cv2.putText(frame, f"{lab}", (x0 + 8, yy), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                        (180, 200, 215), 1, cv2.LINE_AA)
            cv2.putText(frame, f"{val}", (x0 + w - 52, yy), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                        (255, 255, 255), 1, cv2.LINE_AA)
            yy += 18
    return frame


def show_frame(img, cv2, scale, win, delay=1):
    """Play one frame in a live window. Returns (still_ok, quit_requested).
    Falls back gracefully if OpenCV has no GUI (headless build)."""
    try:
        disp = img
        if scale and scale != 1.0:
            disp = cv2.resize(img, None, fx=scale, fy=scale)
        cv2.imshow(win, disp)
        k = cv2.waitKey(delay) & 0xFF
        if k in (ord("q"), 27):              # q or Esc -> stop
            return True, True
        if k == ord(" "):                    # space -> pause until any key
            cv2.waitKey(0)
        return True, False
    except Exception as e:
        print(f"      (live view unavailable: {e}. Need GUI OpenCV: pip install opencv-python. "
              f"Writing the video file instead.)")
        return False, False


def render_card(img, report, cv2):
    lines = card_lines(report)
    cv2.putText(img, "SWIM AI  -  technique", (40, 70),
                cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 180, 0), 2, cv2.LINE_AA)
    y = 130
    for ln in lines:
        col, sc = (235, 235, 235), 0.8
        if ln.startswith("TECHNIQUE"):
            col, sc = (120, 255, 180), 1.0
        elif ln.startswith("! "):
            col = (90, 130, 255)
        cv2.putText(img, ln, (40, y), cv2.FONT_HERSHEY_SIMPLEX, sc, col, 2, cv2.LINE_AA)
        y += 42
    return img


if __name__ == "__main__":
    raise SystemExit(main())
