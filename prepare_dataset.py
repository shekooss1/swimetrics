#!/usr/bin/env python3
"""
Dataset prep for training a monofin pose model
==============================================
Turns raw clips into a clean, label-ready image set:
  - crops each frame to the swim band (drops letterbox + title/logo overlays),
  - skips blurry frames (low focus) and near-duplicates,
  - writes images to dataset/images/ ready to label with the FINSWIM-20 schema.

    python prepare_dataset.py --videos C:\\Swimming-analysis\\ai\\videos --out dataset

Then label the frames (joints + monofin) using the 20-keypoint FINSWIM schema
(see train/LABELING.md), and train with train/train_pose.py on a Colab GPU.
"""

from __future__ import annotations
import argparse, glob, os
import cv2, numpy as np


def swim_band(cap, n, H):
    cap.set(cv2.CAP_PROP_POS_FRAMES, n // 2); ok, mid = cap.read()
    if not ok:
        return int(H * 0.33), int(H * 0.78)
    g = cv2.cvtColor(mid, cv2.COLOR_BGR2GRAY); br = g.mean(axis=1) > 55
    best = (int(H * 0.33), int(H * 0.78)); s = None
    for y in range(H):
        if br[y] and s is None:
            s = y
        if (not br[y] or y == H - 1) and s is not None:
            if y - s > best[1] - best[0]:
                best = (s, y)
            s = None
    return best


def sharpness(img):
    return cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", default="/sessions/zen-upbeat-noether/mnt/videos")
    ap.add_argument("--out", default="dataset")
    ap.add_argument("--per-clip", type=int, default=30)
    ap.add_argument("--min-sharp", type=float, default=40.0)
    ap.add_argument("--skip", nargs="*", default=["under_3", "under5"])
    args = ap.parse_args()

    img_dir = os.path.join(args.out, "images")
    os.makedirs(img_dir, exist_ok=True)
    vids = sorted(glob.glob(os.path.join(args.videos, "*.mp4")))
    kept = 0; montage = []
    for v in vids:
        stem = os.path.splitext(os.path.basename(v))[0].replace(" ", "_")[:24]
        if any(sk in stem for sk in args.skip):
            continue
        cap = cv2.VideoCapture(v)
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if n < 5:
            cap.release(); continue
        y0, y1 = swim_band(cap, n, H)
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        lo, hi = int(n * 0.08), int(n * 0.92)
        stride = max(1, (hi - lo) // max(1, args.per_clip))
        prev = None; c = 0; cur = -1
        while c < args.per_clip:
            if not cap.grab():                 # cheap skip, no decode
                break
            cur += 1
            if cur < lo:
                continue
            if cur > hi:
                break
            if (cur - lo) % stride:
                continue
            ok, fr = cap.retrieve()            # decode only sampled frames
            if not ok:
                continue
            crop = fr[y0:y1]
            if crop.size == 0 or sharpness(crop) < args.min_sharp:
                continue
            small = cv2.resize(crop, (64, 36)).astype(int)
            if prev is not None and np.mean(np.abs(small - prev)) < 6:
                continue                       # near-duplicate
            prev = small
            cv2.imwrite(os.path.join(img_dir, f"{stem}_{cur:05d}.jpg"), crop)
            kept += 1; c += 1
            if len(montage) < 12 and c == 2:
                montage.append(cv2.resize(crop, (320, 180)))
        cap.release()
        print(f"  {stem:26s} band=[{y0},{y1}] kept {c}")
    if montage:
        while len(montage) < 12:
            montage.append(np.zeros((180, 320, 3), np.uint8))
        rows = [np.hstack(montage[i:i + 4]) for i in range(0, 12, 4)]
        cv2.imwrite(os.path.join(args.out, "preview_montage.jpg"), np.vstack(rows))
    print(f"\nDataset ready: {kept} label-ready images in {img_dir}")
    print("Next: label them (train/LABELING.md), then train (train/train_pose.py).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
