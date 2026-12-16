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
from app.services.secure_store import connect, decrypt_json, decrypt_text


PASSWORD = "Correct-Horse-Clinic-42!"
HOSPITAL_ID = ""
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
        "role": role, "consent": True, "hospital_id": HOSPITAL_ID, **extra,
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
    global HOSPITAL_ID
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
        with connect() as db:
            db.execute("UPDATE users SET status='disabled' WHERE role='platform_owner' AND email_key=(SELECT email_key FROM users WHERE role='platform_owner' LIMIT 1)")
        assert client.get("/api/auth/setup-status").json()["setup_required"] is True
        recovered = client.post("/api/auth/bootstrap-admin", json={
            "email": "recovered-admin@example.test", "password": PASSWORD, "full_name": "Recovered Admin",
        })
        assert recovered.status_code == 201, recovered.text
        admin_token = recovered.cookies.get("clinic_session")
        assert admin_token
        client.cookies.clear()
        admin = {"clinic_session": admin_token}
        owner = {"clinic_session": admin_token}
        assert client.get("/api/auth/setup-status").json()["setup_required"] is False
        assert client.post("/api/auth/signup", json={
            "email": "public-admin@example.test", "password": PASSWORD,
            "full_name": "Public Admin", "role": "admin", "consent": True,
        }).status_code == 422
        assert client.get("/api/auth/platform/hospital-admin-requests").status_code == 401
        assert client.post("/api/auth/hospital-admin-requests", json={
            "email": "no-consent-admin@example.test",
            "password": PASSWORD,
            "full_name": "No Consent",
            "hospital_name": "No Consent Hospital",
        }).status_code == 422
        pending_application = client.post("/api/auth/hospital-admin-requests", json={
            "email": "applicant-admin@example.test",
            "password": PASSWORD,
            "full_name": "Applicant Admin",
            "hospital_name": "Applied Medical Center",
            "hospital_slug": "applied-medical-center",
            "consent": True,
        })
        assert pending_application.status_code == 202, pending_application.text
        assert pending_application.json()["status"] == "pending"
        assert client.post("/api/auth/hospital-admin-requests", json={
            "email": "applicant-admin@example.test",
            "password": PASSWORD,
            "full_name": "Duplicate Applicant",
            "hospital_name": "Duplicate Center",
            "consent": True,
        }).status_code == 409
        assert client.post("/api/auth/login", json={
            "email": "applicant-admin@example.test", "password": PASSWORD,
        }).status_code == 401
        applications = client.get(
            "/api/auth/platform/hospital-admin-requests", cookies=owner,
        )
        assert applications.status_code == 200 and len(applications.json()) == 1
        application = applications.json()[0]
        assert application["full_name"] == "Applicant Admin"
        assert application["hospital_name"] == "Applied Medical Center"
        assert "password" not in application and "password_hash" not in application
        assert client.get("/api/auth/platform/hospitals", cookies=owner).json() == []

        rejected_application = client.post("/api/auth/hospital-admin-requests", json={
            "email": "rejected-admin@example.test",
            "password": PASSWORD,
            "full_name": "Rejected Applicant",
            "hospital_name": "Rejected Center",
            "consent": True,
        })
        assert rejected_application.status_code == 202
        rejected_request = next(
            row for row in client.get(
                "/api/auth/platform/hospital-admin-requests", cookies=owner,
            ).json() if row["email"] == "rejected-admin@example.test"
        )
        rejected = client.post(
            f"/api/auth/platform/hospital-admin-requests/{rejected_request['id']}/decision",
            cookies=owner,
            json={"decision": "reject"},
        )
        assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
        with connect() as db:
            rejected_row = db.execute(
                "SELECT password_hash,email_cipher,request_cipher FROM hospital_admin_requests WHERE id=?",
                (rejected_request["id"],),
            ).fetchone()
            assert rejected_row["password_hash"] is None
            assert rejected_row["email_cipher"] != "" and rejected_row["request_cipher"] != ""
            assert decrypt_text(rejected_row["email_cipher"]) == ""
            assert decrypt_json(rejected_row["request_cipher"]) == {}
        assert client.post("/api/auth/login", json={
            "email": "rejected-admin@example.test", "password": PASSWORD,
        }).status_code == 401

        assert client.post(
            f"/api/auth/platform/hospital-admin-requests/{application['id']}/decision",
            cookies=owner,
            json={"decision": "approve"},
        ).status_code == 200
        assert client.post(
            f"/api/auth/platform/hospital-admin-requests/{application['id']}/decision",
            cookies=owner,
            json={"decision": "approve"},
        ).status_code == 409
        assert client.get(
            "/api/auth/platform/hospital-admin-requests", cookies=owner,
        ).json() == []
        with connect() as db:
            approved_request = db.execute(
                "SELECT password_hash,hospital_id FROM hospital_admin_requests WHERE id=?",
                (application["id"],),
            ).fetchone()
            assert approved_request["password_hash"] is None
            application_hospital_id = approved_request["hospital_id"]
        application_admin = login(client, "applicant-admin@example.test")
        application_user = client.get("/api/auth/me", cookies=application_admin)
        assert application_user.status_code == 200
        assert application_user.json()["role"] == "admin"
        assert application_user.json()["hospital_id"] == application_hospital_id
        assert application_user.json()["hospital_name"] == "Applied Medical Center"
        assert client.get(
            "/api/auth/platform/hospital-admin-requests", cookies=application_admin,
        ).status_code == 403

        hospital_response = client.post("/api/auth/platform/hospitals", cookies=owner, json={
            "name": "Northside Hospital", "slug": "northside",
        })
        assert hospital_response.status_code == 201, hospital_response.text
        HOSPITAL_ID = hospital_response.json()["id"]
        second_hospital = client.post("/api/auth/platform/hospitals", cookies=owner, json={
            "name": "Eastside Hospital", "slug": "eastside",
        })
        assert second_hospital.status_code == 201, second_hospital.text
        second_hospital_id = second_hospital.json()["id"]
        invitation = client.post(f"/api/auth/platform/hospitals/{HOSPITAL_ID}/invitations", cookies=owner, json={
            "email": "hospital-admin@example.test", "role": "hospital_admin",
        })
        assert invitation.status_code == 201, invitation.text
        accepted = client.post("/api/auth/accept-invitation", json={
            "token": invitation.json()["token"], "full_name": "Hospital Administrator",
            "password": PASSWORD,
        })
        assert accepted.status_code == 201 and accepted.json()["status"] == "active"
        admin = login(client, "hospital-admin@example.test")
        second_invitation = client.post(
            f"/api/auth/platform/hospitals/{second_hospital_id}/invitations",
            cookies=owner,
            json={"email": "eastside-admin@example.test", "role": "hospital_admin"},
        )
        assert second_invitation.status_code == 201, second_invitation.text
        second_accepted = client.post("/api/auth/accept-invitation", json={
            "token": second_invitation.json()["token"], "full_name": "Eastside Administrator",
            "password": PASSWORD,
        })
        assert second_accepted.status_code == 201
        second_admin = login(client, "eastside-admin@example.test")
        suspended = client.patch(
            f"/api/auth/platform/hospitals/{second_hospital_id}",
            cookies=owner,
            json={"status": "suspended"},
        )
        assert suspended.status_code == 200 and suspended.json()["status"] == "suspended"
        assert client.get(
            "/api/clinic/queue",
            cookies=second_admin,
            headers={"X-Hospital-ID": second_hospital_id},
        ).status_code == 403
        reactivated = client.patch(
            f"/api/auth/platform/hospitals/{second_hospital_id}",
            cookies=owner,
            json={"status": "active"},
        )
        assert reactivated.status_code == 200 and reactivated.json()["status"] == "active"
        hospitals = client.get("/api/auth/platform/hospitals", cookies=owner)
        assert hospitals.status_code == 200 and {row["id"] for row in hospitals.json()} == {
            HOSPITAL_ID, second_hospital_id, application_hospital_id,
        }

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
        admin = login(client, "hospital-admin@example.test")
        extension_update = client.put(
            "/api/clinic/settings/extensions/sample-plugin",
            cookies=admin,
            json={"enabled": True, "config": {"feature": "enabled", "limit": 4}},
        )
        assert extension_update.status_code == 200, extension_update.text
        extensions = client.get("/api/clinic/settings/extensions", cookies=admin)
        assert extensions.status_code == 200
        assert extensions.json() == [{
            "key": "sample-plugin",
            "enabled": True,
            "config": {"feature": "enabled", "limit": 4},
            "updated_at": extension_update.json()["updated_at"],
        }]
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
        shift_start = client.post("/api/clinic/staff/me/shift", cookies=lab, json={"action": "start"})
        assert shift_start.status_code == 200 and shift_start.json()["active"]
        shift_break = client.post("/api/clinic/staff/me/shift", cookies=lab, json={"action": "break"})
        assert shift_break.status_code == 200 and shift_break.json()["status"] == "on_break"
        shift_resume = client.post("/api/clinic/staff/me/shift", cookies=lab, json={"action": "resume"})
        assert shift_resume.status_code == 200 and shift_resume.json()["active"]
        shift_end = client.post("/api/clinic/staff/me/shift", cookies=lab, json={"action": "end"})
        assert shift_end.status_code == 200 and not shift_end.json()["active"]
        admin_roster = client.get("/api/clinic/admin/staff", cookies=admin)
        assert admin_roster.status_code == 200
        lab_roster_entry = next(row for row in admin_roster.json() if row["id"] == lab_user["id"])
        assert lab_roster_entry["hours_worked"] >= 0 and not lab_roster_entry["active_shift"]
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
        reception_queue = client.get("/api/clinic/queue", cookies=reception)
        assert reception_queue.status_code == 200
        reception_encounter = next(row for row in reception_queue.json() if row["id"] == encounter_id)
        assert reception_encounter["patient"]["full_name"] == "Test Patient"
        assert "medical_history" not in reception_encounter["patient"]
        assert client.get("/api/clinic/queue", cookies=second_admin).json() == []
        assert client.get(f"/api/clinic/encounters/{encounter_id}", cookies=second_admin).status_code == 404
        assert client.get(f"/api/clinic/patients/{patient_id}/history", cookies=second_admin).status_code == 404
        assert client.get(
            f"/api/clinic/patients/{patient_id}/history",
            cookies=owner,
            headers={"X-Hospital-ID": HOSPITAL_ID},
        ).status_code == 403
        support = client.post(
            f"/api/auth/platform/hospitals/{HOSPITAL_ID}/support-access",
            cookies=owner,
            json={"reason": "Investigating a reported data display defect", "duration_minutes": 5},
        )
        assert support.status_code == 201, support.text
        support_history = client.get(
            f"/api/clinic/patients/{patient_id}/history",
            cookies=owner,
            headers={"X-Hospital-ID": HOSPITAL_ID},
        )
        assert support_history.status_code == 200, support_history.text
        support_events = client.get(
            "/api/clinic/admin/audit-events",
            cookies=admin,
        ).json()
        assert any(
            event["actor_role"] == "support" and event["action"] == "patient_history.read"
            for event in support_events
        )
        assert client.delete(
            f"/api/auth/platform/support-access/{support.json()['id']}",
            cookies=owner,
        ).status_code == 200
        assert client.get(
            f"/api/clinic/patients/{patient_id}/history",
            cookies=owner,
            headers={"X-Hospital-ID": HOSPITAL_ID},
        ).status_code == 403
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
        incomplete_batch = client.post(f"/api/clinic/encounters/{encounter_id}/orders/batch", cookies=doctor, json={
            "kind": "test", "items": [{"test": "Complete blood count"}, {}],
        })
        assert incomplete_batch.status_code == 422
        order = client.post(f"/api/clinic/encounters/{encounter_id}/orders/batch", cookies=doctor, json={
            "kind": "test",
            "items": [
                {"test": "Complete blood count"},
                {"test": "Comprehensive metabolic panel"},
            ],
            "instructions": "Routine",
        })
        assert order.status_code == 201, order.text
        order_ids = {item["id"] for item in order.json()["orders"]}
        assert len(order_ids) == 2 and order.json()["bundle_id"]
        first_order_id = order.json()["orders"][0]["id"]
        assert client.get(
            "/api/clinic/orders",
            cookies=lab,
            params={"patient_id": patient_id},
        ).json()[0]["id"] in order_ids
        assert client.get(
            "/api/clinic/orders",
            cookies=lab,
            params={"patient_id": encounter["patient_number"]},
        ).json()[0]["id"] in order_ids
        assert client.get(
            "/api/clinic/orders",
            cookies=patient,
            params={"patient_id": patient_id},
        ).status_code == 403
        patient_orders = client.get("/api/clinic/orders", cookies=patient).json()
        assert order_ids.issubset({item["id"] for item in patient_orders})
        assert all(item["details"]["bundle_id"] == order.json()["bundle_id"] for item in patient_orders if item["id"] in order_ids)
        assert patient_orders[0]["prescriber_name"] == "Test Doctor"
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
        assert all(row["kind"] == "test" for row in lab_orders)
        assert client.get("/api/clinic/orders", cookies=pharmacy).json() == []
        lab_order = next(row for row in lab_orders if row["id"] == first_order_id)
        assert lab_order["kind"] == "test"
        assert set(lab_order) == {"id", "patient_number", "kind", "details", "status", "created_at"}
        assert lab_order["details"]["test"] == "Complete blood count"
        assert client.get("/api/clinic/orders", cookies=pharmacy, params={"patient_id": patient_id}).json() == []
        assert client.get(
            "/api/clinic/orders", cookies=lab, params={"patient_id": "PT-NOT-FOUND"},
        ).json() == []
        completed = client.post(f"/api/clinic/orders/{lab_order['id']}/complete", cookies=lab, json={
            "status": "completed",
            "result": {"summary": "Test result"},
            "attachment": {
                "filename": "lab-report.txt",
                "content_type": "text/plain",
                "content_base64": "VGVzdCBsYWIgcmVwb3J0",
            },
        })
        assert completed.status_code == 200, completed.text
        lab_attachment = client.get(f"/api/clinic/orders/{lab_order['id']}/attachment", cookies=lab)
        assert lab_attachment.status_code == 200 and lab_attachment.content == b"Test lab report"
        assert client.get(
            f"/api/clinic/orders/{lab_order['id']}/attachment", cookies=pharmacy,
        ).status_code == 403
        patient_order_with_report = next(
            row for row in client.get("/api/clinic/orders", cookies=patient).json()
            if row["id"] == lab_order["id"]
        )
        assert patient_order_with_report["result"]["attachment"]["filename"] == "lab-report.txt"
        assert "content_base64" not in patient_order_with_report["result"]["attachment"]
        remaining_lab_order = next(
            row for row in client.get("/api/clinic/orders", cookies=lab).json()
            if row["id"] in order_ids - {lab_order["id"]}
        )
        assert "bundle_id" not in remaining_lab_order["details"]
        second_completed = client.post(
            f"/api/clinic/orders/{remaining_lab_order['id']}/complete",
            cookies=lab,
            json={"status": "completed"},
        )
        assert second_completed.status_code == 200
        assert client.get("/api/clinic/orders", cookies=lab).json() == []
        incomplete_medicine = client.post(f"/api/clinic/encounters/{encounter_id}/orders", cookies=doctor, json={
            "kind": "medication", "encounter_id": encounter_id,
            "details": {"medicine": "Test medicine"},
        })
        assert incomplete_medicine.status_code == 422
        medicine = client.post(f"/api/clinic/encounters/{encounter_id}/orders/batch", cookies=doctor, json={
            "kind": "medication",
            "items": [
                {
                    "medicine": "Test medicine", "dose": "One tablet", "route": "oral",
                    "frequency": "Once daily", "duration": "Five days",
                },
                {
                    "medicine": "Second test medicine", "dose": "5 ml", "route": "oral",
                    "frequency": "Twice daily", "duration": "Three days",
                },
            ],
        })
        assert medicine.status_code == 201, medicine.text
        medicine_order_ids = {item["id"] for item in medicine.json()["orders"]}
        assert len(medicine_order_ids) == 2 and medicine.json()["bundle_id"]
        pharmacy_orders = client.get("/api/clinic/orders", cookies=pharmacy).json()
        assert all(row["kind"] == "medication" for row in pharmacy_orders)
        assert not any(row["id"] == lab_order["id"] for row in pharmacy_orders)
        pharmacy_batch = [row for row in pharmacy_orders if row["id"] in medicine_order_ids]
        assert len(pharmacy_batch) == 2
        pharmacy_order = pharmacy_batch[0]
        patient_medicine_orders = client.get("/api/clinic/orders", cookies=patient).json()
        assert medicine_order_ids.issubset({item["id"] for item in patient_medicine_orders})
        assert {
            item["details"]["bundle_id"]
            for item in patient_medicine_orders
            if item["id"] in medicine_order_ids
        } == {medicine.json()["bundle_id"]}
        pharmacy_patient_orders = client.get(
            "/api/clinic/orders", cookies=pharmacy, params={"patient_id": patient_id},
        ).json()
        assert {item["id"] for item in pharmacy_patient_orders} == medicine_order_ids
        dispensed = client.post(
            f"/api/clinic/orders/{pharmacy_order['id']}/complete",
            cookies=pharmacy,
            json={
                "status": "dispensed",
                "attachment": {
                    "filename": "dispensing-receipt.txt",
                    "content_type": "text/plain",
                    "content_base64": "VGVzdCByZWNlaXB0",
                },
            },
        )
        assert dispensed.status_code == 200
        pharmacy_attachment = client.get(
            f"/api/clinic/orders/{pharmacy_order['id']}/attachment", cookies=pharmacy,
        )
        assert pharmacy_attachment.status_code == 200 and pharmacy_attachment.content == b"Test receipt"
        other_pharmacy_order = next(row for row in client.get("/api/clinic/orders", cookies=pharmacy).json())
        assert other_pharmacy_order["id"] in medicine_order_ids - {pharmacy_order["id"]}
        second_dispensed = client.post(
            f"/api/clinic/orders/{other_pharmacy_order['id']}/complete",
            cookies=pharmacy,
            json={"status": "dispensed"},
        )
        assert second_dispensed.status_code == 200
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

        print("Checking shared simulator isolation and tenant-scoped triage updates...")
        assert client.patch("/api/patients/PT-9999/triage-status", json={"status": "Triage Review"}).status_code == 401
        assert client.patch("/api/patients/PT-9999/triage-status", cookies=patient, json={"status": "Triage Review"}).status_code == 403
        assert client.get("/api/queue", cookies=nurse).status_code == 403
        assert client.get("/api/doctors", cookies=admin).status_code == 403
        assert client.get("/api/kpis", cookies=nurse).status_code == 403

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

        print("Checking cross-hospital membership and patient record isolation...")
        existing_staff_invitation = client.post(
            f"/api/auth/platform/hospitals/{second_hospital_id}/invitations",
            cookies=owner,
            json={"email": "doctor@example.test", "role": "doctor"},
        )
        assert existing_staff_invitation.status_code == 201, existing_staff_invitation.text
        existing_staff_acceptance = client.post(
            "/api/auth/accept-invitation/existing",
            cookies=doctor,
            json={"token": existing_staff_invitation.json()["token"]},
        )
        assert existing_staff_acceptance.status_code == 201
        assert existing_staff_acceptance.json()["status"] == "pending"
        second_hospital_pending = client.get("/api/auth/pending-staff", cookies=second_admin)
        assert second_hospital_pending.status_code == 200
        second_hospital_doctor = next(
            row for row in second_hospital_pending.json() if row["email"] == "doctor@example.test"
        )
        assert client.post(
            f"/api/auth/staff/{second_hospital_doctor['id']}/decision",
            cookies=second_admin,
            json={"decision": "approve"},
        ).status_code == 200
        second_hospital_login = client.post("/api/auth/login", json={
            "email": "doctor@example.test", "password": PASSWORD,
            "hospital_id": second_hospital_id,
        })
        assert second_hospital_login.status_code == 200, second_hospital_login.text
        second_hospital_doctor_session = {
            "clinic_session": second_hospital_login.cookies.get("clinic_session")
        }
        assert client.get(
            "/api/clinic/queue",
            cookies=second_hospital_doctor_session,
            headers={"X-Hospital-ID": second_hospital_id},
        ).json() == []

        patient_role_invitation = client.post(
            f"/api/auth/platform/hospitals/{second_hospital_id}/invitations",
            cookies=owner,
            json={"email": "patient@example.test", "role": "doctor"},
        )
        assert patient_role_invitation.status_code == 409
        assert client.post(
            "/api/auth/join-hospital",
            cookies=patient,
            json={"hospital_id": second_hospital_id},
        ).status_code == 201
        second_hospital_patient_login = client.post("/api/auth/login", json={
            "email": "patient@example.test", "password": PASSWORD,
            "hospital_id": second_hospital_id,
        })
        assert second_hospital_patient_login.status_code == 200, second_hospital_patient_login.text
        second_hospital_patient = {
            "clinic_session": second_hospital_patient_login.cookies.get("clinic_session")
        }
        assert client.get(
            "/api/clinic/my/encounters",
            cookies=second_hospital_patient,
            headers={"X-Hospital-ID": second_hospital_id},
        ).json() == []
        platform_audit = client.get("/api/auth/platform/audit-events?limit=500", cookies=owner)
        assert platform_audit.status_code == 200
        assert any(event["action"] == "hospital.create" for event in platform_audit.json())

        wrong_delete_confirmation = client.request(
            "DELETE",
            f"/api/auth/platform/hospitals/{second_hospital_id}",
            cookies=owner,
            json={"confirmation_slug": "wrong-slug"},
        )
        assert wrong_delete_confirmation.status_code == 422
        permanent_delete = client.request(
            "DELETE",
            f"/api/auth/platform/hospitals/{second_hospital_id}",
            cookies=owner,
            json={"confirmation_slug": "eastside"},
        )
        assert permanent_delete.status_code == 200
        assert second_hospital_id not in {
            hospital["id"] for hospital in client.get("/api/auth/platform/hospitals", cookies=owner).json()
        }
        assert client.get(
            "/api/clinic/my/encounters",
            cookies=second_hospital_patient,
            headers={"X-Hospital-ID": second_hospital_id},
        ).status_code == 403
        assert client.get("/api/clinic/my/encounters", cookies=patient).json()
        deletion_audit = client.get("/api/auth/platform/audit-events?limit=500", cookies=owner).json()
        assert any(
            event["action"] == "hospital.delete"
            and event["resource_id"] == second_hospital_id
            and event["hospital_id"] is None
            for event in deletion_audit
        )

        print("All current role-based healthcare workflow checks passed.")


if __name__ == "__main__":
    try:
        run_suite()
    finally:
        TEST_DATA.cleanup()
