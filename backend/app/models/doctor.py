from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class DoctorStatus(str, Enum):
    AVAILABLE = "Available"
    IN_CONSULTATION = "In Consultation"
    ON_BREAK = "On Break"
    OFF_DUTY = "Off Duty"


class Doctor(BaseModel):
    id: str = Field(..., description="Doctor Identifier, e.g. DOC-01")
    name: str = Field(..., description="Doctor's full name, e.g. Dr. Sarah Chen, MD")
    title: str = Field("Attending Emergency Physician", description="Clinical title / role")
    specialty: str = Field("Emergency Medicine", description="Medical specialty")
    status: DoctorStatus = Field(DoctorStatus.AVAILABLE, description="Current availability status")
    current_patient_id: Optional[str] = Field(None, description="ID of patient currently under care")
    current_patient_name: Optional[str] = Field(None, description="Name of current patient")
    current_patient_urgency: Optional[str] = Field(None, description="Urgency badge of current patient")
    consultation_progress_pct: float = Field(0.0, ge=0.0, le=100.0, description="Percentage of consultation completed")
    consultation_elapsed_min: float = Field(0.0, description="Minutes elapsed in current consultation")
    consultation_total_min: float = Field(0.0, description="Total expected consultation length")
    consultation_remaining_min: float = Field(0.0, description="Estimated minutes remaining")
    patients_treated_today: int = Field(0, description="Total patients treated this shift")
    shift_hours_logged: float = Field(4.5, description="Hours on shift")
    fatigue_score: float = Field(15.0, ge=0.0, le=100.0, description="Doctor workload/fatigue indicator (0-100%)")
    efficiency_rating: float = Field(4.9, ge=1.0, le=5.0, description="Clinical throughput rating")
    avatar_color: str = Field("#3B82F6", description="Avatar accent color for UI display")
    room_number: str = Field("ER-Bay 1", description="Assigned room or examination bay")


class DoctorStatusUpdate(BaseModel):
    status: DoctorStatus
    reason: Optional[str] = None
