"""Build the bundled reference JSON from Healthcare.csv and disease_symptom_list.csv."""

import argparse
import collections
import csv
import hashlib
import json
import re
from pathlib import Path


def split_symptoms(value: str) -> list[str]:
    return [re.sub(r"\s+", " ", term).strip(" .;") for term in re.split(r"[,;|]+", value or "") if term.strip(" .;")]


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def build(cohort_path: Path, symptom_path: Path, output_path: Path) -> None:
    records = {}
    with symptom_path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            disease = re.sub(r"\s+", " ", row.get("disease", "")).strip()
            if not disease:
                continue
            item = records.setdefault(disease.casefold(), {
                "disease": disease, "symptoms": set(), "patient_count": 0,
                "observed_symptoms": collections.Counter(), "sources": set(),
            })
            item["symptoms"].update(split_symptoms(row.get("symptoms", "")))
            item["sources"].add(symptom_path.name)

    cohort_rows = 0
    with cohort_path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            disease = re.sub(r"\s+", " ", row.get("Disease", "")).strip()
            if not disease:
                continue
            cohort_rows += 1
            item = records.setdefault(disease.casefold(), {
                "disease": disease, "symptoms": set(), "patient_count": 0,
                "observed_symptoms": collections.Counter(), "sources": set(),
            })
            item["patient_count"] += 1
            for symptom in split_symptoms(row.get("Symptoms", "")):
                item["symptoms"].add(symptom)
                item["observed_symptoms"][symptom.casefold()] += 1
            item["sources"].add(cohort_path.name)

    diseases = []
    for item in sorted(records.values(), key=lambda value: value["disease"].casefold()):
        observed = sorted(item["observed_symptoms"].items(), key=lambda pair: (-pair[1], pair[0]))
        diseases.append({
            "disease": item["disease"],
            "symptoms": sorted(item["symptoms"], key=str.casefold),
            "observed_patient_count": item["patient_count"],
            "observed_symptoms": [{"symptom": term, "count": count} for term, count in observed[:50]],
            "sources": sorted(item["sources"]),
        })
    unique_symptoms = {term.casefold() for row in diseases for term in row["symptoms"]}
    with symptom_path.open(encoding="utf-8-sig", newline="") as source:
        symptom_rows = sum(1 for _ in csv.DictReader(source))
    payload = {
        "schema_version": 1,
        "description": "Reference data from supplied CSVs. Co-occurrence is descriptive and not diagnostic or causal evidence.",
        "sources": [
            {"file": cohort_path.name, "sha256": digest(cohort_path), "rows": cohort_rows},
            {"file": symptom_path.name, "sha256": digest(symptom_path), "rows": symptom_rows},
        ],
        "disease_count": len(diseases),
        "symptom_count": len(unique_symptoms),
        "diseases": diseases,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(diseases)} diseases and {len(unique_symptoms)} symptom terms to {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("healthcare_csv", type=Path)
    parser.add_argument("disease_symptom_csv", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "app" / "data" / "disease_reference.json")
    args = parser.parse_args()
    build(args.healthcare_csv, args.disease_symptom_csv, args.output)
