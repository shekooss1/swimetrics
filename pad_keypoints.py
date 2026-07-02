#!/usr/bin/env python3
"""
Pad keypoint labels to FINSWIM-20
=================================
A borrowed swimmer pose dataset usually has the 17 COCO body keypoints but NOT
the 3 monofin points. YOLO-pose needs every label in a dataset to have the SAME
keypoint count, so this pads each annotation from N (e.g. 17) up to 20 by
appending the missing points as "0 0 0" (visibility 0 = not labeled).

Ultralytics ignores visibility-0 keypoints in the loss, so the model learns the
17 body points from BOTH datasets and the 3 monofin points only from your
finswimming frames.

PREREQUISITE — keypoint order must match. The borrowed set must already be in
COCO order:
  nose, L_eye, R_eye, L_ear, R_ear, L_shoulder, R_shoulder, L_elbow, R_elbow,
  L_wrist, R_wrist, L_hip, R_hip, L_knee, R_knee, L_ankle, R_ankle
which is exactly FINSWIM 0-16. If its order differs, remap before padding.

Usage (run on the borrowed dataset's YOLO-pose label folders, e.g. train/ + val/):
    python pad_keypoints.py --labels "C:\\path\\borrowed\\train\\labels" --kpts 20
    python pad_keypoints.py --labels "C:\\path\\borrowed\\valid\\labels" --kpts 20
Then merge those images+labels into your finswimming dataset and train as usual.
"""
import argparse
import glob
import os


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", required=True,
                    help="folder of YOLO-pose .txt label files to pad in place")
    ap.add_argument("--kpts", type=int, default=20, help="target keypoint count")
    ap.add_argument("--dry-run", action="store_true", help="report only, don't write")
    a = ap.parse_args()

    files = glob.glob(os.path.join(a.labels, "*.txt"))
    if not files:
        print(f"No .txt label files in {a.labels}")
        return 1

    padded_objs = 0
    counts_seen = set()
    for f in files:
        new_lines = []
        for line in open(f):
            p = line.split()
            if len(p) < 5:                      # blank / malformed -> keep as-is
                new_lines.append(line.rstrip("\n"))
                continue
            ncur = (len(p) - 5) // 3            # current keypoint count
            counts_seen.add(ncur)
            if ncur < a.kpts:
                p = p + ["0", "0", "0"] * (a.kpts - ncur)   # append missing pts, v=0
                padded_objs += 1
            elif ncur > a.kpts:
                p = p[:5 + a.kpts * 3]          # trim extras (rare)
            new_lines.append(" ".join(p))
        if not a.dry_run:
            with open(f, "w") as fh:
                fh.write("\n".join(new_lines) + "\n")

    print(f"Files: {len(files)} | source keypoint counts seen: {sorted(counts_seen)}")
    print(f"{'WOULD pad' if a.dry_run else 'Padded'} {padded_objs} annotations to "
          f"{a.kpts} keypoints (added monofin slots as visibility 0).")
    if len(counts_seen) > 1:
        print("WARNING: mixed source counts — double-check the dataset's schema/order.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
