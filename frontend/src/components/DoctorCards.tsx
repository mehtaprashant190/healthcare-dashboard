import React from 'react';
import { UserCheck, User, CheckCheck, Zap } from 'lucide-react';
import { Doctor } from '../types';

interface DoctorCardsProps {
  doctors: Doctor[];
  onToggleBreak: (doctorId: string) => void;
  onFinishConsultation: (doctorId: string) => void;
}

export const DoctorCards: React.FC<DoctorCardsProps> = ({
  doctors,
  onToggleBreak,
  onFinishConsultation,
}) => {
  const activeCount = doctors.filter((d) => d.status !== 'Off Duty').length;

  return (
    <section className="bg-slate-900 rounded-2xl border border-slate-800/80 p-5 shadow-sm space-y-4">
      {/* Section Header */}
      <div className="flex items-center justify-between border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <UserCheck className="w-4 h-4 text-emerald-400" />
              Doctor Availability & Staffing
            </h2>
            <span className="text-xs font-mono px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
              {activeCount} Active / {doctors.length} Total
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-0.5">
            Real-time room occupancy, consultation progress, and clinical workloads
          </p>
        </div>
      </div>

      {/* Cards List */}
      <div className="space-y-3.5 max-h-[750px] overflow-y-auto pr-1">
        {doctors.map((d) => {
          const isConsulting = d.status === 'In Consultation';
          const isAvailable = d.status === 'Available';
          const isOnBreak = d.status === 'On Break';

          let statusColor = 'bg-slate-800 text-slate-400 border-slate-700';
          if (isAvailable) statusColor = 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30';
          else if (isConsulting) statusColor = 'bg-blue-500/20 text-blue-400 border-blue-500/30';
          else if (isOnBreak) statusColor = 'bg-amber-500/20 text-amber-400 border-amber-500/30';

          return (
            <div
              key={d.id}
              className="bg-slate-950/80 rounded-xl border border-slate-800/80 p-4 space-y-3 hover:border-slate-700 transition"
            >
              {/* Doctor Header */}
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div
                    className="w-10 h-10 rounded-full flex items-center justify-center font-bold text-white text-xs border border-white/10"
                    style={{ background: d.avatar_color || '#3b82f6' }}
                  >
                    {d.name.split(' ').map((n) => n[0]).slice(0, 2).join('')}
                  </div>
                  <div>
                    <h4 className="text-xs font-bold text-white flex items-center gap-1.5">
                      {d.name}
                      <span className="text-[10px] font-normal text-slate-400">({d.room_number})</span>
                    </h4>
                    <p className="text-[11px] text-slate-400">{d.specialty}</p>
                  </div>
                </div>

                <span className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border ${statusColor} shrink-0`}>
                  {d.status}
                </span>
              </div>

              {/* Consultation Progress Bar if Busy */}
              {isConsulting && (
                <div className="bg-slate-900/90 rounded-lg p-2.5 border border-slate-800 space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-300 font-medium truncate flex items-center gap-1.5">
                      <User className="w-3.5 h-3.5 text-blue-400" />
                      {d.current_patient_name || 'Patient in bay'}
                    </span>
                    <span className="text-[10px] font-mono text-blue-400 font-bold">
                      {Math.round(d.consultation_progress_pct)}%
                    </span>
                  </div>
                  <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-blue-500 to-cyan-400 rounded-full transition-all duration-300"
                      style={{ width: `${d.consultation_progress_pct}%` }}
                    />
                  </div>
                  <div className="flex items-center justify-between text-[10px] text-slate-500 font-mono">
                    <span>Elapsed: {Math.round(d.consultation_elapsed_min)}m</span>
                    <span>Remaining: ~{Math.round(d.consultation_remaining_min)}m</span>
                  </div>
                </div>
              )}

              {/* Workload Metrics & Quick Actions */}
              <div className="flex items-center justify-between pt-2 border-t border-slate-800/80 text-[11px] text-slate-400">
                <div className="flex items-center gap-3">
                  <span title="Patients Seen Today">
                    <CheckCheck className="w-3.5 h-3.5 inline text-emerald-400 mr-0.5" />
                    {d.patients_treated_today} treated
                  </span>
                  <span title="Fatigue Level" className={d.fatigue_score > 60 ? 'text-amber-400 font-semibold' : ''}>
                    <Zap className="w-3.5 h-3.5 inline mr-0.5" />
                    {Math.round(d.fatigue_score)}% stress
                  </span>
                </div>

                <div className="flex items-center gap-1.5">
                  {isConsulting ? (
                    <button
                      onClick={() => onFinishConsultation(d.id)}
                      className="px-2 py-1 rounded bg-blue-600/30 hover:bg-blue-600 text-blue-300 hover:text-white text-[10px] font-bold border border-blue-500/40 transition"
                    >
                      Discharge Bay
                    </button>
                  ) : (
                    <button
                      onClick={() => onToggleBreak(d.id)}
                      className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-[10px] border border-slate-700 transition"
                    >
                      {isOnBreak ? 'End Break' : 'Take Break'}
                    </button>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
};
