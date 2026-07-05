"""
Swimettrics API
===============
FastAPI service that runs an uploaded swim video through the trained finswim
pose pipeline and returns a structured technique report as JSON.

Run (from the swimAi/ directory):
    uvicorn backend.main:app --reload

Endpoints:
    GET  /api/health          liveness + whether email is configured
    POST /api/analyze         multipart video upload -> AnalysisReport
    POST /api/analyze/email   { email, report } -> emails the report
"""
from __future__ import annotations

import logging
import os
import shutil
import tempfile
import threading
import time
import urllib.request

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles

from . import auth
from .emailer import EmailNotConfigured, send_report_email, send_reset_email
from .pipeline import ALLOW_DEMO, DEFAULT_WEIGHTS, analyze_video_file
from .ratelimit import RateLimiter, retry_after_seconds
from .tracking import run_tracking
from .schemas import (
    AdminUserUpdate,
    AnalysisReport,
    AuthResponse,
    EmailRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdate,
    ResetPasswordRequest,
    SignupRequest,
    UserDetail,
    UserOut,
)

# Load backend/.env (SMTP creds, weights path, CORS origin) if present.
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

logger = logging.getLogger("swimettrics")

# Values shipped in .env.example / the generated .env — treated as "not set" so
# a half-filled .env doesn't look configured and trigger failing SMTP sends.
_SMTP_PLACEHOLDERS = {
    "", "your.email@gmail.com", "xxxxxxxxxxxxxxxx", "your16charapppassword",
}


def _email_configured() -> bool:
    user = (os.getenv("SMTP_USER") or "").strip()
    password = (os.getenv("SMTP_PASSWORD") or "").strip()
    return (
        bool(user) and bool(password)
        and user not in _SMTP_PLACEHOLDERS
        and password not in _SMTP_PLACEHOLDERS
    )


# Secret admin sign-up code — validated SERVER-SIDE ONLY. Never sent to or
# checked in the frontend, so it never appears in the JS bundle. A blank/unset
# env value falls back to the default (getenv returns "" when the key exists).
ADMIN_SIGNUP_CODE = (os.getenv("ADMIN_SIGNUP_CODE") or "").strip() or "ADMIN!@"

# Allowed video types + size guard.
ALLOWED_CONTENT = {"video/mp4", "video/quicktime", "video/x-m4v", "application/octet-stream"}
ALLOWED_EXT = {".mp4", ".mov", ".m4v"}
MAX_BYTES = 200 * 1024 * 1024  # 200 MB

# Where uploaded sign-up videos are stored (git-ignored via backend/.gitignore).
VIDEO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "videos")
os.makedirs(VIDEO_DIR, exist_ok=True)

app = FastAPI(title="Swimettrics API", version="1.0.0")

_cors_origin = os.getenv("CORS_ORIGIN", "http://localhost:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _cors_origin.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Warm-up / keep-alive
# ---------------------------------------------------------------------------
def _prewarm_model() -> None:
    """Load the pose model + run one dummy inference so the first real
    /api/analyze or /api/track isn't slowed by a multi-second cold start.
    No-op when weights/ultralytics are absent."""
    try:
        from race.track_overlay import prewarm
        if prewarm(DEFAULT_WEIGHTS):
            logger.info("Pose model pre-warmed (%s).", DEFAULT_WEIGHTS)
    except Exception as e:  # never let warm-up crash startup
        logger.warning("Model pre-warm skipped: %s", e)


def _keepalive_loop(url: str, interval: int) -> None:
    while True:
        time.sleep(interval)
        try:
            urllib.request.urlopen(url, timeout=10).read(64)
        except Exception:
            pass  # transient network errors are fine; try again next cycle


@app.on_event("startup")
def _start_background_workers() -> None:
    # 1) Warm the ML model in the background (doesn't block serving).
    threading.Thread(target=_prewarm_model, daemon=True, name="prewarm").start()

    # 2) Optional self-pinger. Set KEEPALIVE_URL to a URL this instance should
    #    hit periodically. NOTE: a single free-tier instance can't keep *itself*
    #    awake (it's asleep when idle) — use an external pinger for that (see
    #    README). This is for cross-pinging a second instance, or platforms
    #    where an internal heartbeat helps.
    url = os.getenv("KEEPALIVE_URL", "").strip()
    if url:
        interval = max(60, int(os.getenv("KEEPALIVE_INTERVAL", "600")))
        threading.Thread(
            target=_keepalive_loop, args=(url, interval), daemon=True, name="keepalive"
        ).start()
        logger.info("Keep-alive pinger enabled: %s every %ss", url, interval)


@app.get("/api/ping")
def ping() -> dict:
    """Ultra-light liveness probe for uptime pingers — no DB, no work."""
    return {"ok": True}


# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------
# Protects the token/compute-heavy analyze endpoints (video pose + optional LLM
# coaching) and throttles auth brute-forcing. Limits are per signed-in user, or
# per client IP for anonymous callers. Tune or disable via env:
#     RATE_LIMIT_ENABLED=0            # turn the limiter off entirely
#     RATE_LIMIT_ANALYZE=5/minute,50/day
#     RATE_LIMIT_AUTH=10/minute,100/hour
#     TRUST_PROXY=1                   # read client IP from X-Forwarded-For
#                                       (ONLY behind a trusted reverse proxy)
_RL_ON = os.getenv("RATE_LIMIT_ENABLED", "1").strip().lower() not in ("0", "false", "no")
_TRUST_PROXY = os.getenv("TRUST_PROXY", "0").strip().lower() in ("1", "true", "yes")
_analyze_limiter = RateLimiter(
    os.getenv("RATE_LIMIT_ANALYZE", "5/minute,50/day") if _RL_ON else "", name="analyze")
_auth_limiter = RateLimiter(
    os.getenv("RATE_LIMIT_AUTH", "10/minute,100/hour") if _RL_ON else "", name="auth")


def _client_ip(request: Request) -> str:
    # X-Forwarded-For is client-controlled unless a trusted proxy sets it, so we
    # only honour it when TRUST_PROXY is on — otherwise a caller could spoof the
    # header to get a fresh bucket per request.
    if _TRUST_PROXY:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _rate_key(request: Request) -> str:
    """Identify the caller: the signed-in user if the bearer token is valid,
    else the client IP. Keying by user first stops someone dodging their limit
    by dropping the Authorization header."""
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        email = auth.verify_session_token(header[7:].strip())
        if email:
            return f"user:{email}"
    return f"ip:{_client_ip(request)}"


def _enforce(limiter: RateLimiter, request: Request) -> None:
    if not limiter.enabled:
        return
    wait = limiter.hit(f"{limiter.name}:{_rate_key(request)}")
    if wait is not None:
        seconds = retry_after_seconds(wait)
        raise HTTPException(
            status_code=429,
            detail=f"Too many requests — please wait {seconds}s and try again.",
            headers={"Retry-After": str(seconds)},
        )


def analyze_rate_limit(request: Request) -> None:
    """Dependency: throttle the expensive analyze/email endpoints."""
    _enforce(_analyze_limiter, request)


def auth_rate_limit(request: Request) -> None:
    """Dependency: throttle auth endpoints to blunt brute-force / abuse."""
    _enforce(_auth_limiter, request)


@app.get("/api/health")
def health() -> dict:
    weights_ok = os.path.exists(DEFAULT_WEIGHTS)
    return {
        "status": "ok",
        "emailConfigured": _email_configured(),
        "weightsAvailable": weights_ok,
        # True when uploads return a labelled demo report instead of real analysis.
        "demoMode": (not weights_ok) and ALLOW_DEMO,
        "rateLimit": {
            "enabled": _analyze_limiter.enabled or _auth_limiter.enabled,
            "analyze": os.getenv("RATE_LIMIT_ANALYZE", "5/minute,50/day") if _RL_ON else None,
            "auth": os.getenv("RATE_LIMIT_AUTH", "10/minute,100/hour") if _RL_ON else None,
        },
    }


@app.post("/api/analyze", response_model=AnalysisReport,
          dependencies=[Depends(analyze_rate_limit)])
async def analyze(
    video: UploadFile = File(...),
    sampleEvery: int = Form(2),
    maxFrames: int | None = Form(None),
) -> AnalysisReport:
    """Accept a video upload, run the pipeline, return the structured report."""
    ext = os.path.splitext(video.filename or "")[1].lower()
    if ext not in ALLOWED_EXT and video.content_type not in ALLOWED_CONTENT:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type '{video.content_type or ext}'. Upload an .mp4 or .mov.",
        )

    tmp_path = None
    try:
        # Persist the upload to a temp file the ML pipeline can read.
        fd, tmp_path = tempfile.mkstemp(suffix=ext or ".mp4")
        with os.fdopen(fd, "wb") as out:
            shutil.copyfileobj(video.file, out, length=1024 * 1024)

        if os.path.getsize(tmp_path) == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        if os.path.getsize(tmp_path) > MAX_BYTES:
            raise HTTPException(status_code=413, detail="Video exceeds the 200 MB limit.")

        report = analyze_video_file(
            tmp_path,
            sample_every=max(1, sampleEvery),
            max_frames=maxFrames,
        )
        return AnalysisReport(**report)

    except FileNotFoundError as e:
        # Missing weights file is a server-config problem, not the user's fault.
        raise HTTPException(
            status_code=503,
            detail=f"Analyzer not ready: {e}. Set FINSWIM_WEIGHTS to your trained best.pt.",
        )
    except RuntimeError as e:
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.post("/api/track")
async def track(
    video: UploadFile = File(...),
    sampleEvery: int = Form(2),
) -> dict:
    """Run pose tracking on an uploaded video and return per-frame keypoint data
    for the body-part / skeleton overlay. Falls back to a demo overlay when no
    trained weights are present, so points still render."""
    ext = os.path.splitext(video.filename or "")[1].lower()
    if ext not in ALLOWED_EXT and video.content_type not in ALLOWED_CONTENT:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type '{video.content_type or ext}'. Upload an .mp4 or .mov.",
        )
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(suffix=ext or ".mp4")
        with os.fdopen(fd, "wb") as out:
            shutil.copyfileobj(video.file, out, length=1024 * 1024)
        if os.path.getsize(tmp_path) == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        if os.path.getsize(tmp_path) > MAX_BYTES:
            raise HTTPException(status_code=413, detail="Video exceeds the 200 MB limit.")
        return run_tracking(tmp_path, sample_every=max(1, sampleEvery))
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=f"Tracker not ready: {e}.")
    except RuntimeError as e:
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.post("/api/analyze/email", dependencies=[Depends(analyze_rate_limit)])
def analyze_email(req: EmailRequest) -> dict:
    """Email an already-computed report to the given address."""
    try:
        send_report_email(req.email, req.report.model_dump())
    except EmailNotConfigured as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:  # smtplib auth/connection errors
        raise HTTPException(status_code=502, detail=f"Failed to send email: {e}")
    return {"status": "sent", "email": req.email}


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
_bearer = HTTPBearer(auto_error=True)


def _user_out(email: str) -> UserOut:
    row = auth.get_user_by_email(email)
    if not row:
        raise HTTPException(status_code=404, detail="User not found.")
    return UserOut(**auth.row_to_user(row))


def _user_detail(email: str) -> UserDetail:
    """Full user + their saved analyzer output (report + body-point overlay)."""
    row = auth.get_user_by_email(email)
    if not row:
        raise HTTPException(status_code=404, detail="User not found.")
    analysis = auth.get_analysis(email)
    return UserDetail(**auth.row_to_user(row), report=analysis["report"], track=analysis["track"])


def current_user(creds: HTTPAuthorizationCredentials = Depends(_bearer)) -> UserOut:
    """Resolve the signed-in user from the Bearer token, or 401."""
    email = auth.verify_session_token(creds.credentials)
    row = auth.get_user_by_email(email) if email else None
    if not row:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")
    return UserOut(**auth.row_to_user(row))


def _video_abs(name_or_path: str) -> str:
    """Resolve a stored video reference to an absolute path under VIDEO_DIR."""
    if os.path.isabs(name_or_path):
        return name_or_path
    return os.path.join(VIDEO_DIR, os.path.basename(name_or_path))


def _store_video(video: UploadFile) -> str:
    """Validate + persist a swimmer's video; return the stored filename."""
    ext = os.path.splitext(video.filename or "")[1].lower()
    if ext not in ALLOWED_EXT and video.content_type not in ALLOWED_CONTENT:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported video type '{video.content_type or ext}'. Upload an .mp4 or .mov.",
        )
    import uuid
    filename = f"{uuid.uuid4().hex}{ext or '.mp4'}"
    dest = os.path.join(VIDEO_DIR, filename)
    with open(dest, "wb") as out:
        shutil.copyfileobj(video.file, out, length=1024 * 1024)
    size = os.path.getsize(dest)
    if size == 0:
        os.remove(dest)
        raise HTTPException(status_code=400, detail="The uploaded video is empty.")
    if size > MAX_BYTES:
        os.remove(dest)
        raise HTTPException(status_code=413, detail="Video exceeds the 200 MB limit.")
    return filename


@app.post("/api/auth/signup", response_model=AuthResponse, status_code=201,
          dependencies=[Depends(auth_rate_limit)])
def signup(req: SignupRequest) -> AuthResponse:
    """Register an account (no video here — swimmers upload their video after
    signing in). Role is decided SERVER-SIDE: an account becomes an admin only
    if the client asked for 'admin' AND supplied the exact secret code. A
    wrong/missing code is NOT an error — the account is silently created as a
    normal swimmer."""
    resolved_role = (
        "admin" if (req.role == "admin" and req.adminCode == ADMIN_SIGNUP_CODE) else "swimmer"
    )
    try:
        user = auth.create_user(req.name, req.email, req.password, role=resolved_role)
    except auth.EmailTakenError:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    token = auth.make_session_token(user["email"])
    return AuthResponse(token=token, user=_user_out(user["email"]))


@app.post("/api/auth/login", response_model=AuthResponse,
          dependencies=[Depends(auth_rate_limit)])
def login(req: LoginRequest) -> AuthResponse:
    user = auth.authenticate(req.email, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Incorrect email or password.")
    token = auth.make_session_token(user["email"])
    return AuthResponse(token=token, user=_user_out(user["email"]))


@app.get("/api/auth/me", response_model=UserOut)
def me(user: UserOut = Depends(current_user)) -> UserOut:
    return user


@app.get("/api/profile", response_model=UserDetail)
def get_profile(user: UserOut = Depends(current_user)) -> UserDetail:
    """The signed-in user's own profile + any saved analysis results."""
    return _user_detail(user.email)


@app.put("/api/profile", response_model=UserDetail)
def update_profile(update: ProfileUpdate, user: UserOut = Depends(current_user)) -> UserDetail:
    """Update the signed-in user's own profile (profile fields only)."""
    auth.update_profile(user.email, update.model_dump(exclude_unset=True))
    return _user_detail(user.email)


@app.post("/api/profile/video", response_model=UserDetail)
async def upload_my_video(
    video: UploadFile = File(...), user: UserOut = Depends(current_user)
) -> UserDetail:
    """Publish/replace the signed-in SWIMMER's video. Swimmer role only —
    admins don't upload swim videos. Replacing a video clears any prior
    analysis (status returns to 'pending')."""
    if user.role != "swimmer":
        raise HTTPException(status_code=403, detail="Only swimmers can upload a swim video.")
    filename = _store_video(video)
    old = auth.get_video_path(user.email)
    auth.set_video(user.email, filename)
    if old and os.path.basename(old) != filename:
        try:
            os.remove(_video_abs(old))
        except OSError:
            pass
    return _user_detail(user.email)


@app.get("/api/media/video/{user_id}")
def get_user_video(user_id: int, token: str):
    """Stream a user's sign-up video. Access is the owner or any admin. The
    session token is passed as a query param because <video src> can't send an
    Authorization header."""
    email = auth.verify_session_token(token)
    requester = auth.get_user_by_email(email) if email else None
    if not requester:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")
    is_admin = auth._normalize_role(requester["role"]) == "admin"
    if not is_admin and requester["id"] != user_id:
        raise HTTPException(status_code=403, detail="Not allowed.")
    target = auth.get_user_by_id(user_id)
    if not target or not target["video_path"]:
        raise HTTPException(status_code=404, detail="No video for this user.")
    path = _video_abs(target["video_path"])
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Video file missing.")
    return FileResponse(path)


# ---------------------------------------------------------------------------
# Admin — role-gated user management (enforced server-side, not just hidden UI)
# ---------------------------------------------------------------------------
def require_admin(user: UserOut = Depends(current_user)) -> UserOut:
    """Authorization guard: 403 unless the signed-in user is an admin."""
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required.")
    return user


@app.get("/api/admin/users", response_model=list[UserOut])
def admin_list_users(_admin: UserOut = Depends(require_admin)) -> list[UserOut]:
    return [UserOut(**u) for u in auth.list_users()]


@app.get("/api/admin/users/{user_id}", response_model=UserDetail)
def admin_get_user(user_id: int, _admin: UserOut = Depends(require_admin)) -> UserDetail:
    row = auth.get_user_by_id(user_id)
    if not row:
        raise HTTPException(status_code=404, detail="User not found.")
    return _user_detail(row["email"])


@app.put("/api/admin/users/{user_id}", response_model=UserDetail)
def admin_update_user(
    user_id: int, update: AdminUserUpdate, _admin: UserOut = Depends(require_admin)
) -> UserDetail:
    row = auth.get_user_by_id(user_id)
    if not row:
        raise HTTPException(status_code=404, detail="User not found.")
    auth.update_profile(row["email"], update.model_dump(exclude_unset=True))
    return _user_detail(row["email"])


@app.post("/api/admin/users/{user_id}/analyze", response_model=UserDetail)
def admin_analyze_user(user_id: int, _admin: UserOut = Depends(require_admin)) -> UserDetail:
    """Run the swimmer's stored video through the analysis + body-point pipeline
    and save the results to their account. Admin-only."""
    row = auth.get_user_by_id(user_id)
    if not row:
        raise HTTPException(status_code=404, detail="User not found.")
    if not row["video_path"]:
        raise HTTPException(status_code=409, detail="This swimmer has no uploaded video.")
    path = _video_abs(row["video_path"])
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Video file missing on server.")
    try:
        report = analyze_video_file(path)
        track = run_tracking(path)
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=f"Analyzer not ready: {e}.")
    except RuntimeError as e:
        raise HTTPException(status_code=422, detail=str(e))
    auth.save_analysis(row["email"], report, track)
    return _user_detail(row["email"])


@app.post("/api/auth/forgot-password", dependencies=[Depends(auth_rate_limit)])
def forgot_password(req: ForgotPasswordRequest, request: Request) -> dict:
    """Email a reset link if the account exists. Always returns 200 so the
    endpoint can't be used to probe which emails are registered.

    If SMTP isn't configured, we don't fail — the reset link is logged
    server-side and returned in the response so the flow is still completable
    locally (dev fallback). With SMTP configured, the link is emailed and never
    exposed in the response."""
    user = auth.get_user_by_email(req.email)
    resp = {"status": "ok", "message": "If that email is registered, a reset link is on its way."}
    if user:
        token = auth.create_reset_token(user["email"])
        base = os.getenv("APP_BASE_URL", str(request.base_url)).rstrip("/")
        reset_url = f"{base}/reset-password?token={token}"
        if _email_configured():
            try:
                send_reset_email(user["email"], reset_url)
            except EmailNotConfigured as e:
                # Shouldn't happen given the check above, but stay defensive.
                logger.warning("Reset link for %s (email send unavailable): %s", user["email"], reset_url)
                resp["devResetUrl"] = reset_url
                resp["message"] = str(e)
            except Exception as e:
                raise HTTPException(status_code=502, detail=f"Failed to send email: {e}")
        else:
            logger.warning(
                "Password reset requested for %s but SMTP is not configured. "
                "Reset link: %s", user["email"], reset_url,
            )
            resp["devResetUrl"] = reset_url
            resp["message"] = "Email isn't set up on this server — use the reset link below."
    return resp


@app.post("/api/auth/reset-password", response_model=AuthResponse,
          dependencies=[Depends(auth_rate_limit)])
def reset_password(req: ResetPasswordRequest) -> AuthResponse:
    email = auth.consume_reset_token(req.token)
    if not email:
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired.")
    auth.update_password(email, req.password)
    row = auth.get_user_by_email(email)
    token = auth.make_session_token(email)
    return AuthResponse(token=token, user=UserOut(name=row["name"], email=row["email"]))


# ---------------------------------------------------------------------------
# Serve the built React frontend (single-origin deployment)
# ---------------------------------------------------------------------------
# swimAi/swimettrics/dist — present after `npm run build`. Mounting it here lets
# `uvicorn backend.main:app` serve the whole app (UI + API) from one process.
_DIST = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "swimettrics", "dist"
)

if os.path.isdir(_DIST):
    _assets = os.path.join(_DIST, "assets")
    if os.path.isdir(_assets):
        app.mount("/assets", StaticFiles(directory=_assets), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        """Serve static files when they exist, else index.html so client-side
        routing (React Router) works on deep links / refreshes. API paths are
        excluded so unknown /api/* routes still 404 as JSON."""
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = os.path.join(_DIST, full_path)
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(_DIST, "index.html"))
