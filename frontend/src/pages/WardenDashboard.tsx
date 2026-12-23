import React, { useEffect, useState } from 'react';
import {
  LayoutDashboard,
  ClipboardList,
  Lock,
  Siren,
  CalendarClock,
  Link2,
  Settings,
  Shield,
  Download,
  RefreshCw,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Sparkles,
  Flame,
  Search,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
  Legend,
} from 'recharts';
import { apiFetch, downloadAuthenticatedFile, formatDateTime, formatRelativeTime } from '../lib/api';
import {
  AppMeta,
  AuditLogEntry,
  Complaint,
  EmergencyContact,
  EmergencyIncident,
  HostelInsight,
  NotificationItem,
  OutpassRequest,
  SharedIncident,
  SLAPolicy,
  User,
} from '../types';
import { AppShell, NavItem } from '../components/AppShell';
import { FlagPills, KpiCard, PriorityBadge, StatusBadge } from '../components/Badges';
import { ComplaintDrawer } from '../components/ComplaintDrawer';

interface Props {
  user: User;
  meta: AppMeta;
  onLogout: () => void;
}

const PIE_COLORS = ['#64748B', '#0EA5E9', '#F59E0B', '#EF4444'];

export function WardenDashboard({ user, meta, onLogout }: Props) {
  const [tab, setTab] = useState('overview');
  const [kpis, setKpis] = useState({
    total_complaints: 0,
    pending_complaints: 0,
    resolved_complaints: 0,
    critical_incidents: 0,
    escalated_complaints: 0,
    overdue_complaints: 0,
    confidential_complaints: 0,
    pending_outpasses: 0,
    active_sos: 0,
    avg_resolution_hours: 0,
    sla_compliance_rate: 100,
  });
  const [byDept, setByDept] = useState<Array<{ name: string; open: number; resolved: number; overdue: number }>>([]);
  const [byCategory, setByCategory] = useState<Array<{ name: string; value: number }>>([]);
  const [byPriority, setByPriority] = useState<Array<{ name: string; value: number }>>([]);
  const [insights, setInsights] = useState<HostelInsight[]>([]);

  const [complaints, setComplaints] = useState<Complaint[]>([]);
  const [confidentialList, setConfidentialList] = useState<Complaint[]>([]);
  const [outpasses, setOutpasses] = useState<OutpassRequest[]>([]);
  const [emergencies, setEmergencies] = useState<EmergencyIncident[]>([]);
  const [incidents, setIncidents] = useState<SharedIncident[]>([]);
  const [slaPolicies, setSlaPolicies] = useState<SLAPolicy[]>([]);
  const [contacts, setContacts] = useState<EmergencyContact[]>(meta.emergency_contacts);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const [search, setSearch] = useState('');
  const [deptFilter, setDeptFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [bannerMsg, setBannerMsg] = useState('');

  const showToast = (msg: string) => {
    setBannerMsg(msg);
    setTimeout(() => setBannerMsg(''), 4000);
  };

  const loadAll = async () => {
    const [dash, conf, ops, ems, incs, slas, aud, ntf] = await Promise.all([
      apiFetch<{
        kpis: typeof kpis;
        charts: { by_department: typeof byDept; by_category: typeof byCategory; by_priority: typeof byPriority };
        insights: HostelInsight[];
        emergency_contacts: EmergencyContact[];
      }>('/api/dashboard/warden'),
      apiFetch<{ items: Complaint[] }>('/api/complaints?confidential=true&page_size=50'),
      apiFetch<{ items: OutpassRequest[] }>('/api/outpasses'),
      apiFetch<{ items: EmergencyIncident[] }>('/api/emergencies'),
      apiFetch<{ items: SharedIncident[] }>('/api/incidents'),
      apiFetch<{ items: SLAPolicy[] }>('/api/settings/sla'),
      apiFetch<{ items: AuditLogEntry[] }>('/api/audit-logs'),
      apiFetch<{ items: NotificationItem[]; unread_count: number }>('/api/notifications'),
    ]);
    setKpis(dash.kpis);
    setByDept(dash.charts.by_department);
    setByCategory(dash.charts.by_category.slice(0, 7));
    setByPriority(dash.charts.by_priority);
    setInsights(dash.insights);
    setContacts(dash.emergency_contacts);
    setConfidentialList(conf.items);
    setOutpasses(ops.items);
    setEmergencies(ems.items);
    setIncidents(incs.items);
    setSlaPolicies(slas.items);
    setAuditLogs(aud.items);
    setNotifications(ntf.items);
    setUnreadCount(ntf.unread_count);
  };

  const loadComplaints = async () => {
    const qs = new URLSearchParams({ page_size: '60', sort: 'priority' });
    if (search.trim()) qs.set('search', search.trim());
    if (deptFilter) qs.set('department', deptFilter);
    if (statusFilter) qs.set('status', statusFilter);
    if (overdueOnly) qs.set('overdue', 'true');
    const res = await apiFetch<{ items: Complaint[] }>(`/api/complaints?${qs.toString()}`);
    setComplaints(res.items);
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    loadComplaints();
  }, [deptFilter, statusFilter, overdueOnly]);

  const handleRunSla = async () => {
    const res = await apiFetch<{ result: { checked: number; warned: number; escalated: number } }>('/api/sla/run-check', { method: 'POST' });
    showToast(`SLA check finished: checked ${res.result.checked}, warned ${res.result.warned}, auto-escalated ${res.result.escalated}.`);
    loadAll();
    loadComplaints();
  };

  const handleReviewOutpass = async (id: string, decision: 'Approved' | 'Rejected') => {
    const remarks = window.prompt(`Optional remarks for ${decision}:`) || `${decision} by Warden.`;
    await apiFetch(`/api/outpasses/${id}/review`, {
      method: 'POST',
      body: JSON.stringify({ decision, remarks }),
    });
    showToast(`Outpass ${decision.toLowerCase()}.`);
    loadAll();
  };

  const handleUpdateSos = async (id: string, status: 'Acknowledged' | 'Responding' | 'Resolved') => {
    const notes = window.prompt(`Responder note for ${status}:`) || `Status set to ${status} by Warden.`;
    await apiFetch(`/api/emergencies/${id}/update`, {
      method: 'PATCH',
      body: JSON.stringify({ status, responder_notes: notes }),
    });
    showToast(`Emergency incident updated to ${status}.`);
    loadAll();
  };

  const handleSaveSla = async (pol: SLAPolicy) => {
    await apiFetch('/api/settings/sla', {
      method: 'PUT',
      body: JSON.stringify({
        priority: pol.priority,
        response_hours: Number(pol.response_hours),
        resolution_hours: Number(pol.resolution_hours),
        auto_escalate_enabled: Boolean(pol.auto_escalate_enabled),
      }),
    });
    showToast(`Updated SLA policy for ${pol.priority}.`);
    loadAll();
  };

  const handleSaveContacts = async () => {
    await apiFetch('/api/settings/emergency-contacts', {
      method: 'PUT',
      body: JSON.stringify({ contacts }),
    });
    showToast('Hostel emergency contacts saved.');
  };

  const navItems: NavItem[] = [
    { id: 'overview', label: 'Command Overview', icon: LayoutDashboard },
    { id: 'complaints', label: 'All Complaints', icon: ClipboardList, badge: kpis.escalated_complaints + kpis.overdue_complaints, badgeTone: 'amber' },
    { id: 'confidential', label: 'Confidential Vault', icon: Lock, badge: kpis.confidential_complaints, badgeTone: 'violet' },
    { id: 'emergencies', label: 'Emergency SOS', icon: Siren, badge: kpis.active_sos, badgeTone: 'rose' },
    { id: 'outpasses', label: 'Outpass Approvals', icon: CalendarClock, badge: kpis.pending_outpasses, badgeTone: 'amber' },
    { id: 'incidents', label: 'Shared Incidents', icon: Link2, badge: incidents.length, badgeTone: 'indigo' },
    { id: 'settings', label: 'SLA & Contacts', icon: Settings },
    { id: 'audit', label: 'Audit Logs', icon: Shield },
  ];

  const ComplaintsTable = ({ items }: { items: Complaint[] }) => (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-card overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase tracking-wider text-[10px]">
            <tr>
              <th className="px-4 py-3 font-bold">Ticket</th>
              <th className="px-4 py-3 font-bold">Issue & Flags</th>
              <th className="px-4 py-3 font-bold">Student</th>
              <th className="px-4 py-3 font-bold">Priority</th>
              <th className="px-4 py-3 font-bold">Department</th>
              <th className="px-4 py-3 font-bold">Status</th>
              <th className="px-4 py-3 font-bold">Age</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.length === 0 ? (
              <tr><td colSpan={7} className="p-10 text-center text-slate-400">No complaints found for these filters.</td></tr>
            ) : (
              items.map((c) => (
                <tr key={c.id} onClick={() => setSelectedId(c.id)} className="hover:bg-indigo-50/40 cursor-pointer">
                  <td className="px-4 py-3.5 font-mono font-bold text-indigo-700 whitespace-nowrap">{c.ticket_code}</td>
                  <td className="px-4 py-3.5 max-w-xs">
                    <p className="font-semibold text-slate-900 truncate">{c.title}</p>
                    <FlagPills
                      isConfidential={c.is_confidential}
                      safetyOverride={c.safety_override_triggered}
                      isOverdue={c.is_overdue}
                      incidentCode={c.linked_incident?.incident_code}
                    />
                  </td>
                  <td className="px-4 py-3.5 text-slate-700 whitespace-nowrap">
                    {c.student_name}
                    <span className="block text-[10px] text-slate-400">{c.hostel_block} · Rm {c.room_number}</span>
                  </td>
                  <td className="px-4 py-3.5"><PriorityBadge priority={c.priority} /></td>
                  <td className="px-4 py-3.5 font-medium text-slate-700 whitespace-nowrap">{c.department_short_name || '—'}</td>
                  <td className="px-4 py-3.5"><StatusBadge status={c.status} /></td>
                  <td className="px-4 py-3.5 text-slate-500 whitespace-nowrap">{formatRelativeTime(c.created_at)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );

  return (
    <AppShell
      user={user}
      meta={meta}
      navItems={navItems}
      activeTab={tab}
      onSelectTab={setTab}
      notifications={notifications}
      unreadCount={unreadCount}
      onMarkRead={async (id) => {
        await apiFetch(`/api/notifications/${id}/read`, { method: 'POST' });
        loadAll();
      }}
      onMarkAllRead={async () => {
        await apiFetch('/api/notifications/read-all', { method: 'POST' });
        loadAll();
      }}
      onLogout={onLogout}
      pageTitle="Warden Command Center"
      pageSubtitle="Hostel-wide analytics, confidential vault, Emergency SOS, SLA governance & AI recurring insights"
      headerActions={
        <div className="flex items-center gap-2">
          <button
            onClick={handleRunSla}
            className="rounded-xl border border-slate-200 bg-white hover:bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" /> <span className="hidden sm:inline">Run SLA Check</span>
          </button>
          <button
            onClick={() => downloadAuthenticatedFile('/api/reports/export.csv', 'hostel_complaints_report.csv')}
            className="rounded-xl bg-slate-900 hover:bg-slate-800 px-3 py-2 text-xs font-semibold text-white inline-flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5" /> <span className="hidden sm:inline">Export CSV</span>
          </button>
        </div>
      }
    >
      {bannerMsg && (
        <div className="mb-4 rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-2.5 text-xs font-semibold text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-600" /> {bannerMsg}
        </div>
      )}

      {tab === 'overview' && (
        <div className="space-y-6">
          {/* Active SOS Alert Banner */}
          {kpis.active_sos > 0 && (
            <button
              onClick={() => setTab('emergencies')}
              className="w-full text-left rounded-2xl bg-red-600 hover:bg-red-700 text-white px-5 py-4 flex items-center justify-between gap-4 shadow-lg transition"
            >
              <div className="flex items-center gap-3">
                <Siren className="w-6 h-6 animate-pulse shrink-0" />
                <div>
                  <p className="text-sm font-extrabold">{kpis.active_sos} Active Emergency SOS Incident(s)</p>
                  <p className="text-xs text-red-100">Immediate human responder attention required. Click to open SOS Console.</p>
                </div>
              </div>
              <span className="text-xs font-bold underline shrink-0">Open Console →</span>
            </button>
          )}

          {/* KPI Grid */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <KpiCard label="Total Complaints" value={kpis.total_complaints} sublabel={`${kpis.resolved_complaints} resolved`} icon={ClipboardList} tone="indigo" />
            <KpiCard label="Pending / Open" value={kpis.pending_complaints} sublabel={`Avg Res: ${kpis.avg_resolution_hours}h`} icon={Clock} tone="amber" />
            <KpiCard label="Critical / Escalated" value={`${kpis.critical_incidents} / ${kpis.escalated_complaints}`} sublabel={`${kpis.overdue_complaints} overdue`} icon={AlertTriangle} tone="rose" />
            <KpiCard label="Pending Outpasses" value={kpis.pending_outpasses} sublabel={`SLA Rate: ${kpis.sla_compliance_rate}%`} icon={CalendarClock} tone="violet" />
          </div>

          {/* AI Recurring Hostel Insights */}
          <div className="rounded-2xl bg-gradient-to-br from-indigo-950 to-slate-900 text-white p-5 shadow-soft space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-indigo-300" />
                <h2 className="text-sm font-extrabold">AI Recurring Issue Insights (Live Database Analysis)</h2>
              </div>
              <span className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded-full bg-indigo-500/20 text-indigo-200 border border-indigo-400/30">
                {meta.ai_status.mode === 'live_llm' ? 'LIVE LLM' : 'DEMO LOCAL ENGINE'}
              </span>
            </div>
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-3">
              {insights.length === 0 ? (
                <p className="text-xs text-slate-300">Not enough complaint volume yet to surface recurring patterns.</p>
              ) : (
                insights.map((ins) => (
                  <div key={ins.id} className="rounded-xl bg-white/10 border border-white/15 p-3.5 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className={`inline-flex items-center gap-1 text-[10px] font-bold uppercase px-1.5 py-0.5 rounded ${
                        ins.severity === 'critical' ? 'bg-rose-500/30 text-rose-200' : ins.severity === 'warning' ? 'bg-amber-500/30 text-amber-200' : 'bg-sky-500/30 text-sky-200'
                      }`}>
                        <Flame className="w-3 h-3" /> {ins.metric}
                      </span>
                    </div>
                    <p className="text-xs font-bold text-white leading-snug">{ins.title}</p>
                    <p className="text-[11px] text-slate-300 leading-relaxed">{ins.description}</p>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Recharts Analytics */}
          <div className="grid lg:grid-cols-3 gap-5">
            <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5 shadow-card">
              <h2 className="text-sm font-bold text-slate-900 mb-4">Department-wise Complaint Distribution</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={byDept}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="open" name="Open" fill="#4F46E5" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="resolved" name="Resolved" fill="#10B981" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="overdue" name="Overdue" fill="#EF4444" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-card">
              <h2 className="text-sm font-bold text-slate-900 mb-4">Priority Distribution</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={byPriority} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={48} outerRadius={80} paddingAngle={3}>
                      {byPriority.map((_, idx) => (
                        <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-card">
            <h2 className="text-sm font-bold text-slate-900 mb-4">Top Complaint Categories</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={byCategory} layout="vertical" margin={{ left: 25 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="name" width={160} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="value" fill="#0EA5E9" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {tab === 'complaints' && (
        <div className="space-y-4">
          <div className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-wrap items-center gap-3 shadow-card">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && loadComplaints()}
                placeholder="Search tickets, students, blocks..."
                className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-xs"
              />
            </div>
            <select value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white">
              <option value="">All Departments</option>
              {meta.departments.map((d) => (
                <option key={d.slug} value={d.slug}>{d.short_name}</option>
              ))}
            </select>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white">
              <option value="">All Statuses</option>
              {meta.statuses.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <label className="inline-flex items-center gap-1.5 text-xs font-semibold text-rose-700 cursor-pointer">
              <input type="checkbox" checked={overdueOnly} onChange={(e) => setOverdueOnly(e.target.checked)} className="rounded" />
              Overdue Only
            </label>
            <button onClick={loadComplaints} className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white">Apply</button>
          </div>
          <ComplaintsTable items={complaints} />
        </div>
      )}

      {tab === 'confidential' && (
        <div className="space-y-4">
          <div className="rounded-2xl bg-violet-50 border border-violet-200 p-4 flex gap-3">
            <Lock className="w-5 h-5 text-violet-700 shrink-0 mt-0.5" />
            <div className="text-xs text-violet-900">
              <p className="font-bold">Strictly Restricted Confidential Vault (Warden Office Only)</p>
              <p className="mt-0.5">
                Contains harassment, ragging, bullying, roommate conflict, privacy, and personal safety reports. Hidden
                at the backend API layer from all operational departments and students. AI never makes disciplinary
                decisions — human review is mandatory.
              </p>
            </div>
          </div>
          <ComplaintsTable items={confidentialList} />
        </div>
      )}

      {tab === 'emergencies' && (
        <div className="space-y-3">
          {emergencies.length === 0 ? (
            <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-xs text-slate-400">No emergency SOS records.</div>
          ) : (
            emergencies.map((em) => (
              <div key={em.id} className={`bg-white rounded-2xl border p-5 shadow-card space-y-2.5 ${em.status === 'Active' ? 'border-red-400 ring-1 ring-red-200' : 'border-slate-200'}`}>
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-red-50 text-red-700 ring-1 ring-red-200">{em.incident_code}</span>
                    <span className="text-sm font-bold text-slate-900">{em.emergency_type}</span>
                  </div>
                  <StatusBadge status={em.status} />
                </div>
                <p className="text-xs text-slate-700">
                  <strong>{em.student_name}</strong> ({em.roll_number}, {em.hostel_block} Rm {em.room_number}) · {em.location_details}
                </p>
                {em.description && <p className="text-xs text-slate-600">{em.description}</p>}
                {em.status === 'Cancelled' && (
                  <p className="text-[11px] bg-amber-50 border border-amber-200 rounded-lg px-3 py-1.5 text-amber-900">
                    <strong>Cancelled by student (preserved for audit, no auto-penalty):</strong> {em.cancellation_reason}
                  </p>
                )}
                {em.responder_notes && (
                  <p className="text-[11px] bg-slate-50 rounded-lg px-3 py-1.5 text-slate-700">
                    <strong>Responder notes:</strong> {em.responder_notes}
                  </p>
                )}
                <div className="flex items-center justify-between gap-2 flex-wrap pt-1">
                  <span className="text-[11px] text-slate-400">{formatDateTime(em.created_at)}</span>
                  {em.status !== 'Resolved' && em.status !== 'Cancelled' && (
                    <div className="flex gap-2">
                      <button onClick={() => handleUpdateSos(em.id, 'Acknowledged')} className="rounded-lg bg-amber-500 hover:bg-amber-600 text-white px-3 py-1.5 text-xs font-bold">Acknowledge</button>
                      <button onClick={() => handleUpdateSos(em.id, 'Responding')} className="rounded-lg bg-blue-600 hover:bg-blue-700 text-white px-3 py-1.5 text-xs font-bold">Dispatch / Responding</button>
                      <button onClick={() => handleUpdateSos(em.id, 'Resolved')} className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 text-xs font-bold">Resolve</button>
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'outpasses' && (
        <div className="space-y-3">
          {outpasses.length === 0 ? (
            <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-xs text-slate-400">No outpass requests.</div>
          ) : (
            outpasses.map((op) => (
              <div key={op.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-card space-y-2">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-indigo-700">{op.request_code}</span>
                    <span className="text-sm font-bold text-slate-900">{op.request_type}</span>
                    <span className="text-xs text-slate-500">· {op.student_name} ({op.hostel_block} Rm {op.room_number})</span>
                  </div>
                  <StatusBadge status={op.status} />
                </div>
                <p className="text-xs text-slate-700"><strong>{op.destination}</strong> — {op.reason}</p>
                <p className="text-[11px] text-slate-500">Out: {formatDateTime(op.departure_time)} · Return: {formatDateTime(op.expected_return_time)} · Contact: {op.emergency_contact || '—'}</p>
                {op.status === 'Pending' ? (
                  <div className="flex gap-2 pt-2">
                    <button onClick={() => handleReviewOutpass(op.id, 'Approved')} className="rounded-lg bg-emerald-600 hover:bg-emerald-700 px-3.5 py-1.5 text-xs font-bold text-white">Approve Outpass</button>
                    <button onClick={() => handleReviewOutpass(op.id, 'Rejected')} className="rounded-lg bg-rose-600 hover:bg-rose-700 px-3.5 py-1.5 text-xs font-bold text-white">Reject</button>
                  </div>
                ) : op.reviewer_remarks ? (
                  <p className="text-[11px] bg-slate-50 rounded-lg px-3 py-1.5 text-slate-600"><strong>Remarks:</strong> {op.reviewer_remarks}</p>
                ) : null}
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'incidents' && (
        <div className="space-y-4">
          {incidents.map((inc) => (
            <div key={inc.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-card space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200">{inc.incident_code}</span>
                  <h3 className="text-sm font-bold text-slate-900">{inc.title}</h3>
                </div>
                <span className="text-xs font-semibold text-indigo-700">{inc.complaint_count} linked student report(s)</span>
              </div>
              <div className="space-y-2">
                {inc.links.map((lk) => (
                  <div key={lk.link_id} onClick={() => setSelectedId(lk.complaint_id)} className="cursor-pointer rounded-lg border border-slate-100 bg-slate-50 hover:bg-indigo-50/50 px-3 py-2 flex items-center justify-between gap-2 text-xs">
                    <div>
                      <span className="font-mono font-bold text-indigo-700 mr-2">{lk.ticket_code}</span>
                      <span className="font-medium text-slate-800">{lk.title}</span>
                      <span className="ml-2 text-[10px] text-slate-500">({lk.student_name} · {Math.round(lk.similarity_score * 100)}% sim)</span>
                    </div>
                    <StatusBadge status={lk.status} />
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'settings' && (
        <div className="grid lg:grid-cols-2 gap-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-card space-y-4">
            <h2 className="text-sm font-bold text-slate-900">SLA Response & Resolution Policies</h2>
            {slaPolicies.map((pol, idx) => (
              <div key={pol.id} className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 grid grid-cols-4 gap-2.5 items-end text-xs">
                <div className="col-span-4 sm:col-span-1">
                  <PriorityBadge priority={pol.priority} />
                </div>
                <div>
                  <label className="text-[10px] text-slate-500 block">Resp (h)</label>
                  <input
                    type="number"
                    step="0.5"
                    value={pol.response_hours}
                    onChange={(e) => {
                      const next = [...slaPolicies];
                      next[idx] = { ...pol, response_hours: Number(e.target.value) };
                      setSlaPolicies(next);
                    }}
                    className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                  />
                </div>
                <div>
                  <label className="text-[10px] text-slate-500 block">Resolve (h)</label>
                  <input
                    type="number"
                    step="0.5"
                    value={pol.resolution_hours}
                    onChange={(e) => {
                      const next = [...slaPolicies];
                      next[idx] = { ...pol, resolution_hours: Number(e.target.value) };
                      setSlaPolicies(next);
                    }}
                    className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                  />
                </div>
                <button onClick={() => handleSaveSla(pol)} className="rounded-lg bg-indigo-600 hover:bg-indigo-700 py-1.5 px-2 text-xs font-semibold text-white">
                  Save
                </button>
              </div>
            ))}
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-card space-y-4">
            <h2 className="text-sm font-bold text-slate-900">Configurable Hostel Emergency Contacts</h2>
            <div className="space-y-2">
              {contacts.map((ct, idx) => (
                <div key={idx} className="grid grid-cols-2 gap-2">
                  <input
                    value={ct.label}
                    onChange={(e) => {
                      const next = [...contacts];
                      next[idx] = { ...ct, label: e.target.value };
                      setContacts(next);
                    }}
                    className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                  />
                  <input
                    value={ct.number}
                    onChange={(e) => {
                      const next = [...contacts];
                      next[idx] = { ...ct, number: e.target.value };
                      setContacts(next);
                    }}
                    className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
                  />
                </div>
              ))}
            </div>
            <button onClick={handleSaveContacts} className="rounded-lg bg-slate-900 hover:bg-slate-800 px-4 py-2 text-xs font-bold text-white">
              Save Emergency Contacts
            </button>
          </div>
        </div>
      )}

      {tab === 'audit' && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase tracking-wider text-[10px]">
                <tr>
                  <th className="px-4 py-3 font-bold">Time</th>
                  <th className="px-4 py-3 font-bold">Actor</th>
                  <th className="px-4 py-3 font-bold">Action</th>
                  <th className="px-4 py-3 font-bold">Entity</th>
                  <th className="px-4 py-3 font-bold">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {auditLogs.map((al) => (
                  <tr key={al.id}>
                    <td className="px-4 py-3 whitespace-nowrap text-slate-500">{formatDateTime(al.created_at)}</td>
                    <td className="px-4 py-3 whitespace-nowrap font-semibold text-slate-800">
                      {al.actor_name || al.actor_role}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-indigo-700">{al.action}</td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">{al.entity_type}</td>
                    <td className="px-4 py-3 text-[11px] text-slate-500 max-w-md truncate">
                      {JSON.stringify(al.details)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <ComplaintDrawer
        complaintId={selectedId}
        user={user}
        departments={meta.departments}
        onClose={() => setSelectedId(null)}
        onUpdated={() => {
          loadAll();
          loadComplaints();
        }}
      />
    </AppShell>
  );
}
