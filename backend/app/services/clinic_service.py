from __future__ import annotations

import json
from datetime import datetime, timezone
from sqlite3 import Connection, Row
from typing import Any
from uuid import uuid4

from app.services.secure_store import audit, decrypt_json, encrypt_json, utc_now


def create_patient_profile(db: Connection, user_id: str, profile: dict[str, Any], now: str | None = None) -> str:
    patient_id = str(uuid4())
    patient_number = f"PT-{patient_id[:8].upper()}"
    db.execute("INSERT INTO patients(id,user_id,patient_number,profile_cipher,created_at) VALUES(?,?,?,?,?)",
               (patient_id, user_id, patient_number, encrypt_json(profile), now or utc_now().isoformat()))
    return patient_id


def patient_for_user(db: Connection, user_id: str) -> Row | None:
    return db.execute("SELECT * FROM patients WHERE user_id=?", (user_id,)).fetchone()


def get_patient(db: Connection, patient_id: str) -> Row | None:
    return db.execute("SELECT * FROM patients WHERE id=?", (patient_id,)).fetchone()


def available_doctors(db: Connection) -> list[dict[str, Any]]:
    rows = db.execute("""SELECT u.id,u.profile_cipher,p.status FROM users u
                        LEFT JOIN provider_presence p ON p.user_id=u.id
                        WHERE u.role='doctor' AND u.status='active'""").fetchall()
    doctors = []
    for row in rows:
        profile = decrypt_json(row["profile_cipher"])
        doctors.append({"id": row["id"], "name": profile.get("full_name", "Doctor"),
                        "specialty": profile.get("specialty") or "Emergency Medicine",
                        "status": row["status"] or "available"})
    doctors.sort(key=lambda d: (d["status"] != "available", d["name"].casefold()))
    return doctors


def assigned_to_encounter(db: Connection, user: dict[str, Any], encounter: Row) -> bool:
    return user["role"] in {"admin", "nurse", "reception"} or encounter["requested_doctor_id"] == user["id"] or encounter["assigned_doctor_id"] == user["id"]


def serialize_encounter(db: Connection, row: Row, *, include_clinical: bool) -> dict[str, Any]:
    patient = db.execute("SELECT patient_number FROM patients WHERE id=?", (row["patient_id"],)).fetchone()
    doctors = {d["id"]: d for d in available_doctors(db)}
    answer = {
        "id": row["id"], "patient_id": row["patient_id"],
        "patient_number": patient["patient_number"] if patient else "",
        "requested_doctor_id": row["requested_doctor_id"], "assigned_doctor_id": row["assigned_doctor_id"],
        "requested_doctor": doctors.get(row["requested_doctor_id"]),
        "assigned_doctor": doctors.get(row["assigned_doctor_id"]),
        "selected_specialty": row["selected_specialty"], "status": row["status"],
        "esi_level": row["esi_level"], "priority_score": row["priority_score"],
        "queue_priority": row["queue_priority"], "created_at": row["created_at"],
        "attended_at": row["attended_at"],
    }
    if include_clinical:
        answer.update({
            "symptoms": decrypt_json(row["symptoms_cipher"]),
            "vitals": decrypt_json(row["vitals_cipher"]),
            "triage": decrypt_json(row["triage_cipher"]),
        })
    return answer


def wait_estimates(db: Connection) -> list[dict[str, Any]]:
    doctors = available_doctors(db)
    estimates = []
    for doctor in doctors:
        counts = db.execute("""SELECT COUNT(*) AS n FROM encounters
                               WHERE status IN ('waiting','attended','in_consultation')
                               AND (assigned_doctor_id=? OR (assigned_doctor_id IS NULL AND requested_doctor_id=?))""",
                            (doctor["id"], doctor["id"])).fetchone()["n"]
        estimates.append({**doctor, "patients_ahead": counts,
                          "estimated_wait_min": counts * 20 if doctor["status"] == "available" else None})
    return estimates


def encounter_wait_estimate(db: Connection, encounter: Row) -> tuple[int | None, int | None]:
    """Return patients ahead and a rough wait from now for this encounter's provider."""
    if encounter["status"] not in {"waiting", "attended", "in_consultation"}:
        return None, None
    provider_id = encounter["assigned_doctor_id"] or encounter["requested_doctor_id"]
    if not provider_id:
        return None, None
    provider = next((doctor for doctor in available_doctors(db) if doctor["id"] == provider_id), None)
    if not provider or provider["status"] != "available":
        return None, None
    rows = db.execute(
        """SELECT id,queue_priority,created_at FROM encounters
           WHERE status IN ('waiting','attended','in_consultation')
             AND (assigned_doctor_id=? OR (assigned_doctor_id IS NULL AND requested_doctor_id=?))
           ORDER BY queue_priority DESC,created_at ASC""",
        (provider_id, provider_id),
    ).fetchall()
    ahead = sum(1 for row in rows if row["id"] != encounter["id"] and
                (row["queue_priority"] > encounter["queue_priority"] or
                 (row["queue_priority"] == encounter["queue_priority"] and row["created_at"] < encounter["created_at"])))
    return ahead, ahead * 20


def audit_read(db: Connection, user: dict, resource_type: str, resource_id: str) -> None:
    audit(db, user["id"], user["role"], f"{resource_type}.read", resource_type, resource_id)


def serialize_order(row: Row) -> dict[str, Any]:
    from app.services.secure_store import decrypt_json
    return {"id": row["id"], "patient_id": row["patient_id"], "patient_number": row["patient_number"] if "patient_number" in row.keys() else None, "encounter_id": row["encounter_id"],
            "ordered_by": row["ordered_by"], "kind": row["kind"], "details": decrypt_json(row["order_cipher"]),
            "status": row["status"], "created_at": row["created_at"],
            "result": decrypt_json(row["result_cipher"]) if row["result_cipher"] else None}

