from fastapi import APIRouter, Depends, HTTPException, Query
from typing import List, Optional
from pydantic import BaseModel, Field

from app.models.patient import Patient, PatientStatus, UrgencyLevel, PatientTriageUpdateRequest
from app.services.simulation_service import simulation_service
from app.routers.auth import require_simulation_workspace

router = APIRouter(
    prefix="/api/queue",
    tags=["Dynamic Priority Queue"],
    dependencies=[Depends(require_simulation_workspace)],
)


class PriorityOverrideRequest(BaseModel):
    priority_score: float = Field(..., ge=0.0, le=100.0, description="Clinician overridden priority score")
    reason: Optional[str] = Field("Manual clinical re-triage", description="Clinical reason for adjustment")


class DoctorAssignmentRequest(BaseModel):
    doctor_id: str = Field(..., description="ID of doctor to assign patient to")


@router.get("", response_model=List[Patient])
def get_queue(
    urgency: Optional[str] = Query(None, description="Filter by urgency level (e.g. Resuscitation, Emergent, Urgent)"),
    search: Optional[str] = Query(None, description="Search query by name, ID, or chief complaint")
):
    """
    Returns the live Dynamic Priority Queue sorted by dynamic priority score descending.
    Supports filtering by urgency level and clinical search.
    """
    waiting = simulation_service.queue_mgr.get_waiting_queue()

    if urgency and urgency.lower() != "all":
        waiting = [p for p in waiting if p.triage.urgency_category.value.lower() == urgency.lower()]

    if search:
        query = search.strip().lower()
        waiting = [
            p for p in waiting
            if query in p.name.lower() or query in p.id.lower() or query in p.chief_complaint.lower()
        ]

    return waiting


@router.post("/{patient_id}/prioritize", response_model=Patient)
async def override_priority(patient_id: str, request: PriorityOverrideRequest):
    """
    Allows emergency department clinicians to manually elevate or de-escalate
    a patient's dynamic priority score with clinical justification.
    """
    patient = simulation_service.queue_mgr.override_priority(
        patient_id=patient_id,
        new_priority=request.priority_score,
        reason=request.reason
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found in queue")

    await simulation_service.broadcast_event(
        "QUEUE_UPDATED",
        {"patient_id": patient_id, "action": "PRIORITY_OVERRIDE", "new_priority": patient.dynamic_priority}
    )
    return patient


@router.patch("/{patient_id}/triage-status", response_model=Patient)
@router.put("/{patient_id}/triage-status", response_model=Patient)
@router.post("/{patient_id}/triage-status", response_model=Patient)
@router.patch("/{patient_id}/status", response_model=Patient)
@router.put("/{patient_id}/status", response_model=Patient)
async def update_queue_patient_triage_status(patient_id: str, request: PatientTriageUpdateRequest):
    """
    Updates a queued patient's triage status, urgency classification, ESI level,
    priority score, or clinical notes.
    """
    target_status = request.status
    target_urgency = request.urgency_category
    target_esi = request.esi_level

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
        raise HTTPException(status_code=404, detail="Patient not found in queue")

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


@router.post("/{patient_id}/assign")
async def manual_assign_doctor(patient_id: str, request: DoctorAssignmentRequest):
    """
    Manually dispatches a specific waiting patient to a designated available doctor.
    """
    patient = simulation_service.queue_mgr.get_patient(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    doctor = simulation_service.doctor_mgr.get_doctor(request.doctor_id)
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")

    if doctor.status != "Available":
        raise HTTPException(status_code=400, detail=f"Doctor is currently {doctor.status}")

    assigned = simulation_service.doctor_mgr.assign_patient_to_doctor(doctor.id, patient)
    if not assigned:
        raise HTTPException(status_code=500, detail="Assignment failed")

    await simulation_service.broadcast_event(
        "PATIENT_ASSIGNED",
        {
            "doctor_id": doctor.id,
            "doctor_name": doctor.name,
            "patient_id": patient.id,
            "patient_name": patient.name,
        }
    )
    return {"status": "success", "message": f"Assigned {patient.name} to {doctor.name}"}


@router.delete("/{patient_id}")
async def discharge_or_cancel_patient(patient_id: str):
    """
    Removes or discharges a patient from the queue.
    """
    removed = simulation_service.queue_mgr.remove_patient(patient_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Patient not found in active queue")

    await simulation_service.broadcast_event(
        "PATIENT_DISCHARGED",
        {"patient_id": patient_id}
    )
    return {"status": "success", "message": f"Patient {patient_id} discharged/removed"}
