"""
Drill Database
==============
Catalogue of real swimming + finswimming technique drills. Each drill is tagged
with the score dimensions it improves, the stroke(s) it applies to, the
equipment and difficulty — so the AI coach can map a measured weakness (from
race analysis and/or pose biomechanics) straight to remediation.

Dimensions (match coaching.scorer): streamline, kick, undulation, start, turn, race.
Strokes: free, back, breast, fly, monofin, bifins, all.

Backward compatible: the original finswimming drills keep their exact names
(referenced by coaching.feedback) and the new `strokes` field defaults to
["all"], so positional construction is unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class Equipment(str, Enum):
    # Finswimming
    MONOFIN = "monofin"
    BI_FINS = "bi-fins"
    FINS_OPTIONAL = "fins-optional"
    NO_FINS = "no-fins"
    # Pool swimming
    NONE = "none"
    SWIM_FINS = "swim-fins"
    SHORT_FINS = "short-fins"
    PADDLES = "paddles"
    PULL_BUOY = "pull-buoy"
    KICKBOARD = "kickboard"
    SNORKEL = "snorkel"
    TEMPO_TRAINER = "tempo-trainer"
    PARACHUTE = "parachute"


class Difficulty(str, Enum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class Category(str, Enum):
    STREAMLINE = "streamline"
    KICK = "kick"
    UNDULATION = "undulation"
    START = "start"
    TURN = "turn"
    RACE = "race"


# Stroke tags (plain strings to stay decoupled from race.events.Stroke).
ALL_STROKES = ["all"]
POOL = ["free", "back", "breast", "fly"]
FIN = ["monofin", "bifins"]


@dataclass(frozen=True)
class Drill:
    name: str
    category: Category
    targets: List[str]            # score dimensions improved
    description: str
    reps_or_duration: str
    equipment: Equipment
    difficulty: Difficulty
    video_cue: str                # 1-sentence visual checkpoint for the coach
    strokes: List[str] = field(default_factory=lambda: ["all"])
    evidence: str = ""            # short, research-grounded rationale (the "why")


# ---------------------------------------------------------------------------
# Evidence base — representative peer-reviewed research the newer drills draw on.
# These are honest starting points, not a substitute for the primary sources;
# they anchor the mechanistic rationale in each drill's `evidence` line.
# ---------------------------------------------------------------------------

REFERENCES: List[str] = [
    "Connaboy, Coleman & Sanders — Hydrodynamics of undulatory underwater "
    "swimming: a review (J. Sports Sciences, 2009).",
    "Arellano et al. — Underwater undulatory swimming: kinematics, vortex "
    "propulsion and the amplitude×frequency trade-off (Univ. of Granada, "
    "multiple studies 2002–2020).",
    "Nicolas & Bideau — A kinematic and dynamic comparison of surface and "
    "underwater monofin swimming (Human Movement Science, 2009).",
    "Naemi, Easson & Sanders — Hydrokinematic index of gliding efficiency / "
    "streamline glide-decay drag (2010).",
    "Marinho, Barbosa et al. — CFD of the streamlined glide position and hand/"
    "body drag (Journal of Applied Biomechanics, 2009–2011).",
    "Vilas-Boas, Fernandes & Barbosa — Start and turn biomechanics; 15 m "
    "underwater phase as a decisive race sub-phase.",
    "Willems, Cornelis et al. / Yamakawa — ankle plantar-flexion range and "
    "dolphin-kick propulsion in fin & flutter kicking.",
    "Pyne & Sharma; di Prampero / critical-speed & pacing models — even-to-"
    "negative pacing and race-pace distribution in pool events.",
]


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------

DRILLS: List[Drill] = [
    # ================= FINSWIMMING (original 24, names preserved) =========
    Drill("Streamline Glide Holds", Category.STREAMLINE, ["streamline"],
          "Push off the wall in a tight streamline, hands stacked, biceps behind "
          "the ears, and hold the glide silently until you slow to a stop.",
          "8 x 1 push-off", Equipment.NO_FINS, Difficulty.BEGINNER,
          "Hands stacked and locked, head neutral, no gap between arms and ears.",
          ["all"]),
    Drill("Wall Streamline Posture", Category.STREAMLINE, ["streamline"],
          "Standing against a wall, press heels, hips, upper back and hands flat "
          "to the wall in a full overhead streamline to groove the shape on land.",
          "3 x 30 s", Equipment.NONE, Difficulty.BEGINNER,
          "Lower back stays flat against the wall, ribs down.", ["all"]),
    Drill("Superman Float", Category.STREAMLINE, ["streamline"],
          "Face-down static float in full streamline, exhaling slowly, feeling a "
          "single straight line from fingertips through the toes.",
          "5 x 20 s", Equipment.FINS_OPTIONAL, Difficulty.BEGINNER,
          "Body is one flat plank; hips do not sink below the shoulders.", ["all"]),
    Drill("Streamline Kick on Side", Category.STREAMLINE, ["streamline", "kick"],
          "Hold streamline while kicking on one side to expose and correct "
          "shoulder/hip rotation that breaks the line.",
          "6 x 15 m per side", Equipment.MONOFIN, Difficulty.INTERMEDIATE,
          "Top hip stacked over bottom hip; shoulders square through the kick.",
          ["monofin", "free", "back"],
          "Side kicking exposes the rotation and asymmetry that a prone monofin "
          "view hides, and preserves the streamlined line (UUS orientation studies)."),
    Drill("Torpedo Push Distance", Category.STREAMLINE, ["streamline", "turn"],
          "Maximal-tension streamline push-offs, marking and beating your glide "
          "distance to reward a tighter, lower-drag line.",
          "10 x push for distance", Equipment.MONOFIN, Difficulty.INTERMEDIATE,
          "Fingertip-to-toe line never bends; chin tucked, eyes down.", ["all"]),
    Drill("Vertical Monofin Kicking", Category.KICK, ["kick"],
          "Kick in a vertical position in deep water, arms crossed on chest, to "
          "build kick power and amplitude without forward escape.",
          "6 x 20 s", Equipment.MONOFIN, Difficulty.INTERMEDIATE,
          "Fin sweeps a large arc; hips drive the motion, knees stay soft.",
          ["monofin"],
          "Vertical kicking isolates hip-driven amplitude and power without "
          "forward escape, the propulsive core of undulatory swimming (Arellano)."),
    Drill("Streamline Monofin Kick", Category.KICK, ["kick", "streamline"],
          "Full-body dolphin kick with the monofin in tight streamline, focusing "
          "on continuous propulsion off both up- and down-beats.",
          "8 x 25 m", Equipment.MONOFIN, Difficulty.INTERMEDIATE,
          "Both kick directions produce thrust; no dead phase at the top.",
          ["monofin"]),
    Drill("Knee-Tap Kick Check", Category.KICK, ["kick"],
          "Kick while consciously limiting knee bend, imagining tapping the water "
          "with straight-ish legs to correct cycling/over-bending.",
          "6 x 20 m", Equipment.MONOFIN, Difficulty.INTERMEDIATE,
          "Knee angle stays open at the bottom of the kick (no bicycle motion).",
          ["monofin", "fly"]),
    Drill("Single-Beat Power Kicks", Category.KICK, ["kick"],
          "From a glide, fire one maximal kick and glide out, isolating the power "
          "and amplitude of a single propulsive beat.",
          "12 x 1 kick + glide", Equipment.MONOFIN, Difficulty.ADVANCED,
          "One explosive whip of the fin, then a long quiet glide.", ["monofin"]),
    Drill("Tempo Trainer Kick", Category.KICK, ["kick", "race"],
          "Kick to a tempo beeper, holding a fixed cadence to build kick-frequency "
          "consistency and rhythm under fatigue.",
          "5 x 50 m at set tempo", Equipment.TEMPO_TRAINER, Difficulty.ADVANCED,
          "Each down-beat lands exactly on the beep, lap after lap.", ["all"]),
    Drill("Bi-Fin Symmetry Kick", Category.KICK, ["kick"],
          "Dolphin kick in bi-fins to expose left/right asymmetry that a monofin "
          "masks, equalising the effort of each leg.",
          "6 x 25 m", Equipment.BI_FINS, Difficulty.INTERMEDIATE,
          "Both fins reach the same depth and snap with equal force.",
          ["bifins", "free"]),
    Drill("Resisted Kick (Band/Parachute)", Category.KICK, ["kick"],
          "Kick against a drag parachute or belt cord to overload kick power and "
          "amplitude.",
          "6 x 15 m max effort", Equipment.PARACHUTE, Difficulty.ADVANCED,
          "Amplitude is maintained despite the load; hips keep driving.", ["all"]),
    Drill("Hip-Initiated Body Wave", Category.UNDULATION, ["undulation"],
          "Slow, exaggerated body wave starting at the hips and rolling down to "
          "the fin, teaching the wave to originate below the shoulders.",
          "6 x 15 m slow", Equipment.MONOFIN, Difficulty.INTERMEDIATE,
          "The wave is born at the hips; shoulders stay relatively quiet.",
          ["monofin", "fly"],
          "A hip-initiated wave propagates more economically than a shoulder-led "
          "one, reducing wasted amplitude/drag (undulatory economy research)."),
    Drill("Chest-Press Dolphin", Category.UNDULATION, ["undulation", "streamline"],
          "Press the chest and ride the rebound into a hip-driven undulation, "
          "linking the upper-body press to the lower-body wave.",
          "6 x 20 m", Equipment.FINS_OPTIONAL, Difficulty.INTERMEDIATE,
          "Press-then-release rhythm flows smoothly into the kick.",
          ["fly", "monofin"]),
    Drill("Segmented Wave Count", Category.UNDULATION, ["undulation"],
          "Mentally count shoulders-hips-knees-fin as the wave passes each, "
          "training clean sequential phase propagation.",
          "8 x 15 m", Equipment.MONOFIN, Difficulty.ADVANCED,
          "Each segment moves in order; no two segments fire at once.",
          ["monofin", "fly"]),
    Drill("Underwater Dolphin Fly-Through", Category.UNDULATION, ["undulation", "kick"],
          "Continuous underwater dolphin off the wall to mid-pool, holding the "
          "wave amplitude and coherence for the full distance.",
          "8 x 15 m underwater", Equipment.MONOFIN, Difficulty.ADVANCED,
          "Wave amplitude does not collapse before surfacing.", ["all"]),
    Drill("Slow-Motion Undulation", Category.UNDULATION, ["undulation"],
          "Exaggeratedly slow whole-body undulation to feel and fix where the "
          "wave breaks or stalls.",
          "5 x 15 m", Equipment.FINS_OPTIONAL, Difficulty.BEGINNER,
          "One continuous ripple head-to-toe with no flat dead spot.",
          ["fly", "monofin"]),
    Drill("Block Start Entries", Category.START, ["start"],
          "Repeated dive starts focusing on a clean, narrow entry hole and a "
          "15-20 degree takeoff trajectory.",
          "10 x start", Equipment.NONE, Difficulty.INTERMEDIATE,
          "Body passes through one hole in the water; minimal splash.", ["all"]),
    Drill("Reaction-Time Starts", Category.START, ["start"],
          "Starts triggered by a random audio signal to sharpen reaction time off "
          "the block.",
          "12 x reaction start", Equipment.NONE, Difficulty.ADVANCED,
          "First movement comes immediately after the beep, no hesitation.", ["all"]),
    Drill("Streamline Entry + Breakout", Category.START, ["start", "streamline"],
          "Dive, hold a deep streamline, then transition into underwater dolphin "
          "to maximise breakout distance before surfacing.",
          "8 x start to breakout", Equipment.FINS_OPTIONAL, Difficulty.ADVANCED,
          "First kick starts only after the glide decelerates to race speed.",
          ["all"]),
    Drill("Takeoff Angle Box Jumps (Dry)", Category.START, ["start"],
          "Dryland jumps off a block onto a mat focusing on a low, forward "
          "15-20 degree projection rather than jumping up.",
          "4 x 6 jumps", Equipment.NONE, Difficulty.BEGINNER,
          "Trajectory is forward and flat, not high and vertical.", ["all"]),
    Drill("Fast-Feet Wall Turns", Category.TURN, ["turn"],
          "Repeated turns emphasising minimal wall-contact time and an explosive "
          "plant-and-push.",
          "10 x turn", Equipment.MONOFIN, Difficulty.INTERMEDIATE,
          "Feet plant and leave the wall almost instantly; no pause.", ["all"]),
    Drill("Push-Off Velocity Turns", Category.TURN, ["turn", "streamline"],
          "Turns scored on glide distance to reward a powerful, tight-streamline "
          "push-off.",
          "8 x turn for distance", Equipment.MONOFIN, Difficulty.ADVANCED,
          "Push-off is into an already-formed streamline, not formed afterwards.",
          ["all"]),
    Drill("Turn-to-Breakout Chain", Category.TURN, ["turn", "undulation"],
          "Approach, turn, push-off and immediately chain into underwater dolphin, "
          "linking wall power to the breakout wave.",
          "8 x turn + breakout", Equipment.MONOFIN, Difficulty.ADVANCED,
          "Streamline holds through the push, then flows into the first kick.",
          ["all"]),

    # ================= FREESTYLE ==========================================
    Drill("Catch-Up Freestyle", Category.RACE, ["race", "streamline"],
          "Swim freestyle touching hands out front before each pull, lengthening "
          "the stroke and grooving a patient, high-elbow catch.",
          "6 x 50 m", Equipment.NONE, Difficulty.BEGINNER,
          "Hands meet in full extension; no overlap rushed at the front.",
          ["free"]),
    Drill("Single-Arm Freestyle", Category.KICK, ["kick", "streamline", "race"],
          "Swim freestyle with one arm only, the other extended, isolating catch, "
          "rotation and a steady kick.",
          "8 x 50 m (alt arms)", Equipment.SNORKEL, Difficulty.INTERMEDIATE,
          "Body rotates around a stable spine; kick never stops.", ["free"]),
    Drill("Fingertip Drag", Category.STREAMLINE, ["streamline", "race"],
          "Drag the fingertips along the surface on recovery to promote a high "
          "elbow and a compact, balanced stroke.",
          "6 x 50 m", Equipment.NONE, Difficulty.BEGINNER,
          "Elbow leads the recovery, fingers relaxed and low.", ["free", "back"]),
    Drill("Front Scull", Category.RACE, ["race"],
          "Small in-and-out sculling at the front of the stroke to build feel for "
          "the water and an early vertical forearm.",
          "8 x 25 m", Equipment.SNORKEL, Difficulty.INTERMEDIATE,
          "Forearm presses back early; elbow stays high and still.",
          ["free", "fly"]),
    Drill("Fist Drill", Category.RACE, ["race"],
          "Swim freestyle with closed fists, then open the hands, heightening "
          "forearm awareness for a better catch.",
          "6 x 50 m (fist/open)", Equipment.NONE, Difficulty.INTERMEDIATE,
          "When fists open, the whole forearm grabs and holds water.", ["free"]),
    Drill("6-Kick Switch", Category.KICK, ["kick", "streamline", "undulation"],
          "On the side in streamline, kick six times then take one stroke and "
          "switch sides, linking kick rhythm to rotation timing.",
          "8 x 50 m", Equipment.SWIM_FINS, Difficulty.INTERMEDIATE,
          "Six controlled kicks per switch; head stays neutral on the side.",
          ["free", "back"]),
    Drill("Heads-Up Tempo Free", Category.RACE, ["race"],
          "Short heads-up (polo) freestyle bursts to lift stroke rate and front-"
          "end power for sprint starts and breakouts.",
          "8 x 15 m fast", Equipment.NONE, Difficulty.ADVANCED,
          "Quick, punchy strokes; hips stay high despite the raised head.",
          ["free"]),
    Drill("Broken 50s at Race Pace", Category.RACE, ["race"],
          "Swim the race distance broken into segments with short rest, holding "
          "exact goal-pace splits to train pacing and speed maintenance.",
          "50m as 2x25 @ goal, 10s rest", Equipment.NONE, Difficulty.ADVANCED,
          "Each segment matches the target split; rate stays controlled.",
          ["free", "back", "breast", "fly"]),
    Drill("DPS Count-Down", Category.RACE, ["race"],
          "Swim repeats reducing stroke count per length by one while holding "
          "pace, training distance-per-stroke efficiency.",
          "8 x 50 m descending count", Equipment.NONE, Difficulty.INTERMEDIATE,
          "Same speed, fewer strokes; the glide lengthens without stalling.",
          ["free", "back"]),

    # ================= BACKSTROKE =========================================
    Drill("Backstroke Streamline Kick", Category.KICK, ["kick", "streamline"],
          "Kick on the back in a tight overhead streamline, eyes up, hips high, "
          "building a fast flutter and a stable line.",
          "8 x 25 m", Equipment.SWIM_FINS, Difficulty.BEGINNER,
          "Toes just break the surface; knees stay below the water.",
          ["back"]),
    Drill("Double-Arm Backstroke", Category.UNDULATION, ["undulation", "streamline"],
          "Both arms recover together to expose body-line drops and teach a "
          "connected, rhythmic backstroke.",
          "6 x 50 m", Equipment.PULL_BUOY, Difficulty.INTERMEDIATE,
          "Hips ride high as both arms enter; no mid-back collapse.", ["back"]),
    Drill("Backstroke Rotation Switch", Category.STREAMLINE, ["streamline", "race"],
          "Kick on the back and rotate to each shoulder with one arm extended, "
          "grooving the rotation that drives backstroke.",
          "8 x 50 m", Equipment.SNORKEL, Difficulty.INTERMEDIATE,
          "Rotate shoulder-and-hip together; head dead still.", ["back"]),
    Drill("Backstroke Start Arch + UDK", Category.START, ["start", "undulation"],
          "From the wall, drive the hips up into an arched entry and chain into "
          "underwater dolphin off the backstroke start.",
          "8 x start", Equipment.SWIM_FINS, Difficulty.ADVANCED,
          "Hips lead a clean arch; first dolphin starts deep, not at the surface.",
          ["back"]),

    # ================= BREASTSTROKE =======================================
    Drill("Breaststroke Pull-Down", Category.START, ["start", "streamline", "turn"],
          "Practise the underwater pull-out (pull, dolphin, kick, glide) off "
          "every start and turn for a fast, legal breakout.",
          "10 x pull-out", Equipment.NONE, Difficulty.ADVANCED,
          "One long pull to the thighs, one dolphin, then kick to streamline.",
          ["breast"]),
    Drill("2 Kicks 1 Pull", Category.RACE, ["race", "undulation"],
          "Insert two kicks per arm-pull to clean up breaststroke timing and "
          "streamline between strokes.",
          "6 x 50 m", Equipment.NONE, Difficulty.INTERMEDIATE,
          "Full glide in streamline after each kick before the next pull.",
          ["breast"]),
    Drill("Breaststroke Kick on Back", Category.KICK, ["kick"],
          "Kick breaststroke on the back to see the heels and fix a narrow, "
          "fast, symmetrical whip with turned-out feet.",
          "8 x 25 m", Equipment.KICKBOARD, Difficulty.BEGINNER,
          "Heels draw to the seat, feet turn out, then whip together.",
          ["breast"]),
    Drill("Breaststroke Pull-Buoy Timing", Category.RACE, ["race"],
          "Pull-only breaststroke with a buoy to isolate a quick, compact pull "
          "and an early, aggressive lunge forward.",
          "6 x 50 m", Equipment.PULL_BUOY, Difficulty.INTERMEDIATE,
          "Hands shoot forward fast; shoulders shrug to a tight line.",
          ["breast"]),

    # ================= BUTTERFLY ==========================================
    Drill("Head-Lead Body Dolphin", Category.UNDULATION, ["undulation"],
          "Arms at sides, undulate the whole body from the chest through the "
          "hips to the feet, building the fly wave with no arms.",
          "8 x 15 m", Equipment.NONE, Difficulty.BEGINNER,
          "A continuous ripple head-to-feet; chest presses, hips follow.",
          ["fly", "monofin"]),
    Drill("3-3-3 Butterfly", Category.RACE, ["race", "undulation"],
          "Three right-arm, three left-arm, three full fly strokes to coordinate "
          "timing without over-fatiguing.",
          "6 x (3+3+3)", Equipment.SWIM_FINS, Difficulty.INTERMEDIATE,
          "Single-arm timing matches full-stroke; two kicks per cycle.",
          ["fly"]),
    Drill("Single-Arm Butterfly", Category.UNDULATION, ["undulation", "kick"],
          "Fly with one arm, the other extended, to smooth the two-kick rhythm "
          "and keep the wave connected.",
          "8 x 50 m (alt)", Equipment.SWIM_FINS, Difficulty.INTERMEDIATE,
          "Kick on the hands-in and the hands-out; no flat spot.", ["fly"]),
    Drill("Fly Kick on Side", Category.KICK, ["kick", "undulation"],
          "Dolphin kick on the side in streamline to expose the wave and balance "
          "up- and down-beat propulsion.",
          "8 x 25 m", Equipment.SWIM_FINS, Difficulty.INTERMEDIATE,
          "Equal whip both directions; line stays long on the side.",
          ["fly", "free", "monofin"]),

    # ================= UNDERWATER / START / TURN (all) ====================
    Drill("Vertical Kicking (UDK)", Category.KICK, ["kick", "start"],
          "Vertical dolphin kicking with arms up, building the underwater-kick "
          "power and amplitude that wins starts and breakouts.",
          "6 x 30 s", Equipment.NONE, Difficulty.INTERMEDIATE,
          "Tight, fast kick from the hips; body stays vertical and high.",
          ["all"]),
    Drill("15m Underwater Dolphin", Category.UNDULATION, ["undulation", "start", "turn"],
          "Max underwater dolphin off the wall to the 15 m mark, holding wave "
          "amplitude past the flags every rep.",
          "8 x 15 m underwater", Equipment.NONE, Difficulty.ADVANCED,
          "Pass the 15 m mark before surfacing; wave does not decay.", ["all"]),
    Drill("Streamline Push for Distance", Category.STREAMLINE, ["streamline", "turn"],
          "Push off in streamline and glide as far as possible with no kick, "
          "marking and beating the distance to reward a low-drag line.",
          "10 x push", Equipment.NONE, Difficulty.BEGINNER,
          "Hands locked overhead, head hidden; glide is silent and long.",
          ["all"]),
    Drill("Dive Entry Through Hoop", Category.START, ["start"],
          "Dive aiming through a (real or imagined) narrow window to clean up the "
          "entry hole and carry speed into the breakout.",
          "10 x dive", Equipment.NONE, Difficulty.INTERMEDIATE,
          "Hands, head, hips and feet all pass through one point.", ["all"]),
    Drill("Freestyle Flip-Turn Fast Feet", Category.TURN, ["turn"],
          "Flip turns drilled for minimal wall contact and an instant, tight "
          "push-off into streamline.",
          "10 x turn", Equipment.NONE, Difficulty.INTERMEDIATE,
          "Somersault is compact; feet plant and leave the wall in a blink.",
          ["free", "back"]),
    Drill("5-In / 5-Out Turn Repeats", Category.TURN, ["turn", "undulation"],
          "Swim into the wall fast, turn, and accelerate out, timing the 5 m "
          "approach and 5 m breakout zone on every rep.",
          "8 x turn", Equipment.NONE, Difficulty.ADVANCED,
          "No glide-in deceleration; the breakout is faster than the swim.",
          ["all"]),

    # ================= RACE / PACING ======================================
    Drill("Tempo-Trainer Rate Ladder", Category.RACE, ["race"],
          "Swim repeats at descending tempo-trainer intervals to find and hold "
          "the stroke rate that maximises speed without losing distance.",
          "6 x 50 m at set tempos", Equipment.TEMPO_TRAINER, Difficulty.ADVANCED,
          "Speed rises as rate rises only while distance-per-stroke holds.",
          ["free", "back", "breast", "fly"]),
    Drill("Negative-Split Repeats", Category.RACE, ["race"],
          "Swim repeats where the second half is faster than the first, training "
          "controlled pacing and a strong finish.",
          "6 x 100 m negative split", Equipment.NONE, Difficulty.INTERMEDIATE,
          "Back half clearly quicker; no fade in the final metres.",
          ["free", "back", "breast", "fly"]),
    Drill("Race-Pace Broken Set", Category.RACE, ["race"],
          "Hit exact goal splits across broken race-distance repeats with short "
          "rest, then reduce rest as fitness improves.",
          "4 x (25 @ goal pace)", Equipment.TEMPO_TRAINER, Difficulty.ADVANCED,
          "Every split on target; stroke rate and length stay stable.",
          ["free", "back", "breast", "fly"]),

    # ================= FINSWIMMING (extra) ================================
    Drill("No-Fins Dolphin Sprint", Category.KICK, ["kick", "undulation"],
          "Short maximal dolphin-kick sprints with no fins to build raw power "
          "and balance that transfer straight to the monofin.",
          "8 x 15 m max", Equipment.NO_FINS, Difficulty.ADVANCED,
          "Fast, powerful wave; body holds line without the fin's help.",
          ["monofin", "fly"]),
    Drill("Apnea Underwater Monofin", Category.RACE, ["race", "undulation"],
          "Breath-controlled underwater monofin repeats to build the glide and "
          "wave endurance of apnea finswimming.",
          "8 x 50 m underwater, 30 s rest", Equipment.MONOFIN, Difficulty.ADVANCED,
          "Wave amplitude and speed hold for the full length on one breath.",
          ["monofin"]),
    Drill("Surface Monofin on Side", Category.STREAMLINE, ["streamline", "kick"],
          "Swim surface monofin on the side, one arm extended, to balance the "
          "line and reduce surface drag.",
          "6 x 25 m per side", Equipment.MONOFIN, Difficulty.INTERMEDIATE,
          "Body skims just under the surface; shoulders and hips stacked.",
          ["monofin"]),
    Drill("Bi-Fins Flutter Sprint", Category.KICK, ["kick"],
          "Maximal bi-fins flutter sprints to build leg speed, ankle snap and "
          "left/right symmetry.",
          "10 x 15 m", Equipment.BI_FINS, Difficulty.INTERMEDIATE,
          "Fast, equal fins; propulsion from a loose, whippy ankle.",
          ["bifins", "free"]),

    # =====================================================================
    # MODERN / EVIDENCE-INFORMED SET
    # Rationales draw on the peer-reviewed themes listed in REFERENCES above.
    # =====================================================================

    # ---- Underwater undulatory swimming (UUS): the fastest sub-phase ----
    Drill("Amplitude-Frequency Ladder (UUS)", Category.UNDULATION,
          ["undulation", "kick", "start"],
          "Repeat 15 m underwater dolphin holding fixed kick amplitude while "
          "stepping frequency up rung by rung, finding the personal "
          "amplitude×frequency combination that produces the most speed.",
          "6 x 15 m underwater, rising tempo", Equipment.MONOFIN, Difficulty.ADVANCED,
          "Speed peaks at a specific amplitude×frequency pairing, not at max of "
          "either alone.",
          ["monofin", "fly", "free", "back"],
          "Underwater speed is governed by an amplitude×frequency trade-off, not "
          "either variable maximised in isolation (Arellano; Connaboy 2009)."),
    Drill("Toe-Vortex Down-Kick Emphasis", Category.UNDULATION, ["undulation", "kick"],
          "Underwater dolphin cueing an equal, whippy down-beat so the feet shed "
          "a clean vortex, rather than a lazy up-beat-only kick.",
          "8 x 12 m underwater", Equipment.MONOFIN, Difficulty.ADVANCED,
          "Both beats accelerate the feet; a visible wake sheds off the toes.",
          ["monofin", "fly"],
          "Propulsion in UUS is linked to vortex shedding at the feet on a strong, "
          "symmetric kick (Arellano; UUS vortex-propulsion studies)."),
    Drill("15 m Breakout Speed Trap", Category.START, ["start", "undulation", "race"],
          "Time the underwater phase to a fixed mark and hold underwater speed "
          "just above race pace before the first breakout stroke.",
          "8 x dive to 15 m timed", Equipment.NONE, Difficulty.ADVANCED,
          "Surface only when underwater speed drops to swim speed — not before.",
          ["all"],
          "The 15 m underwater phase is one of the most decisive race sub-phases; "
          "surfacing too early forfeits free speed (Vilas-Boas; start/turn reviews)."),
    Drill("Prone-vs-Side UUS Contrast", Category.UNDULATION, ["undulation", "kick"],
          "Alternate underwater dolphin flat on the front and on the side to feel "
          "which body orientation preserves amplitude and reduces drag for you.",
          "6 x 15 m (alt orientations)", Equipment.MONOFIN, Difficulty.INTERMEDIATE,
          "The orientation you hold amplitude longest in is your fastest.",
          ["monofin", "fly", "back"],
          "Body orientation modulates undulatory drag and propulsion; individuals "
          "differ (Connaboy 2009 review of UUS hydrodynamics)."),

    # ---- Streamline / glide drag ----
    Drill("Glide-Decay Distance Test", Category.STREAMLINE, ["streamline", "turn"],
          "Push at a fixed effort and record the glide distance / time-to-stop as "
          "a drag score; retest to reward a lower-drag streamline.",
          "6 x push, log distance", Equipment.NONE, Difficulty.INTERMEDIATE,
          "Same push, longer glide = less drag; track the trend week to week.",
          ["all"],
          "Glide-decay distance is a validated field proxy for passive drag / "
          "gliding efficiency (Naemi & Sanders hydrokinematic index)."),
    Drill("Head-Position Drag Sweep", Category.STREAMLINE, ["streamline"],
          "Hold streamline glides cycling head slightly up / neutral / tucked to "
          "find the head position that keeps the hips highest and glide longest.",
          "6 x push per head cue", Equipment.NONE, Difficulty.BEGINNER,
          "Neutral, hidden head keeps the body one flat, high line.",
          ["all"],
          "Small head/trunk angle changes measurably alter body drag in CFD of the "
          "streamlined position (Marinho & Barbosa CFD studies)."),

    # ---- Ankle mobility / kick propulsion ----
    Drill("Plantar-Flexion Ankle Prep (Dry)", Category.KICK, ["kick"],
          "Dryland kneeling ankle stretch + banded plantar-flexion to extend the "
          "toe-point range that lets the foot/fin act as a propulsive surface.",
          "3 x 45 s per ankle", Equipment.NONE, Difficulty.BEGINNER,
          "Toes reach a long, straight line with the shin; no cramping.",
          ["all"],
          "Greater ankle plantar-flexion range is associated with more effective "
          "dolphin/flutter kick propulsion (ankle-ROM kick studies)."),
    Drill("Loose-Ankle Whip Kick", Category.KICK, ["kick"],
          "Fast dolphin kicking with a deliberately relaxed foot so the fin snaps "
          "at the end of each beat instead of a stiff, braced ankle.",
          "8 x 20 m", Equipment.MONOFIN, Difficulty.INTERMEDIATE,
          "The fin lags then snaps; the ankle stays loose, never rigid.",
          ["monofin", "fly", "bifins"],
          "A compliant ankle lets the fin behave as a flexible propulsor, raising "
          "kick effectiveness (Nicolas & Bideau monofin dynamics)."),

    # ---- Monofin-specific technique ----
    Drill("Surface-vs-Submerged Monofin Contrast", Category.RACE,
          ["race", "streamline", "undulation"],
          "Alternate 25 m surface and 25 m fully submerged monofin at matched "
          "effort to feel the extra wave drag at the surface and stay deeper.",
          "6 x (25 surface + 25 under)", Equipment.MONOFIN, Difficulty.ADVANCED,
          "Submerged laps feel faster for the same effort — stay off the surface.",
          ["monofin"],
          "Submerged monofin avoids surface wave drag and differs kinematically "
          "from surface swimming (Nicolas & Bideau, 2009)."),
    Drill("Hip-Amplitude Cap Drill", Category.UNDULATION, ["undulation", "kick"],
          "Swim monofin keeping shoulder/chest motion small and driving amplitude "
          "from the hips, capping over-large upper-body undulation that leaks energy.",
          "6 x 25 m", Equipment.MONOFIN, Difficulty.ADVANCED,
          "Hips are the amplitude engine; the chest barely moves.",
          ["monofin", "fly"],
          "Excessive undulation amplitude raises drag/energy cost; the hip-driven "
          "wave is more economical (undulatory economy research)."),

    # ---- Dryland / strength transfer ----
    Drill("Med-Ball Streamline Throw (Dry)", Category.START, ["start", "streamline"],
          "Explosive overhead med-ball throws in a streamline shape to build the "
          "rate of force development that projects the dive off the block.",
          "4 x 5 throws", Equipment.NONE, Difficulty.INTERMEDIATE,
          "Full triple-extension into a locked overhead line; fast, not heavy.",
          ["all"],
          "Dryland power / rate-of-force-development transfers to start and push-off "
          "performance (strength-transfer literature)."),
    Drill("Isometric Streamline Hold (Dry)", Category.STREAMLINE, ["streamline"],
          "Wall or floor isometric holds in a full overhead streamline to build the "
          "shoulder/thoracic mobility and postural endurance the shape demands.",
          "4 x 30 s", Equipment.NONE, Difficulty.BEGINNER,
          "Arms lock behind the ears with a flat lower back — no rib flare.",
          ["all"],
          "Streamline quality is limited by shoulder/thoracic mobility; targeted "
          "dryland improves the achievable line (dryland-for-swimming reviews)."),

    # ---- Race pacing / physiology ----
    Drill("Critical-Speed Threshold Set", Category.RACE, ["race"],
          "Sustained repeats around critical swim speed (the pace you can just "
          "hold) to lift the aerobic ceiling that underpins back-half pace.",
          "5 x 200 m at critical speed, 20 s rest", Equipment.NONE, Difficulty.ADVANCED,
          "Splits stay flat across all reps at a controlled, repeatable effort.",
          ["free", "back", "breast", "fly", "monofin"],
          "Critical speed marks the heavy/severe-intensity boundary and predicts "
          "sustainable race pace (di Prampero / critical-speed models)."),
    Drill("Even-to-Negative Pacing Rehearsal", Category.RACE, ["race"],
          "Swim the full race distance rehearsing a controlled first half and a "
          "faster second half, logging every split.",
          "3 x race distance, full rest", Equipment.TEMPO_TRAINER, Difficulty.ADVANCED,
          "Second half is as fast or faster than the first, with no mid-race fade.",
          ["free", "back", "breast", "fly", "monofin"],
          "Even-to-slightly-negative pacing is associated with better outcomes in "
          "middle-distance pool events (pacing-strategy research)."),
    Drill("Stroke-Rate / DPS Trade Map", Category.RACE, ["race"],
          "At fixed distance, swim reps stepping stroke rate up while tracking "
          "distance-per-stroke, mapping the rate where speed stops improving.",
          "6 x 50 m at rising rate", Equipment.TEMPO_TRAINER, Difficulty.INTERMEDIATE,
          "Speed climbs with rate only until distance-per-stroke starts to fall.",
          ["free", "back", "breast", "fly"],
          "Swim velocity is the product of stroke rate and stroke length; the "
          "optimum balances the two (stroke-parameter velocity models)."),

    # ---- Turns ----
    Drill("Turn Time-in-Wall Minimiser", Category.TURN, ["turn", "start"],
          "Film-and-time the foot-plant-to-toe-off contact, cutting wall-contact "
          "time while keeping push-off force high.",
          "10 x turn, contact timed", Equipment.NONE, Difficulty.ADVANCED,
          "Contact time drops rep to rep without losing push-off speed.",
          ["all"],
          "Shorter wall-contact with maintained impulse improves round-trip turn "
          "time — a key measurable in turn biomechanics (Vilas-Boas turn studies)."),
]


# ---------------------------------------------------------------------------
# Index / query helpers
# ---------------------------------------------------------------------------

DRILLS_BY_NAME: Dict[str, Drill] = {d.name: d for d in DRILLS}


def drills_for_dimension(dimension: str) -> List[Drill]:
    """All drills whose targets include the given score dimension."""
    return [d for d in DRILLS if dimension in d.targets]


def drills_by_category(category: Category) -> List[Drill]:
    return [d for d in DRILLS if d.category == category]


def _stroke_match(drill: Drill, stroke: Optional[str]) -> bool:
    if stroke is None:
        return True
    if "all" in drill.strokes:
        return True
    return stroke in drill.strokes


def filter_drills(
    dimension: Optional[str] = None,
    difficulty: Optional[Difficulty] = None,
    equipment: Optional[Equipment] = None,
    stroke: Optional[str] = None,
    category: Optional[Category] = None,
) -> List[Drill]:
    """Flexible filter used by the drill-plan generator (stroke-aware)."""
    out = DRILLS
    if dimension is not None:
        out = [d for d in out if dimension in d.targets]
    if difficulty is not None:
        out = [d for d in out if d.difficulty == difficulty]
    if equipment is not None:
        out = [d for d in out if d.equipment == equipment]
    if category is not None:
        out = [d for d in out if d.category == category]
    if stroke is not None:
        out = [d for d in out if _stroke_match(d, stroke)]
    return out


def catalogue_stats() -> Dict[str, int]:
    """Quick counts for diagnostics / the GUI 'about' panel."""
    by_dim: Dict[str, int] = {}
    for d in DRILLS:
        for t in d.targets:
            by_dim[t] = by_dim.get(t, 0) + 1
    return {"total": len(DRILLS), **by_dim}
