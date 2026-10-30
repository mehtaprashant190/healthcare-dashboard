# Healthcare Dashboard System — Development & Architecture Guidelines

Emergency department queue management, simulation prototype, and rule-based triage decision support system.

---

## 1. Project Overview & Architecture

- **Domain**: Emergency department triage, dynamic queuing with anti-starvation aging, real-time doctor availability telemetry, and clinical simulation.
- **Backend**: FastAPI (Python 3.11+), Pydantic v2, WebSockets, Uvicorn.
- **Frontend**: React 18, TypeScript 5, Vite, Tailwind CSS 3, Lucide Icons.
- **Storage & Security**: SQLite3 with Fernet symmetric field-level encryption for PII, clinical notes, and vitals (`backend/data/clinic.sqlite3`). Argon2id password hashing. HTTP-only session cookies (`clinic_session`).
- **Real-Time Layer**: WebSocket server at `/ws` for live queue updates, KPI broadcasts, and surge notifications.

---

## 2. Directory Layout

```
healthcare-dashboard-system/
├── backend/
│   ├── app/
│   │   ├── data/                 # Bundled static catalogs (e.g. disease_reference.json)
│   │   ├── models/               # Pydantic v2 schemas (patient.py, doctor.py, simulation.py)
│   │   ├── routers/              # API endpoints (auth, clinic, patients, queue, doctors, kpis, simulation, validation, websocket)
│   │   ├── services/             # Core business logic (triage_ai, queue_manager, doctor_manager, clinic_service, secure_store, simulation_service, disease_catalog)
│   │   ├── static/               # Static assets & frontend fallbacks
│   │   └── main.py               # FastAPI application factory and route mounting
│   ├── data/                     # Local SQLite DB & encryption key (gitignored)
│   ├── scripts/                  # Utility scripts (e.g. create_admin.py)
│   ├── requirements.txt          # Python dependencies
│   ├── run.py                    # Server entrypoint (Uvicorn runner)
│   └── test_backend.py           # Automated smoke test suite using temporary encrypted DB
├── frontend/
│   ├── src/
│   │   ├── components/           # UI components (AuthGate, RoleWorkspace, PatientTriageModal, DynamicQueueTable, DoctorCards, KPICards, Navbar, SimulationDrawer, OverrideModal)
│   │   ├── services/             # API client, WebSocket manager, and authentication
│   │   ├── types/                # TypeScript interfaces and type definitions
│   │   ├── App.tsx               # Main application view & routing
│   │   ├── main.tsx              # DOM root mount
│   │   └── index.css             # Tailwind base & custom styles
│   ├── package.json              # Frontend scripts & dependencies
│   ├── vite.config.ts            # Vite bundler configuration
│   ├── tsconfig.json             # TypeScript compiler configuration
│   └── tailwind.config.js        # Tailwind CSS styling config
├── Start-HealthcareDashboard.ps1 # One-click Windows launch script
└── README.md                     # Human-facing project documentation
```

---

## 3. Key Workflows & CLI Commands

### Backend Development & Testing

Always execute backend commands from the `backend/` directory:

- **Start API server**:
  ```bash
  cd backend
  python run.py
  ```
  Accessible at `http://localhost:8000` (Swagger UI at `/docs`, WebSockets at `/ws`).
- **Run automated test suite**:
  ```bash
  cd backend
  python test_backend.py
  ```
  *Note*: The smoke test suite creates an isolated temporary encrypted database that is wiped upon completion. It never mutates `backend/data/clinic.sqlite3`.

### Frontend Development & Build

Always execute frontend commands from the `frontend/` directory:

- **Install dependencies**:
  ```bash
  cd frontend
  npm install
  ```
- **Development server with HMR**:
  ```bash
  cd frontend
  npm run dev
  ```
- **Type check and production build**:
  ```bash
  cd frontend
  npm run build
  ```
  *Important*: The FastAPI backend serves the prebuilt frontend from `frontend/dist` when hosted as a single unit. Run `npm run build` whenever frontend changes need to be reflected in the combined backend runner.

---

## 4. Clinical Decision Support & Triage Rules

1. **Demonstration & Decision-Support Only**:
   - The triage engine is a demonstration decision-support tool, **not** an autonomous diagnostic device or clinically validated ESI algorithm.
   - Never enter real Protected Health Information (PHI) or patient records.
2. **Adult NEWS2 Protocol**:
   - Calculated in `backend/app/services/triage_ai.py` based on the Royal College of Physicians NEWS2 guidelines (incorporating supplemental oxygen).
3. **Pediatric & Maternal Safeguards**:
   - Do **not** calculate adult NEWS2 for pediatric or maternal encounters.
   - Use provisional clinician-review escalation flags (infant fever, carer concern, severe BP, maternal danger signs) and route directly to clinician verification.
4. **Symptom Reference & Overlaps**:
   - Matched symptoms from `disease_reference.json` can raise suggested triage acuity or recommend relevant specialties, but a candidate match must **never lower** clinical acuity.

---

## 5. Security & Role-Based Access Control (RBAC)

1. **Role Enforcement**:
   - Validated roles: `admin`, `doctor`, `nurse`, `receptionist`, `lab_technician`, `pharmacist`, `patient`.
   - Doctor/Nurse/Staff registrations require administrator approval before operational access is granted.
   - Patient accounts activate immediately upon registration.
2. **Data Encryption**:
   - Email addresses, demographics, notes, orders, and vitals must pass through `backend/app/services/secure_store.py` for Fernet field encryption before SQLite insertion.
3. **Simulated Payments**:
   - Payments are strictly simulated (`demo_unpaid`). No real credit card or payment gateway processing occurs.

---

## 6. Coding & Contribution Conventions

- **Python**: Follow PEP 8 and use type annotations with Pydantic v2 schemas for all request/response models.
- **Frontend**: Modular React functional components with TypeScript strict typing; styling via Tailwind utility classes.
- **Error Handling**: Return structured HTTP error codes (`400`, `401`, `403`, `404`, `422`) with clear detail messages.
- **Regression Testing**: When modifying routes in `backend/app/routers/` or services in `backend/app/services/`, always rerun `python test_backend.py` to ensure all auth, triage, and role-based workflows pass.
