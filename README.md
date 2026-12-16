# AI Patient Queue & Resource Optimization System 🏥⚡

An emergency department queue management and simulation prototype with rule-based triage decision support.

Built with **FastAPI**, **Pydantic v2**, **WebSockets**, **React**, **Tailwind CSS**, and **Lucide Icons**. It is intended for demonstration and workflow development, not unsupervised clinical use.

---

## 🌟 Key System Capabilities

### 1. Top Navbar & Hospital Branding
- **Branding**: Hospital identity banner, Level-1 Trauma command center designation.
- **Real-time Connectivity Badge**: Live WebSocket streaming status indicator with automatic reconnection and fallback.
- **Simulation Status Pill**: Shows whether simulation engine is actively running or paused, along with clock speed multiplier (1x, 2x, 5x).
- **Surge Alert System**: Flashing indicator when Mass Casualty Incident (MCI) or emergency surge protocol is active.
- **Header Action Triggers**: Quick-access buttons for *New Patient Registration* and *Simulation Controls Drawer*.

### 2. Four Real-Time Summary KPI Cards
- **Total Waiting**: Live count of waiting patients with acuity breakdown and capacity warning.
- **Emergency Cases**: Real-time count of critical ESI 1 (Resuscitation) and ESI 2 (Emergent) patients with an active emergency pulse indicator.
- **Available Doctors**: Available doctors ready for assignment vs. total shift roster, plus current bed occupancy rate.
- **Avg Predicted Wait Time**: Dynamically calculated remaining wait time in minutes across the queue, taking into account doctor throughput and clinical urgency.

### 3. Split-View Main Section
- **Left Side: Dynamic Priority Queue Table**:
  - **Dynamic Priority Score**: Algorithmic score incorporating baseline clinical severity plus **anti-starvation aging** (ensures stable lower-acuity patients are not indefinitely starved of care).
  - **Clinical Urgency Badges**:
    - **ESI 1 - Resuscitation** (Red / Pulsing)
    - **ESI 2 - Emergent** (Orange)
    - **ESI 3 - Urgent** (Yellow)
    - **ESI 4 - Less Urgent** (Blue)
    - **ESI 5 - Non-Urgent** (Green)
  - **Comprehensive Patient Metrics**: ID, name, age, gender, chief complaint, symptom tags, vitals (HR, BP, SpO2, Temp, Pain).
  - **Elapsed & Predicted ETAs**: Dynamic live wait time counter and predicted time to doctor consultation.
  - **Clinician Override**: Modal for bedside doctors or triage nurses to manually elevate priority with clinical justification.
  - **Search & Urgency Filters**: Real-time client-side search across names, IDs, and symptoms.
- **Right Side: Doctor Availability Cards**:
  - **Staff Cards**: Doctor avatar, name, specialty (Trauma, Cardiology, Acute Care, Pediatrics, Fast Track), and exam bay.
  - **Real-Time Consultation Tracking**: Live progress bar (0–100%), active patient name, urgency tag, elapsed consultation minutes, and countdown timer.
  - **Workload & Fatigue Telemetry**: Shift hours logged, patients treated today, and fatigue index percentage.
  - **Direct Actions**: Instant status toggle (*Available* ↔ *On Break*) and *Discharge Bay* early completion.

### 4. Modal Dialog: New Patient Registration & AI Triage
- **Clinical Inputs**: Full demographics, chief complaint, symptom checklist chips.
- **Physiological Vitals**: Heart Rate, Systolic/Diastolic BP, Respiration Rate, SpO2, Temperature (°C), Pain Scale slider (0–10), and AVPU consciousness scale.
- **Pre-existing Risk Factors**: Cardiac history, hypertension, diabetes, COPD, immunocompromised status, pregnancy.
- **AI Triage Assessment Engine**:
  - Instant evaluation via `/api/patients/triage`.
- Calculates adult **NEWS2** (including supplemental oxygen) when that pathway applies.
- Produces a rule-based suggested acuity and queue priority, with clinician-facing rationale.
- Shows possible CSV symptom overlaps, several relevant specialties, and matching roster availability.
  - Generates transparent, bulleted clinical rationale.
  - Recommends doctor specialty and immediate interventions.
- **One-Click Clinical Presets**: Test acute cardiac arrest, open fracture trauma, asthma exacerbation, or minor sprains with a single click.

### 5. Bottom Drawer: Simulation Controls
- **Slide-Up Bottom Sheet**: Smooth backdrop-blurred drawer for system stress testing.
- **Patient Arrival Rate Slider**: 2 to 60 patients/hour modeling a discrete Poisson arrival process.
- **Active Doctor Staffing Slider**: 1 to 6 active clinical bays.
- **Simulation Clock Speed**: 0.5x, 1.0x, 2.0x, 5.0x multipliers.
- **Simulation State Controls**: Play, Pause, and System Reset.
- **🚨 Trigger Mass Casualty Surge**: Instantly injects 3 high-acuity trauma resuscitation patients to demonstrate real-time queue reordering and automated doctor dispatching.

---

## 🚀 How to Run

### Start from the Windows Desktop

Double-click **Healthcare Dashboard** on the Desktop. The shortcut starts the local backend in the background, waits for it to become ready, and opens the dashboard in your default browser. It reuses the current app version; if an older server still occupies port 8000, it starts the updated version on the next available port from 8001–8009. Use the page opened by the shortcut rather than an older browser tab. Python and the backend dependencies must be installed; the frontend build is used when present. To rebuild the frontend after changing its code, run `npm run build` from `frontend` once.

If Windows blocks the shortcut on first use, choose **More info → Run anyway** only if this is the shortcut you created for this project. To stop the local server, close the Python process named for `backend/run.py` from Task Manager.

### Step 1: Start the Backend Server

```bash
cd backend
python run.py
```

The server will start on `http://localhost:8000`:
- **Interactive Dashboard**: Open `http://localhost:8000/` or `http://localhost:8000/dashboard` in any web browser.
- **OpenAPI Swagger UI**: Open `http://localhost:8000/docs` to test all REST endpoints interactively.
- **WebSocket Live Stream**: `ws://localhost:8000/ws`.

### Step 2: Run Automated Backend Tests

```bash
cd backend
python test_backend.py
```

The current role-based smoke suite uses its own temporary encrypted database and deletes that database after the run. It checks dashboard delivery, owner bootstrap, hospital setup, invitation and membership flows, tenant isolation, audited support access, encrypted extension settings, access controls, staff approval, triage/intake, doctor availability, record access, alerts, lab and pharmacy completion, patient privacy/export, simulated payments, independent case review, and audit events. It does not write to the local `backend/data/clinic.sqlite3` database and does not establish clinical safety or validity.

---

## 📡 REST API & WebSocket Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` or `/dashboard` | Interactive Web Dashboard |
| `GET` | `/api` | System API metadata & status |
| `GET` | `/api/kpis` | Summary KPI cards data |
| `GET` | `/api/queue` | Dynamic Priority Queue (supports `?urgency=&search=`) |
| `POST` | `/api/queue/{id}/prioritize` | Clinician manual priority override |
| `POST` | `/api/queue/{id}/assign` | Assign patient to a specific doctor |
| `DELETE`| `/api/queue/{id}` | Discharge / remove patient |
| `GET` | `/api/doctors` | Doctor availability cards & workload metrics |
| `POST` | `/api/doctors/{id}/toggle_break` | Toggle doctor between Available and On Break |
| `POST` | `/api/doctors/{id}/finish_consultation` | Discharge patient & free up doctor bay |
| `POST` | `/api/patients/triage` | Preview AI Triage & NEWS2 assessment |
| `POST` | `/api/patients` | Register new patient & add to dynamic queue |
| `GET` | `/api/simulation` | Simulation config & status |
| `POST` | `/api/simulation/config` | Update arrival rate slider & doctor count |
| `POST` | `/api/simulation/start` | Start/resume simulation loop |
| `POST` | `/api/simulation/pause` | Pause simulation loop |
| `POST` | `/api/simulation/reset` | Reset hospital state to seed data |
| `POST` | `/api/simulation/surge` | Trigger Mass Casualty surge injection |
| `WS` | `/ws` | Bidirectional real-time live event stream |

## Disease reference and triage scope

`backend/app/data/disease_reference.json` is a local searchable reference built from the two supplied CSV files. It contains 786 distinct disease labels and 343 normalized symptom terms. The 25,000-row `Healthcare.csv` contributes observed disease/symptom co-occurrences; `disease_symptom_list.csv` contributes its disease/symptom catalogue. These data are descriptive, may contain noise or mislabeled associations, and do not establish causation or diagnostic probabilities. The source CSV files are not required at runtime.

Search the bundled catalog with `GET /api/diseases?search=fever&limit=50&offset=0&sort=common` (`sort=name` is also available). Patient triage returns symptom-overlap candidates and matched terms, several specialty options, and current roster members for those specialties. Multiple matched symptoms for a flagged high-risk condition can raise the suggested level for clinician review; a possible match never lowers acuity.

The triage logic is a demonstration decision-support ruleset, not a clinically validated ESI implementation and not an autonomous diagnostic tool. ESI also uses high-risk assessment and anticipated resource needs, which are not fully captured by this prototype. The workflow labels pediatric and maternal pathways, adds a few provisional escalation flags (including infant fever, parent/carer concern, maternal danger symptoms, and severe-range BP), and does not calculate adult NEWS2 for those groups. It does not implement a validated pediatric ED PEWS or local maternal MEWS/MEOWS chart. Pediatric and maternal tools vary by setting; local protocols and clinician review are required. Staff must verify observations and patient-specific context. Rule outputs are not calibrated probabilities. For suspected life-threatening emergencies, activate local emergency services immediately.

The NEWS2 component follows the Royal College of Physicians' [NEWS2 charts and response guidance](https://www.rcp.ac.uk/resources/national-early-warning-score-news-2/). ESI background and its five-level resource/acuity framework are described by [AHRQ](https://www.ahrq.gov/patient-safety/settings/hospital/resource/about.html) and its [ESI v4 algorithm](https://www.ahrq.gov/sites/default/files/publications2/files/esitriagealgorithm-v4_2.pdf).

## Accounts, roles, patient records, and privacy

The default interface is the authenticated React application. Build the frontend once and start the backend:

```bash
cd frontend
npm install
npm run build
cd ../backend
python run.py
```

Open `http://127.0.0.1:8000`. On a local development install with no owner account, choose **Platform Owner Setup** on the sign-in screen. On production installs, the operator creates the first platform owner with `python scripts/create_admin.py` before exposing the service. A prospective hospital administrator can choose **Register → Hospital Administrator**, enter their account and hospital details, and submit an application. The platform owner reviews pending applications in the **Hospital administrator applications** section; approving creates the hospital and activates that admin account, while rejecting grants no access. No application decision email is sent, so owners must notify applicants through their organization's verified process. This prototype does not independently verify the applicant's identity or hospital credentials, so the owner must verify them before approval. Existing hospitals can still receive administrator invitations from the platform owner.

### Multi-hospital access and roles

- **Platform owner** manages hospital tenants, suspends or reactivates access, reviews platform audit metadata, and may grant themselves temporary, read-only clinical support access. Support grants expire within 30 minutes and record grant, revocation, and record reads in the audit log.
- **Hospital administrator** manages staff memberships, queue operations, hospital settings, demo payments, and encrypted extension configuration only within their hospital. They can invite doctors, nurses, reception, laboratory, and pharmacy staff; staff memberships require hospital approval.
- Prospective hospital administrators may submit a public application, but receive no account or hospital access until a platform owner approves it. Approval creates the tenant and administrator membership together; rejection discards the pending password hash.
- **Clinical and operational staff** receive role-specific API access within the selected hospital. Patients can join additional hospitals, but each hospital's encounters, orders, observations, and clinical history remain tenant-scoped. A patient must explicitly link their account to another hospital.
- Existing accounts can accept a hospital invitation after signing in with the invited email. New invitees use **Accept Hospital Invitation** and the one-time token. Tokens expire after seven days; this prototype does not send invitation email, so an administrator must deliver the token through a secure channel.
- Hospital administrators can save extension key/value configuration. Configuration is encrypted at rest; this is a settings foundation, not a plugin-code execution or marketplace system.
- The legacy in-memory simulator is restricted to the platform-owner workspace because it is not hospital-scoped. It must not be used as live hospital telemetry.

The local-development one-time bootstrap creates a platform owner, not a hospital administrator. On existing installations, the tenant migration places legacy clinic records and legacy administrator memberships in a default hospital; verify that mapping before using migrated data.

If the local demo already has an active administrator but its password is forgotten, run `python scripts/recover_admin.py` from the `backend` folder. This local operator utility lists active admin accounts, requires the operator to confirm the selected email, asks for a new password without echoing it, invalidates that account's existing sessions, and records an audit event. It is disabled when `APP_ENV=production`; production credential recovery must follow the organization's identity and access recovery process.

### Queue and staff setup troubleshooting

If there are no active doctors, patients can still submit symptoms, but visits remain unassigned and the app correctly shows that no wait estimate is available. Create the platform owner, create the hospital, invite its first hospital administrator, and approve at least one doctor; then use **Administration queue → Change doctor → Reassign** for existing unassigned visits. New visits can select approved doctors directly. Payment records remain unavailable until a hospital administrator sets a demonstration amount and currency; that setting is separate from joining the queue.

The local SQLite store lives under `backend/data/clinic.sqlite3`. Passwords use Argon2id hashes. Account email addresses, patient demographics, medical history, encounter details, notes, vitals, and order details are encrypted with Fernet before they enter SQLite. A local development key is generated in `backend/data/clinic.key`; both key and database are excluded by `.gitignore`. Staff need verified access through the administrator, but this prototype does not verify medical licences or credentials.

Role boundaries are enforced in the API and scoped to the selected hospital: doctors can access assigned/requested cases, write records, place test/medication/advice orders before marking a patient attended, record observations, and mark attendance; medication orders require a medicine, dose, route, frequency, and duration. Doctors can bundle up to 20 tests or medication items into one submission; each item remains separately trackable by the relevant lab or pharmacy. Nurses can access assigned clinical workflows; lab/pharmacy accounts can search pending work by patient ID or record number and see only the order details needed for their own order type; reception can view queue/payment status; hospital administrators can approve staff, change assignments and priority, set demo fees, manage extensions, and view hospital audit events; platform owners manage tenants and audited support grants; patients can submit symptoms, choose a suggested or alternate active doctor, view their queues and wait estimates, view/export their own hospital records, and download or print bundled prescriptions and test orders. The dashboard includes an animated, pointer-responsive 3D care visualization. The audit stream records actor, role, action, target ID, outcome, and time without clinical note text.

Patient payments are **simulation only** (`demo_unpaid`); there is no payment processor and no money is collected. The amount and currency must be configured by an administrator. A future live integration should use a hosted payment provider and never store card numbers or security codes in this application.

## Limits before real-world use

**Do not enter real patient information or use the triage output to make care decisions.** This remains a local development prototype, not a production-ready medical record service.

- The deployment jurisdiction and payment provider have not been specified. Payments are simulated; the app does not collect money.
- Triage rules and pediatric/maternal warning pathways are provisional. No clinician has validated them against reviewed cases. They do not replace local emergency or specialty protocols.
- Local development encrypts records with a key stored beside the SQLite database. That setup is for a demo and is not adequate for production key management. Audit events are application-level records, not tamper-proof against database administrators.
- Consent withdrawal blocks new symptom intake, but does not delete existing records. Retention and deletion rules still need to be set by the organization.

Production startup requires `HEALTHCARE_ENCRYPTION_KEY` from a separate key manager, `APP_ENV=production`, `COOKIE_SECURE=true`, and an explicit, narrow `ALLOWED_ORIGINS` list; the synthetic simulator is disabled in production. Before entering real patient data, an organization must also configure HTTPS, protected backups and recovery, identity and clinical credential verification, least-privilege role review, security testing, retention and breach-response policies, and jurisdiction-specific clinical, privacy, legal, and payment approval.

## Clinical validation and monitoring workflow

Doctors can submit de-identified cases, independently review another clinician's cases without first seeing the rule output, and administrators can view exact agreement for cases with a two-reviewer majority. The report is labeled development-only. No clinician has reviewed or approved this project's rules merely because this workbench exists; no accuracy, sensitivity, safety, or regulatory claim can be made from an empty or convenience sample. Use a prespecified representative dataset, independent adjudication, subgroup analysis, safety/error review, and formal clinical governance before deployment.

Each new vital observation is stored as a historical observation. Adult NEWS2 threshold/rise triggers create an open alert; pediatric and maternal observations route to a local clinician review warning instead of an adult score. A nurse or doctor must acknowledge alerts and follow local escalation pathways. This prototype does not run a background polling service, guarantee alert delivery, or prescribe repeat-measurement intervals.

The pediatric and maternal pathway design is intentionally provisional: [RCPCH describes the England PEWS chart as an inpatient tool and says it is not an ED triage system](https://www.rcpch.ac.uk/resources/UK-paediatric-early-warning-systems); [NHS England calls for the local/national maternity early-warning tool for pregnant or recently pregnant patients](https://www.england.nhs.uk/long-read/the-maternal-care-bundle/). [RCOG notes variation between MEOWS charts](https://www.rcog.org.uk/guidance/browse-all-guidance/green-top-guidelines/identification-and-management-of-maternal-sepsis-during-and-following-pregnancy-green-top-guideline-no-64/). Do not replace a local chart with the provisional rules here.

## Recommended next improvements

- Have local clinicians validate the adult, pediatric, and maternal pathways against representative, independently adjudicated cases; report subgroup sensitivity, missed high-acuity cases, and review disagreements before considering clinical use.
- Add dependable alert delivery, escalation timers, and measured repeat-observation schedules tied to local protocols; the current alerts are stored in the app and need staff acknowledgement.
- Verify staff identities and clinical credentials, then connect doctor recommendations to the organization's licensed roster, specialty coverage, and real shift availability.
- Select and integrate a payment provider for the specified jurisdiction; keep the current payment records in demonstration mode until that integration and reconciliation workflow are reviewed.
- Add standards-based interoperability (such as FHIR), backups and tested recovery, retention/deletion automation, incident response, and an independent security review before any real-patient deployment.
