import React, { useState } from 'react';
import { Layers, Search, Clock, Sliders, Trash2, Flame, CheckCircle } from 'lucide-react';
import { Patient } from '../types';

interface DynamicQueueTableProps {
  queue: Patient[];
  onOpenOverride: (patient: Patient) => void;
  onDischarge: (patientId: string) => void;
}

export const DynamicQueueTable: React.FC<DynamicQueueTableProps> = ({
  queue,
  onOpenOverride,
  onDischarge,
}) => {
  const [search, setSearch] = useState('');
  const [urgencyFilter, setUrgencyFilter] = useState('all');

  const filteredQueue = queue.filter((p) => {
    const matchSearch =
      p.name.toLowerCase().includes(search.toLowerCase()) ||
      p.id.toLowerCase().includes(search.toLowerCase()) ||
      p.chief_complaint.toLowerCase().includes(search.toLowerCase());
    const matchUrgency =
      urgencyFilter === 'all' ||
      p.triage.urgency_category.toLowerCase() === urgencyFilter.toLowerCase();
    return matchSearch && matchUrgency;
  });

  const getUrgencyColors = (esi: number) => {
    switch (esi) {
      case 1:
        return { bg: 'bg-red-500/20', text: 'text-red-400', border: 'border-red-500/30', dot: 'bg-red-500 animate-ping' };
      case 2:
        return { bg: 'bg-orange-500/20', text: 'text-orange-400', border: 'border-orange-500/30', dot: 'bg-orange-500' };
      case 3:
        return { bg: 'bg-yellow-500/20', text: 'text-yellow-400', border: 'border-yellow-500/30', dot: 'bg-yellow-500' };
      case 4:
        return { bg: 'bg-blue-500/20', text: 'text-blue-400', border: 'border-blue-500/30', dot: 'bg-blue-500' };
      default:
        return { bg: 'bg-emerald-500/20', text: 'text-emerald-400', border: 'border-emerald-500/30', dot: 'bg-emerald-500' };
    }
  };

  return (
    <section className="bg-slate-900 rounded-2xl border border-slate-800/80 overflow-hidden shadow-sm flex flex-col">
      {/* Header with Search and Filters */}
      <div className="p-5 border-b border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <Layers className="w-4 h-4 text-blue-400" />
              Dynamic Priority Queue
            </h2>
            <span className="text-xs font-mono px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
              {filteredQueue.length} Patients
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-0.5">
            Real-time anti-starvation dynamic scheduling with NEWS2 deterioration scoring
          </p>
        </div>

        {/* Filter controls */}
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
            <input
              type="text"
              placeholder="Search patient or symptoms..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="bg-slate-950 border border-slate-700 text-xs rounded-lg pl-8 pr-3 py-1.5 text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500 w-48 sm:w-56"
            />
          </div>
          <select
            value={urgencyFilter}
            onChange={(e) => setUrgencyFilter(e.target.value)}
            className="bg-slate-950 border border-slate-700 text-xs rounded-lg px-2.5 py-1.5 text-slate-300 focus:outline-none focus:border-blue-500"
          >
            <option value="all">All Urgencies</option>
            <option value="Resuscitation">Resuscitation (ESI 1)</option>
            <option value="Emergent">Emergent (ESI 2)</option>
            <option value="Urgent">Urgent (ESI 3)</option>
            <option value="Less Urgent">Less Urgent (ESI 4)</option>
            <option value="Non-Urgent">Non-Urgent (ESI 5)</option>
          </select>
        </div>
      </div>

      {/* Queue Table */}
      <div className="overflow-x-auto min-h-[420px]">
        {filteredQueue.length === 0 ? (
          <div className="flex flex-col items-center justify-center p-12 text-center text-slate-500">
            <CheckCircle className="w-12 h-12 text-slate-600 mb-2" />
            <p className="text-sm font-medium text-slate-400">Queue is Clear</p>
            <p className="text-xs text-slate-500">No patients waiting in the acute care queue.</p>
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/60 text-slate-400 font-semibold uppercase tracking-wider border-b border-slate-800/80">
              <tr>
                <th className="py-3 px-4">Priority</th>
                <th className="py-3 px-4">Patient</th>
                <th className="py-3 px-4">Triage / Urgency</th>
                <th className="py-3 px-4">Vitals & Symptoms</th>
                <th className="py-3 px-4">Elapsed / ETA</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filteredQueue.map((p, idx) => {
                const colors = getUrgencyColors(p.triage.esi_level);
                const isCritical = p.triage.esi_level === 1 || p.triage.esi_level === 2;

                return (
                  <tr key={p.id} className="hover:bg-slate-800/40 transition group border-b border-slate-800/50">
                    {/* Priority Score */}
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-1.5">
                        <span className={`font-mono text-sm font-bold ${isCritical ? 'text-red-400' : 'text-slate-200'}`}>
                          {p.dynamic_priority}
                        </span>
                        {isCritical && <Flame className="w-3.5 h-3.5 text-red-500 animate-pulse" />}
                      </div>
                      <span className="text-[10px] text-slate-500 font-mono">#{idx + 1} in line</span>
                    </td>

                    {/* Patient Name & Details */}
                    <td className="py-3 px-4">
                      <div className="font-bold text-white">{p.name}</div>
                      <div className="text-[11px] text-slate-400 font-mono">
                        {p.id} &bull; {p.age}y &bull; {p.gender}
                      </div>
                    </td>

                    {/* Urgency Badge */}
                    <td className="py-3 px-4">
                      <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold ${colors.bg} ${colors.text} border ${colors.border}`}>
                        <span className={`w-1.5 h-1.5 rounded-full ${colors.dot}`} />
                        ESI {p.triage.esi_level}: {p.triage.urgency_category}
                      </span>
                    </td>

                    {/* Vitals & Complaint */}
                    <td className="py-3 px-4 max-w-xs">
                      <p className="text-xs text-slate-200 truncate font-medium" title={p.chief_complaint}>
                        {p.chief_complaint}
                      </p>
                      <div className="flex flex-wrap gap-2 text-[10px] text-slate-400 font-mono mt-1">
                        <span>HR: <strong className="text-slate-200">{p.vitals.heart_rate}</strong></span>
                        <span>BP: <strong className="text-slate-200">{p.vitals.blood_pressure_sys}/{p.vitals.blood_pressure_dia}</strong></span>
                        <span>SpO2: <strong className={p.vitals.oxygen_saturation < 92 ? 'text-red-400 font-bold' : 'text-slate-200'}>{p.vitals.oxygen_saturation}%</strong></span>
                        <span>Pain: <strong className="text-amber-400">{p.vitals.pain_level}/10</strong></span>
                      </div>
                    </td>

                    {/* Elapsed & Predicted Wait Time */}
                    <td className="py-3 px-4 whitespace-nowrap">
                      <div className="text-xs text-slate-300 font-mono flex items-center gap-1">
                        <Clock className="w-3 h-3 text-slate-500" />
                        Waited: <strong className="text-white">{Math.round(p.elapsed_wait_time_minutes)}m</strong>
                      </div>
                      <div className={`text-[11px] font-mono mt-0.5 ${p.predicted_wait_time_minutes <= 5 ? 'text-emerald-400 font-semibold' : 'text-amber-400'}`}>
                        ETA: ~{Math.round(p.predicted_wait_time_minutes)} mins
                      </div>
                    </td>

                    {/* Action buttons */}
                    <td className="py-3 px-4 text-right whitespace-nowrap">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          onClick={() => onOpenOverride(p)}
                          title="Clinician Priority Override"
                          className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition"
                        >
                          <Sliders className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => onDischarge(p.id)}
                          title="Discharge / Remove"
                          className="p-1.5 rounded-lg bg-slate-800 hover:bg-red-950 text-slate-400 hover:text-red-400 transition"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* Footer */}
      <div className="px-5 py-3 bg-slate-950/40 border-t border-slate-800/80 flex items-center justify-between text-xs text-slate-500">
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-blue-500" />
          Dynamic priority automatically ages waiting patients to avoid queue starvation.
        </span>
        <span className="font-mono">Real-Time Sync</span>
      </div>
    </section>
  );
};
