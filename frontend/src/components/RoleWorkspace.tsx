import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { SignedInUser } from './AuthGate';
import { apiDownload, apiRequest, formatErrorDetail } from '../services/clinicApi';
import {
  Activity,
  Building2,
  Users,
  Clock,
  AlertTriangle,
  ShieldCheck,
  HeartPulse,
  Search,
  Filter,
  Stethoscope,
  CheckCircle2,
  DollarSign,
  RefreshCw,
  UserPlus,
  ArrowRight,
  UserCheck,
  Eye,
  FileText,
  AlertOctagon,
  Download,
  Printer,
  Plus,
  Trash2,
} from 'lucide-react';

type Row = Record<string, any>;

const createOrderItem = (kind: string): Row =>
  kind === 'medication'
    ? { medicine: '', dose: '', route: '', frequency: '', duration: '', quantity: '' }
    : kind === 'advice'
      ? { title: '' }
      : { test: '' };

const inputClass =
  'w-full rounded-xl border border-slate-700/80 bg-slate-950 px-3.5 py-2.5 text-sm sm:text-base text-white placeholder:text-slate-600 focus:outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500 transition';
const btnClass =
  'rounded-xl bg-cyan-700 hover:bg-cyan-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50 transition shadow-sm';
const cardClass = 'rounded-2xl border border-slate-800 bg-slate-900/95 p-5 sm:p-6 shadow-xl backdrop-blur-sm';
const commaList = (value: string) => value.split(',').map(x => x.trim()).filter(Boolean);
const recordFieldLabels: Record<string, string> = {
  age_months: 'Age in months',
  blood_pressure_dia: 'Diastolic blood pressure',
  blood_pressure_sys: 'Systolic blood pressure',
  chief_complaint: 'Chief complaint',
  consciousness_level: 'Consciousness',
  current_medications: 'Current medications',
  medical_history: 'Relevant medical history',
  oxygen_saturation: 'Oxygen saturation',
  pain_level: 'Pain level',
  patient_or_carer_concern: 'Patient or carer concern',
  respiratory_rate: 'Respiratory rate',
  risk_factors: 'Risk factors',
  supplemental_oxygen: 'Supplemental oxygen',
  temperature_c: 'Temperature',
};
const recordFieldLabel = (key: string) =>
  recordFieldLabels[key] || key.replaceAll('_', ' ').replace(/\b\w/g, letter => letter.toUpperCase());
const recordValue = (value: unknown): React.ReactNode => {
  if (value === null || value === undefined || value === '') return <span className="text-slate-500">Not recorded</span>;
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (Array.isArray(value)) {
    if (!value.length) return <span className="text-slate-500">None recorded</span>;
    if (value.every(item => ['string', 'number', 'boolean'].includes(typeof item))) {
      return (
        <div className="flex flex-wrap gap-1.5">
          {value.map((item, index) => (
            <span key={`${String(item)}-${index}`} className="rounded-full border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-200">
              {String(item)}
            </span>
          ))}
        </div>
      );
    }
    return <div className="space-y-2">{value.map((item, index) => <div key={index}>{recordValue(item)}</div>)}</div>;
  }
  if (typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>)
      .filter(([, child]) => child !== null && child !== undefined && child !== '');
    if (!entries.length) return <span className="text-slate-500">None recorded</span>;
    return (
      <dl className="grid gap-3 sm:grid-cols-2">
        {entries.map(([key, child]) => (
          <div key={key} className="min-w-0 rounded-lg border border-slate-800 bg-slate-900/70 p-3">
            <dt className="mb-1 text-xs font-medium text-slate-400">{recordFieldLabel(key)}</dt>
            <dd className="break-words text-sm text-slate-100">{recordValue(child)}</dd>
          </div>
        ))}
      </dl>
    );
  }
  return String(value);
};
const readableRecordType = (type: string) =>
  type.replaceAll('_', ' ').replace(/\b\w/g, letter => letter.toUpperCase());
const escapeHtml = (value: unknown) =>
  String(value ?? '').replace(/[&<>"']/g, character => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[character] || character);

const orderDocument = (orders: Row[], patientName: string, hospitalName: string) => {
  const order = orders[0];
  const plural = orders.length > 1;
  const title = order.kind === 'medication'
    ? `Medication prescription${plural ? 's' : ''}`
    : order.kind === 'test' ? `Diagnostic test order${plural ? 's' : ''}` : 'Clinical advice';
  const details = orders.map((item, index) => {
    const itemDetails = Object.entries(item.details || {})
      .filter(([key]) => key !== 'bundle_id')
      .map(([key, value]) => `<p><strong>${escapeHtml(key.replaceAll('_', ' '))}:</strong> ${escapeHtml(value)}</p>`)
      .join('');
    return `<section><h2>${plural ? `${index + 1}. ` : ''}${escapeHtml(item.details?.medicine || item.details?.test || item.details?.title || title)}</h2>${itemDetails}</section>`;
  }).join('');
  return `<!doctype html><html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title>
    <style>body{font:16px Arial,sans-serif;max-width:760px;margin:40px auto;color:#111}
    h1{font-size:24px}hr{border:0;border-top:1px solid #bbb;margin:20px 0}
    .muted{color:#555;font-size:13px}</style></head><body>
    <h1>${escapeHtml(title)}</h1><p>${escapeHtml(hospitalName)}</p><hr>
    <p><strong>Patient:</strong> ${escapeHtml(patientName)}</p>
    <p><strong>Patient ID:</strong> ${escapeHtml(order.patient_number)}</p>
    <p><strong>Issued:</strong> ${escapeHtml(new Date(order.created_at).toLocaleString())}</p>
    ${details}<hr><p><strong>Prescriber:</strong> ${escapeHtml(order.prescriber_name || 'Hospital clinician')}</p>
    <p class="muted">This order was issued by the patient's hospital clinician. Contact the issuing hospital if clarification is needed.</p>
    </body></html>`;
};

interface Props {
  user: SignedInUser;
  onLogout: () => void;
  onSwitchHospital: (hospitalId: string) => Promise<void>;
}

const getUrgencyBadge = (esi: number) => {
  switch (esi) {
    case 1:
      return { label: 'ESI 1: Resuscitation', bg: 'bg-red-500/20 text-red-300 border-red-500/40' };
    case 2:
      return { label: 'ESI 2: Emergent', bg: 'bg-orange-500/20 text-orange-300 border-orange-500/40' };
    case 3:
      return { label: 'ESI 3: Urgent', bg: 'bg-yellow-500/20 text-yellow-300 border-yellow-500/40' };
    case 4:
      return { label: 'ESI 4: Less Urgent', bg: 'bg-blue-500/20 text-blue-300 border-blue-500/40' };
    case 5:
    default:
      return { label: 'ESI 5: Non-Urgent', bg: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40' };
  }
};

const VITAL_INPUT_SPECS = {
  heart_rate: { label: 'Heart Rate', unit: 'bpm', min: 0, max: 300, step: '1' },
  blood_pressure_sys: { label: 'Blood Pressure Sys', unit: 'mmHg', min: 0, max: 300, step: '1' },
  blood_pressure_dia: { label: 'Blood Pressure Dia', unit: 'mmHg', min: 0, max: 200, step: '1' },
  respiratory_rate: { label: 'Respiratory Rate', unit: 'breaths/min', min: 0, max: 100, step: '1' },
  oxygen_saturation: { label: 'Oxygen Saturation', unit: '% SpO₂', min: 0, max: 100, step: '0.1' },
  temperature_c: { label: 'Temperature', unit: '°C', min: 25, max: 45, step: '0.1' },
  pain_level: { label: 'Pain Scale', unit: '0-10', min: 0, max: 10, step: '1' },
} as const;

export const RoleWorkspace: React.FC<Props> = ({ user, onLogout, onSwitchHospital }) => {
  const [queue, setQueue] = useState<Row[]>([]);
  const [doctors, setDoctors] = useState<Row[]>([]);
  const [doctorQueues, setDoctorQueues] = useState<Row[]>([]);
  const [encounters, setEncounters] = useState<Row[]>([]);
  const [orders, setOrders] = useState<Row[]>([]);
  const [workOrderFiles, setWorkOrderFiles] = useState<Record<string, File | undefined>>({});
  const [alerts, setAlerts] = useState<Row[]>([]);
  const [payments, setPayments] = useState<Row[]>([]);
  const [pendingStaff, setPendingStaff] = useState<Row[]>([]);
  const [staffRoster, setStaffRoster] = useState<Row[]>([]);
  const [shift, setShift] = useState<Row | null>(null);
  const [auditEvents, setAuditEvents] = useState<Row[]>([]);
  const [extensions, setExtensions] = useState<Row[]>([]);
  const [hospitalOptions, setHospitalOptions] = useState<Row[]>([]);
  const [fees, setFees] = useState<Row>({ configured: false });
  const [selected, setSelected] = useState<Row | null>(null);
  const [history, setHistory] = useState<Row | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [recommendation, setRecommendation] = useState<Row | null>(null);
  const [chiefComplaint, setChiefComplaint] = useState('');
  const [symptomsText, setSymptomsText] = useState('');
  const [medicalHistory, setMedicalHistory] = useState('');
  const [allergiesText, setAllergiesText] = useState('');
  const [medicationsText, setMedicationsText] = useState('');
  const [selectedDoctor, setSelectedDoctor] = useState('');
  const [risk, setRisk] = useState({
    diabetes: false,
    hypertension: false,
    cardiac_history: false,
    respiratory_disease: false,
    immunocompromised: false,
    pregnancy: false,
    recent_postpartum: false,
  });
  const [carerConcern, setCarerConcern] = useState(false);
  const [vitals, setVitals] = useState({
    heart_rate: 80,
    blood_pressure_sys: 120,
    blood_pressure_dia: 80,
    respiratory_rate: 16,
    oxygen_saturation: 98,
    temperature_c: 36.8,
    pain_level: 0,
    consciousness_level: 'Alert',
    supplemental_oxygen: false,
  });
  const [orderKind, setOrderKind] = useState('test');
  const [orderItems, setOrderItems] = useState<Row[]>([createOrderItem('test')]);
  const [orderDetails, setOrderDetails] = useState('');
  const [orderPatientSearch, setOrderPatientSearch] = useState('');
  const [note, setNote] = useState('');
  const [priorityInput, setPriorityInput] = useState('');
  const [priorityReason, setPriorityReason] = useState('');
  const [assignId, setAssignId] = useState('');
  const [assignReason, setAssignReason] = useState('Administrative reassignment');
  const [feeMinor, setFeeMinor] = useState('');
  const [feeCurrency, setFeeCurrency] = useState('');
  const [extensionKey, setExtensionKey] = useState('');
  const [extensionConfig, setExtensionConfig] = useState('{}');
  const [extensionEnabled, setExtensionEnabled] = useState(false);
  const [joinHospitalId, setJoinHospitalId] = useState('');
  const [existingInvitationToken, setExistingInvitationToken] = useState('');
  const [staffInviteEmail, setStaffInviteEmail] = useState('');
  const [staffInviteRole, setStaffInviteRole] = useState('doctor');
  const [staffInviteToken, setStaffInviteToken] = useState('');
  const [observation, setObservation] = useState<Row | null>(null);
  const [reviewCases, setReviewCases] = useState<Row[]>([]);
  const [reviewEsi, setReviewEsi] = useState<Record<string, string>>({});
  const [caseLabel, setCaseLabel] = useState('');
  const [caseAge, setCaseAge] = useState('');
  const [caseScenario, setCaseScenario] = useState('');
  const [caseSymptoms, setCaseSymptoms] = useState('');
  const [caseExpectedEsi, setCaseExpectedEsi] = useState('');
  const [caseRationale, setCaseRationale] = useState('');

  // Search & Filters for Queue
  const [queueSearch, setQueueSearch] = useState('');
  const [urgencyFilter, setUrgencyFilter] = useState<string>('all');
  const sceneRef = useRef<HTMLDivElement>(null);

  const run = useCallback(async (fn: () => Promise<void>) => {
    setError('');
    setNotice('');
    try {
      await fn();
    } catch (e) {
      if (e instanceof Error) {
        setError(e.message);
      } else if (typeof e === 'string') {
        setError(e);
      } else if (e && typeof e === 'object') {
        setError(formatErrorDetail((e as any).detail || (e as any).message || e));
      } else {
        setError('Request failed.');
      }
    }
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    await run(async () => {
      if (user.role === 'patient') {
        const [docs, qs, visits, patientOrders, patientPayments, fee, allHospitals] = await Promise.all([
          apiRequest<Row[]>('/api/clinic/doctors'),
          apiRequest<Row[]>('/api/clinic/queues'),
          apiRequest<Row[]>('/api/clinic/my/encounters'),
          apiRequest<Row[]>('/api/clinic/orders'),
          apiRequest<Row[]>('/api/clinic/my/payments'),
          apiRequest<Row>('/api/clinic/settings/visit-fee'),
          apiRequest<Row[]>('/api/auth/hospitals'),
        ]);
        setDoctors(docs);
        setDoctorQueues(qs);
        setEncounters(visits);
        setOrders(patientOrders);
        setPayments(patientPayments);
        setFees(fee);
        setHospitalOptions(allHospitals);
      } else if (user.role === 'lab' || user.role === 'pharmacy') {
        setOrders(await apiRequest<Row[]>('/api/clinic/orders'));
      } else {
        // Staff roles: doctor, nurse, reception, admin
        const [q, docList] = await Promise.all([
          apiRequest<Row[]>('/api/clinic/queue'),
          apiRequest<Row[]>('/api/clinic/doctors'),
        ]);
        setQueue(q);
        if (docList) setDoctors(docList);

        if (['doctor', 'nurse', 'admin'].includes(user.role)) {
          setAlerts(await apiRequest<Row[]>('/api/clinic/alerts'));
        }
        if (user.role === 'doctor') {
          setOrders(await apiRequest<Row[]>('/api/clinic/orders'));
        }
        if (user.role === 'admin' || user.role === 'reception') {
          setPayments(await apiRequest<Row[]>('/api/clinic/payments'));
        }
        if (user.role === 'admin') {
          const [staff, roster, fee, hospitalExtensions] = await Promise.all([
            apiRequest<Row[]>('/api/auth/pending-staff'),
            apiRequest<Row[]>('/api/clinic/admin/staff'),
            apiRequest<Row>('/api/clinic/settings/visit-fee'),
            apiRequest<Row[]>('/api/clinic/settings/extensions'),
          ]);
          setPendingStaff(staff);
          setStaffRoster(roster);
          setFees(fee);
          setExtensions(hospitalExtensions);
        }
      }
      if (user.role !== 'patient') {
        setShift(await apiRequest<Row>('/api/clinic/staff/me/shift'));
      } else {
        setShift(null);
      }
    });
    setLoading(false);
  }, [run, user.role, user.hospital_id]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const loadHistory = async (patientId: string) => {
    setHistoryLoading(true);
    try {
      await run(async () => {
        const result = await apiRequest<Row>(`/api/clinic/patients/${patientId}/history`);
        setHistory(result);
      });
    } finally {
      setHistoryLoading(false);
    }
  };

  const intakePayload = useMemo(
    () => ({
      chief_complaint: chiefComplaint,
      symptoms: commaList(symptomsText),
      medical_history: medicalHistory,
      allergies: commaList(allergiesText),
      current_medications: commaList(medicationsText),
      risk_factors: risk,
      vitals,
      requested_doctor_id: selectedDoctor || null,
      patient_or_carer_concern: carerConcern,
    }),
    [
      chiefComplaint,
      symptomsText,
      medicalHistory,
      allergiesText,
      medicationsText,
      risk,
      vitals,
      selectedDoctor,
      carerConcern,
    ]
  );

  const getRecommendation = () =>
    run(async () => {
      setRecommendation(null);
      const res = await apiRequest<Row>('/api/clinic/recommend', 'POST', intakePayload);
      setRecommendation(res);
    });

  const submitIntake = () =>
    run(async () => {
      setRecommendation(null);
      const result = await apiRequest<Row>('/api/clinic/intake', 'POST', intakePayload);
      setRecommendation(result);
      setNotice(
        'Symptoms submitted. Suggested triage and queue position are provisional; seek urgent help for severe symptoms.'
      );
      await refresh();
    });

  const selectedQueueEncounter = (encounter: Row) => {
    setSelected(encounter);
    setHistory(null);
    setPriorityInput(String(encounter.queue_priority ?? encounter.priority_score ?? 50));
    setAssignId(encounter.assigned_doctor_id || encounter.requested_doctor_id || '');
    setObservation(encounter.vitals || null);
  };

  const changeVital = (key: string, value: string | boolean) => {
    if (typeof value === 'boolean') {
      setVitals(prev => ({ ...prev, [key]: value }));
      return;
    }
    const num = value === '' ? 0 : Number(value);
    const clamped = key === 'pain_level' ? Math.max(0, Math.min(10, num)) : num;
    setVitals(prev => ({ ...prev, [key]: clamped }));
  };

  // Computed Queue Metrics for Dashboard Cards
  const totalWaitingCount = useMemo(
    () => queue.filter(e => e.status === 'waiting').length,
    [queue]
  );
  const emergencyCount = useMemo(
    () => queue.filter(e => e.esi_level === 1 || e.esi_level === 2).length,
    [queue]
  );
  const availableDoctorsCount = useMemo(
    () => doctors.filter(d => d.status === 'available').length,
    [doctors]
  );
  const avgWaitTime = useMemo(() => {
    const valid = queue.filter(e => typeof e.estimated_wait_min === 'number');
    if (!valid.length) return 0;
    const sum = valid.reduce((acc, curr) => acc + (curr.estimated_wait_min || 0), 0);
    return Math.round(sum / valid.length);
  }, [queue]);

  // Filtered Queue List
  const filteredQueue = useMemo(() => {
    return queue.filter(enc => {
      // Urgency Filter
      if (urgencyFilter !== 'all') {
        const esiTarget = Number(urgencyFilter);
        if (enc.esi_level !== esiTarget) return false;
      }
      // Search Filter
      if (queueSearch.trim()) {
        const q = queueSearch.toLowerCase();
        const name = (enc.patient?.full_name || '').toLowerCase();
        const ptNum = (enc.patient_number || '').toLowerCase();
        const complaint = (enc.symptoms?.chief_complaint || '').toLowerCase();
        const sym = (enc.symptoms?.symptoms || []).join(' ').toLowerCase();
        if (!name.includes(q) && !ptNum.includes(q) && !complaint.includes(q) && !sym.includes(q)) {
          return false;
        }
      }
      return true;
    });
  }, [queue, queueSearch, urgencyFilter]);

  const patientOrderGroups = useMemo(() => {
    const groups = new Map<string, { id: string; orders: Row[] }>();
    for (const order of orders) {
      const bundleId = order.details?.bundle_id;
      const groupId = bundleId ? `bundle:${bundleId}` : `order:${order.id}`;
      const group = groups.get(groupId);
      if (group) group.orders.push(order);
      else groups.set(groupId, { id: groupId, orders: [order] });
    }
    return Array.from(groups.values());
  }, [orders]);
  const workOrders = useMemo(
    () => orders.filter(order => order.kind === (user.role === 'lab' ? 'test' : 'medication')),
    [orders, user.role],
  );

  const updateOrderItem = (index: number, field: string, value: string) => {
    setOrderItems(items => items.map((item, itemIndex) =>
      itemIndex === index ? { ...item, [field]: value } : item
    ));
  };

  const addOrderItem = () => {
    setOrderItems(items => [...items, createOrderItem(orderKind)]);
  };

  const removeOrderItem = (index: number) => {
    setOrderItems(items => items.filter((_, itemIndex) => itemIndex !== index));
  };

  const updateShift = (action: 'start' | 'break' | 'resume' | 'end') =>
    run(async () => {
      const result = await apiRequest<Row>('/api/clinic/staff/me/shift', 'POST', { action });
      setShift(result);
      await refresh();
      setNotice(action === 'start'
        ? 'Shift started.'
        : action === 'end'
          ? 'Shift ended and work hours recorded.'
          : action === 'break'
            ? 'Break started.'
            : 'Shift resumed.');
    });

  const completeWorkOrder = (order: Row) =>
    run(async () => {
      const file = workOrderFiles[order.id];
      let attachment;
      if (file) {
        if (file.size > 5 * 1024 * 1024) throw new Error('Attachments must be 5 MB or smaller.');
        const encoded = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onerror = () => reject(new Error('Unable to read the selected attachment.'));
          reader.onload = () => {
            const result = String(reader.result || '');
            const separator = result.indexOf(',');
            if (separator < 0) reject(new Error('Unable to encode the selected attachment.'));
            else resolve(result.slice(separator + 1));
          };
          reader.readAsDataURL(file);
        });
        attachment = {
          filename: file.name,
          content_type: file.type || 'application/octet-stream',
          content_base64: encoded,
        };
      }
      const status = user.role === 'lab' ? 'completed' : 'dispensed';
      if (attachment && !['application/pdf', 'image/png', 'image/jpeg', 'text/plain', 'text/csv'].includes(attachment.content_type)) {
        throw new Error('Choose a PDF, PNG, JPEG, text, or CSV attachment.');
      }
      await apiRequest(`/api/clinic/orders/${order.id}/complete`, 'POST', {
        status,
        attachment,
      });
      setWorkOrderFiles(files => {
        const remaining = { ...files };
        delete remaining[order.id];
        return remaining;
      });
      await refresh();
      setNotice(user.role === 'lab' ? 'Test order completed.' : 'Prescription marked dispensed.');
    });

  const downloadOrderAttachment = (orderId: string, filename: string) =>
    run(async () => {
      const blob = await apiDownload(`/api/clinic/orders/${orderId}/attachment`);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    });

  const panelTitle =
    user.role === 'patient'
      ? 'Patient Care Portal'
      : `${user.role[0].toUpperCase()}${user.role.slice(1)} Clinical Workspace`;

  return (
    <div className="min-h-screen w-full bg-slate-950 text-slate-100 flex flex-col antialiased">
      {/* Top Full-Width Navigation Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-slate-950/95 backdrop-blur-md px-4 sm:px-6 lg:px-10 py-3.5">
        <div className="mx-auto flex w-full min-w-0 max-w-[1720px] flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-tr from-cyan-600 to-blue-500 text-white shadow-md shadow-cyan-500/20">
              <Activity className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xs uppercase tracking-[0.18em] font-mono text-cyan-400">
                  AegisHealth Command
                </span>
                <span className="rounded-full border border-slate-700 bg-slate-800 px-2 py-0.2 text-[11px] font-medium text-slate-300">
                  {user.role.toUpperCase()}
                </span>
              </div>
              <h1 className="text-lg font-bold text-white tracking-tight">{panelTitle}</h1>
            </div>
          </div>

          <div className="flex min-w-0 flex-wrap items-center justify-end gap-3">
            {user.hospital_name && (
              <span className="inline-flex max-w-full items-center gap-2 rounded-xl border border-cyan-900/70 bg-cyan-950/30 px-3 py-2 text-sm font-semibold text-cyan-200">
                <Building2 className="h-4 w-4 shrink-0" />
                <span className="truncate">{user.hospital_name}</span>
              </span>
            )}
            {(user.memberships?.filter(membership => membership.status === 'active').length || 0) > 1 && (
              <label className="flex items-center gap-2 text-xs font-medium text-slate-300">
                <span>Hospital</span>
                <select
                  aria-label="Select hospital"
                  className="max-w-56 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-white"
                  value={user.hospital_id || ''}
                  onChange={event => {
                    void onSwitchHospital(event.target.value).catch(reason => {
                      setError(reason instanceof Error ? reason.message : 'Unable to switch hospital.');
                    });
                  }}
                >
                  {user.memberships?.filter(membership => membership.status === 'active').map(membership => (
                    <option key={membership.hospital_id} value={membership.hospital_id}>
                      {membership.hospital_name} · {membership.role}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {user.role !== 'patient' && shift && (
              <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-800 bg-slate-900 px-3 py-2">
                <span className="text-xs text-slate-300">
                  {shift.status === 'off_duty' ? 'Off duty' : shift.status === 'on_break' ? 'On break' : 'On duty'}
                  {' · '}{Number(shift.hours_worked || 0).toFixed(2)} h
                </span>
                {!shift.active ? (
                  <button type="button" className="rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white"
                    onClick={() => void updateShift('start')}>Start shift</button>
                ) : (
                  <>
                    {shift.status === 'on_break' ? (
                      <button type="button" className="rounded-lg border border-cyan-700 px-3 py-1.5 text-xs font-semibold text-cyan-200"
                        onClick={() => void updateShift('resume')}>Resume</button>
                    ) : (
                      <button type="button" className="rounded-lg border border-amber-700 px-3 py-1.5 text-xs font-semibold text-amber-200"
                        onClick={() => void updateShift('break')}>Break</button>
                    )}
                    <button type="button" className="rounded-lg border border-rose-800 px-3 py-1.5 text-xs font-semibold text-rose-200"
                      onClick={() => void updateShift('end')}>End shift</button>
                  </>
                )}
              </div>
            )}

            <div className="hidden sm:flex flex-col text-right">
              <span className="text-sm font-semibold text-white">{user.full_name}</span>
              <span className="text-xs text-slate-400">{user.email}</span>
            </div>

            <button
              onClick={onLogout}
              className="rounded-xl border border-slate-700 bg-slate-900/80 px-3.5 py-2 text-xs font-semibold text-slate-300 hover:bg-slate-800 hover:text-white transition shadow-sm"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>

      {/* Main Workspace Area */}
      <main className="mx-auto w-full min-w-0 max-w-[1720px] flex-1 space-y-6 overflow-x-clip px-3 py-4 sm:px-6 sm:py-6 lg:px-8">
        <section
          className="clinical-scene"
          aria-label="Interactive clinical workspace overview"
          onPointerMove={event => {
            if (!sceneRef.current) return;
            const bounds = event.currentTarget.getBoundingClientRect();
            const x = (event.clientX - bounds.left) / bounds.width - 0.5;
            const y = (event.clientY - bounds.top) / bounds.height - 0.5;
            sceneRef.current.style.setProperty('--tilt-x', `${y * -5}deg`);
            sceneRef.current.style.setProperty('--tilt-y', `${x * 7}deg`);
          }}
          onPointerLeave={() => {
            sceneRef.current?.style.setProperty('--tilt-x', '0deg');
            sceneRef.current?.style.setProperty('--tilt-y', '0deg');
          }}
        >
          <div className="clinical-scene__surface" ref={sceneRef}>
            <div className="clinical-scene__copy">
              <span className="clinical-scene__eyebrow"><span /> HEALTHCARE WORKSPACE</span>
              <h2>Care, connected.</h2>
              <p>
                A clearer view of the people, decisions, and next steps moving through your care journey.
              </p>
              <div className="clinical-scene__metrics">
                <span><strong>{user.role === 'patient' ? encounters.length : queue.length}</strong>{user.role === 'patient' ? 'your visits' : 'active cases'}</span>
                <span><strong>{orders.length}</strong>{user.role === 'pharmacy' ? 'prescriptions' : user.role === 'lab' ? 'test requests' : 'care orders'}</span>
              </div>
            </div>
            <div className="clinical-scene__visual" aria-hidden="true">
              <div className="clinical-scene__orbit clinical-scene__orbit--outer" />
              <div className="clinical-scene__orbit clinical-scene__orbit--inner" />
              <div className="clinical-scene__orb">
                <div className="clinical-scene__orb-glow" />
                <HeartPulse className="clinical-scene__pulse-icon" />
              </div>
              <span className="clinical-scene__node clinical-scene__node--top" />
              <span className="clinical-scene__node clinical-scene__node--bottom" />
            </div>
            <span className="clinical-scene__hint">MOVE TO EXPLORE <span>↗</span></span>
          </div>
        </section>

        {/* Banner Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800/80 bg-slate-900/60 px-4 py-2.5 backdrop-blur-sm">
          <div className="flex items-center gap-2 text-xs text-amber-300">
            <span className="flex h-2 w-2 rounded-full bg-amber-400 animate-pulse" />
            <span>Local Clinical Decision-Support Demonstration Prototype · Royal College NEWS2 Rules</span>
          </div>
          <button
            onClick={refresh}
            disabled={loading}
            className="flex items-center gap-1.5 text-xs font-semibold text-cyan-400 hover:text-cyan-300 transition disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Refreshing System…' : 'Refresh Telemetry'}
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="flex items-center gap-3 rounded-2xl border border-red-800 bg-red-950/40 p-4 text-sm text-red-200 shadow-md"
          >
            <AlertTriangle className="h-5 w-5 text-red-400 flex-shrink-0" />
            <span>{error}</span>
          </div>
        )}
        {notice && (
          <div
            role="status"
            className="flex items-center gap-3 rounded-2xl border border-emerald-800 bg-emerald-950/40 p-4 text-sm text-emerald-200 shadow-md"
          >
            <CheckCircle2 className="h-5 w-5 text-emerald-400 flex-shrink-0" />
            <span>{notice}</span>
          </div>
        )}

        <section className={`${cardClass} flex flex-wrap items-end gap-3`}>
          <div className="min-w-64 flex-1">
            <h2 className="text-sm font-bold text-white">Join another hospital</h2>
            <p className="mt-1 text-xs text-slate-400">Use an invitation token from that hospital administrator to add another staff membership.</p>
          </div>
          <input className={inputClass} value={existingInvitationToken}
            onChange={event => setExistingInvitationToken(event.target.value)} placeholder="Invitation token" />
          <button disabled={!existingInvitationToken.trim()} className={btnClass}
            onClick={() => run(async () => {
              const accepted = await apiRequest<{ status: string; hospital_id: string }>(
                '/api/auth/accept-invitation/existing',
                'POST',
                { token: existingInvitationToken },
              );
              setExistingInvitationToken('');
              await onSwitchHospital(accepted.status === 'active' ? accepted.hospital_id : user.hospital_id || '');
              setNotice(accepted.status === 'active'
                ? 'Hospital membership added.'
                : 'Invitation accepted. Wait for the hospital administrator to approve your membership.');
            })}>
            Accept staff invitation
          </button>
        </section>

        {/* Hospital-scoped clinical worklist */}
        {['doctor', 'nurse', 'admin', 'reception'].includes(user.role) && (
          <div className="flex items-center justify-between border-b border-slate-800/80 pb-4">
            <h2 className="text-sm font-semibold text-slate-200">Emergency worklist · {user.hospital_name}</h2>
            <span className="rounded-full border border-emerald-800 px-2.5 py-1 text-[11px] text-emerald-300">
              Hospital-scoped records
            </span>
          </div>
        )}

        {/* Worklist with Full-Screen Responsive Grid */}
        {['doctor', 'nurse', 'admin', 'reception'].includes(user.role) && (
          <div className="space-y-6">
            
            {/* Top Operational KPI Cards */}
            <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
              {/* Card 1: Waiting Queue */}
              <div className="rounded-2xl border border-slate-800 bg-slate-900/90 p-5 shadow-xl backdrop-blur-sm hover:border-slate-700 transition">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
                    Total Patients Waiting
                  </span>
                  <div className="rounded-xl bg-cyan-500/10 p-2 text-cyan-400 border border-cyan-500/20">
                    <Users className="h-5 w-5" />
                  </div>
                </div>
                <div className="mt-3 flex items-baseline gap-2">
                  <span className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
                    {totalWaitingCount}
                  </span>
                  <span className="text-xs text-slate-400 font-medium">in queue</span>
                </div>
                <div className="mt-2 text-xs text-slate-400 flex items-center gap-1.5">
                  <span className="h-1.5 w-1.5 rounded-full bg-cyan-400" />
                  <span>Dynamic anti-starvation active</span>
                </div>
              </div>

              {/* Card 2: Acute & High Urgency */}
              <div className="rounded-2xl border border-slate-800 bg-slate-900/90 p-5 shadow-xl backdrop-blur-sm hover:border-slate-700 transition">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
                    Emergency Acuity (ESI 1-2)
                  </span>
                  <div className="rounded-xl bg-rose-500/10 p-2 text-rose-400 border border-rose-500/20">
                    <AlertTriangle className="h-5 w-5" />
                  </div>
                </div>
                <div className="mt-3 flex items-baseline gap-2">
                  <span className="text-3xl sm:text-4xl font-extrabold text-rose-400 tracking-tight">
                    {emergencyCount}
                  </span>
                  <span className="text-xs text-slate-400 font-medium">priority cases</span>
                </div>
                <div className="mt-2 text-xs text-slate-400 flex items-center gap-1.5">
                  <span className="h-1.5 w-1.5 rounded-full bg-rose-500 animate-pulse" />
                  <span>Requires immediate clinical bedside review</span>
                </div>
              </div>

              {/* Card 3: Doctor Coverage */}
              <div className="rounded-2xl border border-slate-800 bg-slate-900/90 p-5 shadow-xl backdrop-blur-sm hover:border-slate-700 transition">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
                    Clinicians On Duty
                  </span>
                  <div className="rounded-xl bg-emerald-500/10 p-2 text-emerald-400 border border-emerald-500/20">
                    <Stethoscope className="h-5 w-5" />
                  </div>
                </div>
                <div className="mt-3 flex items-baseline gap-2">
                  <span className="text-3xl sm:text-4xl font-extrabold text-emerald-400 tracking-tight">
                    {availableDoctorsCount}
                  </span>
                  <span className="text-xs text-slate-400 font-medium">
                    available / {doctors.length} on roster
                  </span>
                </div>
                <div className="mt-2 text-xs text-slate-400 flex items-center gap-1.5">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                  <span>Roster active & receiving dispatches</span>
                </div>
              </div>

              {/* Card 4: Average Wait */}
              <div className="rounded-2xl border border-slate-800 bg-slate-900/90 p-5 shadow-xl backdrop-blur-sm hover:border-slate-700 transition">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
                    Average Predicted Wait
                  </span>
                  <div className="rounded-xl bg-blue-500/10 p-2 text-blue-400 border border-blue-500/20">
                    <Clock className="h-5 w-5" />
                  </div>
                </div>
                <div className="mt-3 flex items-baseline gap-2">
                  <span className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
                    {avgWaitTime}
                  </span>
                  <span className="text-xs text-slate-400 font-medium">minutes</span>
                </div>
                <div className="mt-2 text-xs text-slate-400 flex items-center gap-1.5">
                  <span className="h-1.5 w-1.5 rounded-full bg-blue-400" />
                  <span>Calculated from active throughput</span>
                </div>
              </div>
            </section>

            {/* Main 2-Column Responsive Dashboard Body */}
            <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
              
              {/* Left Column (8 cols): Queue & Patient Medical Charts */}
              <div className="xl:col-span-8 space-y-6">
                
                {/* Patient Queue Card */}
                <section className={cardClass}>
                  {/* Queue Header & Filters */}
                  <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800/80 pb-5">
                    <div>
                      <div className="flex items-center gap-2">
                        <h2 className="text-xl font-bold text-white tracking-tight">
                          {user.role === 'admin' ? 'Administrative ED Queue' : 'Active Patient Queue'}
                        </h2>
                        <span className="rounded-full bg-cyan-950 border border-cyan-800 px-2.5 py-0.5 text-xs font-mono font-bold text-cyan-300">
                          {filteredQueue.length} {filteredQueue.length === 1 ? 'Patient' : 'Patients'}
                        </span>
                      </div>
                      <p className="mt-1 text-xs sm:text-sm text-slate-400">
                        Sorted by dynamic triage severity score with aging anti-starvation delay
                      </p>
                    </div>

                    {/* Filter Pills */}
                    <div className="flex flex-wrap items-center gap-1.5 bg-slate-950 p-1 rounded-xl border border-slate-800">
                      {[
                        { label: 'All', val: 'all' },
                        { label: 'ESI 1', val: '1' },
                        { label: 'ESI 2', val: '2' },
                        { label: 'ESI 3', val: '3' },
                        { label: 'ESI 4', val: '4' },
                        { label: 'ESI 5', val: '5' },
                      ].map(f => (
                        <button
                          key={f.val}
                          type="button"
                          onClick={() => setUrgencyFilter(f.val)}
                          className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                            urgencyFilter === f.val
                              ? 'bg-cyan-700 text-white'
                              : 'text-slate-400 hover:text-white'
                          }`}
                        >
                          {f.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Search Bar */}
                  <div className="my-4 relative">
                    <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-500" />
                    <input
                      type="text"
                      value={queueSearch}
                      onChange={e => setQueueSearch(e.target.value)}
                      placeholder="Search queue by patient name, record number, complaint, or symptoms…"
                      className="w-full rounded-xl border border-slate-800 bg-slate-950 pl-10 pr-4 py-2 text-sm text-white placeholder:text-slate-600 focus:outline-none focus:border-cyan-500 transition"
                    />
                  </div>

                  {/* Queue Items List */}
                  <div className="space-y-3.5">
                    {filteredQueue.map(enc => {
                      const badge = getUrgencyBadge(enc.esi_level);
                      const isSelected = selected?.id === enc.id;
                      return (
                        <article
                          key={enc.id}
                          className={`rounded-2xl border p-4 sm:p-5 transition ${
                            isSelected
                              ? 'border-cyan-500/70 bg-cyan-950/20 shadow-lg shadow-cyan-950/40 ring-1 ring-cyan-500/50'
                              : 'border-slate-800/80 bg-slate-950/80 hover:border-slate-700 hover:bg-slate-950'
                          }`}
                        >
                          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                            <div className="space-y-1.5 flex-1">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-base sm:text-lg font-bold text-white">
                                  {enc.patient?.full_name || `Patient ${enc.patient_number}`}
                                </span>
                                <span className="font-mono text-xs text-slate-400">
                                  ({enc.patient_number})
                                </span>
                                <span
                                  className={`rounded-lg border px-2.5 py-0.5 text-xs font-semibold ${badge.bg}`}
                                >
                                  {badge.label}
                                </span>
                                <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-[11px] font-medium text-slate-300">
                                  Status: {enc.status}
                                </span>
                              </div>

                              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
                                <span>
                                  Specialty:{' '}
                                  <strong className="text-slate-200">
                                    {enc.selected_specialty || 'General Emergency'}
                                  </strong>
                                </span>
                                <span>
                                  Priority Score:{' '}
                                  <strong className="text-cyan-300 font-mono">
                                    {enc.queue_priority ?? enc.priority_score ?? '--'}
                                  </strong>
                                </span>
                                <span>
                                  Wait Estimate:{' '}
                                  <strong className="text-slate-200">
                                    {enc.estimated_wait_min == null
                                      ? 'Calculating…'
                                      : `~${enc.estimated_wait_min} min`}
                                  </strong>
                                </span>
                                {enc.assigned_doctor && (
                                  <span>
                                    Assigned Clinician:{' '}
                                    <strong className="text-emerald-400">
                                      {enc.assigned_doctor.name}
                                    </strong>
                                  </span>
                                )}
                              </div>

                              {enc.symptoms && (
                                <div className="mt-2 rounded-xl bg-slate-900/80 p-3 border border-slate-800/60 text-xs">
                                  <p className="text-slate-200">
                                    <strong className="text-slate-400">Chief Complaint:</strong>{' '}
                                    {enc.symptoms.chief_complaint}
                                  </p>
                                  {enc.symptoms.symptoms?.length > 0 && (
                                    <p className="mt-1 text-slate-400">
                                      <strong>Symptoms:</strong>{' '}
                                      {enc.symptoms.symptoms.join(', ')}
                                    </p>
                                  )}
                                </div>
                              )}
                            </div>

                            {/* Action Buttons */}
                            <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
                              {user.role === 'doctor' && (
                                <>
                                  <button
                                    className="rounded-xl bg-cyan-700 hover:bg-cyan-600 px-3.5 py-2 text-xs font-semibold text-white transition shadow-sm"
                                    onClick={() =>
                                      run(async () => {
                                        await apiRequest(`/api/clinic/encounters/${enc.id}/claim`, 'POST', {});
                                        await refresh();
                                      })
                                    }
                                  >
                                    Claim Case
                                  </button>
                                  <button
                                    className="rounded-xl bg-emerald-700 hover:bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white transition shadow-sm"
                                    onClick={() =>
                                      run(async () => {
                                        await apiRequest(`/api/clinic/encounters/${enc.id}/attend`, 'POST', {});
                                        await refresh();
                                      })
                                    }
                                  >
                                    Mark Attended
                                  </button>
                                  <button
                                    className="rounded-xl border border-slate-700 hover:bg-slate-800 px-3 py-2 text-xs font-semibold text-amber-300 transition"
                                    onClick={() =>
                                      run(async () => {
                                        await apiRequest(`/api/clinic/encounters/${enc.id}/no-show`, 'POST', {});
                                        await refresh();
                                      })
                                    }
                                  >
                                    No-Show
                                  </button>
                                </>
                              )}

                              {(user.role === 'doctor' || user.role === 'nurse') && (
                                <button
                                  className="rounded-xl border border-cyan-500/50 bg-cyan-950/30 hover:bg-cyan-900/40 px-3.5 py-2 text-xs font-semibold text-cyan-300 transition"
                                  onClick={() => {
                                    selectedQueueEncounter(enc);
                                    loadHistory(enc.patient_id);
                                  }}
                                >
                                  Open Chart
                                </button>
                              )}

                              {(user.role === 'reception' || user.role === 'admin') && (
                                <button
                                  className="rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3.5 py-2 text-xs font-semibold text-slate-200 transition"
                                  onClick={() => selectedQueueEncounter(enc)}
                                >
                                  {isSelected ? 'Viewing' : 'Details'}
                                </button>
                              )}
                            </div>
                          </div>

                          {/* Admin Reassignment & Priority Override */}
                          {user.role === 'admin' && isSelected && (
                            <div className="mt-4 grid gap-3 border-t border-slate-800/80 pt-4 md:grid-cols-3">
                              <div>
                                <label className="text-xs text-slate-400 block mb-1">
                                  New Priority Score (0–100)
                                </label>
                                <input
                                  className={inputClass}
                                  value={priorityInput}
                                  onChange={e => setPriorityInput(e.target.value)}
                                />
                              </div>
                              <div>
                                <label className="text-xs text-slate-400 block mb-1">
                                  Override Reason
                                </label>
                                <input
                                  className={inputClass}
                                  value={priorityReason}
                                  onChange={e => setPriorityReason(e.target.value)}
                                  placeholder="Clinical justification"
                                />
                              </div>
                              <button
                                className={`${btnClass} self-end`}
                                onClick={() =>
                                  run(async () => {
                                    await apiRequest(`/api/clinic/encounters/${enc.id}/priority`, 'POST', {
                                      priority_score: Number(priorityInput),
                                      reason: priorityReason || 'Administrative priority update',
                                    });
                                    await refresh();
                                  })
                                }
                              >
                                Apply Priority
                              </button>

                              <div>
                                <label className="text-xs text-slate-400 block mb-1">
                                  Reassign Doctor
                                </label>
                                <select
                                  className={`${inputClass} text-base`}
                                  value={assignId}
                                  onChange={e => setAssignId(e.target.value)}
                                >
                                  <option value="">Select active doctor</option>
                                  {doctors.map(d => (
                                    <option key={d.id} value={d.id}>
                                      {d.name} · {d.specialty} ({d.status})
                                    </option>
                                  ))}
                                </select>
                              </div>
                              <div>
                                <label className="text-xs text-slate-400 block mb-1">
                                  Reassignment Justification
                                </label>
                                <input
                                  className={inputClass}
                                  value={assignReason}
                                  onChange={e => setAssignReason(e.target.value)}
                                />
                              </div>
                              <button
                                className={`${btnClass} self-end`}
                                onClick={() =>
                                  run(async () => {
                                    await apiRequest(`/api/clinic/encounters/${enc.id}/assign`, 'POST', {
                                      doctor_id: assignId,
                                      reason: assignReason,
                                    });
                                    await refresh();
                                  })
                                }
                              >
                                Reassign Provider
                              </button>
                            </div>
                          )}
                        </article>
                      );
                    })}

                    {!filteredQueue.length && (
                      <div className="rounded-2xl border border-slate-800/80 bg-slate-950 p-8 text-center text-slate-400">
                        <Users className="mx-auto h-8 w-8 text-slate-600 mb-2" />
                        <p className="text-base font-semibold text-slate-300">
                          No encounters matching the selected filter.
                        </p>
                        <p className="text-xs text-slate-500 mt-1">
                          Queue updates automatically in real-time as patients are triaged.
                        </p>
                      </div>
                    )}
                  </div>
                </section>

                {/* Medical Record Chart Detail View */}
                {selected && user.role === 'reception' && (
                  <section className={cardClass} aria-live="polite">
                    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-4">
                      <div>
                        <p className="text-xs font-semibold uppercase tracking-wider text-cyan-300">Reception details</p>
                        <h2 className="mt-1 text-xl font-bold text-white">
                          {selected.patient?.full_name || 'Patient'} · {selected.patient_number}
                        </h2>
                        <p className="mt-1 text-sm text-slate-400">
                          {selected.patient?.age != null
                            ? `${selected.patient.age === 0 && selected.patient.age_months != null
                              ? `${selected.patient.age_months} months`
                              : `${selected.patient.age} years`}`
                            : 'Age not recorded'}
                          {selected.patient?.gender ? ` · ${selected.patient.gender}` : ''}
                        </p>
                      </div>
                      <button type="button" className="rounded-xl border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:text-white"
                        onClick={() => setSelected(null)}>Close details</button>
                    </div>
                    <dl className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                      {[
                        ['Encounter status', selected.status],
                        ['Arrival', new Date(selected.created_at).toLocaleString()],
                        ['Acuity', `ESI ${selected.esi_level}`],
                        ['Specialty', selected.selected_specialty || 'General Emergency'],
                        ['Assigned clinician', selected.assigned_doctor?.name || 'Awaiting assignment'],
                        ['Estimated wait', selected.estimated_wait_min == null ? 'Unavailable' : `About ${selected.estimated_wait_min} min`],
                      ].map(([label, value]) => (
                        <div key={label} className="rounded-xl border border-slate-800 bg-slate-950 p-3">
                          <dt className="text-xs text-slate-400">{label}</dt>
                          <dd className="mt-1 break-words text-sm font-medium text-slate-100">{value}</dd>
                        </div>
                      ))}
                    </dl>
                    <p className="mt-3 text-xs text-slate-500">
                      Clinical history and notes are available only to the patient’s authorized care team.
                    </p>
                  </section>
                )}

                {historyLoading && ['doctor', 'nurse'].includes(user.role) && (
                  <section className={cardClass} role="status">Loading the patient chart…</section>
                )}

                {selected && history && ['doctor', 'nurse', 'patient'].includes(user.role) && (
                  <section className={cardClass}>
                    <div className="flex items-center justify-between border-b border-slate-800/80 pb-4">
                      <div>
                        <h2 className="text-lg font-bold text-white flex items-center gap-2">
                          <FileText className="h-5 w-5 text-cyan-400" />
                          Electronic Health Record: {history.profile?.full_name}
                        </h2>
                        <p className="mt-1 text-sm text-slate-400">
                          Patient {history.patient_number} · Age {history.profile?.age} · Gender{' '}
                          {history.profile?.gender}
                        </p>
                      </div>
                      <button
                        className="rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-1.5 text-xs text-slate-400 hover:text-white"
                        onClick={() => {
                          setHistory(null);
                          setSelected(null);
                        }}
                      >
                        Close Chart
                      </button>
                    </div>

                    <div className="mt-4 space-y-4">
                      <div>
                        <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-400 mb-2">
                          Clinical Progress Notes
                        </h3>
                        <div className="space-y-2">
                          {history.records.map((r: Row) => (
                            <article key={r.id} className="rounded-xl border border-slate-800 bg-slate-950 p-4 sm:p-5">
                              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                                <span className="rounded-full border border-cyan-900 bg-cyan-950/50 px-3 py-1 text-xs font-semibold text-cyan-200">
                                  {readableRecordType(r.type)}
                                </span>
                                <time className="text-xs text-slate-400">
                                  {new Date(r.created_at).toLocaleString()}
                                </time>
                              </div>
                              <dl className="mt-3 grid gap-3 sm:grid-cols-2">
                                {Object.entries(r.body || {}).map(([key, value]) => (
                                  <div key={key} className="min-w-0 rounded-lg border border-slate-800/80 bg-slate-900/70 p-3">
                                    <dt className="mb-1 text-xs font-semibold text-slate-400">{recordFieldLabel(key)}</dt>
                                    <dd className="break-words text-sm leading-relaxed text-slate-100">{recordValue(value)}</dd>
                                  </div>
                                ))}
                              </dl>
                            </article>
                          ))}
                          {!history.records?.length && (
                            <p className="text-xs text-slate-500">No previous progress notes recorded.</p>
                          )}
                        </div>
                      </div>

                      {history.observations?.length > 0 && (
                        <div>
                          <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-cyan-400">
                            Observation history
                          </h3>
                          <div className="grid gap-3 lg:grid-cols-2">
                            {history.observations.map((observation: Row) => (
                              <article key={observation.id} className="rounded-xl border border-slate-800 bg-slate-950 p-4">
                                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                                  <time className="text-xs text-slate-400">{new Date(observation.created_at).toLocaleString()}</time>
                                  {observation.news2 != null && (
                                    <span className="rounded-full border border-amber-900 bg-amber-950/40 px-2.5 py-1 text-xs text-amber-200">
                                      NEWS2 {observation.news2}
                                    </span>
                                  )}
                                </div>
                                {recordValue(observation.vitals)}
                              </article>
                            ))}
                          </div>
                        </div>
                      )}

                      {history.orders?.length > 0 && (
                        <div>
                          <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-cyan-400">
                            Clinical orders & results
                          </h3>
                          <div className="space-y-2">
                            {history.orders.map((order: Row) => (
                              <article key={order.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950 p-4">
                                <div className="min-w-0">
                                  <p className="font-semibold text-slate-100">
                                    {order.kind === 'test' ? 'Diagnostic test' : order.kind === 'medication' ? 'Medication' : 'Clinical advice'}
                                    {' · '}{order.details?.test || order.details?.medicine || order.details?.title || 'Order'}
                                  </p>
                                  <p className="mt-1 text-xs text-slate-400">
                                    {readableRecordType(order.status)} · {new Date(order.created_at).toLocaleString()}
                                  </p>
                                </div>
                                {order.result?.attachment && (
                                  <button type="button" className="rounded-lg border border-cyan-800 px-3 py-2 text-xs font-semibold text-cyan-200"
                                    onClick={() => void downloadOrderAttachment(order.id, order.result.attachment.filename)}>
                                    Download {order.result.attachment.filename}
                                  </button>
                                )}
                              </article>
                            ))}
                          </div>
                        </div>
                      )}

                      <div>
                        <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-400 mb-2">
                          Prior Emergency Encounters
                        </h3>
                        <div className="space-y-2">
                          {history.encounters.map((e: Row) => (
                            <div
                              key={e.id}
                              className="grid gap-2 rounded-xl border border-slate-800 bg-slate-950 p-3 text-sm sm:grid-cols-[1fr_auto]"
                            >
                              <span className="text-slate-200">
                                {new Date(e.created_at).toLocaleString()} · ESI {e.esi_level} · {readableRecordType(e.status)}
                              </span>
                              <span className="break-words text-slate-400">{e.symptoms?.chief_complaint || 'Complaint not recorded'}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  </section>
                )}

                {/* Clinical Orders & Documentation for Doctors */}
                {user.role === 'doctor' && selected && (
                  <section className={cardClass}>
                    <h2 className="text-lg font-bold text-white flex items-center gap-2 mb-3">
                      <Stethoscope className="h-5 w-5 text-cyan-400" />
                      Physician Order & Documentation · {selected.patient_number}
                    </h2>
                    <div className="grid gap-4 md:grid-cols-2">
                      <div>
                        <label className="text-xs font-semibold text-slate-300 block mb-1">
                          Order Category
                        </label>
                        <select
                          className={inputClass}
                          value={orderKind}
                          onChange={e => {
                            setOrderKind(e.target.value);
                            setOrderItems([createOrderItem(e.target.value)]);
                            setOrderDetails('');
                          }}
                        >
                          <option className="bg-slate-950 text-base" value="test">Diagnostic Lab / Imaging Test</option>
                          <option className="bg-slate-950 text-base" value="medication">Medication Prescription</option>
                          <option className="bg-slate-950 text-base" value="advice">Clinical Advice / Nursing Orders</option>
                        </select>
                      </div>

                      {orderKind === 'advice' ? (
                        <div>
                          <label className="text-xs font-semibold text-slate-300 block mb-1">Advice Directive</label>
                          <input
                            className={inputClass}
                            value={orderItems[0]?.title || ''}
                            onChange={event => updateOrderItem(0, 'title', event.target.value)}
                            placeholder="Directive title"
                          />
                        </div>
                      ) : (
                        <div className="md:col-span-2 space-y-3">
                          {orderItems.map((item, index) => (
                            <article key={index} className="grid gap-3 rounded-xl border border-slate-800 bg-slate-950/70 p-3 sm:grid-cols-2">
                              <div className={orderKind === 'medication' ? 'sm:col-span-2' : ''}>
                                <label className="text-xs font-semibold text-slate-300 block mb-1">
                                  {orderKind === 'test' ? `Test ${index + 1}` : `Medicine ${index + 1}`}
                                </label>
                                <input
                                  className={inputClass}
                                  list={orderKind === 'test' ? 'common-diagnostic-tests' : undefined}
                                  value={orderKind === 'test' ? item.test : item.medicine}
                                  onChange={event => updateOrderItem(index, orderKind === 'test' ? 'test' : 'medicine', event.target.value)}
                                  placeholder={orderKind === 'test' ? 'Enter a test or choose a common test' : 'Medicine name and strength'}
                                />
                              </div>
                              {orderKind === 'medication' && [
                                { key: 'dose', label: 'Dose', placeholder: 'e.g. 1 tablet / 500 mg', required: true },
                                { key: 'route', label: 'Route', placeholder: 'e.g. oral', required: true },
                                { key: 'frequency', label: 'Frequency', placeholder: 'e.g. twice daily', required: true },
                                { key: 'duration', label: 'Duration', placeholder: 'e.g. 5 days', required: true },
                                { key: 'quantity', label: 'Quantity', placeholder: 'e.g. 10', required: false },
                              ].map(field => (
                                <div key={field.key}>
                                  <label className="text-xs font-semibold text-slate-300 block mb-1">{field.label}</label>
                                  <input
                                    className={inputClass}
                                    value={item[field.key] || ''}
                                    onChange={event => updateOrderItem(index, field.key, event.target.value)}
                                    placeholder={field.placeholder}
                                    required={field.required}
                                  />
                                </div>
                              ))}
                              {orderItems.length > 1 && (
                                <button
                                  type="button"
                                  className="inline-flex items-center gap-1 self-center justify-self-start rounded-lg px-2 py-1 text-xs text-rose-300 hover:bg-rose-950/50"
                                  onClick={() => removeOrderItem(index)}
                                >
                                  <Trash2 className="h-3.5 w-3.5" /> Remove item
                                </button>
                              )}
                            </article>
                          ))}
                          {orderKind === 'test' && (
                            <datalist id="common-diagnostic-tests">
                              <option value="CBC (Complete Blood Count)" />
                              <option value="Comprehensive Metabolic Panel (CMP)" />
                              <option value="Cardiac Troponin I / T" />
                              <option value="12-Lead Electrocardiogram (ECG)" />
                              <option value="Chest Radiograph (X-Ray)" />
                              <option value="Point-of-Care Blood Glucose" />
                              <option value="Respiratory Viral Panel (RVP)" />
                              <option value="Urinalysis with Microscopy" />
                            </datalist>
                          )}
                          <button
                            type="button"
                            className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-800 px-3 py-2 text-xs font-semibold text-cyan-300 hover:bg-cyan-950/40"
                            onClick={addOrderItem}
                          >
                            <Plus className="h-3.5 w-3.5" />
                            Add another {orderKind === 'test' ? 'test' : 'medicine'}
                          </button>
                        </div>
                      )}

                      <div className="md:col-span-2">
                        <label className="text-xs font-semibold text-slate-300 block mb-1">
                          {orderKind === 'test' ? 'Instructions for all tests' : orderKind === 'medication' ? 'Additional prescription instructions' : 'Clinical instructions'}
                        </label>
                        <textarea
                          className={inputClass}
                          rows={2}
                          value={orderDetails}
                          onChange={e => setOrderDetails(e.target.value)}
                          placeholder="Specific dosage, timing, or urgent instructions"
                        />
                      </div>

                      <button
                        className={`${btnClass} md:col-span-2`}
                        onClick={() =>
                          run(async () => {
                            if (orderKind === 'test' && orderItems.some(item => !item.test?.trim())) {
                              throw new Error('Enter a name for every test in this order.');
                            }
                            if (orderKind === 'medication' && orderItems.some(item =>
                              ['medicine', 'dose', 'route', 'frequency', 'duration'].some(field => !item[field]?.trim())
                            )) {
                              throw new Error('Complete the medicine, dose, route, frequency, and duration for every prescription item.');
                            }
                            const submittedCount = orderKind === 'advice' ? 1 : orderItems.length;
                            if (orderKind === 'advice') {
                              await apiRequest(`/api/clinic/encounters/${selected.id}/orders`, 'POST', {
                                kind: orderKind,
                                encounter_id: selected.id,
                                details: { title: orderItems[0]?.title, instructions: orderDetails },
                              });
                            } else {
                              await apiRequest(`/api/clinic/encounters/${selected.id}/orders/batch`, 'POST', {
                                kind: orderKind,
                                items: orderItems,
                                instructions: orderDetails,
                              });
                            }
                            setNotice(`${submittedCount} ${orderKind === 'test' ? 'test' : orderKind === 'medication' ? 'medicine' : 'advice order'}${submittedCount === 1 ? '' : 's'} recorded and available to the patient and hospital worklist.`);
                            setOrderItems([createOrderItem(orderKind)]);
                            setOrderDetails('');
                            await refresh();
                          })
                        }
                      >
                        Submit {orderItems.length > 1 ? `${orderItems.length} Items` : 'Order'}
                      </button>
                      <p className="md:col-span-2 -mt-2 text-xs text-slate-400">
                        Add multiple tests or medicines to one order batch. Each item remains separately trackable. Once assigned or claimed, order without marking the patient as attended.
                      </p>

                      <div className="md:col-span-2 border-t border-slate-800 pt-4">
                        <label className="text-xs font-semibold text-slate-300 block mb-1">
                          Clinical Progress Note
                        </label>
                        <textarea
                          className={inputClass}
                          rows={3}
                          value={note}
                          onChange={e => setNote(e.target.value)}
                          placeholder="Clinician assessment, findings, and plan…"
                        />
                        <div className="mt-3 flex flex-wrap gap-2">
                          <button
                            className={btnClass}
                            onClick={() =>
                              run(async () => {
                                await apiRequest(`/api/clinic/patients/${selected.patient_id}/records`, 'POST', {
                                  record_type: 'progress_note',
                                  encounter_id: selected.id,
                                  body: { note },
                                });
                                setNote('');
                                setNotice('Progress note saved to chart.');
                                await refresh();
                              })
                            }
                          >
                            Save Note to Record
                          </button>
                          <button
                            className="rounded-xl border border-emerald-600 bg-emerald-950/40 hover:bg-emerald-900/50 px-4 py-2.5 text-sm font-semibold text-emerald-300 transition"
                            onClick={() =>
                              run(async () => {
                                await apiRequest(`/api/clinic/encounters/${selected.id}/complete`, 'POST', {});
                                setSelected(null);
                                setNotice('Encounter completed.');
                                await refresh();
                              })
                            }
                          >
                            Complete Consultation & Discharge
                          </button>
                        </div>
                      </div>
                    </div>
                  </section>
                )}

                {/* Vitals Observation for Nurses & Doctors */}
                {(user.role === 'doctor' || user.role === 'nurse') && selected && (
                  <section className={cardClass}>
                    <h2 className="text-lg font-bold text-white flex items-center gap-2 mb-3">
                      <HeartPulse className="h-5 w-5 text-rose-400" />
                      Bedside Repeat Vitals & NEWS2 Deterioration Check
                    </h2>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                      {observation &&
                        Object.entries(observation)
                          .filter(([k, v]) => typeof v === 'number')
                          .map(([key, value]) => (
                            <div key={key}>
                              <label className="text-xs font-medium capitalize text-slate-400 block mb-1">
                                {key.replaceAll('_', ' ')}
                              </label>
                              <input
                                className={inputClass}
                                type="number"
                                step="0.1"
                                value={value as number}
                                onChange={e =>
                                  setObservation((prev: Row | null) =>
                                    prev ? { ...prev, [key]: Number(e.target.value) } : prev
                                  )
                                }
                              />
                            </div>
                          ))}
                    </div>
                    <button
                      className={`${btnClass} mt-4`}
                      onClick={() =>
                        run(async () => {
                          if (!observation) return;
                          const result = await apiRequest<Row>(
                            `/api/clinic/encounters/${selected.id}/observations`,
                            'POST',
                            { vitals: observation }
                          );
                          setNotice(result.summary);
                          await refresh();
                        })
                      }
                    >
                      Save Observation & Re-evaluate Deterioration Trend
                    </button>
                  </section>
                )}

              </div>

              {/* Right Column (4 cols): Clinician Roster, Front Desk Intake, Payments, Alerts */}
              <div className="xl:col-span-4 space-y-6">
                
                {/* Clinician Roster Card (Visible to all staff so Reception & Nurses can see availability) */}
                <section className={cardClass}>
                  <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
                    <h2 className="text-base font-bold text-white flex items-center gap-2">
                      <Stethoscope className="h-4 w-4 text-cyan-400" />
                      Clinician Roster & Coverage
                    </h2>
                    <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs font-mono text-slate-300">
                      {doctors.length} Doctors
                    </span>
                  </div>

                  <div className="mt-3.5 space-y-2.5">
                    {doctors.map(d => {
                      const isAvailable = d.status === 'available';
                      const isOnBreak = d.status === 'on_break';
                      return (
                        <div
                          key={d.id}
                          className="flex items-center justify-between rounded-xl border border-slate-800/80 bg-slate-950 p-3 text-xs"
                        >
                          <div>
                            <p className="font-semibold text-slate-200 text-sm">{d.name}</p>
                            <p className="text-slate-400 mt-0.5">{d.specialty}</p>
                          </div>
                          <span
                            className={`rounded-lg px-2.5 py-1 font-semibold uppercase tracking-wider text-[10px] border ${
                              isAvailable
                                ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                                : isOnBreak
                                ? 'bg-amber-500/10 text-amber-400 border-amber-500/30'
                                : 'bg-slate-800 text-slate-400 border-slate-700'
                            }`}
                          >
                            {d.status}
                          </span>
                        </div>
                      );
                    })}

                    {!doctors.length && (
                      <p className="text-xs text-slate-500 py-2">
                        No doctors currently logged into this roster.
                      </p>
                    )}
                  </div>
                </section>

                {/* Front-Desk Walk-In Patient Intake & AI Triage (Staff Tool) */}
                {(user.role === 'reception' || user.role === 'nurse' || user.role === 'admin') && (
                  <section className={cardClass}>
                    <h2 className="text-base font-bold text-white flex items-center gap-2 mb-2">
                      <UserPlus className="h-4 w-4 text-cyan-400" />
                      Front-Desk Patient Registration
                    </h2>
                    <p className="text-xs text-slate-400 mb-3">
                      Patients can register themselves directly on the portal, or staff can triage walk-in arrivals into the emergency queue.
                    </p>
                    <div className="rounded-xl border border-slate-800 bg-slate-950 p-4 space-y-2.5 text-xs">
                      <div className="flex items-center justify-between text-slate-300">
                        <span>Intake Mode:</span>
                        <span className="text-cyan-400 font-semibold">Live Queue Dispatch</span>
                      </div>
                      <div className="flex items-center justify-between text-slate-300">
                        <span>Rule Engine:</span>
                        <span className="text-emerald-400 font-mono">NEWS2 Royal College Protocol</span>
                      </div>
                      <div className="flex items-center justify-between text-slate-300">
                        <span>Acuity Escalation:</span>
                        <span className="text-amber-400 font-mono">Anti-Starvation Active</span>
                      </div>
                    </div>
                  </section>
                )}

                {/* Fee and Payment Desk (For Reception & Admin) */}
                {(user.role === 'reception' || user.role === 'admin') && (
                  <section className={cardClass}>
                    <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
                      <h2 className="text-base font-bold text-white flex items-center gap-2">
                        <DollarSign className="h-4 w-4 text-emerald-400" />
                        Fee & Payment Desk
                      </h2>
                      <span className="text-[11px] text-amber-300 font-medium">Demo Mode</span>
                    </div>

                    {user.role === 'admin' && (
                      <div className="my-3 space-y-2 border-b border-slate-800/60 pb-3">
                        <label className="text-xs text-slate-400 block font-medium">Configure Demonstration Visit Fee</label>
                        <div className="flex gap-2">
                          <input
                            className={inputClass}
                            type="number"
                            min="0"
                            value={feeMinor}
                            onChange={e => setFeeMinor(e.target.value)}
                            placeholder="Amount in minor units"
                          />
                          <input
                            className={`${inputClass} w-28`}
                            maxLength={3}
                            value={feeCurrency}
                            onChange={e => setFeeCurrency(e.target.value.toUpperCase())}
                            placeholder="USD"
                          />
                        </div>
                        <button
                          className={`${btnClass} w-full mt-1.5`}
                          onClick={() =>
                            run(async () => {
                              const fee = await apiRequest<Row>('/api/clinic/settings/visit-fee', 'PUT', {
                                amount_minor: Number(feeMinor),
                                currency: feeCurrency,
                              });
                              setFees({ configured: true, ...fee });
                              setNotice('Demonstration fee configured.');
                            })
                          }
                        >
                          Save Fee Configuration
                        </button>
                      </div>
                    )}

                    <div className="mt-3 space-y-2">
                      {payments.map(p => (
                        <div
                          key={p.id}
                          className="flex items-center justify-between rounded-xl bg-slate-950 p-3 text-xs border border-slate-800"
                        >
                          <div>
                            <p className="font-semibold text-slate-200">
                              {p.amount_minor} {p.currency}
                            </p>
                            <p className="text-slate-400 font-mono text-[10px]">ID: {p.patient_id}</p>
                          </div>
                          <div className="flex items-center gap-1.5">
                            <span
                              className={`rounded-lg px-2 py-0.5 font-semibold text-[10px] ${
                                p.status === 'paid'
                                  ? 'bg-emerald-500/20 text-emerald-300'
                                  : 'bg-amber-500/20 text-amber-300'
                              }`}
                            >
                              {p.status}
                            </span>
                            {p.status === 'demo_unpaid' && (
                              <button
                                className="text-cyan-400 font-semibold ml-2 hover:underline"
                                onClick={() =>
                                  run(async () => {
                                    await apiRequest(`/api/clinic/payments/${p.id}/status`, 'POST', {
                                      status: 'paid',
                                      note: 'Reconciled at front desk',
                                    });
                                    await refresh();
                                  })
                                }
                              >
                                Mark Paid
                              </button>
                            )}
                          </div>
                        </div>
                      ))}

                      {!payments.length && (
                        <p className="text-xs text-slate-500 py-1">No payment transactions recorded yet.</p>
                      )}
                    </div>
                  </section>
                )}

                {/* Deterioration Alerts */}
                {['doctor', 'nurse', 'admin'].includes(user.role) && (
                  <section className={cardClass}>
                    <h2 className="text-base font-bold text-white flex items-center gap-2 mb-3">
                      <AlertOctagon className="h-4 w-4 text-rose-400" />
                      Active Deterioration Alerts
                    </h2>
                    <div className="space-y-2">
                      {alerts.map(a => (
                        <div
                          key={a.id}
                          className="flex items-center justify-between rounded-xl bg-slate-950 p-3 text-xs border border-rose-900/50"
                        >
                          <div>
                            <span className="font-bold text-rose-400 uppercase">{a.level}</span>
                            <p className="text-slate-200 mt-0.5">{a.summary}</p>
                          </div>
                          <button
                            className="rounded-lg bg-cyan-800 hover:bg-cyan-700 px-3 py-1 text-xs font-semibold text-white transition"
                            onClick={() =>
                              run(async () => {
                                await apiRequest(`/api/clinic/alerts/${a.id}/acknowledge`, 'POST', {});
                                await refresh();
                              })
                            }
                          >
                            Acknowledge
                          </button>
                        </div>
                      ))}
                      {!alerts.length && (
                        <p className="text-xs text-slate-500 py-1">All vitals stable. No open alerts.</p>
                      )}
                    </div>
                  </section>
                )}

                {/* Pending Staff Registrations for Admin */}
                {user.role === 'admin' && (
                  <section className={cardClass}>
                    <h2 className="text-base font-bold text-white flex items-center gap-2 mb-3">
                      <UserCheck className="h-4 w-4 text-cyan-400" />
                      Hospital staff management
                    </h2>
                    <div className="mb-4 grid gap-2 border-b border-slate-800 pb-4 sm:grid-cols-[1fr_auto_auto]">
                      <input className={inputClass} type="email" value={staffInviteEmail}
                        onChange={event => setStaffInviteEmail(event.target.value)} placeholder="staff@hospital.example" />
                      <select className={inputClass} value={staffInviteRole}
                        onChange={event => setStaffInviteRole(event.target.value)}>
                        <option value="doctor">Doctor</option>
                        <option value="nurse">Nurse</option>
                        <option value="reception">Reception</option>
                        <option value="lab">Laboratory</option>
                        <option value="pharmacy">Pharmacy</option>
                      </select>
                      <button className={btnClass} disabled={!staffInviteEmail.trim()}
                        onClick={() => run(async () => {
                          const invite = await apiRequest<{ token: string }>(
                            `/api/auth/platform/hospitals/${user.hospital_id}/invitations`,
                            'POST',
                            { email: staffInviteEmail, role: staffInviteRole },
                          );
                          setStaffInviteEmail('');
                          setStaffInviteToken(invite.token);
                          setNotice('Staff invitation created. Share the token securely.');
                        })}>
                        Invite staff
                      </button>
                      {staffInviteToken && (
                        <code className="break-all rounded-lg border border-amber-800 bg-amber-950/30 p-2 text-xs text-amber-100 sm:col-span-3">
                          Invitation token: {staffInviteToken}
                        </code>
                      )}
                    </div>
                    <div className="mb-4 space-y-2 border-b border-slate-800 pb-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="text-sm font-semibold text-slate-200">Hospital staff &amp; shift hours</h3>
                        <span className="text-xs text-slate-400">{staffRoster.length} members</span>
                      </div>
                      {staffRoster.map(member => (
                        <article key={member.id} className="grid gap-2 rounded-xl border border-slate-800 bg-slate-950 p-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-semibold text-slate-100">{member.full_name}</p>
                            <p className="mt-0.5 text-xs capitalize text-slate-400">
                              {member.role.replaceAll('_', ' ')}
                              {member.specialty ? ` · ${member.specialty}` : ''}
                              {' · '}{member.membership_status}
                            </p>
                          </div>
                          <div className="flex flex-wrap items-center gap-2 text-xs">
                            <span className={`rounded-full border px-2.5 py-1 font-semibold ${
                              member.on_duty
                                ? member.duty_status === 'on_break'
                                  ? 'border-amber-800 bg-amber-950/40 text-amber-200'
                                  : 'border-emerald-800 bg-emerald-950/40 text-emerald-200'
                                : 'border-slate-700 bg-slate-900 text-slate-400'
                            }`}>
                              {member.duty_status === 'on_break' ? 'On break' : member.on_duty ? 'On duty' : 'Off duty'}
                            </span>
                            <span className="text-slate-300">{Number(member.hours_worked || 0).toFixed(2)} h worked</span>
                          </div>
                        </article>
                      ))}
                      {!staffRoster.length && (
                        <p className="text-xs text-slate-500">No staff memberships are registered for this hospital.</p>
                      )}
                      <p className="text-xs text-slate-500">
                        Hours accrue only while a staff member has an active shift; breaks are excluded.
                      </p>
                    </div>
                    <div className="space-y-2.5">
                      {pendingStaff.map(s => (
                        <div
                          key={s.id}
                          className="flex items-center justify-between rounded-xl bg-slate-950 p-3 text-xs border border-slate-800"
                        >
                          <div>
                            <p className="font-semibold text-slate-200 text-sm">{s.full_name}</p>
                            <p className="text-slate-400">
                              {s.email} · <span className="text-cyan-300 font-medium">{s.role}</span>
                            </p>
                          </div>
                          <div className="flex gap-2">
                            <button
                              className="rounded-lg bg-emerald-700 hover:bg-emerald-600 px-3 py-1 text-xs font-semibold text-white"
                              onClick={() =>
                                run(async () => {
                                  await apiRequest(`/api/auth/staff/${s.id}/decision`, 'POST', {
                                    decision: 'approve',
                                  });
                                  await refresh();
                                })
                              }
                            >
                              Approve
                            </button>
                            <button
                              className="rounded-lg bg-red-800 hover:bg-red-700 px-3 py-1 text-xs font-semibold text-white"
                              onClick={() =>
                                run(async () => {
                                  await apiRequest(`/api/auth/staff/${s.id}/decision`, 'POST', {
                                    decision: 'reject',
                                  });
                                  await refresh();
                                })
                              }
                            >
                              Reject
                            </button>
                          </div>
                        </div>
                      ))}
                      {!pendingStaff.length && (
                        <p className="text-xs text-slate-500 py-1">No pending staff registrations.</p>
                      )}
                    </div>
                  </section>
                )}

                {user.role === 'admin' && (
                  <section className={cardClass}>
                    <h2 className="text-base font-bold text-white mb-2">Hospital extensions</h2>
                    <p className="text-xs text-slate-400 mb-3">
                      Store encrypted, hospital-specific configuration for future vetted integrations. This does not execute uploaded plugin code.
                    </p>
                    <div className="space-y-2">
                      <input className={inputClass} value={extensionKey}
                        onChange={event => setExtensionKey(event.target.value)}
                        placeholder="Extension key, e.g. local-lab" />
                      <textarea className={`${inputClass} min-h-24 font-mono`} value={extensionConfig}
                        onChange={event => setExtensionConfig(event.target.value)}
                        aria-label="Extension JSON configuration" />
                      <label className="flex items-center gap-2 text-xs text-slate-300">
                        <input type="checkbox" checked={extensionEnabled}
                          onChange={event => setExtensionEnabled(event.target.checked)} />
                        Enable extension configuration
                      </label>
                      <button className={btnClass} disabled={!extensionKey.trim()}
                        onClick={() => run(async () => {
                          const config = JSON.parse(extensionConfig);
                          if (!config || Array.isArray(config) || typeof config !== 'object') {
                            throw new Error('Extension configuration must be a JSON object.');
                          }
                          await apiRequest(`/api/clinic/settings/extensions/${encodeURIComponent(extensionKey)}`, 'PUT', {
                            enabled: extensionEnabled,
                            config,
                          });
                          setNotice('Hospital extension configuration saved.');
                          setExtensions(await apiRequest<Row[]>('/api/clinic/settings/extensions'));
                        })}>
                        Save extension settings
                      </button>
                      {extensions.map(extension => (
                        <div key={extension.key} className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-xs">
                          <span className="font-semibold text-cyan-300">{extension.key}</span>
                          <span className="ml-2 text-slate-400">{extension.enabled ? 'enabled' : 'disabled'}</span>
                        </div>
                      ))}
                    </div>
                  </section>
                )}

              </div>
            </div>

          </div>
        )}

        {/* Patient Portal View */}
        {user.role === 'patient' && (
          <div className="space-y-6">
            <section className={`${cardClass} flex flex-wrap items-end gap-3`}>
              <div className="min-w-64 flex-1">
                <h2 className="text-sm font-bold text-white">Link another hospital</h2>
                <p className="mt-1 text-xs text-slate-400">
                  Your patient identity can be used at more than one hospital. Clinical records remain separate by hospital.
                </p>
              </div>
              <select className={inputClass} value={joinHospitalId} onChange={event => setJoinHospitalId(event.target.value)}>
                <option value="">Select a hospital</option>
                {hospitalOptions
                  .filter(hospital => !user.memberships?.some(membership => membership.hospital_id === hospital.id))
                  .map(hospital => <option key={hospital.id} value={hospital.id}>{hospital.name}</option>)}
              </select>
              <button disabled={!joinHospitalId} className={btnClass}
                onClick={() => run(async () => {
                  await apiRequest('/api/auth/join-hospital', 'POST', { hospital_id: joinHospitalId });
                  await onSwitchHospital(joinHospitalId);
                  setNotice('Hospital linked. Records from other hospitals are not shared.');
                })}>
                Link hospital
              </button>
            </section>
            <section className={cardClass}>
              <h2 className="mb-1 text-xl font-bold text-white">My Prescriptions & Test Orders</h2>
              <p className="mb-4 text-xs text-slate-400">Items submitted together are grouped into one printable order.</p>
              <div className="space-y-3">
                {patientOrderGroups.map(group => {
                  const groupOrders = group.orders;
                  const order = groupOrders[0];
                  const label = order.kind === 'medication' ? 'Medication prescription' : order.kind === 'test' ? 'Diagnostic test order' : 'Clinical advice';
                  const itemLabel = order.kind === 'medication' ? 'medicine' : order.kind === 'test' ? 'test' : 'item';
                  return (
                  <article key={group.id} className="rounded-xl border border-slate-800 bg-slate-950 p-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <h3 className="font-semibold text-white">
                          {label}{groupOrders.length > 1 ? ` · ${groupOrders.length} ${itemLabel}s` : ''}
                        </h3>
                        <p className="mt-1 text-xs text-slate-400">
                          {order.kind} · {Array.from(new Set(groupOrders.map(item => item.status))).join(', ')} · {new Date(order.created_at).toLocaleString()}
                        </p>
                        <p className="mt-1 text-xs text-slate-400">Prescribed by {order.prescriber_name || 'Hospital clinician'}</p>
                        <div className="mt-3 space-y-3">
                          {groupOrders.map((item, index) => (
                            <div key={item.id} className="rounded-lg border border-slate-800/80 bg-slate-900/60 p-3">
                              <h4 className="mb-2 text-sm font-semibold text-cyan-200">
                                {groupOrders.length > 1 ? `${index + 1}. ` : ''}
                                {item.details?.medicine || item.details?.test || item.details?.title || label}
                              </h4>
                              <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
                                {Object.entries(item.details || {}).filter(([key]) => key !== 'bundle_id').map(([key, value]) => (
                                  <div key={key} className="flex gap-2">
                                    <dt className="capitalize text-slate-500">{key.replaceAll('_', ' ')}:</dt>
                                    <dd className="text-slate-200">{String(value || '—')}</dd>
                                  </div>
                                ))}
                              </dl>
                              {item.result?.attachment && (
                                <button
                                  type="button"
                                  className="mt-3 inline-flex items-center gap-2 rounded-lg border border-cyan-800 px-3 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-950/40"
                                  onClick={() => void downloadOrderAttachment(item.id, item.result.attachment.filename)}
                                >
                                  <Download className="h-3.5 w-3.5" />
                                  Download {item.result.attachment.filename}
                                </button>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <button
                          className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-700 px-3 py-2 text-xs font-semibold text-cyan-300 hover:bg-cyan-950/50"
                          onClick={() => {
                            const blob = new Blob([orderDocument(groupOrders, user.full_name, user.hospital_name || 'Hospital')], { type: 'text/html' });
                            const url = URL.createObjectURL(blob);
                            const link = document.createElement('a');
                            link.href = url;
                            link.download = `${order.kind}-order-${order.patient_number}.html`;
                            link.click();
                            window.setTimeout(() => URL.revokeObjectURL(url), 1000);
                          }}
                        >
                          <Download className="h-3.5 w-3.5" /> Download
                        </button>
                        <button
                          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-2 text-xs font-semibold text-slate-300 hover:bg-slate-800"
                          onClick={() => {
                            const printWindow = window.open('', '_blank');
                            if (!printWindow) {
                              setError('Allow pop-ups to print this order.');
                              return;
                            }
                            printWindow.document.open();
                            printWindow.document.write(orderDocument(groupOrders, user.full_name, user.hospital_name || 'Hospital'));
                            printWindow.document.close();
                            window.setTimeout(() => {
                              printWindow.focus();
                              printWindow.print();
                            }, 250);
                          }}
                        >
                          <Printer className="h-3.5 w-3.5" /> Print
                        </button>
                      </div>
                    </div>
                  </article>
                  );
                })}
                {!orders.length && <p className="text-sm text-slate-500">No prescriptions or test orders have been issued.</p>}
              </div>
            </section>

            <section className={cardClass}>
              <h2 className="mb-4 text-xl font-bold text-white">Describe Your Emergency Symptoms</h2>
              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <label className="text-xs font-semibold text-slate-300 block mb-1">
                    Primary Concern / Chief Complaint
                  </label>
                  <input
                    className={inputClass}
                    value={chiefComplaint}
                    onChange={e => setChiefComplaint(e.target.value)}
                    placeholder="e.g. Sudden severe chest tightness and shortness of breath"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-300 block mb-1">
                    Specific Symptoms (separated by commas)
                  </label>
                  <input
                    className={inputClass}
                    value={symptomsText}
                    onChange={e => setSymptomsText(e.target.value)}
                    placeholder="fever, cough, chest pain, nausea"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-300 block mb-1">
                    Relevant Medical History
                  </label>
                  <textarea
                    className={inputClass}
                    rows={2}
                    value={medicalHistory}
                    onChange={e => setMedicalHistory(e.target.value)}
                    placeholder="Any prior diagnoses or surgeries"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-300 block mb-1">
                    Known Allergies
                  </label>
                  <input
                    className={inputClass}
                    value={allergiesText}
                    onChange={e => setAllergiesText(e.target.value)}
                    placeholder="Penicillin, NSAIDs, or none known"
                  />
                </div>
              </div>

              {/* Vitals Form */}
              <div className="mt-5 border-t border-slate-800/80 pt-4">
                <p className="text-sm font-bold text-slate-200 mb-3">
                  Current Vital Signs (if measured)
                </p>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {(
                    Object.keys(VITAL_INPUT_SPECS) as (keyof typeof VITAL_INPUT_SPECS)[]
                  ).map(key => {
                    const spec = VITAL_INPUT_SPECS[key];
                    return (
                      <div key={key}>
                        <div className="flex justify-between items-center mb-1">
                          <label className="text-xs font-medium text-slate-300">
                            {spec.label}
                          </label>
                          <span className="text-[10px] text-slate-500 font-mono">
                            {spec.unit}
                          </span>
                        </div>
                        <input
                          className={inputClass}
                          type="number"
                          min={spec.min}
                          max={spec.max}
                          step={spec.step}
                          value={vitals[key]}
                          onChange={e => changeVital(key, e.target.value)}
                        />
                      </div>
                    );
                  })}
                  <div>
                    <div className="flex justify-between items-center mb-1">
                      <label className="text-xs font-medium text-slate-300">
                        Consciousness
                      </label>
                      <span className="text-[10px] text-slate-500 font-mono">
                        AVPU
                      </span>
                    </div>
                    <select
                      className={inputClass}
                      value={vitals.consciousness_level}
                      onChange={e =>
                        setVitals(prev => ({ ...prev, consciousness_level: e.target.value }))
                      }
                    >
                      <option value="Alert">Alert (Fully conscious)</option>
                      <option value="Voice">Voice (Responds to verbal stimulus)</option>
                      <option value="Pain">Pain (Responds only to pain)</option>
                      <option value="Unresponsive">Unresponsive (Comatose)</option>
                    </select>
                  </div>
                </div>

                <div className="mt-3">
                  <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={vitals.supplemental_oxygen}
                      onChange={e => changeVital('supplemental_oxygen', e.target.checked)}
                      className="rounded bg-slate-950 border-slate-700 text-blue-600 focus:ring-0"
                    />
                    Receiving Supplemental Oxygen (contributes to NEWS2 score)
                  </label>
                </div>
              </div>

              <div className="mt-5 flex flex-wrap gap-3">
                <button className={btnClass} onClick={getRecommendation}>
                  Calculate AI Triage Recommendation
                </button>
                <button
                  className="rounded-xl bg-emerald-600 hover:bg-emerald-500 px-5 py-2.5 text-sm font-bold text-white transition shadow-md"
                  onClick={submitIntake}
                >
                  Submit & Enter Emergency Queue
                </button>
              </div>
            </section>

            {/* Recommendation Result */}
            {recommendation?.triage && (
              <section className={cardClass}>
                <h2 className="font-bold text-lg text-white mb-2">Rule-Based Triage Assessment</h2>
                <div className="flex flex-wrap items-center gap-3">
                  <span
                    className={`rounded-xl border px-3 py-1 font-bold ${
                      getUrgencyBadge(recommendation.triage.esi_level).bg
                    }`}
                  >
                    ESI {recommendation.triage.esi_level} · {recommendation.triage.urgency_category}
                  </span>
                  <span className="text-sm text-slate-300">
                    Priority Score: <strong>{recommendation.triage.priority_score} / 100</strong>
                  </span>
                  {recommendation.triage.news2_applicable && (
                    <span className="text-sm text-slate-300">
                      NEWS2 Score: <strong>{recommendation.triage.news2_score}</strong>
                    </span>
                  )}
                  <span className="text-sm text-slate-400">
                    Recommended Specialty: {recommendation.triage.recommended_specialty}
                  </span>
                </div>

                {recommendation.triage.ai_reasoning?.length > 0 && (
                  <div className="mt-3 rounded-xl bg-slate-950/70 p-3.5 border border-slate-800">
                    <p className="text-xs font-semibold text-slate-300 mb-1.5">
                      Clinical Decision Rationale:
                    </p>
                    <ul className="list-disc list-inside space-y-1 text-xs text-slate-400">
                      {recommendation.triage.ai_reasoning.map((item: string, idx: number) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <p className="mt-3 text-xs text-amber-300">
                  {recommendation.triage.decision_support_disclaimer ||
                    'Demonstration decision-support only. Not an autonomous diagnostic device or clinically validated ESI algorithm. Clinician review required.'}
                </p>
              </section>
            )}

            {/* Visits */}
            <section className={cardClass}>
              <h2 className="text-lg font-bold text-white mb-3">My Clinical Visits & Status</h2>
              <div className="space-y-3">
                {encounters.map(e => (
                  <div key={e.id} className="rounded-xl bg-slate-950 p-4 border border-slate-800 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-white">
                        {e.patient_number} · ESI {e.esi_level} · {e.status}
                      </span>
                      <span className="text-xs text-slate-400">
                        Estimated Wait: {e.estimated_wait_min == null ? 'Unavailable' : `~${e.estimated_wait_min} min`}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 mt-1">{e.symptoms?.chief_complaint}</p>
                  </div>
                ))}
                {!encounters.length && (
                  <p className="text-xs text-slate-500">No active encounters registered yet.</p>
                )}
              </div>
            </section>
          </div>
        )}

        {['lab', 'pharmacy'].includes(user.role) && (
          <section className={cardClass}>
            <h2 className="mb-1 text-xl font-bold text-white">
              {user.role === 'lab' ? 'Laboratory worklist' : 'Pharmacy prescriptions'}
            </h2>
            <p className="mb-4 text-xs text-slate-400">
              Search by the patient ID or record number. Only the order details needed to complete this work are shown.
            </p>
            <form
              className="mb-4 flex flex-wrap gap-2"
              onSubmit={event => {
                event.preventDefault();
                void run(async () => {
                  const query = orderPatientSearch.trim();
                  const path = query
                    ? `/api/clinic/orders?patient_id=${encodeURIComponent(query)}`
                    : '/api/clinic/orders';
                  setOrders(await apiRequest<Row[]>(path));
                });
              }}
            >
              <input
                className={`${inputClass} min-w-56 flex-1`}
                value={orderPatientSearch}
                onChange={event => setOrderPatientSearch(event.target.value)}
                placeholder="Patient ID / record number"
                aria-label="Patient ID or record number"
              />
              <button className={btnClass} type="submit">Find orders</button>
              {orderPatientSearch && (
                <button
                  className="rounded-xl border border-slate-700 px-4 py-2.5 text-sm font-semibold text-slate-300"
                  type="button"
                  onClick={() => {
                    setOrderPatientSearch('');
                    void run(async () => setOrders(await apiRequest<Row[]>('/api/clinic/orders')));
                  }}
                >
                  Clear
                </button>
              )}
            </form>
            <div className="space-y-3">
              {workOrders.map(order => (
                <article key={order.id} className="min-w-0 rounded-xl border border-slate-800 bg-slate-950 p-4 sm:p-5">
                  <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(260px,0.65fr)]">
                    <div className="min-w-0">
                      <h3 className="font-semibold text-white">
                        {order.details?.medicine || order.details?.test || order.details?.title || 'Clinical order'}
                      </h3>
                      <p className="mt-1 text-xs text-slate-400">
                        Patient ID: {order.patient_number} · Issued {new Date(order.created_at).toLocaleString()}
                      </p>
                      <dl className="mt-3 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
                        {Object.entries(order.details || {}).filter(([key]) => key !== 'bundle_id').map(([key, value]) => (
                          <div key={key} className="flex min-w-0 flex-wrap gap-2">
                            <dt className="capitalize text-slate-500">{recordFieldLabel(key)}:</dt>
                            <dd className="break-words text-slate-200">{String(value || '—')}</dd>
                          </div>
                        ))}
                      </dl>
                    </div>
                    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                      <label className="block text-sm font-medium text-slate-200">
                        Attach {user.role === 'lab' ? 'test report' : 'dispensing receipt'} (optional, max 5 MB)
                        <input
                          className="mt-2 block w-full text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-cyan-800 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-white hover:file:bg-cyan-700"
                          type="file"
                          accept=".pdf,.png,.jpg,.jpeg,.txt,.csv,application/pdf,image/png,image/jpeg,text/plain,text/csv"
                          onChange={event => {
                            const file = event.target.files?.[0];
                            setWorkOrderFiles(files => ({ ...files, [order.id]: file }));
                          }}
                        />
                      </label>
                      {workOrderFiles[order.id] && (
                        <p className="break-all text-xs text-cyan-200">{workOrderFiles[order.id]?.name}</p>
                      )}
                      <button type="button" className={`${btnClass} w-full`}
                        onClick={() => void completeWorkOrder(order)}>
                        {user.role === 'lab' ? 'Mark test completed' : 'Mark prescription dispensed'}
                      </button>
                    </div>
                  </div>
                </article>
              ))}
              {!workOrders.length && <p className="text-sm text-slate-500">No pending {user.role === 'lab' ? 'test requests' : 'prescriptions'} found.</p>}
            </div>
          </section>
        )}

      </main>
    </div>
  );
};
