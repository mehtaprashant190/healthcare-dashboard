from typing import List, Optional, Dict, Tuple
from datetime import datetime
from app.models.doctor import Doctor, DoctorStatus
from app.models.patient import Patient, PatientStatus


class DoctorManager:
    """
    Manages doctor shifts, bay assignments, availability statuses,
    consultation workflows, and workload telemetry.
    """

    def __init__(self):
        self._doctors: Dict[str, Doctor] = {}
        self._total_discharged_today: int = 0

    def add_doctor(self, doctor: Doctor):
        self._doctors[doctor.id] = doctor

    def get_doctor(self, doctor_id: str) -> Optional[Doctor]:
        return self._doctors.get(doctor_id)

    def get_all_doctors(self) -> List[Doctor]:
        return list(self._doctors.values())

    def get_available_doctors(self) -> List[Doctor]:
        return [
            doc for doc in self._doctors.values()
            if doc.status == DoctorStatus.AVAILABLE
        ]

    def set_active_doctor_count(self, target_count: int) -> int:
        """
        Adjusts number of active doctors on shift to match the simulation slider.
        """
        all_docs = list(self._doctors.values())
        target_count = max(1, min(target_count, len(all_docs)))

        for idx, doc in enumerate(all_docs):
            if idx < target_count:
                if doc.status == DoctorStatus.OFF_DUTY:
                    doc.status = DoctorStatus.AVAILABLE
            else:
                if doc.status == DoctorStatus.AVAILABLE:
                    doc.status = DoctorStatus.OFF_DUTY
                elif doc.status == DoctorStatus.ON_BREAK:
                    doc.status = DoctorStatus.OFF_DUTY
                # If in consultation, finish first then go off duty
        return target_count

    def toggle_doctor_break(self, doctor_id: str) -> Optional[Doctor]:
        doctor = self._doctors.get(doctor_id)
        if not doctor:
            return None

        if doctor.status == DoctorStatus.AVAILABLE:
            doctor.status = DoctorStatus.ON_BREAK
        elif doctor.status == DoctorStatus.ON_BREAK:
            doctor.status = DoctorStatus.AVAILABLE
        return doctor

    def assign_patient_to_doctor(
        self,
        doctor_id: str,
        patient: Patient
    ) -> bool:
        doctor = self._doctors.get(doctor_id)
        if not doctor or doctor.status != DoctorStatus.AVAILABLE:
            return False

        # Set doctor busy
        doctor.status = DoctorStatus.IN_CONSULTATION
        doctor.current_patient_id = patient.id
        doctor.current_patient_name = patient.name
        doctor.current_patient_urgency = patient.triage.urgency_category.value
        doctor.consultation_elapsed_min = 0.0
        
        # Calculate expected duration scaled by doctor efficiency
        base_dur = patient.triage.estimated_treatment_duration_min
        scaled_dur = max(5.0, round(base_dur / (doctor.efficiency_rating / 4.5), 1))
        doctor.consultation_total_min = scaled_dur
        doctor.consultation_remaining_min = scaled_dur
        doctor.consultation_progress_pct = 0.0

        # Update patient status
        patient.status = PatientStatus.IN_CONSULTATION
        patient.assigned_doctor_id = doctor.id
        patient.assigned_doctor_name = doctor.name
        patient.consultation_start_time = datetime.utcnow()
        patient.consultation_duration_minutes = scaled_dur
        patient.consultation_elapsed_minutes = 0.0
        return True

    def advance_consultations(
        self,
        delta_minutes: float
    ) -> List[Tuple[Doctor, str]]:
        """
        Advances consultation progress for all busy doctors.
        Returns list of tuples (doctor, completed_patient_id) for completed sessions.
        """
        completed: List[Tuple[Doctor, str]] = []

        for doctor in self._doctors.values():
            if doctor.status == DoctorStatus.IN_CONSULTATION and doctor.current_patient_id:
                doctor.consultation_elapsed_min = round(
                    doctor.consultation_elapsed_min + delta_minutes, 2
                )
                doctor.consultation_remaining_min = max(
                    0.0,
                    round(doctor.consultation_total_min - doctor.consultation_elapsed_min, 2)
                )

                if doctor.consultation_total_min > 0:
                    pct = (doctor.consultation_elapsed_min / doctor.consultation_total_min) * 100.0
                    doctor.consultation_progress_pct = min(100.0, round(pct, 1))

                # Check if consultation reached completion
                if doctor.consultation_elapsed_min >= doctor.consultation_total_min:
                    completed_patient_id = doctor.current_patient_id
                    doctor.patients_treated_today += 1
                    self._total_discharged_today += 1
                    # Slight increase in fatigue
                    doctor.fatigue_score = min(100.0, round(doctor.fatigue_score + 1.8, 1))

                    # Reset doctor to Available
                    doctor.status = DoctorStatus.AVAILABLE
                    doctor.current_patient_id = None
                    doctor.current_patient_name = None
                    doctor.current_patient_urgency = None
                    doctor.consultation_progress_pct = 0.0
                    doctor.consultation_elapsed_min = 0.0
                    doctor.consultation_total_min = 0.0
                    doctor.consultation_remaining_min = 0.0

                    completed.append((doctor, completed_patient_id))

        return completed

    def complete_consultation_early(self, doctor_id: str) -> Optional[str]:
        """
        Clinician manually completes / discharges current consultation early.
        """
        doctor = self._doctors.get(doctor_id)
        if not doctor or doctor.status != DoctorStatus.IN_CONSULTATION:
            return None

        completed_patient_id = doctor.current_patient_id
        doctor.patients_treated_today += 1
        self._total_discharged_today += 1
        doctor.status = DoctorStatus.AVAILABLE
        doctor.current_patient_id = None
        doctor.current_patient_name = None
        doctor.current_patient_urgency = None
        doctor.consultation_progress_pct = 0.0
        doctor.consultation_elapsed_min = 0.0
        doctor.consultation_total_min = 0.0
        doctor.consultation_remaining_min = 0.0
        return completed_patient_id

    @property
    def total_discharged(self) -> int:
        return self._total_discharged_today
