from fastapi import APIRouter, Depends, HTTPException
from typing import List
from app.models.doctor import Doctor, DoctorStatus, DoctorStatusUpdate
from app.models.patient import PatientStatus
from app.services.simulation_service import simulation_service
from app.routers.auth import require_simulation_workspace

router = APIRouter(
    prefix="/api/doctors",
    tags=["Doctor Availability & Workload"],
    dependencies=[Depends(require_simulation_workspace)],
)


@router.get("", response_model=List[Doctor])
def get_doctors():
    """
    Returns all doctors, their current availability status,
    active consultations with patient names and progress percentages,
    and shift workload metrics (patients seen, fatigue rating).
    """
    return simulation_service.doctor_mgr.get_all_doctors()


@router.get("/{doctor_id}", response_model=Doctor)
def get_doctor(doctor_id: str):
    doctor = simulation_service.doctor_mgr.get_doctor(doctor_id)
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")
    return doctor


@router.post("/{doctor_id}/toggle_break", response_model=Doctor)
async def toggle_break(doctor_id: str):
    """
    Toggles a doctor between Available and On Break.
    """
    doc = simulation_service.doctor_mgr.toggle_doctor_break(doctor_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Doctor not found")

    await simulation_service.broadcast_event(
        "DOCTOR_UPDATED",
        {"doctor": doc.model_dump(mode="json")}
    )
    return doc


@router.post("/{doctor_id}/finish_consultation")
async def finish_consultation(doctor_id: str):
    """
    Clinician manually discharges or finishes active consultation early,
    immediately marking the doctor as Available for the next queue patient.
    """
    completed_patient_id = simulation_service.doctor_mgr.complete_consultation_early(doctor_id)
    if not completed_patient_id:
        raise HTTPException(status_code=400, detail="Doctor is not currently in consultation")

    # Mark patient completed
    patient = simulation_service.queue_mgr.get_patient(completed_patient_id)
    if patient:
        patient.status = PatientStatus.COMPLETED

    doc = simulation_service.doctor_mgr.get_doctor(doctor_id)
    await simulation_service.broadcast_event(
        "CONSULTATION_COMPLETED",
        {
            "doctor_id": doctor_id,
            "patient_id": completed_patient_id,
            "doctor": doc.model_dump(mode="json") if doc else None,
        }
    )
    return {
        "status": "success",
        "message": f"Consultation for patient {completed_patient_id} completed",
        "doctor": doc
    }
