import { useEffect, useRef, useState, type FormEvent } from "react";
import { MapPin, Trophy, Waves, Pencil, Check, X, Loader2, Film, Clock, UploadCloud } from "lucide-react";
import Card from "../components/Card";
import Button from "../components/Button";
import Skeleton from "../components/Skeleton";
import TrackingOverlay, { type TrackData } from "../components/TrackingOverlay";
import ReportView from "../components/ReportView";
import { useAuth, type User } from "../auth/AuthContext";
import { apiFetch, ApiError, getToken } from "../lib/api";
import type { AnalysisReport } from "../types";

interface ProfileDetail extends User {
  report: AnalysisReport | null;
  track: TrackData | null;
}

function initials(name: string): string {
  return name.split(" ").filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("");
}

function videoUrl(userId?: number): string {
  return userId ? `/api/media/video/${userId}?token=${getToken() ?? ""}` : "";
}

export default function Dashboard() {
  const { user, setUser } = useAuth();
  const [detail, setDetail] = useState<ProfileDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);

  async function load() {
    try {
      const d = await apiFetch<ProfileDetail>("/profile");
      setDetail(d);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  if (!user) return null;
  const firstName = user.name.split(" ")[0];
  const analyzed = detail?.analysisStatus === "analyzed";

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="mb-8">
        <p className="font-mono-num text-xs tracking-[0.18em] uppercase text-[var(--color-cyan-600)] mb-1">
          Dashboard
        </p>
        <h1 className="font-display text-2xl sm:text-3xl font-semibold text-[var(--color-ink)]">
          Welcome back, {firstName}
        </h1>
      </div>

      {/* Profile card (self-editable profile fields) */}
      {loading || !detail ? (
        <Skeleton className="h-40 rounded-2xl mb-8" />
      ) : editing ? (
        <ProfileEditor
          user={detail}
          onCancel={() => setEditing(false)}
          onSaved={(u) => {
            setDetail((prev) => (prev ? { ...prev, ...u } : prev));
            setUser({ ...user, ...u });
            setEditing(false);
          }}
        />
      ) : (
        <Card className="p-6 mb-8 animate-fade-up">
          <div className="flex flex-col sm:flex-row gap-6 sm:items-center">
            <div className="w-24 h-24 rounded-2xl flex items-center justify-center bg-gradient-to-br from-[var(--color-cyan-400)] to-[var(--color-blue-600)] text-white font-display text-2xl font-semibold shrink-0">
              {initials(detail.name)}
            </div>
            <div className="flex-1">
              <div className="flex flex-wrap items-center gap-3">
                <h2 className="font-display text-xl font-semibold text-[var(--color-ink)]">{detail.name}</h2>
                <span className="text-xs font-medium px-2.5 py-1 rounded-full bg-[var(--color-pool-50)] text-[var(--color-blue-600)]">
                  Swimmer
                </span>
              </div>
              <p className="text-sm text-[var(--color-ink-soft)] mt-1">{detail.email}</p>
              <div className="flex flex-wrap gap-x-6 gap-y-2 mt-3 text-sm text-[var(--color-ink-soft)]">
                <span className="inline-flex items-center gap-1.5">
                  <Trophy className="w-4 h-4 text-[var(--color-cyan-600)]" />{" "}
                  {detail.age != null ? `Age ${detail.age}` : "Age —"}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Waves className="w-4 h-4 text-[var(--color-cyan-600)]" />{" "}
                  {detail.strokeSpecialty || "Set your specialty"}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="w-4 h-4 text-[var(--color-cyan-600)]" />{" "}
                  {detail.location || "Set your location"}
                </span>
              </div>
              <p className="text-xs text-[var(--color-mist)] mt-2">{detail.club || "No club set"}</p>
            </div>
            <Button variant="secondary" size="sm" onClick={() => setEditing(true)}>
              <Pencil className="w-4 h-4" />
              Edit profile
            </Button>
          </div>
        </Card>
      )}

      {/* Video + body-point overlay */}
      <div className="mb-8">
        <div className="flex items-center gap-2 mb-3">
          <Film className="w-5 h-5 text-[var(--color-blue-600)]" />
          <p className="font-display font-semibold text-[var(--color-ink)]">Your swim video</p>
          {detail && (
            <span
              className={`text-xs font-medium px-2 py-0.5 rounded-full ${
                analyzed ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
              }`}
            >
              {analyzed ? "Analyzed" : "Pending analysis"}
            </span>
          )}
        </div>
        {loading || !detail ? (
          <Skeleton className="h-72 rounded-2xl" />
        ) : detail.hasVideo ? (
          <Card className="p-4">
            <TrackingOverlay
              videoSrc={videoUrl(detail.id)}
              trackData={detail.track ?? null}
              emptyHint={
                analyzed
                  ? undefined
                  : "Body-point analysis will appear here once an admin reviews your video."
              }
            />
            <VideoUploader replace onUploaded={setDetail} />
          </Card>
        ) : (
          <Card className="p-8">
            <div className="text-center mb-4">
              <div className="w-12 h-12 mx-auto rounded-xl bg-[var(--color-pool-50)] flex items-center justify-center text-[var(--color-blue-600)] mb-3">
                <Film className="w-6 h-6" />
              </div>
              <p className="font-display font-semibold text-[var(--color-ink)]">Publish your swim video</p>
              <p className="text-sm text-[var(--color-ink-soft)] mt-1 max-w-md mx-auto">
                Upload a side-on clip. An admin will run the analyzer and your body-point breakdown
                will show up here.
              </p>
            </div>
            <VideoUploader onUploaded={setDetail} />
          </Card>
        )}
      </div>

      {/* Analysis results or empty state */}
      {loading || !detail ? (
        <Skeleton className="h-48 rounded-2xl" />
      ) : analyzed && detail.report ? (
        <ReportView report={detail.report} />
      ) : (
        <Card className="p-10 text-center">
          <div className="w-12 h-12 mx-auto rounded-xl bg-[var(--color-surface-alt)] flex items-center justify-center text-[var(--color-mist)] mb-3">
            <Clock className="w-6 h-6" />
          </div>
          <p className="font-display font-semibold text-[var(--color-ink)]">Not analyzed yet</p>
          <p className="text-sm text-[var(--color-ink-soft)] mt-1 max-w-md mx-auto">
            Your metrics, technique scores, and body-point analysis will appear here once an admin
            runs the analyzer on your uploaded video.
          </p>
        </Card>
      )}
    </div>
  );
}

// --- swimmer video upload (post-login, swimmer-only) ------------------------

function VideoUploader({
  onUploaded,
  replace = false,
}: {
  onUploaded: (d: ProfileDetail) => void;
  replace?: boolean;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  async function upload() {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("video", file);
      const updated = await apiFetch<ProfileDetail>("/profile/video", { method: "POST", body: form });
      onUploaded(updated);
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className={replace ? "mt-4 pt-4 border-t border-[var(--color-line)]" : ""}>
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
        <label
          htmlFor="dash-video"
          className="flex-1 flex items-center gap-3 rounded-xl border-2 border-dashed border-[var(--color-line)] hover:border-[var(--color-cyan-400)] hover:bg-[var(--color-pool-50)] transition-colors cursor-pointer px-4 py-3"
        >
          <span className="w-9 h-9 rounded-lg bg-[var(--color-pool-50)] flex items-center justify-center text-[var(--color-blue-600)] shrink-0">
            {file ? <Film className="w-4 h-4" /> : <UploadCloud className="w-4 h-4" />}
          </span>
          <span className="min-w-0">
            <span className="block text-sm text-[var(--color-ink)] truncate">
              {file ? file.name : replace ? "Replace with a different clip" : "Choose an .mp4 or .mov clip"}
            </span>
            <span className="block text-xs text-[var(--color-mist)]">Side-on view works best</span>
          </span>
        </label>
        <input
          id="dash-video"
          ref={inputRef}
          type="file"
          accept="video/mp4,video/quicktime,.mp4,.mov"
          className="hidden"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        <Button onClick={upload} disabled={!file || uploading}>
          {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <UploadCloud className="w-4 h-4" />}
          {replace ? "Replace video" : "Publish video"}
        </Button>
      </div>
      {error && <p className="text-sm text-rose-600 mt-2">{error}</p>}
      {replace && (
        <p className="text-xs text-[var(--color-mist)] mt-2">
          Uploading a new video clears the current analysis until an admin re-runs it.
        </p>
      )}
    </div>
  );
}

// --- inline self-edit of profile fields -------------------------------------

function ProfileEditor({
  user,
  onCancel,
  onSaved,
}: {
  user: User;
  onCancel: () => void;
  onSaved: (u: User) => void;
}) {
  const [name, setName] = useState(user.name);
  const [age, setAge] = useState(user.age != null ? String(user.age) : "");
  const [strokeSpecialty, setStrokeSpecialty] = useState(user.strokeSpecialty ?? "");
  const [club, setClub] = useState(user.club ?? "");
  const [location, setLocation] = useState(user.location ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const updated = await apiFetch<User>("/profile", {
        method: "PUT",
        body: JSON.stringify({
          name: name.trim() || user.name,
          age: age.trim() === "" ? null : Number(age),
          strokeSpecialty: strokeSpecialty.trim() || null,
          club: club.trim() || null,
          location: location.trim() || null,
        }),
      });
      onSaved(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't save your profile.");
    } finally {
      setSaving(false);
    }
  }

  const inputCls =
    "w-full px-3 py-2 rounded-lg border border-[var(--color-line)] bg-white text-sm text-[var(--color-ink)] focus:outline-none focus:ring-2 focus:ring-[var(--color-cyan-400)] focus:border-transparent";

  return (
    <Card className="p-6 mb-8 animate-fade-up">
      <form onSubmit={handleSubmit}>
        <p className="font-display font-semibold text-[var(--color-ink)] mb-4">Edit your profile</p>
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
            <input className={inputCls} value={strokeSpecialty} onChange={(e) => setStrokeSpecialty(e.target.value)} placeholder="e.g. Bi-Fins / Apnea" />
          </label>
          <label className="text-sm">
            <span className="block text-[var(--color-ink-soft)] mb-1">Club</span>
            <input className={inputCls} value={club} onChange={(e) => setClub(e.target.value)} placeholder="e.g. Nile Finswimming Club" />
          </label>
          <label className="text-sm sm:col-span-2">
            <span className="block text-[var(--color-ink-soft)] mb-1">Location</span>
            <input className={inputCls} value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Cairo, Egypt" />
          </label>
        </div>
        {error && <p className="text-sm text-rose-600 mt-3">{error}</p>}
        <div className="flex gap-2 mt-5">
          <Button type="submit" size="sm" disabled={saving}>
            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
            Save
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={onCancel} disabled={saving}>
            <X className="w-4 h-4" />
            Cancel
          </Button>
        </div>
      </form>
    </Card>
  );
}
