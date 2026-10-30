"""Isolated smoke checks for authentication and the role-based clinic workflow.

Run with ``python test_backend.py``. The script creates a temporary encrypted
SQLite database and removes it afterwards, so it never touches the local demo DB.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

TEST_DATA = tempfile.TemporaryDirectory(prefix="healthcare-dashboard-tests-")
os.environ["HEALTHCARE_DATA_DIR"] = TEST_DATA.name
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi.testclient import TestClient
from app.main import app
from app.services.secure_store import connect


PASSWORD = "Correct-Horse-Clinic-42!"
VITALS = {
    "heart_rate": 80,
    "blood_pressure_sys": 120,
    "blood_pressure_dia": 80,
    "respiratory_rate": 16,
    "oxygen_saturation": 99.0,
    "temperature_c": 36.8,
    "pain_level": 3,
    "consciousness_level": "Alert",
}


def signup(client: TestClient, role: str, email: str, **extra) -> None:
    response = client.post("/api/auth/signup", json={
        "email": email, "password": PASSWORD, "full_name": f"Test {role.title()}",
        "role": role, "consent": True, **extra,
    })
    assert response.status_code == 201, response.text


def login(client: TestClient, email: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    token = response.cookies.get("clinic_session")
    assert token, "Login should return an opaque session cookie"
    client.cookies.clear()
    return {"clinic_session": token}


def run_suite() -> None:
    with TestClient(app) as client:
        print("Checking dashboard and unauthenticated access controls...")
        assert client.get("/").status_code == 200
        assert client.get("/api").json()["status"] == "ONLINE"
        assert client.get("/api/clinic/queue").status_code == 401
        setup = client.get("/api/auth/setup-status")
        assert setup.status_code == 200 and setup.json() == {"setup_required": True, "setup_available": True}
        bootstrap = client.post("/api/auth/bootstrap-admin", json={
            "email": "admin@example.test", "password": PASSWORD, "full_name": "Test Admin",
        })
        assert bootstrap.status_code == 201, bootstrap.text
        admin_token = bootstrap.cookies.get("clinic_session")
        assert admin_token
        client.cookies.clear()
        admin = {"clinic_session": admin_token}
        assert client.get("/api/auth/setup-status").json()["setup_required"] is False
        assert client.post("/api/auth/bootstrap-admin", json={
            "email": "second-admin@example.test", "password": PASSWORD, "full_name": "Second Admin",
        }).status_code == 409
        assert client.post("/api/auth/signup", json={
            "email": "public-admin@example.test", "password": PASSWORD,
            "full_name": "Public Admin", "role": "admin", "consent": True,
        }).status_code == 422

        print("Checking signup, staff approval, and role-based sessions...")
        signup(client, "patient", "patient@example.test", age=35, gender="Other")
        signup(client, "patient", "other-patient@example.test", age=42, gender="Female")
        signup(client, "doctor", "doctor@example.test", specialty="Emergency Medicine")
        signup(client, "doctor", "second-doctor@example.test", specialty="Emergency Medicine")
        signup(client, "doctor", "third-doctor@example.test", specialty="Emergency Medicine")
        signup(client, "lab", "lab@example.test")
        signup(client, "nurse", "nurse@example.test")
        signup(client, "pharmacy", "pharmacy@example.test")
        signup(client, "reception", "reception@example.test")
        patient_before_roster = login(client, "patient@example.test")
        assert client.get("/api/clinic/doctors", cookies=patient_before_roster).json() == []
        unassigned = client.post("/api/clinic/intake", cookies=patient_before_roster, json={
            "symptoms": ["fever"], "vitals": VITALS, "risk_factors": {},
            "chief_complaint": "A sample fever",
        })
        assert unassigned.status_code == 201, unassigned.text
        assert unassigned.json()["encounter"]["requested_doctor_id"] is None
        assert client.get("/api/clinic/my/encounters", cookies=patient_before_roster).json()[0]["estimated_wait_min"] is None
        admin = login(client, "admin@example.test")
        pending = client.get("/api/auth/pending-staff", cookies=admin).json()
        assert {row["role"] for row in pending} >= {"doctor", "lab", "nurse", "pharmacy", "reception"}
        doctor_user = next(row for row in pending if row["role"] == "doctor")
        doctor_users = [row for row in pending if row["role"] == "doctor"]
        second_doctor_user = next(row for row in doctor_users if row["email"] == "second-doctor@example.test")
        third_doctor_user = next(row for row in doctor_users if row["email"] == "third-doctor@example.test")
        lab_user = next(row for row in pending if row["role"] == "lab")
        nurse_user = next(row for row in pending if row["role"] == "nurse")
        pharmacy_user = next(row for row in pending if row["role"] == "pharmacy")
        reception_user = next(row for row in pending if row["role"] == "reception")
        assert client.post("/api/auth/login", json={"email": "doctor@example.test", "password": PASSWORD}).status_code == 403
        client.cookies.clear()
        for staff in (*doctor_users, lab_user, nurse_user, pharmacy_user, reception_user):
            decision = client.post(f"/api/auth/staff/{staff['id']}/decision", json={"decision": "approve"}, cookies=admin)
            assert decision.status_code == 200, decision.text

        patient = login(client, "patient@example.test")
        doctor = login(client, "doctor@example.test")
        second_doctor = login(client, "second-doctor@example.test")
        third_doctor = login(client, "third-doctor@example.test")
        lab = login(client, "lab@example.test")
        nurse = login(client, "nurse@example.test")
        pharmacy = login(client, "pharmacy@example.test")
        reception = login(client, "reception@example.test")
        assert client.get("/api/clinic/queue", cookies=patient).status_code == 403
        assert client.get("/api/clinic/orders?kind=medication", cookies=lab).status_code == 403
        assert client.get("/api/clinic/payments", cookies=patient).status_code == 403
        no_show = client.post(f"/api/clinic/encounters/{unassigned.json()['encounter']['id']}/no-show", cookies=reception)
        assert no_show.status_code == 200 and no_show.json()["status"] == "no_show"

        print("Checking patient recommendation, intake, queue, and wait estimate...")
        doctors = client.get("/api/clinic/doctors", cookies=patient).json()
        assert doctors and doctors[0]["specialty"] == "Emergency Medicine"
        intake = {
            "symptoms": ["headache", "nausea"], "vitals": VITALS,
            "risk_factors": {}, "chief_complaint": "Headache and nausea",
            "medical_history": "No significant history", "allergies": [],
            "current_medications": [], "requested_doctor_id": doctors[0]["id"],
        }
        recommendation = client.post("/api/clinic/recommend", json=intake, cookies=patient)
        assert recommendation.status_code == 200, recommendation.text
        assert recommendation.json()["triage"]["recommended_specialties"]
        response = client.post("/api/clinic/intake", json=intake, cookies=patient)
        assert response.status_code == 201, response.text
        encounter = response.json()["encounter"]
        encounter_id, patient_id = encounter["id"], encounter["patient_id"]
        assert encounter["status"] == "waiting"
        my_visits = client.get("/api/clinic/my/encounters", cookies=patient).json()
        assert my_visits[0]["estimated_wait_min"] == 0 and my_visits[0]["patients_ahead"] == 0
        by_doctor = client.get("/api/clinic/queues", cookies=patient).json()
        assert any(item["id"] == doctors[0]["id"] and item["patients_ahead"] == 1 for item in by_doctor)
        on_break = client.put("/api/clinic/providers/me/status", cookies=doctor, json={"status": "on_break"})
        assert on_break.status_code == 200
        assert client.get("/api/clinic/my/encounters", cookies=patient).json()[0]["estimated_wait_min"] is None
        assert client.put("/api/clinic/providers/me/status", cookies=doctor, json={"status": "available"}).status_code == 200
        other_patient = login(client, "other-patient@example.test")
        assert client.get(f"/api/clinic/patients/{patient_id}/history", cookies=other_patient).status_code == 404
        assert client.get(f"/api/clinic/patients/{patient_id}/history", cookies=second_doctor).status_code == 403
        unconfigured_payment = client.post(f"/api/clinic/encounters/{encounter_id}/payments", cookies=patient)
        assert unconfigured_payment.status_code == 409

        print("Checking doctor chart access, notes, attendance, and test orders...")
        doctor_queue = client.get("/api/clinic/queue", cookies=doctor).json()
        assert any(row["id"] == encounter_id and row["estimated_wait_min"] == 0 for row in doctor_queue)
        claim = client.post(f"/api/clinic/encounters/{encounter_id}/claim", cookies=doctor)
        assert claim.status_code == 200, claim.text
        history = client.get(f"/api/clinic/patients/{patient_id}/history", cookies=doctor)
        assert history.status_code == 200 and history.json()["records"]
        note = client.post(f"/api/clinic/patients/{patient_id}/records", cookies=doctor, json={
            "record_type": "assessment", "body": {"assessment": "Test workflow note"},
            "encounter_id": encounter_id,
        })
        assert note.status_code == 201, note.text
        mismatched_note = client.post(f"/api/clinic/patients/{patient_id}/records", cookies=doctor, json={
            "record_type": "assessment", "body": {"assessment": "Invalid cross-link"},
            "encounter_id": "not-this-encounter",
        })
        assert mismatched_note.status_code == 422
        order = client.post(f"/api/clinic/encounters/{encounter_id}/orders", cookies=doctor, json={
            "kind": "test", "encounter_id": encounter_id,
            "details": {"test": "Complete blood count", "instructions": "Routine"},
        })
        assert order.status_code == 201, order.text
        assert client.post(f"/api/clinic/encounters/{encounter_id}/attend", cookies=doctor).json()["status"] == "attended"
        deterioration = {**VITALS, "heart_rate": 140, "respiratory_rate": 30, "oxygen_saturation": 85}
        observation = client.post(f"/api/clinic/encounters/{encounter_id}/observations", cookies=nurse, json={"vitals": deterioration})
        assert observation.status_code == 201 and observation.json()["news2"] >= 7
        assert client.get("/api/clinic/alerts", cookies=doctor).json()
        alert = client.get("/api/clinic/alerts", cookies=nurse).json()[0]
        assert client.post(f"/api/clinic/alerts/{alert['id']}/acknowledge", cookies=nurse).status_code == 200
        assert client.get("/api/clinic/alerts", cookies=nurse).json() == []

        print("Checking lab queue, patient record privacy, demo payment, and audit events...")
        lab_orders = client.get("/api/clinic/orders", cookies=lab).json()
        lab_order = next(row for row in lab_orders if row["id"] == order.json()["id"])
        assert lab_order["kind"] == "test"
        completed = client.post(f"/api/clinic/orders/{lab_order['id']}/complete", cookies=lab, json={
            "status": "completed", "result": {"summary": "Test result"},
        })
        assert completed.status_code == 200, completed.text
        assert client.get("/api/clinic/orders", cookies=lab).json() == []
        medicine = client.post(f"/api/clinic/encounters/{encounter_id}/orders", cookies=doctor, json={
            "kind": "medication", "encounter_id": encounter_id,
            "details": {"medicine": "Test medicine", "dose": "As directed"},
        })
        assert medicine.status_code == 201, medicine.text
        pharmacy_orders = client.get("/api/clinic/orders", cookies=pharmacy).json()
        pharmacy_order = next(row for row in pharmacy_orders if row["id"] == medicine.json()["id"])
        dispensed = client.post(f"/api/clinic/orders/{pharmacy_order['id']}/complete", cookies=pharmacy, json={"status": "dispensed"})
        assert dispensed.status_code == 200
        assert client.get("/api/clinic/orders", cookies=pharmacy).json() == []
        assert client.get(f"/api/clinic/patients/{patient_id}/history", cookies=patient).status_code == 200
        exported = client.get("/api/clinic/my/export", cookies=patient)
        assert exported.status_code == 200 and exported.json()["records"]
        client.put("/api/clinic/settings/visit-fee", cookies=admin, json={"amount_minor": 2500, "currency": "USD"})
        payment = client.post(f"/api/clinic/encounters/{encounter_id}/payments", cookies=patient)
        assert payment.status_code == 201, payment.text
        assert client.post(f"/api/clinic/encounters/{encounter_id}/payments", cookies=patient).status_code == 409
        paid = client.post(f"/api/clinic/payments/{payment.json()['id']}/status", cookies=admin, json={"status": "paid", "note": "Test reconciliation"})
        assert paid.status_code == 200, paid.text
        refunded = client.post(f"/api/clinic/payments/{payment.json()['id']}/status", cookies=reception, json={"status": "refunded", "note": "Test refund"})
        assert refunded.status_code == 200
        assert client.post(f"/api/clinic/payments/{payment.json()['id']}/status", cookies=reception, json={"status": "refunded", "note": "Duplicate refund"}).status_code == 409
        prioritized = client.post(f"/api/clinic/encounters/{encounter_id}/priority", cookies=admin, json={
            "priority_score": 80, "reason": "Test administrative priority update",
        })
        assert prioritized.status_code == 200 and prioritized.json()["queue_priority"] == 80
        reassigned = client.post(f"/api/clinic/encounters/{encounter_id}/assign", cookies=admin, json={
            "doctor_id": doctor_user["id"], "reason": "Test assignment correction",
        })
        assert reassigned.status_code == 200, reassigned.text
        assert client.post(f"/api/clinic/encounters/{encounter_id}/complete", cookies=doctor).status_code == 200
        consent = client.post("/api/auth/consent", cookies=patient, json={"granted": False})
        assert consent.status_code == 200
        assert client.post("/api/clinic/recommend", cookies=patient, json={
            "symptoms": ["headache"], "vitals": VITALS, "risk_factors": {},
            "chief_complaint": "A sample headache",
        }).status_code == 403
        case = client.post("/api/validation/cases", cookies=doctor, json={
            "case_label": "Sample review case", "age": 34, "gender": "Other",
            "scenario": "A de-identified example for a rule review.", "symptoms": ["headache"],
            "vitals": VITALS, "risk_factors": {}, "clinician_expected_esi": 3,
            "rationale": "Synthetic test rationale for this case.", "deidentified": True,
        })
        assert case.status_code == 201, case.text
        for reviewer in (second_doctor, third_doctor):
            review_cases = client.get("/api/validation/cases", cookies=reviewer).json()["cases"]
            assert any(row["id"] == case.json()["id"] for row in review_cases)
            review = client.post(f"/api/validation/cases/{case.json()['id']}/review", cookies=reviewer, json={
                "expected_esi": 3, "rationale": "Synthetic independent review rationale.",
            })
            assert review.status_code == 201, review.text
        report = client.get("/api/validation/report", cookies=admin)
        assert report.status_code == 200 and report.json()["independently_adjudicated_cases"] == 1
        events = client.get("/api/clinic/admin/audit-events", cookies=admin)
        assert events.status_code == 200 and len(events.json()) > 0

        print("Checking patient triage status updates via /api/patients and /api/queue...")
        # Unauthenticated access check
        assert client.patch("/api/patients/PT-9999/triage-status", json={"status": "Triage Review"}).status_code == 401
        assert client.patch("/api/patients/PT-9999/triage-status", cookies=patient, json={"status": "Triage Review"}).status_code == 403

        # Register a patient in the simulation/ED queue
        reg_response = client.post("/api/patients", cookies=nurse, json={
            "name": "Jane Doe",
            "age": 45,
            "gender": "Female",
            "chief_complaint": "Acute severe shortness of breath",
            "symptoms": ["Shortness of Breath", "Chest Pain"],
            "vitals": VITALS,
            "risk_factors": {},
        })
        assert reg_response.status_code == 200, reg_response.text
        created_pt = reg_response.json()
        pt_id = created_pt["id"]
        assert created_pt["status"] == "Waiting"

        # Update triage status via PATCH /api/patients/{patient_id}/triage-status
        update_resp = client.patch(f"/api/patients/{pt_id}/triage-status", cookies=doctor, json={
            "status": "Triage Review",
            "esi_level": 2,
            "priority_score": 88.5,
            "notes": "Escalated by clinician upon bedside re-assessment",
        })
        assert update_resp.status_code == 200, update_resp.text
        updated_data = update_resp.json()
        assert updated_data["status"] == "Triage Review"
        assert updated_data["triage"]["esi_level"] == 2
        assert updated_data["triage"]["urgency_category"] == "Emergent"
        assert updated_data["triage"]["priority_score"] == 88.5
        assert updated_data["dynamic_priority"] == 88.5
        assert any("Escalated by clinician" in r for r in updated_data["triage"]["ai_reasoning"])

        # Test PUT and status alias
        put_resp = client.put(f"/api/patients/{pt_id}/status", cookies=nurse, json={
            "triage_status": "Waiting",
            "esi_level": 1,
        })
        assert put_resp.status_code == 200, put_resp.text
        assert put_resp.json()["status"] == "Waiting"
        assert put_resp.json()["triage"]["esi_level"] == 1
        assert put_resp.json()["triage"]["urgency_category"] == "Resuscitation"

        # Non-existent patient 404
        assert client.patch("/api/patients/PT-NONEXISTENT/triage-status", cookies=doctor, json={"status": "Waiting"}).status_code == 404

        # Check queue router triage update endpoint as well
        queue_update_resp = client.patch(f"/api/queue/{pt_id}/triage-status", cookies=nurse, json={
            "status": "Triage Review",
            "priority_score": 92.0,
        })
        assert queue_update_resp.status_code == 200, queue_update_resp.text
        assert queue_update_resp.json()["status"] == "Triage Review"
        assert queue_update_resp.json()["dynamic_priority"] == 92.0

        # Check encounter triage-status update endpoint in /api/clinic
        enc_triage = client.patch(f"/api/clinic/encounters/{encounter_id}/triage-status", cookies=doctor, json={
            "status": "in_consultation",
            "esi_level": 2,
            "priority_score": 85.0,
            "reason": "Re-triaged during active clinical consultation",
        })
        assert enc_triage.status_code == 200, enc_triage.text
        assert enc_triage.json()["status"] == "in_consultation"
        assert enc_triage.json()["esi_level"] == 2
        assert enc_triage.json()["priority_score"] == 85.0

        print("All current role-based healthcare workflow checks passed.")


if __name__ == "__main__":
    try:
        run_suite()
    finally:
        TEST_DATA.cleanup()
