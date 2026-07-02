# Monofin pose model — full pipeline (everything is ready to the training line)

Two steps are unavoidably yours: **labeling** (a human has to teach the model what
a monofin swimmer's joints look like — no tool does this for underwater monofin)
and the **GPU training run** (you have Colab in VS Code). Everything around them is
one command. Do them in order.

## 0. One-time
```
pip install ultralytics
```

## 1. Extract clean, label-ready frames
```
python prepare_dataset.py --videos C:\Swimming-analysis\ai\videos --out dataset
```
→ `dataset/images/*.jpg` (cropped to the swim band, letterbox/logo removed, blurry +
duplicate frames dropped). Use your best clips; reshoot a fixed-camera clip
(CAPTURE_GUIDE.md) for much better results.

## 2. Label the keypoints  ← the human step
Fastest path = **Roboflow** (browser, free tier, AI-assisted keypoints):
- New project → **Keypoint Detection** → define a **20-point skeleton** in the exact
  FINSWIM order (0..19, including the 3 monofin points) — see **LABELING.md**.
- One class: `swimmer`. Draw a box + the 20 points per frame; mark underwater joints
  visibility **1** (estimated), clear ones **2**, off-frame **0**.
- Label **150–300** frames (assisted labeling makes this ~1–2 h). Export **YOLOv8 pose**
  → images into `dataset/images/`, labels into `dataset/labels/`.

Bootstrap option (active learning) to avoid labeling all by hand:
```
# label ~50 frames, then:
python split_dataset.py
# train a rough model (step 4), then pre-label the rest with it:
python auto_label.py --weights runs/finswim_pose/weights/best.pt
# fix the obvious mistakes in your labeler, then retrain. Repeat.
```

## 3. Split into train/val
```
python split_dataset.py
```
→ `dataset/images/{train,val}` + `dataset/labels/{train,val}`.

## 4. Train  ← your VS Code Colab (GPU)
Open **train/train_finswim.py** (it's a notebook — `# %%` cells) on a GPU runtime and
**Run All**. → `runs/finswim_pose/weights/best.pt`.

## 5. Plug the model in
```python
from models.pose_estimator import PoseEstimatorConfig
cfg = PoseEstimatorConfig(yolo_model="runs/finswim_pose/weights/best.pt")
```
Now `analyze_video.py` and the GUI overlay show **real joint angles** — the `???`
slots fill in.

---
### Honest notes
- 150–300 frames from one pool/angle → works for *that* setup. Add more swimmers /
  pools / lighting over time for robustness.
- Underwater + monofin is hard; expect to iterate (train → look at predictions →
  label the failures → retrain). The active-learning loop above is how you do that.
- If predictions look wrong after training, it's almost always **too few / noisy
  labels** — label more of the frames it gets wrong.
