"""
SWIM AI — Local Web GUI (zero-dependency)
========================================
A small stdlib HTTP server that powers the coach-facing single-page app. No
Flask/FastAPI needed — it only uses Python's standard library plus the project's
analysis engine (numpy/opencv/reportlab are used lazily for auto-detect/PDF).

Run:
    python -m app.server          # then open http://127.0.0.1:8000
    python -m app.server --port 8765 --open

Routes
------
  GET  /                  -> single-page UI
  GET  /api/health        -> {ok}
  GET  /api/sample        -> {race}                (load the McEvoy sample)
  POST /api/analyze       -> {report, coaching}    (body: {race})
  POST /api/autodetect    -> {race}                (body: {video_path, config})
  POST /api/export_pdf    -> application/pdf        (body: {race})
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

# Make the project importable when launched as `python -m app.server`.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from race.events import RaceData, RaceConfig            # noqa: E402
from race.report import analyze                          # noqa: E402
from race.pdf_export import export_pdf                   # noqa: E402
from race.auto_detect import (  # noqa: E402
    estimate_race, autodetect_race, autodetect_video, ml_status, LinearCalibration,
)
from coaching.race_coach import build_coaching            # noqa: E402
from race import library as lib                           # noqa: E402
from race import share as sharemod                        # noqa: E402
from tests.fixtures import mcevoy_50_free                 # noqa: E402

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
EXPORT_DIR = os.path.join(ROOT, "exports")
UPLOAD_DIR = os.path.join(ROOT, "uploads")
os.makedirs(EXPORT_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)


def _analyze_payload(race_dict: dict) -> dict:
    race = RaceData.from_dict(race_dict)
    report = analyze(race).to_dict()
    coaching = build_coaching(race)
    return {"report": report, "coaching": coaching}


class Handler(BaseHTTPRequestHandler):
    server_version = "SwimAI/1.0"

    # -- helpers --------------------------------------------------------
    def _send(self, code: int, body: bytes, ctype: str = "application/json",
              extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj) -> None:
        self._send(code, json.dumps(obj).encode("utf-8"))

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length", 0))
        if not n:
            return {}
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def log_message(self, *args):    # quieter console
        pass

    # -- routes ---------------------------------------------------------
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        q = parse_qs(parsed.query)
        try:
            return self._route_get(path, q)
        except Exception as e:
            import traceback; traceback.print_exc()
            return self._json(500, {"error": str(e)})

    def _route_get(self, path, q):
        if path in ("/", "/index.html"):
            return self._serve_static("index.html", "text/html; charset=utf-8")
        if path == "/api/health":
            return self._json(200, {"ok": True, "version": self.server_version})
        if path == "/api/sample":
            return self._json(200, {"race": mcevoy_50_free().to_dict()})
        if path == "/api/ml_status":
            return self._json(200, ml_status())
        if path == "/api/library/list":
            sw = (q.get("swimmer", [None])[0])
            return self._json(200, {"races": lib.list_races(sw)})
        if path == "/api/library/swimmers":
            return self._json(200, {"swimmers": lib.swimmers()})
        if path == "/api/library/get":
            e = lib.get_race(q.get("id", [""])[0])
            return self._json(200 if e else 404, e or {"error": "not found"})
        if path == "/api/library/progress":
            return self._json(200, {"progress": lib.progress(q.get("swimmer", [""])[0])})
        if path.startswith("/s/"):
            share_id = path[len("/s/"):]
            entry = sharemod.get_share(share_id)
            html = sharemod.render_share_html(entry)
            return self._send(200 if entry else 404, html.encode("utf-8"),
                              "text/html; charset=utf-8")
        if path.startswith("/static/"):
            return self._serve_static(os.path.basename(path), _ctype(path))
        return self._json(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/upload":
                return self._handle_upload()
            body = self._body()
            if path == "/api/analyze":
                return self._json(200, _analyze_payload(body["race"]))
            if path == "/api/ml_autodetect":
                cfg = RaceConfig.from_dict(body.get("config", {}))
                vp = body.get("video_path") or ""
                calib = body.get("calibration")
                cal = LinearCalibration(**calib) if calib else None
                if not (vp and os.path.exists(vp)):
                    return self._json(400, {"error": "video_path not found on server; upload the video first"})
                race, tier = autodetect_video(
                    vp, cfg, calibration=cal,
                    detector_weights=body.get("detector_weights"),
                    device=body.get("device", "cpu"),
                    sample_every=int(body.get("sample_every", 2)))
                return self._json(200, {"race": race.to_dict(), "tier": tier,
                                        "status": ml_status()})
            if path == "/api/track":
                vp = body.get("video_path") or ""
                if not (vp and os.path.exists(vp)):
                    return self._json(400, {"error": "video_path not found on server; upload the video first"})
                from race.track_overlay import track_video
                weights = body.get("weights") or os.path.join(ROOT, "best.pt")
                data = track_video(
                    vp, weights=weights,
                    device=body.get("device"),
                    conf=float(body.get("conf", 0.25)),
                    sample_every=int(body.get("sample_every", 2)),
                    max_frames=body.get("max_frames"),
                    smooth=bool(body.get("smooth", True)))
                return self._json(200, data)
            if path == "/api/autodetect":
                cfg = RaceConfig.from_dict(body.get("config", {}))
                vp = body.get("video_path") or ""
                if vp and os.path.exists(vp):
                    race = autodetect_race(vp, cfg)       # estimate/ML tier
                else:
                    race = estimate_race(vp or None, cfg,
                                         duration_s=body.get("duration_s"))
                return self._json(200, {"race": race.to_dict()})
            if path == "/api/share":
                entry = sharemod.create_share(body["race"])
                host = self.headers.get("Host", "")
                url = f"http://{host}/s/{entry['id']}" if host else f"/s/{entry['id']}"
                return self._json(200, {"id": entry["id"], "url": url})
            if path == "/api/library/save":
                return self._json(200, {"entry": lib.save_race(body["race"])})
            if path == "/api/library/delete":
                return self._json(200, {"ok": lib.delete_race(body.get("id", ""))})
            if path == "/api/export_pdf":
                race = RaceData.from_dict(body["race"])
                report = analyze(race).to_dict()
                coaching = build_coaching(race)
                fname = _safe_name(report["summary"]["swimmer"],
                                   report["summary"]["event"]) + ".pdf"
                out = os.path.join(EXPORT_DIR, fname)
                export_pdf(report, out, coaching=coaching)
                with open(out, "rb") as fh:
                    data = fh.read()
                return self._send(200, data, "application/pdf",
                                  {"Content-Disposition": f'attachment; filename="{fname}"'})
            return self._json(404, {"error": "not found"})
        except Exception as e:           # surface errors to the UI
            import traceback
            traceback.print_exc()
            return self._json(500, {"error": str(e)})

    def _handle_upload(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n) if n else b""
        fname = self.headers.get("X-Filename", "upload.mp4")
        safe = _safe_name(fname) or "upload.mp4"
        out = os.path.join(UPLOAD_DIR, safe)
        with open(out, "wb") as fh:
            fh.write(raw)
        return self._json(200, {"video_path": out, "bytes": len(raw)})

    def _serve_static(self, name: str, ctype: str):
        fp = os.path.join(STATIC_DIR, name)
        if not os.path.isfile(fp):
            return self._json(404, {"error": f"missing {name}"})
        with open(fp, "rb") as fh:
            self._send(200, fh.read(), ctype)


def _ctype(path: str) -> str:
    if path.endswith(".css"):
        return "text/css"
    if path.endswith(".js"):
        return "application/javascript"
    if path.endswith(".html"):
        return "text/html; charset=utf-8"
    return "application/octet-stream"


def _safe_name(*parts: str) -> str:
    raw = "_".join(p for p in parts if p)
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in raw)[:80] or "race"


def main():
    ap = argparse.ArgumentParser(description="SWIM AI local web GUI")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--open", action="store_true", help="open a browser")
    args = ap.parse_args()
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f"http://{args.host}:{args.port}"
    print(f"SWIM AI running at {url}  (Ctrl+C to stop)")

    # Pre-warm the pose model in the background so the first tracking run is fast
    # (loads best.pt + builds the CUDA context up front). Non-blocking: the UI is
    # usable immediately; tracking just waits on this if the coach clicks early.
    def _prewarm():
        try:
            import threading as _t  # noqa: F401
            from race.track_overlay import prewarm
            w = os.path.join(ROOT, "best.pt")
            if prewarm(w, device=None):
                print("pose model pre-warmed — tracking overlay is ready.")
            else:
                print("pose model not pre-warmed (best.pt or ultralytics missing).")
        except Exception as e:
            print("pre-warm skipped:", e)
    import threading
    threading.Thread(target=_prewarm, daemon=True).start()
    if args.open:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped.")


if __name__ == "__main__":
    main()
