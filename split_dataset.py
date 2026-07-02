#!/usr/bin/env python3
"""
Split labelled frames into train/ and val/.
Run AFTER labeling (each dataset/images/<name>.jpg needs dataset/labels/<name>.txt).

    python split_dataset.py            # 85/15 copy
    python split_dataset.py --move     # move instead of copy
"""
import argparse, glob, os, random, shutil


def label_for(root, img):
    return os.path.join(root, "labels",
                        os.path.splitext(os.path.basename(img))[0] + ".txt")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="dataset")
    ap.add_argument("--val", type=float, default=0.15)
    ap.add_argument("--move", action="store_true")
    a = ap.parse_args()

    imgs = sorted(glob.glob(os.path.join(a.root, "images", "*.jpg")))
    imgs = [p for p in imgs if os.path.exists(label_for(a.root, p))]
    if not imgs:
        print("No labelled images found. Each image needs a matching "
              "dataset/labels/<name>.txt — label the frames first.")
        return 1

    random.seed(0); random.shuffle(imgs)
    nval = max(1, int(len(imgs) * a.val))
    splits = {"val": imgs[:nval], "train": imgs[nval:]}
    op = shutil.move if a.move else shutil.copy2
    for sp, items in splits.items():
        os.makedirs(os.path.join(a.root, "images", sp), exist_ok=True)
        os.makedirs(os.path.join(a.root, "labels", sp), exist_ok=True)
        for img in items:
            op(img, os.path.join(a.root, "images", sp, os.path.basename(img)))
            lab = label_for(a.root, img)
            op(lab, os.path.join(a.root, "labels", sp, os.path.basename(lab)))
        print(f"{sp}: {len(items)} images")
    print("Done. Now run the training notebook: train/train_finswim.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
