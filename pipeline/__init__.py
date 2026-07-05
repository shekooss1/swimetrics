"""
SWIM AI coaching pipeline
=========================
A staged, discipline-aware pipeline (not one model):

  1 pose.py          keypoints from video (trained YOLO-pose + smoothing)
  2 segmentation.py  time-series -> cycles (kick cycles OR arm-stroke phases)
  3 features.py      biomechanical features (angles, pitch, roll, symmetry, amplitude)
  4 faults.py        rule-based fault detection vs editable thresholds
  5 report.py        fault -> drills (reuses coaching/drills.py)
  6 report.py        structured findings -> LLM prompt for a written coaching report

Disciplines: monofin, bifins, freestyle. Monofin segments by kick cycle; the
arm-stroke disciplines segment by stroke phase (catch/pull/push/recovery/entry).
"""
from .schema import Discipline, KeypointFrame, Cycle, Fault  # noqa: F401
