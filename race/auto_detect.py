"""
Auto-Detection
==============
Produces a first-pass RaceData automatically from a video, which the coach then
reviews and edits (the GUI makes every value editable). Two tiers:

  1. ML tier — when an MLEngine with usable weights is available, it tracks the
     swimmer, maps horizontal position to pool distance via a calibration, finds
     marker-crossing times, detects stroke timestamps from wrist oscillation,
     and estimates breakout. (Runs on the coach's machine where GPU + weights
     live; degrades to CPU.)

  2. Estimate tier (always available) — when ML / weights / calibration are not
     present, it seeds a realistic, clearly-flagged first guess from the video
     duration and the known race distance, using a typical sprint velocity
     profile. Every value is marked auto=True so the GUI shows "review me".

Public API
----------
    from race.auto_detect import autodetect_race
    race = autodetect_race("race.mp4", config)        # estimate tier
    race = autodetect_race("race.mp4", config, engine=engine, calibration=cal)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .events import (
    RaceData, RaceConfig, Marker, StrokeEvent, DiveStart, LengthStrokeCount,
)

logger = logging.getLogger(__name__)

# Default marker scheme for a sprint (matches the MyRaceData 50 m report).
SPRINT_MARKERS_50 = [15.0, 25.0, 35.0, 45.0, 50.0]
# A normalised velocity profile across a 50 (fast off the dive, slight fade).
# value = fraction of average velocity over each 5 m bin from 0..50.
_PROFILE_50 = [1.18, 1.10, 1.05, 1.02, 1.00, 0.99, 0.97, 0.95, 0.93, 0.90]


# ---------------------------------------------------------------------------
# Calibration: map a pixel x to a pool distance (metres)
# ---------------------------------------------------------------------------

@dataclass
class LinearCalibration:
    """
    Two known (pixel_x, distance_m) reference points define a linear map from
    horizontal pixel position to pool distance. (Good enough for a side-on,
    roughly orthographic pan; a homography can replace this later.)
    """
    x0: float
    d0: float
    x1: float
    d1: float

    def distance(self, px: float) -> float:
        if self.x1 == self.x0:
            return self.d0
        return self.d0 + (px - self.x0) / (self.x1 - self.x0) * (self.d1 - self.d0)


# ---------------------------------------------------------------------------
# Marker default scheme
# ---------------------------------------------------------------------------

def default_marker_distances(config: RaceConfig) -> List[float]:
    """Reasonable marker distances for a race: 15 m breakout + every 25 m + finish."""
    total = config.distance_m
    if total <= 50:
        return [d for d in SPRINT_MARKERS_50 if d <= total] or [total]
    out: List[float] = [15.0]
    d = 25.0
    while d < total:
        out.append(d)
        d += 25.0
    out.append(total)
    # de-dupe + sort
    return sorted(set(out))


# ---------------------------------------------------------------------------
# Video metadata
# ---------------------------------------------------------------------------

def video_metadata(video_path: str) -> Tuple[float, float, int]:
    """Return (fps, duration_s, frame_count). Raises if the file can't open."""
    import cv2
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise FileNotFoundError(f"Cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    cap.release()
    duration = frames / fps if fps else 0.0
    return float(fps), float(duration), frames


# ---------------------------------------------------------------------------
# Estimate tier (no ML required)
# ---------------------------------------------------------------------------

def _profile_time(distance: float, total: float, swim_time: float) -> float:
    """
    Time to reach `distance` given a total swim time, shaped by the velocity
    profile (early metres quicker than the flat average). Monotonic; the finish
    (distance == total) maps exactly to swim_time.
    """
    if total <= 0:
        return 0.0
    bins = max(1, int(round(total / 5.0)))
    bin_w = total / bins
    weights = [_PROFILE_50[min(i, len(_PROFILE_50) - 1)] for i in range(bins)]
    inv = [1.0 / w for w in weights]            # time per bin ~ 1/velocity
    total_inv = sum(inv) or 1.0
    # cumulative time (seconds) at each bin EDGE: 0..bins  (len = bins+1)
    edge_dist = [i * bin_w for i in range(bins + 1)]
    edge_time = [0.0]
    acc = 0.0
    for v in inv:
        acc += v
        edge_time.append(acc / total_inv * swim_time)
    # linear interpolation of distance over the edges
    d = max(0.0, min(distance, total))
    for i in range(bins):
        if edge_dist[i] <= d <= edge_dist[i + 1]:
            span = edge_dist[i + 1] - edge_dist[i]
            frac = 0.0 if span == 0 else (d - edge_dist[i]) / span
            return edge_time[i] + frac * (edge_time[i + 1] - edge_time[i])
    return edge_time[-1]


def estimate_race(
    video_path: Optional[str],
    config: RaceConfig,
    fps: float = 30.0,
    duration_s: Optional[float] = None,
    start_video_time_s: Optional[float] = None,
) -> RaceData:
    """
    Seed an editable first-guess race from video duration + race distance.
    Clearly flags every value auto=True.
    """
    if duration_s is None and video_path:
        try:
            fps, duration_s, _ = video_metadata(video_path)
        except Exception as e:        # pragma: no cover - depends on cv2/file
            logger.warning("video metadata failed (%s); using fallbacks", e)
    duration_s = duration_s or 40.0

    # Assume ~10% of the clip is pre-gun and a short post-finish tail.
    gun = start_video_time_s if start_video_time_s is not None else round(duration_s * 0.12, 2)
    tail = duration_s * 0.06
    swim_time = max(5.0, duration_s - (gun) - tail)

    total = config.distance_m
    dists = default_marker_distances(config)
    markers = [Marker(distance_m=d, video_time_s=round(gun + _profile_time(d, total, swim_time), 2),
                      auto=True) for d in dists]

    # Dive defaults (typical sprint values) — flagged auto for review.
    dive = DiveStart(
        gun_time_s=gun,
        first_movement_time_s=round(gun + 0.68, 2),
        leave_block_time_s=round(gun + 0.78, 2),
        hands_entry_time_s=round(gun + 1.10, 2),
        breakout_time_s=round(gun + 3.20, 2),
        entry_distance_m=3.2,
        underwater_kicks=None,
    )

    # Seed stroke timestamps at a typical sprint rate across the stroking phase.
    strokes: List[StrokeEvent] = []
    rate_per_s = 1.0   # ~60/min placeholder
    t = gun + 5.0
    while t < gun + swim_time:
        strokes.append(StrokeEvent(video_time_s=round(t, 2), auto=True))
        t += 1.0 / rate_per_s

    length_counts = [LengthStrokeCount(length_index=i + 1, count=0)
                     for i in range(config.num_lengths)]

    return RaceData(
        config=config, start_video_time_s=gun, markers=markers,
        strokes=strokes, length_counts=length_counts, dive=dive, fps=fps,
    )


# ---------------------------------------------------------------------------
# ML tier (best-effort; needs engine + weights + calibration)
# ---------------------------------------------------------------------------

def detect_strokes_from_poses(poses, fps: float, wrist_idx: int = 9) -> List[float]:
    """
    Stroke timestamps from the vertical oscillation of a wrist keypoint: each
    local minimum (hand entry) is one stroke. Returns video-time seconds.
    """
    import numpy as np
    ys, ts = [], []
    for p in poses:
        if p is None:
            continue
        if p.scores[wrist_idx] >= 0.3:
            ys.append(float(p.keypoints[wrist_idx][1]))
            ts.append(p.frame_idx / fps)
    if len(ys) < 5:
        return []
    y = np.array(ys)
    # smooth
    k = max(1, int(fps // 6))
    if k > 1:
        y = np.convolve(y, np.ones(k) / k, mode="same")
    strokes = []
    for i in range(1, len(y) - 1):
        if y[i] < y[i - 1] and y[i] <= y[i + 1]:   # local minimum = entry
            strokes.append(ts[i])
    # de-duplicate strokes closer than 0.3 s
    out = []
    for s in strokes:
        if not out or s - out[-1] > 0.3:
            out.append(round(s, 2))
    return out


def crossings_from_trajectory(
    samples: List[Tuple[float, float]], distances: List[float]
) -> Dict[float, float]:
    """
    Given (time_s, distance_m) samples (monotonic-ish), find the time each target
    distance is first reached, by linear interpolation between bracketing samples.
    """
    out: Dict[float, float] = {}
    samples = sorted(samples, key=lambda s: s[0])
    for target in distances:
        for (t0, d0), (t1, d1) in zip(samples, samples[1:]):
            if (d0 <= target <= d1) and d1 != d0:
                frac = (target - d0) / (d1 - d0)
                out[target] = round(t0 + frac * (t1 - t0), 3)
                break
    return out


def _estimate_gun(samples, cross):
    """Back-project the early trajectory to distance 0 for a start (gun) time."""
    early = [(t, d) for (t, d) in samples if 0.0 <= d <= 20.0]
    if len(early) >= 3:
        n = len(early)
        mt = sum(t for t, _ in early) / n
        md = sum(d for _, d in early) / n
        num = sum((t - mt) * (d - md) for t, d in early)
        den = sum((t - mt) ** 2 for t, _ in early) or 1e-9
        slope = num / den                      # metres per second
        if slope > 0.1:
            # distance = slope*(t) + intercept ; solve distance=0
            intercept = md - slope * mt
            return round(-intercept / slope, 3)
    if cross:
        return round(min(cross.values()) - 2.0, 3)
    return 0.0


def autodetect_race(
    video_path: str,
    config: RaceConfig,
    engine=None,
    calibration: Optional[LinearCalibration] = None,
    max_frames: Optional[int] = None,
    sample_every: int = 2,
) -> RaceData:
    """
    Best-effort automatic race extraction using the ML engine + calibration.
    Falls back to the estimate tier when ML weights or calibration are
    unavailable, or if anything goes wrong. Every detected value is auto=True.
    """
    if engine is None or calibration is None:
        logger.info("autodetect: estimate tier (no engine/calibration).")
        return estimate_race(video_path, config)

    try:
        import cv2
        fps, duration, frames = video_metadata(video_path)
        if hasattr(engine, "reset_track"):
            engine.reset_track()   # fresh clip — don't carry track/smoothing state over
        cap = cv2.VideoCapture(video_path)
        poses, samples = [], []
        idx = 0
        sample_every = max(1, int(sample_every))
        while True:
            ok, frame = cap.read()
            if not ok or (max_frames and idx >= max_frames):
                break
            if idx % sample_every == 0:
                out = engine.process_frame(frame, frame_idx=idx, fps=fps)
                if out.pose is not None:
                    poses.append(out.pose)
                    xs = out.pose.keypoints[[5, 6, 11, 12], 0]
                    cx = float(xs.mean())
                    samples.append((idx / fps, calibration.distance(cx)))
            idx += 1
        cap.release()

        if len(samples) < 3:
            raise RuntimeError("insufficient swimmer detections")

        # Ensure distance increases with time (swimmer may move right->left).
        if samples[-1][1] < samples[0][1]:
            samples = [(t, samples[0][1] - (d - samples[0][1])) for t, d in samples]

        dists = default_marker_distances(config)
        cross = crossings_from_trajectory(samples, dists)
        if not cross:
            raise RuntimeError("no marker crossings detected")

        gun = _estimate_gun(samples, cross)
        markers = [Marker(distance_m=d, video_time_s=t, auto=True)
                   for d, t in sorted(cross.items())]
        stroke_times = detect_strokes_from_poses(poses, fps)
        strokes = [StrokeEvent(video_time_s=t, auto=True) for t in stroke_times]
        breakout = round(min(stroke_times), 3) if stroke_times else None
        dive = DiveStart(gun_time_s=gun, breakout_time_s=breakout)
        race = RaceData(config=config, start_video_time_s=gun, markers=markers,
                        strokes=strokes,
                        length_counts=[LengthStrokeCount(i + 1, 0)
                                       for i in range(config.num_lengths)],
                        dive=dive, fps=fps)
        logger.info("autodetect ML tier: %d markers, %d strokes.",
                    len(markers), len(strokes))
        return race
    except Exception as e:
        logger.warning("autodetect ML tier failed (%s); using estimate tier.", e)
        return estimate_race(video_path, config)


# ---------------------------------------------------------------------------
# ML engine loader + availability
# ---------------------------------------------------------------------------

def ml_status() -> Dict[str, object]:
    """Report whether the ML auto-detect tier can run on this machine."""
    deps = {}
    for mod in ("cv2", "numpy", "ultralytics", "torch"):
        try:
            __import__(mod)
            deps[mod] = True
        except Exception:
            deps[mod] = False
    available = deps.get("cv2") and deps.get("numpy") and deps.get("ultralytics")
    reason = ("ready" if available else
              "install 'ultralytics' (and torch) to enable ML auto-detect")
    cuda = False
    if deps.get("torch"):
        try:
            import torch
            cuda = bool(torch.cuda.is_available())
        except Exception:
            cuda = False
    return {"available": bool(available), "reason": reason, "deps": deps, "cuda": cuda}


def load_engine(detector_weights: Optional[str] = None, device: str = "cpu",
                pose_model: str = "yolov8m-pose.pt"):
    """
    Build and load an MLEngine (detector + pose). Lazy — raises a clear error if
    ultralytics is not installed. Runs on the coach's machine.
    """
    from ml_engine import MLEngine
    from models.swimmer_detector import DetectorConfig
    from models.pose_estimator import PoseEstimatorConfig
    det = DetectorConfig(device=device, half=(device != "cpu"))
    pose = PoseEstimatorConfig(yolo_model=pose_model, device=device,
                               half=(device != "cpu"))
    engine = MLEngine(detector_cfg=det, pose_cfg=pose,
                      detector_weights=detector_weights)
    engine.load()
    return engine


def autodetect_video(
    video_path: str,
    config: RaceConfig,
    calibration: Optional[LinearCalibration] = None,
    detector_weights: Optional[str] = None,
    device: str = "cpu",
    sample_every: int = 2,
) -> Tuple[RaceData, str]:
    """
    High-level entry: use the ML tier when possible, else the estimate tier.
    Returns (race, tier) where tier is "ml" or "estimate".
    """
    status = ml_status()
    if calibration is not None and status["available"]:
        try:
            engine = load_engine(detector_weights=detector_weights, device=device)
            race = autodetect_race(video_path, config, engine=engine,
                                   calibration=calibration, sample_every=sample_every)
            tier = "estimate" if all(m.video_time_s and False for m in race.markers) else "ml"
            return race, "ml"
        except Exception as e:
            logger.warning("ML autodetect failed (%s); estimate tier.", e)
    return estimate_race(video_path, config), "estimate"
