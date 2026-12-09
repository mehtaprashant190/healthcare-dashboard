import React, { useEffect, useState } from 'react';
import { AuthGate, SignedInUser } from './components/AuthGate';
import { RoleWorkspace } from './components/RoleWorkspace';
import { PlatformOwnerWorkspace } from './components/PlatformOwnerWorkspace';
import { apiRequest } from './services/clinicApi';

export const App: React.FC = () => {
  const [user, setUser] = useState<SignedInUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest<SignedInUser>('/api/auth/me').then(setUser).catch(() => setUser(null)).finally(() => setLoading(false));
  }, []);

  const signOut = async () => {
    try { await apiRequest('/api/auth/logout', 'POST', {}); } finally { setUser(null); }
  };

  const switchHospital = async (hospitalId: string) => {
    localStorage.setItem('clinic_hospital_id', hospitalId);
    setUser(await apiRequest<SignedInUser>('/api/auth/me'));
  };

  if (loading) return <div className="min-h-screen bg-slate-950 p-8 text-slate-300">Loading secure workspace…</div>;
  if (!user) return <AuthGate onSignedIn={setUser} />;
  if (user.role === 'platform_owner') return <PlatformOwnerWorkspace user={user} onLogout={signOut} />;
  return <RoleWorkspace user={user} onLogout={signOut} onSwitchHospital={switchHospital} />;
};

export default App;
