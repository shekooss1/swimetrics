"""
ML Engine
---------
Top-level glue that chains detection → pose → (biomechanics) → coaching.

Two entry points:

  MLEngine
    Per-frame inference. Takes a BGR frame (and optional ROI), runs the swimmer
    detector when no ROI is supplied, then runs pose estimation, returning a
    structured EngineOutput.

  SessionAnalyzer
    Whole-video processing. Accumulates per-frame EngineOutputs, extracts
    biomechanics features from the pose sequence (delegates to a real
    biomechanics engine if one is present, otherwise uses a built-in stub that
    derives a sensible feature dict directly from keypoints), and feeds them to
    AICoach.analyze_session() to produce a CoachingReport.

Heavy deps live behind the detector/pose classes; importing this module is safe.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from models.swimmer_detector import SwimmerDetector, DetectorConfig, Detection
from models.pose_estimator import PoseEstimator, PoseEstimatorConfig, PoseResult
from models.pose_smoother import PoseSmoother, SmootherConfig
from models.keypoints import KP, NUM_KEYPOINTS
from coaching.coach import AICoach, CoachingReport
from coaching.scorer import ScoringWeights

logger = logging.getLogger(__name__)

# Minimum keypoint confidence for a kp to count toward feature extraction.
FEATURE_MIN_CONF = 0.30
# Assumed default fps when a stream doesn't report it (kick-frequency math).
DEFAULT_FPS = 30.0
# Frames a primary track can go undetected (splash, occlusion, brief crossing
# with another swimmer) before the engine gives up on it and re-acquires.
DEFAULT_MAX_TRACK_GAP = 30


# ---------------------------------------------------------------------------
# Per-frame output
# ---------------------------------------------------------------------------

@dataclass
class EngineOutput:
    """Structured result for a single processed frame."""
    frame_idx: int
    detection: Optional[Detection]
    pose: Optional[PoseResult]

    @property
    def has_pose(self) -> bool:
        return self.pose is not None


# ---------------------------------------------------------------------------
# MLEngine — per-frame
# ---------------------------------------------------------------------------

class MLEngine:
    """
    Chains the swimmer detector and pose estimator for single-frame inference.

    Two robustness layers sit on top of raw per-frame detection + pose, both
    aimed at the failure mode where "the pose points lose their place":

      * Track stickiness — once a primary swimmer is locked on, the engine
        keeps reporting *that* track_id every frame instead of re-picking
        "whichever box is most confident this frame" (which is what makes
        pose jump onto another swimmer, a coach on deck, or a reflection the
        instant the real swimmer is briefly occluded or out-scored). A brief
        gap is treated as "no detection this frame", not "switch identity";
        only after `max_track_gap` consecutive missed frames does the engine
        give up and re-acquire.
      * Temporal smoothing — each accepted pose is passed through a
        `PoseSmoother` (see models/pose_smoother.py), which filters jitter,
        rejects implausible one-frame teleports, and bridges short
        occlusions per keypoint. Disable with `smooth=False` if you want raw
        per-frame output (e.g. for debugging the detector itself).

    Usage
    -----
    engine = MLEngine()
    engine.load()
    out = engine.process_frame(frame, frame_idx=0, fps=30.0)
    """

    def __init__(
        self,
        detector_cfg: Optional[DetectorConfig] = None,
        pose_cfg: Optional[PoseEstimatorConfig] = None,
        detector_weights: Optional[str] = None,
        smoother: Optional[PoseSmoother] = None,
        smooth: bool = True,
        max_track_gap: int = DEFAULT_MAX_TRACK_GAP,
    ):
        self.detector = SwimmerDetector(detector_cfg, weights_path=detector_weights)
        self.pose = PoseEstimator(pose_cfg)
        self.smoother = smoother or (PoseSmoother() if smooth else None)
        self.max_track_gap = max_track_gap
        self._primary_track_id: Optional[int] = None
        self._frames_since_primary_seen = 0
        self._loaded = False

    def load(self) -> None:
        """Load both models. Loaded sequentially to respect the VRAM budget."""
        self.detector.load()
        self.pose.load()
        self._loaded = True

    def reset_track(self) -> None:
        """Forget the current primary track (e.g. when starting a new clip)."""
        self._primary_track_id = None
        self._frames_since_primary_seen = 0
        if self.smoother is not None:
            self.smoother.reset()

    def process_frame(
        self,
        frame: np.ndarray,
        frame_idx: int = 0,
        roi_xyxy: Optional[np.ndarray] = None,
        track: bool = True,
        fps: float = DEFAULT_FPS,
    ) -> EngineOutput:
        """
        Run the pipeline on one BGR frame.

        If `roi_xyxy` is supplied, detection is skipped and pose runs directly
        on that ROI. Otherwise the detector finds the swimmer, sticky-tracked
        across frames (see class docstring), and the pose is smoothed unless
        `smooth=False` was passed to the constructor. `fps` should be the
        real stream fps — it's what the smoother uses to convert frame index
        into time for its filters.
        """
        if not self._loaded:
            raise RuntimeError("Call load() before process_frame().")

        detection: Optional[Detection] = None
        if roi_xyxy is not None:
            bbox = np.asarray(roi_xyxy, dtype=np.float32)
            track_id = -1
        else:
            if track:
                dets = self.detector.detect(frame, track=True)
                detection = self._select_detection(dets)
            else:
                dets = self.detector.detect(frame, track=False)
                detection = dets[0] if dets else None
            if detection is None:
                return EngineOutput(frame_idx, None, None)
            bbox = detection.bbox_xyxy
            track_id = detection.track_id

        pose = self.pose.estimate(
            frame, bbox_xyxy=bbox, track_id=track_id, frame_idx=frame_idx
        )
        if pose is not None and self.smoother is not None and track_id != -1:
            pose = self.smoother.smooth(pose, fps=fps)
        return EngineOutput(frame_idx, detection, pose)

    def _select_detection(self, dets: List[Detection]) -> Optional[Detection]:
        """
        Pick which detection is "the swimmer" this frame, staying locked onto
        the current primary track_id rather than re-picking the highest
        confidence box every frame. See the class docstring for why.
        """
        if not dets:
            self._frames_since_primary_seen += 1
            if self._frames_since_primary_seen > self.max_track_gap:
                if self.smoother is not None and self._primary_track_id is not None:
                    self.smoother.reset(self._primary_track_id)
                self._primary_track_id = None
            return None

        if self._primary_track_id is not None:
            match = next((d for d in dets if d.track_id == self._primary_track_id), None)
            if match is not None:
                self._frames_since_primary_seen = 0
                return match
            self._frames_since_primary_seen += 1
            if self._frames_since_primary_seen <= self.max_track_gap:
                # Primary is briefly missing this frame — report "no pose"
                # instead of jumping onto a different box. The per-keypoint
                # occlusion bridging in PoseSmoother still covers shorter
                # gaps (a keypoint dropping out while the box is detected);
                # this covers the box itself disappearing for a few frames.
                return None
            if self.smoother is not None:
                self.smoother.reset(self._primary_track_id)
            # Gap exceeded — fall through and acquire a new primary below.

        best = dets[0]   # detect() sorts by confidence descending
        self._primary_track_id = best.track_id
        self._frames_since_primary_seen = 0
        return best

    def draw(self, frame: np.ndarray, out: EngineOutput) -> np.ndarray:
        """Annotate a frame with the pose (and bbox) from an EngineOutput."""
        if out.pose is None:
            return frame
        return self.pose.draw_pose(frame, out.pose)


# ---------------------------------------------------------------------------
# Biomechanics feature extraction (stub + optional real-engine delegation)
# ---------------------------------------------------------------------------

def _angle(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    """Interior angle ABC in degrees (vertex at b)."""
    v1, v2 = a - b, c - b
    n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
    if n1 == 0 or n2 == 0:
        return float("nan")
    cosang = np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0)
    return float(np.degrees(np.arccos(cosang)))


def _valid(pose: PoseResult, idx: int) -> bool:
    return pose.scores[idx] >= FEATURE_MIN_CONF


def extract_biomechanics_features(
    poses: List[PoseResult], fps: float = DEFAULT_FPS
) -> Dict[str, float]:
    """
    Built-in stub feature extractor. Derives a coaching-ready feature dict from
    a pose sequence using simple, transparent geometry. A production
    biomechanics engine can replace this; the output schema matches what
    coaching.scorer expects.

    Only features that can be computed reliably are emitted; the scorer treats
    absent features as neutral, so partial sequences degrade gracefully.
    """
    feats: Dict[str, float] = {}
    valid_poses = [p for p in poses if p is not None]
    if not valid_poses:
        return feats

    kp = np.stack([p.keypoints for p in valid_poses])     # (T, 20, 2)

    # --- Streamline: torso-to-arm angle (shoulder vertex) ----------------
    torso_arm_angles = []
    shoulder_aligns = []
    hip_syms = []
    for p in valid_poses:
        k = p.keypoints
        if _valid(p, KP.LEFT_HIP) and _valid(p, KP.LEFT_SHOULDER) and _valid(p, KP.LEFT_WRIST):
            torso_arm_angles.append(_angle(k[KP.LEFT_HIP], k[KP.LEFT_SHOULDER], k[KP.LEFT_WRIST]))
        if _valid(p, KP.LEFT_SHOULDER) and _valid(p, KP.RIGHT_SHOULDER):
            dy = k[KP.LEFT_SHOULDER][1] - k[KP.RIGHT_SHOULDER][1]
            dx = abs(k[KP.LEFT_SHOULDER][0] - k[KP.RIGHT_SHOULDER][0]) + 1e-6
            shoulder_aligns.append(abs(np.degrees(np.arctan2(dy, dx))))
        if _valid(p, KP.LEFT_HIP) and _valid(p, KP.RIGHT_HIP) and \
           _valid(p, KP.LEFT_SHOULDER) and _valid(p, KP.RIGHT_SHOULDER):
            hip_w = np.linalg.norm(k[KP.LEFT_HIP] - k[KP.RIGHT_HIP])
            sh_w = np.linalg.norm(k[KP.LEFT_SHOULDER] - k[KP.RIGHT_SHOULDER]) + 1e-6
            hip_syms.append(abs(hip_w - sh_w) / sh_w)

    _set_mean(feats, "torso_arm_angle_deg", torso_arm_angles)
    _set_mean(feats, "shoulder_alignment_deg", shoulder_aligns)
    _set_mean(feats, "hip_width_symmetry", hip_syms)

    # --- Kick: amplitude, frequency, knee bend, symmetry -----------------
    # Monofin center vertical trace (fallback to ankle midpoint if unlabeled).
    fin_y = _vertical_trace(kp, valid_poses, KP.MONOFIN_CENTER,
                            fallback=(KP.LEFT_ANKLE, KP.RIGHT_ANKLE))
    if fin_y is not None and len(fin_y) > 2:
        body_len = _body_length(kp, valid_poses)
        amp = (np.nanmax(fin_y) - np.nanmin(fin_y))
        if body_len > 0:
            feats["kick_amplitude_norm"] = float(amp / body_len)
        feats["kick_frequency_hz"] = _dominant_freq(fin_y, fps)

    knee_angles = []
    for p in valid_poses:
        k = p.keypoints
        if _valid(p, KP.LEFT_HIP) and _valid(p, KP.LEFT_KNEE) and _valid(p, KP.LEFT_ANKLE):
            knee_angles.append(_angle(k[KP.LEFT_HIP], k[KP.LEFT_KNEE], k[KP.LEFT_ANKLE]))
    if knee_angles:
        # "peak bend" = smallest interior angle (most flexed) across the cycle.
        feats["knee_bend_peak_deg"] = float(180.0 - np.nanmin(knee_angles))

    # Kick symmetry: difference in vertical excursion between left/right ankle.
    la = _vertical_trace(kp, valid_poses, KP.LEFT_ANKLE)
    ra = _vertical_trace(kp, valid_poses, KP.RIGHT_ANKLE)
    if la is not None and ra is not None:
        lr = np.nanmax(la) - np.nanmin(la)
        rr = np.nanmax(ra) - np.nanmin(ra)
        denom = max(lr, rr, 1e-6)
        feats["kick_symmetry"] = float(abs(lr - rr) / denom)

    # --- Undulation: origin + phase coherence ----------------------------
    # Origin proxy: relative phase of shoulder vs hip vertical oscillation.
    sh_y = _vertical_trace(kp, valid_poses, KP.LEFT_SHOULDER)
    hip_y = _vertical_trace(kp, valid_poses, KP.LEFT_HIP)
    if sh_y is not None and hip_y is not None and fin_y is not None:
        feats["wave_phase_coherence"] = _phase_coherence([sh_y, hip_y, fin_y])
        # If hips lead shoulders in the wave it's good (origin→1); else →0.
        feats["undulation_origin"] = _undulation_origin(sh_y, hip_y, fin_y)

    return feats


def _set_mean(feats: Dict[str, float], key: str, values: List[float]) -> None:
    vals = [v for v in values if v == v]  # drop NaNs
    if vals:
        feats[key] = float(np.mean(vals))


def _vertical_trace(
    kp: np.ndarray,
    poses: List[PoseResult],
    idx: int,
    fallback: Optional[Tuple[int, int]] = None,
) -> Optional[np.ndarray]:
    """Y-coordinate over time for a keypoint, NaN where low-confidence."""
    ys = []
    for t, p in enumerate(poses):
        if p.scores[idx] >= FEATURE_MIN_CONF:
            ys.append(kp[t, idx, 1])
        elif fallback and p.scores[fallback[0]] >= FEATURE_MIN_CONF \
                and p.scores[fallback[1]] >= FEATURE_MIN_CONF:
            ys.append((kp[t, fallback[0], 1] + kp[t, fallback[1], 1]) / 2.0)
        else:
            ys.append(np.nan)
    arr = np.array(ys, dtype=np.float64)
    return arr if np.isfinite(arr).sum() > 2 else None


def _body_length(kp: np.ndarray, poses: List[PoseResult]) -> float:
    """Median shoulder-to-hip distance as a body-scale normaliser."""
    lengths = []
    for t, p in enumerate(poses):
        if p.scores[KP.LEFT_SHOULDER] >= FEATURE_MIN_CONF and p.scores[KP.LEFT_HIP] >= FEATURE_MIN_CONF:
            lengths.append(np.linalg.norm(kp[t, KP.LEFT_SHOULDER] - kp[t, KP.LEFT_HIP]))
    return float(np.median(lengths)) if lengths else 0.0


def _dominant_freq(signal: np.ndarray, fps: float) -> float:
    """Dominant oscillation frequency (Hz) of a 1-D signal via FFT."""
    s = signal[np.isfinite(signal)]
    if len(s) < 4:
        return 0.0
    s = s - np.mean(s)
    spectrum = np.abs(np.fft.rfft(s))
    freqs = np.fft.rfftfreq(len(s), d=1.0 / fps)
    if len(spectrum) < 2:
        return 0.0
    peak = int(np.argmax(spectrum[1:]) + 1)  # skip DC
    return float(freqs[peak])


def _phase_coherence(signals: List[np.ndarray]) -> float:
    """
    Coherence proxy in [0, 1]: mean absolute pairwise correlation of the
    (cleaned) vertical traces. A clean propagating wave correlates strongly
    along the chain.
    """
    cleaned = []
    for s in signals:
        c = s[np.isfinite(s)]
        if len(c) > 3:
            cleaned.append(c[: min(len(x[np.isfinite(x)]) for x in signals)])
    if len(cleaned) < 2:
        return 1.0
    n = min(len(c) for c in cleaned)
    cleaned = [c[:n] for c in cleaned]
    corrs = []
    for i in range(len(cleaned)):
        for j in range(i + 1, len(cleaned)):
            if np.std(cleaned[i]) > 0 and np.std(cleaned[j]) > 0:
                corrs.append(abs(np.corrcoef(cleaned[i], cleaned[j])[0, 1]))
    return float(np.mean(corrs)) if corrs else 1.0


def _undulation_origin(sh: np.ndarray, hip: np.ndarray, fin: np.ndarray) -> float:
    """
    Returns ~1 when the wave originates at the hips (hips lead the fin and the
    shoulders are comparatively quiet), ~0 when shoulders dominate. Uses the
    relative oscillation amplitude of hips vs shoulders as a transparent proxy.
    """
    sh_amp = np.nanmax(sh) - np.nanmin(sh)
    hip_amp = np.nanmax(hip) - np.nanmin(hip)
    total = sh_amp + hip_amp + 1e-6
    # Hip-dominant wave → ratio near 1; shoulder-dominant → near 0.
    return float(np.clip(hip_amp / total, 0.0, 1.0))


# ---------------------------------------------------------------------------
# SessionAnalyzer — whole video
# ---------------------------------------------------------------------------

@dataclass
class SessionResult:
    outputs: List[EngineOutput]
    features: Dict[str, float]
    report: CoachingReport


class SessionAnalyzer:
    """
    Processes a full video into a CoachingReport.

    Usage
    -----
    analyzer = SessionAnalyzer()
    analyzer.load()
    result = analyzer.analyze_video("race.mp4", athlete_history=[...])
    print(result.report.feedback.session_summary)
    """

    def __init__(
        self,
        engine: Optional[MLEngine] = None,
        coach: Optional[AICoach] = None,
        feature_extractor=None,
    ):
        self.engine = engine or MLEngine()
        self.coach = coach or AICoach(weights=ScoringWeights())
        # Allow injecting a real biomechanics engine; default to the stub.
        self.feature_extractor = feature_extractor or extract_biomechanics_features

    def load(self) -> None:
        self.engine.load()

    # ------------------------------------------------------------------

    def analyze_video(
        self,
        video_path: str,
        athlete_history: Optional[List[Dict]] = None,
        session_length_min: int = 60,
        benchmark: Optional[str] = None,
        max_frames: Optional[int] = None,
    ) -> SessionResult:
        """Process a video file end-to-end and return a SessionResult."""
        import cv2
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise FileNotFoundError(f"Cannot open video: {video_path}")
        fps = cap.get(cv2.CAP_PROP_FPS) or DEFAULT_FPS

        self.engine.reset_track()   # each video is a fresh clip — don't carry
                                     # track identity/smoothing state over from
                                     # a previous call
        outputs: List[EngineOutput] = []
        frame_idx = 0
        while True:
            ret, frame = cap.read()
            if not ret or (max_frames is not None and frame_idx >= max_frames):
                break
            outputs.append(self.engine.process_frame(frame, frame_idx=frame_idx, fps=fps))
            frame_idx += 1
        cap.release()

        return self._finalise(outputs, fps, athlete_history,
                              session_length_min, benchmark)

    def analyze_outputs(
        self,
        outputs: List[EngineOutput],
        fps: float = DEFAULT_FPS,
        athlete_history: Optional[List[Dict]] = None,
        session_length_min: int = 60,
        benchmark: Optional[str] = None,
    ) -> SessionResult:
        """Build a report from pre-computed per-frame outputs (no video I/O)."""
        return self._finalise(outputs, fps, athlete_history,
                              session_length_min, benchmark)

    # ------------------------------------------------------------------

    def _finalise(
        self,
        outputs: List[EngineOutput],
        fps: float,
        athlete_history: Optional[List[Dict]],
        session_length_min: int,
        benchmark: Optional[str],
    ) -> SessionResult:
        poses = [o.pose for o in outputs if o.pose is not None]
        features = self.feature_extractor(poses, fps) if poses else {}
        report = self.coach.analyze_session(
            features,
            athlete_history=athlete_history,
            session_length_min=session_length_min,
            benchmark=benchmark,
        )
        return SessionResult(outputs=outputs, features=features, report=report)
