from fastapi import APIRouter, Depends
from app.models.simulation import KPISummary
from app.services.simulation_service import simulation_service
from app.routers.auth import require_roles

router = APIRouter(prefix="/api/kpis", tags=["KPIs"], dependencies=[Depends(require_roles("admin", "nurse", "reception"))])


@router.get("", response_model=KPISummary)
def get_kpis():
    """
    Returns current hospital emergency department KPIs:
    - Total Waiting Patients
    - Emergency Cases (ESI 1 & 2)
    - Available Doctors
    - Average Predicted Wait Time (minutes)
    - Active Consultations & Capacity metrics
    """
    return simulation_service.calculate_kpis()
