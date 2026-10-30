import React from 'react';
import { Activity, Sliders, UserPlus, Cpu, AlertTriangle } from 'lucide-react';
import { SimulationConfig } from '../types';

interface NavbarProps {
  simulation: SimulationConfig;
  isConnected: boolean;
  onOpenPatientModal: () => void;
  onOpenSimulationDrawer: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  simulation,
  isConnected,
  onOpenPatientModal,
  onOpenSimulationDrawer,
}) => {
  return (
    <header className="sticky top-0 z-40 bg-slate-900/90 backdrop-blur-md border-b border-slate-800 px-4 lg:px-8 py-3 transition-all">
      <div className="max-w-[1720px] mx-auto flex items-center justify-between gap-4">
        
        {/* Hospital Branding */}
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-blue-600 to-cyan-400 flex items-center justify-center shadow-lg shadow-blue-500/20 text-white font-bold text-xl">
            <Activity className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="font-bold text-lg tracking-tight text-white flex items-center gap-1.5">
                AegisHealth <span className="text-xs px-2 py-0.5 rounded-full bg-blue-500/20 text-blue-400 font-mono font-medium border border-blue-500/30">AI Triage OS</span>
              </h1>
            </div>
            <p className="text-xs text-slate-400">Emergency & Acute Resuscitation Center &bull; Level 1 Trauma</p>
          </div>
        </div>

        {/* Simulation Status & Live Connection Indicator */}
        <div className="hidden md:flex items-center gap-3">
          {/* Live WebSocket Status */}
          <div className={`flex items-center gap-2 px-3 py-1.5 rounded-lg border text-xs font-medium transition ${
            isConnected
              ? 'bg-emerald-950/60 border-emerald-800/60 text-emerald-400'
              : 'bg-amber-950/60 border-amber-800/60 text-amber-400'
          }`}>
            <span className={`w-2 h-2 rounded-full ${isConnected ? 'bg-emerald-400 animate-ping' : 'bg-amber-400'}`}></span>
            <span>{isConnected ? 'Live Feed Active' : 'Connecting...'}</span>
          </div>

          {/* Simulation State Badge */}
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-slate-300 text-xs font-mono">
            <Cpu className="w-3.5 h-3.5 text-blue-400" />
            <span>SIM: <strong className={simulation.is_running ? 'text-emerald-400' : 'text-amber-400'}>{simulation.is_running ? 'RUNNING' : 'PAUSED'}</strong></span>
            <span className="text-slate-500">|</span>
            <span className="text-slate-400">{simulation.speed_multiplier}x</span>
          </div>

          {/* Surge Alert Badge */}
          {simulation.surge_mode_active && (
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-red-950/80 border border-red-700 text-red-300 text-xs font-bold animate-pulse">
              <AlertTriangle className="w-4 h-4 text-red-400" />
              <span>MASS CASUALTY SURGE ACTIVE</span>
            </div>
          )}
        </div>

        {/* Header Actions */}
        <div className="flex items-center gap-2.5">
          <button
            onClick={onOpenSimulationDrawer}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium border border-slate-700 transition"
          >
            <Sliders className="w-4 h-4 text-slate-400" />
            <span className="hidden sm:inline">Simulation Controls</span>
          </button>

          <button
            onClick={onOpenPatientModal}
            className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold shadow-md shadow-blue-600/30 transition"
          >
            <UserPlus className="w-4 h-4" />
            <span>New Patient & AI Triage</span>
          </button>
        </div>

      </div>
    </header>
  );
};
