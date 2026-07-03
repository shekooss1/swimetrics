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


init_db()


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


def create_user(name: str, email: str, password: str) -> dict:
    email = email.strip().lower()
    with _connect() as conn:
        existing = conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            raise EmailTakenError(email)
        conn.execute(
            "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (name.strip(), email, hash_password(password), time.time()),
        )
    return {"name": name.strip(), "email": email}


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
