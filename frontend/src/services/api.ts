import { Patient, Doctor, KPISummary, SimulationConfig, TriageAssessment } from '../types';
import { formatErrorDetail } from './clinicApi';

const API_BASE = (import.meta as any).env?.VITE_API_URL || '';

export async function fetchKPIs(): Promise<KPISummary> {
  const res = await fetch(`${API_BASE}/api/kpis`);
  return res.json();
}

export async function fetchQueue(urgency?: string, search?: string): Promise<Patient[]> {
  const params = new URLSearchParams();
  if (urgency && urgency !== 'all') params.append('urgency', urgency);
  if (search) params.append('search', search);
  const res = await fetch(`${API_BASE}/api/queue?${params.toString()}`);
  return res.json();
}

export async function fetchDoctors(): Promise<Doctor[]> {
  const res = await fetch(`${API_BASE}/api/doctors`);
  return res.json();
}

export async function fetchSimulationConfig(): Promise<SimulationConfig> {
  const res = await fetch(`${API_BASE}/api/simulation`);
  return res.json();
}

export async function evaluateTriage(payload: any): Promise<TriageAssessment> {
  const res = await fetch(`${API_BASE}/api/patients/triage`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail ? formatErrorDetail(data.detail) : `Triage evaluation failed (${res.status})`);
  }
  return data;
}

export async function registerPatient(payload: any): Promise<Patient> {
  const res = await fetch(`${API_BASE}/api/patients`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail ? formatErrorDetail(data.detail) : `Patient registration failed (${res.status})`);
  }
  return data;
}

export async function updateSimulationConfig(config: Partial<SimulationConfig>): Promise<SimulationConfig> {
  const res = await fetch(`${API_BASE}/api/simulation/config`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });
  return res.json();
}

export async function startSimulation(): Promise<void> {
  await fetch(`${API_BASE}/api/simulation/start`, { method: 'POST' });
}

export async function pauseSimulation(): Promise<void> {
  await fetch(`${API_BASE}/api/simulation/pause`, { method: 'POST' });
}

export async function resetSimulation(): Promise<void> {
  await fetch(`${API_BASE}/api/simulation/reset`, { method: 'POST' });
}

export async function triggerSurge(): Promise<any> {
  const res = await fetch(`${API_BASE}/api/simulation/surge`, { method: 'POST' });
  return res.json();
}

export async function toggleDoctorBreak(doctorId: string): Promise<Doctor> {
  const res = await fetch(`${API_BASE}/api/doctors/${doctorId}/toggle_break`, { method: 'POST' });
  return res.json();
}

export async function completeConsultation(doctorId: string): Promise<any> {
  const res = await fetch(`${API_BASE}/api/doctors/${doctorId}/finish_consultation`, { method: 'POST' });
  return res.json();
}

export async function overridePatientPriority(patientId: string, priorityScore: number, reason: string): Promise<Patient> {
  const res = await fetch(`${API_BASE}/api/queue/${patientId}/prioritize`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ priority_score: priorityScore, reason }),
  });
  return res.json();
}

export async function dischargePatient(patientId: string): Promise<void> {
  await fetch(`${API_BASE}/api/queue/${patientId}`, { method: 'DELETE' });
}

export async function updatePatientTriageStatus(patientId: string, payload: any): Promise<Patient> {
  const res = await fetch(`${API_BASE}/api/patients/${patientId}/triage-status`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return res.json();
}
