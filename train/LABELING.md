# Labeling guide — FINSWIM-20 monofin keypoints

This is the one human step. You label the body joints **and the monofin** on a few
hundred frames; that teaches the model what a monofin swimmer looks like, which no
off-the-shelf model knows.

## 1. Get the frames
```
python prepare_dataset.py --videos C:\Swimming-analysis\ai\videos --out dataset
```
Frames land in `dataset/images/`. Aim to label **300–600** to start; more = better.
Best frames: swimmer large and clear, side-on, mid-stroke variety. (Reshot
analysis-grade clips beat the edited reels — see CAPTURE_GUIDE.md.)

## 2. Tool
Use a keypoint labeler that exports **YOLO pose** format:
- **Roboflow** (easiest, browser, free tier) — create a Keypoint Detection project,
  define a 20-point skeleton, export as "YOLOv8 pose".
- or **CVAT** / **Label Studio** (free, local).

## 3. The 20 points — label in THIS order (index : point)
```
0 nose          5 L shoulder   10 R wrist     15 L ankle
1 L eye         6 R shoulder   11 L hip       16 R ankle
2 R eye         7 L elbow      12 R hip       17 monofin left edge
3 L ear         8 R elbow      13 L knee      18 monofin right edge
4 R ear         9 L wrist      14 R knee      19 monofin center/tip
```
- Also draw one **bounding box** per swimmer (class `swimmer`).
- Visibility flag per point: **2** = clearly visible, **1** = occluded/underwater but
  you can estimate it, **0** = out of frame / can't tell. Estimate underwater joints
  at flag 1 — that's exactly what we want the model to learn.
- "Left/right" = the swimmer's own left/right (be consistent).

## 4. Split + train
Put ~85% of images+labels in `dataset/images/train` + `dataset/labels/train`, the
rest in `.../val`. Then on a GPU (Colab):
```
pip install ultralytics
python train/train_pose.py --epochs 120
```
Result: `runs/finswim_pose/weights/best.pt`.

## 5. Plug it in
```
PoseEstimatorConfig(yolo_model="runs/finswim_pose/weights/best.pt")
```
Now `analyze_video.py` and the GUI produce **real joint angles** on the overlay —
the `???` slots fill in.

## Honest expectations
- 300 frames from one pool/angle → works for that setup, not everything.
- Add more swimmers / pools / lighting over time to make it robust.
- Underwater + monofin is hard; expect to iterate. But this is the only path to
  real stroke angles, and it's a one-time investment that keeps paying off.
