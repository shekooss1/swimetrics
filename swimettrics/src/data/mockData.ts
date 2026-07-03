import type {
  SwimmerProfile,
  StatCard,
  PerformancePoint,
  BestTimeEntry,
  SessionEntry,
  AnalysisMetric,
  PricingPlan,
  TeamMember,
  AnalysisReport,
} from "../types";

export const swimmerProfile: SwimmerProfile = {
  name: "Sherif El-Sayed",
  age: 21,
  strokeSpecialty: "Bi-Fins / Apnea Sprint",
  profileImage:
    "https://images.unsplash.com/photo-1600965962102-9d260a71890d?q=80&w=400&auto=format&fit=crop",
  club: "Nile Finswimming Club",
  location: "Cairo, Egypt",
};

export const statCards: StatCard[] = [
  { label: "Best Time", value: "15.80", unit: "s / 50m Apnea", delta: "-0.34s", deltaDirection: "up", icon: "timer" },
  { label: "Total Sessions", value: "128", unit: "this season", delta: "+12", deltaDirection: "up", icon: "activity" },
  { label: "Improvement", value: "6.4", unit: "% vs last block", delta: "+1.2%", deltaDirection: "up", icon: "trending-up" },
  { label: "Avg Stroke Rate", value: "54", unit: "strokes / min", delta: "-2", deltaDirection: "down", icon: "waves" },
];

export const performanceHistory: PerformancePoint[] = [
  { session: "Wk 1", time: 16.42, strokeRate: 58 },
  { session: "Wk 2", time: 16.31, strokeRate: 57 },
  { session: "Wk 3", time: 16.20, strokeRate: 57 },
  { session: "Wk 4", time: 16.05, strokeRate: 56 },
  { session: "Wk 5", time: 15.98, strokeRate: 55 },
  { session: "Wk 6", time: 15.91, strokeRate: 55 },
  { session: "Wk 7", time: 15.86, strokeRate: 54 },
  { session: "Wk 8", time: 15.80, strokeRate: 54 },
];

export const bestTimesHistory: BestTimeEntry[] = [
  { event: "50m Apnea", time: "15.80s", date: "Jun 21, 2026", pool: "Cairo National Pool" },
  { event: "50m Surface Fin", time: "17.10s", date: "May 30, 2026", pool: "6th October Aquatic Center" },
  { event: "50m Bi-Fins", time: "20.90s", date: "May 12, 2026", pool: "Cairo National Pool" },
  { event: "50m Apnea", time: "16.05s", date: "Apr 18, 2026", pool: "Alexandria Sports Club" },
  { event: "50m Surface Fin", time: "17.48s", date: "Mar 22, 2026", pool: "Cairo National Pool" },
];

export const recentSessions: SessionEntry[] = [
  { id: "s1", date: "Jul 1, 2026", focus: "Apnea Speed + Underwater Phase", duration: "1h 50m", distance: "2,600m", rating: 9 },
  { id: "s2", date: "Jun 29, 2026", focus: "Bi-Fin Technique Drills", duration: "2h 00m", distance: "3,100m", rating: 8 },
  { id: "s3", date: "Jun 27, 2026", focus: "Race Pace Repeats", duration: "1h 40m", distance: "2,200m", rating: 9 },
  { id: "s4", date: "Jun 25, 2026", focus: "Aerobic Base + Kick Set", duration: "2h 10m", distance: "3,400m", rating: 7 },
  { id: "s5", date: "Jun 23, 2026", focus: "Starts & Turns", duration: "1h 30m", distance: "1,800m", rating: 8 },
];

export const analysisMetrics: AnalysisMetric[] = [
  { label: "DPS", value: "2.14", unit: "m / stroke", icon: "ruler" },
  { label: "Time", value: "15.92", unit: "seconds", icon: "timer" },
  { label: "Distance", value: "50", unit: "meters", icon: "route" },
  { label: "Stroke Rate", value: "55", unit: "spm", icon: "waves" },
  { label: "Style Rating", value: "8.2", unit: "/ 10", icon: "star" },
];

export const strengths = [
  "Explosive start with minimal reaction delay",
  "Strong, consistent undulation amplitude through the core",
  "Efficient streamline position off the wall",
  "High propulsion during the downbeat kick phase",
];

export const weaknesses = [
  "Slight overextension of ankles during the upbeat phase",
  "Stroke rate drops in the final 15m of the sprint",
  "Head position rises too early before breathing",
  "Inconsistent kick amplitude between sets",
];

export const technicalDisadvantages = [
  "Energy leakage from excess lateral hip movement",
  "Suboptimal fin angle of attack reducing thrust efficiency",
  "Breathing timing disrupts undulation rhythm",
];

export const suggestedDrills = [
  "Catch-up Drill",
  "Finger Drag Drill",
  "Single Arm Freestyle",
  "Vertical Kicking (No Fins)",
  "Underwater Dolphin Kick Sets",
];

export const suggestedGymExercises = [
  "Pull-ups",
  "Lat Pulldown",
  "Rotator Cuff Exercises",
  "Medicine Ball Throws",
  "Core Anti-Rotation Press",
  "Box Jumps",
];

export const coachNotes =
  "Sherif's underwater phase continues to be his biggest weapon — keep the dryland core stability work consistent so the undulation stays powerful late in the race. Priority for the next block: tighten ankle mechanics on the upbeat and hold stroke rate through the final 15 meters. Great progress since the last review, on track for the championship taper.";

export const pricingPlans: PricingPlan[] = [
  {
    id: "original",
    title: "Original",
    price: "EGP 450",
    period: "/ month",
    tagline: "Get started with the essentials",
    description:
      "Basic swimming feedback and progress tracking for swimmers who want to keep an eye on their numbers.",
    features: [
      "Session logging & history",
      "Basic performance dashboard",
      "Monthly progress summary",
      "Community leaderboard access",
    ],
    cta: "Get Started",
  },
  {
    id: "special",
    title: "Special",
    price: "EGP 950",
    period: "/ month",
    tagline: "Most popular with competitive swimmers",
    description:
      "Detailed stroke analysis and personalized recommendations to sharpen technique between meets.",
    features: [
      "Everything in Original",
      "Detailed stroke analysis",
      "Personalized drill recommendations",
      "Bi-weekly coach check-ins",
      "Video upload (up to 4 / month)",
    ],
    highlighted: true,
    cta: "Choose Special",
  },
  {
    id: "swemetric",
    title: "Swemetric Analysis",
    price: "EGP 1,850",
    period: "/ month",
    tagline: "For athletes chasing the podium",
    description:
      "Advanced biomechanics analysis, performance metrics, customized reports, and premium athlete support.",
    features: [
      "Everything in Special",
      "Advanced biomechanics breakdown",
      "Custom performance reports",
      "Unlimited video analysis",
      "Direct access to lead coach",
      "Championship taper planning",
    ],
    cta: "Go Premium",
  },
];

export const teamMembers: TeamMember[] = [
  {
    name: "Sherif",
    role: "Founder & Lead Developer",
    bio: "Competitive finswimmer and full-stack developer building the tools he wishes he had on deck.",
    photo:
      "https://images.unsplash.com/photo-1547425260-76bcadfb4f2c?q=80&w=400&auto=format&fit=crop",
  },
  {
    name: "Hussien",
    role: "Co-Founder & Performance Analyst",
    bio: "Focuses on translating raw video footage into biomechanics insight swimmers can actually use.",
    photo:
      "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?q=80&w=400&auto=format&fit=crop",
  },
  {
    name: "Youssef",
    role: "Co-Founder & Product Design",
    bio: "Designs the experience end to end, keeping every dashboard clean and every metric meaningful.",
    photo:
      "https://images.unsplash.com/photo-1500685024032-25fed7a01598?q=80&w=400&auto=format&fit=crop",
  },
];

export const placeholderAnalysisVideo =
  "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4";

// Demo report shown before a real video is analyzed — mirrors the shape the
// backend returns from POST /api/analyze so the page looks complete on load.
export const demoAnalysisReport: AnalysisReport = {
  title: "Finswim technique report",
  overallScore: 65,
  overallStatus: "developing",
  side: "Right side (camera-facing)",
  topFix:
    "Very large undulation (~3.47 torso-lengths) — big amplitude can leak energy; aim for a tighter, faster wave.",
  dimensions: [
    {
      name: "Streamline",
      score: 69,
      status: "watch",
      detail: "arm line 162deg (target >=170); body tilt 13deg off flat (target <=8)",
    },
    {
      name: "Kick",
      score: 82,
      status: "good",
      detail: "peak knee bend 137deg (cycling if <120, stiff if >175); kick rate ~49/min",
    },
    {
      name: "Undulation",
      score: 30,
      status: "needs work",
      detail: "fin amplitude ~3.47 torso-len (proxy; target ~0.25-0.55)",
      lowConfidence: true,
    },
  ],
  faults: [
    "Very large undulation (~3.47 torso-lengths) — big amplitude can leak energy; aim for a tighter, faster wave.",
    "Arms not fully locked overhead (elbow ~162deg, want >=170deg) — bent arms widen the front profile and add drag.",
    "Body riding ~13deg off horizontal — swimming slightly up/down-hill costs streamline.",
  ],
  strengths: ["Kick is solid (82/100)."],
  symmetry: [
    {
      label: "Knee",
      detail:
        "L/R knee differ by ~30deg (L 127deg vs R 157deg) — possible asymmetry; confirm from a head-on or below-water angle.",
    },
  ],
  drills: [
    {
      name: "Hip-Initiated Body Wave",
      category: "undulation",
      description: "The wave is born at the hips; shoulders stay relatively quiet.",
      prescription: "6 x 15 m slow, monofin, intermediate",
    },
    {
      name: "Chest-Press Dolphin",
      category: "undulation",
      description: "Press-then-release rhythm flows smoothly into the kick.",
      prescription: "6 x 20 m, fins-optional, intermediate",
    },
    {
      name: "Streamline Glide Holds",
      category: "streamline",
      description: "Hands stacked and locked, head neutral, no gap between arms and ears.",
      prescription: "8 x 1 push-off, no-fins, beginner",
    },
    {
      name: "Wall Streamline Posture",
      category: "streamline",
      description: "Lower back stays flat against the wall, ribs down.",
      prescription: "3 x 30 s, none, beginner",
    },
  ],
  confidenceNote:
    "Demo report — upload a clip to run your own analysis. First-pass read from the trained model, camera-facing side only; treat the numbers as directional, not lab-grade.",
};
