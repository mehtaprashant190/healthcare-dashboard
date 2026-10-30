import asyncio
import random
from datetime import datetime, timedelta
from typing import List, Callable, Optional, Dict, Any

from app.models.simulation import SimulationConfig, KPISummary, WebSocketEvent
from app.models.patient import (
    Patient,
    PatientRegistrationRequest,
    PatientStatus,
    VitalSigns,
    RiskFactors,
)
from app.models.doctor import DoctorStatus
from app.services.queue_manager import QueueManager
from app.services.doctor_manager import DoctorManager
from app.data.initial_data import get_initial_doctors, get_initial_patient_requests


# Synthetic pool for realistic procedural patient arrival generation
SYNTHETIC_NAMES = [
    ("James Bennett", "Male", 54),
    ("Clara Oswald", "Female", 31),
    ("Michael Torres", "Male", 45),
    ("Grace Hopper", "Female", 68),
    ("Leo Vance", "Male", 19),
    ("Sophia Zhang", "Female", 26),
    ("Carlos Mendoza", "Male", 63),
    ("Amara Okafor", "Female", 39),
    ("Daniel Craig", "Male", 51),
    ("Hannah Abbott", "Female", 22),
]

SYNTHETIC_COMPLAINTS = [
    {
        "chief": "Acute sudden onset shortness of breath and pleuritic chest discomfort",
        "symptoms": ["Shortness of Breath", "Chest Pain", "Tachypnea"],
        "hr": (105, 125), "bp_sys": (135, 165), "bp_dia": (85, 100),
        "rr": (22, 28), "spo2": (90.0, 93.5), "temp": (36.8, 37.4), "pain": (7, 9)
    },
    {
        "chief": "High velocity motor vehicle collision, steering wheel chest contusion",
        "symptoms": ["Trauma / Bleeding", "Chest Pain", "Severe Bruising"],
        "hr": (115, 135), "bp_sys": (100, 120), "bp_dia": (60, 75),
        "rr": (20, 26), "spo2": (94.0, 97.0), "temp": (36.5, 37.1), "pain": (8, 10)
    },
    {
        "chief": "Severe abdominal cramping and intractable bilious vomiting for 12 hours",
        "symptoms": ["Abdominal Pain", "Nausea", "Vomiting"],
        "hr": (90, 110), "bp_sys": (115, 135), "bp_dia": (75, 88),
        "rr": (16, 20), "spo2": (97.0, 99.0), "temp": (37.8, 38.6), "pain": (6, 8)
    },
    {
        "chief": "Deep scalp laceration following workplace fall, active venous bleeding",
        "symptoms": ["Trauma / Bleeding", "Head Injury", "Dizziness"],
        "hr": (80, 100), "bp_sys": (125, 140), "bp_dia": (80, 90),
        "rr": (16, 20), "spo2": (98.0, 100.0), "temp": (36.7, 37.2), "pain": (5, 7)
    },
    {
        "chief": "Acute asthma bronchospasm unresponsive to rescue inhaler",
        "symptoms": ["Shortness of Breath", "Wheezing", "Cough"],
        "hr": (110, 130), "bp_sys": (130, 150), "bp_dia": (85, 95),
        "rr": (24, 30), "spo2": (91.0, 94.0), "temp": (36.9, 37.5), "pain": (4, 6)
    },
    {
        "chief": "Twisted right wrist with acute swelling and reduced range of motion",
        "symptoms": ["Swelling", "Mild Pain", "Deformity"],
        "hr": (68, 82), "bp_sys": (118, 128), "bp_dia": (72, 80),
        "rr": (14, 18), "spo2": (99.0, 100.0), "temp": (36.6, 37.0), "pain": (4, 6)
    },
    {
        "chief": "Uncomplicated urinary burning and frequency for 2 days",
        "symptoms": ["Dysuria", "Frequency"],
        "hr": (65, 80), "bp_sys": (116, 126), "bp_dia": (70, 78),
        "rr": (14, 16), "spo2": (99.0, 100.0), "temp": (36.9, 37.4), "pain": (2, 4)
    },
]


class SimulationService:
    def __init__(self):
        self.config = SimulationConfig()
        self.queue_mgr = QueueManager()
        self.doctor_mgr = DoctorManager()
        self._broadcast_callbacks: List[Callable[[Dict[str, Any]], Any]] = []
        self._task: Optional[asyncio.Task] = None
        self._sim_seconds_elapsed: int = 0
        self.reset_to_seed_data()

    def register_broadcast_callback(self, callback: Callable[[Dict[str, Any]], Any]):
        self._broadcast_callbacks.append(callback)

    def unregister_broadcast_callback(self, callback: Callable[[Dict[str, Any]], Any]):
        if callback in self._broadcast_callbacks:
            self._broadcast_callbacks.remove(callback)

    async def broadcast_event(self, event_type: str, payload: Dict[str, Any]):
        data = {
            "type": event_type,
            "timestamp": datetime.utcnow().isoformat(),
            "payload": payload,
        }
        for cb in list(self._broadcast_callbacks):
            try:
                res = cb(data)
                if asyncio.iscoroutine(res):
                    await res
            except Exception:
                pass

    def reset_to_seed_data(self):
        self.queue_mgr.clear()
        self.doctor_mgr = DoctorManager()
        self._sim_seconds_elapsed = 0
        self.config.surge_mode_active = False

        # Seed doctors
        for doc in get_initial_doctors():
            self.doctor_mgr.add_doctor(doc)

        # Seed patients
        for item in get_initial_patient_requests():
            req = item["request"]
            p = self.queue_mgr.register_patient(req, custom_id=item["id"])
            p.elapsed_wait_time_minutes = item["elapsed_minutes"]
            if item.get("status") == "In Consultation":
                p.status = PatientStatus.IN_CONSULTATION
                p.assigned_doctor_id = item.get("doctor_id")
                p.assigned_doctor_name = item.get("doctor_name")

        self.queue_mgr.recalculate_all_priorities_and_etas(
            available_doctor_count=len(self.doctor_mgr.get_available_doctors())
        )

    def calculate_kpis(self) -> KPISummary:
        waiting = self.queue_mgr.get_waiting_queue()
        in_consult = self.queue_mgr.get_in_consultation_patients()
        available_docs = self.doctor_mgr.get_available_doctors()

        # Emergency count: ESI 1 or 2
        emergency_count = sum(1 for p in waiting if p.triage.esi_level in [1, 2])

        # Avg wait time
        avg_wait = (
            round(sum(p.predicted_wait_time_minutes for p in waiting) / len(waiting), 1)
            if waiting else 0.0
        )

        longest_wait = (
            max((p.elapsed_wait_time_minutes for p in waiting), default=0.0)
        )

        total_beds = 12
        active_occupied = len(in_consult)
        occupancy = round((active_occupied / total_beds) * 100.0, 1)

        # Stress index based on waiting load vs available doctors
        capacity = max(1, len(available_docs) + len(in_consult))
        stress = min(100.0, round((len(waiting) / (capacity * 2.5)) * 100.0, 1))

        return KPISummary(
            total_waiting=len(waiting),
            emergency_cases=emergency_count,
            available_doctors=len(available_docs),
            avg_predicted_wait_time=avg_wait,
            active_consultations=len(in_consult),
            total_treated_today=self.doctor_mgr.total_discharged,
            bed_occupancy_rate=occupancy,
            longest_wait_time_minutes=round(longest_wait, 1),
            system_stress_index=stress,
        )

    def trigger_emergency_surge(self) -> List[Patient]:
        """
        Injects a mass casualty surge of 3 urgent/resuscitation trauma patients
        to test dynamic queue reordering in real-time.
        """
        self.config.surge_mode_active = True
        surge_cases = [
            (
                "Multi-vehicle crash: Massive blunt thoracic trauma",
                ["Chest Pain", "Trauma / Bleeding", "Hypotension"],
                135, 82, 48, 29, 87.0, 36.4, 10, "Pain",
            ),
            (
                "Pedestrian struck: Severe closed head injury with active seizure",
                ["Head Injury", "Seizure", "Altered Mental Status"],
                128, 175, 105, 24, 91.0, 37.8, 9, "Voice",
            ),
            (
                "High-rise construction fall: Pelvic instability & hemorrhagic shock",
                ["Trauma / Bleeding", "Severe Pain", "Pelvic Deformity"],
                142, 85, 52, 30, 89.0, 35.8, 10, "Alert",
            ),
        ]

        created = []
        for chief, symp, hr, sbp, dbp, rr, spo2, temp, pain, avpu in surge_cases:
            name, gender, age = random.choice(SYNTHETIC_NAMES)
            req = PatientRegistrationRequest(
                name=f"{name} (Surge Unit)",
                age=age,
                gender=gender,
                chief_complaint=chief,
                symptoms=symp,
                vitals=VitalSigns(
                    heart_rate=hr,
                    blood_pressure_sys=sbp,
                    blood_pressure_dia=dbp,
                    respiratory_rate=rr,
                    oxygen_saturation=spo2,
                    temperature_c=temp,
                    pain_level=pain,
                    consciousness_level=avpu,
                ),
                risk_factors=RiskFactors(),
            )
            p = self.queue_mgr.register_patient(req)
            created.append(p)

        return created

    def generate_random_patient(self) -> Patient:
        name, gender, age = random.choice(SYNTHETIC_NAMES)
        c = random.choice(SYNTHETIC_COMPLAINTS)
        vitals = VitalSigns(
            heart_rate=random.randint(*c["hr"]),
            blood_pressure_sys=random.randint(*c["bp_sys"]),
            blood_pressure_dia=random.randint(*c["bp_dia"]),
            respiratory_rate=random.randint(*c["rr"]),
            oxygen_saturation=round(random.uniform(*c["spo2"]), 1),
            temperature_c=round(random.uniform(*c["temp"]), 1),
            pain_level=random.randint(*c["pain"]),
            consciousness_level="Alert",
        )
        req = PatientRegistrationRequest(
            name=name,
            age=age,
            gender=gender,
            chief_complaint=c["chief"],
            symptoms=c["symptoms"],
            vitals=vitals,
            risk_factors=RiskFactors(),
        )
        return self.queue_mgr.register_patient(req)

    async def step_simulation_tick(self):
        """
        Advances the simulation clock by 1 tick (scaled by speed_multiplier).
        """
        if not self.config.is_running:
            return

        # Advance simulated time (each 1 sec real time = 0.5 minutes of hospital simulation * speed)
        delta_sim_minutes = 0.5 * self.config.speed_multiplier
        self._sim_seconds_elapsed += int(delta_sim_minutes * 60)

        # 1. Update queue wait times and dynamic anti-starvation scores
        self.queue_mgr.update_wait_times(delta_sim_minutes)

        # 2. Advance active consultations for doctors
        completed = self.doctor_mgr.advance_consultations(delta_sim_minutes)
        for doc, finished_patient_id in completed:
            # Mark patient completed
            p = self.queue_mgr.get_patient(finished_patient_id)
            if p:
                p.status = PatientStatus.COMPLETED
            # Automatically broadcast consultation completion
            await self.broadcast_event(
                "CONSULTATION_COMPLETED",
                {
                    "doctor_id": doc.id,
                    "doctor_name": doc.name,
                    "patient_id": finished_patient_id,
                }
            )

        # 3. Auto-assign available doctors to highest dynamic priority waiting patients
        if self.config.auto_assign_doctors:
            available_docs = self.doctor_mgr.get_available_doctors()
            waiting_queue = self.queue_mgr.get_waiting_queue()

            for doc in available_docs:
                if not waiting_queue:
                    break
                next_patient = waiting_queue.pop(0)
                assigned = self.doctor_mgr.assign_patient_to_doctor(doc.id, next_patient)
                if assigned:
                    await self.broadcast_event(
                        "PATIENT_ASSIGNED",
                        {
                            "doctor_id": doc.id,
                            "doctor_name": doc.name,
                            "patient_id": next_patient.id,
                            "patient_name": next_patient.name,
                        }
                    )

        # 4. Poisson process arrival check
        # arrival_rate_per_hour -> arrivals per minute = arrival_rate / 60
        # Probability in delta_sim_minutes = (arrival_rate / 60) * delta_sim_minutes
        arrival_prob = (self.config.arrival_rate_per_hour / 60.0) * delta_sim_minutes
        if random.random() < arrival_prob:
            new_p = self.generate_random_patient()
            await self.broadcast_event(
                "PATIENT_ARRIVED",
                {"patient": new_p.model_dump(mode="json")}
            )

        # Recalculate queue ETAs based on current doctor staffing
        avail_count = len(self.doctor_mgr.get_available_doctors())
        self.queue_mgr.recalculate_all_priorities_and_etas(avail_count)

        # 5. Broadcast full live state tick to WebSockets
        kpis = self.calculate_kpis()
        await self.broadcast_event(
            "TICK",
            {
                "kpis": kpis.model_dump(mode="json"),
                "queue": [p.model_dump(mode="json") for p in self.queue_mgr.get_waiting_queue()],
                "doctors": [d.model_dump(mode="json") for d in self.doctor_mgr.get_all_doctors()],
                "simulation": self.config.model_dump(mode="json"),
            }
        )

    async def start_loop(self):
        while True:
            try:
                await self.step_simulation_tick()
            except Exception as e:
                print(f"[Simulation Loop Error] {e}")
            await asyncio.sleep(1.0)


# Global singleton instance for the application
simulation_service = SimulationService()
