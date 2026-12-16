from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from sqlite3 import Connection, Row
from typing import Any
from uuid import uuid4

from app.services.secure_store import audit, decrypt_json, encrypt_json, utc_now


def create_patient_profile(
    db: Connection, user_id: str, profile: dict[str, Any], hospital_id: str | None = None,
    now: str | None = None,
) -> str:
    patient_id = str(uuid4())
    patient_number = f"PT-{patient_id[:8].upper()}"
    db.execute("INSERT INTO patients(id,user_id,patient_number,profile_cipher,created_at) VALUES(?,?,?,?,?)",
               (patient_id, user_id, patient_number, encrypt_json(profile), now or utc_now().isoformat()))
    if hospital_id:
        db.execute(
            "INSERT INTO patient_hospital_links(patient_id,hospital_id,linked_at) VALUES(?,?,?)",
            (patient_id, hospital_id, now or utc_now().isoformat()),
        )
    return patient_id


def patient_for_user(db: Connection, user_id: str, hospital_id: str) -> Row | None:
    return db.execute(
        """SELECT p.* FROM patients p
           JOIN patient_hospital_links l ON l.patient_id=p.id
           WHERE p.user_id=? AND l.hospital_id=?""",
        (user_id, hospital_id),
    ).fetchone()


def get_patient(db: Connection, patient_id: str, hospital_id: str) -> Row | None:
    return db.execute(
        """SELECT p.* FROM patients p JOIN patient_hospital_links l ON l.patient_id=p.id
           WHERE p.id=? AND l.hospital_id=?""",
        (patient_id, hospital_id),
    ).fetchone()


def available_doctors(db: Connection, hospital_id: str) -> list[dict[str, Any]]:
    rows = db.execute("""SELECT u.id,u.profile_cipher,p.status FROM users u
                        LEFT JOIN hospital_provider_presence p
                          ON p.user_id=u.id AND p.hospital_id=?
                        JOIN user_hospital_memberships m ON m.user_id=u.id
                        WHERE m.hospital_id=? AND m.role='doctor' AND m.status='active'
                          AND u.status='active'""", (hospital_id, hospital_id)).fetchall()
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
    doctors = {d["id"]: d for d in available_doctors(db, row["hospital_id"])}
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


def wait_estimates(db: Connection, hospital_id: str) -> list[dict[str, Any]]:
    doctors = available_doctors(db, hospital_id)
    estimates = []
    for doctor in doctors:
        counts = db.execute("""SELECT COUNT(*) AS n FROM encounters
                               WHERE hospital_id=? AND status IN ('waiting','attended','in_consultation')
                               AND (assigned_doctor_id=? OR (assigned_doctor_id IS NULL AND requested_doctor_id=?))""",
                            (hospital_id, doctor["id"], doctor["id"])).fetchone()["n"]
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
    hospital_id = encounter["hospital_id"]
    provider = next((doctor for doctor in available_doctors(db, hospital_id) if doctor["id"] == provider_id), None)
    if not provider or provider["status"] != "available":
        return None, None
    rows = db.execute(
        """SELECT id,queue_priority,created_at FROM encounters
           WHERE hospital_id=? AND status IN ('waiting','attended','in_consultation')
             AND (assigned_doctor_id=? OR (assigned_doctor_id IS NULL AND requested_doctor_id=?))
           ORDER BY queue_priority DESC,created_at ASC""",
        (hospital_id, provider_id, provider_id),
    ).fetchall()
    ahead = sum(1 for row in rows if row["id"] != encounter["id"] and
                (row["queue_priority"] > encounter["queue_priority"] or
                 (row["queue_priority"] == encounter["queue_priority"] and row["created_at"] < encounter["created_at"])))
    return ahead, ahead * 20


def audit_read(db: Connection, user: dict, resource_type: str, resource_id: str) -> None:
    audit(
        db, user["id"], user["role"], f"{resource_type}.read", resource_type, resource_id,
        hospital_id=user.get("hospital_id"),
    )


def serialize_order(row: Row) -> dict[str, Any]:
    from app.services.secure_store import decrypt_json
    result = decrypt_json(row["result_cipher"]) if row["result_cipher"] else None
    if result and result.get("attachment"):
        result = {
            **result,
            "attachment": {
                key: value for key, value in result["attachment"].items()
                if key != "content_base64"
            },
        }
    return {"id": row["id"], "patient_id": row["patient_id"], "patient_number": row["patient_number"] if "patient_number" in row.keys() else None, "encounter_id": row["encounter_id"],
            "ordered_by": row["ordered_by"], "kind": row["kind"], "details": decrypt_json(row["order_cipher"]),
            "status": row["status"], "created_at": row["created_at"],
            "result": result}


def serialize_work_order(row: Row) -> dict[str, Any]:
    from app.services.secure_store import decrypt_json
    details = decrypt_json(row["order_cipher"])
    details.pop("bundle_id", None)
    return {
        "id": row["id"],
        "patient_number": row["patient_number"],
        "kind": row["kind"],
        "details": details,
        "status": row["status"],
        "created_at": row["created_at"],
    }


def staff_roster(db: Connection, hospital_id: str) -> list[dict[str, Any]]:
    now = utc_now()
    members = db.execute(
        """SELECT m.user_id,m.role,m.status AS membership_status,u.status AS account_status,
                  u.profile_cipher,p.status AS presence_status
           FROM user_hospital_memberships m
           JOIN users u ON u.id=m.user_id
           LEFT JOIN hospital_provider_presence p
             ON p.user_id=m.user_id AND p.hospital_id=m.hospital_id
           WHERE m.hospital_id=? AND m.role!='patient'
           ORDER BY m.role,u.created_at""",
        (hospital_id,),
    ).fetchall()
    roster = []
    for member in members:
        profile = decrypt_json(member["profile_cipher"])
        shifts = db.execute(
            """SELECT started_at,ended_at,break_started_at,break_seconds
               FROM hospital_staff_shifts WHERE user_id=? AND hospital_id=?""",
            (member["user_id"], hospital_id),
        ).fetchall()
        worked_seconds = 0.0
        active_shift = None
        for shift in shifts:
            started_at = datetime.fromisoformat(shift["started_at"])
            ended_at = datetime.fromisoformat(shift["ended_at"]) if shift["ended_at"] else now
            seconds = (ended_at - started_at).total_seconds() - shift["break_seconds"]
            if shift["break_started_at"]:
                break_started_at = datetime.fromisoformat(shift["break_started_at"])
                seconds -= (ended_at - break_started_at).total_seconds()
            worked_seconds += max(0.0, seconds)
            if shift["ended_at"] is None:
                active_shift = shift
        duty_status = member["presence_status"] or (
            "available" if member["role"] == "doctor" else "off_duty"
        )
        roster.append({
            "id": member["user_id"],
            "full_name": profile.get("full_name", "Staff member"),
            "specialty": profile.get("specialty", ""),
            "role": member["role"],
            "membership_status": member["membership_status"],
            "account_status": member["account_status"],
            "duty_status": duty_status,
            "on_duty": duty_status != "off_duty",
            "active_shift": active_shift is not None,
            "shift_started_at": active_shift["started_at"] if active_shift else None,
            "hours_worked": round(worked_seconds / 3600, 2),
        })
    return roster

