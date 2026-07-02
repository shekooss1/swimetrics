# Cloud Upload → Async Analysis — Architecture Spec

Status: **design** · Owner: SWIM AI · Target: turn the local GPU + CLI tool into a
"upload from your phone, get a shareable report" web service.

---

## 1. Why

Today analysis requires the operator to (a) have the video on the same machine,
(b) have a CUDA GPU, and (c) run `analyze_finswim.py` / the local `app.server`.
That caps the product at technical hobbyists. The business (see the SaaS tiers
discussed with the team) needs a coach to be able to record on a phone at the
pool, upload, and get a report back a minute later on any device — without
owning a GPU.

The good news: the analysis core is already cleanly separated
(`ml_engine`, `race/*`, `coaching/*`) and the local server already speaks the
right JSON contract. This spec adds an **async job layer** around that core; it
does **not** require rewriting the analysis.

---

## 2. Target flow

```
 Phone/browser                 API                  Queue          GPU Worker            Storage
 ────────────      ─────────────────────      ──────────      ─────────────      ─────────────
 1. request upload URL  ──►  presigned PUT url  ──────────────────────────────►  (video → object store)
 2. PUT video directly to object store ─────────────────────────────────────►   ✔
 3. POST /api/jobs {video_key, config} ──►  create job (queued)  ──►  enqueue
                                              │                        │
                              ◄── {job_id} ───┘                        ▼
 4. poll GET /api/jobs/{id}  ──►  status: queued→running→done      worker pulls job
    (or websocket/SSE)                                             ├─ download video
                                                                   ├─ MLEngine.process_video
                                                                   ├─ analyze()+build_coaching()
                                                                   ├─ write report JSON + annotated.mp4
                                                                   └─ mark job done ──► results store
 5. GET /api/jobs/{id}/report ──►  report+coaching JSON
 6. GET /s/{share_id}          ──►  read-only shareable report page
```

Key decision: **the browser uploads the video straight to object storage** via a
presigned URL, so large files never pass through the API process. The API only
ever handles small JSON.

---

## 3. Components

| Component | v1 (cheap, single box) | vN (scale) |
|---|---|---|
| **API** | the existing `app.server` (stdlib) or FastAPI | FastAPI behind a load balancer |
| **Object storage** | local `uploads/` dir + static serve | S3 / R2 / GCS with presigned URLs |
| **Job queue** | Redis + RQ (or even a SQLite-backed table + a polling worker) | SQS / Cloud Tasks |
| **Worker** | one process on the GPU VM running `MLEngine` | autoscaling GPU pool (spot) |
| **Job/results DB** | SQLite | Postgres |
| **Results store** | `results/{job_id}/report.json`, `annotated.mp4` | S3 + CDN |
| **Auth** | API key per coach | OAuth + org/seat model |

Start at v1. Every box maps 1:1 to a vN service, so scaling is a swap, not a
rewrite.

---

## 4. Job model

```jsonc
Job {
  id: "job_ulid",
  owner_id: "coach_123",          // for per-seat billing + isolation
  status: "queued|running|done|failed",
  video_key: "uploads/coach_123/ulid.mp4",
  config: { swimmer, stroke, course, distance_m, sample_every, device },
  created_at, started_at, finished_at,
  progress_pct: 0..100,           // worker updates as it walks frames
  error: null | "message",
  result: {
    report_key:  "results/job_ulid/report.json",
    coaching_key:"results/job_ulid/coaching.json",
    video_key:   "results/job_ulid/annotated.mp4",
    share_id:    "s_abc123" | null
  }
}
```

State transitions are one-way except `failed` (retryable). The worker is the
only writer of `running/done/failed`; the API only creates `queued`.

---

## 5. API contract (additions to today's server)

```
POST /api/uploads          -> { upload_url, video_key }   # presigned PUT
POST /api/jobs             -> { job_id }                   # body: {video_key, config}
GET  /api/jobs/{id}        -> Job                          # poll status/progress
GET  /api/jobs/{id}/report -> { report, coaching }
POST /api/jobs/{id}/share  -> { share_id, url }            # publish read-only
GET  /s/{share_id}         -> text/html                    # standalone report
```

The prototype in this repo already implements the **`/share` + `/s/{id}`** pair
(see `race/share.py`) against the local library, so the shareable-report half of
this spec is real today; the async job half is the remaining build.

## 6. Worker loop (pseudocode — reuses existing core verbatim)

```python
while True:
    job = queue.claim()                       # atomic; sets status=running
    try:
        video = storage.download(job.video_key)
        engine = MLEngine(...); engine.load(); engine.reset_track()
        outputs = engine.analyze_video(video, on_progress=job.update_progress)
        race = outputs_to_racedata(outputs, job.config)
        report   = analyze(race).to_dict()
        coaching = build_coaching(race)
        storage.put_json(job.result.report_key, report)
        storage.put_json(job.result.coaching_key, coaching)
        queue.complete(job)                   # status=done
    except Exception as e:
        queue.fail(job, str(e))               # status=failed, retry<=3
```

Nothing here is new analysis code — it's the CLI pipeline moved behind a queue.

---

## 7. Cost model (the thing that makes/breaks the margin)

- A 30 s clip at `sample_every=2` on a mid GPU ≈ 20–40 s of compute.
- On a spot T4 (~$0.20–0.35/hr) that's **≈ $0.002–0.004 per analysis** of GPU.
- Object storage + egress for a ~30 MB annotated video dominates instead — cache
  and expire aggressively.
- Implication: the **Coach tier at ~$25–40/mo** has a very healthy margin even
  at hundreds of analyses/mo. Batch jobs on spot workers; scale-to-zero when the
  queue is empty.

---

## 8. Privacy & retention (blocking for club sales — minors)

- Explicit consent captured at upload; store consent record with the job.
- Default retention: raw video **auto-deleted after N days**; keep derived
  metrics (no imagery) for progress history.
- Per-org data isolation (owner_id on every object); signed, expiring share URLs.
- Region pinning option for EU clubs (GDPR).

---

## 9. Migration path (incremental, no big-bang)

1. **Now:** local server + library + shareable report (this repo). ✔ prototype
2. Add a SQLite `jobs` table + a single background worker thread in the same
   process (async on one box, no infra). Convert `/api/ml_autodetect` to enqueue
   a job and return `job_id`.
3. Move video storage to S3/R2 + presigned uploads.
4. Split the worker onto a dedicated GPU VM; queue over Redis/SQS.
5. Autoscale workers on queue depth; add auth/seats/billing.

Each step is shippable and independently valuable.
