"""
Authentication store + token crypto
-----------------------------------
A dependency-free auth layer built entirely on the Python standard library:

  * users are persisted in a small SQLite database (backend/data/swimettrics.db)
  * passwords are hashed with PBKDF2-HMAC-SHA256 + a per-user random salt
  * sessions are stateless HMAC-signed tokens (JWT-ish: base64(payload).sig)
  * password-reset uses single-use, time-limited random tokens

No third-party packages (no bcrypt/passlib/jose) so it runs with the base
requirements. `AUTH_SECRET` can be set in the environment; otherwise a random
secret is generated once and persisted next to the database so tokens survive
restarts.
"""
from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from typing import Optional

# --- storage locations ------------------------------------------------------
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "swimettrics.db")
_SECRET_FILE = os.path.join(DATA_DIR, ".auth_secret")

# --- tuning -----------------------------------------------------------------
_PBKDF2_ROUNDS = 200_000
SESSION_TTL_SECONDS = 7 * 24 * 3600      # 7 days
RESET_TTL_SECONDS = 3600                 # 1 hour


# ---------------------------------------------------------------------------
# secret
# ---------------------------------------------------------------------------
def _load_secret() -> bytes:
    env = os.getenv("AUTH_SECRET")
    if env:
        return env.encode("utf-8")
    if os.path.exists(_SECRET_FILE):
        with open(_SECRET_FILE, "r", encoding="utf-8") as fh:
            return fh.read().strip().encode("utf-8")
    generated = secrets.token_urlsafe(48)
    with open(_SECRET_FILE, "w", encoding="utf-8") as fh:
        fh.write(generated)
    return generated.encode("utf-8")


_SECRET = _load_secret()


# ---------------------------------------------------------------------------
# database
# ---------------------------------------------------------------------------
def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# Editable per-user profile columns (everything beyond auth essentials).
PROFILE_FIELDS = ("age", "stroke_specialty", "club", "location", "profile_image")

# All columns that init_db guarantees exist (with SQL type) — used both to
# create the table and to migrate older databases that predate a column.
_USER_COLUMNS = {
    "role": "TEXT NOT NULL DEFAULT 'swimmer'",
    "age": "INTEGER",
    "stroke_specialty": "TEXT",
    "club": "TEXT",
    "location": "TEXT",
    "profile_image": "TEXT",
    # Set at sign-up: the swimmer's uploaded video.
    "video_path": "TEXT",
    # 'pending' until an admin runs the analyzer, then 'analyzed'.
    "analysis_status": "TEXT NOT NULL DEFAULT 'pending'",
    # Analyzer output, saved per user (JSON strings; NULL until analyzed).
    "report_json": "TEXT",   # AnalysisReport
    "track_json": "TEXT",    # body-point overlay (per-frame keypoints)
}


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at REAL NOT NULL
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS reset_tokens (
                token TEXT PRIMARY KEY,
                email TEXT NOT NULL COLLATE NOCASE,
                expires_at REAL NOT NULL,
                used INTEGER NOT NULL DEFAULT 0
            )"""
        )
        # Migrate: add any user columns missing from an existing database.
        existing = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
        for col, decl in _USER_COLUMNS.items():
            if col not in existing:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col} {decl}")


init_db()


def _normalize_role(role: Optional[str]) -> str:
    """Two roles: 'admin' or 'swimmer'. Legacy 'user' rows read as 'swimmer'."""
    return "admin" if role == "admin" else "swimmer"


def row_to_user(row: sqlite3.Row) -> dict:
    """Serialise a user row into the dict shape the API returns (no secrets,
    no heavy JSON blobs — see get_analysis() for report/track)."""
    keys = row.keys()
    created = row["created_at"] if "created_at" in keys else 0.0
    signup_iso = _dt.datetime.utcfromtimestamp(created).isoformat() + "Z" if created else None
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": _normalize_role(row["role"] if "role" in keys else None),
        "age": row["age"],
        "strokeSpecialty": row["stroke_specialty"],
        "club": row["club"],
        "location": row["location"],
        "profileImage": row["profile_image"],
        "signupDate": signup_iso,
        "analysisStatus": (row["analysis_status"] if "analysis_status" in keys else "pending") or "pending",
        "hasVideo": bool("video_path" in keys and row["video_path"]),
    }


# ---------------------------------------------------------------------------
# password hashing
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${_PBKDF2_ROUNDS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt_hex, hash_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds)
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# session tokens (stateless, HMAC-signed)
# ---------------------------------------------------------------------------
def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_session_token(email: str) -> str:
    payload = {"sub": email.lower(), "exp": time.time() + SESSION_TTL_SECONDS}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64(hmac.new(_SECRET, body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_session_token(token: str) -> Optional[str]:
    """Return the email if the token is valid and unexpired, else None."""
    try:
        body, sig = token.split(".")
        expected = _b64(hmac.new(_SECRET, body.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(_unb64(body))
        if payload.get("exp", 0) < time.time():
            return None
        return payload.get("sub")
    except Exception:
        return None


# ---------------------------------------------------------------------------
# user operations
# ---------------------------------------------------------------------------
class EmailTakenError(Exception):
    """Raised when signing up with an email that already exists."""


def create_user(
    name: str,
    email: str,
    password: str,
    role: Optional[str] = None,
    video_path: Optional[str] = None,
) -> dict:
    email = email.strip().lower()
    with _connect() as conn:
        existing = conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            raise EmailTakenError(email)
        role = _normalize_role(role)
        conn.execute(
            "INSERT INTO users (name, email, password_hash, created_at, role, video_path, analysis_status) "
            "VALUES (?, ?, ?, ?, ?, ?, 'pending')",
            (name.strip(), email, hash_password(password), time.time(), role, video_path),
        )
    return get_profile(email)


def list_users() -> list:
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
    return [row_to_user(r) for r in rows]


def get_user_by_id(user_id: int) -> Optional[sqlite3.Row]:
    with _connect() as conn:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def set_role(email: str, role: str) -> Optional[dict]:
    if role not in ("swimmer", "admin"):
        raise ValueError(f"invalid role: {role!r}")
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE users SET role = ? WHERE email = ?", (role, email.strip().lower())
        )
        if cur.rowcount == 0:
            return None
    return get_profile(email)


def set_video(email: str, video_path: str) -> None:
    """Attach a (new) video to a user. A new video invalidates any prior
    analysis, so status resets to 'pending' and saved results are cleared."""
    with _connect() as conn:
        conn.execute(
            "UPDATE users SET video_path = ?, analysis_status = 'pending', "
            "report_json = NULL, track_json = NULL WHERE email = ?",
            (video_path, email.strip().lower()),
        )


def get_video_path(email: str) -> Optional[str]:
    row = get_user_by_email(email)
    return row["video_path"] if row and "video_path" in row.keys() else None


def save_analysis(email: str, report: Optional[dict], track: Optional[dict]) -> None:
    """Attach analyzer output to a user and mark them analyzed."""
    with _connect() as conn:
        conn.execute(
            "UPDATE users SET report_json = ?, track_json = ?, analysis_status = 'analyzed' "
            "WHERE email = ?",
            (
                json.dumps(report) if report is not None else None,
                json.dumps(track) if track is not None else None,
                email.strip().lower(),
            ),
        )


def get_analysis(email: str) -> dict:
    """Return {report, track} for a user (parsed JSON, or None each)."""
    row = get_user_by_email(email)
    if not row:
        return {"report": None, "track": None}
    keys = row.keys()
    rep = row["report_json"] if "report_json" in keys else None
    trk = row["track_json"] if "track_json" in keys else None
    return {
        "report": json.loads(rep) if rep else None,
        "track": json.loads(trk) if trk else None,
    }


def get_user_by_email(email: str) -> Optional[sqlite3.Row]:
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
        ).fetchone()


def authenticate(email: str, password: str) -> Optional[dict]:
    row = get_user_by_email(email)
    if row and verify_password(password, row["password_hash"]):
        return {"name": row["name"], "email": row["email"]}
    return None


def update_password(email: str, new_password: str) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE email = ?",
            (hash_password(new_password), email.strip().lower()),
        )


def get_profile(email: str) -> Optional[dict]:
    row = get_user_by_email(email)
    return row_to_user(row) if row else None


# Map API (camelCase) profile keys to their DB columns.
_PROFILE_COLUMN = {
    "name": "name",
    "age": "age",
    "strokeSpecialty": "stroke_specialty",
    "club": "club",
    "location": "location",
    "profileImage": "profile_image",
}


def update_profile(email: str, fields: dict) -> Optional[dict]:
    """Update the given profile fields for a user (only known keys, non-None).
    Returns the updated user dict, or None if the user doesn't exist."""
    sets, values = [], []
    for key, col in _PROFILE_COLUMN.items():
        if key in fields and fields[key] is not None:
            sets.append(f"{col} = ?")
            values.append(fields[key])
    if sets:
        values.append(email.strip().lower())
        with _connect() as conn:
            cur = conn.execute(
                f"UPDATE users SET {', '.join(sets)} WHERE email = ?", values
            )
            if cur.rowcount == 0:
                return None
    return get_profile(email)


# ---------------------------------------------------------------------------
# password-reset tokens (single-use, time-limited)
# ---------------------------------------------------------------------------
def create_reset_token(email: str) -> str:
    token = secrets.token_urlsafe(32)
    with _connect() as conn:
        conn.execute(
            "INSERT INTO reset_tokens (token, email, expires_at, used) VALUES (?, ?, ?, 0)",
            (token, email.strip().lower(), time.time() + RESET_TTL_SECONDS),
        )
    return token


def consume_reset_token(token: str) -> Optional[str]:
    """Validate + burn a reset token. Returns the email if valid, else None."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM reset_tokens WHERE token = ?", (token,)
        ).fetchone()
        if not row or row["used"] or row["expires_at"] < time.time():
            return None
        conn.execute("UPDATE reset_tokens SET used = 1 WHERE token = ?", (token,))
        return row["email"]
