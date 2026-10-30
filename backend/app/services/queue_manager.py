from typing import List, Optional, Dict
from datetime import datetime
import uuid

from app.models.patient import (
    Patient,
    PatientRegistrationRequest,
    PatientStatus,
    UrgencyLevel,
)
from app.services.triage_ai import AITriageEngine


class QueueManager:
    """
    Manages the dynamic priority patient queue, patient indexing,
    sorting, dynamic priority recalculation, and queue telemetry.
    """

    def __init__(self):
        # In-memory storage keyed by patient ID
        self._patients: Dict[str, Patient] = {}
        self._patient_counter = 1000

    def generate_patient_id(self) -> str:
        self._patient_counter += 1
        return f"PT-{self._patient_counter}"

    def register_patient(
        self,
        request: PatientRegistrationRequest,
        custom_id: Optional[str] = None,
        custom_arrival: Optional[datetime] = None,
    ) -> Patient:
        """
        Runs AI triage on registration request, initializes patient state,
        calculates dynamic priority and adds to the queue.
        """
        triage_assessment = AITriageEngine.assess_patient(request)
        patient_id = custom_id or self.generate_patient_id()
        arrival = custom_arrival or datetime.utcnow()

        initial_priority = AITriageEngine.calculate_dynamic_priority(
            base_priority=triage_assessment.priority_score,
            esi_level=triage_assessment.esi_level,
            elapsed_wait_minutes=0.0
        )

        patient = Patient(
            id=patient_id,
            name=request.name,
            age=request.age,
            gender=request.gender,
            chief_complaint=request.chief_complaint,
            symptoms=request.symptoms,
            vitals=request.vitals,
            risk_factors=request.risk_factors,
            triage=triage_assessment,
            arrival_time=arrival,
            elapsed_wait_time_minutes=0.0,
            predicted_wait_time_minutes=0.0,
            dynamic_priority=initial_priority,
            status=PatientStatus.WAITING,
            consultation_duration_minutes=float(triage_assessment.estimated_treatment_duration_min),
        )

        self._patients[patient_id] = patient
        self.recalculate_all_priorities_and_etas()
        return patient

    def get_patient(self, patient_id: str) -> Optional[Patient]:
        return self._patients.get(patient_id)

    def get_all_patients(self) -> List[Patient]:
        return list(self._patients.values())

    def get_waiting_queue(self) -> List[Patient]:
        """
        Returns all waiting patients sorted descending by dynamic priority score
        (highest priority first).
        """
        waiting = [p for p in self._patients.values() if p.status == PatientStatus.WAITING]
        # Sort primarily by dynamic priority (descending), secondarily by arrival time (ascending)
        waiting.sort(key=lambda p: (-p.dynamic_priority, p.arrival_time))
        return waiting

    def get_in_consultation_patients(self) -> List[Patient]:
        return [p for p in self._patients.values() if p.status == PatientStatus.IN_CONSULTATION]

    def remove_patient(self, patient_id: str) -> bool:
        if patient_id in self._patients:
            del self._patients[patient_id]
            self.recalculate_all_priorities_and_etas()
            return True
        return False

    def override_priority(
        self,
        patient_id: str,
        new_priority: float,
        reason: Optional[str] = None
    ) -> Optional[Patient]:
        patient = self._patients.get(patient_id)
        if not patient:
            return None
        patient.manual_priority_override = new_priority
        patient.manual_override_reason = reason or "Clinician manual override"
        patient.dynamic_priority = round(new_priority, 1)
        self.recalculate_all_priorities_and_etas()
        return patient

    def update_triage_status(
        self,
        patient_id: str,
        status: Optional[PatientStatus] = None,
        esi_level: Optional[int] = None,
        urgency_category: Optional[UrgencyLevel] = None,
        priority_score: Optional[float] = None,
        notes: Optional[str] = None,
        recommended_specialty: Optional[str] = None,
    ) -> Optional[Patient]:
        patient = self._patients.get(patient_id)
        if not patient:
            return None

        if status is not None:
            patient.status = status

        esi_mapping = {
            1: (UrgencyLevel.RESUSCITATION, "#EF4444"),
            2: (UrgencyLevel.EMERGENT, "#F97316"),
            3: (UrgencyLevel.URGENT, "#EAB308"),
            4: (UrgencyLevel.LESS_URGENT, "#3B82F6"),
            5: (UrgencyLevel.NON_URGENT, "#10B981"),
        }
        urgency_to_esi = {
            UrgencyLevel.RESUSCITATION: 1,
            UrgencyLevel.EMERGENT: 2,
            UrgencyLevel.URGENT: 3,
            UrgencyLevel.LESS_URGENT: 4,
            UrgencyLevel.NON_URGENT: 5,
        }

        if esi_level is not None:
            patient.triage.esi_level = esi_level
            if urgency_category is None and esi_level in esi_mapping:
                cat, col = esi_mapping[esi_level]
                patient.triage.urgency_category = cat
                patient.triage.urgency_color = col
        elif urgency_category is not None:
            patient.triage.urgency_category = urgency_category
            if urgency_category in urgency_to_esi:
                e_level = urgency_to_esi[urgency_category]
                patient.triage.esi_level = e_level
                patient.triage.urgency_color = esi_mapping[e_level][1]

        if urgency_category is not None and esi_level is not None:
            patient.triage.urgency_category = urgency_category
            patient.triage.esi_level = esi_level
            if esi_level in esi_mapping:
                patient.triage.urgency_color = esi_mapping[esi_level][1]

        if priority_score is not None:
            patient.triage.priority_score = round(priority_score, 1)
            patient.manual_priority_override = round(priority_score, 1)
            patient.dynamic_priority = round(priority_score, 1)
            patient.manual_override_reason = notes or "Clinician triage update"
        else:
            patient.dynamic_priority = AITriageEngine.calculate_dynamic_priority(
                base_priority=patient.triage.priority_score,
                esi_level=patient.triage.esi_level,
                elapsed_wait_minutes=patient.elapsed_wait_time_minutes,
                manual_override=patient.manual_priority_override
            )

        if notes:
            patient.triage.ai_reasoning.append(f"Triage update: {notes}")
            patient.manual_override_reason = notes

        if recommended_specialty:
            patient.triage.recommended_specialty = recommended_specialty
            if recommended_specialty not in patient.triage.recommended_specialties:
                patient.triage.recommended_specialties.insert(0, recommended_specialty)

        self.recalculate_all_priorities_and_etas()
        return patient

    def update_wait_times(self, delta_minutes: float):
        """
        Advances elapsed waiting time for all waiting patients
        and recalculates dynamic priority anti-starvation scores.
        """
        for patient in self._patients.values():
            if patient.status == PatientStatus.WAITING:
                patient.elapsed_wait_time_minutes = round(
                    patient.elapsed_wait_time_minutes + delta_minutes, 1
                )
                patient.dynamic_priority = AITriageEngine.calculate_dynamic_priority(
                    base_priority=patient.triage.priority_score,
                    esi_level=patient.triage.esi_level,
                    elapsed_wait_minutes=patient.elapsed_wait_time_minutes,
                    manual_override=patient.manual_priority_override
                )
        self.recalculate_all_priorities_and_etas()

    def recalculate_all_priorities_and_etas(self, available_doctor_count: int = 4):
        """
        Recalculates predicted ETA / wait times for each patient in the queue
        based on queue position, urgency, and clinical throughput rate.
        """
        waiting = self.get_waiting_queue()
        active_capacity = max(1, available_doctor_count)
        cumulative_wait_minutes = 0.0

        for idx, patient in enumerate(waiting):
            # Patients ahead share parallel doctor service
            batch_index = idx // active_capacity
            # Base wait approximation: batch_index * average consultation time (~18 min)
            # ESI 1 (Resuscitation) gets near-zero ETA because they bump all normal queues
            if patient.triage.esi_level == 1:
                patient.predicted_wait_time_minutes = 0.0
            elif patient.triage.esi_level == 2:
                patient.predicted_wait_time_minutes = max(0.0, round(batch_index * 8.0, 1))
            else:
                raw_eta = batch_index * 15.0 + (5.0 if idx % active_capacity != 0 else 2.0)
                patient.predicted_wait_time_minutes = round(max(1.0, raw_eta), 1)

    def clear(self):
        self._patients.clear()
        self._patient_counter = 1000
