#!/usr/bin/env python3
"""
Real video analysis (no manual labelling)
=========================================
Runs the REAL YOLOv8 detector + FINSWIM-20 pose over a swimming video, draws the
skeleton on the swimmer (proof of tracking), auto-calibrates pixel->distance from
the tracked motion, and derives markers / splits / strokes — then writes an
annotated video, sample frames, a JSON report and a PDF.

    pip install ultralytics                       # one-time (pulls torch + weights)
    python analyze_video.py race.mp4 --swimmer "Name" --distance 50 --course LCM
    # GPU:   add  --device cuda
    # faster CPU: add  --sample-every 5  --max-frames 900

Outputs land in ./analysis_out/ :  annotated.mp4, frame_*.jpg, report.json, report.pdf

Note on calibration: with a fixed side-on shot of one length, mapping the
swimmer's tracked x-extent to [0, distance] is a good approximation. If the
camera pans to follow the swimmer, the split distances are rough — but the pose
tracking (annotated frames) is real either way.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def main() -> int:
    ap = argparse.ArgumentParser(description="Real ML race analysis from a video.")
    ap.add_argument("video", help="path to a video file")
    ap.add_argument("--swimmer", default="Swimmer")
    ap.add_argument("--stroke", default="freestyle",
                    help="freestyle|backstroke|breaststroke|butterfly|monofin|bi-fins")
    ap.add_argument("--course", default="LCM", help="LCM|SCM|SCY")
    ap.add_argument("--distance", type=float, default=50.0)
    ap.add_argument("--device", default="cpu", help="cpu|cuda")
    ap.add_argument("--detector", default="n", help="YOLO detector size n|s|m")
    ap.add_argument("--pose", default="yolov8n-pose.pt", help="pose weights")
    ap.add_argument("--sample-every", type=int, default=3, help="process every Nth frame")
    ap.add_argument("--max-frames", type=int, default=None)
    ap.add_argument("--out", default=os.path.join(ROOT, "analysis_out"))
    ap.add_argument("--no-video", action="store_true", help="skip annotated video")
    args = ap.parse_args()

    # --- deps ---
    try:
        import cv2
        import numpy as np  # noqa: F401
    except Exception as e:
        print(f"ERROR: OpenCV/numpy missing ({e}).")
        return 2
    try:
        import ultralytics  # noqa: F401
    except Exception:
        print("ERROR: ultralytics not installed. Run:  pip install ultralytics")
        return 2

    if not os.path.exists(args.video):
        print(f"ERROR: video not found: {args.video}")
        return 2

    from models.swimmer_detector import DetectorConfig
    from models.pose_estimator import PoseEstimatorConfig
    from ml_engine import MLEngine
    from race.events import (RaceConfig, Stroke, Course, RaceData,
                             Marker, StrokeEvent, DiveStart, LengthStrokeCount)
    from race.auto_detect import (crossings_from_trajectory, detect_strokes_from_poses,
                                  _estimate_gun, default_marker_distances, LinearCalibration)
    from race import analyze, format_time
    from race.pdf_export import export_pdf
    from coaching.race_coach import build_coaching
    import overlay as ov

    os.makedirs(args.out, exist_ok=True)
    half = args.device != "cpu"

    print(f"[1/5] Loading REAL models (detector=yolov8{args.detector}, pose={args.pose}); "
          f"first run downloads weights...")
    engine = MLEngine(
        detector_cfg=DetectorConfig(model_size=args.detector, device=args.device, half=half),
        pose_cfg=PoseEstimatorConfig(yolo_model=args.pose, device=args.device, half=half),
    )
    engine.load()

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        print(f"ERROR: cannot open video: {args.video}")
        return 2
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    step = max(1, int(args.sample_every))
    writer = None
    if not args.no_video:
        writer = cv2.VideoWriter(os.path.join(args.out, "annotated.mp4"),
                                 cv2.VideoWriter_fourcc(*"mp4v"),
                                 max(1.0, fps / step), (W, H))

    print(f"[2/5] Tracking swimmer  (fps={fps:.1f}, {W}x{H}, every {step} frames)...")
    poses, samples_px = [], []
    idx = processed = detected = saved = 0
    while True:
        ok, frame = cap.read()
        if not ok or (args.max_frames and idx >= args.max_frames):
            break
        if idx % step == 0:
            out = engine.process_frame(frame, frame_idx=idx)
            processed += 1
            ann = frame
            if out.pose is not None:
                detected += 1
                poses.append(out.pose)
                kps = out.pose.keypoints; scs = out.pose.scores
                xs = kps[[5, 6, 11, 12], 0]
                samples_px.append((idx / fps, float(xs.mean())))
                ann = frame.copy()
                ov.draw_skeleton_angles(ann, kps, scs)          # skeleton + joint angles
                _ang = ov.compute_stroke_angles(kps, scs)
                _pitch = None
                if scs[5] > 0.3 and scs[11] > 0.3:
                    _pitch = round(float(np.degrees(np.arctan2(
                        kps[11][1] - kps[5][1], abs(kps[11][0] - kps[5][0]) + 1e-6))), 1)
                ov.draw_hud(ann, ov.feature_dict(body_pitch=_pitch, angles=_ang), "SWIM AI")
                if saved < 8 and detected % 4 == 0:
                    cv2.imwrite(os.path.join(args.out, f"frame_{idx:05d}.jpg"), ann)
                    saved += 1
            if writer is not None:
                writer.write(ann)
        idx += 1
    cap.release()
    if writer is not None:
        writer.release()

    rate = (detected / processed * 100.0) if processed else 0.0
    print(f"[3/5] Processed {processed} frames; swimmer detected in {detected} "
          f"({rate:.0f}%).  Saved {saved} annotated frames.")
    if detected < 3:
        print("    Swimmer rarely detected (underwater / unusual angle / low res). "
              "The annotated frames still show what the model saw.")

    cfg = RaceConfig(swimmer=args.swimmer, stroke=Stroke(args.stroke),
                     course=Course(args.course), distance_m=args.distance)

    # --- auto-calibration from tracked x-extent (no manual labelling) ---
    race = None
    if len(samples_px) >= 3:
        xs = [c for _, c in samples_px]
        xmin, xmax = min(xs), max(xs)
        if xmax - xmin > 1.0:
            cal = LinearCalibration(xmin, 0.0, xmax, cfg.distance_m)
            samples = [(t, cal.distance(c)) for t, c in samples_px]
            if samples[-1][1] < samples[0][1]:            # swimmer moved right->left
                samples = [(t, cfg.distance_m - d) for t, d in samples]
            print("[4/5] Auto-calibrated from tracked motion "
                  f"(x {xmin:.0f}->{xmax:.0f}px  =>  0->{cfg.distance_m:g}m).")
            dists = default_marker_distances(cfg)
            cross = crossings_from_trajectory(samples, dists)
            gun = _estimate_gun(samples, cross)
            markers = [Marker(d, t, auto=True) for d, t in sorted(cross.items())]
            stroke_t = detect_strokes_from_poses(poses, fps)
            strokes = [StrokeEvent(video_time_s=t, auto=True) for t in stroke_t]
            race = RaceData(config=cfg, start_video_time_s=gun, markers=markers,
                            strokes=strokes,
                            length_counts=[LengthStrokeCount(i + 1, 0)
                                           for i in range(cfg.num_lengths)],
                            dive=DiveStart(gun_time_s=gun,
                                           breakout_time_s=(min(stroke_t) if stroke_t else None)),
                            fps=fps)

    if race is None:
        print("[4/5] Not enough tracking to derive splits; writing a frames-only result.")
        return _finish_partial(args, processed, detected)

    rep = analyze(race).to_dict()
    coaching = build_coaching(race)
    with open(os.path.join(args.out, "report.json"), "w") as fh:
        json.dump({"report": rep, "coaching": coaching, "race": race.to_dict()}, fh, indent=2)
    export_pdf(rep, os.path.join(args.out, "report.pdf"), coaching=coaching)

    print("[5/5] Done. Real auto-detected result:")
    print(f"    Final time : {rep['summary']['final_time']}  ({detected} pose frames)")
    print("    Markers    :")
    for m in rep["markers"]:
        if m["distance_m"] > 0:
            print(f"        {int(m['distance_m']):>3}m  ->  {format_time(m['race_time_s'])}")
    print(f"    Strokes detected: {len(race.strokes)}")
    print(f"\n    See: {args.out}/annotated.mp4 , frame_*.jpg , report.pdf")
    print("    (Splits are approximate from auto-calibration; open the GUI to fine-tune.)")
    return 0


def _finish_partial(args, processed, detected) -> int:
    print(f"\n    Saved annotated frames to {args.out}/ (frame_*.jpg). "
          f"Detected swimmer in {detected}/{processed} sampled frames.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
