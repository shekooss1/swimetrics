import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Loader2, ScanLine } from "lucide-react";
import Button from "./Button";
import { ApiError } from "../lib/api";

interface TrackFrame {
  t: number;
  frame: number;
  box: number[] | null;
  track_id: number | null;
  conf: number | null;
  kp: number[][] | null;
  angles: Record<string, number>;
  kicks: number;
}

export interface TrackData {
  fps: number;
  width: number;
  height: number;
  names: string[];
  skeleton: number[][];
  thr: number;
  sample_every: number;
  processed: number;
  detected: number;
  detection_rate_pct: number;
  demo?: boolean;
  frames: TrackFrame[];
}

type Layer = "skeleton" | "points" | "box" | "hud";
type Region = "all" | "right" | "left" | "arms" | "legs" | "fins" | "core";

const GROUPS: Record<Exclude<Region, "all">, string[]> = {
  right: ["r_shoulder", "r_elbow", "r_wrist", "r_hip", "r_knee", "r_ankle", "right_fin"],
  left: ["l_shoulder", "l_elbow", "l_wrist", "l_hip", "l_knee", "l_ankle", "left_fin"],
  arms: ["l_shoulder", "r_shoulder", "l_elbow", "r_elbow", "l_wrist", "r_wrist"],
  legs: ["l_hip", "r_hip", "l_knee", "r_knee", "l_ankle", "r_ankle"],
  fins: ["right_fin", "left_fin", "center_fin"],
  core: ["nose", "chest", "l_hip", "r_hip"],
};

const LAYER_CHIPS: Layer[] = ["skeleton", "points", "box", "hud"];
const REGION_CHIPS: Region[] = ["all", "right", "left", "arms", "legs", "fins", "core"];

function kpColor(n: string): string {
  if (/fin/.test(n)) return "#39ff9e";
  if (/wrist|elbow/.test(n)) return "#ffb454";
  if (/ankle|knee/.test(n)) return "#4aa8ff";
  if (/hip|shoulder|chest/.test(n)) return "#c08bff";
  return "#ff5c7a";
}
function limbColor(a: string, b: string): string {
  const s = `${a}|${b}`;
  if (/fin/.test(s)) return "#39ff9e";
  if (/wrist|elbow/.test(s)) return "#ffb454";
  if (/ankle|knee/.test(s)) return "#4aa8ff";
  if (/hip|shoulder|chest/.test(s)) return "#c08bff";
  return "#00e5ff";
}

interface TrackingOverlayProps {
  /** URL for the <video> element (object URL for a local file, or an API URL). */
  videoSrc: string;
  /** Preloaded overlay data (e.g. a swimmer's saved analysis). */
  trackData?: TrackData | null;
  /** If provided, a Run button appears and calls this to (re)compute the overlay. */
  onRun?: () => Promise<TrackData | null>;
  runLabel?: string;
  /** Message shown when there's no data and no way to run (read-only, unanalyzed). */
  emptyHint?: string;
}

export default function TrackingOverlay({
  videoSrc,
  trackData: initialTrack = null,
  onRun,
  runLabel = "Run tracking overlay",
  emptyHint,
}: TrackingOverlayProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const [trackData, setTrackData] = useState<TrackData | null>(initialTrack);
  const [layers, setLayers] = useState<Record<Layer, boolean>>({
    skeleton: true,
    points: true,
    box: true,
    hud: true,
  });
  const [regions, setRegions] = useState<Set<Region>>(new Set(["all"]));
  const [status, setStatus] = useState<"idle" | "loading" | "error">("idle");
  const [info, setInfo] = useState<string | null>(null);

  // The rAF loop and DOM event handlers must read the latest state without
  // being re-created each render, so mirror it into a ref.
  const stateRef = useRef({ trackData, layers, regions });
  useEffect(() => {
    stateRef.current = { trackData, layers, regions };
  }, [trackData, layers, regions]);

  // Adopt new preloaded data when the parent supplies it (e.g. after analysis).
  useEffect(() => {
    setTrackData(initialTrack ?? null);
  }, [initialTrack]);

  const draw = useCallback(() => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const { trackData: td, layers: lyr, regions: rgn } = stateRef.current;

    const cw = video.clientWidth;
    const ch = video.clientHeight;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(cw * dpr);
    canvas.height = Math.round(ch * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cw, ch);

    if (!td) return;
    const vw = video.videoWidth || td.width;
    const vh = video.videoHeight || td.height;
    if (!vw || !vh) return;

    // Map video pixel coords to the letterboxed (object-contain) display box.
    const scale = Math.min(cw / vw, ch / vh);
    const dw = vw * scale;
    const dh = vh * scale;
    const ox = (cw - dw) / 2;
    const oy = (ch - dh) / 2;
    const X = (x: number) => ox + x * scale;
    const Y = (y: number) => oy + y * scale;

    const f = nearestFrame(td, video.currentTime);
    if (!f) return;

    const names = td.names || [];
    const thr = td.thr ?? 0.3;

    // Which point indices are visible given the selected regions.
    let visible: Set<number> | null = null;
    if (!(rgn.has("all") || rgn.size === 0)) {
      const idx: Record<string, number> = {};
      names.forEach((nm, i) => (idx[nm] = i));
      visible = new Set<number>();
      rgn.forEach((rg) => {
        if (rg === "all") return;
        (GROUPS[rg] || []).forEach((nm) => {
          if (idx[nm] != null) visible!.add(idx[nm]);
        });
      });
    }
    const show = (i: number) => visible === null || visible.has(i);

    // Detection box + tracked id/confidence.
    if (lyr.box && f.box) {
      const [x1, y1, x2, y2] = f.box;
      const bx = X(x1);
      const by = Y(y1);
      const bw = (x2 - x1) * scale;
      const bh = (y2 - y1) * scale;
      ctx.save();
      ctx.shadowColor = "rgba(57,255,158,.6)";
      ctx.shadowBlur = 8;
      ctx.lineWidth = 2.5;
      ctx.strokeStyle = "#39ff9e";
      roundRect(ctx, bx, by, bw, bh, 7);
      ctx.stroke();
      ctx.restore();
      const tag = `#${f.track_id ?? 1}  ${f.conf != null ? (f.conf * 100).toFixed(0) + "%" : ""}`;
      ctx.font = "bold 12px system-ui";
      const tw = ctx.measureText(tag).width + 12;
      roundRect(ctx, bx, by - 19, tw, 18, 5);
      ctx.fillStyle = "#39ff9e";
      ctx.fill();
      ctx.fillStyle = "#06210f";
      ctx.fillText(tag, bx + 6, by - 6);
    }

    const kp = f.kp;
    if (kp) {
      if (lyr.skeleton) {
        ctx.save();
        ctx.lineCap = "round";
        ctx.lineWidth = 3.5;
        ctx.shadowBlur = 6;
        for (const [i, j] of td.skeleton) {
          if (!show(i) || !show(j)) continue;
          if (kp[i] && kp[j] && kp[i][2] >= thr && kp[j][2] >= thr) {
            const c = limbColor(names[i] || "", names[j] || "");
            ctx.strokeStyle = c;
            ctx.shadowColor = c;
            ctx.beginPath();
            ctx.moveTo(X(kp[i][0]), Y(kp[i][1]));
            ctx.lineTo(X(kp[j][0]), Y(kp[j][1]));
            ctx.stroke();
          }
        }
        ctx.restore();
      }
      if (lyr.points) {
        for (let i = 0; i < kp.length; i++) {
          if (show(i) && kp[i][2] >= thr) {
            const px = X(kp[i][0]);
            const py = Y(kp[i][1]);
            ctx.beginPath();
            ctx.arc(px, py, 4.2, 0, 7);
            ctx.fillStyle = "#fff";
            ctx.fill();
            ctx.beginPath();
            ctx.arc(px, py, 2.8, 0, 7);
            ctx.fillStyle = kpColor(names[i] || "");
            ctx.fill();
          }
        }
      }
    }

    if (lyr.hud) drawHud(ctx, f, ox + 10, oy + 10);
  }, []);

  // Attach playback listeners + rAF loop.
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    let raf = 0;
    const loop = () => {
      draw();
      if (!video.paused && !video.ended) raf = requestAnimationFrame(loop);
    };
    const onPlay = () => {
      cancelAnimationFrame(raf);
      loop();
    };
    const onFrame = () => draw();
    video.addEventListener("play", onPlay);
    video.addEventListener("pause", onFrame);
    video.addEventListener("seeked", onFrame);
    video.addEventListener("timeupdate", onFrame);
    video.addEventListener("loadeddata", onFrame);
    window.addEventListener("resize", onFrame);
    draw();
    return () => {
      cancelAnimationFrame(raf);
      video.removeEventListener("play", onPlay);
      video.removeEventListener("pause", onFrame);
      video.removeEventListener("seeked", onFrame);
      video.removeEventListener("timeupdate", onFrame);
      video.removeEventListener("loadeddata", onFrame);
      window.removeEventListener("resize", onFrame);
    };
  }, [draw, videoSrc]);

  // Redraw immediately when overlay state changes (paused video won't tick).
  useEffect(() => {
    draw();
  }, [trackData, layers, regions, draw]);

  async function run() {
    if (!onRun) return;
    setStatus("loading");
    setInfo("Running pose model… first run loads the weights.");
    try {
      const data = await onRun();
      if (data) {
        setTrackData(data);
        setInfo(
          `${data.demo ? "Demo overlay · " : ""}swimmer in ${data.detected}/${data.processed} frames ` +
            `(${data.detection_rate_pct}%) — play or scrub to see the points.`,
        );
      }
      setStatus("idle");
    } catch (err) {
      setStatus("error");
      setInfo(err instanceof ApiError ? err.message : "Tracking failed.");
    }
  }

  function toggleLayer(l: Layer) {
    setLayers((prev) => ({ ...prev, [l]: !prev[l] }));
  }
  function toggleRegion(r: Region) {
    setRegions((prev) => {
      const next = new Set(prev);
      if (r === "all") return new Set<Region>(["all"]);
      next.delete("all");
      if (next.has(r)) next.delete(r);
      else next.add(r);
      if (next.size === 0) return new Set<Region>(["all"]);
      return next;
    });
  }

  return (
    <div>
      <div className="relative rounded-xl overflow-hidden bg-black">
        <video ref={videoRef} src={videoSrc} controls className="w-full max-h-[420px] object-contain" />
        <canvas
          ref={canvasRef}
          className="absolute top-0 left-0 w-full h-full pointer-events-none"
        />
      </div>

      {/* Track controls */}
      <div className="mt-3 flex flex-wrap items-center gap-3">
        {onRun && (
          <Button size="sm" onClick={run} disabled={status === "loading"}>
            {status === "loading" ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" /> Analyzing…
              </>
            ) : (
              <>
                <ScanLine className="w-4 h-4" /> {trackData ? `Re-run ${runLabel}` : runLabel}
              </>
            )}
          </Button>
        )}
        {info && <span className="text-xs text-[var(--color-mist)]">{info}</span>}
        {!onRun && !trackData && emptyHint && (
          <span className="text-xs text-[var(--color-mist)]">{emptyHint}</span>
        )}
      </div>

      {trackData && (
        <div className="mt-4 space-y-3">
          <ChipRow label="Layers">
            {LAYER_CHIPS.map((l) => (
              <Chip key={l} active={layers[l]} onClick={() => toggleLayer(l)}>
                {l === "box" ? "Detection box" : l[0].toUpperCase() + l.slice(1)}
              </Chip>
            ))}
          </ChipRow>
          <ChipRow label="Show points">
            {REGION_CHIPS.map((r) => (
              <Chip key={r} active={regions.has(r)} onClick={() => toggleRegion(r)}>
                {r[0].toUpperCase() + r.slice(1)}
              </Chip>
            ))}
          </ChipRow>
        </div>
      )}
    </div>
  );
}

// --- small UI helpers -------------------------------------------------------

function ChipRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-[11px] uppercase tracking-wide text-[var(--color-mist)] w-20 shrink-0">
        {label}
      </span>
      {children}
    </div>
  );
}

function Chip({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`text-xs font-medium px-2.5 py-1 rounded-full border transition-colors ${
        active
          ? "bg-[var(--color-pool-100)] text-[var(--color-blue-700)] border-[var(--color-pool-200)]"
          : "bg-white text-[var(--color-mist)] border-[var(--color-line)] hover:text-[var(--color-ink-soft)]"
      }`}
    >
      {children}
    </button>
  );
}

// --- canvas helpers ---------------------------------------------------------

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function nearestFrame(td: TrackData, t: number): TrackFrame | null {
  const fr = td.frames;
  if (!fr.length) return null;
  let lo = 0;
  let hi = fr.length - 1;
  while (lo < hi) {
    const m = (lo + hi) >> 1;
    if (fr[m].t < t) lo = m + 1;
    else hi = m;
  }
  const a = fr[lo];
  const b = fr[lo - 1];
  return b && Math.abs(b.t - t) < Math.abs(a.t - t) ? b : a;
}

function drawHud(ctx: CanvasRenderingContext2D, f: TrackFrame, x: number, y: number) {
  const rows: [string, string][] = [["kicks", f.kicks != null ? String(f.kicks) : "—"]];
  for (const lab of ["R knee", "L knee", "R elbow", "L elbow"]) {
    if (f.angles && f.angles[lab] != null) rows.push([lab, `${f.angles[lab].toFixed(0)}°`]);
  }
  const w = 158;
  const h = 26 + 17 * rows.length;
  ctx.save();
  ctx.shadowColor = "rgba(0,0,0,.5)";
  ctx.shadowBlur = 10;
  roundRect(ctx, x, y, w, h, 10);
  ctx.fillStyle = "rgba(14,20,32,.82)";
  ctx.fill();
  ctx.restore();
  roundRect(ctx, x, y, w, h, 10);
  ctx.lineWidth = 1;
  ctx.strokeStyle = "rgba(74,168,255,.4)";
  ctx.stroke();
  ctx.fillStyle = "#4aa8ff";
  ctx.font = "bold 12px system-ui";
  ctx.fillText("SWIM AI", x + 10, y + 17);
  ctx.font = "11px system-ui";
  let yy = y + 36;
  for (const [k, v] of rows) {
    ctx.fillStyle = "#9fb3c8";
    ctx.fillText(k, x + 10, yy);
    ctx.fillStyle = "#eaf2ff";
    ctx.fillText(v, x + w - 42, yy);
    yy += 17;
  }
}
