import React from 'react';
import { Sliders, ChevronDown, UserPlus, Stethoscope, FastForward, Pause, Play, RotateCcw, AlertTriangle } from 'lucide-react';
import { SimulationConfig } from '../types';

interface SimulationDrawerProps {
  isOpen: boolean;
  simulation: SimulationConfig;
  onClose: () => void;
  onUpdateConfig: (config: Partial<SimulationConfig>) => void;
  onTogglePlayPause: () => void;
  onReset: () => void;
  onTriggerSurge: () => void;
}

export const SimulationDrawer: React.FC<SimulationDrawerProps> = ({
  isOpen,
  simulation,
  onClose,
  onUpdateConfig,
  onTogglePlayPause,
  onReset,
  onTriggerSurge,
}) => {
  return (
    <div
      className={`fixed inset-x-0 bottom-0 z-50 transform transition-transform duration-300 ease-in-out bg-slate-900/95 backdrop-blur-xl border-t border-slate-800 shadow-2xl ${
        isOpen ? 'translate-y-0' : 'translate-y-full'
      }`}
    >
      <div className="max-w-[1720px] mx-auto p-5 sm:p-6 space-y-5">
        {/* Drawer Header */}
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-purple-500/10 border border-purple-500/30 text-purple-400">
              <Sliders className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                Hospital Simulation & Stress Testing Engine
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-purple-500/20 text-purple-300 border border-purple-500/30">
                  Poisson Process
                </span>
              </h3>
              <p className="text-xs text-slate-400">
                Adjust clinical arrival rates, doctor shift capacity, simulation speed, or inject mass casualties
              </p>
            </div>
          </div>

          <button onClick={onClose} className="text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 transition">
            <ChevronDown className="w-5 h-5" />
          </button>
        </div>

        {/* Controls Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {/* Arrival Rate Slider */}
          <div className="bg-slate-950/60 p-4 rounded-xl border border-slate-800/80 space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-slate-300 flex items-center gap-1.5">
                <UserPlus className="w-3.5 h-3.5 text-blue-400" />
                Patient Arrival Rate
              </label>
              <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-blue-500/20 text-blue-400 border border-blue-500/30">
                {simulation.arrival_rate_per_hour} / hr
              </span>
            </div>
            <input
              type="range"
              min="2"
              max="60"
              value={simulation.arrival_rate_per_hour}
              onChange={(e) => onUpdateConfig({ arrival_rate_per_hour: parseFloat(e.target.value) })}
              className="w-full accent-blue-500 cursor-pointer"
            />
            <div className="flex justify-between text-[10px] text-slate-500">
              <span>Low (2/hr)</span>
              <span>Nominal (18/hr)</span>
              <span>Overload (60/hr)</span>
            </div>
          </div>

          {/* Doctor Count Slider */}
          <div className="bg-slate-950/60 p-4 rounded-xl border border-slate-800/80 space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-slate-300 flex items-center gap-1.5">
                <Stethoscope className="w-3.5 h-3.5 text-emerald-400" />
                Active Doctor Staffing
              </label>
              <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400 border border-emerald-500/30">
                {simulation.active_doctor_count} Doctors
              </span>
            </div>
            <input
              type="range"
              min="1"
              max="6"
              value={simulation.active_doctor_count}
              onChange={(e) => onUpdateConfig({ active_doctor_count: parseInt(e.target.value) })}
              className="w-full accent-emerald-500 cursor-pointer"
            />
            <div className="flex justify-between text-[10px] text-slate-500">
              <span>1 Bay</span>
              <span>3 Bays</span>
              <span>6 Full Staff</span>
            </div>
          </div>

          {/* Speed Buttons */}
          <div className="bg-slate-950/60 p-4 rounded-xl border border-slate-800/80 space-y-2">
            <label className="text-xs font-semibold text-slate-300 flex items-center gap-1.5">
              <FastForward className="w-3.5 h-3.5 text-amber-400" />
              Simulation Clock Speed
            </label>
            <div className="grid grid-cols-4 gap-1.5 pt-1">
              {[0.5, 1.0, 2.0, 5.0].map((speed) => (
                <button
                  key={speed}
                  onClick={() => onUpdateConfig({ speed_multiplier: speed })}
                  className={`py-1.5 rounded text-xs font-mono border transition ${
                    simulation.speed_multiplier === speed
                      ? 'bg-blue-600 text-white font-bold border-blue-500'
                      : 'bg-slate-800 text-slate-300 border-slate-700 hover:bg-slate-700'
                  }`}
                >
                  {speed}x
                </button>
              ))}
            </div>
          </div>

          {/* Action Triggers */}
          <div className="bg-slate-950/60 p-4 rounded-xl border border-slate-800/80 flex flex-col justify-between gap-2.5">
            <div className="flex items-center gap-2">
              <button
                onClick={onTogglePlayPause}
                className={`flex-1 py-2 px-3 rounded-lg text-white text-xs font-bold flex items-center justify-center gap-1.5 transition shadow ${
                  simulation.is_running
                    ? 'bg-amber-600 hover:bg-amber-500'
                    : 'bg-emerald-600 hover:bg-emerald-500'
                }`}
              >
                {simulation.is_running ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                <span>{simulation.is_running ? 'Pause Sim' : 'Start Sim'}</span>
              </button>
              <button
                onClick={onReset}
                title="Reset Simulation"
                className="py-2 px-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium border border-slate-700 transition"
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </button>
            </div>

            <button
              onClick={onTriggerSurge}
              className="w-full py-2 px-3 rounded-lg bg-red-600 hover:bg-red-500 text-white text-xs font-bold flex items-center justify-center gap-1.5 transition shadow-lg shadow-red-600/20"
            >
              <AlertTriangle className="w-3.5 h-3.5" />
              <span>🚨 Trigger Mass Casualty Surge</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
