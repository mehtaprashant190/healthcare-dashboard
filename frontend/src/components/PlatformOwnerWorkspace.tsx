import React, { useCallback, useEffect, useState } from 'react';
import { Activity, Building2, Clipboard, LogOut, RefreshCw, Shield, ShieldAlert, Trash2 } from 'lucide-react';
import { SignedInUser } from './AuthGate';
import { apiRequest } from '../services/clinicApi';

type Hospital = {
  id: string;
  name: string;
  slug: string;
  status: string;
  admin_count: number;
  member_count: number;
};

type SupportGrant = {
  id: string;
  hospital_id: string;
  hospital_name: string;
  reason: string;
  expires_at: string;
};

type HospitalAdminApplication = {
  id: string;
  email: string;
  full_name: string;
  hospital_name: string;
  hospital_slug: string;
  created_at: string;
};

interface Props {
  user: SignedInUser;
  onLogout: () => void;
}

const fieldClass = 'w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white';

export const PlatformOwnerWorkspace: React.FC<Props> = ({ user, onLogout }) => {
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [adminApplications, setAdminApplications] = useState<HospitalAdminApplication[]>([]);
  const [hospitalStaff, setHospitalStaff] = useState<Record<string, Record<string, unknown>[]>>({});
  const [expandedStaffHospital, setExpandedStaffHospital] = useState('');
  const [deleteHospital, setDeleteHospital] = useState<Hospital | null>(null);
  const [deleteConfirmation, setDeleteConfirmation] = useState('');
  const [grants, setGrants] = useState<SupportGrant[]>([]);
  const [auditEvents, setAuditEvents] = useState<Record<string, unknown>[]>([]);
  const [hospitalName, setHospitalName] = useState('');
  const [slug, setSlug] = useState('');
  const [inviteHospital, setInviteHospital] = useState('');
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteToken, setInviteToken] = useState('');
  const [grantHospital, setGrantHospital] = useState('');
  const [grantReason, setGrantReason] = useState('');
  const [patientId, setPatientId] = useState('');
  const [supportHistory, setSupportHistory] = useState<unknown>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(false);
  const [reviewingApplicationId, setReviewingApplicationId] = useState('');

  const refresh = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [hospitalRows, grantRows, auditRows, applicationRows] = await Promise.all([
        apiRequest<Hospital[]>('/api/auth/platform/hospitals'),
        apiRequest<SupportGrant[]>('/api/auth/platform/support-access'),
        apiRequest<Record<string, unknown>[]>('/api/auth/platform/audit-events?limit=100'),
        apiRequest<HospitalAdminApplication[]>('/api/auth/platform/hospital-admin-requests'),
      ]);
      setHospitals(hospitalRows);
      setGrants(grantRows);
      setAuditEvents(auditRows);
      setAdminApplications(applicationRows);
      if (!inviteHospital && hospitalRows.length) setInviteHospital(hospitalRows[0].id);
      if (!grantHospital && hospitalRows.length) setGrantHospital(hospitalRows[0].id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to load platform data.');
    } finally {
      setLoading(false);
    }
  }, [grantHospital, inviteHospital]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const createHospital = async (event: React.FormEvent) => {
    event.preventDefault();
    setError('');
    setNotice('');
    try {
      await apiRequest('/api/auth/platform/hospitals', 'POST', { name: hospitalName, slug: slug || undefined });
      setHospitalName('');
      setSlug('');
      setNotice('Hospital created. Invite its first hospital administrator.');
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to create hospital.');
    }
  };

  const inviteAdmin = async (event: React.FormEvent) => {
    event.preventDefault();
    setError('');
    setNotice('');
    try {
      const invitation = await apiRequest<{ token: string }>(
        `/api/auth/platform/hospitals/${inviteHospital}/invitations`,
        'POST',
        { email: inviteEmail, role: 'hospital_admin' },
      );
      setInviteToken(invitation.token);
      setNotice('Invitation created. Copy the token and send it to the invited administrator using a secure channel.');
      setInviteEmail('');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to create invitation.');
    }
  };

  const decideAdminApplication = async (
    application: HospitalAdminApplication,
    decision: 'approve' | 'reject',
  ) => {
    setError('');
    setNotice('');
    setReviewingApplicationId(application.id);
    try {
      await apiRequest(
        `/api/auth/platform/hospital-admin-requests/${application.id}/decision`,
        'POST',
        { decision },
      );
      setNotice(decision === 'approve'
        ? `${application.hospital_name} created and ${application.full_name} approved as its hospital administrator.`
        : `Application from ${application.full_name} was rejected.`);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to review hospital administrator application.');
    } finally {
      setReviewingApplicationId('');
    }
  };

  const grantSupport = async (event: React.FormEvent) => {
    event.preventDefault();
    setError('');
    setNotice('');
    try {
      await apiRequest(`/api/auth/platform/hospitals/${grantHospital}/support-access`, 'POST', {
        reason: grantReason,
        duration_minutes: 15,
      });
      setGrantReason('');
      setNotice('Time-limited support access granted and audit logged.');
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to grant support access.');
    }
  };

  const readPatientForSupport = async () => {
    const grant = grants.find(item => item.hospital_id === grantHospital);
    if (!grant) {
      setError('Create an active support grant for this hospital first.');
      return;
    }
    const previousHospital = localStorage.getItem('clinic_hospital_id');
    localStorage.setItem('clinic_hospital_id', grantHospital);
    setError('');
    setSupportHistory(null);
    try {
      const history = await apiRequest(`/api/clinic/patients/${encodeURIComponent(patientId)}/history`);
      setSupportHistory(history);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Support record lookup failed.');
    } finally {
      if (previousHospital) localStorage.setItem('clinic_hospital_id', previousHospital);
      else localStorage.removeItem('clinic_hospital_id');
    }
  };

  const revokeGrant = async (grantId: string) => {
    setError('');
    try {
      await apiRequest(`/api/auth/platform/support-access/${grantId}`, 'DELETE');
      setNotice('Support access revoked.');
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to revoke support access.');
    }
  };

  const changeHospitalStatus = async (hospital: Hospital) => {
    setError('');
    try {
      await apiRequest(`/api/auth/platform/hospitals/${hospital.id}`, 'PATCH', {
        status: hospital.status === 'active' ? 'suspended' : 'active',
      });
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to update hospital.');
    }
  };

  const showHospitalStaff = async (hospital: Hospital) => {
    if (expandedStaffHospital === hospital.id) {
      setExpandedStaffHospital('');
      return;
    }
    setError('');
    setExpandedStaffHospital(hospital.id);
    if (hospitalStaff[hospital.id]) return;
    try {
      const staff = await apiRequest<Record<string, unknown>[]>(
        `/api/auth/platform/hospitals/${hospital.id}/staff`,
      );
      setHospitalStaff(current => ({ ...current, [hospital.id]: staff }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to load hospital staff.');
    }
  };

  const permanentlyRemoveHospital = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!deleteHospital || deleteConfirmation !== deleteHospital.slug) return;
    setError('');
    setNotice('');
    try {
      await apiRequest(
        `/api/auth/platform/hospitals/${deleteHospital.id}`,
        'DELETE',
        { confirmation_slug: deleteConfirmation },
      );
      setDeleteHospital(null);
      setDeleteConfirmation('');
      setNotice(`${deleteHospital.name} and its tenant-scoped clinical data were permanently removed. Shared patient identities and audit metadata were retained.`);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to permanently remove hospital.');
    }
  };

  return (
    <main className="min-h-screen bg-slate-950 px-4 py-6 text-slate-100 sm:px-8">
      <div className="mx-auto max-w-6xl space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5">
          <div className="flex items-center gap-3">
            <div className="rounded-xl bg-cyan-700 p-3"><Activity className="h-6 w-6" /></div>
            <div>
              <p className="text-xs uppercase tracking-widest text-cyan-300">Platform control plane</p>
              <h1 className="text-2xl font-bold">Hospital network administration</h1>
              <p className="text-sm text-slate-400">{user.full_name} · Platform owner</p>
            </div>
          </div>
          <div className="flex gap-2">
            <button onClick={() => void refresh()} className="flex items-center gap-2 rounded-xl border border-slate-700 px-3 py-2 text-sm">
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /> Refresh
            </button>
            <button onClick={onLogout} className="flex items-center gap-2 rounded-xl border border-slate-700 px-3 py-2 text-sm">
              <LogOut className="h-4 w-4" /> Sign out
            </button>
          </div>
        </header>

        {error && <div role="alert" className="rounded-xl border border-red-800 bg-red-950/40 p-3 text-sm text-red-200">{error}</div>}
        {notice && <div role="status" className="rounded-xl border border-emerald-800 bg-emerald-950/40 p-3 text-sm text-emerald-200">{notice}</div>}

        <section className="rounded-2xl border border-cyan-900/70 bg-slate-900 p-5">
          <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold">Hospital administrator applications</h2>
              <p className="mt-1 text-xs text-slate-400">
                Review the applicant and organization details before approval. Approval creates the hospital workspace and activates the administrator account.
              </p>
              <p className="mt-1 text-xs text-amber-300">
                Applicant identity and hospital credentials are not independently verified by this prototype; verify them before approving.
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Approval and rejection notices are not emailed; contact applicants using your organization’s verified process.
              </p>
            </div>
            <span className="rounded-full border border-amber-800 bg-amber-950/40 px-2.5 py-1 text-xs text-amber-200">
              {adminApplications.length} pending
            </span>
          </div>
          <div className="space-y-3">
            {adminApplications.map(application => (
              <article key={application.id} className="rounded-xl border border-slate-800 bg-slate-950 p-4">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <h3 className="font-semibold text-white">{application.hospital_name}</h3>
                    <p className="mt-1 text-sm text-slate-300">{application.full_name} · {application.email}</p>
                    <p className="mt-1 text-xs text-slate-500">
                      Requested URL: /{application.hospital_slug} · Submitted {new Date(application.created_at).toLocaleString()}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={reviewingApplicationId === application.id}
                      onClick={() => void decideAdminApplication(application, 'approve')}
                      className="rounded-lg bg-emerald-700 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-600 disabled:opacity-50"
                    >
                      Approve &amp; create hospital
                    </button>
                    <button
                      type="button"
                      disabled={reviewingApplicationId === application.id}
                      onClick={() => void decideAdminApplication(application, 'reject')}
                      className="rounded-lg border border-rose-800 px-3 py-2 text-xs font-semibold text-rose-300 hover:bg-rose-950/40 disabled:opacity-50"
                    >
                      Reject
                    </button>
                  </div>
                </div>
              </article>
            ))}
            {!adminApplications.length && (
              <p className="rounded-xl border border-slate-800 bg-slate-950 p-4 text-sm text-slate-400">
                No applications are waiting for review.
              </p>
            )}
          </div>
        </section>

        <section className="grid gap-6 lg:grid-cols-2">
          <form onSubmit={createHospital} className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900 p-5">
            <h2 className="flex items-center gap-2 text-lg font-semibold"><Building2 className="h-5 w-5 text-cyan-300" /> Create hospital</h2>
            <input required minLength={2} maxLength={120} className={fieldClass} value={hospitalName}
              onChange={event => setHospitalName(event.target.value)} placeholder="Hospital name" />
            <input minLength={2} maxLength={80} pattern="[a-z0-9]+(-[a-z0-9]+)*" className={fieldClass} value={slug}
              onChange={event => setSlug(event.target.value)} placeholder="Optional URL slug (e.g. northside)" />
            <button className="rounded-xl bg-cyan-700 px-4 py-2.5 text-sm font-semibold">Create tenant</button>
          </form>

          <form onSubmit={inviteAdmin} className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900 p-5">
            <h2 className="flex items-center gap-2 text-lg font-semibold"><Shield className="h-5 w-5 text-cyan-300" /> Invite hospital administrator</h2>
            <select required className={fieldClass} value={inviteHospital} onChange={event => setInviteHospital(event.target.value)}>
              {hospitals.map(hospital => <option key={hospital.id} value={hospital.id}>{hospital.name}</option>)}
            </select>
            <input required type="email" className={fieldClass} value={inviteEmail}
              onChange={event => setInviteEmail(event.target.value)} placeholder="admin@hospital.example" />
            <button disabled={!hospitals.length} className="rounded-xl bg-cyan-700 px-4 py-2.5 text-sm font-semibold disabled:opacity-50">
              Generate invitation
            </button>
            {inviteToken && (
              <div className="rounded-xl border border-amber-700 bg-amber-950/30 p-3">
                <p className="text-xs text-amber-200">One-time token; share it only with the invited administrator.</p>
                <code className="mt-2 block break-all text-xs text-white">{inviteToken}</code>
                <button type="button" className="mt-2 text-xs text-cyan-300"
                  onClick={() => void navigator.clipboard.writeText(inviteToken)}>
                  <Clipboard className="mr-1 inline h-3.5 w-3.5" /> Copy token
                </button>
              </div>
            )}
          </form>
        </section>

        <section className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
          <h2 className="mb-4 text-lg font-semibold">Hospitals</h2>
          <div className="space-y-2">
            {hospitals.map(hospital => (
              <article key={hospital.id} className="rounded-xl border border-slate-800 bg-slate-950 p-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-semibold">{hospital.name} <span className="ml-2 text-xs text-slate-400">/{hospital.slug}</span></p>
                    <p className="text-xs text-slate-400">{hospital.member_count} active members · {hospital.admin_count} administrators · {hospital.status}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button onClick={() => void showHospitalStaff(hospital)}
                      className="rounded-lg border border-cyan-800 px-3 py-1.5 text-xs text-cyan-200">
                      {expandedStaffHospital === hospital.id ? 'Hide staff' : 'View staff'}
                    </button>
                    <button onClick={() => void changeHospitalStatus(hospital)}
                      className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200">
                      {hospital.status === 'active' ? 'Suspend access' : 'Reactivate'}
                    </button>
                    <button onClick={() => {
                      setDeleteHospital(hospital);
                      setDeleteConfirmation('');
                    }}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-900 px-3 py-1.5 text-xs text-rose-200 hover:bg-rose-950/40">
                      <Trash2 className="h-3.5 w-3.5" /> Permanently remove
                    </button>
                  </div>
                </div>
                {expandedStaffHospital === hospital.id && (
                  <div className="mt-3 space-y-2 border-t border-slate-800 pt-3">
                    {(hospitalStaff[hospital.id] || []).map((member, index) => (
                      <div key={String(member.id || index)} className="grid gap-2 rounded-lg border border-slate-800 bg-slate-900 p-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-slate-100">{String(member.full_name || 'Staff member')}</p>
                          <p className="text-xs capitalize text-slate-400">
                            {String(member.role || 'staff').replaceAll('_', ' ')} · membership {String(member.membership_status)}
                          </p>
                        </div>
                        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-300">
                          <span>{member.on_duty ? (member.duty_status === 'on_break' ? 'On break' : 'On duty') : 'Off duty'}</span>
                          <span>{Number(member.hours_worked || 0).toFixed(2)} h worked</span>
                        </div>
                      </div>
                    ))}
                    {!hospitalStaff[hospital.id]?.length && (
                      <p className="text-xs text-slate-400">No staff memberships registered.</p>
                    )}
                  </div>
                )}
              </article>
            ))}
            {!hospitals.length && <p className="text-sm text-slate-400">No hospitals have been created.</p>}
          </div>
        </section>

        {deleteHospital && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4" role="presentation">
            <form onSubmit={event => void permanentlyRemoveHospital(event)}
              className="w-full max-w-lg space-y-4 rounded-2xl border border-rose-800 bg-slate-950 p-6 shadow-2xl"
              role="dialog" aria-modal="true" aria-labelledby="delete-hospital-title">
              <div>
                <h2 id="delete-hospital-title" className="text-xl font-bold text-rose-200">Permanently remove {deleteHospital.name}?</h2>
                <p className="mt-2 text-sm leading-relaxed text-slate-300">
                  This irreversibly deletes this hospital’s clinical records, orders, observations, payments, and memberships. Shared patient identities remain, and audit metadata is retained. Suspended hospitals can be reactivated instead.
                </p>
                <p className="mt-3 text-sm text-slate-400">Type <code className="rounded bg-slate-800 px-1.5 py-0.5 text-rose-200">{deleteHospital.slug}</code> to confirm.</p>
              </div>
              <input autoFocus required className={fieldClass} value={deleteConfirmation}
                onChange={event => setDeleteConfirmation(event.target.value)} />
              <div className="flex flex-wrap justify-end gap-2">
                <button type="button" className="rounded-xl border border-slate-700 px-4 py-2.5 text-sm text-slate-200"
                  onClick={() => {
                    setDeleteHospital(null);
                    setDeleteConfirmation('');
                  }}>Cancel</button>
                <button type="submit" disabled={deleteConfirmation !== deleteHospital.slug}
                  className="rounded-xl bg-rose-800 px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">
                  Delete hospital and its records
                </button>
              </div>
            </form>
          </div>
        )}

        <section className="grid gap-6 lg:grid-cols-2">
          <form onSubmit={grantSupport} className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900 p-5">
            <h2 className="flex items-center gap-2 text-lg font-semibold"><ShieldAlert className="h-5 w-5 text-amber-300" /> Audited support access</h2>
            <p className="text-xs leading-relaxed text-slate-400">Grants read-only clinical record access for 15 minutes. Every record read is attributed to you and the hospital.</p>
            <select required className={fieldClass} value={grantHospital} onChange={event => setGrantHospital(event.target.value)}>
              {hospitals.map(hospital => <option key={hospital.id} value={hospital.id}>{hospital.name}</option>)}
            </select>
            <input required minLength={8} maxLength={500} className={fieldClass} value={grantReason}
              onChange={event => setGrantReason(event.target.value)} placeholder="Reason for access" />
            <button disabled={!hospitals.length} className="rounded-xl border border-amber-700 px-4 py-2.5 text-sm font-semibold text-amber-200 disabled:opacity-50">
              Grant temporary access
            </button>
          </form>

          <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900 p-5">
            <h2 className="text-lg font-semibold">Active support grants</h2>
            {grants.map(grant => (
              <div key={grant.id} className="flex items-start justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950 p-3 text-sm">
                <div><p className="font-medium">{grant.hospital_name}</p><p className="text-xs text-slate-400">{grant.reason} · expires {new Date(grant.expires_at).toLocaleString()}</p></div>
                <button onClick={() => void revokeGrant(grant.id)} className="text-xs text-red-300">Revoke</button>
              </div>
            ))}
            {!grants.length && <p className="text-sm text-slate-400">No active grants.</p>}
            <div className="space-y-2 border-t border-slate-800 pt-3">
              <label className="text-xs text-slate-300">Patient record ID for support lookup</label>
              <input className={fieldClass} value={patientId} onChange={event => setPatientId(event.target.value)} placeholder="Patient ID" />
              <button disabled={!patientId || !grants.some(grant => grant.hospital_id === grantHospital)}
                onClick={() => void readPatientForSupport()}
                className="rounded-lg border border-slate-700 px-3 py-2 text-xs disabled:opacity-50">
                Read record under active grant
              </button>
              {supportHistory !== null && (
                <pre className="max-h-80 overflow-auto rounded-xl bg-slate-950 p-3 text-xs text-slate-200">
                  {JSON.stringify(supportHistory, null, 2)}
                </pre>
              )}
            </div>
          </div>
        </section>

        <section className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
          <h2 className="mb-3 text-lg font-semibold">Platform audit log</h2>
          <div className="max-h-80 space-y-2 overflow-auto">
            {auditEvents.map(event => (
              <div key={String(event.id)} className="grid gap-1 rounded-xl border border-slate-800 bg-slate-950 p-3 text-xs sm:grid-cols-[1fr_auto]">
                <span className="font-medium text-slate-200">{String(event.action)} · {String(event.actor_role || 'system')}</span>
                <span className="text-slate-400">{String(event.created_at)}</span>
                <span className="text-slate-500">{String(event.resource_type)} {String(event.resource_id || '')} · hospital {String(event.hospital_id || 'platform')}</span>
              </div>
            ))}
            {!auditEvents.length && <p className="text-sm text-slate-400">No audit activity has been recorded.</p>}
          </div>
        </section>
      </div>
    </main>
  );
};
