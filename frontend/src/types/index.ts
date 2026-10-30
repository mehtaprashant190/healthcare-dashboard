export type UrgencyLevel = 'Resuscitation' | 'Emergent' | 'Urgent' | 'Less Urgent' | 'Non-Urgent';

export type PatientStatus = 'Waiting' | 'In Consultation' | 'Triage Review' | 'Completed' | 'Discharged';

export type DoctorStatus = 'Available' | 'In Consultation' | 'On Break' | 'Off Duty';

export interface VitalSigns {
  heart_rate: number;
  blood_pressure_sys: number;
  blood_pressure_dia: number;
  respiratory_rate: number;
  oxygen_saturation: number;
  temperature_c: number;
  pain_level: number;
  consciousness_level: string;
}

export interface RiskFactors {
  cardiac_history?: boolean;
  hypertension?: boolean;
  diabetes?: boolean;
  respiratory_disease?: boolean;
  immunocompromised?: boolean;
  pregnancy?: boolean;
  elderly?: boolean;
}

export interface TriageAssessment {
  esi_level: number;
  urgency_category: UrgencyLevel;
  urgency_color: string;
  priority_score: number;
  news2_score: number;
  news2_applicable: boolean;
  ai_confidence: number;
  ai_reasoning: string[];
  recommended_specialty: string;
  recommended_specialties: string[];
  available_doctors: Array<{ id: string; name: string; specialty: string; status: DoctorStatus }>;
  possible_conditions: Array<{ disease: string; matched_symptoms: string[]; dataset_symptoms: string[]; observed_patient_count: number }>;
  matched_symptoms: string[];
  decision_support_disclaimer: string;
  estimated_treatment_duration_min: number;
  recommended_interventions: string[];
}

export interface Patient {
  id: string;
  name: string;
  age: number;
  gender: string;
  chief_complaint: string;
  symptoms: string[];
  vitals: VitalSigns;
  risk_factors: RiskFactors;
  triage: TriageAssessment;
  arrival_time: string;
  elapsed_wait_time_minutes: number;
  predicted_wait_time_minutes: number;
  dynamic_priority: number;
  status: PatientStatus;
  assigned_doctor_id?: string;
  assigned_doctor_name?: string;
  consultation_duration_minutes?: number;
  consultation_elapsed_minutes?: number;
  manual_priority_override?: number;
  manual_override_reason?: string;
}

export interface Doctor {
  id: string;
  name: string;
  title: string;
  specialty: string;
  status: DoctorStatus;
  current_patient_id?: string;
  current_patient_name?: string;
  current_patient_urgency?: string;
  consultation_progress_pct: number;
  consultation_elapsed_min: number;
  consultation_total_min: number;
  consultation_remaining_min: number;
  patients_treated_today: number;
  shift_hours_logged: number;
  fatigue_score: number;
  efficiency_rating: number;
  avatar_color: string;
  room_number: string;
}

export interface KPISummary {
  total_waiting: number;
  emergency_cases: number;
  available_doctors: number;
  avg_predicted_wait_time: number;
  active_consultations: number;
  total_treated_today: number;
  bed_occupancy_rate: number;
  longest_wait_time_minutes: number;
  system_stress_index: number;
  last_updated: string;
}

export interface SimulationConfig {
  is_running: boolean;
  speed_multiplier: number;
  arrival_rate_per_hour: number;
  active_doctor_count: number;
  surge_mode_active: boolean;
  auto_assign_doctors: boolean;
}
