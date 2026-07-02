"""
Pose Smoother
-------------
Per-track temporal filtering for FINSWIM-20 pose sequences.

Frame-by-frame pose estimation has no memory: `PoseEstimator.estimate()` looks
at one frame in isolation, so every splash, lane-rope crossing, glare streak,
or momentary occlusion (an arm passing underwater, a head turn for a breath)
can make a keypoint snap to the wrong place with no warning, and a crowded
frame (another swimmer, a coach on deck) can make the *box itself* jump onto
a different subject. That combination is what shows up as "the pose points
lose their place."

This module fixes the temporal side of that (see `models/swimmer_detector.py`
/ `ml_engine.MLEngine` for the box-identity side — track stickiness):

  * PoseSmoother   — one one-euro filter per keypoint per axis per track.
                     Rejects single-frame teleports that exceed a plausible
                     body-scale jump, and bridges short occlusions by holding
                     the last confident position (with decaying confidence)
                     instead of letting the keypoint vanish or jump.

Pure numpy; no heavy deps. Safe to import anywhere.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional

import numpy as np

from .keypoints import NUM_KEYPOINTS
from .pose_estimator import PoseResult


# ---------------------------------------------------------------------------
# One-Euro filter (Casiez, Roussel, Vogel 2012) — low jitter when the signal
# is roughly still, low lag when it moves fast. A plain moving average can't
# do both at once, which matters here: a wrist barely moves during the glide
# phase but whips through the stroke recovery.
# ---------------------------------------------------------------------------

class _OneEuro:
    """Scalar one-euro filter."""

    def __init__(self, min_cutoff: float = 1.5, beta: float = 0.05, d_cutoff: float = 1.0):
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self._x_prev: Optional[float] = None
        self._dx_prev: float = 0.0
        self._t_prev: Optional[float] = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def filter(self, x: float, t: float) -> float:
        if self._t_prev is None:
            self._x_prev, self._dx_prev, self._t_prev = x, 0.0, t
            return x
        dt = max(1e-6, t - self._t_prev)
        dx = (x - self._x_prev) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        dx_hat = a_d * dx + (1.0 - a_d) * self._dx_prev
        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        a = self._alpha(cutoff, dt)
        x_hat = a * x + (1.0 - a) * self._x_prev
        self._x_prev, self._dx_prev, self._t_prev = x_hat, dx_hat, t
        return x_hat

    def reset(self) -> None:
        self._x_prev, self._dx_prev, self._t_prev = None, 0.0, None


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

@dataclass
class SmootherConfig:
    min_cutoff: float = 1.5      # one-euro: higher = less lag, more jitter at rest
    beta: float = 0.05           # one-euro: higher = reacts faster to fast motion.
                                  # In pixel space, noise-induced apparent velocity
                                  # inflates the cutoff, so a large beta barely
                                  # smooths a stationary point; 0.05 keeps rest-jitter
                                  # low while staying responsive to fast stroke motion.
    conf_thresh: float = 0.30    # below this, a keypoint is treated as "not observed"
    max_hold_frames: int = 6     # bridge occlusions up to this many consecutive frames
    hold_conf_decay: float = 0.85  # confidence multiplier per held frame while bridging
    max_jump_norm: float = 0.6   # a one-frame move bigger than this fraction of the
                                  # track's bbox diagonal is treated as an implausible
                                  # teleport (mislabeled point) rather than real motion


# ---------------------------------------------------------------------------
# Per-track filter state
# ---------------------------------------------------------------------------

class _TrackState:
    def __init__(self, cfg: SmootherConfig):
        self.cfg = cfg
        self._fx = [_OneEuro(cfg.min_cutoff, cfg.beta) for _ in range(NUM_KEYPOINTS)]
        self._fy = [_OneEuro(cfg.min_cutoff, cfg.beta) for _ in range(NUM_KEYPOINTS)]
        self._last_xy = np.full((NUM_KEYPOINTS, 2), np.nan, dtype=np.float32)
        self._last_score = np.zeros(NUM_KEYPOINTS, dtype=np.float32)
        self._missing_streak = np.zeros(NUM_KEYPOINTS, dtype=np.int32)

    def update(self, pose: PoseResult, t: float) -> PoseResult:
        cfg = self.cfg
        bw = float(pose.bbox_xyxy[2] - pose.bbox_xyxy[0])
        bh = float(pose.bbox_xyxy[3] - pose.bbox_xyxy[1])
        diag = math.hypot(bw, bh) or 1.0

        out_xy = pose.keypoints.copy()
        out_scores = pose.scores.copy()

        for i in range(NUM_KEYPOINTS):
            observed = bool(pose.scores[i] >= cfg.conf_thresh)
            have_history = bool(np.all(np.isfinite(self._last_xy[i])))

            if observed and have_history:
                jump = float(np.linalg.norm(pose.keypoints[i] - self._last_xy[i]))
                if jump > cfg.max_jump_norm * diag:
                    # Implausible one-frame teleport (e.g. detector latched onto
                    # a lane-rope glare or an adjacent swimmer) — don't trust it.
                    observed = False

            if observed:
                fx = self._fx[i].filter(float(pose.keypoints[i, 0]), t)
                fy = self._fy[i].filter(float(pose.keypoints[i, 1]), t)
                out_xy[i] = (fx, fy)
                out_scores[i] = pose.scores[i]
                self._last_xy[i] = out_xy[i]
                self._last_score[i] = out_scores[i]
                self._missing_streak[i] = 0
            elif have_history and self._missing_streak[i] < cfg.max_hold_frames:
                # Short occlusion: hold the last smoothed position rather than
                # let the keypoint vanish or snap to whatever the model guessed.
                self._missing_streak[i] += 1
                held_conf = float(self._last_score[i] * (cfg.hold_conf_decay ** self._missing_streak[i]))
                out_xy[i] = self._last_xy[i]
                out_scores[i] = held_conf
                self._last_score[i] = held_conf
            else:
                # No usable history (cold start, or occluded too long) — pass
                # the raw (low-confidence) observation through unchanged so
                # downstream code can see it's genuinely unknown.
                out_xy[i] = pose.keypoints[i]
                out_scores[i] = pose.scores[i]
                self._missing_streak[i] += 1

        return PoseResult(out_xy, out_scores, pose.bbox_xyxy, pose.track_id, pose.frame_idx)


# ---------------------------------------------------------------------------
# Public smoother
# ---------------------------------------------------------------------------

class PoseSmoother:
    """
    Smooths a stream of PoseResults, keyed by `track_id`.

    Call `smooth(pose, fps)` once per frame, in increasing frame order, for
    each active track. Poses from different tracks are filtered independently
    so switching between swimmers never blends two identities together.

    Usage
    -----
        smoother = PoseSmoother()
        for frame_idx, frame in enumerate(frames):
            raw = pose_estimator.estimate(frame, bbox_xyxy=bbox, track_id=tid,
                                          frame_idx=frame_idx)
            smoothed = smoother.smooth(raw, fps=fps) if raw else None
    """

    def __init__(self, config: Optional[SmootherConfig] = None):
        self.cfg = config or SmootherConfig()
        self._tracks: Dict[int, _TrackState] = {}

    def reset(self, track_id: Optional[int] = None) -> None:
        """Drop filter state for one track (or every track if omitted)."""
        if track_id is None:
            self._tracks.clear()
        else:
            self._tracks.pop(track_id, None)

    def smooth(self, pose: PoseResult, fps: float = 30.0) -> PoseResult:
        t = pose.frame_idx / fps if fps else float(pose.frame_idx)
        state = self._tracks.get(pose.track_id)
        if state is None:
            state = _TrackState(self.cfg)
            self._tracks[pose.track_id] = state
        return state.update(pose, t)
