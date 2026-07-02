#!/usr/bin/env python3
"""
Active-learning pre-labeler
===========================
Runs a pose model over dataset/images/*.jpg and writes YOLO-pose **pre-label**
.txt files for you to review/correct in your labeler. This is how you scale from
~50 hand-labelled frames to hundreds, fast:

    1) hand-label ~50 clear frames (Roboflow/CVAT)  ->  split + train (train_finswim.py)
    2) python auto_label.py --weights runs/finswim_pose/weights/best.pt
    3) fix the obvious mistakes in your labeler  ->  retrain
    each loop the model pre-labels better, so corrections get faster.

(`--weights yolov8n-pose.pt` gives a rough COCO-17 bootstrap — body joints only,
the monofin points come out 0 and you add them by hand.)
"""
import argparse, glob, os


def lab_path(out, p):
    return os.path.join(out, os.path.splitext(os.path.basename(p))[0] + ".txt")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="yolov8n-pose.pt")
    ap.add_argument("--images", default="dataset/images")
    ap.add_argument("--out", default="dataset/labels")
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--nkpt", type=int, default=20)
    a = ap.parse_args()

    try:
        from ultralytics import YOLO
        import numpy as np
    except Exception:
        print("pip install ultralytics first.")
        return 2

    os.makedirs(a.out, exist_ok=True)
    model = YOLO(a.weights)
    imgs = sorted(glob.glob(os.path.join(a.images, "*.jpg")))
    written = 0
    for p in imgs:
        r = model.predict(p, conf=a.conf, verbose=False)[0]
        if r.boxes is None or len(r.boxes) == 0:
            open(lab_path(a.out, p), "w").close()      # empty = no swimmer here
            continue
        bi = int(np.argmax(r.boxes.conf.cpu().numpy()))
        x, y, w, h = r.boxes.xywhn.cpu().numpy()[bi]
        kp = r.keypoints.xyn.cpu().numpy()[bi] if r.keypoints is not None else None
        kc = (r.keypoints.conf.cpu().numpy()[bi]
              if (r.keypoints is not None and r.keypoints.conf is not None) else None)
        parts = ["0", f"{x:.6f}", f"{y:.6f}", f"{w:.6f}", f"{h:.6f}"]
        for i in range(a.nkpt):
            if kp is not None and i < len(kp):
                vis = 2 if (kc is None or kc[i] > 0.3) else 1
                parts += [f"{kp[i][0]:.6f}", f"{kp[i][1]:.6f}", str(vis)]
            else:
                parts += ["0", "0", "0"]               # fin/unknown -> fix in labeler
        open(lab_path(a.out, p), "w").write(" ".join(parts) + "\n")
        written += 1
    print(f"Wrote {written} pre-label files to {a.out}. REVIEW + FIX before training.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
