#!/usr/bin/env python3
"""
Pipeline CLI
============
  python -m pipeline.run --selftest
      Runs stages 2-6 on synthetic frames for monofin + freestyle (NO model,
      NO torch) - proves the wiring and prints the reports.

  python -m pipeline.run --video clip.mp4 --weights best.pt --discipline monofin
      Full pipeline on real footage (needs ultralytics + opencv for stage 1).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pipeline.schema import Discipline, KeypointFrame, IDX, KEYPOINTS
from pipeline import segmentation, faults as faultmod, report as reportmod


def run_frames(frames, discipline, out=None):
    d = Discipline(discipline)
    cycles = (segmentation.segment_kick_cycles(frames) if d == Discipline.MONOFIN
              else segmentation.segment_stroke_cycles(frames, "r"))
    fs = faultmod.detect(d.value, frames, cycles)
    meta = {"frames": len(frames), "cycles": len(cycles),
            "duration_s": round(frames[-1].t - frames[0].t, 2) if len(frames) > 1 else 0}
    rep = reportmod.build_report(d.value, fs, meta)
    rep["narrative"] = reportmod.generate_coaching_text(rep)   # prompt only unless llm wired
    if out:
        os.makedirs(out, exist_ok=True)
        json.dump(rep, open(os.path.join(out, "report.json"), "w"), indent=2, default=str)
        with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as fh:
            fh.write(reportmod.render_text(rep))
    return rep


def run_video(video, weights, discipline, device=None, sample_every=2, out="pipeline_out"):
    from pipeline.pose import YoloPose
    frames = list(YoloPose(weights, device=device).frames(video, sample_every=sample_every))
    if not frames:
        print("No frames with a detected swimmer - check the weights/footage.")
        return None
    return run_frames(frames, discipline, out)


# --- synthetic self-test data (deterministic; no model needed) --------------
def _frame(i, pts, conf=0.6):
    xy = [[0.0, 0.0] for _ in range(len(KEYPOINTS))]
    cf = [conf] * len(KEYPOINTS)
    for name, (x, y) in pts.items():
        xy[IDX[name]] = [float(x), float(y)]
    return KeypointFrame(i, i / 30.0, xy, cf)


def _synth_monofin(n=120):
    """Flat body, straight arms, fin oscillating, knees bent to ~90deg (over-bend)."""
    frames = []
    for i in range(n):
        fy = 200 + 20 * math.sin(i * 0.4)
        frames.append(_frame(i, {
            "nose": (610, 200), "chest": (560, 200),
            "l_shoulder": (550, 190), "r_shoulder": (550, 210),
            "l_elbow": (590, 190), "r_elbow": (590, 210),
            "l_wrist": (630, 190), "r_wrist": (630, 210),
            "l_hip": (450, 192), "r_hip": (450, 208),
            "l_knee": (430, 212), "r_knee": (430, 188),
            "l_ankle": (450, 232), "r_ankle": (450, 168),
            "left_fin": (370, fy - 20), "right_fin": (370, fy + 20),
            "center_fin": (360, fy),
        }))
    return frames


def _synth_freestyle(n=90):
    """Straight arms held out front = dropped/straight-arm catch on both sides."""
    frames = []
    for i in range(n):
        frames.append(_frame(i, {
            "nose": (620, 200), "chest": (560, 200),
            "l_shoulder": (560, 196), "r_shoulder": (560, 204),
            "l_elbow": (600, 196), "r_elbow": (600, 204),
            "l_wrist": (640, 196), "r_wrist": (640, 204),
            "l_hip": (450, 196), "r_hip": (450, 204),
            "l_knee": (410, 196), "r_knee": (410, 204),
            "l_ankle": (370, 196), "r_ankle": (370, 204),
        }))
    return frames


def _selftest():
    for disc, frames in (("monofin", _synth_monofin()), ("freestyle", _synth_freestyle())):
        print("=" * 66)
        print(f"SELF-TEST - {disc}  (synthetic frames, no model)")
        rep = run_frames(frames, disc, out=None)
        print(reportmod.render_text(rep))
        n = rep["narrative"]
        print("\n[stage 6] LLM prompt built:", "yes" if n["prompt"] else "no",
              "| narrative:", n["text"] or "(supply llm_call to generate)")
    print("=" * 66)
    print("Self-test OK: segmentation -> faults -> drills -> LLM prompt runs end-to-end.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true", help="synthetic end-to-end test (no model)")
    ap.add_argument("--video")
    ap.add_argument("--weights", default="best.pt")
    ap.add_argument("--discipline", default="monofin", choices=[d.value for d in Discipline])
    ap.add_argument("--device", default=None, help="0 for GPU, cpu for CPU")
    ap.add_argument("--sample-every", type=int, default=2)
    ap.add_argument("--out", default="pipeline_out")
    a = ap.parse_args()
    if a.selftest:
        _selftest()
        return 0
    if not a.video:
        print("Usage: --video clip.mp4 --weights best.pt --discipline monofin   (or --selftest)")
        return 2
    rep = run_video(a.video, a.weights, a.discipline, a.device, a.sample_every, a.out)
    if rep:
        print(reportmod.render_text(rep))
        print(f"\nWrote {a.out}/report.json and report.md")
        print("Stage 6: send report['narrative']['prompt'] to your LLM for the written report.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
