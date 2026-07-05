import { useEffect, useState, type FormEvent } from "react";
import {
  ShieldCheck,
  Loader2,
  Check,
  Users,
  ArrowLeft,
  ScanLine,
  Film,
  Clock,
  CheckCircle2,
} from "lucide-react";
import Card from "../components/Card";
import Button from "../components/Button";
import Skeleton from "../components/Skeleton";
import TrackingOverlay, { type TrackData } from "../components/TrackingOverlay";
import ReportView from "../components/ReportView";
import { apiFetch, ApiError, getToken } from "../lib/api";
import { useAuth, type User } from "../auth/AuthContext";
import type { AnalysisReport } from "../types";

interface SwimmerDetail extends User {
  report: AnalysisReport | null;
  track: TrackData | null;
}

function fmtDate(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return isNaN(d.getTime()) ? "—" : d.toLocaleDateString();
}

function videoUrl(userId?: number): string {
  return userId ? `/api/media/video/${userId}?token=${getToken() ?? ""}` : "";
}

export default function Admin() {
  const { user: me, setUser } = useAuth();
  const [users, setUsers] = useState<User[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);

  async function loadUsers() {
    setError(null);
    try {
      setUsers(await apiFetch<User[]>("/admin/users"));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't load users.");
    }
  }

  useEffect(() => {
    loadUsers();
  }, []);

  function handleUpdated(updated: SwimmerDetail) {
    setUsers((prev) => (prev ? prev.map((u) => (u.id === updated.id ? { ...u, ...updated } : u)) : prev));
    if (me && updated.id === me.id) setUser({ ...me, ...updated });
  }

  if (selectedId != null) {
    return (
      <AdminSwimmerDetail
        userId={selectedId}
        onBack={() => setSelectedId(null)}
        onUpdated={handleUpdated}
      />
    );
  }

  const swimmers = users?.filter((u) => u.role === "swimmer") ?? null;

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="mb-8 flex items-center gap-2">
        <ShieldCheck className="w-6 h-6 text-amber-500" />
        <div>
          <p className="font-mono-num text-xs tracking-[0.18em] uppercase text-[var(--color-cyan-600)]">Admin</p>
          <h1 className="font-display text-2xl sm:text-3xl font-semibold text-[var(--color-ink)]">
            Swimmer Accounts
          </h1>
        </div>
      </div>

      {error && (
        <div className="mb-6 text-sm text-rose-700 bg-rose-50 border border-rose-200 rounded-xl px-4 py-3">
          {error}
        </div>
      )}

      <Card className="overflow-hidden">
        <div className="p-5 pb-3 flex items-center gap-2 border-b border-[var(--color-line)]">
          <Users className="w-4 h-4 text-[var(--color-blue-600)]" />
          <p className="font-display font-semibold text-[var(--color-ink)]">
            Registered swimmers {swimmers ? `(${swimmers.length})` : ""}
          </p>
        </div>
        {!swimmers ? (
          <div className="p-5 space-y-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-12 rounded-xl" />
            ))}
          </div>
        ) : swimmers.length === 0 ? (
          <p className="p-6 text-sm text-[var(--color-mist)]">No swimmer accounts yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-[var(--color-mist)] border-b border-[var(--color-line)]">
                  <th className="font-medium px-5 py-3">Name</th>
                  <th className="font-medium px-5 py-3">Email</th>
                  <th className="font-medium px-5 py-3">Signed up</th>
                  <th className="font-medium px-5 py-3">Data / Video</th>
                  <th className="font-medium px-5 py-3"></th>
                </tr>
              </thead>
              <tbody>
                {swimmers.map((u) => (
                  <tr
                    key={u.id}
                    className="border-b border-[var(--color-line)] last:border-0 hover:bg-[var(--color-surface-alt)] transition-colors"
                  >
                    <td className="px-5 py-3 text-[var(--color-ink)] font-medium">{u.name}</td>
                    <td className="px-5 py-3 text-[var(--color-ink-soft)]">{u.email}</td>
                    <td className="px-5 py-3 text-[var(--color-ink-soft)] whitespace-nowrap">{fmtDate(u.signupDate)}</td>
                    <td className="px-5 py-3">
                      <StatusBadge status={u.analysisStatus} />
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Button variant="ghost" size="sm" onClick={() => setSelectedId(u.id ?? null)}>
                        Open
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

function StatusBadge({ status }: { status?: string }) {
  const analyzed = status === "analyzed";
  return (
    <span
      className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full ${
        analyzed ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
      }`}
    >
      {analyzed ? <CheckCircle2 className="w-3 h-3" /> : <Clock className="w-3 h-3" />}
      {analyzed ? "Analyzed" : "Pending"}
    </span>
  );
}

// --- swimmer detail (admin) -------------------------------------------------

function AdminSwimmerDetail({
  userId,
  onBack,
  onUpdated,
}: {
  userId: number;
  onBack: () => void;
  onUpdated: (u: SwimmerDetail) => void;
}) {
  const [detail, setDetail] = useState<SwimmerDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analyzeMsg, setAnalyzeMsg] = useState<string | null>(null);

  async function load() {
    try {
      setDetail(await apiFetch<SwimmerDetail>(`/admin/users/${userId}`));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't load this swimmer.");
    }
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId]);

  async function runAnalyzer() {
    setAnalyzing(true);
    setAnalyzeMsg(null);
    try {
      const updated = await apiFetch<SwimmerDetail>(`/admin/users/${userId}/analyze`, { method: "POST" });
      setDetail(updated);
      onUpdated(updated);
      setAnalyzeMsg("Analysis complete and saved to this swimmer.");
    } catch (err) {
      setAnalyzeMsg(err instanceof ApiError ? err.message : "Analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  }

  if (error) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-10">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft className="w-4 h-4" /> Back
        </Button>
        <p className="mt-4 text-sm text-rose-600">{error}</p>
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="max-w-5xl mx-auto px-4 py-10 space-y-4">
        <Skeleton className="h-8 w-40 rounded-lg" />
        <Skeleton className="h-40 rounded-2xl" />
        <Skeleton className="h-72 rounded-2xl" />
      </div>
    );
  }

  const analyzed = detail.analysisStatus === "analyzed";

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <Button variant="ghost" size="sm" onClick={onBack} className="mb-4">
        <ArrowLeft className="w-4 h-4" /> All swimmers
      </Button>

      <div className="flex items-center gap-3 mb-6">
        <div className="w-12 h-12 rounded-xl flex items-center justify-center bg-gradient-to-br from-[var(--color-cyan-400)] to-[var(--color-blue-600)] text-white font-display font-semibold">
          {detail.name.split(" ").slice(0, 2).map((p) => p[0]?.toUpperCase()).join("")}
        </div>
        <div>
          <h1 className="font-display text-2xl font-semibold text-[var(--color-ink)]">{detail.name}</h1>
          <p className="text-sm text-[var(--color-ink-soft)]">
            {detail.email} · signed up {fmtDate(detail.signupDate)} · <StatusBadge status={detail.analysisStatus} />
          </p>
        </div>
      </div>

      {/* Editable profile (profile fields only) */}
      <AdminProfileForm
        detail={detail}
        onSaved={(u) => {
          setDetail(u);
          onUpdated(u);
        }}
      />

      {/* Video + Analyzer (admin-only) */}
      <div className="mt-8">
        <div className="flex items-center gap-2 mb-3">
          <Film className="w-5 h-5 text-[var(--color-blue-600)]" />
          <p className="font-display font-semibold text-[var(--color-ink)]">Video & analysis</p>
        </div>
        {detail.hasVideo ? (
          <Card className="p-4">
            <TrackingOverlay
              key={detail.analysisStatus}
              videoSrc={videoUrl(detail.id)}
              trackData={detail.track ?? null}
              emptyHint="Run the Video Analyzer to generate the body-point overlay."
            />
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button onClick={runAnalyzer} disabled={analyzing}>
                {analyzing ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" /> Analyzing…
                  </>
                ) : (
                  <>
                    <ScanLine className="w-4 h-4" /> {analyzed ? "Re-run Video Analyzer" : "Run Video Analyzer"}
                  </>
                )}
              </Button>
              {analyzeMsg && <span className="text-xs text-[var(--color-ink-soft)]">{analyzeMsg}</span>}
            </div>
          </Card>
        ) : (
          <Card className="p-8 text-center text-[var(--color-mist)]">This swimmer has no uploaded video.</Card>
        )}
      </div>

      {/* Saved analysis report */}
      {analyzed && detail.report && (
        <div className="mt-8">
          <ReportView report={detail.report} />
        </div>
      )}
    </div>
  );
}

function AdminProfileForm({
  detail,
  onSaved,
}: {
  detail: SwimmerDetail;
  onSaved: (u: SwimmerDetail) => void;
}) {
  const [name, setName] = useState(detail.name);
  const [age, setAge] = useState(detail.age != null ? String(detail.age) : "");
  const [strokeSpecialty, setStrokeSpecialty] = useState(detail.strokeSpecialty ?? "");
  const [club, setClub] = useState(detail.club ?? "");
  const [location, setLocation] = useState(detail.location ?? "");
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setMsg(null);
    try {
      const updated = await apiFetch<SwimmerDetail>(`/admin/users/${detail.id}`, {
        method: "PUT",
        body: JSON.stringify({
          name: name.trim() || detail.name,
          age: age.trim() === "" ? null : Number(age),
          strokeSpecialty: strokeSpecialty.trim() || null,
          club: club.trim() || null,
          location: location.trim() || null,
        }),
      });
      onSaved(updated);
      setMsg("Saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't save changes.");
    } finally {
      setSaving(false);
    }
  }

  const inputCls =
    "w-full px-3 py-2 rounded-lg border border-[var(--color-line)] bg-white text-sm text-[var(--color-ink)] focus:outline-none focus:ring-2 focus:ring-[var(--color-cyan-400)] focus:border-transparent";

  return (
    <Card className="p-6">
      <form onSubmit={handleSubmit}>
        <p className="font-display font-semibold text-[var(--color-ink)] mb-4">Swimmer profile</p>
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="text-sm">
            <span className="block text-[var(--color-ink-soft)] mb-1">Name</span>
            <input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="text-sm">
            <span className="block text-[var(--color-ink-soft)] mb-1">Age</span>
            <input className={inputCls} type="number" min={0} max={120} value={age} onChange={(e) => setAge(e.target.value)} />
          </label>
          <label className="text-sm">
            <span className="block text-[var(--color-ink-soft)] mb-1">Stroke specialty</span>
            <input className={inputCls} value={strokeSpecialty} onChange={(e) => setStrokeSpecialty(e.target.value)} />
          </label>
          <label className="text-sm">
            <span className="block text-[var(--color-ink-soft)] mb-1">Club</span>
            <input className={inputCls} value={club} onChange={(e) => setClub(e.target.value)} />
          </label>
          <label className="text-sm sm:col-span-2">
            <span className="block text-[var(--color-ink-soft)] mb-1">Location</span>
            <input className={inputCls} value={location} onChange={(e) => setLocation(e.target.value)} />
          </label>
        </div>
        {error && <p className="text-sm text-rose-600 mt-3">{error}</p>}
        <div className="flex items-center gap-3 mt-5">
          <Button type="submit" size="sm" disabled={saving}>
            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
            Save profile
          </Button>
          {msg && <span className="text-xs text-emerald-600">{msg}</span>}
        </div>
      </form>
    </Card>
  );
}
