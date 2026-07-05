"""
Stage 4 - rule-based fault detection
====================================
Compares extracted features against thresholds.py. No training data. Each fault
carries the measured value, the target band, a plain-language message, and a
'dimension' used to look up drills. Monofin knee logic uses the elite
propulsive-phase knee-bend reference (~124.7 deg) from Kunitson & Port (2017).
"""
from __future__ import annotations

from typing import List, Optional

from .schema import Discipline, Fault
from .thresholds import THRESHOLDS
from .features import (frame_angles, body_pitch, body_roll_proxy,
                       fin_amplitude_torsolen, stat)


# --- helpers ----------------------------------------------------------------
def _agg_angle(frames, name, thr=0.30):
    return stat([frame_angles(f, thr).get(name) for f in frames])


def _best(a, b):
    """Pick the better-sampled side (more visible frames = camera-facing side)."""
    cands = [s for s in (a, b) if s and s["n"] >= 3]
    return max(cands, key=lambda s: s["n"]) if cands else None


def _phase_frames(frames, cycles, phase):
    fi = {f.idx: f for f in frames}
    out = []
    for c in cycles:
        if phase in c.phases:
            a, b = c.phases[phase]
            out += [fi[i] for i in range(a, b + 1) if i in fi]
    return out


def _cadence_per_min(frames, cycles) -> Optional[float]:
    if not cycles or len(frames) < 2:
        return None
    dur = (frames[-1].t - frames[0].t) or 1e-6
    return len(cycles) / dur * 60.0


# --- monofin ----------------------------------------------------------------
def detect_monofin(frames, cycles, T, thr=0.30) -> List[Fault]:
    faults: List[Fault] = []

    elbow = _best(_agg_angle(frames, "r_elbow", thr), _agg_angle(frames, "l_elbow", thr))
    if elbow and elbow["mean"] < T["streamline_elbow_min"]:
        faults.append(Fault(
            "mono_bent_arm", "Bent-arm streamline", "streamline", "monofin", "fault",
            round(elbow["mean"], 1), f">={T['streamline_elbow_min']:.0f}deg",
            f"Arms not locked in streamline (elbow ~{elbow['mean']:.0f}deg). "
            f"Bent arms add frontal drag."))

    bp = stat([abs(v) for v in (body_pitch(f, thr) for f in frames) if v is not None])
    if bp and bp["mean"] > T["body_pitch_max"]:
        faults.append(Fault(
            "mono_body_pitch", "Body not flat", "streamline", "monofin", "fault",
            round(bp["mean"], 1), f"<={T['body_pitch_max']:.0f}deg",
            f"Body riding ~{bp['mean']:.0f}deg off horizontal - swimming up/down-hill adds drag."))

    knee = _best(_agg_angle(frames, "r_knee", thr), _agg_angle(frames, "l_knee", thr))
    if knee:
        p10 = knee["p10"]                     # most-bent point in the kick cycle
        ideal = f"~125deg (elite {T['knee_peak_ideal_lo']:.0f}-{T['knee_peak_ideal_hi']:.0f}, Kunitson & Port 2017)"
        if p10 < T["knee_overbend_max"]:
            faults.append(Fault(
                "mono_knee_cycle", "Knee over-bend (cycling)", "kick", "monofin", "fault",
                round(p10, 1), ideal,
                f"Knees over-bending to ~{p10:.0f}deg - pedalling instead of whipping the fin "
                f"from the hips. Elite peak bend is {ideal}.", phase="downbeat"))
        elif p10 > T["knee_stiff_min"]:
            faults.append(Fault(
                "mono_knee_stiff", "Legs too stiff", "kick", "monofin", "watch",
                round(p10, 1), ideal,
                f"Knees barely bend (~{p10:.0f}deg peak) - little fin load. Elites bend to {ideal} "
                f"in the propulsive phase; add controlled knee drive.", phase="downbeat"))

    amp = fin_amplitude_torsolen(frames, thr)
    if amp is not None and amp < T["undulation_amp_min"]:
        faults.append(Fault(
            "mono_low_undulation", "Low undulation amplitude", "undulation", "monofin", "watch",
            round(amp, 3), f">={T['undulation_amp_min']:.2f} torso-len",
            f"Small body wave (fin travel ~{amp:.2f} torso-len). Finswimming propulsion comes from "
            f"vertical body displacement - build the wave from the hips.", confidence="low"))

    kr = _cadence_per_min(frames, cycles)
    if kr and kr > T["kick_rate_high_per_min"]:
        faults.append(Fault(
            "mono_over_kick", "Possible over-kicking", "kick", "monofin", "info",
            round(kr, 1), f"<~{T['kick_rate_high_per_min']:.0f}/min",
            f"Kick rate ~{kr:.0f}/min is high. In elite monofin studies a higher kick frequency did "
            f"not improve velocity - check whether a lower, longer kick is more efficient here."))
    return faults


# --- freestyle / bi-fins (arm stroke) ---------------------------------------
def detect_arm_stroke(frames, cycles, T, discipline, thr=0.30) -> List[Fault]:
    faults: List[Fault] = []
    catch = _phase_frames(frames, cycles, "catch") or frames   # fallback: whole clip

    er = _agg_angle(catch, "r_elbow", thr)
    el = _agg_angle(catch, "l_elbow", thr)
    for side, lab, st in (("r", "R", er), ("l", "L", el)):
        if st and st["mean"] > T["catch_elbow_max"]:
            faults.append(Fault(
                f"free_dropped_elbow_{side}", f"Dropped/straight-arm catch ({lab})", "race",
                discipline, "fault", round(st["mean"], 1),
                f"{T['catch_elbow_min']:.0f}-{T['catch_elbow_max']:.0f}deg",
                f"{lab} arm too straight at the catch (elbow ~{st['mean']:.0f}deg) - a dropped elbow "
                f"spills the catch; keep a high elbow and press the forearm back.", phase="catch"))

    roll = stat([v for v in (body_roll_proxy(f, thr) for f in frames) if v is not None])
    if roll and roll["p90"] < T["body_roll_min"]:
        faults.append(Fault(
            "free_flat", "Insufficient body roll", "streamline", discipline, "watch",
            round(roll["p90"], 1), f">={T['body_roll_min']:.0f}deg peak",
            f"Little body roll (peak ~{roll['p90']:.0f}deg) - swimming flat shortens the reach and "
            f"cuts power from the core.", confidence="low"))

    if er and el and er["n"] >= 3 and el["n"] >= 3:
        d = abs(er["mean"] - el["mean"])
        if d > T["symmetry_max_diff"]:
            faults.append(Fault(
                "free_asymmetry", "L/R catch asymmetry", "kick", discipline, "watch",
                round(d, 1), f"<={T['symmetry_max_diff']:.0f}deg",
                f"Left/right catch differ by ~{d:.0f}deg (R {er['mean']:.0f} vs L {el['mean']:.0f}) - "
                f"uneven catch; drill the weaker side.", confidence="low"))

    sr = _cadence_per_min(frames, cycles)
    if sr and (sr < T["stroke_rate_lo"] or sr > T["stroke_rate_hi"]):
        faults.append(Fault(
            "free_rate", "Stroke rate off band", "race", discipline, "info", round(sr, 1),
            f"{T['stroke_rate_lo']:.0f}-{T['stroke_rate_hi']:.0f} spm",
            f"Stroke rate ~{sr:.0f}/min is outside the "
            f"{T['stroke_rate_lo']:.0f}-{T['stroke_rate_hi']:.0f} target band."))
    return faults


# --- dispatch ---------------------------------------------------------------
def detect(discipline, frames, cycles, thr=0.30) -> List[Fault]:
    d = Discipline(discipline)
    T = THRESHOLDS[d]
    if d == Discipline.MONOFIN:
        return detect_monofin(frames, cycles, T, thr)
    return detect_arm_stroke(frames, cycles, T, d.value, thr)
