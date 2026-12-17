import React, { useEffect, useState } from 'react';
import { apiRequest } from '../services/clinicApi';
import {
  Activity,
  ShieldCheck,
  HeartPulse,
  Clock,
  Sparkles,
  Lock,
  UserCheck,
  AlertCircle,
  CheckCircle2,
  Stethoscope,
  Users,
} from 'lucide-react';

export interface SignedInUser {
  id: string;
  email: string;
  role: 'platform_owner' | 'patient' | 'doctor' | 'nurse' | 'reception' | 'lab' | 'pharmacy' | 'admin';
  status: string;
  full_name: string;
  hospital_id?: string;
  hospital_name?: string;
  memberships?: Array<{ hospital_id: string; hospital_name: string; role: string; status: string }>;
  specialty?: string;
  age?: number;
  gender?: string;
}

interface AuthGateProps {
  onSignedIn: (user: SignedInUser) => void;
}

type HospitalOption = { id: string; name: string; slug: string };
type Mode = 'signin' | 'signup' | 'setup-admin' | 'accept-invitation';

const fieldClass =
  'w-full rounded-xl border border-slate-700/80 bg-slate-950 px-4 py-3 text-base text-white placeholder:text-slate-600 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500 transition';
const labelClass = 'block text-sm font-medium text-slate-300 mb-1.5';

export const AuthGate: React.FC<AuthGateProps> = ({ onSignedIn }) => {
  const [mode, setMode] = useState<Mode>('signin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [name, setName] = useState('');
  const [role, setRole] = useState('patient');
  const [hospitalId, setHospitalId] = useState(localStorage.getItem('clinic_hospital_id') || '');
  const [applicationHospitalName, setApplicationHospitalName] = useState('');
  const [applicationHospitalSlug, setApplicationHospitalSlug] = useState('');
  const [hospitals, setHospitals] = useState<HospitalOption[]>([]);
  const [invitationToken, setInvitationToken] = useState('');
  const [specialty, setSpecialty] = useState('Emergency Medicine');
  const [age, setAge] = useState('');
  const [ageMonths, setAgeMonths] = useState('');
  const [gender, setGender] = useState('Other');
  const [consent, setConsent] = useState(false);
  const [adminSetupRequired, setAdminSetupRequired] = useState(false);
  const [adminSetupAvailable, setAdminSetupAvailable] = useState(false);
  const [adminSetupCheckFailed, setAdminSetupCheckFailed] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiRequest<{ setup_required: boolean; setup_available: boolean }>('/api/auth/setup-status')
      .then(result => {
        setAdminSetupRequired(result.setup_required);
        setAdminSetupAvailable(result.setup_available);
      })
      .catch(() => {
        setAdminSetupRequired(false);
        setAdminSetupAvailable(false);
        setAdminSetupCheckFailed(true);
      });
    apiRequest<HospitalOption[]>('/api/auth/hospitals')
      .then(setHospitals)
      .catch(() => setHospitals([]));
  }, []);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError('');
    setMessage('');
    setBusy(true);
    try {
      if (mode === 'setup-admin') {
        if (password !== confirmPassword) throw new Error('The passwords do not match.');
        const result = await apiRequest<{ user: SignedInUser }>('/api/auth/bootstrap-admin', 'POST', {
          email,
          password,
          full_name: name,
        });
        localStorage.removeItem('clinic_hospital_id');
        onSignedIn(result.user);
        return;
      }
      if (mode === 'accept-invitation') {
        if (password !== confirmPassword) throw new Error('The passwords do not match.');
        const result = await apiRequest<{ status: string; email: string }>('/api/auth/accept-invitation', 'POST', {
          token: invitationToken,
          full_name: name,
          password,
          specialty,
        });
        setEmail(result.email);
        setPassword('');
        setConfirmPassword('');
        setInvitationToken('');
        setMode('signin');
        setMessage(result.status === 'active'
          ? 'Hospital administrator account created. Sign in to manage your hospital.'
          : 'Invitation accepted. A hospital administrator must approve your staff account.');
        return;
      }
      if (mode === 'signup') {
        if (role === 'hospital_admin') {
          if (password !== confirmPassword) throw new Error('The passwords do not match.');
          await apiRequest('/api/auth/hospital-admin-requests', 'POST', {
            email,
            password,
            full_name: name,
            hospital_name: applicationHospitalName,
            hospital_slug: applicationHospitalSlug || null,
            consent,
          });
          setPassword('');
          setConfirmPassword('');
          setMode('signin');
          setMessage('Your hospital administrator application has been submitted for platform-owner approval. You can sign in after approval.');
          return;
        }
        const result = await apiRequest<{ status: string; message: string }>('/api/auth/signup', 'POST', {
          email,
          password,
          full_name: name,
          role,
          hospital_id: hospitalId,
          specialty,
          ...(role === 'patient'
            ? {
                age: Number(age),
                age_months: Number(age) === 0 ? Number(ageMonths) : null,
                gender,
              }
            : {}),
          consent,
        });
        if (result.status === 'pending') {
          setMessage(`${result.message} An administrator can now approve this account.`);
          setMode('signin');
          setPassword('');
          return;
        }
      }
      const result = await apiRequest<{ user: SignedInUser }>('/api/auth/login', 'POST', {
        email,
        password,
        hospital_id: hospitalId || null,
      });
      if (result.user.hospital_id) localStorage.setItem('clinic_hospital_id', result.user.hospital_id);
      else localStorage.removeItem('clinic_hospital_id');
      onSignedIn(result.user);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to complete the request.');
    } finally {
      setBusy(false);
    }
  };

  const signInMode = mode === 'signin';
  const setupMode = mode === 'setup-admin';
  const invitationMode = mode === 'accept-invitation';
  const hospitalAdminRequest = mode === 'signup' && role === 'hospital_admin';

  return (
    <main className="relative flex min-h-screen w-full min-w-0 flex-col justify-between overflow-x-hidden bg-slate-950 px-4 py-8 sm:px-6 lg:px-12 text-slate-100">
      {/* Ambient background accents */}
      <div className="pointer-events-none absolute -top-24 left-1/4 h-96 w-96 rounded-full bg-cyan-600/10 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-24 right-1/4 h-96 w-96 rounded-full bg-blue-600/10 blur-3xl" />

      {/* Main Responsive Container */}
      <div className="my-auto mx-auto w-full min-w-0 max-w-6xl py-4 sm:py-8">
        <div className="grid min-w-0 grid-cols-1 items-center gap-8 xl:grid-cols-12 xl:gap-12">
          
          {/* Left Hero & System Overview Column */}
          <section className="min-w-0 space-y-6 xl:col-span-5">
            <div className="flex items-center gap-3">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-tr from-cyan-600 to-blue-500 text-white shadow-lg shadow-cyan-500/25">
                <Activity className="h-7 w-7" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
                    AegisHealth
                  </h1>
                  <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-xs font-mono font-medium text-cyan-300">
                    AI Triage OS
                  </span>
                </div>
                <p className="text-xs text-slate-400">
                  St. Jude Metropolitan Trauma & Acute Care Center
                </p>
              </div>
            </div>

            <div className="space-y-3">
              <h2 className="text-2xl font-extrabold tracking-tight text-white sm:text-3xl lg:text-4xl">
                Emergency Queue & Clinical Workspace
              </h2>
              <p className="text-sm leading-relaxed text-slate-300 sm:text-base">
                Real-time patient intake, rule-based NEWS2 clinical triage support, physiological telemetry, and audited queue optimization.
              </p>
            </div>

            {/* Feature Highlights Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 backdrop-blur-sm">
                <div className="flex items-center gap-2 text-cyan-400 mb-1">
                  <Clock className="h-4 w-4" />
                  <span className="text-xs font-bold uppercase tracking-wider">Dynamic Queue</span>
                </div>
                <p className="text-xs text-slate-400">
                  Anti-starvation aging algorithms ensuring prompt care for critical cases.
                </p>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 backdrop-blur-sm">
                <div className="flex items-center gap-2 text-rose-400 mb-1">
                  <HeartPulse className="h-4 w-4" />
                  <span className="text-xs font-bold uppercase tracking-wider">NEWS2 Protocol</span>
                </div>
                <p className="text-xs text-slate-400">
                  Standardized early-warning deterioration scoring and pediatric safeguards.
                </p>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 backdrop-blur-sm">
                <div className="flex items-center gap-2 text-emerald-400 mb-1">
                  <ShieldCheck className="h-4 w-4" />
                  <span className="text-xs font-bold uppercase tracking-wider">Encrypted EHR</span>
                </div>
                <p className="text-xs text-slate-400">
                  Field-level symmetric cipher storage for notes, vitals, and PII.
                </p>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 backdrop-blur-sm">
                <div className="flex items-center gap-2 text-blue-400 mb-1">
                  <UserCheck className="h-4 w-4" />
                  <span className="text-xs font-bold uppercase tracking-wider">Role Scoped</span>
                </div>
                <p className="text-xs text-slate-400">
                  Granular RBAC for doctors, triage nurses, lab tech, pharmacy & admin.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 text-xs text-slate-400">
              <span className="relative flex h-2.5 w-2.5">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500" />
              </span>
              <span>System operational · Local authenticated sandbox</span>
            </div>
          </section>

          {/* Right Authentication Form Column */}
          <section className="min-w-0 xl:col-span-7">
            <div className="w-full min-w-0 rounded-2xl sm:rounded-3xl border border-slate-800 bg-slate-900/90 p-6 sm:p-8 xl:p-10 shadow-2xl backdrop-blur-md">
              
              {/* Header & Mode Switcher */}
              <div className="mb-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-800/80 pb-5">
                <div>
                  <h3 className="text-xl sm:text-2xl font-bold text-white">
                    {signInMode
                      ? 'Sign In to Workspace'
                      : setupMode
                      ? 'Platform Owner Setup'
                      : invitationMode
                      ? 'Accept Hospital Invitation'
                      : 'Create New Account'}
                  </h3>
                  <p className="mt-1 text-xs sm:text-sm text-slate-400">
                    {setupMode
                      ? 'One-time setup for the application owner.'
                      : signInMode
                      ? 'Access clinical records, orders, and real-time queues.'
                      : invitationMode
                      ? 'Use the secure invitation token from your hospital.'
                      : 'Register as clinical staff, patient, or apply to administer a hospital.'}
                  </p>
                </div>

                {!setupMode && !invitationMode && (
                  <div className="flex rounded-xl bg-slate-950 p-1 border border-slate-800 self-start sm:self-auto">
                    <button
                      type="button"
                      onClick={() => {
                        setMode('signin');
                        setError('');
                        setMessage('');
                      }}
                      className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                        signInMode
                          ? 'bg-cyan-600 text-white shadow'
                          : 'text-slate-400 hover:text-white'
                      }`}
                    >
                      Sign In
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setMode('signup');
                        setError('');
                        setMessage('');
                      }}
                      className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                        !signInMode
                          ? 'bg-cyan-600 text-white shadow'
                          : 'text-slate-400 hover:text-white'
                      }`}
                    >
                      Register
                    </button>
                  </div>
                )}
              </div>

              {/* Form */}
              <form onSubmit={submit} className="space-y-4">
                {!signInMode && (
                  <>
                    <div>
                      <label className={labelClass}>Full name</label>
                      <input
                        required
                        value={name}
                        onChange={e => setName(e.target.value)}
                        placeholder="Dr. Jordan Hayes or Jane Doe"
                        className={fieldClass}
                      />
                    </div>

                    {mode === 'signup' && (
                      <>
                        <div>
                          <label className={labelClass}>Account Role</label>
                          <select
                            value={role}
                            onChange={e => setRole(e.target.value)}
                            className={fieldClass}
                          >
                            <option value="patient">Patient (Immediate access)</option>
                            <option value="doctor">Doctor (Requires admin verification)</option>
                            <option value="nurse">Nurse (Requires admin verification)</option>
                            <option value="reception">Reception / Staff (Requires admin verification)</option>
                            <option value="lab">Laboratory Staff (Requires admin verification)</option>
                            <option value="pharmacy">Pharmacy Staff (Requires admin verification)</option>
                            <option value="hospital_admin">Hospital Administrator (Requires platform-owner approval)</option>
                          </select>
                        </div>

                        {role === 'patient' ? (
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            <div>
                              <label className={labelClass}>Age in years</label>
                              <input
                                required
                                type="number"
                                min="0"
                                max="125"
                                value={age}
                                onChange={e => setAge(e.target.value)}
                                placeholder="Age"
                                className={fieldClass}
                              />
                              {Number(age) === 0 && (
                                <input
                                  required
                                  type="number"
                                  min="0"
                                  max="11"
                                  value={ageMonths}
                                  onChange={e => setAgeMonths(e.target.value)}
                                  placeholder="Completed months (0–11)"
                                  className={`${fieldClass} mt-2`}
                                />
                              )}
                            </div>
                            <div>
                              <label className={labelClass}>Gender</label>
                              <select
                                value={gender}
                                onChange={e => setGender(e.target.value)}
                                className={fieldClass}
                              >
                                <option>Other</option>
                                <option>Female</option>
                                <option>Male</option>
                                <option>Prefer not to say</option>
                              </select>
                            </div>
                          </div>
                        ) : hospitalAdminRequest ? (
                          <div className="space-y-3">
                            <div>
                              <label className={labelClass}>Hospital name</label>
                              <input
                                required
                                minLength={2}
                                maxLength={120}
                                value={applicationHospitalName}
                                onChange={event => setApplicationHospitalName(event.target.value)}
                                placeholder="Your hospital or healthcare organization"
                                className={fieldClass}
                              />
                            </div>
                            <div>
                              <label className={labelClass}>Preferred hospital URL name (optional)</label>
                              <input
                                minLength={2}
                                maxLength={80}
                                pattern="[a-z0-9]+(-[a-z0-9]+)*"
                                value={applicationHospitalSlug}
                                onChange={event => setApplicationHospitalSlug(event.target.value)}
                                placeholder="e.g. northside-hospital"
                                className={fieldClass}
                              />
                            </div>
                            <p className="rounded-xl border border-amber-800/70 bg-amber-950/20 p-3 text-xs leading-relaxed text-amber-200">
                              Your account and hospital workspace will remain inactive until a platform owner reviews and approves this application.
                            </p>
                          </div>
                        ) : (
                          <div>
                            <label className={labelClass}>Specialty / Clinical Department</label>
                            <input
                              value={specialty}
                              onChange={e => setSpecialty(e.target.value)}
                              placeholder="e.g. Emergency Medicine, Trauma Surgery"
                              className={fieldClass}
                            />
                          </div>
                        )}
                        {invitationMode && (
                          <div>
                            <label className={labelClass}>Invitation token</label>
                            <input
                              required
                              autoComplete="one-time-code"
                              value={invitationToken}
                              onChange={e => setInvitationToken(e.target.value)}
                              placeholder="Paste the invitation token"
                              className={fieldClass}
                            />
                          </div>
                        )}
                      </>
                    )}

                    {(signInMode || (mode === 'signup' && role !== 'hospital_admin')) && (
                      <div>
                        <label className={labelClass}>Hospital</label>
                        <select
                          required={mode === 'signup'}
                          value={hospitalId}
                          onChange={e => setHospitalId(e.target.value)}
                          className={fieldClass}
                        >
                          {signInMode && <option value="">Platform owner / choose later</option>}
                          {hospitals.map(hospital => (
                            <option key={hospital.id} value={hospital.id}>{hospital.name}</option>
                          ))}
                        </select>
                        {!hospitals.length && (
                          <p className="mt-1 text-xs text-amber-300">
                            No hospitals are active yet. The platform owner must create one first.
                          </p>
                        )}
                      </div>
                    )}
                  </>
                )}

                <div>
                  <label className={labelClass}>Email address</label>
                  <input
                    required={!invitationMode}
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={e => setEmail(e.target.value)}
                    placeholder={invitationMode ? 'The invitation email (optional)' : 'clinician@hospital.test or patient@example.com'}
                    className={fieldClass}
                  />
                </div>

                <div>
                  <label className={labelClass}>Password</label>
                  <input
                    required
                    type="password"
                    minLength={12}
                    autoComplete={signInMode ? 'current-password' : 'new-password'}
                    value={password}
                    onChange={e => setPassword(e.target.value)}
                    placeholder="••••••••••••"
                    className={fieldClass}
                  />
                  {!signInMode && (
                    <span className="mt-1.5 block text-xs text-slate-400">
                      Use 12 or more characters. Passwords are saved with Argon2id one-way hashing.
                    </span>
                  )}
                </div>

                {(setupMode || invitationMode || hospitalAdminRequest) && (
                  <div>
                    <label className={labelClass}>Confirm password</label>
                    <input
                      required
                      type="password"
                      minLength={12}
                      autoComplete="new-password"
                      value={confirmPassword}
                      onChange={e => setConfirmPassword(e.target.value)}
                      placeholder="••••••••••••"
                      className={fieldClass}
                    />
                  </div>
                )}

                {mode === 'signup' && (
                  <label className="flex items-start gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs leading-5 text-slate-300">
                    <input
                      type="checkbox"
                      required
                      checked={consent}
                      onChange={e => setConsent(e.target.checked)}
                      className="mt-1 h-4 w-4 rounded border-slate-700 bg-slate-900 text-cyan-500 focus:ring-cyan-500"
                    />
                    <span>
                      I have read the local prototype data-use policy. This is an audited clinical decision-support demonstration prototype; no real Protected Health Information (PHI) is transmitted.
                    </span>
                  </label>
                )}

                {error && (
                  <div
                    role="alert"
                    className="flex items-start gap-2.5 rounded-xl border border-red-800 bg-red-950/40 p-3.5 text-sm text-red-300"
                  >
                    <AlertCircle className="h-5 w-5 flex-shrink-0 text-red-400 mt-0.5" />
                    <span>{error}</span>
                  </div>
                )}

                {message && (
                  <div
                    role="status"
                    className="flex items-start gap-2.5 rounded-xl border border-emerald-800 bg-emerald-950/40 p-3.5 text-sm text-emerald-300"
                  >
                    <CheckCircle2 className="h-5 w-5 flex-shrink-0 text-emerald-400 mt-0.5" />
                    <span>{message}</span>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={busy}
                  className="w-full rounded-xl bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 py-3.5 text-base font-semibold text-white shadow-lg shadow-cyan-900/30 transition disabled:opacity-60 active:scale-[0.99]"
                >
                  {busy
                    ? 'Processing…'
                    : signInMode
                    ? 'Sign In to Workspace'
                    : setupMode
                    ? 'Create Platform Owner'
                    : invitationMode
                    ? 'Accept Invitation'
                    : hospitalAdminRequest
                    ? 'Submit for Owner Approval'
                    : 'Complete Registration'}
                </button>
              </form>

              {signInMode && (
                <button
                  type="button"
                  onClick={() => {
                    setMode('accept-invitation');
                    setError('');
                    setMessage('');
                  }}
                  className="mt-3 w-full rounded-xl border border-slate-700 py-2.5 text-sm font-semibold text-slate-300 hover:bg-slate-800 transition"
                >
                  Accept a hospital invitation
                </button>
              )}

              {signInMode && adminSetupRequired && adminSetupAvailable && (
                <button
                  type="button"
                  onClick={() => {
                    setMode('setup-admin');
                    setError('');
                    setMessage('');
                  }}
                  className="mt-4 w-full rounded-xl border border-cyan-500/40 bg-cyan-950/20 py-2.5 text-sm font-semibold text-cyan-300 hover:bg-cyan-900/30 transition"
                >
                  First-Time Setup: Create Platform Owner
                </button>
              )}

              {signInMode && adminSetupCheckFailed && (
                <p role="status" className="mt-4 rounded-xl border border-amber-700/70 bg-amber-950/30 p-3 text-xs leading-relaxed text-amber-200">
                  The app could not check administrator setup. Refresh this page. If no administrator can sign in, ask the local system operator to run the recovery command in the README.
                </p>
              )}

              {setupMode && (
                <button
                  type="button"
                  onClick={() => {
                    setMode('signin');
                    setError('');
                    setMessage('');
                  }}
                  className="mt-4 w-full text-center text-sm font-medium text-slate-400 hover:text-white transition"
                >
                  ← Return to Sign In
                </button>
              )}

              <p className="mt-6 border-t border-slate-800/80 pt-4 text-xs leading-relaxed text-slate-500">
                {adminSetupRequired
                  ? adminSetupAvailable
                    ? 'No platform owner exists yet. Create the initial owner account, then create hospitals and invite their administrators.'
                    : 'No platform owner exists, but web setup is unavailable. Ask the system operator to run the recovery command in the README.'
                    : 'Patient accounts activate instantly. Hospital staff registrations require approval from their hospital administrator.'}
              </p>
            </div>
          </section>

        </div>
      </div>

      {/* Footer Info */}
      <footer className="mt-8 border-t border-slate-900 pt-4 text-center text-xs text-slate-500">
        AegisHealth AI Emergency Department System · Demonstrational Decision Support Prototype · Strictly simulated payments
      </footer>
    </main>
  );
};
