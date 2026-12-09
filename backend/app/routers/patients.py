from fastapi import APIRouter, Depends, HTTPException
from typing import List
from app.models.patient import (
    Patient,
    PatientRegistrationRequest,
    PatientTriageUpdateRequest,
    PatientStatus,
    UrgencyLevel,
    TriageAssessment,
)
from app.services.triage_ai import AITriageEngine
from app.services.simulation_service import simulation_service
from app.models.doctor import DoctorStatus
from app.routers.auth import get_current_user, require_simulation_roles, require_simulation_workspace

router = APIRouter(
    prefix="/api/patients",
    tags=["Patients & AI Triage"],
    dependencies=[Depends(get_current_user), Depends(require_simulation_workspace)],
)


def _add_available_doctors(assessment: TriageAssessment) -> TriageAssessment:
    specialties = {value.casefold() for value in assessment.recommended_specialties}
    roster = simulation_service.doctor_mgr.get_all_doctors()
    matches = [
        doctor for doctor in roster
        if any(
            doctor.specialty.casefold() == specialty
            or doctor.specialty.casefold() in specialty
            or specialty in doctor.specialty.casefold()
            for specialty in specialties
        )
    ]
    matches.sort(key=lambda doctor: (doctor.status != DoctorStatus.AVAILABLE, doctor.name))
    assessment.available_doctors = [
        {"id": doctor.id, "name": doctor.name, "specialty": doctor.specialty, "status": doctor.status.value}
        for doctor in matches
    ]
    return assessment


@router.post("/triage", response_model=TriageAssessment)
def evaluate_triage(request: PatientRegistrationRequest, user: dict = Depends(require_simulation_roles("patient", "doctor", "nurse"))):
    """
    AI Triage Evaluation endpoint for the New Patient Registration Modal.
    Analyzes patient complaints, symptom tags, vitals (NEWS2 score),
    and clinical risk factors. Returns ESI level, urgency badge,
    priority score, clinical rationale, and recommended specialist.
    Does NOT enqueue the patient until confirmed.
    """
    return _add_available_doctors(AITriageEngine.assess_patient(request))


@router.post("", response_model=Patient)
async def register_patient(request: PatientRegistrationRequest, user: dict = Depends(require_simulation_roles("doctor", "nurse", "reception", "admin"))):
    """
    Registers a new patient, performs AI triage assessment,
    calculates initial dynamic priority score, adds them to the queue,
    and broadcasts the new patient event to all connected dashboard clients.
    """
    patient = simulation_service.queue_mgr.register_patient(request)
    _add_available_doctors(patient.triage)
    
    # Broadcast patient arrival event
    await simulation_service.broadcast_event(
        "PATIENT_ADDED",
        {"patient": patient.model_dump(mode="json")}
    )
    
    return patient


@router.get("", response_model=List[Patient])
def list_patients(user: dict = Depends(require_simulation_roles("doctor", "nurse", "admin"))):
    """
    Retrieves all patients currently in the system.
    """
    return simulation_service.queue_mgr.get_all_patients()


@router.get("/{patient_id}", response_model=Patient)
def get_patient(patient_id: str, user: dict = Depends(require_simulation_roles("doctor", "nurse", "admin"))):
    """
    Retrieves a single patient by ID.
    """
    patient = simulation_service.queue_mgr.get_patient(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.patch("/{patient_id}/triage-status", response_model=Patient)
@router.put("/{patient_id}/triage-status", response_model=Patient)
@router.post("/{patient_id}/triage-status", response_model=Patient)
@router.patch("/{patient_id}/status", response_model=Patient)
@router.put("/{patient_id}/status", response_model=Patient)
@router.patch("/{patient_id}/triage", response_model=Patient)
@router.put("/{patient_id}/triage", response_model=Patient)
async def update_patient_triage_status(
    patient_id: str,
    request: PatientTriageUpdateRequest,
    user: dict = Depends(require_simulation_roles("doctor", "nurse", "reception", "admin")),
):
    """
    Updates a patient's triage status, urgency classification, ESI level,
    priority score, recommended specialty, and clinical notes.
    Recalculates dynamic priority anti-starvation score and estimated wait times,
    and broadcasts updates to all connected dashboard WebSocket clients.
    """
    target_status = request.status
    target_urgency = request.urgency_category
    target_esi = request.esi_level

    # Normalize triage_status string if provided
    if request.triage_status:
        val = request.triage_status.strip()
        status_matched = False
        for ps in PatientStatus:
            if val.casefold() == ps.value.casefold():
                if target_status is None:
                    target_status = ps
                status_matched = True
                break
        if not status_matched:
            for ul in UrgencyLevel:
                if val.casefold() == ul.value.casefold():
                    if target_urgency is None:
                        target_urgency = ul
                    break

    patient = simulation_service.queue_mgr.update_triage_status(
        patient_id=patient_id,
        status=target_status,
        esi_level=target_esi,
        urgency_category=target_urgency,
        priority_score=request.priority_score,
        notes=request.notes,
        recommended_specialty=request.recommended_specialty,
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    _add_available_doctors(patient.triage)

    # Broadcast real-time update events
    await simulation_service.broadcast_event(
        "PATIENT_UPDATED",
        {"patient": patient.model_dump(mode="json"), "patient_id": patient.id}
    )
    await simulation_service.broadcast_event(
        "QUEUE_UPDATED",
        {
            "patient_id": patient.id,
            "action": "TRIAGE_STATUS_UPDATE",
            "status": patient.status.value,
            "dynamic_priority": patient.dynamic_priority,
        }
    )

    return patient
