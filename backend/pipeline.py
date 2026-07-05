"""
Pipeline adapter
----------------
Bridges the existing finswim ML pipeline (analyze_finswim.py +
coaching/finswim_coach.py) to the API's `AnalysisReport` shape.

Flow:
    video file  ->  analyze_finswim_video()      # trained pose model -> measurements
                ->  build_finswim_coaching()      # measurements -> coaching report
                ->  to_analysis_report()          # coaching report -> API JSON

The heavy ML imports (ultralytics/torch) live inside analyze_finswim_video and
are only touched when a video is actually analysed, so importing this module —
and therefore starting the server — never requires them.
"""
from __future__ import annotations

import os
import sys
from typing import Dict, List, Optional

# The pipeline modules live one directory up (the swimAi/ root). Put it on the
# path so `analyze_finswim` and the `coaching` package import cleanly whether the
# server is started from swimAi/ or elsewhere.
SWIMAI_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SWIMAI_ROOT not in sys.path:
    sys.path.insert(0, SWIMAI_ROOT)

# Default weights: overridable via env, resolved relative to swimAi/ when relative.
_WEIGHTS_ENV = os.getenv("FINSWIM_WEIGHTS", "best.pt")
DEFAULT_WEIGHTS = (
    _WEIGHTS_ENV if os.path.isabs(_WEIGHTS_ENV)
    else os.path.join(SWIMAI_ROOT, _WEIGHTS_ENV)
)


# --- status mapping ---------------------------------------------------------
# The pipeline emits two vocabularies: per-dimension ratings
# (good / watch / needs work) and an overall band
# (excellent / strong / developing / early-stage). Both collapse onto the
# frontend's four-value status enum.
_RATING_TO_STATUS = {
    "good": "good",
    "watch": "watch",
    "needs work": "needs work",
    "n/a": "watch",
}
_BAND_TO_STATUS = {
    "excellent": "good",
    "strong": "good",
    "developing": "developing",
    "early-stage": "needs work",
}


def _round_or_none(v) -> Optional[int]:
    return None if v is None else int(round(v))


def _dominant_side(angles: Dict[str, dict]) -> str:
    """Which side the camera is facing, by mean keypoint confidence L vs R."""
    def side_conf(prefix: str) -> float:
        vals = [s.get("conf", 0.0) for lab, s in angles.items()
                if lab.startswith(prefix) and s.get("n", 0) >= 3]
        return sum(vals) / len(vals) if vals else 0.0

    left, right = side_conf("L "), side_conf("R ")
    if left == 0.0 and right == 0.0:
        return "Camera-facing side"
    return f"{'Left' if left >= right else 'Right'} side (camera-facing)"


def _symmetry_label(text: str) -> str:
    lowered = text.lower()
    for key, label in (("knee", "Knee"), ("elbow", "Elbow"), ("hip", "Hip"),
                       ("shoulder", "Shoulder"), ("ankle", "Ankle")):
        if key in lowered:
            return label
    return "Note"


def to_analysis_report(coaching: Dict) -> Dict:
    """Map a build_finswim_coaching() result onto the API's AnalysisReport dict."""
    dims: List[Dict] = []
    for d in coaching.get("dimensions", []):
        dims.append({
            "name": d["name"].capitalize(),
            "score": _round_or_none(d.get("score")),
            "status": _RATING_TO_STATUS.get(d.get("rating", "n/a"), "watch"),
            "detail": d.get("why", ""),
            "lowConfidence": bool(d.get("low_confidence", False)),
        })

    faults = coaching.get("faults", [])
    band = coaching.get("band")
    overall_status = _BAND_TO_STATUS.get(band, "developing") if band else "developing"

    drills: List[Dict] = []
    for dr in coaching.get("drills", []):
        prescription = ", ".join(
            p for p in (dr.get("reps"), dr.get("equipment"), dr.get("difficulty")) if p
        )
        drills.append({
            "name": dr.get("name", ""),
            "category": dr.get("for") or dr.get("category", ""),
            "description": dr.get("cue", ""),
            "prescription": prescription,
            "evidence": dr.get("evidence") or None,
        })

    symmetry = [
        {"label": _symmetry_label(note), "detail": note}
        for note in coaching.get("symmetry_notes", [])
    ]

    # The report scores the visible side only; surface which side that was.
    angles = coaching.get("_angles", {})

    return {
        "title": "Finswim technique report",
        "overallScore": _round_or_none(coaching.get("overall_score")),
        "overallStatus": overall_status,
        "side": _dominant_side(angles),
        "topFix": faults[0] if faults else None,
        "dimensions": dims,
        "faults": faults,
        "strengths": coaching.get("strengths", []),
        "symmetry": symmetry,
        "drills": drills,
        "confidenceNote": coaching.get("confidence_note"),
    }


# Demo fallback: when no trained best.pt is present we can't run pose
# estimation, but we still want the full upload→analyze→render loop to work.
# Set SWIMETRICS_ALLOW_DEMO=0 to disable and force a hard error instead.
ALLOW_DEMO = os.getenv("SWIMETRICS_ALLOW_DEMO", "1").strip().lower() not in ("0", "false", "no")

# Plain-language coaching note, assembled locally from the measured numbers
# (no external API). On by default; set SWIMAI_COACH_NOTE=0 to omit it.
COACH_NOTE_ON = os.getenv("SWIMAI_COACH_NOTE", "1").strip().lower() not in ("0", "false", "no")


def _attach_coaching_note(coaching: Dict, report: Dict) -> None:
    if not COACH_NOTE_ON:
        return
    try:
        from coaching.narrate import build_narrative
        note = build_narrative(coaching)
    except Exception:
        return  # never let the note break a real analysis
    if note.get("text"):
        report["coachingNote"] = {"text": note["text"], "source": note.get("source", "local-template")}

# Representative side-on monofin measurements — fed through the *real* coaching
# pipeline so the demo report is generated exactly like a live one.
_DEMO_METRICS: Dict = {
    "detection_rate_pct": 100.0, "kick_count": 21, "kick_rate_per_min": 49.0,
    "body_pitch": {"mean": 6.0, "absmean": 13.0, "std": 9.0, "n": 120},
    "fin_amplitude_torsolen": 3.47,
    "angles": {
        "R elbow":    {"mean": 162, "std": 6,  "p10": 150, "p90": 176, "n": 110, "conf": 0.62},
        "R shoulder": {"mean": 171, "std": 8,  "p10": 150, "p90": 179, "n": 108, "conf": 0.60},
        "R hip":      {"mean": 171, "std": 7,  "p10": 160, "p90": 179, "n": 105, "conf": 0.55},
        "R knee":     {"mean": 157, "std": 12, "p10": 137, "p90": 175, "n": 105, "conf": 0.55},
        "L knee":     {"mean": 127, "std": 15, "p10": 100, "p90": 150, "n": 50,  "conf": 0.45},
    },
}


def _probe_video(video_path: str) -> Dict:
    """Open the upload with OpenCV to confirm it's a real, readable video and
    read its metadata. Raises RuntimeError if it can't be decoded."""
    try:
        import cv2
    except Exception:  # pragma: no cover - cv2 is a core dependency
        return {}
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError("Couldn't read that video file — try re-exporting as H.264 .mp4.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    ok, _ = (cap := cv2.VideoCapture(video_path)).read()
    cap.release()
    if not ok:
        raise RuntimeError("Couldn't decode any frames from that video.")
    duration = frames / fps if fps else 0.0
    return {"fps": round(fps, 1), "frames": int(frames),
            "width": width, "height": height, "duration": round(duration, 1)}


def _demo_report(meta: Dict) -> Dict:
    """Build a labelled demo report via the real coaching pipeline."""
    from coaching.finswim_coach import build_finswim_coaching

    coaching = build_finswim_coaching(_DEMO_METRICS)
    coaching["_angles"] = _DEMO_METRICS["angles"]
    report = to_analysis_report(coaching)
    _attach_coaching_note(coaching, report)
    # Illustrative skeleton so the pose overlay is visible without a trained model.
    try:
        from backend.pose_demo import demo_pose
        report["pose"] = demo_pose(meta)
    except Exception:
        pass

    detail = ""
    if meta.get("duration"):
        detail = (f" Received your {meta['duration']}s clip "
                  f"({meta.get('width')}×{meta.get('height')} @ {meta.get('fps')}fps).")
    report["confidenceNote"] = (
        "DEMO SCORING — no trained best.pt weights were found on the server, so "
        "this report uses sample measurements rather than analysing your footage." + detail +
        " Add your best.pt (or set FINSWIM_WEIGHTS) and re-analyze for real, "
        "video-derived scores."
    )
    return report


def analyze_video_file(
    video_path: str,
    weights: Optional[str] = None,
    sample_every: int = 2,
    max_frames: Optional[int] = None,
    device: Optional[str] = None,
) -> Dict:
    """Run the full pipeline on a video path and return an AnalysisReport dict.

    If the trained weights are missing and demo mode is allowed, returns a
    labelled demo report (after validating the upload is a real video) so the
    end-to-end flow still works. Raises FileNotFoundError (missing weights with
    demo disabled) or RuntimeError (ML deps missing / undecodable video / no
    confident keypoints), which the API layer turns into 4xx/5xx.
    """
    weights = weights or DEFAULT_WEIGHTS

    if not os.path.exists(weights):
        if not ALLOW_DEMO:
            raise FileNotFoundError(f"weights not found: {weights}")
        # Validate the real upload, then return a clearly-labelled demo report.
        return _demo_report(_probe_video(video_path))

    from analyze_finswim import analyze_finswim_video
    from coaching.finswim_coach import build_finswim_coaching

    measurements = analyze_finswim_video(
        video_path,
        weights=weights,
        device=device,
        sample_every=sample_every,
        max_frames=max_frames,
    )
    coaching = build_finswim_coaching(measurements)
    if coaching.get("overall_score") is None:
        raise RuntimeError(
            "Not enough confident keypoints to score technique on this clip. "
            "Try a clearer side-on shot with the swimmer well-lit and in frame."
        )
    # Stash the raw angle stats so to_analysis_report can name the visible side.
    coaching["_angles"] = measurements.get("angles", {})
    report = to_analysis_report(coaching)
    _attach_coaching_note(coaching, report)
    # Real per-frame skeleton for the web overlay (from the trained model).
    pose = measurements.get("pose")
    if pose and pose.get("frames"):
        report["pose"] = pose
    return report
