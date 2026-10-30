from pydantic import BaseModel, Field
from typing import Any, Optional, Dict
from datetime import datetime


class SimulationConfig(BaseModel):
    is_running: bool = Field(True, description="Whether the live simulation ticks are actively progressing")
    speed_multiplier: float = Field(1.0, ge=0.5, le=20.0, description="Simulation speed multiplier (1x, 2x, 5x, 10x)")
    arrival_rate_per_hour: float = Field(18.0, ge=1.0, le=120.0, description="Patient arrivals per hour (Poisson process)")
    active_doctor_count: int = Field(5, ge=1, le=15, description="Number of currently active doctors")
    surge_mode_active: bool = Field(False, description="Flag indicating mass casualty / emergency surge condition")
    auto_assign_doctors: bool = Field(True, description="Automatically dispatch highest dynamic priority patient to available doctors")


class KPISummary(BaseModel):
    total_waiting: int = Field(..., description="Patients currently in waiting room awaiting care")
    emergency_cases: int = Field(..., description="Number of patients in ESI 1 (Resuscitation) or ESI 2 (Emergent)")
    available_doctors: int = Field(..., description="Doctors ready to receive new patients")
    avg_predicted_wait_time: float = Field(..., description="Average predicted wait time in minutes")
    active_consultations: int = Field(..., description="Number of consultations currently in progress")
    total_treated_today: int = Field(..., description="Total patients successfully treated & discharged")
    bed_occupancy_rate: float = Field(..., description="Percentage of ER capacity utilized")
    longest_wait_time_minutes: float = Field(..., description="Longest duration a patient has been waiting")
    system_stress_index: float = Field(..., description="Overall emergency department saturation index (0-100)")
    last_updated: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class WebSocketEvent(BaseModel):
    event_type: str = Field(..., description="Event type: TICK, PATIENT_ADDED, PATIENT_ASSIGNED, PATIENT_DISCHARGED, SIMULATION_UPDATED, KPI_UPDATED, SURGE_ALERT")
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    payload: Dict[str, Any] = Field(default_factory=dict)
