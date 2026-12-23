import React, { useEffect, useState } from 'react';
import { apiFetch, getToken, setToken } from './lib/api';
import { AppMeta, User } from './types';
import { LandingPage } from './pages/LandingPage';
import { StudentDashboard } from './pages/StudentDashboard';
import { DeptAdminDashboard } from './pages/DeptAdminDashboard';
import { WardenDashboard } from './pages/WardenDashboard';

export default function App() {
  const [meta, setMeta] = useState<AppMeta | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const boot = async () => {
      try {
        const m = await apiFetch<AppMeta>('/api/meta');
        setMeta(m);
        if (getToken()) {
          try {
            const me = await apiFetch<{ user: User }>('/api/auth/me');
            setUser(me.user);
          } catch {
            setToken(null);
          }
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Unable to connect to HostelOS AI backend server.');
      } finally {
        setLoading(false);
      }
    };
    boot();
  }, []);

  const handleLogout = async () => {
    try {
      await apiFetch('/api/auth/logout', { method: 'POST' });
    } catch {
      // ignore logout error
    }
    setToken(null);
    setUser(null);
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="text-center space-y-3">
          <div className="h-10 w-10 mx-auto rounded-full border-4 border-indigo-200 border-t-indigo-600 animate-spin" />
          <p className="text-sm font-semibold text-slate-600">Loading HostelOS AI...</p>
        </div>
      </div>
    );
  }

  if (error || !meta) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 p-6">
        <div className="max-w-md rounded-2xl bg-white border border-rose-200 p-6 shadow-card text-center space-y-3">
          <h1 className="text-lg font-extrabold text-slate-900">Backend Connection Unavailable</h1>
          <p className="text-xs text-slate-600">{error || 'Please ensure the Python backend is running on port 8000.'}</p>
          <button onClick={() => window.location.reload()} className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-bold text-white">
            Retry Connection
          </button>
        </div>
      </div>
    );
  }

  if (!user) {
    return <LandingPage meta={meta} onAuthenticated={(u) => setUser(u)} />;
  }

  if (user.role === 'student') {
    return <StudentDashboard user={user} meta={meta} onLogout={handleLogout} />;
  }
  if (user.role === 'department_admin') {
    return <DeptAdminDashboard user={user} meta={meta} onLogout={handleLogout} />;
  }
  return <WardenDashboard user={user} meta={meta} onLogout={handleLogout} />;
}
