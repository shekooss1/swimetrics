import { useEffect, useRef } from "react";
import type { PoseOverlay as PoseData } from "../types";

/**
 * Draws a skeleton over a <video>, synced to playback. Coordinates in the pose
 * data are normalised 0..1 of the source frame; we map them onto the video's
 * letter-boxed content box (object-contain), so the skeleton lines up with the
 * footage at any size.
 *
 * The canvas is pointer-events-none so the native video controls stay usable.
 */
export default function PoseOverlay({
  videoRef,
  pose,
}: {
  videoRef: React.RefObject<HTMLVideoElement | null>;
  pose: PoseData;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let raf = 0;
    const draw = () => {
      raf = requestAnimationFrame(draw);

      const cw = video.clientWidth;
      const ch = video.clientHeight;
      if (!cw || !ch) return;
      if (canvas.width !== cw) canvas.width = cw;
      if (canvas.height !== ch) canvas.height = ch;
      ctx.clearRect(0, 0, cw, ch);

      const vw = video.videoWidth || pose.width;
      const vh = video.videoHeight || pose.height;
      if (!vw || !vh || !pose.frames.length) return;

      // object-contain letter-box: scale the source frame into the element box.
      const scale = Math.min(cw / vw, ch / vh);
      const dw = vw * scale;
      const dh = vh * scale;
      const ox = (cw - dw) / 2;
      const oy = (ch - dh) / 2;
      const px = (nx: number) => ox + nx * dw;
      const py = (ny: number) => oy + ny * dh;

      // Nearest frame to the current playback time.
      const t = video.currentTime;
      let best = pose.frames[0];
      let bestD = Infinity;
      for (const fr of pose.frames) {
        const d = Math.abs(fr.t - t);
        if (d < bestD) {
          bestD = d;
          best = fr;
        }
      }
      const pts = best.points;

      // Bones.
      ctx.lineWidth = 3;
      ctx.strokeStyle = "rgba(34, 211, 238, 0.92)"; // cyan
      ctx.lineCap = "round";
      for (const edge of pose.skeleton) {
        const a = pts[edge[0]];
        const b = pts[edge[1]];
        if (!a || !b || a[2] <= 0 || b[2] <= 0) continue;
        ctx.beginPath();
        ctx.moveTo(px(a[0]), py(a[1]));
        ctx.lineTo(px(b[0]), py(b[1]));
        ctx.stroke();
      }

      // Joints.
      for (const p of pts) {
        if (!p || p[2] <= 0) continue;
        ctx.beginPath();
        ctx.arc(px(p[0]), py(p[1]), 4, 0, Math.PI * 2);
        ctx.fillStyle = "#f0abfc"; // fuchsia
        ctx.fill();
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = "rgba(255,255,255,0.85)";
        ctx.stroke();
      }
    };

    draw();
    return () => cancelAnimationFrame(raf);
  }, [videoRef, pose]);

  return (
    <canvas
      ref={canvasRef}
      className="absolute inset-0 w-full h-full pointer-events-none"
    />
  );
}
