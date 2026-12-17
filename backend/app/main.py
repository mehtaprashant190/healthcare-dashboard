import asyncio
import os
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from app.routers import (
    kpis_router,
    patients_router,
    queue_router,
    doctors_router,
    simulation_router,
    websocket_router,
    diseases_router,
    auth_router,
    clinic_router,
    validation_router,
)
from app.services.simulation_service import simulation_service
from app.services.secure_store import init_db

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
INDEX_HTML = os.path.join(STATIC_DIR, "index.html")
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
FRONTEND_INDEX = FRONTEND_DIST / "index.html"
APP_ENV = os.environ.get("APP_ENV", "development").casefold()
DEV_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"] + [
    origin for port in range(8000, 8010) for origin in (f"http://localhost:{port}", f"http://127.0.0.1:{port}")
]
configured_origins = os.environ.get("ALLOWED_ORIGINS")
ALLOWED_ORIGINS = [origin.strip() for origin in configured_origins.split(",") if origin.strip()] if configured_origins else DEV_ORIGINS


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # The synthetic simulator is for local demos only; never mix simulated arrivals
    # with an operational deployment.
    loop_task = None if APP_ENV == "production" else asyncio.create_task(simulation_service.start_loop())
    if loop_task:
        print("[SYSTEM] Local synthetic patient simulation started.")
    try:
        yield
    finally:
        if loop_task:
            loop_task.cancel()
            try:
                await loop_task
            except asyncio.CancelledError:
                pass
            print("[SYSTEM] Local simulation loop terminated cleanly.")


app = FastAPI(
    title="Patient Care and Queue Workspace",
    description=(
        "Local demonstration workspace for authenticated patient intake, role-scoped clinical records, orders, queue management, and audited operational workflows. Not clinically validated for autonomous care."
    ),
    version="2.1.2",
    lifespan=lifespan,
)

# Enable Cross-Origin Resource Sharing (CORS) for React / Vite / Next.js clients
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_and_origin_guard(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        fetch_site = request.headers.get("sec-fetch-site", "")
        if fetch_site == "cross-site":
            return JSONResponse(status_code=403, content={"detail": "Cross-site state-changing requests are blocked"})
        origin = request.headers.get("origin")
        if origin:
            if origin not in ALLOWED_ORIGINS:
                return JSONResponse(status_code=403, content={"detail": "Origin is not allowed"})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

# Mount API Routers
app.include_router(kpis_router)
app.include_router(patients_router)
app.include_router(queue_router)
app.include_router(doctors_router)
app.include_router(simulation_router)
app.include_router(websocket_router)
app.include_router(diseases_router)
app.include_router(auth_router)
app.include_router(clinic_router)
app.include_router(validation_router)

# Mount static files
if os.path.exists(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="frontend-assets")


@app.get("/", response_class=HTMLResponse)
def root(request: Request):
    """
    Serves the live interactive modern healthcare dashboard.
    If the caller explicitly requests application/json, returns system API telemetry.
    """
    accept = request.headers.get("accept", "")
    if "application/json" in accept and "text/html" not in accept:
        return api_info()

    if FRONTEND_INDEX.exists():
        return FileResponse(FRONTEND_INDEX)
    return HTMLResponse("<h1>Dashboard UI not built.</h1><p>Run <code>cd frontend && npm install && npm run build</code>, then restart the backend.</p>", status_code=503)


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_view():
    if FRONTEND_INDEX.exists():
        return FileResponse(FRONTEND_INDEX)
    return HTMLResponse("<h1>Dashboard UI not built.</h1><p>Run <code>cd frontend && npm run build</code>, then restart the backend.</p>", status_code=503)


@app.get("/api")
def api_info():
    return {
        "system": "AI Patient Queue & Resource Optimization System",
        "workspace_version": "2.1.2",
        "hospital": "St. Jude Metropolitan Trauma & Emergency Center",
        "status": "ONLINE",
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "websocket_endpoint": "/ws",
        "endpoints": {
            "kpis": "/api/kpis",
            "queue": "/api/queue",
            "doctors": "/api/doctors",
            "patients": "/api/patients",
            "diseases": "/api/diseases",
            "triage": "/api/patients/triage",
            "simulation": "/api/simulation",
        }
    }
