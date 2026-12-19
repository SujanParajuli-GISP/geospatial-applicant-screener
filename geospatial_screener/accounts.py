"""User accounts: registration, sign-in, recovery, consent, export and deletion.

Design goals (see docs/SECURITY_PRIVACY.md):
  * Store as little as possible. Applicant files and resume text are NEVER written to this database.
  * Passwords are hashed with scrypt (per-user random salt); plain passwords are never stored or logged.
  * Sign-in is throttled per account (lockout after repeated failures) and responses do not reveal whether an
    e-mail address is registered.
  * Every account keeps a consent record (policy version + timestamp) and can export or delete all of its data.
  * Standard library only, so it is testable without Streamlit.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

POLICY_VERSION = "2026-12"
ROLES = ("employer", "applicant")
MAX_FAILS = 5
LOCK_MINUTES = 15
MIN_PASSWORD = 10
SCRYPT = dict(n=2 ** 14, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)

_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_COMMON = {"password", "password1", "password123", "1234567890", "qwertyuiop", "letmein123", "iloveyou12", "welcome123",
           "admin12345", "changeme123", "geospatial1", "geospatial123", "gis1234567"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  full_name TEXT NOT NULL,
  organization TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL CHECK(role IN ('employer','applicant')),
  pw_hash TEXT NOT NULL,
  recovery_hash TEXT NOT NULL,
  created_at TEXT NOT NULL,
  last_login TEXT,
  failed_logins INTEGER NOT NULL DEFAULT 0,
  locked_until TEXT,
  consent_version TEXT NOT NULL,
  consent_at TEXT NOT NULL,
  marketing_ok INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS assessments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  role_title TEXT NOT NULL,
  score REAL NOT NULL,
  decision TEXT NOT NULL,
  areas_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS progress(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  item_id TEXT NOT NULL,
  done_at TEXT NOT NULL,
  PRIMARY KEY(user_id, item_id)
);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL,
  user_ref TEXT NOT NULL,
  event TEXT NOT NULL
);
"""


class AccountError(ValueError):
    """A problem the user can fix; the message is safe to show."""


def db_path() -> Path:
    return Path(os.environ.get("SCREENER_DB", "data/accounts.db"))


@contextmanager
def connect(path: Path | None = None):
    p = Path(path) if path else db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    try:
        yield con
    finally:
        # Commit even when the caller raises AccountError: failed-login counters and audit rows MUST persist,
        # otherwise lockout would never trigger. Every writer here performs single, self-contained statements.
        con.commit()
        con.close()


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def _iso(t: dt.datetime) -> str:
    return t.isoformat()


def hash_secret(secret: str) -> str:
    salt = os.urandom(16)
    key = hashlib.scrypt(secret.encode("utf-8"), salt=salt, **SCRYPT)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(key).decode()


def verify_secret(secret: str, stored: str) -> bool:
    try:
        scheme, salt_b64, key_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        key = hashlib.scrypt(secret.encode("utf-8"), salt=base64.b64decode(salt_b64), **SCRYPT)
        return hmac.compare_digest(key, base64.b64decode(key_b64))
    except Exception:
        return False


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def check_password(password: str, email: str = "", name: str = "") -> None:
    """Raise AccountError describing the first problem found."""
    if len(password) < MIN_PASSWORD:
        raise AccountError(f"Use at least {MIN_PASSWORD} characters. A short phrase of several words works well.")
    if len(password) > 200:
        raise AccountError("That password is too long (200 characters maximum).")
    low = password.lower()
    if low in _COMMON or len(set(low)) < 4:
        raise AccountError("That password is too easy to guess. Try a longer phrase.")
    local = normalize_email(email).split("@")[0]
    if local and len(local) >= 4 and local in low:
        raise AccountError("Do not include your e-mail name in the password.")
    if sum([bool(re.search(p, password)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]")]) < 2 and len(password) < 14:
        raise AccountError("Mix at least two kinds of characters (letters, capitals, digits, symbols) or use 14+ characters.")


def _new_recovery_code() -> str:
    raw = secrets.token_hex(6).upper()
    return "-".join(raw[i:i + 4] for i in range(0, 12, 4))


def _audit(con, ref: str, event: str) -> None:
    con.execute("INSERT INTO audit(at,user_ref,event) VALUES(?,?,?)", (_iso(_now()), ref, event))


def _ref(user_id: int | None) -> str:
    return f"user:{user_id}" if user_id else "anonymous"


def _public(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "email": row["email"], "name": row["full_name"], "organization": row["organization"],
            "role": row["role"], "created_at": row["created_at"], "last_login": row["last_login"],
            "consent_version": row["consent_version"], "consent_at": row["consent_at"], "marketing_ok": bool(row["marketing_ok"])}


def register(email: str, password: str, name: str, role: str, *, organization: str = "", consent: bool = False,
             marketing_ok: bool = False, path: Path | None = None) -> tuple[dict, str]:
    """Create an account. Returns (user, recovery_code). The recovery code is shown once and only its hash is kept."""
    email = normalize_email(email)
    name = " ".join((name or "").split())
    organization = " ".join((organization or "").split())
    if role not in ROLES:
        raise AccountError("Choose whether you are hiring or looking for a job.")
    if not _EMAIL.match(email) or len(email) > 254:
        raise AccountError("Enter a valid e-mail address.")
    if len(name) < 2 or len(name) > 120:
        raise AccountError("Enter your name (2 to 120 characters).")
    if role == "employer" and len(organization) < 2:
        raise AccountError("Enter your organization name.")
    if not consent:
        raise AccountError("Please accept the Privacy Notice and Terms to create an account.")
    check_password(password, email, name)
    code = _new_recovery_code()
    with connect(path) as con:
        if con.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            _audit(con, "anonymous", "register_duplicate")
            raise AccountError("We could not create that account. If you already registered, sign in or use account recovery.")
        cur = con.execute(
            "INSERT INTO users(email,full_name,organization,role,pw_hash,recovery_hash,created_at,consent_version,consent_at,marketing_ok)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (email, name, organization[:160], role, hash_secret(password), hash_secret(code), _iso(_now()),
             POLICY_VERSION, _iso(_now()), int(marketing_ok)))
        _audit(con, _ref(cur.lastrowid), f"register:{role}")
        row = con.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
        return _public(row), code


def authenticate(email: str, password: str, path: Path | None = None) -> dict:
    """Return the user or raise AccountError with a deliberately generic message."""
    generic = AccountError("E-mail or password is incorrect.")
    email = normalize_email(email)
    with connect(path) as con:
        row = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if row is None:
            hash_secret(password or "x")                  # keep timing similar for unknown addresses
            _audit(con, "anonymous", "login_unknown")
            raise generic
        if row["locked_until"] and dt.datetime.fromisoformat(row["locked_until"]) > _now():
            _audit(con, _ref(row["id"]), "login_while_locked")
            raise AccountError(f"Too many failed attempts. Try again in {LOCK_MINUTES} minutes, or reset your password with your recovery code.")
        if not verify_secret(password or "", row["pw_hash"]):
            fails = row["failed_logins"] + 1
            locked = _iso(_now() + dt.timedelta(minutes=LOCK_MINUTES)) if fails >= MAX_FAILS else None
            con.execute("UPDATE users SET failed_logins=?, locked_until=? WHERE id=?", (0 if locked else fails, locked, row["id"]))
            _audit(con, _ref(row["id"]), "login_failed" + ("_locked" if locked else ""))
            raise generic
        con.execute("UPDATE users SET failed_logins=0, locked_until=NULL, last_login=? WHERE id=?", (_iso(_now()), row["id"]))
        _audit(con, _ref(row["id"]), "login_ok")
        return _public(con.execute("SELECT * FROM users WHERE id=?", (row["id"],)).fetchone())


def reset_password(email: str, recovery_code: str, new_password: str, path: Path | None = None) -> str:
    """Reset using the recovery code. Returns a NEW recovery code (the old one is single-use)."""
    email = normalize_email(email)
    generic = AccountError("That e-mail and recovery code do not match.")
    with connect(path) as con:
        row = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if row is None or not verify_secret((recovery_code or "").strip().upper(), row["recovery_hash"]):
            _audit(con, _ref(row["id"] if row else None), "reset_failed")
            raise generic
        check_password(new_password, email, row["full_name"])
        code = _new_recovery_code()
        con.execute("UPDATE users SET pw_hash=?, recovery_hash=?, failed_logins=0, locked_until=NULL WHERE id=?",
                    (hash_secret(new_password), hash_secret(code), row["id"]))
        _audit(con, _ref(row["id"]), "password_reset")
        return code


def change_password(user_id: int, current: str, new: str, path: Path | None = None) -> None:
    with connect(path) as con:
        row = con.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if row is None or not verify_secret(current or "", row["pw_hash"]):
            raise AccountError("Your current password is not correct.")
        check_password(new, row["email"], row["full_name"])
        con.execute("UPDATE users SET pw_hash=? WHERE id=?", (hash_secret(new), user_id))
        _audit(con, _ref(user_id), "password_changed")


def update_profile(user_id: int, *, name: str, organization: str, marketing_ok: bool, path: Path | None = None) -> dict:
    name = " ".join((name or "").split())
    if len(name) < 2:
        raise AccountError("Enter your name.")
    with connect(path) as con:
        con.execute("UPDATE users SET full_name=?, organization=?, marketing_ok=? WHERE id=?",
                    (name, " ".join((organization or "").split())[:160], int(marketing_ok), user_id))
        _audit(con, _ref(user_id), "profile_updated")
        return _public(con.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())


# ---- applicant data: assessments and learning progress --------------------------------------------------------------
def save_assessment(user_id: int, role_title: str, score: float, decision: str, areas: dict[str, float], path: Path | None = None) -> None:
    """Keep only scores - never resume text."""
    with connect(path) as con:
        con.execute("INSERT INTO assessments(user_id,created_at,role_title,score,decision,areas_json) VALUES(?,?,?,?,?,?)",
                    (user_id, _iso(_now()), role_title[:160], float(score), decision, json.dumps(areas)))
        _audit(con, _ref(user_id), "assessment_saved")


def list_assessments(user_id: int, path: Path | None = None) -> list[dict]:
    with connect(path) as con:
        rows = con.execute("SELECT * FROM assessments WHERE user_id=? ORDER BY id DESC", (user_id,)).fetchall()
    return [{"id": r["id"], "created_at": r["created_at"], "role_title": r["role_title"], "score": r["score"],
             "decision": r["decision"], "areas": json.loads(r["areas_json"])} for r in rows]


def set_progress(user_id: int, item_id: str, done: bool, path: Path | None = None) -> None:
    with connect(path) as con:
        if done:
            con.execute("INSERT OR IGNORE INTO progress(user_id,item_id,done_at) VALUES(?,?,?)", (user_id, item_id[:120], _iso(_now())))
        else:
            con.execute("DELETE FROM progress WHERE user_id=? AND item_id=?", (user_id, item_id))


def get_progress(user_id: int, path: Path | None = None) -> set[str]:
    with connect(path) as con:
        return {r["item_id"] for r in con.execute("SELECT item_id FROM progress WHERE user_id=?", (user_id,))}


# ---- privacy rights --------------------------------------------------------------------------------------------------
def export_data(user_id: int, path: Path | None = None) -> dict:
    """Everything stored about this person, as a JSON-serialisable dict (data portability / access)."""
    with connect(path) as con:
        row = con.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if row is None:
            raise AccountError("Account not found.")
        _audit(con, _ref(user_id), "data_exported")
        prog = [{"item": r["item_id"], "done_at": r["done_at"]} for r in
                con.execute("SELECT * FROM progress WHERE user_id=?", (user_id,))]
    return {"account": _public(row), "assessments": list_assessments(user_id, path), "learning_progress": prog,
            "note": "Resume files and text are never stored by this application."}


def delete_account(user_id: int, password: str, path: Path | None = None) -> None:
    """Erase the account and everything linked to it. Requires the password. The audit trail keeps only an anonymous event."""
    with connect(path) as con:
        row = con.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if row is None or not verify_secret(password or "", row["pw_hash"]):
            raise AccountError("Your password is not correct, so the account was not deleted.")
        con.execute("DELETE FROM users WHERE id=?", (user_id,))             # cascades to assessments and progress
        con.execute("UPDATE audit SET user_ref='deleted' WHERE user_ref=?", (_ref(user_id),))
        _audit(con, "deleted", "account_deleted")


def user_count(path: Path | None = None) -> int:
    with connect(path) as con:
        return con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
