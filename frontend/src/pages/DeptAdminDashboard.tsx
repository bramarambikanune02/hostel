import React, { useEffect, useState } from 'react';
import {
  LayoutDashboard,
  ClipboardList,
  Link2,
  Siren,
  CheckCircle2,
  AlertTriangle,
  Clock,
  Loader2,
  Search,
  Lock,
} from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell } from 'recharts';
import { apiFetch, formatDateTime, formatRelativeTime } from '../lib/api';
import { AppMeta, Complaint, EmergencyIncident, NotificationItem, SharedIncident, User } from '../types';
import { AppShell, NavItem } from '../components/AppShell';
import { FlagPills, KpiCard, PriorityBadge, StatusBadge } from '../components/Badges';
import { ComplaintDrawer } from '../components/ComplaintDrawer';

interface Props {
  user: User;
  meta: AppMeta;
  onLogout: () => void;
}

const CHART_COLORS = ['#4F46E5', '#0EA5E9', '#F59E0B', '#EF4444'];

export function DeptAdminDashboard({ user, meta, onLogout }: Props) {
  const [tab, setTab] = useState('overview');
  const [kpis, setKpis] = useState({
    total_assigned: 0,
    new_complaints: 0,
    in_progress: 0,
    resolved: 0,
    overdue: 0,
    escalated: 0,
    avg_resolution_hours: 0,
    sla_compliance_rate: 100,
  });
  const [byStatus, setByStatus] = useState<Array<{ name: string; value: number }>>([]);
  const [byPriority, setByPriority] = useState<Array<{ name: string; value: number }>>([]);
  const [complaints, setComplaints] = useState<Complaint[]>([]);
  const [incidents, setIncidents] = useState<SharedIncident[]>([]);
  const [emergencies, setEmergencies] = useState<EmergencyIncident[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [priorityFilter, setPriorityFilter] = useState('');
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const isSecurity = user.department_slug === 'security';

  const loadAll = async () => {
    const [dash, ntf, incs] = await Promise.all([
      apiFetch<{ kpis: typeof kpis; charts: { by_status: typeof byStatus; by_priority: typeof byPriority } }>('/api/dashboard/department'),
      apiFetch<{ items: NotificationItem[]; unread_count: number }>('/api/notifications'),
      apiFetch<{ items: SharedIncident[] }>('/api/incidents'),
    ]);
    setKpis(dash.kpis);
    setByStatus(dash.charts.by_status);
    setByPriority(dash.charts.by_priority);
    setNotifications(ntf.items);
    setUnreadCount(ntf.unread_count);
    setIncidents(incs.items);

    if (isSecurity) {
      const em = await apiFetch<{ items: EmergencyIncident[] }>('/api/emergencies');
      setEmergencies(em.items);
    }
  };

  const loadComplaints = async () => {
    const qs = new URLSearchParams({ page_size: '50', sort: 'priority' });
    if (search.trim()) qs.set('search', search.trim());
    if (statusFilter) qs.set('status', statusFilter);
    if (priorityFilter) qs.set('priority', priorityFilter);
    const res = await apiFetch<{ items: Complaint[] }>(`/api/complaints?${qs.toString()}`);
    setComplaints(res.items);
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    loadComplaints();
  }, [statusFilter, priorityFilter]);

  const handleLinkReview = async (linkId: string, decision: 'confirmed' | 'dismissed') => {
    await apiFetch(`/api/incidents/links/${linkId}/review`, {
      method: 'POST',
      body: JSON.stringify({ decision }),
    });
    loadAll();
  };

  const handleEmergencyUpdate = async (id: string, status: string) => {
    await apiFetch(`/api/emergencies/${id}/update`, {
      method: 'PATCH',
      body: JSON.stringify({ status, responder_notes: `Updated to ${status} by Security Head.` }),
    });
    loadAll();
  };

  const navItems: NavItem[] = [
    { id: 'overview', label: 'Department Overview', icon: LayoutDashboard },
    { id: 'queue', label: 'Assigned Complaints', icon: ClipboardList, badge: kpis.new_complaints, badgeTone: 'indigo' },
    { id: 'incidents', label: 'Shared Incidents', icon: Link2, badge: incidents.length, badgeTone: 'amber' },
    ...(isSecurity ? [{ id: 'emergencies', label: 'Emergency SOS', icon: Siren, badge: emergencies.filter((e) => e.status === 'Active').length, badgeTone: 'rose' as const }] : []),
  ];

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
      pageTitle={user.department_name || 'Department Admin'}
      pageSubtitle="Strictly scoped to your assigned department · Confidential complaints & outpasses restricted to Warden"
    >
      {/* Transparency banner */}
      <div className="mb-5 rounded-xl bg-slate-100 border border-slate-200 px-4 py-2.5 flex items-center gap-2 text-xs text-slate-600">
        <Lock className="w-4 h-4 text-slate-500 shrink-0" />
        <span>
          Backend RBAC active: You can only view and update non-confidential tickets assigned to{' '}
          <strong className="text-slate-900">{user.department_name}</strong>.
        </span>
      </div>

      {tab === 'overview' && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
            <KpiCard label="Assigned Total" value={kpis.total_assigned} icon={ClipboardList} tone="indigo" />
            <KpiCard label="New / Action Needed" value={kpis.new_complaints} icon={Clock} tone="amber" />
            <KpiCard label="In Progress" value={kpis.in_progress} icon={Loader2} tone="slate" />
            <KpiCard label="Resolved" value={kpis.resolved} icon={CheckCircle2} tone="emerald" />
            <KpiCard label="Overdue" value={kpis.overdue} sublabel={`SLA Compliance: ${kpis.sla_compliance_rate}%`} icon={AlertTriangle} tone="rose" />
          </div>

          <div className="grid lg:grid-cols-2 gap-5">
            <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-card">
              <h2 className="text-sm font-bold text-slate-900 mb-4">Workload by Priority</h2>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={byPriority}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                    <Tooltip />
                    <Bar dataKey="value" radius={[6, 6, 0, 0]}>
                      {byPriority.map((_, idx) => (
                        <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-card">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-bold text-slate-900">Department Status Breakdown</h2>
                <span className="text-xs font-semibold text-indigo-600">Avg Resolution: {kpis.avg_resolution_hours}h</span>
              </div>
              <div className="h-60">
                {byStatus.length === 0 ? (
                  <div className="h-full flex items-center justify-center text-xs text-slate-400">No complaints yet</div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={byStatus} layout="vertical" margin={{ left: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                      <YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="value" fill="#4F46E5" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === 'queue' && (
        <div className="space-y-4">
          <div className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-wrap gap-3 shadow-card">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && loadComplaints()}
                placeholder="Search ticket, room, student..."
                className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-xs"
              />
            </div>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white">
              <option value="">All Statuses</option>
              {meta.statuses.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <select value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white">
              <option value="">All Priorities</option>
              {meta.priorities.map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
            <button onClick={loadComplaints} className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white">
              Filter
            </button>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 shadow-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase tracking-wider text-[10px]">
                  <tr>
                    <th className="px-4 py-3 font-bold">Ticket</th>
                    <th className="px-4 py-3 font-bold">Complaint</th>
                    <th className="px-4 py-3 font-bold">Location</th>
                    <th className="px-4 py-3 font-bold">Priority</th>
                    <th className="px-4 py-3 font-bold">Status</th>
                    <th className="px-4 py-3 font-bold">Updated</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {complaints.length === 0 ? (
                    <tr><td colSpan={6} className="p-10 text-center text-slate-400">No complaints assigned right now.</td></tr>
                  ) : (
                    complaints.map((c) => (
                      <tr key={c.id} onClick={() => setSelectedId(c.id)} className="hover:bg-indigo-50/40 cursor-pointer">
                        <td className="px-4 py-3.5 font-mono font-bold text-indigo-700 whitespace-nowrap">{c.ticket_code}</td>
                        <td className="px-4 py-3.5 max-w-xs">
                          <p className="font-semibold text-slate-900 truncate">{c.title}</p>
                          <FlagPills safetyOverride={c.safety_override_triggered} isOverdue={c.is_overdue} incidentCode={c.linked_incident?.incident_code} />
                        </td>
                        <td className="px-4 py-3.5 text-slate-600 whitespace-nowrap">
                          {c.hostel_block} {c.room_number ? `· Rm ${c.room_number}` : ''}
                        </td>
                        <td className="px-4 py-3.5"><PriorityBadge priority={c.priority} /></td>
                        <td className="px-4 py-3.5"><StatusBadge status={c.status} /></td>
                        <td className="px-4 py-3.5 text-slate-500 whitespace-nowrap">{formatRelativeTime(c.updated_at)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {tab === 'incidents' && (
        <div className="space-y-4">
          {incidents.length === 0 ? (
            <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-xs text-slate-400">
              No shared incident clusters detected for your department yet.
            </div>
          ) : (
            incidents.map((inc) => (
              <div key={inc.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-card space-y-3">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200">
                      {inc.incident_code}
                    </span>
                    <h3 className="text-sm font-bold text-slate-900">{inc.title}</h3>
                  </div>
                  <span className="text-xs font-semibold text-slate-600">{inc.complaint_count} confirmed report(s)</span>
                </div>
                <p className="text-xs text-slate-500">{inc.summary}</p>
                <div className="space-y-2">
                  {inc.links.map((lk) => (
                    <div key={lk.link_id} className="flex items-center justify-between gap-3 rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-xs">
                      <div className="min-w-0">
                        <span className="font-mono font-bold text-indigo-700 mr-2">{lk.ticket_code}</span>
                        <span className="font-medium text-slate-800">{lk.title}</span>
                        <span className="ml-2 text-[10px] text-slate-500">({Math.round(lk.similarity_score * 100)}% sim · {lk.link_status})</span>
                      </div>
                      {lk.link_status === 'pending_review' && (
                        <div className="flex gap-1.5 shrink-0">
                          <button onClick={() => handleLinkReview(lk.link_id, 'confirmed')} className="px-2 py-1 rounded bg-emerald-600 text-white font-semibold">Confirm</button>
                          <button onClick={() => handleLinkReview(lk.link_id, 'dismissed')} className="px-2 py-1 rounded bg-slate-200 text-slate-700 font-semibold">Dismiss</button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'emergencies' && isSecurity && (
        <div className="space-y-3">
          {emergencies.map((em) => (
            <div key={em.id} className="bg-white rounded-2xl border border-red-200 p-4 shadow-card space-y-2">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold text-red-700">{em.incident_code}</span>
                  <span className="text-sm font-bold text-slate-900">{em.emergency_type}</span>
                </div>
                <StatusBadge status={em.status} />
              </div>
              <p className="text-xs text-slate-700">{em.student_name} ({em.hostel_block} Rm {em.room_number}) — {em.description || em.location_details}</p>
              <div className="flex items-center justify-between gap-2 pt-1">
                <span className="text-[11px] text-slate-400">{formatDateTime(em.created_at)}</span>
                {em.status !== 'Resolved' && em.status !== 'Cancelled' && (
                  <div className="flex gap-2">
                    <button onClick={() => handleEmergencyUpdate(em.id, 'Acknowledged')} className="rounded-lg bg-amber-500 text-white px-3 py-1 text-xs font-bold">Acknowledge</button>
                    <button onClick={() => handleEmergencyUpdate(em.id, 'Responding')} className="rounded-lg bg-blue-600 text-white px-3 py-1 text-xs font-bold">Responding</button>
                    <button onClick={() => handleEmergencyUpdate(em.id, 'Resolved')} className="rounded-lg bg-emerald-600 text-white px-3 py-1 text-xs font-bold">Mark Resolved</button>
                  </div>
                )}
              </div>
            </div>
          ))}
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
