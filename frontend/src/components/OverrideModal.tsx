import React, { useState } from 'react';
import { Edit3, X } from 'lucide-react';
import { Patient } from '../types';

interface OverrideModalProps {
  patient: Patient | null;
  onClose: () => void;
  onSubmit: (patientId: string, score: number, reason: string) => void;
}

export const OverrideModal: React.FC<OverrideModalProps> = ({
  patient,
  onClose,
  onSubmit,
}) => {
  if (!patient) return null;

  const [score, setScore] = useState(patient.dynamic_priority);
  const [reason, setReason] = useState('Clinical bedside deterioration observed');

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-md flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-2xl space-y-4">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <h4 className="text-sm font-bold text-white flex items-center gap-2">
            <Edit3 className="w-4 h-4 text-blue-400" />
            Clinician Manual Priority Override
          </h4>
          <button onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        <p className="text-xs text-slate-400">
          Adjust the dynamic priority score of patient <strong className="text-white">{patient.name}</strong> ({patient.id}).
        </p>

        <div>
          <label className="block text-xs font-semibold text-slate-300 mb-1">New Priority Score (0 - 100)</label>
          <input
            type="number"
            min={0}
            max={100}
            step={0.5}
            value={score}
            onChange={(e) => setScore(parseFloat(e.target.value) || 0)}
            className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-300 mb-1">Clinical Justification</label>
          <input
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500"
          />
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <button onClick={onClose} className="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 text-xs">
            Cancel
          </button>
          <button
            onClick={() => onSubmit(patient.id, score, reason)}
            className="px-4 py-1.5 rounded-lg bg-blue-600 text-white font-bold text-xs"
          >
            Apply Override
          </button>
        </div>
      </div>
    </div>
  );
};
