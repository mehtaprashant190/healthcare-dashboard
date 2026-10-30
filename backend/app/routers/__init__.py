from app.routers.kpis import router as kpis_router
from app.routers.patients import router as patients_router
from app.routers.queue import router as queue_router
from app.routers.doctors import router as doctors_router
from app.routers.simulation import router as simulation_router
from app.routers.websocket import router as websocket_router
from app.routers.diseases import router as diseases_router
from app.routers.auth import router as auth_router
from app.routers.clinic import router as clinic_router
from app.routers.validation import router as validation_router

__all__ = [
    "kpis_router",
    "patients_router",
    "queue_router",
    "doctors_router",
    "simulation_router",
    "websocket_router",
    "diseases_router",
    "auth_router",
    "clinic_router",
    "validation_router",
]
