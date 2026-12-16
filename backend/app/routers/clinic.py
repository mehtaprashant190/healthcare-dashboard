from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator

from app.models.patient import PatientRegistrationRequest, RiskFactors, VitalSigns
from app.routers.auth import get_current_user, require_roles
from app.services.clinic_service import (
    assigned_to_encounter, audit_read, available_doctors, create_patient_profile, encounter_wait_estimate,
    get_patient, patient_for_user, serialize_encounter, serialize_order, serialize_work_order, wait_estimates,
    staff_roster,
)
from app.services.secure_store import (
    audit, connect, decrypt_json, encrypt_json, encrypt_text, utc_now,
)
from app.services.triage_ai import AITriageEngine

router = APIRouter(prefix="/api/clinic", tags=["Patient Care Workspace"])
ACTIVE_ENCOUNTERS = ("waiting", "attended", "in_consultation")


def _audit_clinic(db, user: dict, action: str, resource_type: str, resource_id: str | None = None) -> None:
    audit(db, user["id"], user["role"], action, resource_type, resource_id,
          hospital_id=user.get("hospital_id"))


class IntakeRequest(BaseModel):
    symptoms: list[str] = Field(min_length=1, max_length=25)
    vitals: VitalSigns
    risk_factors: RiskFactors = Field(default_factory=RiskFactors)
    chief_complaint: str = Field(min_length=3, max_length=500)
    medical_history: str = Field(default="", max_length=5000)
    allergies: list[str] = Field(default_factory=list, max_length=30)
    current_medications: list[str] = Field(default_factory=list, max_length=50)
    requested_doctor_id: str | None = None
    patient_or_carer_concern: bool = False


class ClinicalRecordRequest(BaseModel):
    record_type: str = Field(pattern="^(assessment|progress_note|discharge|history|other)$")
    body: dict = Field(min_length=1)
    encounter_id: str | None = None


class OrderRequest(BaseModel):
    kind: str = Field(pattern="^(test|medication|advice)$")
    details: dict = Field(min_length=1)
    encounter_id: str


class OrderBatchRequest(BaseModel):
    kind: str = Field(pattern="^(test|medication)$")
    items: list[dict] = Field(min_length=1, max_length=20)
    instructions: str = Field(default="", max_length=1000)


class OrderAttachment(BaseModel):
    filename: str = Field(min_length=1, max_length=180)
    content_type: str = Field(pattern="^(application/pdf|image/png|image/jpeg|text/plain|text/csv)$")
    content_base64: str = Field(min_length=4, max_length=7_000_000)

    @field_validator("filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized or normalized in {".", ".."} or any(char in normalized for char in ("/", "\\", "\r", "\n")):
            raise ValueError("Attachment filename must be a plain filename")
        return normalized

    @field_validator("content_base64")
    @classmethod
    def validate_content(cls, value: str) -> str:
        try:
            content = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("Attachment must contain valid base64 data") from exc
        if not content or len(content) > 5 * 1024 * 1024:
            raise ValueError("Attachment must be between 1 byte and 5 MB")
        return value


class CompleteOrderRequest(BaseModel):
    status: str = Field(pattern="^(completed|dispensed|cancelled)$")
    result: dict | None = None
    attachment: OrderAttachment | None = None


class StaffShiftActionRequest(BaseModel):
    action: str = Field(pattern="^(start|break|resume|end)$")


class PriorityRequest(BaseModel):
    priority_score: float = Field(ge=0, le=100)
    reason: str = Field(min_length=8, max_length=1000)


class EncounterTriageStatusRequest(BaseModel):
    status: str | None = None
    triage_status: str | None = None
    esi_level: int | None = Field(None, ge=1, le=5)
    priority_score: float | None = Field(None, ge=0, le=100)
    reason: str | None = Field(None, max_length=1000)


class AssignDoctorRequest(BaseModel):
    doctor_id: str
    reason: str = Field(min_length=5, max_length=500)


class FeeRequest(BaseModel):
    amount_minor: int = Field(ge=0, le=100000000)
    currency: str = Field(pattern="^[A-Z]{3}$")


class PaymentMarkRequest(BaseModel):
    status: str = Field(pattern="^(paid|waived|refunded)$")
    note: str = Field(default="", max_length=500)


class ObservationRequest(BaseModel):
    vitals: VitalSigns


class ProviderStatusRequest(BaseModel):
    status: str = Field(pattern="^(available|on_break|off_duty)$")


class ExtensionConfigRequest(BaseModel):
    enabled: bool = False
    config: dict = Field(default_factory=dict)


@router.get("/doctors")
def list_doctors(user: dict = Depends(get_current_user)):
    hospital_id = user.get("hospital_id")
    if not hospital_id:
        raise HTTPException(status_code=403, detail="A hospital workspace is required")
    with connect() as db:
        return available_doctors(db, hospital_id)


@router.get("/queues")
def list_doctor_queues(user: dict = Depends(get_current_user)):
    if user["role"] not in {"patient", "doctor", "nurse", "reception", "admin"} or not user.get("hospital_id"):
        raise HTTPException(status_code=403, detail="Queue view is not available to this role")
    with connect() as db:
        return wait_estimates(db, user["hospital_id"])


@router.get("/catalogs")
def order_catalogs(user: dict = Depends(require_roles("doctor", "nurse"))):
    return {
        "tests": [
            {"code": "cbc", "name": "Complete blood count"},
            {"code": "cmp", "name": "Comprehensive metabolic panel"},
            {"code": "urinalysis", "name": "Urinalysis"},
            {"code": "ecg", "name": "12-lead ECG"},
            {"code": "chest_xray", "name": "Chest radiograph"},
            {"code": "glucose", "name": "Point-of-care glucose"},
            {"code": "troponin", "name": "Cardiac troponin"},
            {"code": "viral_panel", "name": "Respiratory viral panel"},
        ],
        "medication_order_fields": ["medicine", "dose", "route", "frequency", "duration", "quantity", "pharmacy_notes"],
        "note": "Templates are clinician-entered order aids, not automatic test or medication recommendations. Verify allergies, interactions, age, pregnancy, local formulary, and scope before signing.",
    }


@router.post("/recommend")
def recommend_care(payload: IntakeRequest, user: dict = Depends(require_roles("patient"))):
    with connect() as db:
        patient = patient_for_user(db, user["id"], user["hospital_id"])
        if not patient:
            raise HTTPException(status_code=409, detail="Patient profile is missing")
        consent = db.execute("SELECT granted FROM privacy_consents WHERE user_id=? AND purpose='care_processing' ORDER BY created_at DESC LIMIT 1", (user["id"],)).fetchone()
        if not consent or not consent["granted"]:
            raise HTTPException(status_code=403, detail="Current care-processing consent is required to submit an encounter")
        profile = decrypt_json(patient["profile_cipher"])
        if profile.get("age") is None:
            raise HTTPException(status_code=422, detail="Add age in your profile before triage")
        request = PatientRegistrationRequest(
            name=profile.get("full_name", "Patient"), age=profile["age"], age_months=profile.get("age_months"), gender=profile.get("gender") or "Other",
            chief_complaint=payload.chief_complaint, symptoms=payload.symptoms,
            vitals=payload.vitals, risk_factors=payload.risk_factors, patient_or_carer_concern=payload.patient_or_carer_concern,
        )
        triage = AITriageEngine.assess_patient(request).model_dump(mode="json")
        doctors = available_doctors(db, user["hospital_id"])
        candidates = set(value.casefold() for value in triage["recommended_specialties"])
        triage["available_doctors"] = [doctor for doctor in doctors
            if any(doctor["specialty"].casefold() in option or option in doctor["specialty"].casefold() for option in candidates)]
        return {"triage": triage, "doctors": triage["available_doctors"]}


@router.post("/intake", status_code=201)
def submit_intake(payload: IntakeRequest, user: dict = Depends(require_roles("patient"))):
    now = utc_now().isoformat()
    with connect() as db:
        patient = patient_for_user(db, user["id"], user["hospital_id"])
        if not patient:
            raise HTTPException(status_code=409, detail="Patient profile is missing")
        consent = db.execute("SELECT granted FROM privacy_consents WHERE user_id=? AND purpose='care_processing' ORDER BY created_at DESC LIMIT 1", (user["id"],)).fetchone()
        if not consent or not consent["granted"]:
            raise HTTPException(status_code=403, detail="Current care-processing consent is required to submit an encounter")
        profile = decrypt_json(patient["profile_cipher"])
        if profile.get("age") is None:
            raise HTTPException(status_code=422, detail="Add age in your profile before submitting symptoms")
        doctors = {d["id"]: d for d in available_doctors(db, user["hospital_id"])}
        if payload.requested_doctor_id and payload.requested_doctor_id not in doctors:
            raise HTTPException(status_code=422, detail="Selected doctor is not an active provider")
        request = PatientRegistrationRequest(
            name=profile.get("full_name", "Patient"), age=profile["age"], age_months=profile.get("age_months"), gender=profile.get("gender") or "Other",
            chief_complaint=payload.chief_complaint, symptoms=payload.symptoms,
            vitals=payload.vitals, risk_factors=payload.risk_factors, patient_or_carer_concern=payload.patient_or_carer_concern,
        )
        triage = AITriageEngine.assess_patient(request).model_dump(mode="json")
        doctor_options = available_doctors(db, user["hospital_id"])
        recommended = [value.casefold() for value in triage["recommended_specialties"]]
        triage["available_doctors"] = [doctor for doctor in doctor_options
            if any(doctor["specialty"].casefold() in option or option in doctor["specialty"].casefold() for option in recommended)]
        recommended_doctors = triage["available_doctors"]
        selected_doctor = doctors.get(payload.requested_doctor_id) if payload.requested_doctor_id else next(
            (doctor for doctor in recommended_doctors if doctor["status"] == "available"),
            recommended_doctors[0] if recommended_doctors else None,
        )
        if selected_doctor:
            specialty = selected_doctor["specialty"]
        else:
            specialty = triage["recommended_specialty"]
        encounter_id = str(uuid4())
        priority = float(triage["priority_score"])
        db.execute("""INSERT INTO encounters(id,patient_id,requested_doctor_id,selected_specialty,status,esi_level,
                      priority_score,queue_priority,created_at,updated_at,symptoms_cipher,vitals_cipher,triage_cipher)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (encounter_id, patient["id"], selected_doctor["id"] if selected_doctor else None, specialty, "waiting",
                    triage["esi_level"], priority, priority, now, now,
                    encrypt_json({"chief_complaint": payload.chief_complaint, "symptoms": payload.symptoms,
                                 "medical_history": payload.medical_history, "allergies": payload.allergies,
                                 "current_medications": payload.current_medications,
                                 "patient_or_carer_concern": payload.patient_or_carer_concern,
                                 "risk_factors": payload.risk_factors.model_dump()}),
                    encrypt_json(payload.vitals.model_dump()), encrypt_json(triage)))
        db.execute("INSERT INTO clinical_records(id,patient_id,encounter_id,author_id,record_type,body_cipher,created_at) VALUES(?,?,?,?,?,?,?)",
                   (str(uuid4()), patient["id"], encounter_id, user["id"], "patient_intake",
                    encrypt_json({"medical_history": payload.medical_history, "allergies": payload.allergies,
                                  "current_medications": payload.current_medications,
                                  "chief_complaint": payload.chief_complaint, "symptoms": payload.symptoms,
                                  "patient_or_carer_concern": payload.patient_or_carer_concern}), now))
        _audit_clinic(db, user, "patient.intake", "encounter", encounter_id)
        db.execute("UPDATE encounters SET hospital_id=? WHERE id=?", (user["hospital_id"], encounter_id))
        db.execute("UPDATE clinical_records SET hospital_id=? WHERE encounter_id=?", (user["hospital_id"], encounter_id))
        fee = db.execute(
            "SELECT value_cipher FROM hospital_settings WHERE hospital_id=? AND key='visit_fee'",
            (user["hospital_id"],),
        ).fetchone()
        return {"encounter": serialize_encounter(db, db.execute(
                    "SELECT * FROM encounters WHERE id=? AND hospital_id=?",
                    (encounter_id, user["hospital_id"]),
                ).fetchone(), include_clinical=True),
                "triage": triage, "fee_configured": bool(fee)}


@router.get("/my/encounters")
def my_encounters(user: dict = Depends(require_roles("patient"))):
    with connect() as db:
        patient = patient_for_user(db, user["id"], user["hospital_id"])
        if not patient:
            return []
        rows = db.execute(
            "SELECT * FROM encounters WHERE patient_id=? AND hospital_id=? ORDER BY created_at DESC",
            (patient["id"], user["hospital_id"]),
        ).fetchall()
        provider_estimates = {doctor["id"]: doctor for doctor in wait_estimates(db, user["hospital_id"])}
        results = []
        for row in rows:
            item = serialize_encounter(db, row, include_clinical=True)
            item["patients_ahead"], item["estimated_wait_min"] = encounter_wait_estimate(db, row)
            doctor_id = row["assigned_doctor_id"] or row["requested_doctor_id"]
            provider = provider_estimates.get(doctor_id)
            item["provider_status"] = provider["status"] if provider else None
            results.append(item)
        return results


@router.get("/my/export")
def export_my_records(user: dict = Depends(require_roles("patient"))):
    with connect() as db:
        patient = patient_for_user(db, user["id"], user["hospital_id"])
        if not patient:
            raise HTTPException(status_code=404, detail="Patient profile not found")
        records = db.execute("SELECT * FROM clinical_records WHERE patient_id=? AND hospital_id=? ORDER BY created_at", (patient["id"], user["hospital_id"])).fetchall()
        encounters = db.execute("SELECT * FROM encounters WHERE patient_id=? AND hospital_id=? ORDER BY created_at", (patient["id"], user["hospital_id"])).fetchall()
        observations = db.execute("SELECT * FROM vital_observations WHERE patient_id=? AND hospital_id=? ORDER BY created_at", (patient["id"], user["hospital_id"])).fetchall()
        orders = db.execute("SELECT * FROM orders WHERE patient_id=? AND hospital_id=? ORDER BY created_at", (patient["id"], user["hospital_id"])).fetchall()
        payments = db.execute("SELECT * FROM payments WHERE patient_id=? AND hospital_id=? ORDER BY created_at", (patient["id"], user["hospital_id"])).fetchall()
        _audit_clinic(db, user, "patient.export", "patient", patient["id"])
        return {
            "patient_number": patient["patient_number"], "profile": decrypt_json(patient["profile_cipher"]),
            "records": [{"id": r["id"], "type": r["record_type"], "body": decrypt_json(r["body_cipher"]), "created_at": r["created_at"]} for r in records],
            "encounters": [serialize_encounter(db, r, include_clinical=True) for r in encounters],
            "observations": [{"id": r["id"], "vitals": decrypt_json(r["vitals_cipher"]), "news2": r["news2"], "created_at": r["created_at"]} for r in observations],
            "orders": [serialize_order(r) for r in orders],
            "payments": [{"id": r["id"], "amount_minor": r["amount_minor"], "currency": r["currency"], "status": r["status"], "created_at": r["created_at"]} for r in payments],
        }


@router.get("/queue")
def staff_queue(user: dict = Depends(require_roles("doctor", "nurse", "reception", "admin"))):
    with connect() as db:
        sql = "SELECT * FROM encounters WHERE hospital_id=? AND status IN ('waiting','attended','in_consultation')"
        values: tuple = (user["hospital_id"],)
        if user["role"] == "doctor":
            doctor = next((item for item in available_doctors(db, user["hospital_id"]) if item["id"] == user["id"]), None)
            specialty = doctor["specialty"] if doctor else ""
            sql += " AND (requested_doctor_id=? OR assigned_doctor_id=? OR (requested_doctor_id IS NULL AND assigned_doctor_id IS NULL AND lower(selected_specialty)=lower(?)))"
            values += (user["id"], user["id"], specialty)
        rows = db.execute(sql + " ORDER BY queue_priority DESC,created_at", values).fetchall()
        result = []
        for row in rows:
            item = serialize_encounter(db, row, include_clinical=user["role"] in {"doctor", "nurse"})
            profile = db.execute(
                "SELECT profile_cipher FROM patients WHERE id=?",
                (row["patient_id"],),
            ).fetchone()
            if profile and user["role"] in {"doctor", "nurse"}:
                item["patient"] = decrypt_json(profile["profile_cipher"])
            elif profile and user["role"] == "reception":
                patient_profile = decrypt_json(profile["profile_cipher"])
                item["patient"] = {
                    key: patient_profile.get(key)
                    for key in ("full_name", "age", "age_months", "gender")
                    if patient_profile.get(key) is not None
                }
            else:
                item["patient"] = {"patient_number": item["patient_number"]}
            item["patients_ahead"], item["estimated_wait_min"] = encounter_wait_estimate(db, row)
            result.append(item)
        _audit_clinic(db, user, "queue.read", "queue")
        return result


@router.get("/encounters/{encounter_id}")
def get_encounter(encounter_id: str, user: dict = Depends(get_current_user)):
    with connect() as db:
        row = db.execute(
            "SELECT * FROM encounters WHERE id=? AND hospital_id=?",
            (encounter_id, user.get("hospital_id")),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Encounter not found")
        if user["role"] == "patient":
            patient = patient_for_user(db, user["id"], user["hospital_id"])
            if not patient or row["patient_id"] != patient["id"]:
                raise HTTPException(status_code=404, detail="Encounter not found")
        elif user["role"] in {"doctor", "nurse"}:
            if user["role"] == "doctor" and not assigned_to_encounter(db, user, row):
                raise HTTPException(status_code=403, detail="This encounter is not assigned to your care team")
        else:
            raise HTTPException(status_code=403, detail="This role cannot read encounter details")
        audit_read(db, user, "encounter", encounter_id)
        return serialize_encounter(db, row, include_clinical=True)


@router.post("/encounters/{encounter_id}/claim")
def claim_encounter(encounter_id: str, user: dict = Depends(require_roles("doctor"))):
    now = utc_now().isoformat()
    with connect() as db:
        row = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Encounter not found")
        if row["requested_doctor_id"] and row["requested_doctor_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Patient selected a different doctor")
        if row["assigned_doctor_id"] and row["assigned_doctor_id"] != user["id"]:
            raise HTTPException(status_code=409, detail="Another doctor already owns this encounter")
        if not row["requested_doctor_id"] and not row["assigned_doctor_id"]:
            doctor = next((item for item in available_doctors(db, user["hospital_id"]) if item["id"] == user["id"]), None)
            specialty = doctor["specialty"] if doctor else ""
            if row["selected_specialty"] and row["selected_specialty"].casefold() != specialty.casefold():
                raise HTTPException(status_code=403, detail="This unassigned encounter is routed to a different specialty")
        db.execute("UPDATE encounters SET assigned_doctor_id=?,updated_at=? WHERE id=? AND hospital_id=?",
                   (user["id"], now, encounter_id, user["hospital_id"]))
        _audit_clinic(db, user, "encounter.claim", "encounter", encounter_id)
        updated = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        return serialize_encounter(db, updated, include_clinical=True)


@router.post("/encounters/{encounter_id}/attend")
def mark_attended(encounter_id: str, user: dict = Depends(require_roles("doctor", "nurse"))):
    now = utc_now().isoformat()
    with connect() as db:
        row = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Encounter not found")
        if user["role"] == "doctor" and not assigned_to_encounter(db, user, row):
            raise HTTPException(status_code=403, detail="This encounter is not assigned to you")
        db.execute("UPDATE encounters SET status='attended',attended_at=?,updated_at=? WHERE id=? AND hospital_id=?", (now, now, encounter_id, user["hospital_id"]))
        _audit_clinic(db, user, "encounter.attend", "encounter", encounter_id)
        return {"id": encounter_id, "status": "attended", "attended_at": now}


@router.post("/encounters/{encounter_id}/no-show")
def mark_no_show(encounter_id: str, user: dict = Depends(require_roles("doctor", "reception"))):
    now = utc_now().isoformat()
    with connect() as db:
        row = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Encounter not found")
        if user["role"] == "doctor" and not assigned_to_encounter(db, user, row):
            raise HTTPException(status_code=403, detail="This encounter is not assigned to you")
        db.execute("UPDATE encounters SET status='no_show',updated_at=? WHERE id=? AND hospital_id=?", (now, encounter_id, user["hospital_id"]))
        _audit_clinic(db, user, "encounter.no_show", "encounter", encounter_id)
    return {"id": encounter_id, "status": "no_show", "updated_at": now}


@router.post("/encounters/{encounter_id}/complete")
def complete_encounter(encounter_id: str, user: dict = Depends(require_roles("doctor", "nurse"))):
    now = utc_now().isoformat()
    with connect() as db:
        row = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Encounter not found")
        if user["role"] == "doctor" and not assigned_to_encounter(db, user, row):
            raise HTTPException(status_code=403, detail="This encounter is not assigned to you")
        db.execute("UPDATE encounters SET status='completed',updated_at=? WHERE id=? AND hospital_id=?", (now, encounter_id, user["hospital_id"]))
        _audit_clinic(db, user, "encounter.complete", "encounter", encounter_id)
    return {"id": encounter_id, "status": "completed", "updated_at": now}


@router.post("/encounters/{encounter_id}/priority")
def prioritize_encounter(encounter_id: str, payload: PriorityRequest, user: dict = Depends(require_roles("admin"))):
    now = utc_now().isoformat()
    with connect() as db:
        row = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Encounter not found")
        db.execute("UPDATE encounters SET queue_priority=?,updated_at=?,override_reason_cipher=? WHERE id=? AND hospital_id=?",
                   (payload.priority_score, now, encrypt_text(payload.reason), encounter_id, user["hospital_id"]))
        _audit_clinic(db, user, "encounter.priority_override", "encounter", encounter_id)
        return {"id": encounter_id, "queue_priority": payload.priority_score, "updated_at": now}


@router.post("/encounters/{encounter_id}/triage-status")
@router.patch("/encounters/{encounter_id}/triage-status")
@router.put("/encounters/{encounter_id}/triage-status")
def update_encounter_triage_status(encounter_id: str, payload: EncounterTriageStatusRequest, user: dict = Depends(require_roles("doctor", "nurse", "admin", "reception"))):
    now = utc_now().isoformat()
    with connect() as db:
        row = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Encounter not found")

        updates = ["updated_at=?"]
        params = [now]

        new_status = payload.status or payload.triage_status
        if new_status:
            updates.append("status=?")
            params.append(new_status)

        if payload.esi_level is not None:
            updates.append("esi_level=?")
            params.append(payload.esi_level)

        if payload.priority_score is not None:
            updates.append("priority_score=?")
            updates.append("queue_priority=?")
            params.extend([payload.priority_score, payload.priority_score])

        if payload.reason:
            updates.append("override_reason_cipher=?")
            params.append(encrypt_text(payload.reason))

        params.extend([encounter_id, user["hospital_id"]])
        query = f"UPDATE encounters SET {', '.join(updates)} WHERE id=? AND hospital_id=?"
        db.execute(query, tuple(params))
        _audit_clinic(db, user, "encounter.triage_status_update", "encounter", encounter_id)
        updated = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        return serialize_encounter(db, updated, include_clinical=False)


@router.post("/encounters/{encounter_id}/assign")
def assign_doctor(encounter_id: str, payload: AssignDoctorRequest, user: dict = Depends(require_roles("admin"))):
    with connect() as db:
        doctor = db.execute(
            """SELECT 1 FROM user_hospital_memberships WHERE user_id=? AND hospital_id=?
               AND role='doctor' AND status='active'""",
            (payload.doctor_id, user["hospital_id"]),
        ).fetchone()
        row = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Encounter not found")
        if not doctor:
            raise HTTPException(status_code=422, detail="Selected doctor is not active")
        db.execute("UPDATE encounters SET assigned_doctor_id=?,updated_at=?,override_reason_cipher=? WHERE id=? AND hospital_id=?",
                   (payload.doctor_id, utc_now().isoformat(), encrypt_text(payload.reason), encounter_id, user["hospital_id"]))
        _audit_clinic(db, user, "encounter.doctor_override", "encounter", encounter_id)
        return serialize_encounter(db, db.execute(
            "SELECT * FROM encounters WHERE id=? AND hospital_id=?",
            (encounter_id, user["hospital_id"]),
        ).fetchone(), include_clinical=False)


@router.get("/patients/{patient_id}/history")
def patient_history(patient_id: str, user: dict = Depends(get_current_user)):
    with connect() as db:
        patient = get_patient(db, patient_id, user.get("hospital_id"))
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found")
        if user["role"] == "patient":
            own = patient_for_user(db, user["id"], user["hospital_id"])
            if not own or own["id"] != patient_id:
                raise HTTPException(status_code=404, detail="Patient not found")
        elif user["role"] == "doctor":
            access = db.execute(
                """SELECT 1 FROM encounters WHERE patient_id=? AND hospital_id=?
                   AND (requested_doctor_id=? OR assigned_doctor_id=?) LIMIT 1""",
                (patient_id, user["hospital_id"], user["id"], user["id"]),
            ).fetchone()
            if not access:
                raise HTTPException(status_code=403, detail="You need an encounter assignment to view this history")
        elif user["role"] not in {"nurse", "support"}:
            raise HTTPException(status_code=403, detail="This role cannot view medical history")
        records = db.execute("SELECT * FROM clinical_records WHERE patient_id=? AND hospital_id=? ORDER BY created_at DESC", (patient_id, user["hospital_id"])).fetchall()
        encounters = db.execute("SELECT * FROM encounters WHERE patient_id=? AND hospital_id=? ORDER BY created_at DESC", (patient_id, user["hospital_id"])).fetchall()
        orders = db.execute("SELECT * FROM orders WHERE patient_id=? AND hospital_id=? ORDER BY created_at DESC", (patient_id, user["hospital_id"])).fetchall()
        observations = db.execute("SELECT * FROM vital_observations WHERE patient_id=? AND hospital_id=? ORDER BY created_at DESC LIMIT 100", (patient_id, user["hospital_id"])).fetchall()
        audit_read(db, user, "patient_history", patient_id)
        return {
            "patient_number": patient["patient_number"], "profile": decrypt_json(patient["profile_cipher"]),
            "records": [{"id": r["id"], "encounter_id": r["encounter_id"], "author_id": r["author_id"],
                         "type": r["record_type"], "body": decrypt_json(r["body_cipher"]), "created_at": r["created_at"]} for r in records],
            "encounters": [serialize_encounter(db, r, include_clinical=True) for r in encounters],
            "orders": [serialize_order(r) for r in orders],
            "observations": [{"id": r["id"], "vitals": decrypt_json(r["vitals_cipher"]), "news2": r["news2"],
                              "alert_level": r["alert_level"], "created_at": r["created_at"]} for r in observations],
        }


@router.get("/admin/staff")
def hospital_staff_roster(user: dict = Depends(require_roles("admin"))):
    with connect() as db:
        return staff_roster(db, user["hospital_id"])


@router.post("/patients/{patient_id}/records", status_code=201)
def add_clinical_record(patient_id: str, payload: ClinicalRecordRequest, user: dict = Depends(require_roles("doctor"))):
    now = utc_now().isoformat()
    with connect() as db:
        patient = get_patient(db, patient_id, user["hospital_id"])
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found")
        if not db.execute(
            """SELECT 1 FROM encounters WHERE patient_id=? AND hospital_id=?
               AND (requested_doctor_id=? OR assigned_doctor_id=?)""",
            (patient_id, user["hospital_id"], user["id"], user["id"]),
        ).fetchone():
            raise HTTPException(status_code=403, detail="You need an encounter assignment to write this record")
        if payload.encounter_id:
            encounter = db.execute(
                """SELECT patient_id,requested_doctor_id,assigned_doctor_id FROM encounters
                   WHERE id=? AND hospital_id=?""",
                (payload.encounter_id, user["hospital_id"]),
            ).fetchone()
            if not encounter or encounter["patient_id"] != patient_id or user["id"] not in {encounter["requested_doctor_id"], encounter["assigned_doctor_id"]}:
                raise HTTPException(status_code=422, detail="The selected encounter does not belong to this patient or care assignment")
        record_id = str(uuid4())
        db.execute("INSERT INTO clinical_records(id,patient_id,encounter_id,author_id,record_type,body_cipher,created_at) VALUES(?,?,?,?,?,?,?)",
                   (record_id, patient_id, payload.encounter_id, user["id"], payload.record_type, encrypt_json(payload.body), now))
        db.execute("UPDATE clinical_records SET hospital_id=? WHERE id=?", (user["hospital_id"], record_id))
        _audit_clinic(db, user, "clinical_record.create", "clinical_record", record_id)
        return {"id": record_id, "record_type": payload.record_type, "created_at": now}


@router.post("/encounters/{encounter_id}/orders", status_code=201)
def add_order(encounter_id: str, payload: OrderRequest, user: dict = Depends(require_roles("doctor"))):
    now = utc_now().isoformat()
    with connect() as db:
        encounter = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        if not encounter:
            raise HTTPException(status_code=404, detail="Encounter not found")
        if not assigned_to_encounter(db, user, encounter):
            raise HTTPException(status_code=403, detail="Claim or be assigned this encounter before ordering")
        if payload.kind == "medication":
            required_fields = ("medicine", "dose", "route", "frequency", "duration")
            if any(
                not isinstance(payload.details.get(field), str) or not payload.details[field].strip()
                for field in required_fields
            ):
                raise HTTPException(
                    status_code=422,
                    detail="Medication prescriptions require a medicine, dose, route, frequency, and duration",
                )
        if payload.kind == "test" and not payload.details.get("test"):
            raise HTTPException(status_code=422, detail="A test name is required")
        order_id = str(uuid4())
        db.execute("INSERT INTO orders(id,patient_id,encounter_id,ordered_by,kind,order_cipher,status,created_at) VALUES(?,?,?,?,?,?,?,?)",
                   (order_id, encounter["patient_id"], encounter_id, user["id"], payload.kind,
                    encrypt_json(payload.details), "requested", now))
        db.execute("UPDATE orders SET hospital_id=? WHERE id=?", (user["hospital_id"], order_id))
        _audit_clinic(db, user, f"order.{payload.kind}.create", "order", order_id)
        return {"id": order_id, "kind": payload.kind, "status": "requested", "created_at": now}


@router.post("/encounters/{encounter_id}/orders/batch", status_code=201)
def add_order_batch(
    encounter_id: str,
    payload: OrderBatchRequest,
    user: dict = Depends(require_roles("doctor")),
):
    if payload.kind == "medication":
        required_fields = ("medicine", "dose", "route", "frequency", "duration")
        if any(
            not isinstance(item.get(field), str) or not item[field].strip()
            for item in payload.items
            for field in required_fields
        ):
            raise HTTPException(
                status_code=422,
                detail="Every medication requires a medicine, dose, route, frequency, and duration",
            )
    elif any(not isinstance(item.get("test"), str) or not item["test"].strip() for item in payload.items):
        raise HTTPException(status_code=422, detail="Every test order requires a test name")

    now = utc_now().isoformat()
    bundle_id = str(uuid4())
    with connect() as db:
        encounter = db.execute(
            "SELECT * FROM encounters WHERE id=? AND hospital_id=?",
            (encounter_id, user["hospital_id"]),
        ).fetchone()
        if not encounter:
            raise HTTPException(status_code=404, detail="Encounter not found")
        if not assigned_to_encounter(db, user, encounter):
            raise HTTPException(status_code=403, detail="Claim or be assigned this encounter before ordering")

        created_orders = []
        for item in payload.items:
            details = {
                **item,
                "instructions": item.get("instructions") or payload.instructions,
                "bundle_id": bundle_id,
            }
            order_id = str(uuid4())
            db.execute(
                """INSERT INTO orders(id,patient_id,encounter_id,ordered_by,kind,order_cipher,status,created_at)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (order_id, encounter["patient_id"], encounter_id, user["id"], payload.kind,
                 encrypt_json(details), "requested", now),
            )
            db.execute("UPDATE orders SET hospital_id=? WHERE id=?", (user["hospital_id"], order_id))
            _audit_clinic(db, user, f"order.{payload.kind}.create", "order", order_id)
            created_orders.append({"id": order_id, "kind": payload.kind, "status": "requested"})
        return {"bundle_id": bundle_id, "orders": created_orders, "created_at": now}


@router.get("/orders")
def work_orders(
    user: dict = Depends(get_current_user),
    kind: str | None = Query(default=None, pattern="^(test|medication|advice)$"),
    patient_id: str | None = Query(default=None, min_length=1, max_length=100),
):
    role_kind = {"lab": "test", "pharmacy": "medication"}.get(user["role"])
    if role_kind and kind and kind != role_kind:
        raise HTTPException(status_code=403, detail="This worklist is not available to your role")
    if user["role"] not in {"doctor", "nurse", "lab", "pharmacy", "admin", "patient"}:
        raise HTTPException(status_code=403, detail="Orders are not available to this role")
    if patient_id and user["role"] not in {"lab", "pharmacy"}:
        raise HTTPException(status_code=403, detail="Patient-ID order lookup is available to laboratory and pharmacy staff")
    selected_kind = role_kind or kind
    with connect() as db:
        if user["role"] == "patient":
            patient = patient_for_user(db, user["id"], user["hospital_id"])
            rows = db.execute(
                """SELECT o.*,p.patient_number,u.profile_cipher AS prescriber_profile_cipher
                   FROM orders o JOIN patients p ON p.id=o.patient_id
                   JOIN users u ON u.id=o.ordered_by
                   WHERE o.patient_id=? AND o.hospital_id=? ORDER BY o.created_at DESC""",
                (patient["id"], user["hospital_id"]),
            ).fetchall() if patient else []
        elif user["role"] == "doctor":
            rows = db.execute("""SELECT o.*,p.patient_number FROM orders o JOIN encounters e ON e.id=o.encounter_id JOIN patients p ON p.id=o.patient_id
                                WHERE o.hospital_id=? AND e.hospital_id=?
                                  AND (e.requested_doctor_id=? OR e.assigned_doctor_id=?)
                                ORDER BY o.created_at DESC LIMIT 300""",
                               (user["hospital_id"], user["hospital_id"], user["id"], user["id"])).fetchall()
            if selected_kind:
                rows = [row for row in rows if row["kind"] == selected_kind]
        elif role_kind:
            sql = """SELECT o.*,p.patient_number FROM orders o
                     JOIN patients p ON p.id=o.patient_id
                     WHERE o.hospital_id=? AND o.kind=? AND o.status='requested'"""
            values: tuple = (user["hospital_id"], role_kind)
            if patient_id:
                sql += " AND (p.id=? OR p.patient_number=?)"
                values += (patient_id, patient_id)
            rows = db.execute(sql + " ORDER BY o.created_at", values).fetchall()
        elif selected_kind:
            rows = db.execute("SELECT o.*,p.patient_number FROM orders o JOIN patients p ON p.id=o.patient_id WHERE o.hospital_id=? AND o.kind=? ORDER BY o.created_at", (user["hospital_id"], selected_kind)).fetchall()
        else:
            rows = db.execute("SELECT o.*,p.patient_number FROM orders o JOIN patients p ON p.id=o.patient_id WHERE o.hospital_id=? ORDER BY o.created_at DESC LIMIT 300", (user["hospital_id"],)).fetchall()
        for row in rows:
            _audit_clinic(db, user, "orders.read", "order", row["id"])
        if user["role"] in {"lab", "pharmacy"}:
            return [serialize_work_order(row) for row in rows]
        if user["role"] == "patient":
            orders = []
            for row in rows:
                item = serialize_order(row)
                item["prescriber_name"] = decrypt_json(row["prescriber_profile_cipher"]).get("full_name", "Doctor")
                orders.append(item)
            return orders
        return [serialize_order(row) for row in rows]


@router.post("/orders/{order_id}/complete")
def complete_order(order_id: str, payload: CompleteOrderRequest, user: dict = Depends(require_roles("lab", "pharmacy"))):
    now = utc_now().isoformat()
    with connect() as db:
        row = db.execute("SELECT * FROM orders WHERE id=? AND hospital_id=?", (order_id, user["hospital_id"])).fetchone()
        expected_kind = "test" if user["role"] == "lab" else "medication"
        if not row or row["kind"] != expected_kind:
            raise HTTPException(status_code=404, detail="Work order not found")
        if payload.status == "completed" and expected_kind != "test":
            raise HTTPException(status_code=422, detail="Use dispensed for medication orders")
        if payload.status == "dispensed" and expected_kind != "medication":
            raise HTTPException(status_code=422, detail="Use completed for test orders")
        if row["status"] != "requested":
            raise HTTPException(status_code=409, detail="Only requested orders can be completed")
        result = payload.result or {}
        if payload.attachment:
            result["attachment"] = {
                **payload.attachment.model_dump(),
                "uploaded_at": now,
            }
        db.execute(
            """UPDATE orders SET status=?,completed_by=?,completed_at=?,result_cipher=?
               WHERE id=? AND hospital_id=?""",
            (payload.status, user["id"], now, encrypt_json(result) if result else None,
             order_id, user["hospital_id"]),
        )
        _audit_clinic(db, user, f"order.{payload.status}", "order", order_id)
    return {"id": order_id, "status": payload.status, "completed_at": now}


@router.get("/orders/{order_id}/attachment")
def download_order_attachment(order_id: str, user: dict = Depends(get_current_user)):
    with connect() as db:
        row = db.execute(
            "SELECT * FROM orders WHERE id=? AND hospital_id=?",
            (order_id, user.get("hospital_id")),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Order not found")
        allowed = False
        if user["role"] == "patient":
            patient = patient_for_user(db, user["id"], user["hospital_id"])
            allowed = bool(patient and patient["id"] == row["patient_id"])
        elif user["role"] == "doctor":
            encounter = db.execute(
                "SELECT * FROM encounters WHERE id=? AND hospital_id=?",
                (row["encounter_id"], user["hospital_id"]),
            ).fetchone()
            allowed = bool(encounter and assigned_to_encounter(db, user, encounter))
        elif user["role"] in {"nurse", "admin"}:
            allowed = True
        elif user["role"] == "lab":
            allowed = row["kind"] == "test"
        elif user["role"] == "pharmacy":
            allowed = row["kind"] == "medication"
        if not allowed:
            raise HTTPException(status_code=403, detail="This role cannot access the order attachment")
        result = decrypt_json(row["result_cipher"]) if row["result_cipher"] else {}
        attachment = result.get("attachment")
        if not attachment:
            raise HTTPException(status_code=404, detail="Order has no attachment")
        content = base64.b64decode(attachment["content_base64"], validate=True)
        _audit_clinic(db, user, "order.attachment.read", "order", order_id)
        return Response(
            content=content,
            media_type=attachment["content_type"],
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(attachment['filename'])}",
                "X-Content-Type-Options": "nosniff",
            },
        )


@router.post("/encounters/{encounter_id}/observations", status_code=201)
def add_observation(encounter_id: str, payload: ObservationRequest, user: dict = Depends(require_roles("doctor", "nurse"))):
    now = utc_now().isoformat()
    with connect() as db:
        encounter = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        if not encounter:
            raise HTTPException(status_code=404, detail="Encounter not found")
        if user["role"] == "doctor" and not assigned_to_encounter(db, user, encounter):
            raise HTTPException(status_code=403, detail="This encounter is not assigned to you")
        history = decrypt_json(encounter["symptoms_cipher"])
        profile = decrypt_json(db.execute("SELECT profile_cipher FROM patients WHERE id=?", (encounter["patient_id"],)).fetchone()["profile_cipher"])
        risk = RiskFactors(**history.get("risk_factors", {}))
        news2_applicable = (profile.get("age") or 0) >= 16 and not risk.pregnancy
        score = AITriageEngine.calculate_news2(payload.vitals) if news2_applicable else None
        previous = db.execute("SELECT news2 FROM vital_observations WHERE encounter_id=? AND hospital_id=? ORDER BY created_at DESC LIMIT 1", (encounter_id, user["hospital_id"])).fetchone()
        if not news2_applicable:
            alert_level, summary = "review", "Age-specific or maternal observation pathway: clinician review required."
        elif score >= 7:
            alert_level, summary = "emergency", "NEWS2 reached the emergency response threshold; follow local escalation policy."
        elif score >= 5 or (previous and previous["news2"] is not None and score - previous["news2"] >= 2):
            alert_level, summary = "urgent", "NEWS2 is elevated or has risen; prompt clinician review and repeat observations."
        else:
            alert_level, summary = "routine", "Observation recorded; continue the locally prescribed monitoring schedule."
        observation_id = str(uuid4())
        db.execute("INSERT INTO vital_observations(id,patient_id,encounter_id,observed_by,vitals_cipher,news2,alert_level,created_at) VALUES(?,?,?,?,?,?,?,?)",
                   (observation_id, encounter["patient_id"], encounter_id, user["id"], encrypt_json(payload.vitals.model_dump()), score, alert_level, now))
        db.execute("UPDATE vital_observations SET hospital_id=? WHERE id=?", (user["hospital_id"], observation_id))
        if alert_level in {"urgent", "emergency", "review"}:
            alert_id = str(uuid4())
            db.execute("INSERT INTO alerts(id,patient_id,encounter_id,kind,level,summary,status,created_at) VALUES(?,?,?,?,?,?,?,?)",
                       (alert_id, encounter["patient_id"], encounter_id, "vital_trend", alert_level, summary, "open", now))
            db.execute("UPDATE alerts SET hospital_id=? WHERE id=?", (user["hospital_id"], alert_id))
        _audit_clinic(db, user, "vitals.record", "observation", observation_id)
        return {"id": observation_id, "news2": score, "news2_applicable": news2_applicable,
                "alert_level": alert_level, "summary": summary, "created_at": now}


@router.get("/alerts")
def list_alerts(user: dict = Depends(require_roles("doctor", "nurse", "admin"))):
    with connect() as db:
        if user["role"] == "doctor":
            rows = db.execute("""SELECT a.* FROM alerts a JOIN encounters e ON e.id=a.encounter_id
                               WHERE a.hospital_id=? AND e.hospital_id=? AND a.status='open'
                                 AND (e.requested_doctor_id=? OR e.assigned_doctor_id=?)
                               ORDER BY a.created_at DESC""",
                              (user["hospital_id"], user["hospital_id"], user["id"], user["id"])).fetchall()
        else:
            rows = db.execute("SELECT * FROM alerts WHERE hospital_id=? AND status='open' ORDER BY created_at DESC LIMIT 300", (user["hospital_id"],)).fetchall()
        for row in rows:
            _audit_clinic(db, user, "alert.read", "alert", row["id"])
        return [{"id": r["id"], "encounter_id": r["encounter_id"], "kind": r["kind"], "level": r["level"],
                 "summary": r["summary"], "status": r["status"], "created_at": r["created_at"]} for r in rows]


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: str, user: dict = Depends(require_roles("doctor", "nurse", "admin"))):
    now = utc_now().isoformat()
    with connect() as db:
        row = db.execute("SELECT * FROM alerts WHERE id=? AND hospital_id=? AND status='open'", (alert_id, user["hospital_id"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Open alert not found")
        if user["role"] == "doctor":
            allowed = db.execute(
                """SELECT 1 FROM encounters WHERE id=? AND hospital_id=?
                   AND (requested_doctor_id=? OR assigned_doctor_id=?)""",
                (row["encounter_id"], user["hospital_id"], user["id"], user["id"]),
            ).fetchone()
            if not allowed:
                raise HTTPException(status_code=403, detail="Alert is not assigned to your care team")
        db.execute("UPDATE alerts SET status='acknowledged',acknowledged_by=?,acknowledged_at=? WHERE id=? AND hospital_id=?", (user["id"], now, alert_id, user["hospital_id"]))
        _audit_clinic(db, user, "alert.acknowledge", "alert", alert_id)
    return {"id": alert_id, "status": "acknowledged", "acknowledged_at": now}


@router.get("/my/payments")
def my_payments(user: dict = Depends(require_roles("patient"))):
    with connect() as db:
        patient = patient_for_user(db, user["id"], user["hospital_id"])
        rows = db.execute("SELECT * FROM payments WHERE patient_id=? AND hospital_id=? ORDER BY created_at DESC", (patient["id"], user["hospital_id"])).fetchall() if patient else []
        return [{"id": r["id"], "encounter_id": r["encounter_id"], "amount_minor": r["amount_minor"], "currency": r["currency"], "status": r["status"], "created_at": r["created_at"]} for r in rows]


@router.post("/encounters/{encounter_id}/payments", status_code=201)
def create_demo_payment(encounter_id: str, user: dict = Depends(require_roles("patient"))):
    now = utc_now().isoformat()
    with connect() as db:
        patient = patient_for_user(db, user["id"], user["hospital_id"])
        encounter = db.execute("SELECT * FROM encounters WHERE id=? AND hospital_id=?", (encounter_id, user["hospital_id"])).fetchone()
        if not patient or not encounter or encounter["patient_id"] != patient["id"]:
            raise HTTPException(status_code=404, detail="Encounter not found")
        fee = db.execute("SELECT value_cipher FROM hospital_settings WHERE hospital_id=? AND key='visit_fee'", (user["hospital_id"],)).fetchone()
        if not fee:
            raise HTTPException(status_code=409, detail="The clinic has not configured a fee")
        existing = db.execute("SELECT id FROM payments WHERE encounter_id=? AND hospital_id=? LIMIT 1", (encounter_id, user["hospital_id"])).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="A payment record already exists for this visit")
        fee_config = decrypt_json(fee["value_cipher"])
        payment_id = str(uuid4())
        db.execute("INSERT INTO payments(id,patient_id,encounter_id,amount_minor,currency,status,created_at) VALUES(?,?,?,?,?,?,?)",
                   (payment_id, patient["id"], encounter_id, fee_config["amount_minor"], fee_config["currency"], "demo_unpaid", now))
        db.execute("UPDATE payments SET hospital_id=? WHERE id=?", (user["hospital_id"], payment_id))
        _audit_clinic(db, user, "payment.demo_created", "payment", payment_id)
        return {"id": payment_id, "amount_minor": fee_config["amount_minor"], "currency": fee_config["currency"],
                "status": "demo_unpaid", "message": "Simulation only. No money was collected."}


@router.get("/payments")
def admin_payments(user: dict = Depends(require_roles("admin", "reception"))):
    with connect() as db:
        rows = db.execute("SELECT * FROM payments WHERE hospital_id=? ORDER BY created_at DESC LIMIT 500", (user["hospital_id"],)).fetchall()
        for row in rows:
            _audit_clinic(db, user, "payment.read", "payment", row["id"])
        return [{"id": r["id"], "patient_id": r["patient_id"], "encounter_id": r["encounter_id"],
                 "amount_minor": r["amount_minor"], "currency": r["currency"], "status": r["status"],
                 "created_at": r["created_at"]} for r in rows]


@router.post("/payments/{payment_id}/status")
def update_payment(payment_id: str, payload: PaymentMarkRequest, user: dict = Depends(require_roles("admin", "reception"))):
    now = utc_now().isoformat()
    with connect() as db:
        payment = db.execute("SELECT status FROM payments WHERE id=? AND hospital_id=?", (payment_id, user["hospital_id"])).fetchone()
        if not payment:
            raise HTTPException(status_code=404, detail="Payment not found")
        allowed_transition = ((payment["status"] == "demo_unpaid" and payload.status in {"paid", "waived"}) or
                              (payment["status"] == "paid" and payload.status == "refunded"))
        if not allowed_transition:
            raise HTTPException(status_code=409, detail="This payment status transition is not allowed")
        db.execute("UPDATE payments SET status=?,recorded_by=? WHERE id=? AND hospital_id=?", (payload.status, user["id"], payment_id, user["hospital_id"]))
        _audit_clinic(db, user, f"payment.{payload.status}", "payment", payment_id)
    return {"id": payment_id, "status": payload.status}


@router.put("/settings/visit-fee")
def set_visit_fee(payload: FeeRequest, user: dict = Depends(require_roles("admin"))):
    now = utc_now().isoformat()
    with connect() as db:
        db.execute(
            """INSERT INTO hospital_settings(hospital_id,key,value_cipher,updated_by,updated_at)
               VALUES(?,'visit_fee',?,?,?) ON CONFLICT(hospital_id,key) DO UPDATE SET
               value_cipher=excluded.value_cipher,updated_by=excluded.updated_by,updated_at=excluded.updated_at""",
            (user["hospital_id"], encrypt_json({"amount_minor": payload.amount_minor, "currency": payload.currency}), user["id"], now),
        )
        _audit_clinic(db, user, "settings.visit_fee.update", "setting", "visit_fee")
    return {"amount_minor": payload.amount_minor, "currency": payload.currency}


@router.get("/settings/visit-fee")
def get_visit_fee(user: dict = Depends(get_current_user)):
    with connect() as db:
        row = db.execute("SELECT value_cipher FROM hospital_settings WHERE hospital_id=? AND key='visit_fee'", (user.get("hospital_id"),)).fetchone()
        if not row:
            return {"configured": False}
        config = decrypt_json(row["value_cipher"])
        return {"configured": True, **config}


@router.get("/admin/audit-events")
def audit_events(limit: int = Query(default=100, ge=1, le=500), user: dict = Depends(require_roles("admin"))):
    with connect() as db:
        rows = db.execute(
            """SELECT id,actor_id,actor_role,action,resource_type,resource_id,outcome,created_at
               FROM audit_events WHERE hospital_id=? ORDER BY created_at DESC LIMIT ?""",
            (user["hospital_id"], limit),
        ).fetchall()
        _audit_clinic(db, user, "audit.read", "audit_events")
        return [{key: row[key] for key in row.keys()} for row in rows]


@router.get("/settings/extensions")
def list_extensions(user: dict = Depends(require_roles("admin"))):
    with connect() as db:
        rows = db.execute(
            """SELECT extension_key,enabled,config_cipher,updated_at FROM hospital_extensions
               WHERE hospital_id=? ORDER BY extension_key""",
            (user["hospital_id"],),
        ).fetchall()
        return [
            {"key": row["extension_key"], "enabled": bool(row["enabled"]),
             "config": decrypt_json(row["config_cipher"]), "updated_at": row["updated_at"]}
            for row in rows
        ]


@router.put("/settings/extensions/{extension_key}")
def configure_extension(
    extension_key: str,
    payload: ExtensionConfigRequest,
    user: dict = Depends(require_roles("admin")),
):
    if not extension_key or len(extension_key) > 80 or not extension_key.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(status_code=422, detail="Extension keys may contain letters, numbers, hyphens, and underscores")
    try:
        serialized = json.dumps(payload.config, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Extension configuration must contain JSON-compatible values") from exc
    if len(serialized.encode("utf-8")) > 32768:
        raise HTTPException(status_code=413, detail="Extension configuration cannot exceed 32 KiB")
    now = utc_now().isoformat()
    with connect() as db:
        db.execute(
            """INSERT INTO hospital_extensions
               (hospital_id,extension_key,enabled,config_cipher,updated_by,updated_at)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(hospital_id,extension_key) DO UPDATE SET
               enabled=excluded.enabled,config_cipher=excluded.config_cipher,
               updated_by=excluded.updated_by,updated_at=excluded.updated_at""",
            (user["hospital_id"], extension_key, int(payload.enabled),
             encrypt_json(payload.config), user["id"], now),
        )
        _audit_clinic(db, user, "extension.configure", "hospital_extension", extension_key)
    return {"key": extension_key, "enabled": payload.enabled, "updated_at": now}


@router.put("/providers/me/status")
def update_provider_status(payload: ProviderStatusRequest, user: dict = Depends(require_roles("doctor"))):
    now = utc_now().isoformat()
    now_datetime = datetime.fromisoformat(now)
    with connect() as db:
        db.execute(
            """INSERT INTO hospital_provider_presence(user_id,hospital_id,status,updated_at)
               VALUES(?,?,?,?) ON CONFLICT(user_id,hospital_id) DO UPDATE SET
               status=excluded.status,updated_at=excluded.updated_at""",
            (user["id"], user["hospital_id"], payload.status, now),
        )
        open_shift = db.execute(
            """SELECT id,break_started_at,break_seconds FROM hospital_staff_shifts
               WHERE user_id=? AND hospital_id=? AND ended_at IS NULL""",
            (user["id"], user["hospital_id"]),
        ).fetchone()
        if payload.status == "off_duty" and open_shift:
            break_seconds = open_shift["break_seconds"]
            if open_shift["break_started_at"]:
                break_seconds += int(
                    (now_datetime - datetime.fromisoformat(open_shift["break_started_at"])).total_seconds()
                )
            db.execute(
                """UPDATE hospital_staff_shifts SET ended_at=?,break_started_at=NULL,break_seconds=?
                   WHERE id=?""",
                (now, break_seconds, open_shift["id"]),
            )
        elif payload.status == "available":
            if not open_shift:
                db.execute(
                    """INSERT INTO hospital_staff_shifts(id,user_id,hospital_id,started_at)
                       VALUES(?,?,?,?)""",
                    (str(uuid4()), user["id"], user["hospital_id"], now),
                )
            elif open_shift["break_started_at"]:
                break_seconds = open_shift["break_seconds"] + int(
                    (now_datetime - datetime.fromisoformat(open_shift["break_started_at"])).total_seconds()
                )
                db.execute(
                    """UPDATE hospital_staff_shifts SET break_started_at=NULL,break_seconds=?
                       WHERE id=?""",
                    (break_seconds, open_shift["id"]),
                )
        elif payload.status == "on_break":
            if not open_shift:
                db.execute(
                    """INSERT INTO hospital_staff_shifts
                       (id,user_id,hospital_id,started_at,break_started_at)
                       VALUES(?,?,?,?,?)""",
                    (str(uuid4()), user["id"], user["hospital_id"], now, now),
                )
            elif not open_shift["break_started_at"]:
                db.execute(
                    "UPDATE hospital_staff_shifts SET break_started_at=? WHERE id=?",
                    (now, open_shift["id"]),
                )
        _audit_clinic(db, user, "provider.status", "provider", user["id"])
    return {"user_id": user["id"], "status": payload.status}


@router.get("/staff/me/shift")
def current_staff_shift(user: dict = Depends(require_roles(
    "doctor", "nurse", "reception", "lab", "pharmacy", "admin",
))):
    with connect() as db:
        member = next(
            (row for row in staff_roster(db, user["hospital_id"]) if row["id"] == user["id"]),
            None,
        )
        if not member:
            raise HTTPException(status_code=404, detail="Staff membership not found")
        return {
            "active": member["active_shift"],
            "status": member["duty_status"],
            "shift_started_at": member["shift_started_at"],
            "hours_worked": member["hours_worked"],
        }


@router.post("/staff/me/shift")
def update_staff_shift(
    payload: StaffShiftActionRequest,
    user: dict = Depends(require_roles(
        "doctor", "nurse", "reception", "lab", "pharmacy", "admin",
    )),
):
    now = utc_now()
    now_text = now.isoformat()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        shift = db.execute(
            """SELECT id,break_started_at,break_seconds FROM hospital_staff_shifts
               WHERE user_id=? AND hospital_id=? AND ended_at IS NULL""",
            (user["id"], user["hospital_id"]),
        ).fetchone()
        if payload.action == "start":
            if shift:
                raise HTTPException(status_code=409, detail="Your shift is already active")
            db.execute(
                """INSERT INTO hospital_staff_shifts(id,user_id,hospital_id,started_at)
                   VALUES(?,?,?,?)""",
                (str(uuid4()), user["id"], user["hospital_id"], now_text),
            )
            status = "available"
        elif payload.action == "break":
            if not shift:
                raise HTTPException(status_code=409, detail="Start a shift before taking a break")
            if shift["break_started_at"]:
                raise HTTPException(status_code=409, detail="Your break is already active")
            db.execute(
                "UPDATE hospital_staff_shifts SET break_started_at=? WHERE id=?",
                (now_text, shift["id"]),
            )
            status = "on_break"
        elif payload.action == "resume":
            if not shift or not shift["break_started_at"]:
                raise HTTPException(status_code=409, detail="There is no active break to resume from")
            break_seconds = shift["break_seconds"] + int(
                (now - datetime.fromisoformat(shift["break_started_at"])).total_seconds()
            )
            db.execute(
                """UPDATE hospital_staff_shifts SET break_started_at=NULL,break_seconds=?
                   WHERE id=?""",
                (break_seconds, shift["id"]),
            )
            status = "available"
        else:
            if not shift:
                raise HTTPException(status_code=409, detail="There is no active shift to end")
            break_seconds = shift["break_seconds"]
            if shift["break_started_at"]:
                break_seconds += int(
                    (now - datetime.fromisoformat(shift["break_started_at"])).total_seconds()
                )
            db.execute(
                """UPDATE hospital_staff_shifts SET ended_at=?,break_started_at=NULL,break_seconds=?
                   WHERE id=?""",
                (now_text, break_seconds, shift["id"]),
            )
            status = "off_duty"

        db.execute(
            """INSERT INTO hospital_provider_presence(user_id,hospital_id,status,updated_at)
               VALUES(?,?,?,?) ON CONFLICT(user_id,hospital_id) DO UPDATE SET
               status=excluded.status,updated_at=excluded.updated_at""",
            (user["id"], user["hospital_id"], status, now_text),
        )
        _audit_clinic(db, user, f"staff.shift.{payload.action}", "staff_shift", user["id"])
        member = next(
            (row for row in staff_roster(db, user["hospital_id"]) if row["id"] == user["id"]),
            None,
        )
    return {
        "active": member["active_shift"],
        "status": member["duty_status"],
        "shift_started_at": member["shift_started_at"],
        "hours_worked": member["hours_worked"],
    }

