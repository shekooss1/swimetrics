import { CheckCircle2, AlertTriangle, Dumbbell, Waves, Sparkles, ScanLine } from "lucide-react";
import Card from "./Card";
import type { AnalysisReport, AnalysisStatus, AnalysisDrill } from "../types";

// Shared status → colour map, used by the report and any status pill/bar.
export const statusStyles: Record<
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

export function StatusPill({ status }: { status: AnalysisStatus }) {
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

// The full analysis report layout — reused by the standalone analyzer, the
// admin swimmer-detail view, and the swimmer's own profile.
export default function ReportView({ report }: { report: AnalysisReport }) {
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
