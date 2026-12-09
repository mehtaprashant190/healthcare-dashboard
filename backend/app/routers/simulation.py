from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import Optional

from app.models.simulation import SimulationConfig
from app.services.simulation_service import simulation_service
from app.routers.auth import require_simulation_workspace

router = APIRouter(
    prefix="/api/simulation",
    tags=["Simulation Engine Controls"],
    dependencies=[Depends(require_simulation_workspace)],
)


class UpdateSimulationConfigRequest(BaseModel):
    is_running: Optional[bool] = None
    speed_multiplier: Optional[float] = Field(None, ge=0.5, le=20.0)
    arrival_rate_per_hour: Optional[float] = Field(None, ge=1.0, le=120.0)
    active_doctor_count: Optional[int] = Field(None, ge=1, le=12)
    auto_assign_doctors: Optional[bool] = None


@router.get("", response_model=SimulationConfig)
def get_simulation_status():
    """
    Returns current simulation parameters, arrival rates,
    doctor capacity count, and run status.
    """
    return simulation_service.config


@router.post("/config", response_model=SimulationConfig)
async def update_simulation_config(request: UpdateSimulationConfigRequest):
    """
    Updates simulation control sliders:
    - Patient arrival rate (arrivals per hour)
    - Active doctor count slider
    - Simulation speed multiplier (1x, 2x, 5x)
    """
    if request.is_running is not None:
        simulation_service.config.is_running = request.is_running

    if request.speed_multiplier is not None:
        simulation_service.config.speed_multiplier = request.speed_multiplier

    if request.arrival_rate_per_hour is not None:
        simulation_service.config.arrival_rate_per_hour = request.arrival_rate_per_hour

    if request.active_doctor_count is not None:
        actual_count = simulation_service.doctor_mgr.set_active_doctor_count(request.active_doctor_count)
        simulation_service.config.active_doctor_count = actual_count

    if request.auto_assign_doctors is not None:
        simulation_service.config.auto_assign_doctors = request.auto_assign_doctors

    await simulation_service.broadcast_event(
        "SIMULATION_UPDATED",
        simulation_service.config.model_dump(mode="json")
    )
    return simulation_service.config


@router.post("/start")
async def start_simulation():
    """
    Starts or resumes live simulation processing ticks.
    """
    simulation_service.config.is_running = True
    await simulation_service.broadcast_event(
        "SIMULATION_UPDATED",
        simulation_service.config.model_dump(mode="json")
    )
    return {"status": "running", "config": simulation_service.config}


@router.post("/pause")
async def pause_simulation():
    """
    Pauses live simulation ticks and patient arrival processes.
    """
    simulation_service.config.is_running = False
    await simulation_service.broadcast_event(
        "SIMULATION_UPDATED",
        simulation_service.config.model_dump(mode="json")
    )
    return {"status": "paused", "config": simulation_service.config}


@router.post("/reset")
async def reset_simulation():
    """
    Resets the entire hospital state, doctor workloads, and patient queue
    back to standard initial seed state.
    """
    simulation_service.reset_to_seed_data()
    await simulation_service.broadcast_event(
        "SIMULATION_RESET",
        {"message": "System reset to default baseline"}
    )
    return {"status": "reset", "message": "Hospital state reset to default seed data"}


@router.post("/surge")
async def trigger_emergency_surge():
    """
    Simulates a Mass Casualty Incident (MCI) or sudden Emergency Surge:
    Injects multiple critical trauma patients simultaneously to demonstrate
    real-time dynamic AI priority reordering and resource re-allocation.
    """
    surge_patients = simulation_service.trigger_emergency_surge()
    await simulation_service.broadcast_event(
        "SURGE_TRIGGERED",
        {
            "alert": "MASS CASUALTY SURGE PROTOCOL ACTIVATED",
            "surge_patient_count": len(surge_patients),
            "patients": [p.model_dump(mode="json") for p in surge_patients]
        }
    )
    return {
        "status": "surge_active",
        "message": f"Injected {len(surge_patients)} critical trauma resuscitation patients",
        "surge_patients": surge_patients
    }
