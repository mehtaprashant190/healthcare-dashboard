"""CSV-derived symptom reference catalog and conservative match helper."""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Any

CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "disease_reference.json"


def normalize(value: str) -> str:
    value = value.casefold().replace("&", " and ")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    aliases = {
        "sob": "shortness of breath",
        "dyspnea": "shortness of breath",
        "breathlessness": "shortness of breath",
        "difficulty breathing": "shortness of breath",
        "breathing difficulty": "shortness of breath",
        "high temperature": "fever",
        "pyrexia": "fever",
        "stomach ache": "abdominal pain",
        "stomach pain": "abdominal pain",
        "tummy pain": "abdominal pain",
        "loose stools": "diarrhea",
        "diarrhoea": "diarrhea",
        "throwing up": "vomiting",
        "emesis": "vomiting",
        "head pain": "headache",
        "rash": "skin rash",
    }
    return aliases.get(value, value)


@lru_cache(maxsize=1)
def _catalog() -> dict[str, Any]:
    with CATALOG_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def catalog_summary() -> dict[str, int]:
    data = _catalog()
    return {"disease_count": data["disease_count"], "symptom_count": data["symptom_count"]}


def search_catalog(query: str = "", limit: int = 50, offset: int = 0, sort: str = "common") -> list[dict[str, Any]]:
    terms = [normalize(term) for term in re.split(r"[,;|]+", query) if normalize(term)]
    results = []
    for row in _catalog()["diseases"]:
        disease = row["disease"]
        symptoms = row["symptoms"]
        if not terms or any(
            term in normalize(disease) or any(term in normalize(symptom) for symptom in symptoms)
            for term in terms
        ):
            results.append({"disease": disease, "symptoms": symptoms, "observed_patient_count": row["observed_patient_count"]})
    if sort == "common":
        results.sort(key=lambda row: (-row["observed_patient_count"], row["disease"].casefold()))
    else:
        results.sort(key=lambda row: row["disease"].casefold())
    return results[max(0, offset): max(0, offset) + max(1, min(limit, 5000))]


def search_count(query: str = "") -> int:
    return len(search_catalog(query, limit=5000, offset=0)) if query else _catalog()["disease_count"]


def suggest_conditions(values: list[str], limit: int = 5) -> tuple[list[dict[str, Any]], list[str]]:
    patient_terms = sorted({normalize(value) for value in values if value and normalize(value)})
    if not patient_terms:
        return [], []

    ranked = []
    for row in _catalog()["diseases"]:
        symptom_map = {normalize(s): s for s in row["symptoms"]}
        matched = set()
        for term in patient_terms:
            for normalized, original in symptom_map.items():
                if term == normalized or (len(term) >= 7 and (term in normalized or normalized in term)):
                    matched.add(original)
                    break
        if matched:
            # Transparent, symptom overlap only. This is not a calibrated probability.
            coverage = len(matched) / max(1, len(patient_terms))
            evidence = sorted(matched, key=str.casefold)
            ranked.append((len(matched), coverage, row["disease"].casefold(), {
                "disease": row["disease"],
                "matched_symptoms": evidence,
                "dataset_symptoms": row["symptoms"],
                "observed_patient_count": row["observed_patient_count"],
            }))
    ranked.sort(key=lambda item: (-item[0], -item[1], item[2]))
    return [item[3] for item in ranked[: max(1, min(limit, 10))]], patient_terms

