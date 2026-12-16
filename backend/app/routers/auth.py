from __future__ import annotations

import re
import os
import hashlib
import secrets
from datetime import timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, field_validator

from app.services.secure_store import (
    STAFF_SIGNUP_ROLES, audit, connect, create_session, decrypt_json,
    decrypt_text, email_lookup, encrypt_json, encrypt_text, password_hash, safe_user,
    session_user, utc_now, verify_password,
)
from app.services.clinic_service import staff_roster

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
    hospital_id: str | None = None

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
    hospital_id: str | None = None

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


class HospitalAdminApplication(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=256)
    full_name: str = Field(min_length=2, max_length=100)
    hospital_name: str = Field(min_length=2, max_length=120)
    hospital_slug: str | None = Field(
        default=None, min_length=2, max_length=80, pattern="^[a-z0-9]+(?:-[a-z0-9]+)*$"
    )
    consent: bool = False

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise ValueError("Enter a valid email address")
        return normalized


class HospitalAdminDecision(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")


class ConsentRequest(BaseModel):
    granted: bool


class HospitalCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str | None = Field(default=None, min_length=2, max_length=80, pattern="^[a-z0-9]+(?:-[a-z0-9]+)*$")


class HospitalStatusRequest(BaseModel):
    status: str = Field(pattern="^(active|suspended)$")


class HospitalDeleteRequest(BaseModel):
    confirmation_slug: str = Field(min_length=2, max_length=80)


class InvitationRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    role: str = Field(pattern="^(hospital_admin|doctor|nurse|reception|lab|pharmacy)$")

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise ValueError("Enter a valid email address")
        return normalized


class InvitationAcceptance(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    full_name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=12, max_length=256)
    specialty: str = Field(default="", max_length=100)


class ExistingInvitationAcceptance(BaseModel):
    token: str = Field(min_length=32, max_length=128)


class SupportAccessRequest(BaseModel):
    reason: str = Field(min_length=8, max_length=500)
    duration_minutes: int = Field(default=15, ge=1, le=30)


class JoinHospitalRequest(BaseModel):
    hospital_id: str


ROLE_PERMISSIONS = {
    "platform_owner": ["platform.hospitals.manage", "platform.support.grant", "platform.audit.read"],
    "admin": ["hospital.settings.manage", "staff.manage", "queue.read", "queue.manage",
              "patients.read", "payments.manage", "audit.read"],
    "doctor": ["queue.read", "patients.read", "clinical_records.read", "clinical_records.write",
               "orders.manage", "observations.write"],
    "nurse": ["queue.read", "patients.read", "clinical_records.read", "observations.write",
              "alerts.manage"],
    "reception": ["queue.read", "patients.register", "appointments.manage", "payments.read"],
    "lab": ["orders.lab.read", "orders.lab.complete"],
    "pharmacy": ["orders.pharmacy.read", "orders.pharmacy.complete"],
    "patient": ["records.self.read", "records.self.export", "encounters.self.manage"],
    "support": ["support.clinical.read"],
}


def get_current_user(request: Request) -> dict:
    user = session_user(request.cookies.get(SESSION_COOKIE))
    if not user:
        raise HTTPException(status_code=401, detail="Sign in is required")
    hospital_id = request.headers.get("x-hospital-id")
    if user["role"] == "platform_owner":
        if not hospital_id:
            user["hospital_id"] = None
            user["platform_role"] = "platform_owner"
            return user
        now = utc_now().isoformat()
        with connect() as db:
            grant = db.execute(
                """SELECT id FROM support_access_grants WHERE owner_id=? AND hospital_id=?
                   AND revoked_at IS NULL AND expires_at>? ORDER BY created_at DESC LIMIT 1""",
                (user["id"], hospital_id, now),
            ).fetchone()
            hospital = db.execute(
                "SELECT 1 FROM hospitals WHERE id=? AND status='active'", (hospital_id,)
            ).fetchone()
        if not grant or not hospital:
            raise HTTPException(status_code=403, detail="An active, audited support grant is required for this hospital")
        user.update({
            "role": "support", "platform_role": "platform_owner", "hospital_id": hospital_id,
            "support_grant_id": grant["id"],
        })
        return user

    with connect() as db:
        memberships = db.execute(
            """SELECT m.hospital_id,m.role,m.status,h.name AS hospital_name
               FROM user_hospital_memberships m JOIN hospitals h ON h.id=m.hospital_id
               WHERE m.user_id=? AND h.status='active' ORDER BY h.name""",
            (user["id"],),
        ).fetchall()
    user["memberships"] = [
        {"hospital_id": row["hospital_id"], "hospital_name": row["hospital_name"],
         "role": "admin" if row["role"] == "hospital_admin" else row["role"],
         "status": row["status"]}
        for row in memberships
    ]
    if hospital_id:
        membership = next((row for row in memberships if row["hospital_id"] == hospital_id), None)
    elif len(memberships) == 1:
        membership = memberships[0]
    elif len(memberships) > 1:
        raise HTTPException(status_code=400, detail="Select a hospital for this request using X-Hospital-ID")
    else:
        membership = None
    if not membership:
        raise HTTPException(status_code=403, detail="Your account is not a member of this hospital")
    if membership["status"] != "active":
        raise HTTPException(status_code=403, detail="Your hospital membership is awaiting approval or is disabled")
    user.update({
        "role": "admin" if membership["role"] == "hospital_admin" else membership["role"],
        "hospital_id": membership["hospital_id"], "hospital_name": membership["hospital_name"],
        "platform_role": None,
    })
    return user


def require_roles(*roles: str):
    def dependency(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Your account does not have access to this action")
        return user
    return dependency


def require_simulation_workspace(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] != "platform_owner" or user.get("hospital_id"):
        raise HTTPException(
            status_code=403,
            detail="The shared in-memory simulator is restricted to the platform owner; use the hospital-scoped clinic workspace",
        )
    return user


def require_simulation_roles(*roles: str):
    def dependency(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] == "platform_owner" and not user.get("hospital_id"):
            return user
        if user["role"] not in roles or user.get("hospital_id"):
            raise HTTPException(
                status_code=403,
                detail="The shared in-memory simulator is restricted to the platform owner; use the hospital-scoped clinic workspace",
            )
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
        exists = db.execute(
            "SELECT 1 FROM users WHERE role='platform_owner' AND status='active' LIMIT 1"
        ).fetchone() is not None
    return {"setup_required": not exists, "setup_available": _local_setup_request(request)}


@router.post("/bootstrap-admin", status_code=201)
def bootstrap_first_admin(payload: FirstAdminRequest, request: Request, response: Response):
    if not _local_setup_request(request):
        raise HTTPException(status_code=404, detail="First-admin setup is available only on local development installs")
    user_id = str(uuid4())
    email = payload.email.strip().casefold()
    email_key = email_lookup(email)
    now = utc_now().isoformat()
    profile = {"full_name": payload.full_name.strip(), "specialty": "", "role_requested": "platform_owner",
               "consent_policy_version": "prototype-v1"}
    with connect() as db:
        # Serialize concurrent setup attempts so only one platform owner can be created.
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM users WHERE role='platform_owner' AND status='active' LIMIT 1").fetchone():
            raise HTTPException(status_code=409, detail="A platform owner is already set up")
        if db.execute("SELECT 1 FROM users WHERE email_key=?", (email_key,)).fetchone():
            raise HTTPException(status_code=409, detail="An account with that email already exists")
        db.execute("INSERT INTO users(id,email_key,email_cipher,password_hash,role,status,profile_cipher,created_at) VALUES(?,?,?,?,?,?,?,?)",
                   (user_id, email_key, encrypt_text(email), password_hash(payload.password), "platform_owner", "active", encrypt_json(profile), now))
        db.execute("INSERT INTO privacy_consents(user_id,purpose,policy_version,granted,created_at) VALUES(?,?,?,?,?)",
                   (user_id, "staff_workspace", "prototype-v1", 1, now))
        token = create_session(db, user_id)
        audit(db, user_id, "platform_owner", "account.bootstrap", "user", user_id)
        user_row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        user = safe_user(user_row)
    response.set_cookie(SESSION_COOKIE, token, max_age=8 * 60 * 60, httponly=True,
                        secure=COOKIE_SECURE, samesite="strict", path="/")
    return {"user": user, "message": "Platform owner created. Create a hospital and invite its first administrator."}


@router.post("/hospital-admin-requests", status_code=202)
def request_hospital_admin_access(payload: HospitalAdminApplication):
    if not payload.consent:
        raise HTTPException(status_code=422, detail="Accept the prototype data-use notice to submit an application")
    email = payload.email.strip().casefold()
    email_key = email_lookup(email)
    full_name = payload.full_name.strip()
    hospital_name = payload.hospital_name.strip()
    hospital_slug = payload.hospital_slug
    if len(full_name) < 2 or len(hospital_name) < 2:
        raise HTTPException(status_code=422, detail="Enter a valid applicant and hospital name")
    if not hospital_slug:
        hospital_slug = re.sub(r"[^a-z0-9]+", "-", hospital_name.casefold()).strip("-")
    if len(hospital_slug) < 2:
        raise HTTPException(status_code=422, detail="Hospital name must produce a valid URL slug")
    now = utc_now().isoformat()
    request_id = str(uuid4())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM users WHERE email_key=?", (email_key,)).fetchone():
            raise HTTPException(status_code=409, detail="An account with that email already exists")
        if db.execute(
            "SELECT 1 FROM hospital_admin_requests WHERE email_key=? AND status='pending'",
            (email_key,),
        ).fetchone():
            raise HTTPException(status_code=409, detail="An application for this email is already awaiting review")
        db.execute(
            """INSERT INTO hospital_admin_requests
               (id,email_key,email_cipher,password_hash,request_cipher,status,created_at)
               VALUES(?,?,?,?,?,'pending',?)""",
            (
                request_id,
                email_key,
                encrypt_text(email),
                password_hash(payload.password),
                encrypt_json({
                    "full_name": full_name,
                    "hospital_name": hospital_name,
                    "hospital_slug": hospital_slug,
                    "consent_policy_version": "prototype-v1",
                }),
                now,
            ),
        )
        audit(
            db, None, "applicant", "hospital_admin.application.submit",
            "hospital_admin_request", request_id,
        )
    return {
        "status": "pending",
        "message": "Application submitted for platform-owner review. You can sign in if it is approved.",
    }


@router.post("/signup", status_code=201)
def signup(payload: SignupRequest, request: Request):
    role = payload.role
    if not payload.consent:
        raise HTTPException(status_code=422, detail="Accept the prototype data-use notice to create this account")
    if role == "patient" and payload.age == 0 and payload.age_months is None:
        raise HTTPException(status_code=422, detail="Enter the infant's age in months when age in years is zero")
    if payload.age_months is not None and payload.age != 0:
        raise HTTPException(status_code=422, detail="Age in months is only used when age in years is zero")
    if role not in {"patient", *STAFF_SIGNUP_ROLES}:
        raise HTTPException(status_code=422, detail="This role cannot be self-registered")
    email = payload.email.strip().casefold()
    email_key = email_lookup(email)
    user_id = str(uuid4())
    now = utc_now().isoformat()
    status = "active" if role == "patient" else "pending"
    profile = {"full_name": payload.full_name.strip(), "specialty": payload.specialty.strip(),
               "age": payload.age, "age_months": payload.age_months, "gender": payload.gender,
               "role_requested": role, "consent_policy_version": "prototype-v1"}
    with connect() as db:
        hospital_id = _select_signup_hospital(db, payload.hospital_id)
        if not db.execute("SELECT 1 FROM hospitals WHERE id=? AND status='active'", (hospital_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Hospital not found")
        if db.execute("SELECT 1 FROM users WHERE email_key=?", (email_key,)).fetchone():
            raise HTTPException(status_code=409, detail="An account with that email already exists")
        db.execute("""INSERT INTO users(id,email_key,email_cipher,password_hash,role,status,profile_cipher,created_at)
                      VALUES(?,?,?,?,?,?,?,?)""",
                   (user_id, email_key, encrypt_text(email), password_hash(payload.password), role,
                    status, encrypt_json(profile), now))
        db.execute(
            """INSERT INTO user_hospital_memberships(user_id,hospital_id,role,status,created_at)
               VALUES(?,?,?,?,?)""",
            (user_id, hospital_id, role, status, now),
        )
        if role == "patient":
            from app.services.clinic_service import create_patient_profile
            create_patient_profile(db, user_id, profile, hospital_id, now)
        db.execute("INSERT INTO privacy_consents(user_id,purpose,policy_version,granted,created_at) VALUES(?,?,?,?,?)",
                   (user_id, "care_processing" if role == "patient" else "staff_workspace", "prototype-v1", 1, now))
        audit(db, user_id, role, "account.signup", "user", user_id, hospital_id=hospital_id)
    return {"status": status, "message": "Account created." if status == "active" else "Staff account submitted for hospital administrator approval."}


def _select_signup_hospital(db, requested_hospital_id: str | None) -> str:
    if requested_hospital_id:
        return requested_hospital_id
    hospitals = db.execute("SELECT id FROM hospitals WHERE status='active' ORDER BY created_at").fetchall()
    if len(hospitals) == 1:
        return hospitals[0]["id"]
    if not hospitals:
        raise HTTPException(status_code=409, detail="The platform has no active hospital yet")
    raise HTTPException(status_code=422, detail="Select a hospital when creating an account")


def _user_payload(db, row, requested_hospital_id: str | None = None) -> dict:
    user = safe_user(row)
    memberships = db.execute(
        """SELECT m.hospital_id,m.role,m.status,h.name AS hospital_name
           FROM user_hospital_memberships m JOIN hospitals h ON h.id=m.hospital_id
           WHERE m.user_id=? ORDER BY h.name""",
        (row["id"],),
    ).fetchall()
    user["memberships"] = [
        {"hospital_id": item["hospital_id"], "hospital_name": item["hospital_name"],
         "role": "admin" if item["role"] == "hospital_admin" else item["role"],
         "status": item["status"]}
        for item in memberships
    ]
    if user["role"] == "platform_owner":
        return user
    active = [item for item in memberships if item["status"] == "active"]
    if requested_hospital_id:
        selected = next((item for item in active if item["hospital_id"] == requested_hospital_id), None)
        if not selected:
            raise HTTPException(status_code=403, detail="You are not an active member of the selected hospital")
    elif len(active) == 1:
        selected = active[0]
    elif len(active) > 1:
        raise HTTPException(status_code=422, detail="Select a hospital to sign in")
    else:
        raise HTTPException(status_code=403, detail="Your account has no active hospital membership")
    if selected:
        user["role"] = "admin" if selected["role"] == "hospital_admin" else selected["role"]
        user["hospital_id"] = selected["hospital_id"]
        user["hospital_name"] = selected["hospital_name"]
    return user


@router.get("/hospitals")
def public_hospitals():
    with connect() as db:
        rows = db.execute(
            "SELECT id,name,slug FROM hospitals WHERE status='active' ORDER BY name"
        ).fetchall()
        return [dict(row) for row in rows]


@router.get("/permissions")
def current_permissions(user: dict = Depends(get_current_user)):
    return {"role": user["role"], "hospital_id": user.get("hospital_id"),
            "permissions": ROLE_PERMISSIONS.get(user["role"], [])}


@router.get("/platform/hospitals")
def list_hospitals(user: dict = Depends(require_roles("platform_owner"))):
    with connect() as db:
        rows = db.execute(
            """SELECT h.id,h.name,h.slug,h.status,h.created_at,
                      COUNT(DISTINCT CASE WHEN m.role='hospital_admin' AND m.status='active' THEN m.user_id END) AS admin_count,
                      COUNT(DISTINCT CASE WHEN m.status='active' THEN m.user_id END) AS member_count
               FROM hospitals h LEFT JOIN user_hospital_memberships m ON m.hospital_id=h.id
               GROUP BY h.id ORDER BY h.created_at DESC"""
        ).fetchall()
        return [dict(row) for row in rows]


@router.get("/platform/hospitals/{hospital_id}/staff")
def platform_hospital_staff(hospital_id: str, user: dict = Depends(require_roles("platform_owner"))):
    with connect() as db:
        if not db.execute("SELECT 1 FROM hospitals WHERE id=?", (hospital_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Hospital not found")
        return staff_roster(db, hospital_id)


@router.get("/platform/hospital-admin-requests")
def list_hospital_admin_requests(user: dict = Depends(require_roles("platform_owner"))):
    with connect() as db:
        rows = db.execute(
            """SELECT id,email_cipher,request_cipher,created_at
               FROM hospital_admin_requests WHERE status='pending' ORDER BY created_at"""
        ).fetchall()
        return [
            {
                "id": row["id"],
                "email": decrypt_text(row["email_cipher"]),
                **decrypt_json(row["request_cipher"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]


@router.post("/platform/hospital-admin-requests/{request_id}/decision")
def decide_hospital_admin_request(
    request_id: str,
    payload: HospitalAdminDecision,
    user: dict = Depends(require_roles("platform_owner")),
):
    now = utc_now().isoformat()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        application = db.execute(
            "SELECT * FROM hospital_admin_requests WHERE id=?",
            (request_id,),
        ).fetchone()
        if not application:
            raise HTTPException(status_code=404, detail="Application not found")
        if application["status"] != "pending":
            raise HTTPException(status_code=409, detail="This application has already been reviewed")

        if payload.decision == "reject":
            db.execute(
                """UPDATE hospital_admin_requests
                   SET status='rejected',email_cipher=?,password_hash=NULL,request_cipher=?,
                   reviewed_by=?,reviewed_at=?
                   WHERE id=? AND status='pending'""",
                (encrypt_text(""), encrypt_json({}), user["id"], now, request_id),
            )
            audit(
                db, user["id"], user["role"], "hospital_admin.application.reject",
                "hospital_admin_request", request_id,
            )
            return {"id": request_id, "status": "rejected"}

        email = decrypt_text(application["email_cipher"])
        if db.execute("SELECT 1 FROM users WHERE email_key=?", (application["email_key"],)).fetchone():
            raise HTTPException(status_code=409, detail="An account with this email already exists")
        details = decrypt_json(application["request_cipher"])
        hospital_name = details["hospital_name"]
        hospital_slug = details["hospital_slug"]
        if db.execute("SELECT 1 FROM hospitals WHERE slug=?", (hospital_slug,)).fetchone():
            raise HTTPException(
                status_code=409,
                detail="This hospital URL is already in use. Reject the application and ask the applicant to resubmit with a different URL.",
            )

        hospital_id = str(uuid4())
        account_id = str(uuid4())
        db.execute(
            "INSERT INTO hospitals(id,name,slug,status,created_at) VALUES(?,?,?,?,?)",
            (hospital_id, hospital_name, hospital_slug, "active", now),
        )
        db.execute(
            """INSERT INTO users
               (id,email_key,email_cipher,password_hash,role,status,profile_cipher,created_at,approved_by)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (
                account_id,
                application["email_key"],
                application["email_cipher"],
                application["password_hash"],
                "hospital_admin",
                "active",
                encrypt_json({
                    "full_name": details["full_name"],
                    "specialty": "",
                    "role_requested": "hospital_admin",
                    "consent_policy_version": "prototype-v1",
                }),
                now,
                user["id"],
            ),
        )
        db.execute(
            """INSERT INTO user_hospital_memberships
               (user_id,hospital_id,role,status,approved_by,created_at)
               VALUES(?,?,'hospital_admin','active',?,?)""",
            (account_id, hospital_id, user["id"], now),
        )
        db.execute(
            """INSERT INTO privacy_consents(user_id,purpose,policy_version,granted,created_at)
               VALUES(?,'staff_workspace','prototype-v1',1,?)""",
            (account_id, now),
        )
        db.execute(
            """UPDATE hospital_admin_requests SET status='approved',email_cipher=?,
               password_hash=NULL,request_cipher=?,reviewed_by=?,reviewed_at=?,hospital_id=?
               WHERE id=? AND status='pending'""",
            (encrypt_text(""), encrypt_json({}), user["id"], now, hospital_id, request_id),
        )
        audit(db, user["id"], user["role"], "hospital.create", "hospital", hospital_id)
        audit(
            db, user["id"], user["role"], "hospital_admin.application.approve",
            "hospital_admin_request", request_id, hospital_id=hospital_id,
        )
        return {
            "id": request_id,
            "status": "approved",
            "hospital_id": hospital_id,
            "account_id": account_id,
        }


@router.get("/platform/audit-events")
def platform_audit_events(
    limit: int = Query(default=100, ge=1, le=500),
    hospital_id: str | None = None,
    user: dict = Depends(require_roles("platform_owner")),
):
    with connect() as db:
        if hospital_id:
            rows = db.execute(
                """SELECT id,actor_id,actor_role,action,resource_type,resource_id,outcome,
                          created_at,hospital_id
                   FROM audit_events WHERE hospital_id=? ORDER BY created_at DESC LIMIT ?""",
                (hospital_id, limit),
            ).fetchall()
        else:
            rows = db.execute(
                """SELECT id,actor_id,actor_role,action,resource_type,resource_id,outcome,
                          created_at,hospital_id
                   FROM audit_events ORDER BY created_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        audit(db, user["id"], "platform_owner", "platform.audit.read", "audit_events",
              hospital_id=hospital_id)
        return [dict(row) for row in rows]


@router.post("/platform/hospitals", status_code=201)
def create_hospital(payload: HospitalCreateRequest, user: dict = Depends(require_roles("platform_owner"))):
    name = payload.name.strip()
    slug = payload.slug or re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
    if len(slug) < 2:
        raise HTTPException(status_code=422, detail="Hospital name must produce a valid URL slug")
    hospital_id = str(uuid4())
    now = utc_now().isoformat()
    with connect() as db:
        if db.execute("SELECT 1 FROM hospitals WHERE slug=?", (slug,)).fetchone():
            raise HTTPException(status_code=409, detail="A hospital with that URL slug already exists")
        db.execute(
            "INSERT INTO hospitals(id,name,slug,status,created_at) VALUES(?,?,?,?,?)",
            (hospital_id, name, slug, "active", now),
        )
        audit(db, user["id"], "platform_owner", "hospital.create", "hospital", hospital_id)
    return {"id": hospital_id, "name": name, "slug": slug, "status": "active", "created_at": now}


@router.patch("/platform/hospitals/{hospital_id}")
def update_hospital_status(
    hospital_id: str,
    payload: HospitalStatusRequest,
    user: dict = Depends(require_roles("platform_owner")),
):
    with connect() as db:
        hospital = db.execute("SELECT id FROM hospitals WHERE id=?", (hospital_id,)).fetchone()
        if not hospital:
            raise HTTPException(status_code=404, detail="Hospital not found")
        db.execute("UPDATE hospitals SET status=? WHERE id=?", (payload.status, hospital_id))
        audit(db, user["id"], "platform_owner", f"hospital.{payload.status}", "hospital",
              hospital_id, hospital_id=hospital_id)
    return {"id": hospital_id, "status": payload.status}


@router.delete("/platform/hospitals/{hospital_id}")
def delete_hospital(
    hospital_id: str,
    payload: HospitalDeleteRequest,
    user: dict = Depends(require_roles("platform_owner")),
):
    with connect() as db:
        hospital = db.execute(
            "SELECT id,slug FROM hospitals WHERE id=?", (hospital_id,)
        ).fetchone()
        if not hospital:
            raise HTTPException(status_code=404, detail="Hospital not found")
        if payload.confirmation_slug != hospital["slug"]:
            raise HTTPException(status_code=422, detail="Confirmation must exactly match the hospital URL slug")

        db.execute("BEGIN IMMEDIATE")
        for table in (
            "alerts", "vital_observations", "clinical_records", "orders",
            "payments", "encounters", "validation_reviews", "validation_cases",
        ):
            db.execute(f"DELETE FROM {table} WHERE hospital_id=?", (hospital_id,))
        db.execute("DELETE FROM patient_hospital_links WHERE hospital_id=?", (hospital_id,))
        db.execute("UPDATE hospital_admin_requests SET hospital_id=NULL WHERE hospital_id=?", (hospital_id,))
        db.execute("UPDATE audit_events SET hospital_id=NULL WHERE hospital_id=?", (hospital_id,))
        db.execute("DELETE FROM hospitals WHERE id=?", (hospital_id,))
        audit(
            db, user["id"], "platform_owner", "hospital.delete", "hospital",
            hospital_id, hospital_id=None,
        )
    return {"id": hospital_id, "status": "deleted"}


@router.post("/platform/hospitals/{hospital_id}/invitations", status_code=201)
def create_hospital_invitation(
    hospital_id: str,
    payload: InvitationRequest,
    user: dict = Depends(require_roles("platform_owner", "admin")),
):
    if user["role"] == "admin":
        if user.get("hospital_id") != hospital_id or payload.role == "hospital_admin":
            raise HTTPException(status_code=403, detail="Hospital administrators may invite staff only to their hospital")
    now = utc_now()
    token = secrets.token_urlsafe(32)
    email_key = email_lookup(payload.email)
    invitation_id = str(uuid4())
    expires_at = (now + timedelta(days=7)).isoformat()
    with connect() as db:
        if not db.execute("SELECT 1 FROM hospitals WHERE id=? AND status='active'", (hospital_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Hospital not found")
        existing_user = db.execute(
            "SELECT id,role FROM users WHERE email_key=?", (email_key,)
        ).fetchone()
        if existing_user:
            existing_role = "hospital_admin" if existing_user["role"] == "admin" else existing_user["role"]
            if existing_role != payload.role:
                raise HTTPException(status_code=409, detail="Invitation role must match the existing account role")
            if db.execute(
                "SELECT 1 FROM user_hospital_memberships WHERE user_id=? AND hospital_id=?",
                (existing_user["id"], hospital_id),
            ).fetchone():
                raise HTTPException(status_code=409, detail="This user is already a member of the hospital")
        db.execute(
            """INSERT INTO hospital_invitations
               (id,hospital_id,email_key,email_cipher,role,token_hash,created_by,created_at,expires_at)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (invitation_id, hospital_id, email_key, encrypt_text(payload.email.strip().casefold()), payload.role,
             hashlib.sha256(token.encode("ascii")).hexdigest(), user["id"], now.isoformat(), expires_at),
        )
        audit(db, user["id"], user["role"], "hospital.invitation.create", "invitation",
              invitation_id, hospital_id=hospital_id)
    return {"id": invitation_id, "token": token, "role": payload.role,
            "email": payload.email.strip().casefold(), "expires_at": expires_at}


@router.post("/accept-invitation", status_code=201)
def accept_hospital_invitation(payload: InvitationAcceptance):
    token_hash = hashlib.sha256(payload.token.encode("ascii")).hexdigest()
    now = utc_now()
    with connect() as db:
        invitation = db.execute(
            """SELECT * FROM hospital_invitations WHERE token_hash=? AND accepted_at IS NULL
               AND expires_at>?""",
            (token_hash, now.isoformat()),
        ).fetchone()
        if not invitation:
            raise HTTPException(status_code=404, detail="Invitation is invalid or expired")
        invitation_email = decrypt_text(invitation["email_cipher"])
        if db.execute("SELECT 1 FROM users WHERE email_key=?", (invitation["email_key"],)).fetchone():
            raise HTTPException(status_code=409, detail="This email already has an account; contact a hospital administrator")
        user_id = str(uuid4())
        role = invitation["role"]
        status = "active" if role == "hospital_admin" else "pending"
        profile = {"full_name": payload.full_name.strip(), "specialty": payload.specialty.strip(),
                   "role_requested": role, "consent_policy_version": "prototype-v1"}
        db.execute(
            """INSERT INTO users(id,email_key,email_cipher,password_hash,role,status,profile_cipher,created_at)
               VALUES(?,?,?,?,?,?,?,?)""",
            (user_id, invitation["email_key"], invitation["email_cipher"],
             password_hash(payload.password), role, status, encrypt_json(profile), now.isoformat()),
        )
        db.execute(
            """INSERT INTO user_hospital_memberships(user_id,hospital_id,role,status,created_at)
               VALUES(?,?,?,?,?)""",
            (user_id, invitation["hospital_id"], role, status, now.isoformat()),
        )
        db.execute(
            """INSERT INTO privacy_consents(user_id,purpose,policy_version,granted,created_at)
               VALUES(?,?,?,?,?)""",
            (user_id, "staff_workspace", "prototype-v1", 1, now.isoformat()),
        )
        db.execute("UPDATE hospital_invitations SET accepted_at=? WHERE id=?",
                   (now.isoformat(), invitation["id"]))
        audit(db, user_id, role, "hospital.invitation.accept", "invitation",
              invitation["id"], hospital_id=invitation["hospital_id"])
    return {"status": status, "message": "Invitation accepted. Sign in to continue.",
            "email": invitation_email}


@router.post("/accept-invitation/existing", status_code=201)
def accept_invitation_for_existing_user(
    payload: ExistingInvitationAcceptance,
    user: dict = Depends(get_current_user),
):
    token_hash = hashlib.sha256(payload.token.encode("ascii")).hexdigest()
    now = utc_now()
    with connect() as db:
        invitation = db.execute(
            """SELECT * FROM hospital_invitations WHERE token_hash=? AND accepted_at IS NULL
               AND expires_at>?""",
            (token_hash, now.isoformat()),
        ).fetchone()
        if not invitation:
            raise HTTPException(status_code=404, detail="Invitation is invalid or expired")
        row = db.execute("SELECT email_key,role FROM users WHERE id=?", (user["id"],)).fetchone()
        if not row or row["email_key"] != invitation["email_key"]:
            raise HTTPException(status_code=403, detail="This invitation was issued to a different email address")
        existing_role = "hospital_admin" if row["role"] == "admin" else row["role"]
        if existing_role != invitation["role"]:
            raise HTTPException(status_code=403, detail="Invitation role does not match your account role")
        if db.execute(
            "SELECT 1 FROM user_hospital_memberships WHERE user_id=? AND hospital_id=?",
            (user["id"], invitation["hospital_id"]),
        ).fetchone():
            raise HTTPException(status_code=409, detail="You are already a member of this hospital")
        role = invitation["role"]
        status = "active" if role == "hospital_admin" else "pending"
        db.execute(
            """INSERT INTO user_hospital_memberships(user_id,hospital_id,role,status,created_at)
               VALUES(?,?,?,?,?)""",
            (user["id"], invitation["hospital_id"], role, status, now.isoformat()),
        )
        db.execute("UPDATE hospital_invitations SET accepted_at=? WHERE id=?",
                   (now.isoformat(), invitation["id"]))
        audit(db, user["id"], role, "hospital.invitation.accept", "invitation",
              invitation["id"], hospital_id=invitation["hospital_id"])
    return {"status": status, "hospital_id": invitation["hospital_id"],
            "message": "Invitation accepted."}


@router.post("/join-hospital", status_code=201)
def join_hospital(
    payload: JoinHospitalRequest,
    user: dict = Depends(require_roles("patient")),
):
    now = utc_now().isoformat()
    with connect() as db:
        hospital = db.execute(
            "SELECT 1 FROM hospitals WHERE id=? AND status='active'", (payload.hospital_id,)
        ).fetchone()
        if not hospital:
            raise HTTPException(status_code=404, detail="Hospital not found")
        patient = db.execute("SELECT id FROM patients WHERE user_id=?", (user["id"],)).fetchone()
        if not patient:
            raise HTTPException(status_code=409, detail="Patient profile is missing")
        db.execute(
            """INSERT OR IGNORE INTO user_hospital_memberships(user_id,hospital_id,role,status,created_at)
               VALUES(?,?,?,?,?)""",
            (user["id"], payload.hospital_id, "patient", "active", now),
        )
        db.execute(
            """INSERT OR IGNORE INTO patient_hospital_links(patient_id,hospital_id,linked_at)
               VALUES(?,?,?)""",
            (patient["id"], payload.hospital_id, now),
        )
        audit(db, user["id"], "patient", "patient.hospital_link", "hospital",
              payload.hospital_id, hospital_id=payload.hospital_id)
    return {"hospital_id": payload.hospital_id, "status": "active"}


@router.post("/platform/hospitals/{hospital_id}/support-access", status_code=201)
def grant_support_access(
    hospital_id: str,
    payload: SupportAccessRequest,
    user: dict = Depends(require_roles("platform_owner")),
):
    now = utc_now()
    grant_id = str(uuid4())
    expires = now + timedelta(minutes=payload.duration_minutes)
    with connect() as db:
        if not db.execute("SELECT 1 FROM hospitals WHERE id=? AND status='active'", (hospital_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Hospital not found")
        db.execute(
            """INSERT INTO support_access_grants
               (id,hospital_id,owner_id,reason,created_at,expires_at) VALUES(?,?,?,?,?,?)""",
            (grant_id, hospital_id, user["id"], payload.reason.strip(), now.isoformat(), expires.isoformat()),
        )
        audit(db, user["id"], "platform_owner", "support_access.grant", "hospital",
              hospital_id, hospital_id=hospital_id)
    return {"id": grant_id, "hospital_id": hospital_id,
            "expires_at": expires.isoformat(), "reason": payload.reason.strip()}


@router.get("/platform/support-access")
def list_support_access(user: dict = Depends(require_roles("platform_owner"))):
    with connect() as db:
        rows = db.execute(
            """SELECT g.id,g.hospital_id,h.name AS hospital_name,g.reason,g.created_at,g.expires_at
               FROM support_access_grants g JOIN hospitals h ON h.id=g.hospital_id
               WHERE g.owner_id=? AND g.revoked_at IS NULL AND g.expires_at>?
               ORDER BY g.created_at DESC""",
            (user["id"], utc_now().isoformat()),
        ).fetchall()
        return [dict(row) for row in rows]


@router.delete("/platform/support-access/{grant_id}")
def revoke_support_access(grant_id: str, user: dict = Depends(require_roles("platform_owner"))):
    now = utc_now().isoformat()
    with connect() as db:
        grant = db.execute(
            "SELECT hospital_id FROM support_access_grants WHERE id=? AND owner_id=? AND revoked_at IS NULL",
            (grant_id, user["id"]),
        ).fetchone()
        if not grant:
            raise HTTPException(status_code=404, detail="Active support grant not found")
        db.execute("UPDATE support_access_grants SET revoked_at=? WHERE id=?", (now, grant_id))
        audit(db, user["id"], "platform_owner", "support_access.revoke", "hospital",
              grant["hospital_id"], hospital_id=grant["hospital_id"])
    return {"id": grant_id, "revoked_at": now}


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
                user = _user_payload(db, row, payload.hospital_id)
                token = create_session(db, row["id"])
                audit(db, row["id"], row["role"], "auth.login", "user", row["id"])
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
        rows = db.execute(
            """SELECT u.*,m.role AS hospital_role,m.created_at AS membership_created_at
               FROM user_hospital_memberships m JOIN users u ON u.id=m.user_id
               WHERE m.hospital_id=? AND m.status='pending' AND m.role!='patient'
               ORDER BY m.created_at""",
            (user["hospital_id"],),
        ).fetchall()
        return [{"id": row["id"], "email": decrypt_text(row["email_cipher"]),
                 "role": row["hospital_role"], "created_at": row["membership_created_at"],
                 **decrypt_json(row["profile_cipher"])} for row in rows]


@router.post("/staff/{user_id}/decision")
def decide_staff(user_id: str, payload: UserDecision, user: dict = Depends(require_roles("admin"))):
    new_status = "active" if payload.decision == "approve" else "rejected"
    with connect() as db:
        target = db.execute(
            """SELECT role,status FROM user_hospital_memberships
               WHERE user_id=? AND hospital_id=?""",
            (user_id, user["hospital_id"]),
        ).fetchone()
        if not target or target["role"] not in STAFF_SIGNUP_ROLES or target["status"] != "pending":
            raise HTTPException(status_code=404, detail="Pending staff account not found")
        db.execute(
            """UPDATE user_hospital_memberships SET status=?,approved_by=?
               WHERE user_id=? AND hospital_id=?""",
            (new_status, user["id"], user_id, user["hospital_id"]),
        )
        if payload.decision == "approve":
            db.execute("UPDATE users SET status='active' WHERE id=?", (user_id,))
        else:
            has_active_membership = db.execute(
                "SELECT 1 FROM user_hospital_memberships WHERE user_id=? AND status='active' LIMIT 1",
                (user_id,),
            ).fetchone()
            if not has_active_membership:
                db.execute("UPDATE users SET status='rejected' WHERE id=?", (user_id,))
        audit(db, user["id"], user["role"], f"staff.{payload.decision}", "user",
              user_id, hospital_id=user["hospital_id"])
    return {"id": user_id, "status": new_status}

