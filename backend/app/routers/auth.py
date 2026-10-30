from __future__ import annotations

import re
import os
from datetime import timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from app.services.secure_store import (
    STAFF_SIGNUP_ROLES, audit, connect, create_session, decrypt_json,
    decrypt_text, email_lookup, encrypt_json, encrypt_text, password_hash, safe_user,
    session_user, utc_now, verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
SESSION_COOKIE = "clinic_session"
COOKIE_SECURE = __import__("os").environ.get("COOKIE_SECURE", "false").casefold() == "true"


class SignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=256)
    full_name: str = Field(min_length=2, max_length=100)
    role: str = Field(pattern="^(patient|doctor|nurse|reception|lab|pharmacy)$")
    specialty: str = Field(default="", max_length=100)
    age: int | None = Field(default=None, ge=0, le=125)
    age_months: int | None = Field(default=None, ge=0, le=11)
    gender: str | None = Field(default=None, max_length=40)
    consent: bool = False

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise ValueError("Enter a valid email address")
        return normalized


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(max_length=256)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise ValueError("Enter a valid email address")
        return normalized


class UserDecision(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")


class FirstAdminRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=256)
    full_name: str = Field(min_length=2, max_length=100)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise ValueError("Enter a valid email address")
        return normalized


class ConsentRequest(BaseModel):
    granted: bool


def get_current_user(request: Request) -> dict:
    user = session_user(request.cookies.get(SESSION_COOKIE))
    if not user:
        raise HTTPException(status_code=401, detail="Sign in is required")
    return user


def require_roles(*roles: str):
    def dependency(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Your account does not have access to this action")
        return user
    return dependency


def _local_setup_request(request: Request) -> bool:
    if os.environ.get("APP_ENV", "development").casefold() == "production":
        return False
    host = request.client.host if request.client else ""
    return host in {"127.0.0.1", "::1", "testclient", "localhost", "::ffff:127.0.0.1"}


@router.get("/setup-status")
def setup_status(request: Request):
    with connect() as db:
        exists = db.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone() is not None
    return {"setup_required": not exists, "setup_available": _local_setup_request(request)}


@router.post("/bootstrap-admin", status_code=201)
def bootstrap_first_admin(payload: FirstAdminRequest, request: Request, response: Response):
    if not _local_setup_request(request):
        raise HTTPException(status_code=404, detail="First-admin setup is available only on local development installs")
    user_id = str(uuid4())
    email = payload.email.strip().casefold()
    email_key = email_lookup(email)
    now = utc_now().isoformat()
    profile = {"full_name": payload.full_name.strip(), "specialty": "", "role_requested": "admin",
               "consent_policy_version": "prototype-v1"}
    with connect() as db:
        # Serialize concurrent setup attempts so only one first administrator can be created.
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone():
            raise HTTPException(status_code=409, detail="An administrator is already set up")
        if db.execute("SELECT 1 FROM users WHERE email_key=?", (email_key,)).fetchone():
            raise HTTPException(status_code=409, detail="An account with that email already exists")
        db.execute("INSERT INTO users(id,email_key,email_cipher,password_hash,role,status,profile_cipher,created_at) VALUES(?,?,?,?,?,?,?,?)",
                   (user_id, email_key, encrypt_text(email), password_hash(payload.password), "admin", "active", encrypt_json(profile), now))
        db.execute("INSERT INTO privacy_consents(user_id,purpose,policy_version,granted,created_at) VALUES(?,?,?,?,?)",
                   (user_id, "staff_workspace", "prototype-v1", 1, now))
        token = create_session(db, user_id)
        audit(db, user_id, "admin", "account.bootstrap", "user", user_id)
        user_row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        user = safe_user(user_row)
    response.set_cookie(SESSION_COOKIE, token, max_age=8 * 60 * 60, httponly=True,
                        secure=COOKIE_SECURE, samesite="strict", path="/")
    return {"user": user, "message": "First administrator created. You can now approve staff accounts."}


@router.post("/signup", status_code=201)
def signup(payload: SignupRequest, request: Request):
    role = payload.role
    if not payload.consent:
        raise HTTPException(status_code=422, detail="Accept the prototype data-use notice to create this account")
    if role == "patient" and payload.age == 0 and payload.age_months is None:
        raise HTTPException(status_code=422, detail="Enter the infant's age in months when age in years is zero")
    if payload.age_months is not None and payload.age != 0:
        raise HTTPException(status_code=422, detail="Age in months is only used when age in years is zero")
    email = payload.email.strip().casefold()
    email_key = email_lookup(email)
    user_id = str(uuid4())
    now = utc_now().isoformat()
    status = "active" if role == "patient" else "pending"
    profile = {"full_name": payload.full_name.strip(), "specialty": payload.specialty.strip(),
               "age": payload.age, "age_months": payload.age_months, "gender": payload.gender,
               "role_requested": role, "consent_policy_version": "prototype-v1"}
    with connect() as db:
        if db.execute("SELECT 1 FROM users WHERE email_key=?", (email_key,)).fetchone():
            raise HTTPException(status_code=409, detail="An account with that email already exists")
        db.execute("""INSERT INTO users(id,email_key,email_cipher,password_hash,role,status,profile_cipher,created_at)
                      VALUES(?,?,?,?,?,?,?,?)""",
                   (user_id, email_key, encrypt_text(email), password_hash(payload.password), role,
                    status, encrypt_json(profile), now))
        if role == "patient":
            from app.services.clinic_service import create_patient_profile
            create_patient_profile(db, user_id, profile, now)
        db.execute("INSERT INTO privacy_consents(user_id,purpose,policy_version,granted,created_at) VALUES(?,?,?,?,?)",
                   (user_id, "care_processing" if role == "patient" else "staff_workspace", "prototype-v1", 1, now))
        audit(db, user_id, role, "account.signup", "user", user_id)
    return {"status": status, "message": "Account created." if status == "active" else "Staff account submitted for administrator approval."}


@router.post("/login")
def login(payload: LoginRequest, response: Response):
    email_key = email_lookup(payload.email)
    now = utc_now()
    failure_status = None
    failure_message = None
    token = None
    user = None
    with connect() as db:
        since = (now - timedelta(minutes=15)).isoformat()
        recent_failures = db.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE email_key=? AND success=0 AND attempted_at>=?",
            (email_key, since),
        ).fetchone()[0]
        if recent_failures >= 8:
            failure_status, failure_message = 429, "Too many sign-in attempts. Try again later."
        else:
            row = db.execute("SELECT * FROM users WHERE email_key=?", (email_key,)).fetchone()
            valid = bool(row and verify_password(row["password_hash"], payload.password))
            db.execute("INSERT INTO login_attempts(email_key,attempted_at,success) VALUES(?,?,?)",
                       (email_key, now.isoformat(), int(valid)))
            if not valid:
                audit(db, row["id"] if row else None, row["role"] if row else None, "auth.login", "user", None, "denied")
                failure_status, failure_message = 401, "Invalid email or password"
            elif row["status"] != "active":
                audit(db, row["id"], row["role"], "auth.login", "user", row["id"], "denied")
                failure_status, failure_message = 403, "This account is awaiting staff approval or is disabled"
            else:
                token = create_session(db, row["id"])
                audit(db, row["id"], row["role"], "auth.login", "user", row["id"])
                user = safe_user(row)
    if failure_status:
        raise HTTPException(status_code=failure_status, detail=failure_message)
    response.set_cookie(SESSION_COOKIE, token, max_age=8 * 60 * 60, httponly=True,
                        secure=COOKIE_SECURE, samesite="strict", path="/")
    return {"user": user}


@router.post("/logout")
def logout(request: Request, response: Response, user: dict = Depends(get_current_user)):
    token = request.cookies.get(SESSION_COOKIE)
    from hashlib import sha256
    with connect() as db:
        db.execute("DELETE FROM sessions WHERE token_hash=?", (sha256(token.encode()).hexdigest(),))
        audit(db, user["id"], user["role"], "auth.logout", "user", user["id"])
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=COOKIE_SECURE, samesite="strict")
    return {"status": "signed_out"}


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return user


@router.get("/consent")
def consent_status(user: dict = Depends(get_current_user)):
    purpose = "care_processing" if user["role"] == "patient" else "staff_workspace"
    with connect() as db:
        row = db.execute("SELECT granted,policy_version,created_at,revoked_at FROM privacy_consents WHERE user_id=? AND purpose=? ORDER BY created_at DESC LIMIT 1", (user["id"], purpose)).fetchone()
        return {"purpose": purpose, "granted": bool(row["granted"]) if row else False,
                "policy_version": row["policy_version"] if row else None,
                "created_at": row["created_at"] if row else None, "revoked_at": row["revoked_at"] if row else None}


@router.post("/consent")
def update_consent(payload: ConsentRequest, user: dict = Depends(get_current_user)):
    purpose = "care_processing" if user["role"] == "patient" else "staff_workspace"
    now = utc_now().isoformat()
    with connect() as db:
        db.execute("INSERT INTO privacy_consents(user_id,purpose,policy_version,granted,created_at,revoked_at) VALUES(?,?,?,?,?,?)",
                   (user["id"], purpose, "prototype-v1", int(payload.granted), now, None if payload.granted else now))
        audit(db, user["id"], user["role"], "privacy.consent.update", "consent", user["id"])
    return {"purpose": purpose, "granted": payload.granted, "updated_at": now}


@router.get("/pending-staff")
def pending_staff(user: dict = Depends(require_roles("admin"))):
    with connect() as db:
        rows = db.execute("SELECT * FROM users WHERE status='pending' AND role!='patient' ORDER BY created_at").fetchall()
        return [{"id": row["id"], "email": decrypt_text(row["email_cipher"]),
                 "role": row["role"], "created_at": row["created_at"], **decrypt_json(row["profile_cipher"])} for row in rows]


@router.post("/staff/{user_id}/decision")
def decide_staff(user_id: str, payload: UserDecision, user: dict = Depends(require_roles("admin"))):
    new_status = "active" if payload.decision == "approve" else "rejected"
    with connect() as db:
        target = db.execute("SELECT role,status FROM users WHERE id=?", (user_id,)).fetchone()
        if not target or target["role"] not in STAFF_SIGNUP_ROLES or target["status"] != "pending":
            raise HTTPException(status_code=404, detail="Pending staff account not found")
        db.execute("UPDATE users SET status=?,approved_by=? WHERE id=?", (new_status, user["id"], user_id))
        audit(db, user["id"], user["role"], f"staff.{payload.decision}", "user", user_id)
    return {"id": user_id, "status": new_status}

