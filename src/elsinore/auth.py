"""Local account and persistent server-side session storage for the panel."""

import base64
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from . import config

SESSION_DAYS = 30
SESSION_MAX_AGE = SESSION_DAYS * 24 * 60 * 60
SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 3
SCRYPT_MAXMEM = 64 * 1024 * 1024
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
DATABASE = config.CACHE / "panel-auth.sqlite3"
COOKIE_SECURE = os.getenv("AUTH_COOKIE_SECURE", "").strip().lower() in {"1", "true", "yes"}
SESSION_COOKIE = "__Host-elsinore_session" if COOKIE_SECURE else "elsinore_session"


class AuthError(ValueError):
    """An expected user-facing authentication error."""


def _now() -> datetime:
    return datetime.now(UTC)


def _stamp(value: datetime | None = None) -> str:
    return (value or _now()).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def _connect():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize() -> None:
    with _connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY,
                token_hash TEXT NOT NULL UNIQUE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                user_agent TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS sessions_user_id_idx ON sessions(user_id);
            CREATE INDEX IF NOT EXISTS sessions_expires_at_idx ON sessions(expires_at);
            """
        )
        db.execute("DELETE FROM sessions WHERE expires_at <= ?", (_stamp(),))
    try:
        DATABASE.chmod(0o600)
    except OSError:
        pass


def _user(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "created_at": row["created_at"],
    }


def _password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        maxmem=SCRYPT_MAXMEM,
        dklen=32,
    )
    return "scrypt${}${}${}${}${}".format(
        SCRYPT_N,
        SCRYPT_R,
        SCRYPT_P,
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(digest).decode("ascii"),
    )


def _password_matches(password: str, encoded: str | None) -> bool:
    if encoded is None:
        salt = bytes(16)
        expected = bytes(32)
        params = (SCRYPT_N, SCRYPT_R, SCRYPT_P)
    else:
        try:
            algorithm, n, r, p, salt_value, expected_value = encoded.split("$", 5)
            if algorithm != "scrypt":
                return False
            params = (int(n), int(r), int(p))
            salt = base64.urlsafe_b64decode(salt_value.encode("ascii"))
            expected = base64.urlsafe_b64decode(expected_value.encode("ascii"))
        except (ValueError, TypeError):
            return False
    actual = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=params[0],
        r=params[1],
        p=params[2],
        maxmem=SCRYPT_MAXMEM,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


def register(name: str, email: str, password: str) -> dict:
    clean_name = " ".join(name.split())
    clean_email = email.strip().lower()
    if not clean_name or len(clean_name) > 100:
        raise AuthError("Enter your name (up to 100 characters).")
    if not EMAIL_RE.fullmatch(clean_email) or len(clean_email) > 254:
        raise AuthError("Enter a valid email address.")
    if len(password) < 12:
        raise AuthError("Use a password with at least 12 characters.")
    if len(password) > 1024:
        raise AuthError("Password is too long.")
    password_hash = _password_hash(password)
    try:
        with _connect() as db:
            cursor = db.execute(
                "INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
                (clean_name, clean_email, password_hash, _stamp()),
            )
            row = db.execute("SELECT * FROM users WHERE id=?", (cursor.lastrowid,)).fetchone()
            return _user(row)
    except sqlite3.IntegrityError as exc:
        raise AuthError("Could not create an account with those details.") from exc


def authenticate(email: str, password: str) -> dict | None:
    clean_email = email.strip().lower()
    if len(password) > 1024:
        return None
    with _connect() as db:
        row = db.execute("SELECT * FROM users WHERE email=?", (clean_email,)).fetchone()
    if not _password_matches(password, row["password_hash"] if row else None):
        return None
    return _user(row)


def create_session(user_id: int, user_agent: str = "") -> tuple[str, int]:
    token = secrets.token_urlsafe(32)
    now = _now()
    with _connect() as db:
        cursor = db.execute(
            "INSERT INTO sessions(token_hash,user_id,user_agent,created_at,last_seen_at,expires_at) VALUES(?,?,?,?,?,?)",
            (
                hashlib.sha256(token.encode("ascii")).hexdigest(),
                user_id,
                user_agent[:256],
                _stamp(now),
                _stamp(now),
                _stamp(now + timedelta(days=SESSION_DAYS)),
            ),
        )
        return token, int(cursor.lastrowid)


def get_session(token: str | None) -> tuple[dict, dict] | None:
    if not token or len(token) > 128:
        return None
    token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
    now = _stamp()
    with _connect() as db:
        row = db.execute(
            "SELECT s.*, u.id AS account_id, u.name, u.email, u.created_at AS user_created_at "
            "FROM sessions s JOIN users u ON u.id=s.user_id "
            "WHERE s.token_hash=? AND s.expires_at>?",
            (token_hash, now),
        ).fetchone()
        if row is None:
            return None
        db.execute("UPDATE sessions SET last_seen_at=? WHERE id=?", (now, row["id"]))
    user = {
        "id": row["account_id"],
        "name": row["name"],
        "email": row["email"],
        "created_at": row["user_created_at"],
    }
    session = {
        "id": row["id"],
        "created_at": row["created_at"],
        "last_seen_at": now,
        "expires_at": row["expires_at"],
    }
    return user, session


def list_sessions(user_id: int, current_session_id: int) -> list[dict]:
    now = _stamp()
    with _connect() as db:
        rows = db.execute(
            "SELECT id,user_agent,created_at,last_seen_at,expires_at FROM sessions "
            "WHERE user_id=? AND expires_at>? ORDER BY last_seen_at DESC",
            (user_id, now),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "user_agent": row["user_agent"],
            "created_at": row["created_at"],
            "last_seen_at": row["last_seen_at"],
            "expires_at": row["expires_at"],
            "current": row["id"] == current_session_id,
        }
        for row in rows
    ]


def revoke_session(user_id: int, session_id: int) -> bool:
    with _connect() as db:
        cursor = db.execute("DELETE FROM sessions WHERE user_id=? AND id=?", (user_id, session_id))
        return cursor.rowcount > 0


def revoke_other_sessions(user_id: int, keep_session_id: int) -> int:
    with _connect() as db:
        cursor = db.execute(
            "DELETE FROM sessions WHERE user_id=? AND id<>?",
            (user_id, keep_session_id),
        )
        return cursor.rowcount


def revoke_token(token: str | None) -> None:
    if not token or len(token) > 128:
        return
    digest = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
    with _connect() as db:
        db.execute("DELETE FROM sessions WHERE token_hash=?", (digest,))
