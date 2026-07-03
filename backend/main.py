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

import os
import shutil
import tempfile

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
from .schemas import (
    AnalysisReport,
    AuthResponse,
    EmailRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ResetPasswordRequest,
    SignupRequest,
    UserOut,
)

# Load backend/.env (SMTP creds, weights path, CORS origin) if present.
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

# Allowed video types + size guard.
ALLOWED_CONTENT = {"video/mp4", "video/quicktime", "video/x-m4v", "application/octet-stream"}
ALLOWED_EXT = {".mp4", ".mov", ".m4v"}
MAX_BYTES = 200 * 1024 * 1024  # 200 MB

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
        "emailConfigured": bool(os.getenv("SMTP_USER") and os.getenv("SMTP_PASSWORD")),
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


def current_user(creds: HTTPAuthorizationCredentials = Depends(_bearer)) -> UserOut:
    """Resolve the signed-in user from the Bearer token, or 401."""
    email = auth.verify_session_token(creds.credentials)
    row = auth.get_user_by_email(email) if email else None
    if not row:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")
    return UserOut(name=row["name"], email=row["email"])


@app.post("/api/auth/signup", response_model=AuthResponse, status_code=201,
          dependencies=[Depends(auth_rate_limit)])
def signup(req: SignupRequest) -> AuthResponse:
    try:
        user = auth.create_user(req.name, req.email, req.password)
    except auth.EmailTakenError:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    token = auth.make_session_token(user["email"])
    return AuthResponse(token=token, user=UserOut(**user))


@app.post("/api/auth/login", response_model=AuthResponse,
          dependencies=[Depends(auth_rate_limit)])
def login(req: LoginRequest) -> AuthResponse:
    user = auth.authenticate(req.email, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Incorrect email or password.")
    token = auth.make_session_token(user["email"])
    return AuthResponse(token=token, user=UserOut(**user))


@app.get("/api/auth/me", response_model=UserOut)
def me(user: UserOut = Depends(current_user)) -> UserOut:
    return user


@app.post("/api/auth/forgot-password", dependencies=[Depends(auth_rate_limit)])
def forgot_password(req: ForgotPasswordRequest, request: Request) -> dict:
    """Email a reset link if the account exists. Always returns 200 so the
    endpoint can't be used to probe which emails are registered."""
    user = auth.get_user_by_email(req.email)
    if user:
        token = auth.create_reset_token(user["email"])
        base = os.getenv("APP_BASE_URL", str(request.base_url)).rstrip("/")
        reset_url = f"{base}/reset-password?token={token}"
        try:
            send_reset_email(user["email"], reset_url)
        except EmailNotConfigured as e:
            raise HTTPException(status_code=503, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Failed to send email: {e}")
    return {"status": "ok", "message": "If that email is registered, a reset link is on its way."}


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
