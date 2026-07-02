#!/usr/bin/env python3
"""
Pose Smoothing / Track Stability — Self-Check
==============================================
Run directly:

    python tests/test_pose_smoothing.py

Or with pytest (functions are plain `test_*`, no fixtures needed):

    pytest tests/test_pose_smoothing.py

Covers the two robustness layers added on top of raw per-frame detection +
pose (see models/pose_smoother.py and MLEngine._select_detection in
ml_engine.py), using synthetic data only — no video, no model weights.

  1. PoseSmoother reduces jitter on a signal that should be still.
  2. PoseSmoother bridges a short occlusion (low-confidence keypoint) by
     holding the last good position instead of losing it.
  3. PoseSmoother rejects a single-frame implausible teleport.
  4. MLEngine stays locked onto the same track through a brief gap instead of
     jumping to a different, momentarily higher-confidence detection.
  5. MLEngine re-acquires a new primary track after a long enough gap.
"""

from __future__ import annotations

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from models.keypoints import NUM_KEYPOINTS
from models.pose_estimator import PoseResult
from models.pose_smoother import PoseSmoother, SmootherConfig
from models.swimmer_detector import Detection
from ml_engine import MLEngine

_passed = 0
_failed = 0


def check(name, ok, detail=""):
    global _passed, _failed
    if ok:
        _passed += 1
        print(f"  OK  {name:<50} {detail}")
    else:
        _failed += 1
        print(f"  XX  {name:<50} {detail}")


def _pose(xy, score=0.9, track_id=1, frame_idx=0, bbox=(0, 0, 100, 200)):
    """Build a PoseResult with every keypoint at `xy` (or a per-kp array)."""
    kp = np.zeros((NUM_KEYPOINTS, 2), dtype=np.float32)
    kp[:] = xy
    scores = np.full(NUM_KEYPOINTS, score, dtype=np.float32)
    return PoseResult(kp, scores, np.array(bbox, dtype=np.float32), track_id, frame_idx)


# ---------------------------------------------------------------------------
# 1. Jitter reduction
# ---------------------------------------------------------------------------

def test_smoother_reduces_jitter():
    rng = np.random.default_rng(0)
    smoother = PoseSmoother()
    true_pos = np.array([50.0, 60.0])
    raw_devs, smoothed_devs = [], []
    for i in range(60):
        noisy = true_pos + rng.normal(0, 3.0, size=2)   # +/-3 px jitter, stationary
        pose = _pose(noisy, score=0.9, frame_idx=i)
        out = smoother.smooth(pose, fps=30.0)
        raw_devs.append(np.linalg.norm(noisy - true_pos))
        smoothed_devs.append(np.linalg.norm(out.keypoints[0] - true_pos))
    # Skip the warmup frame (filter seeds on frame 0, no smoothing yet).
    raw_rms = float(np.sqrt(np.mean(np.square(raw_devs[10:]))))
    smoothed_rms = float(np.sqrt(np.mean(np.square(smoothed_devs[10:]))))
    check("jitter reduced vs raw", smoothed_rms < raw_rms * 0.6,
          f"raw_rms={raw_rms:.2f} smoothed_rms={smoothed_rms:.2f}")


# ---------------------------------------------------------------------------
# 2. Short occlusion bridging
# ---------------------------------------------------------------------------

def test_smoother_bridges_short_occlusion():
    cfg = SmootherConfig(max_hold_frames=5)
    smoother = PoseSmoother(cfg)
    last_good = None
    for i in range(5):
        pose = _pose([100.0, 100.0], score=0.9, frame_idx=i)
        out = smoother.smooth(pose, fps=30.0)
        last_good = out.keypoints[0].copy()

    # Occlude the keypoint (score drops below threshold) for 3 frames — well
    # inside max_hold_frames.
    held_scores = []
    for i in range(5, 8):
        pose = _pose([0.0, 0.0], score=0.02, frame_idx=i)   # model has no idea where it is
        out = smoother.smooth(pose, fps=30.0)
        check(f"held position during occlusion frame {i}",
              np.allclose(out.keypoints[0], last_good, atol=1e-3),
              f"got {out.keypoints[0]} expected {last_good}")
        held_scores.append(float(out.scores[0]))

    check("held confidence decays but stays > 0",
          held_scores[0] > held_scores[1] > held_scores[2] > 0,
          f"scores={held_scores}")

    # Reappears with a good detection — should resume tracking from there.
    pose = _pose([101.0, 99.0], score=0.9, frame_idx=8)
    out = smoother.smooth(pose, fps=30.0)
    # scores are stored float32, so 0.9 round-trips as ~0.89999998 — compare
    # with a small tolerance rather than an exact float64 threshold.
    check("resumes tracking after reappearing", out.scores[0] >= 0.9 - 1e-5,
          f"score={out.scores[0]:.4f}")


# ---------------------------------------------------------------------------
# 3. Implausible jump rejection
# ---------------------------------------------------------------------------

def test_smoother_rejects_teleport():
    smoother = PoseSmoother()
    for i in range(5):
        pose = _pose([50.0, 50.0], score=0.9, frame_idx=i, bbox=(0, 0, 100, 200))
        out = smoother.smooth(pose, fps=30.0)
    last_good = out.keypoints[0].copy()

    # One frame the model reports a keypoint clear across the frame, still
    # "confidently" (this is exactly the "snapped to the wrong place" case).
    teleport = _pose([900.0, 900.0], score=0.85, frame_idx=5, bbox=(0, 0, 100, 200))
    out = smoother.smooth(teleport, fps=30.0)
    check("teleport rejected (stays near last good position)",
          np.linalg.norm(out.keypoints[0] - last_good) < 10.0,
          f"got {out.keypoints[0]} last_good {last_good}")


# ---------------------------------------------------------------------------
# 4 & 5. Track stickiness in MLEngine
# ---------------------------------------------------------------------------

def _det(track_id, conf, frame_idx=0):
    return Detection(track_id=track_id, bbox_xyxy=np.array([0, 0, 50, 100], dtype=np.float32),
                      confidence=conf, frame_idx=frame_idx)


def test_engine_sticks_to_primary_track():
    engine = MLEngine(smooth=False, max_track_gap=5)

    # Frame 0: only track 1 visible — becomes primary.
    picked = engine._select_detection([_det(1, 0.90)])
    check("acquires primary track", picked is not None and picked.track_id == 1)

    # Frame 1: a second, MORE confident detection appears (e.g. a coach on
    # deck, or the tracker briefly re-labelling). Must NOT switch onto it.
    picked = engine._select_detection([_det(2, 0.98), _det(1, 0.70)])
    check("does not jump to higher-confidence non-primary detection",
          picked is not None and picked.track_id == 1,
          f"picked track_id={picked.track_id if picked else None}")

    # Frame 2-4: primary briefly disappears (splash/occlusion) — within gap
    # tolerance, should report "no detection" rather than adopting track 2.
    for _ in range(3):
        picked = engine._select_detection([_det(2, 0.95)])
        check("brief primary loss reports no detection (doesn't adopt other track)",
              picked is None, f"picked={picked}")

    # Primary reappears within the gap window — should reacquire it, not track 2.
    picked = engine._select_detection([_det(2, 0.95), _det(1, 0.80)])
    check("reacquires primary after brief gap", picked is not None and picked.track_id == 1)


def test_engine_reacquires_after_long_gap():
    engine = MLEngine(smooth=False, max_track_gap=3)
    engine._select_detection([_det(1, 0.9)])
    check("primary set", engine._primary_track_id == 1)

    # Primary missing for longer than max_track_gap frames.
    for _ in range(4):
        engine._select_detection([_det(2, 0.9)])

    picked = engine._select_detection([_det(2, 0.9)])
    check("re-acquires a new primary after exceeding max_track_gap",
          picked is not None and picked.track_id == 2 and engine._primary_track_id == 2,
          f"picked track_id={picked.track_id if picked else None}")


def main():
    test_smoother_reduces_jitter()
    test_smoother_bridges_short_occlusion()
    test_smoother_rejects_teleport()
    test_engine_sticks_to_primary_track()
    test_engine_reacquires_after_long_gap()
    print("\n" + "=" * 64)
    total = _passed + _failed
    if _failed == 0:
        print(f"ALL {total} CHECKS PASSED")
    else:
        print(f"{_failed}/{total} CHECKS FAILED")
    print("=" * 64)
    return 1 if _failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
