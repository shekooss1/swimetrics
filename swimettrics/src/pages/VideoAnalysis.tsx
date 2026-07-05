import { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  AlertTriangle,
  Dumbbell,
  Waves,
  Mail,
  UploadCloud,
  Loader2,
  Film,
  Sparkles,
  Send,
  ScanLine,
} from "lucide-react";
import Card from "../components/Card";
import Button from "../components/Button";
import Skeleton from "../components/Skeleton";
import PoseOverlay from "../components/PoseOverlay";
import { demoAnalysisReport } from "../data/mockData";
import type { AnalysisReport, AnalysisStatus, AnalysisDrill } from "../types";

// Same-origin: the FastAPI server serves both the UI and the API. In dev the
// Vite proxy (vite.config.ts) forwards /api to the backend.
const API_BASE = "";

const statusStyles: Record<
  AnalysisStatus,
  { pill: string; bar: string; text: string; label: string }
> = {
  good: {
    pill: "bg-emerald-50 text-emerald-700 border-emerald-200",
    bar: "bg-emerald-500",
    text: "text-emerald-600",
    label: "Good",
  },
  developing: {
    pill: "bg-[var(--color-pool-100)] text-[var(--color-blue-700)] border-[var(--color-pool-200)]",
    bar: "bg-[var(--color-blue-500)]",
    text: "text-[var(--color-blue-600)]",
    label: "Developing",
  },
  watch: {
    pill: "bg-amber-50 text-amber-700 border-amber-200",
    bar: "bg-amber-500",
    text: "text-amber-600",
    label: "Watch",
  },
  "needs work": {
    pill: "bg-rose-50 text-rose-700 border-rose-200",
    bar: "bg-rose-500",
    text: "text-rose-600",
    label: "Needs work",
  },
};

function StatusPill({ status }: { status: AnalysisStatus }) {
  const s = statusStyles[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full border ${s.pill}`}
    >
      <span className="w-1.5 h-1.5 rounded-full bg-current" />
      {s.label}
    </span>
  );
}

function groupByCategory(drills: AnalysisDrill[]): [string, AnalysisDrill[]][] {
  const map = new Map<string, AnalysisDrill[]>();
  for (const d of drills) {
    const list = map.get(d.category) ?? [];
    list.push(d);
    map.set(d.category, list);
  }
  return Array.from(map.entries());
}

export default function VideoAnalysis() {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [report, setReport] = useState<AnalysisReport | null>(null);
  const [status, setStatus] = useState<"idle" | "loading" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  const [email, setEmail] = useState("");
  const [emailState, setEmailState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [emailMessage, setEmailMessage] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  // Revoke the object URL when it changes or the component unmounts.
  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const isDemo = report === null;
  const activeReport = report ?? demoAnalysisReport;

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const selected = e.target.files?.[0] ?? null;
    setError(null);
    setEmailState("idle");
    setEmailMessage(null);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    if (selected) {
      setFile(selected);
      setPreviewUrl(URL.createObjectURL(selected));
    } else {
      setFile(null);
      setPreviewUrl(null);
    }
  }

  async function handleAnalyze() {
    if (!file) return;
    setStatus("loading");
    setError(null);
    try {
      const form = new FormData();
      form.append("video", file);
      const res = await fetch(`${API_BASE}/api/analyze`, { method: "POST", body: form });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail ?? `Analysis failed (HTTP ${res.status}).`);
      }
      const data: AnalysisReport = await res.json();
      setReport(data);
      setStatus("idle");
    } catch (err) {
      const message =
        err instanceof TypeError
          ? "Couldn't reach the analysis server. Is the app running?"
          : err instanceof Error
            ? err.message
            : "Something went wrong.";
      setError(message);
      setStatus("error");
    }
  }

  async function handleSendEmail() {
    if (!email.trim()) return;
    setEmailState("sending");
    setEmailMessage(null);
    try {
      const res = await fetch(`${API_BASE}/api/analyze/email`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), report: activeReport }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail ?? `Failed to send (HTTP ${res.status}).`);
      }
      setEmailState("sent");
      setEmailMessage(`Report sent to ${email.trim()}.`);
    } catch (err) {
      const message =
        err instanceof TypeError
          ? "Couldn't reach the server. Is the backend running?"
          : err instanceof Error
            ? err.message
            : "Failed to send email.";
      setEmailState("error");
      setEmailMessage(message);
    }
  }

  const loading = status === "loading";

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      {/* Header */}
      <div className="mb-8">
        <p className="font-mono-num text-xs tracking-[0.18em] uppercase text-[var(--color-cyan-600)] mb-1">
          Video Analysis
        </p>
        <h1 className="font-display text-2xl sm:text-3xl font-semibold text-[var(--color-ink)]">
          Technique Breakdown
        </h1>
        <p className="text-sm text-[var(--color-ink-soft)] mt-1">
          Upload a side-on finswim clip and get an instant, AI-scored technique report.
        </p>
      </div>

      {/* Upload + preview */}
      <Card className="p-6 mb-8">
        <div className="grid lg:grid-cols-2 gap-6 items-stretch">
          {/* Uploader */}
          <div className="flex flex-col">
            <label
              htmlFor="video-upload"
              className="group flex-1 flex flex-col items-center justify-center text-center rounded-xl border-2 border-dashed border-[var(--color-line)] hover:border-[var(--color-cyan-400)] hover:bg-[var(--color-pool-50)] transition-colors cursor-pointer p-8 min-h-[220px]"
            >
              <div className="w-12 h-12 rounded-xl bg-[var(--color-pool-50)] flex items-center justify-center text-[var(--color-blue-600)] mb-3 group-hover:scale-105 transition-transform">
                <UploadCloud className="w-6 h-6" />
              </div>
              <p className="font-display font-semibold text-[var(--color-ink)]">
                {file ? "Choose a different clip" : "Upload a video"}
              </p>
              <p className="text-xs text-[var(--color-mist)] mt-1">MP4 or MOV · side-on view works best</p>
              {file && (
                <p className="mt-3 inline-flex items-center gap-1.5 text-xs font-medium text-[var(--color-ink-soft)] bg-[var(--color-surface-alt)] border border-[var(--color-line)] px-2.5 py-1 rounded-lg">
                  <Film className="w-3.5 h-3.5" />
                  {file.name}
                </p>
              )}
            </label>
            <input
              id="video-upload"
              ref={fileInputRef}
              type="file"
              accept="video/mp4,video/quicktime,.mp4,.mov"
              onChange={handleFileChange}
              className="hidden"
            />
            <div className="mt-4 flex items-center gap-3">
              <Button onClick={handleAnalyze} disabled={!file || loading} className="flex-1">
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Analyzing…
                  </>
                ) : (
                  <>
                    <ScanLine className="w-4 h-4" />
                    Analyze
                  </>
                )}
              </Button>
            </div>
            {error && (
              <p className="mt-3 flex items-start gap-2 text-sm text-rose-600 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
                <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
                {error}
              </p>
            )}
          </div>

          {/* Preview + pose overlay */}
          <div className="rounded-xl overflow-hidden bg-black min-h-[220px] flex flex-col items-center justify-center">
            {previewUrl ? (
              <>
                <div className="relative w-full">
                  <video
                    ref={videoRef}
                    src={previewUrl}
                    controls
                    className="block w-full max-h-[360px] object-contain"
                  />
                  {activeReport.pose && (
                    <PoseOverlay videoRef={videoRef} pose={activeReport.pose} />
                  )}
                  {activeReport.pose && (
                    <span className="absolute top-2 left-2 inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide px-2 py-1 rounded-md bg-black/60 text-cyan-300 border border-cyan-400/40">
                      <ScanLine className="w-3 h-3" />
                      {activeReport.pose.demo ? "Demo skeleton" : "Pose tracking"}
                    </span>
                  )}
                </div>
                {activeReport.pose?.demo && (
                  <p className="w-full text-[11px] text-[var(--color-mist)] bg-black/40 px-3 py-1.5 text-center">
                    Illustrative motion — not tracking your swimmer. Add a trained
                    model (best.pt) for real keypoints.
                  </p>
                )}
              </>
            ) : (
              <div className="text-center text-[var(--color-mist)] p-8">
                <Waves className="w-8 h-8 mx-auto mb-2 opacity-60" />
                <p className="text-sm">Your video preview will appear here</p>
              </div>
            )}
          </div>
        </div>
      </Card>

      {/* Demo / live banner */}
      <div className="mb-6 flex items-center gap-2 text-sm">
        <span
          className={`inline-flex items-center gap-1.5 font-medium px-3 py-1 rounded-full border ${
            isDemo
              ? "bg-[var(--color-surface-alt)] text-[var(--color-ink-soft)] border-[var(--color-line)]"
              : "bg-emerald-50 text-emerald-700 border-emerald-200"
          }`}
        >
          <Sparkles className="w-3.5 h-3.5" />
          {isDemo ? "Sample report" : "Your analysis"}
        </span>
        <span className="text-[var(--color-mist)]">
          {isDemo ? "Upload and analyze a clip to replace this with your own results." : activeReport.side}
        </span>
      </div>

      {loading ? (
        <ReportSkeleton />
      ) : (
        <ReportView report={activeReport} />
      )}

      {/* Email report */}
      <Card className="p-6 mt-6">
        <div className="flex items-center gap-2 mb-3">
          <Mail className="w-5 h-5 text-[var(--color-blue-600)]" />
          <p className="font-display font-semibold text-[var(--color-ink)]">Email me this report</p>
        </div>
        <p className="text-sm text-[var(--color-ink-soft)] mb-4">
          Send a formatted copy of {isDemo ? "this sample" : "your"} technique report to your inbox.
        </p>
        <div className="flex flex-col sm:flex-row gap-3 max-w-xl">
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="flex-1 rounded-xl border border-[var(--color-line)] bg-white px-4 py-2.5 text-sm text-[var(--color-ink)] placeholder:text-[var(--color-mist)] focus:outline-none focus:ring-2 focus:ring-[var(--color-cyan-400)] focus:border-transparent"
          />
          <Button
            onClick={handleSendEmail}
            disabled={!email.trim() || emailState === "sending"}
            variant="outline"
          >
            {emailState === "sending" ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Sending…
              </>
            ) : (
              <>
                <Send className="w-4 h-4" />
                Send report
              </>
            )}
          </Button>
        </div>
        {emailMessage && (
          <p
            className={`mt-3 flex items-center gap-2 text-sm ${
              emailState === "sent" ? "text-emerald-600" : "text-rose-600"
            }`}
          >
            {emailState === "sent" ? (
              <CheckCircle2 className="w-4 h-4" />
            ) : (
              <AlertTriangle className="w-4 h-4" />
            )}
            {emailMessage}
          </p>
        )}
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Report rendering
// ---------------------------------------------------------------------------

function ReportView({ report }: { report: AnalysisReport }) {
  const overall = statusStyles[report.overallStatus];
  return (
    <div className="space-y-6 animate-fade-up">
      {/* Overall + top fix */}
      <div className="grid lg:grid-cols-3 gap-6">
        <Card className="p-6 flex flex-col items-center justify-center text-center">
          <p className="font-mono-num text-xs tracking-[0.18em] uppercase text-[var(--color-mist)] mb-2">
            Overall
          </p>
          <p className={`font-mono-num font-semibold text-5xl leading-none ${overall.text}`}>
            {report.overallScore ?? "—"}
            <span className="text-xl text-[var(--color-mist)]">/100</span>
          </p>
          <div className="mt-3">
            <StatusPill status={report.overallStatus} />
          </div>
          <p className="text-xs text-[var(--color-mist)] mt-3">{report.side}</p>
        </Card>

        <Card className="p-6 lg:col-span-2">
          <div className="flex items-center gap-2 mb-3">
            <Sparkles className="w-5 h-5 text-[var(--color-cyan-600)]" />
            <p className="font-display font-semibold text-[var(--color-ink)]">Top priority fix</p>
          </div>
          <p className="text-sm text-[var(--color-ink-soft)] leading-relaxed">
            {report.topFix ?? "No major faults flagged — keep reinforcing the current shape."}
          </p>
          {report.confidenceNote && (
            <p className="text-xs text-[var(--color-mist)] mt-4 pt-4 border-t border-[var(--color-line)] leading-relaxed">
              {report.confidenceNote}
            </p>
          )}
        </Card>
      </div>

      {/* Dimensions */}
      <div>
        <p className="font-display font-semibold text-[var(--color-ink)] mb-3">Scores by dimension</p>
        <div className="grid md:grid-cols-3 gap-4">
          {report.dimensions.map((d) => {
            const s = statusStyles[d.status];
            return (
              <Card key={d.name} hover className="p-5">
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <p className="font-display font-semibold text-[var(--color-ink)]">{d.name}</p>
                    {d.lowConfidence && (
                      <span className="text-[10px] font-medium uppercase tracking-wide text-[var(--color-mist)] bg-[var(--color-surface-alt)] border border-[var(--color-line)] px-1.5 py-0.5 rounded">
                        proxy
                      </span>
                    )}
                  </div>
                  <span className={`font-mono-num font-semibold text-lg ${s.text}`}>
                    {d.score ?? "n/a"}
                    {d.score !== null && <span className="text-xs text-[var(--color-mist)]">/100</span>}
                  </span>
                </div>
                <div className="h-2 rounded-full bg-[var(--color-surface-alt)] overflow-hidden mb-3">
                  <div
                    className={`h-full rounded-full ${s.bar} transition-all duration-500`}
                    style={{ width: `${d.score ?? 0}%` }}
                  />
                </div>
                <div className="mb-2">
                  <StatusPill status={d.status} />
                </div>
                <p className="text-xs text-[var(--color-ink-soft)] leading-relaxed">{d.detail}</p>
              </Card>
            );
          })}
        </div>
      </div>

      {/* Faults + Strengths */}
      <div className="grid lg:grid-cols-2 gap-6">
        <Card className="p-6">
          <div className="flex items-center gap-2 mb-4">
            <AlertTriangle className="w-5 h-5 text-amber-500" />
            <p className="font-display font-semibold text-[var(--color-ink)]">Faults</p>
            <span className="text-xs text-[var(--color-mist)]">worst first</span>
          </div>
          {report.faults.length ? (
            <ol className="space-y-3">
              {report.faults.map((f, i) => (
                <li key={i} className="flex gap-3 text-sm text-[var(--color-ink-soft)]">
                  <span className="font-mono-num text-xs font-semibold text-amber-600 bg-amber-50 border border-amber-200 rounded-md w-5 h-5 flex items-center justify-center shrink-0 mt-0.5">
                    {i + 1}
                  </span>
                  <span className="leading-relaxed">{f}</span>
                </li>
              ))}
            </ol>
          ) : (
            <p className="text-sm text-[var(--color-mist)]">No faults flagged on this clip.</p>
          )}
        </Card>

        <Card className="p-6">
          <div className="flex items-center gap-2 mb-4">
            <CheckCircle2 className="w-5 h-5 text-emerald-500" />
            <p className="font-display font-semibold text-[var(--color-ink)]">Strengths</p>
          </div>
          {report.strengths.length ? (
            <ul className="space-y-2.5">
              {report.strengths.map((s, i) => (
                <li key={i} className="text-sm text-[var(--color-ink-soft)] flex gap-2">
                  <CheckCircle2 className="w-4 h-4 text-emerald-500 mt-0.5 shrink-0" />
                  <span className="leading-relaxed">{s}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-[var(--color-mist)]">Keep working — strengths will show here.</p>
          )}
        </Card>
      </div>

      {/* Symmetry */}
      <Card className="p-6">
        <div className="flex items-center gap-2 mb-4">
          <ScanLine className="w-5 h-5 text-[var(--color-blue-600)]" />
          <p className="font-display font-semibold text-[var(--color-ink)]">Symmetry</p>
        </div>
        <ul className="space-y-3">
          {report.symmetry.map((s, i) => (
            <li key={i} className="text-sm text-[var(--color-ink-soft)] flex gap-3">
              <span className="text-xs font-semibold text-[var(--color-blue-600)] bg-[var(--color-pool-50)] border border-[var(--color-pool-200)] rounded-md px-2 py-0.5 h-fit shrink-0">
                {s.label}
              </span>
              <span className="leading-relaxed">{s.detail}</span>
            </li>
          ))}
        </ul>
      </Card>

      {/* Drills grouped by category */}
      <Card className="p-6">
        <div className="flex items-center gap-2 mb-5">
          <Dumbbell className="w-5 h-5 text-[var(--color-cyan-600)]" />
          <p className="font-display font-semibold text-[var(--color-ink)]">Prescribed drills</p>
        </div>
        {report.drills.length ? (
          <div className="space-y-6">
            {groupByCategory(report.drills).map(([category, drills]) => (
              <div key={category}>
                <p className="font-mono-num text-xs tracking-[0.14em] uppercase text-[var(--color-cyan-600)] mb-3">
                  {category}
                </p>
                <div className="grid md:grid-cols-2 gap-4">
                  {drills.map((d) => (
                    <div
                      key={d.name}
                      className="rounded-xl border border-[var(--color-line)] bg-[var(--color-surface-alt)] p-4"
                    >
                      <div className="flex items-start gap-2 mb-1.5">
                        <Waves className="w-4 h-4 text-[var(--color-blue-600)] mt-0.5 shrink-0" />
                        <p className="font-display font-semibold text-sm text-[var(--color-ink)]">{d.name}</p>
                      </div>
                      <p className="text-xs text-[var(--color-ink-soft)] leading-relaxed mb-3">
                        {d.description}
                      </p>
                      <p className="font-mono-num text-[11px] text-[var(--color-blue-700)] bg-[var(--color-pool-50)] border border-[var(--color-pool-200)] rounded-lg px-2.5 py-1.5 inline-block">
                        {d.prescription}
                      </p>
                      {d.evidence && (
                        <p className="mt-2.5 flex gap-1.5 text-[11px] text-[var(--color-mist)] leading-relaxed">
                          <Sparkles className="w-3 h-3 mt-0.5 shrink-0 text-[var(--color-cyan-600)]" />
                          <span>
                            <span className="font-semibold text-[var(--color-ink-soft)]">Why: </span>
                            {d.evidence}
                          </span>
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-sm text-[var(--color-mist)]">No drills prescribed — technique is on track.</p>
        )}
      </Card>
    </div>
  );
}

function ReportSkeleton() {
  return (
    <div className="space-y-6">
      <div className="grid lg:grid-cols-3 gap-6">
        <Skeleton className="h-44" />
        <Skeleton className="h-44 lg:col-span-2" />
      </div>
      <div className="grid md:grid-cols-3 gap-4">
        <Skeleton className="h-40" />
        <Skeleton className="h-40" />
        <Skeleton className="h-40" />
      </div>
      <div className="grid lg:grid-cols-2 gap-6">
        <Skeleton className="h-52" />
        <Skeleton className="h-52" />
      </div>
      <Skeleton className="h-40" />
    </div>
  );
}
