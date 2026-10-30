from typing import List
import re

from app.models.patient import (
    VitalSigns,
    TriageAssessment,
    UrgencyLevel,
    PatientRegistrationRequest,
)
from app.services.disease_catalog import suggest_conditions


class AITriageEngine:
    """Rule-based educational decision support; final triage is a clinician's job."""

    CRITICAL_KEYWORDS = {
        "cardiac arrest", "not breathing", "unresponsive", "severe respiratory distress",
        "anaphylaxis", "massive hemorrhage", "gunshot wound", "stab wound", "cyanosis",
        "stridor", "major trauma", "pulseless", "apnea", "resuscitation",
    }
    EMERGENT_KEYWORDS = {
        "chest pain", "chest pressure", "angina", "shortness of breath", "dyspnea",
        "stroke", "slurred speech", "facial droop", "hemiparesis", "severe head injury",
        "altered mental status", "confusion", "severe burn", "poisoning", "overdose",
        "dka", "sepsis", "uncontrolled bleeding", "high fever with stiff neck",
    }
    URGENT_KEYWORDS = {
        "abdominal pain", "kidney stone", "fracture", "moderate laceration", "asthma",
        "high fever", "dehydration", "persistent vomiting", "migraine", "deep cut",
        "dislocation", "electrolyte imbalance",
    }
    LESS_URGENT_KEYWORDS = {
        "minor laceration", "mild sprain", "urinary tract infection", "uti", "earache",
        "sore throat", "mild burn", "contusion", "swollen ankle",
    }
    HIGH_RISK_CONDITION_LABELS = (
        "stroke", "heart attack", "myocardial infarction", "heart disease", "sepsis", "meningitis", "pneumonia",
        "pulmonary embolism", "anaphylaxis", "poisoning", "diabetic ketoacidosis",
        "respiratory failure", "ectopic pregnancy",
    )

    @staticmethod
    def _has_signal(text: str, phrase: str) -> bool:
        """Match a signal while ignoring simple explicit negation immediately before it."""
        pattern = re.compile(r"\b" + re.escape(phrase) + r"\b", re.IGNORECASE)
        for match in pattern.finditer(text):
            prefix = text[max(0, match.start() - 45):match.start()]
            if re.search(r"\b(?:no|denies|deny|without|negative for|rule out)\s+(?:\w+\s+){0,2}$", prefix, re.IGNORECASE):
                continue
            return True
        return False

    @classmethod
    def calculate_news2(cls, vitals: VitalSigns) -> int:
        """NEWS2 Scale 1 score from supplied observations, including supplemental O2."""
        score = 0
        rr = vitals.respiratory_rate
        score += 3 if rr <= 8 or rr >= 25 else 2 if rr >= 21 else 1 if rr <= 11 else 0
        spo2 = vitals.oxygen_saturation
        score += 3 if spo2 <= 91 else 2 if spo2 <= 93 else 1 if spo2 <= 95 else 0
        sbp = vitals.blood_pressure_sys
        score += 3 if sbp <= 90 or sbp >= 220 else 2 if sbp <= 100 else 1 if sbp <= 110 else 0
        hr = vitals.heart_rate
        score += 3 if hr <= 40 or hr >= 131 else 2 if hr >= 111 else 1 if hr <= 50 or hr >= 91 else 0
        consciousness = vitals.consciousness_level.strip().casefold()
        if consciousness != "alert":
            score += 3
        temp = vitals.temperature_c
        score += 3 if temp <= 35 else 2 if temp >= 39.1 else 1 if temp <= 36 or temp >= 38.1 else 0
        if vitals.supplemental_oxygen:
            score += 2
        return score

    @staticmethod
    def _specialties(text: str, age: int) -> List[str]:
        options = []
        groups = [
            ({"chest", "angina", "palpitation", "heart", "cardiac"}, ["Emergency Cardiology", "Emergency Medicine"]),
            ({"breath", "dyspnea", "wheez", "cough", "asthma", "lung"}, ["Acute Pulmonology", "Emergency Medicine"]),
            ({"stroke", "facial", "slurred", "seizure", "weakness", "headache", "confusion"}, ["Emergency Neurology", "Emergency Medicine"]),
            ({"fracture", "trauma", "bleeding", "injury", "wound", "burn"}, ["Trauma & Resuscitation", "Orthopedics", "Emergency Medicine"]),
            ({"abdominal", "vomit", "diarr", "nausea", "stomach", "bowel"}, ["Acute Medicine", "Gastroenterology", "Emergency Medicine"]),
            ({"fever", "infection", "rash", "sore throat"}, ["Acute Medicine", "Infectious Disease", "Emergency Medicine"]),
            ({"pregnan", "maternity", "vaginal bleeding", "fetal movement", "baby moving"}, ["Obstetrics & Gynecology", "Emergency Medicine"]),
        ]
        for words, specialties in groups:
            if any(AITriageEngine._has_signal(text, word) for word in words):
                options.extend(specialties)
        if age < 18:
            options.insert(0, "Pediatric Emergency")
        options.append("Emergency Medicine")
        return list(dict.fromkeys(options))[:4]

    @classmethod
    def assess_patient(cls, patient_req: PatientRegistrationRequest) -> TriageAssessment:
        vitals = patient_req.vitals
        risks = patient_req.risk_factors
        text_corpus = f"{patient_req.chief_complaint} {' '.join(patient_req.symptoms)}".casefold()
        terms = [patient_req.chief_complaint, *patient_req.symptoms]
        possible_conditions, matched_input_terms = suggest_conditions(terms, 10)
        high_risk_possible_match = any(
            len(condition["matched_symptoms"]) >= 2
            and any(label in condition["disease"].casefold() for label in cls.HIGH_RISK_CONDITION_LABELS)
            for condition in possible_conditions
        )
        maternal_pathway = risks.pregnancy or risks.recent_postpartum
        pediatric_pathway = patient_req.age < 16 and not maternal_pathway
        pathway = "maternal" if maternal_pathway else "pediatric" if pediatric_pathway else "adult"
        news2_applicable = patient_req.age >= 16 and not maternal_pathway
        news2 = cls.calculate_news2(vitals) if news2_applicable else 0
        reasoning: List[str] = ["Triage level combines symptoms and physiological observations; a clinician must verify it."]
        interventions: List[str] = []

        critical = any(cls._has_signal(text_corpus, word) for word in cls.CRITICAL_KEYWORDS)
        emergent = any(cls._has_signal(text_corpus, word) for word in cls.EMERGENT_KEYWORDS)
        urgent = any(cls._has_signal(text_corpus, word) for word in cls.URGENT_KEYWORDS)
        less_urgent = any(cls._has_signal(text_corpus, word) for word in cls.LESS_URGENT_KEYWORDS)
        maternal_warning = maternal_pathway and (
            any(cls._has_signal(text_corpus, word) for word in (
                "vaginal bleeding", "reduced fetal movement", "decreased fetal movement", "severe headache",
                "vision changes", "blurred vision", "flashing lights", "seizure", "upper abdominal pain",
            )) or vitals.blood_pressure_sys >= 160 or vitals.blood_pressure_dia >= 110
        )
        pediatric_warning = pediatric_pathway and (
            patient_req.patient_or_carer_concern
            or (patient_req.age == 0 and patient_req.age_months is not None and patient_req.age_months < 3 and vitals.temperature_c >= 38.0)
            or (patient_req.age == 0 and patient_req.age_months is not None and 3 <= patient_req.age_months < 6 and vitals.temperature_c >= 39.0)
            or (3 <= patient_req.age < 7 and vitals.temperature_c >= 39.0)
        )
        abnormal_consciousness = vitals.consciousness_level.strip().casefold() != "alert"
        life_threatening_vitals = vitals.oxygen_saturation < 88 or (
            news2_applicable and (vitals.heart_rate > 150 or vitals.blood_pressure_sys < 80 or vitals.respiratory_rate <= 8)
        )
        single_parameter_alert = news2_applicable and (
            vitals.respiratory_rate <= 8 or vitals.respiratory_rate >= 25
            or vitals.oxygen_saturation <= 91 or vitals.blood_pressure_sys <= 90
            or vitals.blood_pressure_sys >= 220 or vitals.heart_rate <= 40
            or vitals.heart_rate >= 131 or vitals.temperature_c <= 35
            or vitals.temperature_c >= 39.1 or abnormal_consciousness
        )

        # Acuity is determined from immediate danger and vitals; disease matches do not lower urgency.
        if critical or life_threatening_vitals or vitals.consciousness_level.strip().casefold() in {"pain", "unresponsive"}:
            esi, urgency, color = 1, UrgencyLevel.RESUSCITATION, "#EF4444"
            base_score, duration, specialty = 100.0, 45, "Trauma & Resuscitation"
            reasoning.append("Immediate emergency clinician assessment is indicated by a life-threatening sign.")
            interventions.append("Activate local emergency response and reassess airway, breathing, circulation, and vital signs.")
        elif maternal_warning or pediatric_warning:
            esi, urgency, color = 2, UrgencyLevel.EMERGENT, "#F97316"
            base_score, duration = 88.0, 30
            specialties = cls._specialties(text_corpus, patient_req.age)
            specialty = "Obstetrics & Gynecology" if maternal_warning else "Pediatric Emergency"
            reasoning.append("A maternal or pediatric pathway trigger requires prompt clinician review and local specialty escalation.")
            if maternal_warning:
                interventions.append("Contact the local obstetric/maternity service and use its approved early-warning chart.")
            else:
                interventions.append("Use the local pediatric assessment/escalation pathway; involve the parent or carer in reassessment.")
        elif emergent or news2 >= 5 or single_parameter_alert or vitals.pain_level >= 8 or (risks.cardiac_history and cls._has_signal(text_corpus, "chest")) or high_risk_possible_match:
            esi, urgency, color = 2, UrgencyLevel.EMERGENT, "#F97316"
            base_score, duration = max(82.0, min(98.0, 82.0 + news2 * 1.5 + vitals.pain_level * 0.4)), 30
            specialties = cls._specialties(text_corpus, patient_req.age)
            specialty = specialties[0] if specialties else "Emergency Medicine"
            if news2_applicable:
                reasoning.append(f"High-risk symptoms or abnormal physiology; NEWS2 total is {news2}.")
            else:
                reasoning.append("High-risk symptoms or abnormal physiology require prompt clinician assessment.")
            if high_risk_possible_match:
                reasoning.append("A possible higher-risk condition matched multiple supplied symptoms; this should be checked by a clinician and is not a diagnosis.")
            if vitals.supplemental_oxygen:
                reasoning.append("Supplemental oxygen is recorded and contributes to NEWS2.")
            interventions.append("Prompt clinician review and repeat observations; escalate immediately if the patient worsens.")
        elif urgent or news2 >= 2 or vitals.pain_level >= 5 or patient_req.age > 70 or risks.diabetes or maternal_pathway or pediatric_pathway:
            esi, urgency, color = 3, UrgencyLevel.URGENT, "#EAB308"
            base_score, duration, specialty = max(55.0, min(79.0, 55.0 + news2 * 2.0 + vitals.pain_level * 0.8)), 20, "Emergency Medicine"
            if news2_applicable:
                reasoning.append(f"Urgent assessment is suggested; NEWS2 total is {news2}.")
            else:
                reasoning.append("Urgent assessment is suggested; use the age-specific or maternal observation pathway.")
        elif less_urgent or vitals.pain_level >= 3:
            esi, urgency, color = 4, UrgencyLevel.LESS_URGENT, "#3B82F6"
            base_score, duration, specialty = 35.0 + min(15.0, vitals.pain_level), 15, "Fast Track / Minor Care"
            reasoning.append("No rule-based high-acuity trigger was detected; clinician review is still required.")
        else:
            esi, urgency, color = 5, UrgencyLevel.NON_URGENT, "#10B981"
            base_score, duration, specialty = 20.0, 10, "Emergency Medicine"
            reasoning.append("No rule-based high-acuity trigger was detected; clinician review is still required.")

        if news2 >= 7:
            reasoning.append("NEWS2 is 7 or higher: the RCP response chart treats this as an emergency clinical response trigger.")
        elif news2 >= 5:
            reasoning.append("NEWS2 is 5 or higher: urgent clinical assessment and escalation are indicated by the NEWS2 response chart.")
        if risks.immunocompromised:
            reasoning.append("Immunocompromised status may increase risk and needs clinician consideration.")
        if maternal_pathway:
            reasoning.append("Maternal early-warning scores vary by service; NEWS2 is not used for pregnancy/recent postpartum in this tool. Follow the local maternity pathway.")
        if patient_req.age < 16:
            reasoning.append("NEWS2 and adult vital-sign thresholds are not applied under 16. A local pediatric ED pathway is required; this prototype does not claim to implement PEWS.")
        if pediatric_pathway and patient_req.patient_or_carer_concern:
            reasoning.append("Parent/carer concern is recorded as a pediatric escalation trigger.")
        if pediatric_pathway and patient_req.age == 0 and patient_req.age_months is not None and patient_req.age_months < 3 and vitals.temperature_c >= 38.0:
            reasoning.append("Fever at 38°C or above in a baby under 3 months is flagged for urgent clinician assessment.")
        if pediatric_pathway and patient_req.age == 0 and patient_req.age_months is not None and 3 <= patient_req.age_months < 6 and vitals.temperature_c >= 39.0:
            reasoning.append("Fever at 39°C or above in an infant aged 3 to 5 months is flagged for urgent clinician assessment.")
        if maternal_pathway and (vitals.blood_pressure_sys >= 160 or vitals.blood_pressure_dia >= 110):
            reasoning.append("Severe-range blood pressure is flagged for urgent maternity review; confirm and manage under the local protocol.")

        specialties = cls._specialties(text_corpus, patient_req.age)
        if maternal_pathway:
            maternal_specialty = "Obstetrics & Gynecology"
            if esi != 1:
                specialty = maternal_specialty
            if maternal_specialty not in specialties:
                specialties.append(maternal_specialty) if esi == 1 else specialties.insert(0, maternal_specialty)
        if esi == 3 and specialties:
            specialty = specialties[0]
        if specialty not in specialties:
            specialties.insert(0, specialty)
        if len(specialties) < 2:
            specialties.append("Emergency Medicine")
        if possible_conditions:
            reasoning.append("Condition matches are based on symptom overlap in supplied datasets and are not diagnostic probabilities.")

        return TriageAssessment(
            esi_level=esi,
            urgency_category=urgency,
            urgency_color=color,
            priority_score=round(min(100.0, base_score), 1),
            news2_score=news2,
            news2_applicable=news2_applicable,
            triage_pathway=pathway,
            pathway_review_required=pediatric_pathway or maternal_pathway,
            ai_confidence=0.0,
            ai_reasoning=reasoning,
            recommended_specialty=specialty,
            recommended_specialties=list(dict.fromkeys(specialties))[:4],
            estimated_treatment_duration_min=duration,
            recommended_interventions=interventions,
            possible_conditions=possible_conditions,
            matched_symptoms=matched_input_terms,
            decision_support_disclaimer="Possible matches only; not a diagnosis or a substitute for clinician assessment. Dataset co-occurrence is not causal evidence.",
        )

    @classmethod
    def calculate_dynamic_priority(cls, base_priority: float, esi_level: int, elapsed_wait_minutes: float, manual_override: float = None) -> float:
        if manual_override is not None:
            return round(manual_override, 1)
        aging_weights = {1: 0.8, 2: 0.6, 3: 0.35, 4: 0.20, 5: 0.10}
        return round(base_priority + elapsed_wait_minutes * aging_weights.get(esi_level, 0.25), 1)
