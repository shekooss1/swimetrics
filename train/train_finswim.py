# %% [markdown]
# # Train the FINSWIM-20 monofin pose model
# Open this in VS Code (Jupyter) or Colab and run top-to-bottom on a **GPU** runtime.
# It fine-tunes YOLOv8-pose to predict 20 keypoints (body joints + monofin) on your
# labelled frames. Result: `runs/finswim_pose/weights/best.pt`.
#
# Expected layout (produced by split_dataset.py after you label):
# ```
# dataset/images/train/*.jpg   dataset/labels/train/*.txt
# dataset/images/val/*.jpg     dataset/labels/val/*.txt
# train/finswim_pose.yaml
# ```

# %% install (Colab/fresh env only)
#!pip install ultralytics

# %% config
DATA = "C:\\Users\\original\\Claude\\Projects\\SWIMAI\\dataset\\data.yaml" 
BASE = "yolov8s-pose.pt"           # s = best for ~450 imgs on a Colab T4; n=faster, m=GPU+more data
EPOCHS = 120
IMGSZ = 640
BATCH = 16
DEVICE = 0                          # 0 = first GPU; "cpu" only to smoke-test wiring

# %% train
from ultralytics import YOLO

model = YOLO(BASE)  # load a pretrained YOLOv8-pose model
results = model.train(
    data=DATA, epochs=EPOCHS, imgsz=IMGSZ, batch=BATCH, device=DEVICE,
    project="runs", name="finswim_pose", patience=30,
    save_period=10,                 # save a checkpoint every 10 epochs
    plots=True, val=True,           # validate + refresh metric curves each epoch
    # augmentation tuned for underwater swimming variability:
    hsv_h=0.015, hsv_s=0.3, hsv_v=0.4,
    fliplr=0.5, flipud=0.0, mosaic=0.4, degrees=5.0, scale=0.4,
)
print("Best weights:", "runs/finswim_pose/weights/best.pt")

# %% validate
metrics = model.val()
print(metrics)

# %% quick visual test on a val frame
import glob
val_imgs = sorted(glob.glob("dataset/images/val/*.jpg"))
if val_imgs:
    model.predict(val_imgs[0], save=True, conf=0.25)
    print("Annotated prediction saved under runs/ — open it to eyeball the keypoints.")

# %% [markdown]
# ## Use the trained model in the app
# ```python
# from models.pose_estimator import PoseEstimatorConfig
# cfg = PoseEstimatorConfig(yolo_model="runs/finswim_pose/weights/best.pt")
# ```
# Then `analyze_video.py` / the GUI overlay fill the joint-angle slots with real values.
#
# Not good enough yet? Label more frames (active learning: run `auto_label.py` with this
# best.pt to pre-label the rest, fix the mistakes, re-run this notebook).
