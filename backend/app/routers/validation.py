from __future__ import annotations

from collections import Counter
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.models.patient import RiskFactors, VitalSigns, PatientRegistrationRequest
from app.routers.auth import require_roles
from app.services.secure_store import audit, connect, decrypt_json, encrypt_json, utc_now
from app.services.triage_ai import AITriageEngine

router = APIRouter(prefix="/api/validation", tags=["Clinical Rule Review"])


class CaseCreate(BaseModel):
    case_label: str = Field(min_length=3, max_length=80)
    age: int = Field(ge=0, le=125)
    age_months: int | None = Field(default=None, ge=0, le=11)
    gender: str = Field(default="Other", max_length=40)
    scenario: str = Field(min_length=10, max_length=5000)
    symptoms: list[str] = Field(min_length=1, max_length=30)
    vitals: VitalSigns
    risk_factors: RiskFactors = Field(default_factory=RiskFactors)
    clinician_expected_esi: int = Field(ge=1, le=5)
    rationale: str = Field(min_length=10, max_length=3000)
    deidentified: bool


class CaseReview(BaseModel):
    expected_esi: int = Field(ge=1, le=5)
    rationale: str = Field(min_length=10, max_length=3000)


def _triage(case: dict):
    return AITriageEngine.assess_patient(PatientRegistrationRequest(
        name="De-identified validation case", age=case["age"], age_months=case.get("age_months"), gender=case.get("gender", "Other"),
        chief_complaint=case["scenario"], symptoms=case["symptoms"],
        vitals=VitalSigns(**case["vitals"]), risk_factors=RiskFactors(**case.get("risk_factors", {})),
    ))


@router.post("/cases", status_code=201)
def create_case(payload: CaseCreate, user: dict = Depends(require_roles("doctor"))):
    if not payload.deidentified:
        raise HTTPException(status_code=422, detail="Only de-identified cases may enter this local review workbench")
    case_id = str(uuid4())
    now = utc_now().isoformat()
    case = payload.model_dump(exclude={"deidentified"})
    with connect() as db:
        db.execute("INSERT INTO validation_cases(id,created_by,case_cipher,created_at) VALUES(?,?,?,?)",
                   (case_id, user["id"], encrypt_json(case), now))
        db.execute("UPDATE validation_cases SET hospital_id=? WHERE id=?", (user["hospital_id"], case_id))
        audit(db, user["id"], user["role"], "validation.case.create", "validation_case", case_id,
              hospital_id=user["hospital_id"])
    return {"id": case_id, "status": "open", "message": "Review case stored. It is not evidence of clinical validation until independently reviewed."}


@router.get("/cases")
def list_cases(user: dict = Depends(require_roles("doctor", "admin"))):
    with connect() as db:
        rows = db.execute(
            """SELECT * FROM validation_cases WHERE hospital_id=? AND status='open'
               ORDER BY created_at DESC LIMIT 200""",
            (user["hospital_id"],),
        ).fetchall()
        results = []
        for row in rows:
            case = decrypt_json(row["case_cipher"])
            prior = db.execute(
                "SELECT 1 FROM validation_reviews WHERE case_id=? AND reviewer_id=? AND hospital_id=?",
                (row["id"], user["id"], user["hospital_id"]),
            ).fetchone()
            if prior or row["created_by"] == user["id"]:
                continue
            # The rule output is withheld so clinicians can make an independent initial assessment.
            results.append({"id": row["id"], "created_at": row["created_at"],
                            "case": {key: case[key] for key in ("case_label", "age", "gender", "scenario", "symptoms", "vitals", "risk_factors")}})
        return {"status": "development review only", "cases": results}


@router.post("/cases/{case_id}/review", status_code=201)
def review_case(case_id: str, payload: CaseReview, user: dict = Depends(require_roles("doctor"))):
    now = utc_now().isoformat()
    with connect() as db:
        case_row = db.execute(
            "SELECT * FROM validation_cases WHERE id=? AND hospital_id=? AND status='open'",
            (case_id, user["hospital_id"]),
        ).fetchone()
        if not case_row:
            raise HTTPException(status_code=404, detail="Review case not found")
        if case_row["created_by"] == user["id"]:
            raise HTTPException(status_code=403, detail="Case authors cannot review their own case")
        exists = db.execute(
            "SELECT 1 FROM validation_reviews WHERE case_id=? AND reviewer_id=? AND hospital_id=?",
            (case_id, user["id"], user["hospital_id"]),
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="You have already reviewed this case")
        review_id = str(uuid4())
        db.execute("INSERT INTO validation_reviews(id,case_id,reviewer_id,expected_esi,agrees,comment_cipher,created_at) VALUES(?,?,?,?,?,?,?)",
                   (review_id, case_id, user["id"], payload.expected_esi, 0, encrypt_json({"rationale": payload.rationale}), now))
        db.execute("UPDATE validation_reviews SET hospital_id=? WHERE id=?", (user["hospital_id"], review_id))
        audit(db, user["id"], user["role"], "validation.case.review", "validation_case", case_id,
              hospital_id=user["hospital_id"])
        return {"review_id": review_id, "status": "recorded"}


@router.get("/report")
def validation_report(user: dict = Depends(require_roles("admin"))):
    with connect() as db:
        cases = db.execute("SELECT * FROM validation_cases WHERE hospital_id=? ORDER BY created_at", (user["hospital_id"],)).fetchall()
        adjudicated = []
        pending = 0
        for row in cases:
            case = decrypt_json(row["case_cipher"])
            reviews = db.execute(
                "SELECT expected_esi FROM validation_reviews WHERE case_id=? AND hospital_id=?",
                (row["id"], user["hospital_id"]),
            ).fetchall()
            ratings = [review["expected_esi"] for review in reviews]
            if len(ratings) < 2:
                pending += 1
                continue
            majority, count = Counter(ratings).most_common(1)[0]
            if count < 2:
                pending += 1
                continue
            prediction = _triage(case).esi_level
            adjudicated.append({"case_id": row["id"], "human_consensus_esi": majority,
                                "rule_suggested_esi": prediction, "agrees": majority == prediction,
                                "reviewer_count": len(ratings)})
        denominator = len(adjudicated)
        agreement = sum(1 for row in adjudicated if row["agrees"])
        audit(db, user["id"], user["role"], "validation.report.read", "validation_report",
              hospital_id=user["hospital_id"])
        return {
            "status": "development review only; not clinical validation",
            "total_cases": len(cases), "independently_adjudicated_cases": denominator,
            "pending_or_no_majority": pending,
            "exact_agreement_count": agreement,
            "exact_agreement_percent": round(agreement * 100 / denominator, 1) if denominator else None,
            "case_results": adjudicated,
            "warning": "Convenience/development cases and local reviewer consensus do not establish clinical validity, safety, or regulatory compliance. Use a prespecified, representative, independently adjudicated dataset and formal clinical governance.",
        }

