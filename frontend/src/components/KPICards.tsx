import React from 'react';
import { Users, AlertOctagon, Stethoscope, Clock, TrendingUp, CheckCircle2, Sparkles } from 'lucide-react';
import { KPISummary } from '../types';

interface KPICardsProps {
  kpis: KPISummary;
  doctorCount: number;
}

export const KPICards: React.FC<KPICardsProps> = ({ kpis, doctorCount }) => {
  const isHighLoad = (kpis.total_waiting || 0) > 8;

  return (
    <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4.5">
      {/* Card 1: Total Waiting */}
      <div className="relative overflow-hidden rounded-2xl bg-slate-900 border border-slate-800/80 p-5 shadow-sm hover:border-slate-700 transition">
        <div className="flex items-start justify-between">
          <div>
            <p className="text-xs font-medium tracking-wider uppercase text-slate-400">Total Waiting</p>
            <h3 className="text-3xl font-extrabold text-white mt-1.5 tracking-tight">
              {kpis.total_waiting ?? 0}
            </h3>
          </div>
          <div className="p-3 rounded-xl bg-blue-500/10 border border-blue-500/20 text-blue-400">
            <Users className="w-6 h-6" />
          </div>
        </div>
        <div className="mt-4 flex items-center justify-between text-xs text-slate-400 pt-3 border-t border-slate-800/80">
          <span className="flex items-center gap-1 text-emerald-400 font-medium">
            <TrendingUp className="w-3.5 h-3.5" /> Live Queue
          </span>
          <span>{isHighLoad ? 'Stress: High Load' : 'Capacity: Optimal'}</span>
        </div>
      </div>

      {/* Card 2: Emergency Cases (ESI 1 & 2) */}
      <div className="relative overflow-hidden rounded-2xl bg-slate-900 border border-slate-800/80 p-5 shadow-sm hover:border-slate-700 transition">
        <div className="flex items-start justify-between">
          <div>
            <p className="text-xs font-medium tracking-wider uppercase text-slate-400">Emergency Cases</p>
            <div className="flex items-baseline gap-2 mt-1.5">
              <h3 className="text-3xl font-extrabold text-red-400 tracking-tight">
                {kpis.emergency_cases ?? 0}
              </h3>
              <span className="text-xs px-2 py-0.5 rounded-full bg-red-500/20 text-red-400 font-semibold border border-red-500/30">
                ESI 1 & 2
              </span>
            </div>
          </div>
          <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400">
            <AlertOctagon className="w-6 h-6" />
          </div>
        </div>
        <div className="mt-4 flex items-center justify-between text-xs text-slate-400 pt-3 border-t border-slate-800/80">
          <span className="text-red-400 flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-red-500 animate-ping"></span> High Priority
          </span>
          <span>Target: &lt;10m eval</span>
        </div>
      </div>

      {/* Card 3: Available Doctors */}
      <div className="relative overflow-hidden rounded-2xl bg-slate-900 border border-slate-800/80 p-5 shadow-sm hover:border-slate-700 transition">
        <div className="flex items-start justify-between">
          <div>
            <p className="text-xs font-medium tracking-wider uppercase text-slate-400">Available Doctors</p>
            <div className="flex items-baseline gap-2 mt-1.5">
              <h3 className="text-3xl font-extrabold text-emerald-400 tracking-tight">
                {kpis.available_doctors ?? 0}
              </h3>
              <span className="text-xs text-slate-400 font-mono">
                / {doctorCount || 6} on duty
              </span>
            </div>
          </div>
          <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
            <Stethoscope className="w-6 h-6" />
          </div>
        </div>
        <div className="mt-4 flex items-center justify-between text-xs text-slate-400 pt-3 border-t border-slate-800/80">
          <span className="text-slate-400 flex items-center gap-1">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" /> Active Beds
          </span>
          <span className="font-mono text-slate-300">{kpis.bed_occupancy_rate ?? 0}% capacity</span>
        </div>
      </div>

      {/* Card 4: Avg Predicted Wait Time */}
      <div className="relative overflow-hidden rounded-2xl bg-slate-900 border border-slate-800/80 p-5 shadow-sm hover:border-slate-700 transition">
        <div className="flex items-start justify-between">
          <div>
            <p className="text-xs font-medium tracking-wider uppercase text-slate-400">Avg Predicted Wait</p>
            <div className="flex items-baseline gap-1 mt-1.5">
              <h3 className="text-3xl font-extrabold text-amber-400 tracking-tight">
                {kpis.avg_predicted_wait_time ?? 0}
              </h3>
              <span className="text-sm font-medium text-slate-400">mins</span>
            </div>
          </div>
          <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-400">
            <Clock className="w-6 h-6" />
          </div>
        </div>
        <div className="mt-4 flex items-center justify-between text-xs text-slate-400 pt-3 border-t border-slate-800/80">
          <span className="text-amber-400 flex items-center gap-1 font-mono">
            <Sparkles className="w-3.5 h-3.5" /> AI Calculated
          </span>
          <span className="text-slate-300">{kpis.total_treated_today ?? 0} discharged today</span>
        </div>
      </div>
    </section>
  );
};
