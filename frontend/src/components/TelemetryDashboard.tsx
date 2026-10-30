import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  Activity,
  Heart,
  Wind,
  Thermometer,
  AlertTriangle,
  Bell,
  BellOff,
  Search,
  Filter,
  Maximize2,
  X,
  Play,
  Pause,
  RefreshCw,
  Zap,
  Bed,
  CheckCircle2,
  TrendingUp,
  AlertOctagon,
  Eye,
  Sliders,
  Sparkles
} from 'lucide-react';
import { VitalSigns, UrgencyLevel } from '../types';

export interface TelemetryBed {
  id: string;
  bayNumber: string;
  bayName: string;
  patientId: string;
  patientName: string;
  age: number;
  gender: string;
  chiefComplaint: string;
  urgency: UrgencyLevel;
  esiLevel: number;
  news2Score: number;
  supplementalOxygen: boolean;
  vitals: VitalSigns;
  rhythm: 'Sinus Rhythm' | 'Sinus Tachycardia' | 'Sinus Bradycardia' | 'Atrial Fibrillation' | 'Ventricular Ectopy';
  alarmActive: boolean;
  alarmMessage?: string;
  lastUpdated: string;
  trendHistory: {
    time: string;
    hr: number;
    spo2: number;
    map: number;
  }[];
}

interface TelemetryDashboardProps {
  initialBeds?: TelemetryBed[];
  onAcknowledgeAlarm?: (bedId: string) => void;
  onUpdateVitals?: (bedId: string, vitals: VitalSigns) => void;
  className?: string;
}

// Generate realistic ECG path for SVG
const generateEcgPath = (width: number, height: number, hr: number, phase: number): string => {
  const points: [number, number][] = [];
  const midY = height / 2;
  const cycleWidth = Math.max(40, Math.min(100, Math.round(3600 / hr))); // width of one beat
  const numPoints = Math.floor(width / 3);

  for (let i = 0; i <= numPoints; i++) {
    const x = (i / numPoints) * width;
    const localX = (x + phase) % cycleWidth;
    const pos = localX / cycleWidth;

    let yOffset = 0;
    // P wave
    if (pos > 0.1 && pos < 0.22) {
      yOffset = -Math.sin(((pos - 0.1) / 0.12) * Math.PI) * (height * 0.12);
    }
    // QRS complex
    else if (pos >= 0.28 && pos < 0.32) {
      yOffset = Math.sin(((pos - 0.28) / 0.04) * Math.PI) * (height * 0.15); // Q
    } else if (pos >= 0.32 && pos < 0.38) {
      yOffset = -Math.sin(((pos - 0.32) / 0.06) * Math.PI) * (height * 0.44); // R peak
    } else if (pos >= 0.38 && pos < 0.42) {
      yOffset = Math.sin(((pos - 0.38) / 0.04) * Math.PI) * (height * 0.2); // S
    }
    // T wave
    else if (pos >= 0.52 && pos < 0.72) {
      yOffset = -Math.sin(((pos - 0.52) / 0.2) * Math.PI) * (height * 0.18);
    }

    points.push([x, Math.max(2, Math.min(height - 2, midY + yOffset))]);
  }

  return points.reduce((acc, [x, y], idx) => `${acc} ${idx === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`, '');
};

// Generate realistic SpO2 Pleth wave
const generatePlethPath = (width: number, height: number, phase: number): string => {
  const points: [number, number][] = [];
  const midY = height / 2;
  const cycleWidth = 65;
  const numPoints = Math.floor(width / 3);

  for (let i = 0; i <= numPoints; i++) {
    const x = (i / numPoints) * width;
    const localX = (x + phase) % cycleWidth;
    const pos = localX / cycleWidth;

    let yOffset = 0;
    if (pos < 0.4) {
      yOffset = -Math.sin((pos / 0.4) * Math.PI) * (height * 0.4);
    } else if (pos >= 0.4 && pos < 0.6) {
      // Dicrotic notch
      yOffset = -Math.sin(((pos - 0.4) / 0.2) * Math.PI) * (height * 0.15);
    }

    points.push([x, Math.max(2, Math.min(height - 2, midY + yOffset))]);
  }

  return points.reduce((acc, [x, y], idx) => `${acc} ${idx === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`, '');
};

const DEFAULT_BEDS: TelemetryBed[] = [
  {
    id: 'bed-1',
    bayNumber: '01',
    bayName: 'Resus Bay Alpha',
    patientId: 'PT-8921',
    patientName: 'Eleanor Vance',
    age: 68,
    gender: 'Female',
    chiefComplaint: 'Acute chest tightness radiating to left jaw',
    urgency: 'Resuscitation',
    esiLevel: 1,
    news2Score: 8,
    supplementalOxygen: true,
    vitals: {
      heart_rate: 124,
      blood_pressure_sys: 168,
      blood_pressure_dia: 102,
      respiratory_rate: 26,
      oxygen_saturation: 91,
      temperature_c: 37.4,
      pain_level: 9,
      consciousness_level: 'Alert'
    },
    rhythm: 'Sinus Tachycardia',
    alarmActive: true,
    alarmMessage: 'CRITICAL: Tachycardia (124 bpm) & Desaturation (91% SpO2)',
    lastUpdated: 'Just now',
    trendHistory: [
      { time: '10:00', hr: 110, spo2: 94, map: 118 },
      { time: '10:10', hr: 115, spo2: 93, map: 121 },
      { time: '10:20', hr: 120, spo2: 92, map: 123 },
      { time: '10:30', hr: 124, spo2: 91, map: 124 },
    ]
  },
  {
    id: 'bed-2',
    bayNumber: '02',
    bayName: 'Trauma Bay Bravo',
    patientId: 'PT-4103',
    patientName: 'Marcus Chen',
    age: 34,
    gender: 'Male',
    chiefComplaint: 'Blunt abdominal trauma post-motorcycle collision',
    urgency: 'Emergent',
    esiLevel: 2,
    news2Score: 6,
    supplementalOxygen: true,
    vitals: {
      heart_rate: 108,
      blood_pressure_sys: 96,
      blood_pressure_dia: 60,
      respiratory_rate: 22,
      oxygen_saturation: 96,
      temperature_c: 36.2,
      pain_level: 8,
      consciousness_level: 'Voice'
    },
    rhythm: 'Sinus Tachycardia',
    alarmActive: true,
    alarmMessage: 'WARNING: Hypotension trend (MAP 72 mmHg)',
    lastUpdated: '1m ago',
    trendHistory: [
      { time: '10:00', hr: 98, spo2: 97, map: 84 },
      { time: '10:10', hr: 102, spo2: 96, map: 79 },
      { time: '10:20', hr: 106, spo2: 96, map: 74 },
      { time: '10:30', hr: 108, spo2: 96, map: 72 },
    ]
  },
  {
    id: 'bed-3',
    bayNumber: '03',
    bayName: 'Cardiac Monitored 1',
    patientId: 'PT-5524',
    patientName: 'Arthur Pendelton',
    age: 72,
    gender: 'Male',
    chiefComplaint: 'Palpitations, lightheadedness, history of AFib',
    urgency: 'Emergent',
    esiLevel: 2,
    news2Score: 5,
    supplementalOxygen: false,
    vitals: {
      heart_rate: 114,
      blood_pressure_sys: 138,
      blood_pressure_dia: 86,
      respiratory_rate: 18,
      oxygen_saturation: 97,
      temperature_c: 36.9,
      pain_level: 2,
      consciousness_level: 'Alert'
    },
    rhythm: 'Atrial Fibrillation',
    alarmActive: false,
    lastUpdated: '2m ago',
    trendHistory: [
      { time: '10:00', hr: 122, spo2: 96, map: 101 },
      { time: '10:10', hr: 118, spo2: 97, map: 103 },
      { time: '10:20', hr: 115, spo2: 97, map: 103 },
      { time: '10:30', hr: 114, spo2: 97, map: 103 },
    ]
  },
  {
    id: 'bed-4',
    bayNumber: '04',
    bayName: 'Acute Medical 1',
    patientId: 'PT-3199',
    patientName: 'Sophia Rodriguez',
    age: 28,
    gender: 'Female',
    chiefComplaint: 'Moderate asthma flare with persistent wheeze',
    urgency: 'Urgent',
    esiLevel: 3,
    news2Score: 3,
    supplementalOxygen: false,
    vitals: {
      heart_rate: 88,
      blood_pressure_sys: 122,
      blood_pressure_dia: 78,
      respiratory_rate: 20,
      oxygen_saturation: 95,
      temperature_c: 37.1,
      pain_level: 3,
      consciousness_level: 'Alert'
    },
    rhythm: 'Sinus Rhythm',
    alarmActive: false,
    lastUpdated: '3m ago',
    trendHistory: [
      { time: '10:00', hr: 94, spo2: 93, map: 92 },
      { time: '10:10', hr: 92, spo2: 94, map: 92 },
      { time: '10:20', hr: 90, spo2: 95, map: 93 },
      { time: '10:30', hr: 88, spo2: 95, map: 93 },
    ]
  },
  {
    id: 'bed-5',
    bayNumber: '05',
    bayName: 'Observation Unit 2',
    patientId: 'PT-7708',
    patientName: 'David Kim',
    age: 52,
    gender: 'Male',
    chiefComplaint: 'Post-syncopal episode, mild dehydration',
    urgency: 'Urgent',
    esiLevel: 3,
    news2Score: 1,
    supplementalOxygen: false,
    vitals: {
      heart_rate: 64,
      blood_pressure_sys: 118,
      blood_pressure_dia: 74,
      respiratory_rate: 15,
      oxygen_saturation: 99,
      temperature_c: 36.6,
      pain_level: 1,
      consciousness_level: 'Alert'
    },
    rhythm: 'Sinus Rhythm',
    alarmActive: false,
    lastUpdated: 'Just now',
    trendHistory: [
      { time: '10:00', hr: 60, spo2: 98, map: 88 },
      { time: '10:10', hr: 62, spo2: 98, map: 89 },
      { time: '10:20', hr: 63, spo2: 99, map: 89 },
      { time: '10:30', hr: 64, spo2: 99, map: 89 },
    ]
  },
  {
    id: 'bed-6',
    bayNumber: '06',
    bayName: 'Fast Track Station 3',
    patientId: 'PT-9012',
    patientName: 'Chloe Bennett',
    age: 22,
    gender: 'Female',
    chiefComplaint: 'Right ankle ligament sprain following athletics',
    urgency: 'Less Urgent',
    esiLevel: 4,
    news2Score: 0,
    supplementalOxygen: false,
    vitals: {
      heart_rate: 72,
      blood_pressure_sys: 115,
      blood_pressure_dia: 72,
      respiratory_rate: 14,
      oxygen_saturation: 99,
      temperature_c: 36.7,
      pain_level: 4,
      consciousness_level: 'Alert'
    },
    rhythm: 'Sinus Rhythm',
    alarmActive: false,
    lastUpdated: '4m ago',
    trendHistory: [
      { time: '10:00', hr: 75, spo2: 99, map: 86 },
      { time: '10:10', hr: 74, spo2: 99, map: 86 },
      { time: '10:20', hr: 72, spo2: 99, map: 86 },
      { time: '10:30', hr: 72, spo2: 99, map: 86 },
    ]
  }
];

export const TelemetryDashboard: React.FC<TelemetryDashboardProps> = ({
  initialBeds = DEFAULT_BEDS,
  onAcknowledgeAlarm,
  onUpdateVitals,
  className = ''
}) => {
  const [beds, setBeds] = useState<TelemetryBed[]>(initialBeds);
  const [isStreaming, setIsStreaming] = useState<boolean>(true);
  const [audioAlarmsEnabled, setAudioAlarmsEnabled] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [filterAcuity, setFilterAcuity] = useState<string>('all');
  const [selectedBed, setSelectedBed] = useState<TelemetryBed | null>(null);
  const [animPhase, setAnimPhase] = useState<number>(0);

  // Animation frame loop for continuous waveform sweep
  const animRef = useRef<number | null>(null);

  useEffect(() => {
    if (!isStreaming) return;

    let lastTime = performance.now();
    const animate = (time: number) => {
      const delta = (time - lastTime) / 1000;
      lastTime = time;
      setAnimPhase(prev => (prev + delta * 90) % 2000);
      animRef.current = requestAnimationFrame(animate);
    };

    animRef.current = requestAnimationFrame(animate);
    return () => {
      if (animRef.current) cancelAnimationFrame(animRef.current);
    };
  }, [isStreaming]);

  // Periodic physiological micro-fluctuation to emulate live medical telemetry
  useEffect(() => {
    if (!isStreaming) return;

    const interval = setInterval(() => {
      setBeds(currentBeds =>
        currentBeds.map(bed => {
          // Add small realistic vital variations (+- 1-2 bpm, +- 1 mmHg)
          const hrDelta = Math.floor(Math.random() * 3) - 1;
          const spo2Delta = Math.random() > 0.8 ? (Math.random() > 0.5 ? 1 : -1) : 0;
          const sysDelta = Math.floor(Math.random() * 3) - 1;

          const newHr = Math.max(45, Math.min(180, bed.vitals.heart_rate + hrDelta));
          const newSpo2 = Math.max(82, Math.min(100, bed.vitals.oxygen_saturation + spo2Delta));
          const newSys = Math.max(75, Math.min(220, bed.vitals.blood_pressure_sys + sysDelta));

          // Check alert triggers
          const isCritical = newHr > 120 || newHr < 50 || newSpo2 < 92 || newSys > 180 || newSys < 90;
          const alarmMsg = isCritical
            ? `ALERT: Vitals deviation (HR ${newHr}, SpO2 ${newSpo2}%, BP ${newSys}/${bed.vitals.blood_pressure_dia})`
            : undefined;

          return {
            ...bed,
            vitals: {
              ...bed.vitals,
              heart_rate: newHr,
              oxygen_saturation: newSpo2,
              blood_pressure_sys: newSys,
            },
            alarmActive: isCritical ? true : bed.alarmActive,
            alarmMessage: isCritical ? alarmMsg : bed.alarmMessage,
            lastUpdated: 'Just now'
          };
        })
      );
    }, 4000);

    return () => clearInterval(interval);
  }, [isStreaming]);

  // Calculate Mean Arterial Pressure (MAP)
  const calculateMap = (sys: number, dia: number) => Math.round((2 * dia + sys) / 3);

  // Acknowledge alarm
  const handleAcknowledge = (bedId: string) => {
    setBeds(prev =>
      prev.map(b => (b.id === bedId ? { ...b, alarmActive: false, alarmMessage: undefined } : b))
    );
    if (selectedBed?.id === bedId) {
      setSelectedBed(prev => prev ? { ...prev, alarmActive: false, alarmMessage: undefined } : null);
    }
    onAcknowledgeAlarm?.(bedId);
  };

  // Filtered beds
  const filteredBeds = useMemo(() => {
    return beds.filter(bed => {
      const matchSearch =
        bed.patientName.toLowerCase().includes(searchQuery.toLowerCase()) ||
        bed.patientId.toLowerCase().includes(searchQuery.toLowerCase()) ||
        bed.bayName.toLowerCase().includes(searchQuery.toLowerCase()) ||
        bed.chiefComplaint.toLowerCase().includes(searchQuery.toLowerCase());

      const matchAcuity =
        filterAcuity === 'all' ||
        (filterAcuity === 'critical' && (bed.esiLevel === 1 || bed.esiLevel === 2)) ||
        (filterAcuity === 'urgent' && bed.esiLevel === 3) ||
        (filterAcuity === 'stable' && bed.esiLevel >= 4) ||
        (filterAcuity === 'alarm' && bed.alarmActive);

      return matchSearch && matchAcuity;
    });
  }, [beds, searchQuery, filterAcuity]);

  // Summary counts
  const totalMonitored = beds.length;
  const activeAlarms = beds.filter(b => b.alarmActive).length;
  const criticalPatients = beds.filter(b => b.esiLevel <= 2).length;
  const avgQueueNews2 = (beds.reduce((acc, b) => acc + b.news2Score, 0) / (totalMonitored || 1)).toFixed(1);

  return (
    <div className={`space-y-5 ${className}`}>
      {/* Telemetry Header Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/95 p-5 shadow-lg backdrop-blur-md">
        <div>
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2">
              <span className="relative flex h-3 w-3">
                {isStreaming && (
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                )}
                <span className={`relative inline-flex rounded-full h-3 w-3 ${isStreaming ? 'bg-emerald-500' : 'bg-amber-500'}`}></span>
              </span>
              <h2 className="text-lg font-bold text-white tracking-tight flex items-center gap-2">
                <Activity className="h-5 w-5 text-cyan-400" />
                ICU & ED Multi-Bed Telemetry
              </h2>
            </div>
            <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-xs font-mono font-medium text-slate-300">
              {isStreaming ? 'STREAMING 120Hz' : 'PAUSED'}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Real-time multi-lead physiological telemetry matrix with NEWS2 deterioration tracking and dynamic ECG rhythm strips
          </p>
        </div>

        {/* Global Controls & Metrics */}
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={() => setIsStreaming(!isStreaming)}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              isStreaming
                ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 hover:bg-emerald-500/30'
                : 'bg-amber-500/20 text-amber-400 border border-amber-500/30 hover:bg-amber-500/30'
            }`}
          >
            {isStreaming ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            {isStreaming ? 'Live Stream Active' : 'Resume Telemetry'}
          </button>

          <button
            onClick={() => setAudioAlarmsEnabled(!audioAlarmsEnabled)}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold border transition ${
              audioAlarmsEnabled
                ? 'bg-slate-800 border-slate-700 text-slate-200 hover:bg-slate-700'
                : 'bg-red-950/40 border-red-800/60 text-red-400 hover:bg-red-900/40'
            }`}
            title={audioAlarmsEnabled ? 'Mute audible telemetry alert alarms' : 'Enable audible alarms'}
          >
            {audioAlarmsEnabled ? <Bell className="h-3.5 w-3.5 text-cyan-400" /> : <BellOff className="h-3.5 w-3.5" />}
            {audioAlarmsEnabled ? 'Alarms On' : 'Muted'}
          </button>
        </div>
      </div>

      {/* Quick Telemetry KPI Bar */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-3.5 flex items-center justify-between">
          <div>
            <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Monitored Beds</span>
            <div className="mt-1 flex items-baseline gap-1.5">
              <span className="text-2xl font-bold font-mono text-white">{totalMonitored}</span>
              <span className="text-xs text-slate-500">Active bays</span>
            </div>
          </div>
          <div className="rounded-lg bg-blue-500/10 p-2.5 text-blue-400 border border-blue-500/20">
            <Bed className="h-5 w-5" />
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900 p-3.5 flex items-center justify-between">
          <div>
            <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Active Alarms</span>
            <div className="mt-1 flex items-baseline gap-1.5">
              <span className={`text-2xl font-bold font-mono ${activeAlarms > 0 ? 'text-red-400' : 'text-emerald-400'}`}>
                {activeAlarms}
              </span>
              <span className="text-xs text-slate-500">{activeAlarms > 0 ? 'Requires attention' : 'Nominal'}</span>
            </div>
          </div>
          <div className={`rounded-lg p-2.5 border ${activeAlarms > 0 ? 'bg-red-500/10 text-red-400 border-red-500/20' : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'}`}>
            <AlertTriangle className="h-5 w-5" />
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900 p-3.5 flex items-center justify-between">
          <div>
            <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Critical ESI 1-2</span>
            <div className="mt-1 flex items-baseline gap-1.5">
              <span className="text-2xl font-bold font-mono text-orange-400">{criticalPatients}</span>
              <span className="text-xs text-slate-500">Continuous telemetry</span>
            </div>
          </div>
          <div className="rounded-lg bg-orange-500/10 p-2.5 text-orange-400 border border-orange-500/20">
            <AlertOctagon className="h-5 w-5" />
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900 p-3.5 flex items-center justify-between">
          <div>
            <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Avg NEWS2 Index</span>
            <div className="mt-1 flex items-baseline gap-1.5">
              <span className="text-2xl font-bold font-mono text-cyan-400">{avgQueueNews2}</span>
              <span className="text-xs text-slate-500">Unit acuity mean</span>
            </div>
          </div>
          <div className="rounded-lg bg-cyan-500/10 p-2.5 text-cyan-400 border border-cyan-500/20">
            <Zap className="h-5 w-5" />
          </div>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
        <div className="relative w-full sm:w-80">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            placeholder="Search bed, patient ID, name, or diagnosis..."
            className="w-full rounded-xl border border-slate-800 bg-slate-900/90 pl-9 pr-4 py-2 text-xs text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
          />
        </div>

        <div className="flex items-center gap-1.5 overflow-x-auto w-full sm:w-auto pb-1 sm:pb-0">
          <Filter className="h-3.5 w-3.5 text-slate-500 ml-1 mr-0.5 hidden sm:inline" />
          {[
            { id: 'all', label: 'All Beds' },
            { id: 'alarm', label: `Alarms (${activeAlarms})` },
            { id: 'critical', label: 'Resus / Critical (ESI 1-2)' },
            { id: 'urgent', label: 'Urgent (ESI 3)' },
            { id: 'stable', label: 'Stable' },
          ].map(f => (
            <button
              key={f.id}
              onClick={() => setFilterAcuity(f.id)}
              className={`rounded-lg px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition ${
                filterAcuity === f.id
                  ? 'bg-cyan-600 text-white shadow-sm'
                  : 'bg-slate-900 text-slate-400 border border-slate-800 hover:bg-slate-800 hover:text-slate-200'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {/* Active Alarm Broadcast Banner */}
      {activeAlarms > 0 && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-red-500/40 bg-red-950/40 p-3.5 text-red-200">
          <div className="flex items-center gap-2.5">
            <span className="relative flex h-2.5 w-2.5">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-red-500"></span>
            </span>
            <AlertTriangle className="h-4 w-4 text-red-400" />
            <span className="text-xs font-semibold">
              {activeAlarms} Bed{activeAlarms > 1 ? 's' : ''} currently triggering physiological threshold alerts. Immediate bedside verification recommended.
            </span>
          </div>
          <button
            onClick={() => setFilterAcuity('alarm')}
            className="text-xs font-bold text-red-300 underline hover:text-white"
          >
            View Alerting Beds
          </button>
        </div>
      )}

      {/* Telemetry Bed Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {filteredBeds.map(bed => {
          const map = calculateMap(bed.vitals.blood_pressure_sys, bed.vitals.blood_pressure_dia);
          const isCritical = bed.esiLevel <= 2;
          const isTachycardic = bed.vitals.heart_rate > 100;
          const isBradycardic = bed.vitals.heart_rate < 60;
          const isHypoxemic = bed.vitals.oxygen_saturation < 92;
          const isHypertensive = bed.vitals.blood_pressure_sys >= 160 || bed.vitals.blood_pressure_dia >= 100;
          const isHypotensive = bed.vitals.blood_pressure_sys < 95;

          const ecgPath = generateEcgPath(260, 48, bed.vitals.heart_rate, animPhase);

          return (
            <div
              key={bed.id}
              className={`rounded-2xl border transition-all duration-200 overflow-hidden flex flex-col bg-slate-900/95 shadow-md hover:border-cyan-500/50 ${
                bed.alarmActive
                  ? 'border-red-500/70 shadow-red-500/10 ring-1 ring-red-500/40'
                  : 'border-slate-800'
              }`}
            >
              {/* Bed Header */}
              <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3 bg-slate-950/60">
                <div className="flex items-center gap-2.5">
                  <span className="font-mono text-sm font-extrabold text-cyan-400 bg-cyan-950/60 border border-cyan-800/60 px-2 py-0.5 rounded-md">
                    BAY {bed.bayNumber}
                  </span>
                  <div>
                    <h3 className="text-sm font-bold text-white leading-tight flex items-center gap-1.5">
                      {bed.patientName}
                      <span className="text-[11px] font-normal text-slate-400 font-mono">({bed.age}y {bed.gender[0]})</span>
                    </h3>
                    <p className="text-[10px] text-slate-400 truncate max-w-[160px]" title={bed.bayName}>
                      {bed.bayName} &bull; {bed.patientId}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider ${
                      bed.esiLevel === 1
                        ? 'bg-red-500/20 text-red-400 border border-red-500/30'
                        : bed.esiLevel === 2
                        ? 'bg-orange-500/20 text-orange-400 border border-orange-500/30'
                        : bed.esiLevel === 3
                        ? 'bg-yellow-500/20 text-yellow-400 border border-yellow-500/30'
                        : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                    }`}
                  >
                    ESI {bed.esiLevel}
                  </span>

                  <button
                    onClick={() => setSelectedBed(bed)}
                    className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
                    title="Expand detailed bed telemetry"
                  >
                    <Maximize2 className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {/* Real-time ECG Rhythm Lead II Visualization */}
              <div className="relative bg-slate-950 px-4 py-2 border-b border-slate-800/80">
                <div className="flex items-center justify-between text-[10px] font-mono mb-1">
                  <span className="text-emerald-400 flex items-center gap-1">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                    LEAD II &bull; {bed.rhythm}
                  </span>
                  <span className="text-slate-500">25mm/s &bull; 10mm/mV</span>
                </div>

                <div className="w-full h-12 overflow-hidden flex items-center">
                  <svg className="w-full h-12" preserveAspectRatio="none" viewBox="0 0 260 48">
                    {/* ECG background grid lines */}
                    <defs>
                      <pattern id={`ecg-grid-${bed.id}`} width="10" height="10" patternUnits="userSpaceOnUse">
                        <path d="M 10 0 L 0 0 0 10" fill="none" stroke="rgba(16, 185, 129, 0.07)" strokeWidth="0.5" />
                      </pattern>
                    </defs>
                    <rect width="100%" height="100%" fill={`url(#ecg-grid-${bed.id})`} />
                    <path
                      d={ecgPath}
                      fill="none"
                      stroke={bed.alarmActive ? '#f87171' : '#34d399'}
                      strokeWidth="1.8"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                </div>
              </div>

              {/* Physiological Metrics Quadrant */}
              <div className="p-4 grid grid-cols-2 gap-3 text-xs">
                {/* Heart Rate (BPM) */}
                <div className="rounded-xl bg-slate-950/80 p-2.5 border border-slate-800">
                  <div className="flex items-center justify-between text-[11px] text-slate-400">
                    <span className="flex items-center gap-1 font-semibold text-rose-400">
                      <Heart className={`h-3 w-3 ${isTachycardic ? 'animate-bounce text-red-500' : 'text-rose-400'}`} />
                      HR
                    </span>
                    <span className="text-[10px] text-slate-500">BPM</span>
                  </div>
                  <div className="mt-1 flex items-baseline justify-between">
                    <span
                      className={`font-mono text-2xl font-black ${
                        isTachycardic || isBradycardic ? 'text-red-400 font-bold' : 'text-white'
                      }`}
                    >
                      {bed.vitals.heart_rate}
                    </span>
                    <span className="text-[10px] font-mono text-slate-400">
                      {isTachycardic ? 'TACHY' : isBradycardic ? 'BRADY' : 'NORMAL'}
                    </span>
                  </div>
                </div>

                {/* SpO2 Saturation */}
                <div className="rounded-xl bg-slate-950/80 p-2.5 border border-slate-800">
                  <div className="flex items-center justify-between text-[11px] text-slate-400">
                    <span className="flex items-center gap-1 font-semibold text-cyan-400">
                      <Wind className="h-3 w-3" /> SpO2
                    </span>
                    <span className="text-[10px] text-slate-500">{bed.supplementalOxygen ? '+O2' : 'RA'}</span>
                  </div>
                  <div className="mt-1 flex items-baseline justify-between">
                    <span
                      className={`font-mono text-2xl font-black ${
                        isHypoxemic ? 'text-red-400' : 'text-cyan-300'
                      }`}
                    >
                      {bed.vitals.oxygen_saturation}%
                    </span>
                    <span className="text-[10px] font-mono text-slate-400">
                      {isHypoxemic ? 'HYPOXIC' : 'OPTIMAL'}
                    </span>
                  </div>
                </div>

                {/* Blood Pressure & MAP */}
                <div className="rounded-xl bg-slate-950/80 p-2.5 border border-slate-800">
                  <div className="flex items-center justify-between text-[11px] text-slate-400">
                    <span className="font-semibold text-amber-300">NIBP</span>
                    <span className="text-[10px] font-mono text-slate-500">MAP {map}</span>
                  </div>
                  <div className="mt-1 flex items-baseline justify-between">
                    <span
                      className={`font-mono text-lg font-black ${
                        isHypertensive || isHypotensive ? 'text-amber-400' : 'text-white'
                      }`}
                    >
                      {bed.vitals.blood_pressure_sys}/{bed.vitals.blood_pressure_dia}
                    </span>
                    <span className="text-[9px] font-mono text-slate-400">mmHg</span>
                  </div>
                </div>

                {/* Respiratory Rate & Temp */}
                <div className="rounded-xl bg-slate-950/80 p-2.5 border border-slate-800">
                  <div className="flex items-center justify-between text-[11px] text-slate-400">
                    <span className="font-semibold text-slate-300">RR / TEMP</span>
                    <span className="text-[10px] text-slate-500">{bed.vitals.temperature_c}°C</span>
                  </div>
                  <div className="mt-1 flex items-baseline justify-between">
                    <span className="font-mono text-lg font-black text-white">
                      {bed.vitals.respiratory_rate}
                      <span className="text-[10px] font-normal text-slate-400">/min</span>
                    </span>
                    <span className="text-[10px] font-mono text-slate-400">
                      NEWS2: <strong className={bed.news2Score >= 5 ? 'text-red-400' : 'text-slate-200'}>{bed.news2Score}</strong>
                    </span>
                  </div>
                </div>
              </div>

              {/* Alarm or Status Notification Strip */}
              {bed.alarmActive ? (
                <div className="px-4 py-2.5 bg-red-950/60 border-t border-red-500/40 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-xs text-red-300 truncate">
                    <AlertTriangle className="h-3.5 w-3.5 flex-shrink-0 text-red-400" />
                    <span className="truncate text-[11px] font-medium">{bed.alarmMessage || 'Telemetry alarm threshold exceeded'}</span>
                  </div>
                  <button
                    onClick={() => handleAcknowledge(bed.id)}
                    className="flex-shrink-0 text-[10px] font-bold px-2 py-1 rounded bg-red-800 hover:bg-red-700 text-white transition"
                  >
                    Ack
                  </button>
                </div>
              ) : (
                <div className="px-4 py-2 bg-slate-950/40 border-t border-slate-800/80 flex items-center justify-between text-[11px] text-slate-400">
                  <span className="truncate max-w-[200px] text-slate-400">
                    Chief: <strong className="text-slate-300 font-normal">{bed.chiefComplaint}</strong>
                  </span>
                  <span className="text-slate-500 font-mono text-[10px]">{bed.lastUpdated}</span>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {filteredBeds.length === 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-12 text-center">
          <Activity className="h-10 w-10 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-white">No Telemetry Beds Match Current Filters</h3>
          <p className="text-xs text-slate-400 mt-1 max-w-sm mx-auto">
            Try adjusting your search criteria or reset filters to display all emergency bedside telemetry monitors.
          </p>
          <button
            onClick={() => {
              setSearchQuery('');
              setFilterAcuity('all');
            }}
            className="mt-4 rounded-lg bg-cyan-700 px-4 py-2 text-xs font-semibold text-white hover:bg-cyan-600 transition"
          >
            Reset Filters
          </button>
        </div>
      )}

      {/* Detailed Single Bed Telemetry Modal */}
      {selectedBed && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm animate-fade-in">
          <div className="relative w-full max-w-3xl rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl overflow-hidden flex flex-col max-h-[90vh]">
            {/* Modal Header */}
            <div className="flex items-center justify-between border-b border-slate-800 bg-slate-950 px-6 py-4">
              <div className="flex items-center gap-3">
                <span className="font-mono text-base font-extrabold text-cyan-400 bg-cyan-950 border border-cyan-800 px-2.5 py-1 rounded-lg">
                  BAY {selectedBed.bayNumber}
                </span>
                <div>
                  <h3 className="text-lg font-bold text-white flex items-center gap-2">
                    {selectedBed.patientName}
                    <span className="text-xs font-normal text-slate-400 font-mono">
                      {selectedBed.patientId} &bull; {selectedBed.age}y &bull; {selectedBed.gender}
                    </span>
                  </h3>
                  <p className="text-xs text-slate-400">
                    {selectedBed.bayName} &bull; ESI {selectedBed.esiLevel} ({selectedBed.urgency})
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2">
                {selectedBed.alarmActive && (
                  <button
                    onClick={() => handleAcknowledge(selectedBed.id)}
                    className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-red-600 hover:bg-red-500 text-white text-xs font-bold transition shadow-sm"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Acknowledge Alert
                  </button>
                )}
                <button
                  onClick={() => setSelectedBed(null)}
                  className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
            </div>

            {/* Modal Content Body */}
            <div className="p-6 space-y-6 overflow-y-auto">
              {/* High-Resolution Lead II ECG Monitor Strip */}
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-4">
                <div className="flex items-center justify-between text-xs font-mono mb-2">
                  <div className="flex items-center gap-2">
                    <span className="text-emerald-400 font-bold flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-full bg-emerald-400 animate-ping"></span>
                      ECG LEAD II (Continuous Rhythm Telemetry)
                    </span>
                    <span className="text-slate-500">|</span>
                    <span className="text-slate-300">{selectedBed.rhythm}</span>
                  </div>
                  <span className="text-slate-500 font-mono">Gain: 10mm/mV &bull; Speed: 25mm/s</span>
                </div>

                <div className="w-full h-24 overflow-hidden rounded-lg bg-slate-950 border border-slate-800/80 flex items-center">
                  <svg className="w-full h-24" preserveAspectRatio="none" viewBox="0 0 600 96">
                    <defs>
                      <pattern id="modal-ecg-grid" width="16" height="16" patternUnits="userSpaceOnUse">
                        <path d="M 16 0 L 0 0 0 16" fill="none" stroke="rgba(16, 185, 129, 0.09)" strokeWidth="0.8" />
                      </pattern>
                    </defs>
                    <rect width="100%" height="100%" fill="url(#modal-ecg-grid)" />
                    <path
                      d={generateEcgPath(600, 96, selectedBed.vitals.heart_rate, animPhase * 1.5)}
                      fill="none"
                      stroke={selectedBed.alarmActive ? '#ef4444' : '#10b981'}
                      strokeWidth="2.2"
                      strokeLinecap="round"
                    />
                  </svg>
                </div>

                {/* SpO2 Plethysmograph Waveform */}
                <div className="mt-3 flex items-center justify-between text-xs font-mono mb-1">
                  <span className="text-cyan-400 font-bold flex items-center gap-1">
                    <Wind className="h-3 w-3" /> SpO2 Plethysmogram
                  </span>
                  <span className="text-slate-500">PI: 4.8% &bull; Signal Quality: Optimal</span>
                </div>
                <div className="w-full h-16 overflow-hidden rounded-lg bg-slate-950 border border-slate-800/80 flex items-center">
                  <svg className="w-full h-16" preserveAspectRatio="none" viewBox="0 0 600 64">
                    <path
                      d={generatePlethPath(600, 64, animPhase * 1.2)}
                      fill="none"
                      stroke="#06b6d4"
                      strokeWidth="2"
                      strokeLinecap="round"
                    />
                  </svg>
                </div>
              </div>

              {/* Comprehensive Vitals Parameter Deck */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
                  <span className="text-xs text-rose-400 font-semibold flex items-center gap-1">
                    <Heart className="h-3.5 w-3.5" /> Heart Rate
                  </span>
                  <p className="mt-2 text-2xl font-black font-mono text-white">{selectedBed.vitals.heart_rate} <span className="text-xs font-normal text-slate-400">bpm</span></p>
                  <p className="mt-1 text-[11px] text-slate-400">Normal range: 60-100</p>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
                  <span className="text-xs text-cyan-400 font-semibold flex items-center gap-1">
                    <Wind className="h-3.5 w-3.5" /> SpO2 Saturation
                  </span>
                  <p className="mt-2 text-2xl font-black font-mono text-cyan-300">{selectedBed.vitals.oxygen_saturation}%</p>
                  <p className="mt-1 text-[11px] text-slate-400">{selectedBed.supplementalOxygen ? 'On Supplemental O2' : 'Room Air'}</p>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
                  <span className="text-xs text-amber-300 font-semibold">NIBP (Blood Pressure)</span>
                  <p className="mt-2 text-xl font-black font-mono text-white">
                    {selectedBed.vitals.blood_pressure_sys}/{selectedBed.vitals.blood_pressure_dia}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">
                    MAP: {calculateMap(selectedBed.vitals.blood_pressure_sys, selectedBed.vitals.blood_pressure_dia)} mmHg
                  </p>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
                  <span className="text-xs text-emerald-400 font-semibold flex items-center gap-1">
                    <Zap className="h-3.5 w-3.5" /> NEWS2 Score
                  </span>
                  <p className="mt-2 text-2xl font-black font-mono text-white">
                    {selectedBed.news2Score}
                    <span className="text-xs font-normal text-slate-400 ml-1">
                      {selectedBed.news2Score >= 7 ? '(Critical)' : selectedBed.news2Score >= 5 ? '(Medium)' : '(Low)'}
                    </span>
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">Royal College of Physicians</p>
                </div>
              </div>

              {/* Additional Clinical Context */}
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2 text-xs">
                <div className="flex justify-between border-b border-slate-800/80 pb-2">
                  <span className="text-slate-400">Chief Complaint:</span>
                  <span className="text-white font-medium">{selectedBed.chiefComplaint}</span>
                </div>
                <div className="flex justify-between border-b border-slate-800/80 pb-2">
                  <span className="text-slate-400">Consciousness Level (AVPU):</span>
                  <span className="text-cyan-300 font-mono font-medium">{selectedBed.vitals.consciousness_level}</span>
                </div>
                <div className="flex justify-between border-b border-slate-800/80 pb-2">
                  <span className="text-slate-400">Pain Level (0-10):</span>
                  <span className="text-amber-400 font-mono font-medium">{selectedBed.vitals.pain_level} / 10</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Body Temperature:</span>
                  <span className="text-slate-200 font-mono">{selectedBed.vitals.temperature_c} °C</span>
                </div>
              </div>

              {/* Historical Telemetry Trend Table */}
              <div>
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2 flex items-center gap-1.5">
                  <TrendingUp className="h-3.5 w-3.5 text-cyan-400" />
                  Telemetry Trend History (Last 30 mins)
                </h4>
                <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-950">
                  <table className="w-full text-left text-xs font-mono">
                    <thead className="border-b border-slate-800 bg-slate-900/60 text-slate-400 text-[11px]">
                      <tr>
                        <th className="py-2 px-3">Time</th>
                        <th className="py-2 px-3">Heart Rate</th>
                        <th className="py-2 px-3">SpO2</th>
                        <th className="py-2 px-3">Mean Art. Pressure</th>
                        <th className="py-2 px-3">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60 text-slate-300">
                      {selectedBed.trendHistory.map((t, idx) => (
                        <tr key={idx} className="hover:bg-slate-900/40">
                          <td className="py-2 px-3 text-slate-400">{t.time}</td>
                          <td className="py-2 px-3 font-semibold text-rose-300">{t.hr} bpm</td>
                          <td className="py-2 px-3 text-cyan-300">{t.spo2}%</td>
                          <td className="py-2 px-3 text-amber-300">{t.map} mmHg</td>
                          <td className="py-2 px-3">
                            <span className="text-[10px] px-2 py-0.5 rounded bg-slate-800 text-slate-300">Recorded</span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>

            {/* Modal Footer */}
            <div className="border-t border-slate-800 bg-slate-950 px-6 py-3 flex items-center justify-between text-xs text-slate-400">
              <span>Decision Support Telemetry &bull; Verify observations at bedside</span>
              <button
                onClick={() => setSelectedBed(null)}
                className="rounded-lg bg-slate-800 hover:bg-slate-700 px-4 py-1.5 text-xs font-semibold text-white transition"
              >
                Close Monitor
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default TelemetryDashboard;
