"""Encrypted local storage and authentication primitives for the prototype."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

BACKEND_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("HEALTHCARE_DATA_DIR", BACKEND_DIR / "data")).resolve()
DB_PATH = Path(os.environ.get("HEALTHCARE_DB_PATH", DATA_DIR / "clinic.sqlite3")).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
KEY_PATH = DATA_DIR / "clinic.key"

if os.environ.get("APP_ENV", "development").casefold() == "production":
    if not os.environ.get("HEALTHCARE_ENCRYPTION_KEY"):
        raise RuntimeError("HEALTHCARE_ENCRYPTION_KEY is required in production")
    if not os.environ.get("COOKIE_SECURE", "").casefold() == "true":
        raise RuntimeError("COOKIE_SECURE=true is required in production")
    if not os.environ.get("ALLOWED_ORIGINS", "").strip():
        raise RuntimeError("ALLOWED_ORIGINS must be explicitly configured in production")

_provided_key = os.environ.get("HEALTHCARE_ENCRYPTION_KEY")
if _provided_key:
    _FERNET = Fernet(_provided_key.encode("ascii"))
else:
    if not KEY_PATH.exists():
        key = Fernet.generate_key()
        fd = os.open(KEY_PATH, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as key_file:
            key_file.write(key)
    _FERNET = Fernet(KEY_PATH.read_bytes().strip())

PASSWORDS = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
SESSION_TTL = timedelta(hours=8)
ROLES = {"patient", "doctor", "nurse", "reception", "lab", "pharmacy", "admin"}
STAFF_SIGNUP_ROLES = {"doctor", "nurse", "reception", "lab", "pharmacy"}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def encrypt_text(value: str) -> str:
    return _FERNET.encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_text(value: str) -> str:
    try:
        return _FERNET.decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError("Encrypted record could not be read; verify the configured encryption key.") from exc


def encrypt_json(value: Any) -> str:
    return encrypt_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def decrypt_json(value: str) -> Any:
    return json.loads(decrypt_text(value))


def _index_key() -> bytes:
    return hashlib.sha256(_FERNET._signing_key + _FERNET._encryption_key).digest()


def email_lookup(email: str) -> str:
    normalized = email.strip().casefold()
    return hmac.new(_index_key(), normalized.encode("utf-8"), hashlib.sha256).hexdigest()


def password_hash(password: str) -> str:
    return PASSWORDS.hash(password)


def verify_password(encoded: str, password: str) -> bool:
    try:
        return PASSWORDS.verify(encoded, password)
    except (VerifyMismatchError, VerificationError, ValueError):
        return False


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA busy_timeout=15000")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db() -> None:
    with connect() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users (
          id TEXT PRIMARY KEY, email_key TEXT NOT NULL UNIQUE, email_cipher TEXT NOT NULL,
          password_hash TEXT NOT NULL, role TEXT NOT NULL, status TEXT NOT NULL,
          profile_cipher TEXT NOT NULL, created_at TEXT NOT NULL, approved_by TEXT
        );
        CREATE TABLE IF NOT EXISTS sessions (
          token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          created_at TEXT NOT NULL, expires_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS privacy_consents (
          user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          purpose TEXT NOT NULL, policy_version TEXT NOT NULL, granted INTEGER NOT NULL,
          created_at TEXT NOT NULL, revoked_at TEXT, PRIMARY KEY(user_id,purpose,created_at)
        );
        CREATE TABLE IF NOT EXISTS login_attempts (
          email_key TEXT NOT NULL, attempted_at TEXT NOT NULL, success INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS login_attempts_idx ON login_attempts(email_key,attempted_at);
        CREATE TABLE IF NOT EXISTS patients (
          id TEXT PRIMARY KEY, user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
          patient_number TEXT NOT NULL UNIQUE, profile_cipher TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS provider_presence (
          user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
          status TEXT NOT NULL DEFAULT 'available', updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS encounters (
          id TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES patients(id),
          requested_doctor_id TEXT, assigned_doctor_id TEXT, selected_specialty TEXT,
          status TEXT NOT NULL, esi_level INTEGER NOT NULL, priority_score REAL NOT NULL,
          queue_priority REAL NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
          attended_at TEXT, symptoms_cipher TEXT NOT NULL, vitals_cipher TEXT NOT NULL,
          triage_cipher TEXT NOT NULL, override_reason_cipher TEXT
        );
        CREATE INDEX IF NOT EXISTS encounters_queue_idx ON encounters(status, assigned_doctor_id, queue_priority DESC, created_at);
        CREATE TABLE IF NOT EXISTS clinical_records (
          id TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES patients(id),
          encounter_id TEXT REFERENCES encounters(id), author_id TEXT NOT NULL REFERENCES users(id),
          record_type TEXT NOT NULL, body_cipher TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS records_patient_idx ON clinical_records(patient_id, created_at DESC);
        CREATE TABLE IF NOT EXISTS vital_observations (
          id TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES patients(id),
          encounter_id TEXT REFERENCES encounters(id), observed_by TEXT NOT NULL REFERENCES users(id),
          vitals_cipher TEXT NOT NULL, news2 INTEGER, alert_level TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS observations_patient_idx ON vital_observations(patient_id, created_at DESC);
        CREATE TABLE IF NOT EXISTS orders (
          id TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES patients(id),
          encounter_id TEXT REFERENCES encounters(id), ordered_by TEXT NOT NULL REFERENCES users(id),
          kind TEXT NOT NULL, order_cipher TEXT NOT NULL, status TEXT NOT NULL,
          created_at TEXT NOT NULL, completed_by TEXT, completed_at TEXT, result_cipher TEXT
        );
        CREATE INDEX IF NOT EXISTS orders_work_idx ON orders(kind, status, created_at);
        CREATE TABLE IF NOT EXISTS payments (
          id TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES patients(id),
          encounter_id TEXT REFERENCES encounters(id), amount_minor INTEGER NOT NULL,
          currency TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
          recorded_by TEXT REFERENCES users(id), provider_reference_cipher TEXT
        );
        CREATE TABLE IF NOT EXISTS settings (
          key TEXT PRIMARY KEY, value_cipher TEXT NOT NULL, updated_by TEXT REFERENCES users(id), updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS alerts (
          id TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES patients(id),
          encounter_id TEXT REFERENCES encounters(id), kind TEXT NOT NULL, level TEXT NOT NULL,
          summary TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
          acknowledged_by TEXT REFERENCES users(id), acknowledged_at TEXT
        );
        CREATE INDEX IF NOT EXISTS alerts_open_idx ON alerts(status, created_at DESC);
        CREATE TABLE IF NOT EXISTS validation_reviews (
          id TEXT PRIMARY KEY, case_id TEXT NOT NULL, reviewer_id TEXT NOT NULL REFERENCES users(id),
          expected_esi INTEGER NOT NULL, agrees INTEGER NOT NULL, comment_cipher TEXT NOT NULL,
          created_at TEXT NOT NULL, UNIQUE(case_id, reviewer_id)
        );
        CREATE TABLE IF NOT EXISTS validation_cases (
          id TEXT PRIMARY KEY, created_by TEXT NOT NULL REFERENCES users(id),
          case_cipher TEXT NOT NULL, created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open'
        );
        CREATE TABLE IF NOT EXISTS audit_events (
          id TEXT PRIMARY KEY, actor_id TEXT REFERENCES users(id), actor_role TEXT,
          action TEXT NOT NULL, resource_type TEXT NOT NULL, resource_id TEXT,
          outcome TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS audit_events_created_idx ON audit_events(created_at DESC);
        """)


def audit(db: sqlite3.Connection, actor_id: str | None, actor_role: str | None,
          action: str, resource_type: str, resource_id: str | None = None,
          outcome: str = "success") -> None:
    db.execute(
        "INSERT INTO audit_events(id,actor_id,actor_role,action,resource_type,resource_id,outcome,created_at) VALUES(?,?,?,?,?,?,?,?)",
        (str(uuid4()), actor_id, actor_role, action, resource_type, resource_id, outcome, utc_now().isoformat()),
    )


def create_session(db: sqlite3.Connection, user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    db.execute("INSERT INTO sessions(token_hash,user_id,created_at,expires_at) VALUES(?,?,?,?)",
               (token_hash, user_id, utc_now().isoformat(), (utc_now() + SESSION_TTL).isoformat()))
    return token


def session_user(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
    with connect() as db:
        row = db.execute("""SELECT u.id,u.role,u.status,u.profile_cipher,u.email_cipher,s.expires_at
                           FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?""",
                         (token_hash,)).fetchone()
        if not row or row["status"] != "active" or row["expires_at"] < utc_now().isoformat():
            db.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash,))
            return None
        profile = decrypt_json(row["profile_cipher"])
        return {"id": row["id"], "role": row["role"], "status": row["status"],
                "email": decrypt_text(row["email_cipher"]), **profile}


def safe_user(row: sqlite3.Row) -> dict[str, Any]:
    profile = decrypt_json(row["profile_cipher"])
    return {
        "id": row["id"], "email": decrypt_text(row["email_cipher"]),
        "role": row["role"], "status": row["status"], "created_at": row["created_at"], **profile,
    }

