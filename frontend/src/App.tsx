import React, { useEffect, useState } from 'react';
import { AuthGate, SignedInUser } from './components/AuthGate';
import { RoleWorkspace } from './components/RoleWorkspace';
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

  if (loading) return <div className="min-h-screen bg-slate-950 p-8 text-slate-300">Loading secure workspace…</div>;
  return user ? <RoleWorkspace user={user} onLogout={signOut} /> : <AuthGate onSignedIn={setUser} />;
};

export default App;
