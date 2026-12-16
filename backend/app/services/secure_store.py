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
ROLES = {"platform_owner", "patient", "doctor", "nurse", "reception", "lab", "pharmacy", "admin"}
STAFF_SIGNUP_ROLES = {"doctor", "nurse", "reception", "lab", "pharmacy"}
HOSPITAL_ROLES = {"hospital_admin", "doctor", "nurse", "reception", "lab", "pharmacy", "patient"}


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
        CREATE TABLE IF NOT EXISTS hospitals (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, slug TEXT NOT NULL UNIQUE,
          status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS user_hospital_memberships (
          user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          hospital_id TEXT NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
          role TEXT NOT NULL, status TEXT NOT NULL, approved_by TEXT REFERENCES users(id),
          created_at TEXT NOT NULL, PRIMARY KEY(user_id,hospital_id),
          CHECK(role IN ('hospital_admin','doctor','nurse','reception','lab','pharmacy','patient'))
        );
        CREATE INDEX IF NOT EXISTS membership_hospital_status_idx
          ON user_hospital_memberships(hospital_id,status,role);
        CREATE TABLE IF NOT EXISTS patient_hospital_links (
          patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
          hospital_id TEXT NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
          linked_at TEXT NOT NULL, PRIMARY KEY(patient_id,hospital_id)
        );
        CREATE TABLE IF NOT EXISTS hospital_invitations (
          id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
          email_key TEXT NOT NULL, email_cipher TEXT NOT NULL, role TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
          created_by TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL,
          expires_at TEXT NOT NULL, accepted_at TEXT
        );
        CREATE TABLE IF NOT EXISTS hospital_admin_requests (
          id TEXT PRIMARY KEY, email_key TEXT NOT NULL, email_cipher TEXT NOT NULL,
          password_hash TEXT, request_cipher TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending'
            CHECK(status IN ('pending','approved','rejected')),
          created_at TEXT NOT NULL, reviewed_by TEXT REFERENCES users(id),
          reviewed_at TEXT, hospital_id TEXT REFERENCES hospitals(id)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS hospital_admin_requests_pending_email_idx
          ON hospital_admin_requests(email_key) WHERE status='pending';
        CREATE INDEX IF NOT EXISTS hospital_admin_requests_status_idx
          ON hospital_admin_requests(status,created_at);
        CREATE TABLE IF NOT EXISTS support_access_grants (
          id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
          owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          reason TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
          revoked_at TEXT
        );
        CREATE INDEX IF NOT EXISTS support_grants_active_idx
          ON support_access_grants(owner_id,hospital_id,expires_at,revoked_at);
        CREATE TABLE IF NOT EXISTS hospital_settings (
          hospital_id TEXT NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
          key TEXT NOT NULL, value_cipher TEXT NOT NULL,
          updated_by TEXT REFERENCES users(id), updated_at TEXT NOT NULL,
          PRIMARY KEY(hospital_id,key)
        );
        CREATE TABLE IF NOT EXISTS hospital_extensions (
          hospital_id TEXT NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
          extension_key TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0,
          config_cipher TEXT NOT NULL, updated_by TEXT REFERENCES users(id),
          updated_at TEXT NOT NULL, PRIMARY KEY(hospital_id,extension_key)
        );
        CREATE TABLE IF NOT EXISTS provider_presence (
          user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
          status TEXT NOT NULL DEFAULT 'available', updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS hospital_provider_presence (
          user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          hospital_id TEXT NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
          status TEXT NOT NULL DEFAULT 'available', updated_at TEXT NOT NULL,
          PRIMARY KEY(user_id,hospital_id)
        );
        CREATE TABLE IF NOT EXISTS hospital_staff_shifts (
          id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          hospital_id TEXT NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
          started_at TEXT NOT NULL, ended_at TEXT, break_started_at TEXT,
          break_seconds INTEGER NOT NULL DEFAULT 0
        );
        CREATE UNIQUE INDEX IF NOT EXISTS hospital_staff_one_open_shift_idx
          ON hospital_staff_shifts(user_id,hospital_id) WHERE ended_at IS NULL;
        CREATE INDEX IF NOT EXISTS hospital_staff_shifts_history_idx
          ON hospital_staff_shifts(user_id,hospital_id,started_at DESC);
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
          created_at TEXT NOT NULL, hospital_id TEXT REFERENCES hospitals(id),
          UNIQUE(case_id, reviewer_id)
        );
        CREATE TABLE IF NOT EXISTS validation_cases (
          id TEXT PRIMARY KEY, created_by TEXT NOT NULL REFERENCES users(id),
          case_cipher TEXT NOT NULL, created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',
          hospital_id TEXT REFERENCES hospitals(id)
        );
        CREATE TABLE IF NOT EXISTS audit_events (
          id TEXT PRIMARY KEY, actor_id TEXT REFERENCES users(id), actor_role TEXT,
          action TEXT NOT NULL, resource_type TEXT NOT NULL, resource_id TEXT,
          outcome TEXT NOT NULL, created_at TEXT NOT NULL,
          hospital_id TEXT REFERENCES hospitals(id)
        );
        CREATE INDEX IF NOT EXISTS audit_events_created_idx ON audit_events(created_at DESC);
        """)
        _migrate_tenant_schema(db)


def _migrate_tenant_schema(db: sqlite3.Connection) -> None:
    """Add tenant boundaries to existing installations without rewriting encrypted records."""
    for table in ("encounters", "clinical_records", "vital_observations", "orders", "payments", "alerts"):
        columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
        if "hospital_id" not in columns:
            db.execute(f"ALTER TABLE {table} ADD COLUMN hospital_id TEXT REFERENCES hospitals(id)")

    for table in ("audit_events", "validation_reviews", "validation_cases"):
        columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
        if "hospital_id" not in columns:
            db.execute(f"ALTER TABLE {table} ADD COLUMN hospital_id TEXT REFERENCES hospitals(id)")

    legacy_users = db.execute("SELECT id,role,status,created_at FROM users").fetchall()
    has_tenant_data = any(row["role"] != "platform_owner" for row in legacy_users) or db.execute(
        "SELECT 1 FROM encounters LIMIT 1"
    ).fetchone()
    if not has_tenant_data:
        return

    hospital = db.execute("SELECT id FROM hospitals ORDER BY created_at LIMIT 1").fetchone()
    if hospital:
        hospital_id = hospital["id"]
    else:
        hospital_id = str(uuid4())
        db.execute(
            "INSERT INTO hospitals(id,name,slug,status,created_at) VALUES(?,?,?,?,?)",
            (hospital_id, "Default Hospital", "default-hospital", "active", utc_now().isoformat()),
        )

    legacy_role_map = {"admin": "hospital_admin"}
    for row in legacy_users:
        role = legacy_role_map.get(row["role"], row["role"])
        if role not in HOSPITAL_ROLES:
            if row["role"] == "admin":
                db.execute("UPDATE users SET role='platform_owner' WHERE id=?", (row["id"],))
            continue
        db.execute(
            """INSERT OR IGNORE INTO user_hospital_memberships
               (user_id,hospital_id,role,status,created_at) VALUES(?,?,?,?,?)""",
            (row["id"], hospital_id, role, row["status"], row["created_at"]),
        )

    for table in ("encounters", "clinical_records", "vital_observations", "orders", "payments", "alerts"):
        db.execute(f"UPDATE {table} SET hospital_id=? WHERE hospital_id IS NULL", (hospital_id,))
    for table in ("validation_reviews", "validation_cases"):
        db.execute(f"UPDATE {table} SET hospital_id=? WHERE hospital_id IS NULL", (hospital_id,))
    db.execute(
        """INSERT OR IGNORE INTO patient_hospital_links(patient_id,hospital_id,linked_at)
           SELECT id,?,created_at FROM patients""",
        (hospital_id,),
    )
    fee = db.execute("SELECT value_cipher,updated_by,updated_at FROM settings WHERE key='visit_fee'").fetchone()
    if fee:
        db.execute(
            """INSERT OR IGNORE INTO hospital_settings(hospital_id,key,value_cipher,updated_by,updated_at)
               VALUES(?,?,?,?,?)""",
            (hospital_id, "visit_fee", fee["value_cipher"], fee["updated_by"], fee["updated_at"]),
        )
    db.execute(
        """INSERT OR IGNORE INTO hospital_provider_presence(user_id,hospital_id,status,updated_at)
           SELECT p.user_id,?,p.status,p.updated_at FROM provider_presence p
           JOIN user_hospital_memberships m ON m.user_id=p.user_id AND m.hospital_id=?
           WHERE m.role='doctor'""",
        (hospital_id, hospital_id),
    )


def audit(db: sqlite3.Connection, actor_id: str | None, actor_role: str | None,
          action: str, resource_type: str, resource_id: str | None = None,
          outcome: str = "success", hospital_id: str | None = None) -> None:
    db.execute(
        """INSERT INTO audit_events
           (id,actor_id,actor_role,action,resource_type,resource_id,outcome,created_at,hospital_id)
           VALUES(?,?,?,?,?,?,?,?,?)""",
        (str(uuid4()), actor_id, actor_role, action, resource_type, resource_id, outcome,
         utc_now().isoformat(), hospital_id),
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

