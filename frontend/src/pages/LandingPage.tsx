import React, { useState } from 'react';
import {
  Building2,
  GraduationCap,
  Wrench,
  ShieldCheck,
  Sparkles,
  Siren,
  Lock,
  ArrowRight,
  Cpu,
  Phone,
  X,
  CheckCircle2,
  Clock,
  Link2,
  GitBranch,
} from 'lucide-react';
import { apiFetch, setToken } from '../lib/api';
import { AppMeta, Role, User } from '../types';

interface Props {
  meta: AppMeta;
  onAuthenticated: (user: User) => void;
}

const WORKFLOW_STEPS = [
  { n: 1, title: 'Intake', kind: 'Deterministic', desc: 'Captures text, images & student room profile.' },
  { n: 2, title: 'Understand', kind: 'AI', desc: 'Multilingual NLU (EN / Telugu / Hindi) + location extraction.' },
  { n: 3, title: 'Classify', kind: 'AI + Rule', desc: 'Category, urgency & deterministic safety lock.' },
  { n: 4, title: 'Deduplicate', kind: 'AI', desc: 'Semantic embeddings link related incidents without deleting tickets.' },
  { n: 5, title: 'Route', kind: 'AI + Rule', desc: 'Policy-validated routing; confidential → Warden only.' },
  { n: 6, title: 'Execute', kind: 'Deterministic', desc: 'Validated backend tools create assignments & alerts.' },
  { n: 7, title: 'Monitor', kind: 'Deterministic', desc: 'Scheduled SLA timers track deadlines continuously.' },
  { n: 8, title: 'Escalate', kind: 'Deterministic', desc: 'Auto-escalates overdue or safety-critical issues to Warden.' },
  { n: 9, title: 'Report', kind: 'Deterministic', desc: 'Audit log, analytics & recurring hotspot insights.' },
];

export function LandingPage({ meta, onAuthenticated }: Props) {
  const [authModalRole, setAuthModalRole] = useState<Role | null>(null);
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [rollNumber, setRollNumber] = useState('');
  const [hostelBlock, setHostelBlock] = useState('Block B');
  const [floorNumber, setFloorNumber] = useState('2');
  const [roomNumber, setRoomNumber] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const openLogin = (role: Role) => {
    setAuthModalRole(role);
    setMode('login');
    setError('');
    const firstDemo = meta.demo_accounts?.find((a) => a.role === role);
    if (firstDemo) {
      setEmail(firstDemo.email);
      setPassword(firstDemo.password_hint);
    } else {
      setEmail('');
      setPassword('');
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authModalRole) return;
    setLoading(true);
    setError('');
    try {
      if (mode === 'register' && authModalRole === 'student') {
        const res = await apiFetch<{ token: string; user: User }>('/api/auth/register', {
          method: 'POST',
          body: JSON.stringify({
            full_name: fullName,
            email,
            password,
            roll_number: rollNumber,
            hostel_block: hostelBlock,
            floor_number: floorNumber,
            room_number: roomNumber,
          }),
        });
        setToken(res.token);
        onAuthenticated(res.user);
      } else {
        const res = await apiFetch<{ token: string; user: User }>('/api/auth/login', {
          method: 'POST',
          body: JSON.stringify({ email, password, role: authModalRole }),
        });
        setToken(res.token);
        onAuthenticated(res.user);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  const demoForRole = meta.demo_accounts?.filter((a) => a.role === authModalRole) || [];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Navbar */}
      <header className="sticky top-0 z-30 bg-white/85 backdrop-blur border-b border-slate-200/80">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl bg-indigo-600 flex items-center justify-center shadow-md shadow-indigo-600/25">
              <Building2 className="w-5 h-5 text-white" />
            </div>
            <div>
              <span className="text-base font-extrabold tracking-tight text-slate-900">HostelOS AI</span>
              <span className="hidden sm:inline-block ml-2 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200">
                Agentic Complaint Platform
              </span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span className="hidden md:inline-flex items-center gap-1.5 text-[11px] font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-600 border border-slate-200">
              <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
              {meta.ai_status.mode === 'live_llm' ? `Live AI: ${meta.ai_status.provider}` : 'Demo Mode: Local Hybrid NLU'}
            </span>
            <button
              onClick={() => openLogin('student')}
              className="rounded-lg bg-indigo-600 hover:bg-indigo-700 px-3.5 py-2 text-xs font-semibold text-white transition shadow-sm"
            >
              Sign In
            </button>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden bg-gradient-to-b from-slate-950 via-slate-900 to-indigo-950 text-white">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_top_right,rgba(99,102,241,0.22),transparent_45%),radial-gradient(circle_at_bottom_left,rgba(14,165,233,0.12),transparent_40%)]" />
        <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 sm:py-24">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 rounded-full bg-indigo-500/15 border border-indigo-400/30 px-3.5 py-1 text-xs font-semibold text-indigo-200 mb-6">
              <Cpu className="w-3.5 h-3.5" />
              Stateful 9-Step Agentic AI + Deterministic Safety Rules
            </div>
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight leading-[1.12]">
              Agentic AI Hostel Complaint Management System
            </h1>
            <p className="mt-5 text-base sm:text-lg text-slate-300 leading-relaxed">
              Students submit complaints naturally in English, Telugu, or Hindi. Our hybrid AI understands,
              classifies, detects semantic duplicates, and routes issues through policy-validated backend tools —
              while deterministic SLA monitors and zero-delay Emergency SOS keep residents safe.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <button
                onClick={() => openLogin('student')}
                className="rounded-xl bg-indigo-500 hover:bg-indigo-400 px-5 py-3 text-sm font-bold text-white inline-flex items-center gap-2 transition shadow-lg shadow-indigo-500/25"
              >
                Open Student Portal <ArrowRight className="w-4 h-4" />
              </button>
              <button
                onClick={() => openLogin('warden')}
                className="rounded-xl bg-white/10 hover:bg-white/20 border border-white/20 px-5 py-3 text-sm font-bold text-white inline-flex items-center gap-2 transition"
              >
                Warden Command Center
              </button>
            </div>
          </div>

          {/* 3 Role Login Cards */}
          <div className="mt-14 grid md:grid-cols-3 gap-5">
            {[
              {
                role: 'student' as Role,
                title: 'Student Portal',
                desc: 'Submit complaints with AI triage & images, track live status, request outpasses, raise confidential issues & trigger Emergency SOS.',
                icon: GraduationCap,
                accent: 'from-indigo-500 to-sky-500',
              },
              {
                role: 'department_admin' as Role,
                title: 'Department Admin',
                desc: 'Strictly scoped queue for Maintenance, Housekeeping, Mess, IT/Network, Electrical & Security with repair evidence & SLA metrics.',
                icon: Wrench,
                accent: 'from-emerald-500 to-teal-500',
              },
              {
                role: 'warden' as Role,
                title: 'Warden Command',
                desc: 'Hostel-wide analytics, AI recurring insights, confidential vault, Emergency SOS console, outpass approvals & audit logs.',
                icon: ShieldCheck,
                accent: 'from-violet-500 to-fuchsia-500',
              },
            ].map((card) => (
              <button
                key={card.role}
                onClick={() => openLogin(card.role)}
                className="group text-left rounded-2xl bg-white/5 hover:bg-white/10 backdrop-blur border border-white/15 p-6 transition hover:-translate-y-0.5 flex flex-col justify-between"
              >
                <div>
                  <div className={`h-11 w-11 rounded-xl bg-gradient-to-br ${card.accent} flex items-center justify-center shadow-lg`}>
                    <card.icon className="w-5 h-5 text-white" />
                  </div>
                  <h2 className="mt-4 text-lg font-bold text-white">{card.title}</h2>
                  <p className="mt-2 text-xs sm:text-sm text-slate-300 leading-relaxed">{card.desc}</p>
                </div>
                <span className="mt-5 inline-flex items-center gap-1.5 text-xs font-bold text-indigo-300 group-hover:text-white transition">
                  Log in as {card.title.split(' ')[0]} <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition" />
                </span>
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* AI Workflow Explainer */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-10">
          <div>
            <p className="text-xs font-bold uppercase tracking-widest text-indigo-600">Hybrid Architecture</p>
            <h2 className="mt-1.5 text-2xl sm:text-3xl font-extrabold text-slate-900">
              How the 9-Step Agentic AI Workflow Works
            </h2>
            <p className="mt-2 text-sm text-slate-600 max-w-2xl">
              Clear separation between <strong>AI Intelligence</strong> (language understanding, classification, semantic
              similarity) and <strong>Deterministic Automation</strong> (policy validation, SLA timers, escalation, audit logs).
            </p>
          </div>
          <div className="flex flex-wrap gap-2 text-[11px] font-semibold">
            <span className="px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200">AI Intelligence</span>
            <span className="px-2.5 py-1 rounded-full bg-violet-50 text-violet-700 ring-1 ring-violet-200">AI + Safety Rule</span>
            <span className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 ring-1 ring-slate-200">Deterministic Rule</span>
          </div>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {WORKFLOW_STEPS.map((s) => (
            <div key={s.n} className="rounded-2xl bg-white border border-slate-200 p-5 shadow-card hover:shadow-soft transition">
              <div className="flex items-center justify-between">
                <span className="h-7 w-7 rounded-lg bg-indigo-600 text-white text-xs font-extrabold flex items-center justify-center">
                  {s.n}
                </span>
                <span
                  className={`text-[10px] font-bold px-2 py-0.5 rounded-full ring-1 ring-inset ${
                    s.kind === 'AI'
                      ? 'bg-indigo-50 text-indigo-700 ring-indigo-200'
                      : s.kind === 'AI + Rule'
                      ? 'bg-violet-50 text-violet-700 ring-violet-200'
                      : 'bg-slate-100 text-slate-700 ring-slate-200'
                  }`}
                >
                  {s.kind}
                </span>
              </div>
              <h3 className="mt-3 text-base font-bold text-slate-900">{s.title}</h3>
              <p className="mt-1 text-xs text-slate-600 leading-relaxed">{s.desc}</p>
            </div>
          ))}
        </div>

        {/* Key Guarantees Strip */}
        <div className="mt-10 grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { icon: Siren, title: 'Zero-Delay SOS', desc: 'Emergency alerts bypass AI & queue straight to Warden & Security.' },
            { icon: Lock, title: 'Confidential Vault', desc: 'Harassment, ragging & roommate cases are strictly Warden-only.' },
            { icon: Link2, title: 'Preserved Duplicates', desc: 'Related reports link to shared incidents; no ticket is ever deleted.' },
            { icon: Clock, title: 'Deterministic SLAs', desc: 'Background timers auto-escalate overdue issues with audit trail.' },
          ].map((g) => (
            <div key={g.title} className="rounded-xl bg-indigo-50/60 border border-indigo-100 p-4 flex gap-3">
              <g.icon className="w-5 h-5 text-indigo-600 shrink-0 mt-0.5" />
              <div>
                <p className="text-xs font-bold text-slate-900">{g.title}</p>
                <p className="text-[11px] text-slate-600 mt-0.5">{g.desc}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Emergency Contacts Footer */}
      <footer className="bg-white border-t border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
              <Phone className="w-4 h-4 text-red-600" /> Configurable Hostel Emergency Contacts
            </h3>
            <span className="text-[11px] text-slate-500">
              In-app alerts do not auto-dial external emergency services (112/101/108).
            </span>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {meta.emergency_contacts.slice(0, 4).map((c) => (
              <div key={c.number} className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
                <p className="text-[11px] font-medium text-slate-500">{c.label}</p>
                <p className="text-sm font-mono font-bold text-slate-900 mt-0.5">{c.number}</p>
              </div>
            ))}
          </div>
          <div className="pt-4 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
            <span>HostelOS AI · Agentic AI Hostel Complaint Management System</span>
            <span className="inline-flex items-center gap-1">
              <GitBranch className="w-3.5 h-3.5" /> Hybrid AI + Deterministic RBAC Architecture
            </span>
          </div>
        </div>
      </footer>

      {/* Login / Register Modal */}
      {authModalRole && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-slate-950/60 backdrop-blur-sm" onClick={() => setAuthModalRole(null)} />
          <div className="relative w-full max-w-md max-h-[92vh] overflow-y-auto rounded-2xl bg-white shadow-2xl border border-slate-200">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
              <div>
                <h2 className="text-base font-extrabold text-slate-900 capitalize">
                  {authModalRole.replace('_', ' ')} {mode === 'register' ? 'Registration' : 'Sign In'}
                </h2>
                <p className="text-xs text-slate-500">Backend-enforced RBAC authentication</p>
              </div>
              <button onClick={() => setAuthModalRole(null)} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-200/70">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSubmit} className="p-6 space-y-4">
              {error && (
                <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs font-medium text-rose-700">
                  {error}
                </div>
              )}

              {/* Switch Role Tabs */}
              <div className="grid grid-cols-3 gap-1.5 bg-slate-100 p-1 rounded-xl">
                {(['student', 'department_admin', 'warden'] as Role[]).map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => openLogin(r)}
                    className={`rounded-lg py-1.5 text-[11px] font-bold transition ${
                      authModalRole === r ? 'bg-white text-indigo-700 shadow-sm' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {r === 'department_admin' ? 'Dept Admin' : r === 'student' ? 'Student' : 'Warden'}
                  </button>
                ))}
              </div>

              {mode === 'register' && authModalRole === 'student' && (
                <>
                  <input
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Full Name"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    required
                  />
                  <div className="grid grid-cols-2 gap-2.5">
                    <input
                      value={rollNumber}
                      onChange={(e) => setRollNumber(e.target.value)}
                      placeholder="Roll Number (e.g. 24CS102)"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      required
                    />
                    <input
                      value={hostelBlock}
                      onChange={(e) => setHostelBlock(e.target.value)}
                      placeholder="Block (e.g. Block B)"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      required
                    />
                    <input
                      value={floorNumber}
                      onChange={(e) => setFloorNumber(e.target.value)}
                      placeholder="Floor (e.g. 2)"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      required
                    />
                    <input
                      value={roomNumber}
                      onChange={(e) => setRoomNumber(e.target.value)}
                      placeholder="Room No. (e.g. 209)"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      required
                    />
                  </div>
                </>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Email Address</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  required
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  required
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-xl bg-indigo-600 hover:bg-indigo-700 py-2.5 text-sm font-bold text-white transition disabled:opacity-50"
              >
                {loading ? 'Authenticating...' : mode === 'register' ? 'Create Student Account' : 'Sign In'}
              </button>

              {authModalRole === 'student' && (
                <button
                  type="button"
                  onClick={() => setMode((m) => (m === 'login' ? 'register' : 'login'))}
                  className="w-full text-center text-xs font-semibold text-indigo-600 hover:text-indigo-800"
                >
                  {mode === 'login' ? 'New student? Create an account' : 'Already registered? Sign in'}
                </button>
              )}

              {/* Development-only Demo Account Selector */}
              {meta.demo_mode && demoForRole.length > 0 && mode === 'login' && (
                <div className="pt-3 border-t border-slate-200 space-y-2">
                  <p className="text-[11px] font-bold text-slate-500 flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                    Development Demo Accounts (Quick Fill)
                  </p>
                  <div className="space-y-1.5 max-h-36 overflow-y-auto">
                    {demoForRole.map((acc) => (
                      <button
                        type="button"
                        key={acc.email}
                        onClick={() => {
                          setEmail(acc.email);
                          setPassword(acc.password_hint);
                        }}
                        className="w-full text-left rounded-lg border border-slate-200 bg-slate-50 hover:bg-indigo-50 hover:border-indigo-200 px-3 py-1.5 transition"
                      >
                        <p className="text-[11px] font-semibold text-slate-800">{acc.label}</p>
                        <p className="text-[10px] font-mono text-slate-500">{acc.email}</p>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
