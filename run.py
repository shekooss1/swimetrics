#!/usr/bin/env python3
"""
Single-command launcher for the whole Swimettrics app.
======================================================
Builds the React frontend (if needed) and starts the FastAPI server, which
serves BOTH the UI and the API from one process/port. No second terminal, no
separate Vite server.

    python run.py                 # build if missing, then serve on :8000
    python run.py --rebuild       # force a fresh frontend build first
    python run.py --port 9000     # serve on a different port
    python run.py --no-build      # skip building (use existing dist/)

Then open  http://localhost:8000
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
FRONTEND = os.path.join(ROOT, "swimettrics")
DIST = os.path.join(FRONTEND, "dist")


def _npm() -> str | None:
    # On Windows npm is npm.cmd; shutil.which resolves either.
    return shutil.which("npm") or shutil.which("npm.cmd")


def build_frontend(force: bool) -> None:
    if os.path.isdir(DIST) and not force:
        print(f"[build] Using existing frontend build at {DIST}")
        return
    npm = _npm()
    if npm is None:
        if os.path.isdir(DIST):
            print("[build] npm not found — serving the existing build.")
            return
        sys.exit(
            "[build] npm not found and no existing build. Install Node.js, or run "
            "`npm install && npm run build` in swimettrics/ once."
        )
    if not os.path.isdir(os.path.join(FRONTEND, "node_modules")):
        print("[build] Installing frontend dependencies (first run)…")
        subprocess.run([npm, "install"], cwd=FRONTEND, check=True, shell=False)
    print("[build] Building the frontend…")
    subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True, shell=False)


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the full Swimettrics app from one place.")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--rebuild", action="store_true", help="force a fresh frontend build")
    ap.add_argument("--no-build", dest="build", action="store_false", help="skip building")
    ap.add_argument("--reload", action="store_true", help="auto-reload backend on code changes")
    args = ap.parse_args()

    if args.build:
        build_frontend(force=args.rebuild)

    # Import here so a build failure above surfaces first.
    import uvicorn

    print(f"\n  Swimettrics is running at  http://localhost:{args.port}\n")
    uvicorn.run(
        "backend.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        app_dir=ROOT,
    )


if __name__ == "__main__":
    main()
