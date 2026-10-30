import React, { useState, useEffect } from 'react';
import { ShieldAlert, X, Cpu, RefreshCw, Check } from 'lucide-react';
import { TriageAssessment } from '../types';
import { evaluateTriage, registerPatient } from '../services/api';

interface PatientTriageModalProps {
  isOpen: boolean;
  onClose: () => void;
  onPatientEnqueued: () => void;
}

const ALL_SYMPTOMS = [
  'Chest Pain', 'Shortness of Breath', 'Diaphoresis', 'High Fever',
  'Trauma / Bleeding', 'Severe Headache', 'Abdominal Pain', 'Dizziness',
  'Compound Fracture', 'Cyanosis', 'Petechial Rash', 'Vomiting', 'Dysuria'
];

export const PatientTriageModal: React.FC<PatientTriageModalProps> = ({
  isOpen,
  onClose,
  onPatientEnqueued,
}) => {
  const [name, setName] = useState('');
  const [age, setAge] = useState(48);
  const [gender, setGender] = useState('Male');
  const [chiefComplaint, setChiefComplaint] = useState('');
  const [selectedSymptoms, setSelectedSymptoms] = useState<string[]>(['Chest Pain', 'Shortness of Breath']);

  // Vitals
  const [heartRate, setHeartRate] = useState(84);
  const [bpSys, setBpSys] = useState(130);
  const [bpDia, setBpDia] = useState(82);
  const [respRate, setRespRate] = useState(18);
  const [spO2, setSpO2] = useState(98.0);
  const [tempC, setTempC] = useState(36.8);
  const [painLevel, setPainLevel] = useState(5);
  const [consciousness, setConsciousness] = useState('Alert');
  const [supplementalOxygen, setSupplementalOxygen] = useState(false);

  // Risks
  const [cardiacHistory, setCardiacHistory] = useState(false);
  const [hypertension, setHypertension] = useState(false);
  const [diabetes, setDiabetes] = useState(false);
  const [respiratoryDisease, setRespiratoryDisease] = useState(false);
  const [immunocompromised, setImmunocompromised] = useState(false);
  const [pregnancy, setPregnancy] = useState(false);

  // Triage state
  const [triageResult, setTriageResult] = useState<TriageAssessment | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      runLiveTriage();
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const toggleSymptom = (symptom: string) => {
    setSelectedSymptoms((prev) =>
      prev.includes(symptom) ? prev.filter((s) => s !== symptom) : [...prev, symptom]
    );
  };

  const getPayload = () => ({
    name: name || 'Anonymous Patient',
    age,
    gender,
    chief_complaint: chiefComplaint || 'Acute triage evaluation requested',
    symptoms: selectedSymptoms,
    vitals: {
      heart_rate: heartRate,
      blood_pressure_sys: bpSys,
      blood_pressure_dia: bpDia,
      respiratory_rate: respRate,
      oxygen_saturation: spO2,
      temperature_c: tempC,
      pain_level: painLevel,
      consciousness_level: consciousness,
      supplemental_oxygen: supplementalOxygen,
    },
    risk_factors: {
      cardiac_history: cardiacHistory,
      hypertension,
      diabetes,
      respiratory_disease: respiratoryDisease,
      immunocompromised,
      pregnancy,
    },
  });

  const runLiveTriage = async () => {
    try {
      const res = await evaluateTriage(getPayload());
      setTriageResult(res);
    } catch (e) {
      console.error('Triage eval error', e);
    }
  };

  const handlePreset = (preset: string) => {
    if (preset === 'cardiac') {
      setName('Marcus Holloway');
      setAge(59);
      setChiefComplaint('Crushing chest pain radiating to left jaw with cold sweats');
      setSelectedSymptoms(['Chest Pain', 'Shortness of Breath', 'Diaphoresis']);
      setHeartRate(118);
      setBpSys(172);
      setBpDia(104);
      setRespRate(24);
      setSpO2(91.5);
      setTempC(37.2);
      setPainLevel(9);
      setCardiacHistory(true);
    } else if (preset === 'trauma') {
      setName('Sarah Jenkins');
      setAge(28);
      setChiefComplaint('Open fractured femur with heavy venous bleeding after collision');
      setSelectedSymptoms(['Trauma / Bleeding', 'Compound Fracture']);
      setHeartRate(125);
      setBpSys(102);
      setBpDia(64);
      setRespRate(22);
      setSpO2(98.0);
      setTempC(36.6);
      setPainLevel(10);
      setCardiacHistory(false);
    } else if (preset === 'respiratory') {
      setName("Liam O'Connor");
      setAge(34);
      setChiefComplaint('Severe wheezing, tachypnea, non-responsive to albuterol inhaler');
      setSelectedSymptoms(['Shortness of Breath', 'Cyanosis']);
      setHeartRate(122);
      setBpSys(140);
      setBpDia(88);
      setRespRate(28);
      setSpO2(89.0);
      setTempC(37.0);
      setPainLevel(6);
      setRespiratoryDisease(true);
    } else if (preset === 'routine') {
      setName('Emily Watson');
      setAge(24);
      setChiefComplaint('Mild inversion right ankle sprain while jogging');
      setSelectedSymptoms([]);
      setHeartRate(72);
      setBpSys(118);
      setBpDia(76);
      setRespRate(14);
      setSpO2(99.5);
      setTempC(36.6);
      setPainLevel(3);
      setCardiacHistory(false);
      setRespiratoryDisease(false);
    }
    setTimeout(runLiveTriage, 50);
  };

  const handleSubmit = async () => {
    setIsSubmitting(true);
    try {
      await registerPatient(getPayload());
      onPatientEnqueued();
      onClose();
    } catch (e) {
      alert('Error registering patient.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-md overflow-y-auto p-4 sm:p-6 flex items-center justify-center transition-all">
      <div className="relative w-full max-w-3xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl overflow-hidden my-8">
        
        {/* Header */}
        <div className="px-6 py-4.5 border-b border-slate-800 flex items-center justify-between bg-slate-900/60">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-blue-600/20 text-blue-400 border border-blue-500/30 flex items-center justify-center font-bold">
              <ShieldAlert className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white">New Patient Registration & AI Triage</h3>
              <p className="text-xs text-slate-400">Emergency Severity Index (ESI) & NEWS2 Deterioration Assessment</p>
            </div>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 transition">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Quick Presets */}
        <div className="px-6 py-2.5 bg-slate-950/60 border-b border-slate-800 flex items-center gap-2 overflow-x-auto text-xs">
          <span className="text-slate-400 shrink-0 font-medium">Quick Presets:</span>
          <button onClick={() => handlePreset('cardiac')} className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 shrink-0 transition">
            🚨 Acute Chest Pain
          </button>
          <button onClick={() => handlePreset('trauma')} className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 shrink-0 transition">
            🩸 Compound Fracture
          </button>
          <button onClick={() => handlePreset('respiratory')} className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 shrink-0 transition">
            🫁 Severe Asthma
          </button>
          <button onClick={() => handlePreset('routine')} className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 shrink-0 transition">
            🩹 Minor Sprain
          </button>
        </div>

        {/* Modal Form Body */}
        <div className="p-6 space-y-5 max-h-[70vh] overflow-y-auto">
          {/* Demographics */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">Full Name *</label>
              <input
                type="text"
                placeholder="e.g. Maria Gonzalez"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">Age (Years) *</label>
              <input
                type="number"
                min={0}
                max={120}
                value={age}
                onChange={(e) => setAge(parseInt(e.target.value) || 0)}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">Gender</label>
              <select
                value={gender}
                onChange={(e) => setGender(e.target.value)}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500"
              >
                <option value="Male">Male</option>
                <option value="Female">Female</option>
                <option value="Other">Other</option>
              </select>
            </div>
          </div>

          {/* Chief Complaint */}
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">Chief Complaint *</label>
            <input
              type="text"
              placeholder="e.g. Severe retrosternal chest pain radiating to left arm and jaw"
              value={chiefComplaint}
              onChange={(e) => setChiefComplaint(e.target.value)}
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500"
            />
          </div>

          {/* Symptoms Chips */}
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Symptoms & Clinical Presentation</label>
            <div className="flex flex-wrap gap-1.5">
              {ALL_SYMPTOMS.map((symp) => {
                const isSelected = selectedSymptoms.includes(symp);
                return (
                  <button
                    key={symp}
                    type="button"
                    onClick={() => toggleSymptom(symp)}
                    className={`px-2.5 py-1 rounded-lg text-xs font-medium border transition ${
                      isSelected
                        ? 'bg-blue-600/30 text-blue-300 border-blue-500/50'
                        : 'bg-slate-950 text-slate-400 border-slate-800 hover:border-slate-700'
                    }`}
                  >
                    {isSelected ? '✓ ' : '+ '}
                    {symp}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Vitals Grid */}
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-2">Physiological Vital Signs (NEWS2)</label>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 text-xs">
              <div className="bg-slate-950 p-2.5 rounded-lg border border-slate-800">
                <span className="text-slate-400 block text-[10px] uppercase font-bold">Heart Rate</span>
                <div className="flex items-center gap-1 mt-1">
                  <input
                    type="number"
                    value={heartRate}
                    onChange={(e) => setHeartRate(parseInt(e.target.value) || 0)}
                    className="w-full bg-transparent text-white font-mono font-bold focus:outline-none text-sm"
                  />
                  <span className="text-[10px] text-slate-500">bpm</span>
                </div>
              </div>

              <div className="bg-slate-950 p-2.5 rounded-lg border border-slate-800">
                <span className="text-slate-400 block text-[10px] uppercase font-bold">Systolic BP</span>
                <div className="flex items-center gap-1 mt-1">
                  <input
                    type="number"
                    value={bpSys}
                    onChange={(e) => setBpSys(parseInt(e.target.value) || 0)}
                    className="w-full bg-transparent text-white font-mono font-bold focus:outline-none text-sm"
                  />
                  <span className="text-[10px] text-slate-500">mmHg</span>
                </div>
              </div>

              <div className="bg-slate-950 p-2.5 rounded-lg border border-slate-800">
                <span className="text-slate-400 block text-[10px] uppercase font-bold">Diastolic BP</span>
                <div className="flex items-center gap-1 mt-1">
                  <input
                    type="number"
                    value={bpDia}
                    onChange={(e) => setBpDia(parseInt(e.target.value) || 0)}
                    className="w-full bg-transparent text-white font-mono font-bold focus:outline-none text-sm"
                  />
                  <span className="text-[10px] text-slate-500">mmHg</span>
                </div>
              </div>

              <div className="bg-slate-950 p-2.5 rounded-lg border border-slate-800">
                <span className="text-slate-400 block text-[10px] uppercase font-bold">Resp Rate</span>
                <div className="flex items-center gap-1 mt-1">
                  <input
                    type="number"
                    value={respRate}
                    onChange={(e) => setRespRate(parseInt(e.target.value) || 0)}
                    className="w-full bg-transparent text-white font-mono font-bold focus:outline-none text-sm"
                  />
                  <span className="text-[10px] text-slate-500">/min</span>
                </div>
              </div>

              <div className="bg-slate-950 p-2.5 rounded-lg border border-slate-800">
                <span className="text-slate-400 block text-[10px] uppercase font-bold">SpO2 Oxygen</span>
                <div className="flex items-center gap-1 mt-1">
                  <input
                    type="number"
                    step={0.5}
                    value={spO2}
                    onChange={(e) => setSpO2(parseFloat(e.target.value) || 0)}
                    className="w-full bg-transparent text-white font-mono font-bold focus:outline-none text-sm"
                  />
                  <span className="text-[10px] text-slate-500">%</span>
                </div>
              </div>

              <div className="bg-slate-950 p-2.5 rounded-lg border border-slate-800">
                <span className="text-slate-400 block text-[10px] uppercase font-bold">Temp (°C)</span>
                <div className="flex items-center gap-1 mt-1">
                  <input
                    type="number"
                    step={0.1}
                    value={tempC}
                    onChange={(e) => setTempC(parseFloat(e.target.value) || 0)}
                    className="w-full bg-transparent text-white font-mono font-bold focus:outline-none text-sm"
                  />
                  <span className="text-[10px] text-slate-500">°C</span>
                </div>
              </div>
            </div>
          </div>

        <label className="flex items-center gap-2 text-xs text-slate-300">
          <input type="checkbox" checked={supplementalOxygen} onChange={(e) => setSupplementalOxygen(e.target.checked)} className="rounded bg-slate-950 border-slate-700 text-blue-600 focus:ring-0" />
          Receiving supplemental oxygen (adds 2 NEWS2 points)
        </label>

          {/* Pain Scale & Consciousness */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-xs font-semibold text-slate-300">Pain Scale (0-10)</label>
                <span className="text-xs font-mono font-bold text-amber-400">{painLevel} / 10</span>
              </div>
              <input
                type="range"
                min={0}
                max={10}
                value={painLevel}
                onChange={(e) => setPainLevel(parseInt(e.target.value))}
                className="w-full accent-blue-500 cursor-pointer"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">AVPU Consciousness</label>
              <select
                value={consciousness}
                onChange={(e) => setConsciousness(e.target.value)}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-blue-500"
              >
                <option value="Alert">Alert (Fully conscious)</option>
                <option value="Voice">Voice (Responds to verbal stimulus)</option>
                <option value="Pain">Pain (Responds only to pain)</option>
                <option value="Unresponsive">Unresponsive (Comatose)</option>
              </select>
            </div>
          </div>

          {/* Risk Factors */}
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Pre-existing Risk Factors</label>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={cardiacHistory}
                  onChange={(e) => setCardiacHistory(e.target.checked)}
                  className="rounded bg-slate-950 border-slate-700 text-blue-600 focus:ring-0"
                />
                <span>Cardiac Disease</span>
              </label>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={hypertension}
                  onChange={(e) => setHypertension(e.target.checked)}
                  className="rounded bg-slate-950 border-slate-700 text-blue-600 focus:ring-0"
                />
                <span>Hypertension</span>
              </label>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={diabetes}
                  onChange={(e) => setDiabetes(e.target.checked)}
                  className="rounded bg-slate-950 border-slate-700 text-blue-600 focus:ring-0"
                />
                <span>Diabetes Mellitus</span>
              </label>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={respiratoryDisease}
                  onChange={(e) => setRespiratoryDisease(e.target.checked)}
                  className="rounded bg-slate-950 border-slate-700 text-blue-600 focus:ring-0"
                />
                <span>Asthma / COPD</span>
              </label>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={immunocompromised}
                  onChange={(e) => setImmunocompromised(e.target.checked)}
                  className="rounded bg-slate-950 border-slate-700 text-blue-600 focus:ring-0"
                />
                <span>Immunocompromised</span>
              </label>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={pregnancy}
                  onChange={(e) => setPregnancy(e.target.checked)}
                  className="rounded bg-slate-950 border-slate-700 text-blue-600 focus:ring-0"
                />
                <span>Pregnancy</span>
              </label>
            </div>
          </div>

          {/* AI Triage Preview */}
          <div className="rounded-xl border border-blue-500/30 bg-blue-950/20 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Cpu className="w-4 h-4 text-blue-400" />
              <h4 className="text-xs font-bold uppercase tracking-wider text-blue-300">Rule-Based Triage Support</h4>
              </div>
              <button
                type="button"
                onClick={runLiveTriage}
                className="text-xs px-2.5 py-1 rounded bg-blue-600/40 hover:bg-blue-600 text-blue-200 border border-blue-500/50 flex items-center gap-1 transition"
              >
                <RefreshCw className="w-3 h-3" /> Calculate Triage
              </button>
            </div>

            {triageResult && (
              <>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div className="bg-slate-900/80 p-3 rounded-lg border border-slate-800">
                      <span className="text-[10px] text-slate-400 uppercase font-semibold block">Suggested Urgency</span>
                    <span className="inline-block mt-1 text-xs font-bold px-2 py-0.5 rounded bg-amber-500/20 text-amber-400 border border-amber-500/30">
                      ESI {triageResult.esi_level} - {triageResult.urgency_category}
                    </span>
                  </div>
                  <div className="bg-slate-900/80 p-3 rounded-lg border border-slate-800">
                    <span className="text-[10px] text-slate-400 uppercase font-semibold block">Triage Priority</span>
                    <span className="inline-block mt-1 text-sm font-mono font-bold text-white">
                      {triageResult.priority_score} / 100
                    </span>
                  </div>
                  <div className="bg-slate-900/80 p-3 rounded-lg border border-slate-800">
                    <span className="text-[10px] text-slate-400 uppercase font-semibold block">NEWS2 Score</span>
                    <span className="inline-block mt-1 text-sm font-mono font-bold text-slate-300">
                      {triageResult.news2_applicable ? triageResult.news2_score : 'Not applicable'}
                    </span>
                  </div>
                </div>

                <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3 space-y-2">
                  <p className="text-[11px] font-semibold text-slate-300">Possible symptom matches <span className="text-slate-500">(not a diagnosis)</span></p>
                  {triageResult.possible_conditions.length ? (
                    <ul className="space-y-1 text-[11px] text-slate-300">
                      {triageResult.possible_conditions.slice(0, 5).map((condition) => (
                        <li key={condition.disease}>
                          <span className="font-semibold text-white">{condition.disease}</span>
                          <span className="text-slate-500"> — matched: {condition.matched_symptoms.join(', ') || 'symptoms in dataset'}</span>
                        </li>
                      ))}
                    </ul>
                  ) : <p className="text-[11px] text-slate-500">No close symptom overlap found in the reference data.</p>}
                  <p className="text-[11px] text-slate-400">Specialties to consider: {triageResult.recommended_specialties.join(' · ')}</p>
                  {triageResult.available_doctors.length > 0 && (
                    <p className="text-[11px] text-slate-400">Roster options: {triageResult.available_doctors.map((doctor) => `${doctor.name} (${doctor.specialty}, ${doctor.status})`).join(' · ')}</p>
                  )}
                </div>
                <p className="text-[10px] text-amber-300/90">{triageResult.decision_support_disclaimer}</p>

                <div className="text-xs text-slate-300 space-y-1 bg-slate-900/50 p-2.5 rounded-lg border border-slate-800/80">
                  <p className="text-[11px] text-slate-400 font-semibold">Clinical Rationale:</p>
                  <ul className="list-disc pl-4 space-y-0.5 text-slate-300 text-[11px]">
                    {triageResult.ai_reasoning.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
              </>
            )}
          </div>
        </div>

        {/* Modal Footer */}
        <div className="px-6 py-4 border-t border-slate-800 bg-slate-900/80 flex items-center justify-end gap-3">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium transition"
          >
            Cancel
          </button>
          <button
            onClick={handleSubmit}
            disabled={isSubmitting}
            className="px-5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold shadow-lg shadow-blue-600/30 flex items-center gap-1.5 transition"
          >
            <Check className="w-4 h-4" />
            <span>Confirm & Enqueue Patient</span>
          </button>
        </div>

      </div>
    </div>
  );
};
