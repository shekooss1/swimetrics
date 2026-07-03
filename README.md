# 🏊 SWIM AI — Race Analysis & Coaching

Turns a race video into a full **MyRaceData-style analysis report** — distance
splits, per-segment velocity, stroke rate/length, dive-start and turn metrics —
and adds a **stroke-aware AI coaching** layer (technique scores, prioritised
faults, targeted drills). Works for **pool swimming** (free/back/breast/fly)
and **finswimming** (monofin/bi-fins).

It reproduces the numbers in a real MyRaceData export exactly (verified against
the Cameron McEvoy 50 m freestyle report — see `verify.py`).

---

## Quick start

```bash
pip install -r requirements.txt          # numpy, reportlab, opencv-python
py verify.py                         # confirm the engine is correct (40 checks)
py -m app.server --open              # open the coach GUI at http://127.0.0.1:8000
```

The GUI needs **no extra web framework** — it runs on Python's standard library.

---

## Swimettrics web app (`backend/` + `swimettrics/`)

A **FastAPI** backend + **React** frontend. The backend handles user auth,
serves the built frontend, and runs uploaded videos through the finswim pose
pipeline (`analyze_finswim.py` → `coaching/finswim_coach.py`), returning the
technique report as JSON.

### Run the whole app from ONE command

```bash
pip install -r requirements.txt        # fastapi, uvicorn, python-multipart, python-dotenv (auth uses only the stdlib)
python run.py                          # builds the frontend if needed, then serves UI + API
```

Then open **http://localhost:8000** — one process serves both the UI and the API
(no second terminal, no CORS). Useful flags: `--rebuild` (force a fresh frontend
build), `--port 9000`, `--no-build`, `--reload` (dev auto-reload).

For real (non-demo) video scoring, also `pip install ultralytics` (pulls torch)
and point `FINSWIM_WEIGHTS` at your trained `best.pt`. Without it, `/api/analyze`
returns a clearly-labelled **demo report** so the flow still works end-to-end.

### Optional: separate dev servers (hot reload)

```bash
python run.py --reload                  # backend on :8000
cd swimettrics && npm run dev           # frontend on :5173 (proxies /api → :8000)
```

### Email (Gmail SMTP)

`cp backend/.env.example backend/.env`, then set `SMTP_USER` / `SMTP_PASSWORD`
(a Gmail **16-char app password**). Powers both the "email me this report"
button and password-reset links.

### Endpoints

| Method | Path                         | Body                              | Returns                          |
|--------|------------------------------|-----------------------------------|----------------------------------|
| GET    | `/api/health`                | —                                 | `{status, emailConfigured, weightsAvailable, demoMode}` |
| POST   | `/api/analyze`               | `multipart/form-data` (`video`)   | structured `AnalysisReport`      |
| POST   | `/api/analyze/email`         | JSON `{ email, report }`          | `{status:"sent"}`                |
| POST   | `/api/auth/signup`           | JSON `{ name, email, password }`  | `{token, user}`                  |
| POST   | `/api/auth/login`            | JSON `{ email, password }`        | `{token, user}`                  |
| GET    | `/api/auth/me`               | `Authorization: Bearer <token>`   | `{name, email}`                  |
| POST   | `/api/auth/forgot-password`  | JSON `{ email }`                  | `{status:"ok"}` (+ reset email)  |
| POST   | `/api/auth/reset-password`   | JSON `{ token, password }`        | `{token, user}`                  |

**Auth:** users are stored in SQLite (`backend/data/swimettrics.db`), passwords
are PBKDF2-hashed, and sessions are HMAC-signed tokens — all standard-library,
no extra dependencies. Passwords require ≥8 chars with a letter and a number,
enforced on both client and server. Login fails for unregistered users, and the
`/dashboard` and `/video-analysis` pages are gated behind a valid session.

### Using the GUI (for coaches)

1. **Load sample** to see a fully worked race (McEvoy 50 m free), or fill in the
   race setup and load your own video.
2. **Auto-detect** seeds markers, dive and strokes automatically. Everything is
   then **editable** — scrub the video, pick a target (a marker, a stroke, a
   dive/turn event) and hit **Capture @ frame** to set the exact time.
3. Every table on the right **recomputes live** as you edit: splits, velocity
   chart, stroke rate/length, dive, turns, and the AI coaching panel.
4. **Export PDF** produces the dark-themed report (same sections as MyRaceData,
   plus a coaching page).

---

## How the analysis works (so you can trust it)

* **Race time** = `video_time − start(gun)`.
* **Segment velocity** = `segment_distance / segment_split` (m/s).
* **Stroke rate** = computed from marked stroke timestamps (per-minute).
* **Stroke length** = effective length / strokes (needs breakout distance).
* **Dive metrics** are *derived from frame marks* — reaction = first-move − gun,
  flight = hands-entry − leave-block, etc. — so they stay self-consistent.
* **Turns** are unavailable for single-length races (mirrors the original).

Run `python verify.py` any time: it re-derives the McEvoy report from its raw
inputs and asserts every published number (splits, velocities, dive times,
final 0:21.38) within display-rounding tolerance, plus exact synthetic checks.

> Note: the original report's final 45→50 m velocity (1.938 m/s) is a
> MyRaceData display quirk; SWIM AI uses the standard distance/split (2.14 m/s).

---

## Project layout

```
race/            # the analysis engine (PDF logic)
  events.py        data model (markers, strokes, dive, turns) + JSON round-trip
  analysis.py      splits, velocity, stroke rate/length, dive, turns, race features
  report.py        assembles all sections into one RaceReport
  pdf_export.py    dark-themed MyRaceData-style PDF (reportlab)
  auto_detect.py   auto-seed a race from video (ML tier + estimate fallback)
  library.py       save/list/load races + per-swimmer progress tracking
coaching/         # the AI coach
  drills.py        58 pool + finswimming drills, tagged by dimension/stroke/gear
  scorer.py        0–100 technique scores across 6 dimensions
  feedback.py      rule-based fault detection + coaching cues
  coach.py         scoring + feedback + drill plan + benchmarks + progress
  race_coach.py    race → stroke-aware coaching package (used by GUI/PDF)
models/           # YOLOv8 detector + FINSWIM-20 pose (for ML auto-detect)
ml_engine.py      # detection → pose → biomechanics → coaching glue
app/              # zero-dependency web GUI (stdlib http.server + single-page UI)
tests/            # fixtures (real McEvoy race + synthetic) 
verify.py         # one-command self-check (run this to confirm correctness)
library/          # saved races (created on first save)
uploads/          # videos uploaded to the server for ML auto-detect
```

## Auto-detection tiers

* **Estimate tier** (always on): seeds realistic, clearly-flagged marker/dive/
  stroke guesses from the video duration + race distance. The coach corrects them.
* **ML tier** (optional): with `ultralytics` installed, the GUI runs the YOLOv8
  detector + FINSWIM-20 pose over the uploaded video, maps swimmer position →
  pool distance via a 2-point **calibration**, finds marker crossings and
  detects strokes from wrist oscillation, then estimates the start and breakout.

**Calibrating in the GUI:** load a video (it uploads automatically), click two
points on the frame at known pool distances (e.g. the wall = 0 m and the 25 m
line), enter those distances, then press **Run ML auto-detect**. The bar shows
whether ML is available (`🟢 ML ready` vs `⚪ estimate only`). Everything it
produces lands in the same editable tables — nothing is a black box.

## Race history & progress

* **Save current race** stores the analysed race (under `library/`) with its
  final time and coaching scores.
* The **Library** panel lists a swimmer's saved races; click one to reload it.
* The **Progress** panel shows that swimmer's personal best, improvement since
  their first session, and a final-time trend chart across sessions.

## End-to-end coach workflow

load video → calibrate → **Run ML auto-detect** → review/edit every value →
read the live splits, velocity, stroke, dive, turn + AI coaching → **Export PDF**
→ **Save to library** → track **Progress** across the season.
