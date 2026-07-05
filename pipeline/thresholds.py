"""
Stage 4 inputs - editable fault thresholds
==========================================
These are the knobs. Numbers marked [lit] come from the finswimming literature
(see SOURCES); numbers marked [tune] are sensible placeholders you should
replace with your own validated values. Nothing here is trained - it's coaching
knowledge as constants, which is exactly the point of the rule-based MVP.

Key evidence baked in:
  * Peak knee bend in the propulsive kick ~124.7 deg (range ~119-130) for elite
    finswimmers [Kunitson & Port 2017]. So a knee that barely bends (>~140) is a
    FAULT (too stiff), and one that over-bends (<~115) is cycling.
  * Higher kick frequency did NOT improve velocity in elite monofin swimmers;
    lower can be more efficient -> flag over-kicking rather than praising rate.
  * Stroke frequency falls and joint amplitude rises with race distance -> treat
    frequency vs distance as a normalisation, not a single flat cutoff.
"""
from .schema import Discipline

SOURCES = {
    "knee_peak": ("Kunitson & Port (2017): elite finswimmers' peak knee bend "
                  "~124.7 deg (range ~119-130) in the propulsive kick phase."),
    "kick_freq": ("Kick-frequency / metabolic-efficiency study (elite monofin): "
                  "higher kick frequency did not improve velocity; lower can be "
                  "more efficient -> over-kicking is a fault, not a virtue."),
    "distance_norm": ("A Kinematic Study of Finswimming at Surface (PMC3899537): "
                      "stroke frequency decreases and joint amplitude increases "
                      "with race distance -> normalise thresholds by distance."),
    "undulation": ("Surface kinematics: finswimming propulsion comes from vertical "
                   "body displacement (dolphin-like), not upper-body movement."),
    "starts": ("Kinematic Comparison of Start Technique in Bi-Finswimming "
               "(MDPI, Oct 2025): hip/knee/ankle references for grab vs kick "
               "start - basis for a future start-fault module."),
}

# Which sources back each discipline (rendered in the report footer).
DISCIPLINE_SOURCES = {
    Discipline.MONOFIN: ["knee_peak", "kick_freq", "distance_norm", "undulation"],
    Discipline.BIFINS: ["knee_peak", "kick_freq", "undulation"],
    Discipline.FREESTYLE: [],
}

THRESHOLDS = {
    Discipline.MONOFIN: {
        # --- streamline ---
        "streamline_elbow_min": 165.0,     # [tune] deg; below = bent-arm streamline
        "body_pitch_max": 12.0,            # [tune] deg off horizontal (sustained)
        # --- kick / knee (propulsive-phase peak bend) ---
        "knee_peak_ideal_lo": 119.0,       # [lit] Kunitson & Port 2017
        "knee_peak_ideal_hi": 130.0,       # [lit]
        "knee_overbend_max": 115.0,        # [lit] p10 below this = cycling/over-bend
        "knee_stiff_min": 140.0,           # [lit] p10 above this = too stiff
        # --- undulation ---
        "undulation_amp_min": 0.15,        # [tune] fin travel / torso-len; below = knee-driven
        # --- kick frequency (over-kicking) ---
        "kick_rate_high_per_min": 180.0,   # [tune] above = likely over-kicking (see kick_freq)
    },
    Discipline.FREESTYLE: {
        "catch_elbow_min": 100.0,          # [tune] deg at catch; below = arm collapsed
        "catch_elbow_max": 150.0,          # [tune] deg; above = dropped/straight-arm catch
        "body_roll_min": 25.0,             # [tune] deg peak roll proxy; below = swimming flat
        "symmetry_max_diff": 20.0,         # [tune] deg L/R catch-elbow difference
        "stroke_rate_lo": 60.0,            # [tune] strokes/min band
        "stroke_rate_hi": 110.0,           # [tune]
    },
}
# Bi-fins freestyle: same arm-stroke rules as freestyle (fins change the kick,
# not the catch). Kick faults for bi-fins can be added later.
THRESHOLDS[Discipline.BIFINS] = dict(THRESHOLDS[Discipline.FREESTYLE])


def sources_for(discipline) -> list:
    return [SOURCES[k] for k in DISCIPLINE_SOURCES.get(Discipline(discipline), [])]
