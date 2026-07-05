export interface SwimmerProfile {
  name: string;
  age: number;
  strokeSpecialty: string;
  profileImage: string;
  club: string;
  location: string;
}

export interface StatCard {
  label: string;
  value: string;
  unit?: string;
  delta?: string;
  deltaDirection?: "up" | "down";
  icon: string;
}

export interface PerformancePoint {
  session: string;
  time: number;
  strokeRate: number;
}

export interface BestTimeEntry {
  event: string;
  time: string;
  date: string;
  pool: string;
}

export interface SessionEntry {
  id: string;
  date: string;
  focus: string;
  duration: string;
  distance: string;
  rating: number;
}

export interface AnalysisMetric {
  label: string;
  value: string;
  unit: string;
  icon: string;
}

export interface PricingPlan {
  id: string;
  title: string;
  price: string;
  period: string;
  tagline: string;
  description: string;
  features: string[];
  highlighted?: boolean;
  cta: string;
}

export interface TeamMember {
  name: string;
  role: string;
  bio: string;
  photo: string;
}

// --- Video analysis report (mirrors backend/schemas.py AnalysisReport) ------

export type AnalysisStatus = "good" | "developing" | "watch" | "needs work";

export interface AnalysisDimension {
  name: string;
  score: number | null;
  status: AnalysisStatus;
  detail: string;
  lowConfidence?: boolean;
}

export interface AnalysisSymmetryNote {
  label: string;
  detail: string;
}

export interface AnalysisDrill {
  name: string;
  category: string;
  description: string;
  prescription: string;
  evidence?: string | null;
}

export interface CoachingNote {
  text: string;
  source: string;
}

export interface PoseFrame {
  t: number;
  points: number[][]; // each [x, y, visibility], x/y normalised 0..1
}

export interface PoseOverlay {
  fps: number;
  width: number;
  height: number;
  keypointNames: string[];
  skeleton: number[][]; // [i, j] edges between keypoint indices
  frames: PoseFrame[];
  demo?: boolean;
}

export interface AnalysisReport {
  title: string;
  overallScore: number | null;
  overallStatus: AnalysisStatus;
  side: string;
  topFix: string | null;
  dimensions: AnalysisDimension[];
  faults: string[];
  strengths: string[];
  symmetry: AnalysisSymmetryNote[];
  drills: AnalysisDrill[];
  confidenceNote?: string | null;
  coachingNote?: CoachingNote | null;
  pose?: PoseOverlay | null;
}
