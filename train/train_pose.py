#!/usr/bin/env python3
"""
Fine-tune a monofin pose model (FINSWIM-20)
==========================================
Run on a GPU (Google Colab free tier is enough to start).

    pip install ultralytics
    python train/train_pose.py --epochs 120 --imgsz 640 --batch 16

It fine-tunes YOLOv8-pose to predict the 20 FINSWIM keypoints (body joints +
monofin) on your labelled frames. The result, best.pt, drops straight into the
app:

    PoseEstimatorConfig(yolo_model="runs/finswim_pose/weights/best.pt")

so analyze_video.py / the GUI then produce real joint angles on the overlay.
"""

from __future__ import annotations
import argparse, os, sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(os.path.dirname(__file__), "finswim_pose.yaml"))
    ap.add_argument("--model", default="yolov8n-pose.pt", help="base pose model (n/s/m)")
    ap.add_argument("--epochs", type=int, default=120)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--device", default=0, help="0 for GPU, 'cpu' to test the wiring")
    ap.add_argument("--name", default="finswim_pose")
    args = ap.parse_args()

    try:
        from ultralytics import YOLO
    except Exception:
        print("ERROR: pip install ultralytics first.")
        return 2

    model = YOLO(args.model)
    model.train(
        data=args.data, epochs=args.epochs, imgsz=args.imgsz, batch=args.batch,
        device=args.device, name=args.name, project="runs",
        # Augmentation tuned for underwater swimming variability:
        hsv_h=0.015, hsv_s=0.3, hsv_v=0.4,
        fliplr=0.5, flipud=0.0, mosaic=0.4, degrees=5.0, scale=0.4,
        patience=30,
    )
    print("\nDone. Best weights: runs/finswim_pose/weights/best.pt")
    print("Use it:  PoseEstimatorConfig(yolo_model='runs/finswim_pose/weights/best.pt')")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
