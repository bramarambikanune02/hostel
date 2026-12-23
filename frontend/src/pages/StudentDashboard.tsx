import React, { useEffect, useState } from 'react';
import {
  LayoutDashboard,
  Plus,
  FileText,
  CalendarClock,
  Lock,
  Siren,
  Search,
  Clock,
  CheckCircle2,
  Loader2,
  Phone,
  Sparkles,
  Bell,
} from 'lucide-react';
import { apiFetch, formatDateTime, formatRelativeTime } from '../lib/api';
import { AppMeta, Complaint, EmergencyIncident, NotificationItem, OutpassRequest, User } from '../types';
import { AppShell, NavItem } from '../components/AppShell';
import { FlagPills, KpiCard, PriorityBadge, StatusBadge } from '../components/Badges';
import { SubmitComplaintModal } from '../components/SubmitComplaintModal';
import { EmergencySosModal } from '../components/EmergencySosModal';
import { ComplaintDrawer } from '../components/ComplaintDrawer';

interface Props {
  user: User;
  meta: AppMeta;
  onLogout: () => void;
}

export function StudentDashboard({ user, meta, onLogout }: Props) {
  const [tab, setTab] = useState('overview');
  const [kpis, setKpis] = useState({
    total_complaints: 0,
    pending_complaints: 0,
    in_progress_complaints: 0,
    resolved_complaints: 0,
    pending_outpasses: 0,
    active_sos: 0,
  });
  const [complaints, setComplaints] = useState<Complaint[]>([]);
  const [totalPages, setTotalPages] = useState(1);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [sortBy, setSortBy] = useState('newest');

  const [outpasses, setOutpasses] = useState<OutpassRequest[]>([]);
  const [emergencies, setEmergencies] = useState<EmergencyIncident[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);

  const [submitOpen, setSubmitOpen] = useState(false);
  const [submitConfidential, setSubmitConfidential] = useState(false);
  const [sosOpen, setSosOpen] = useState(false);
  const [selectedComplaintId, setSelectedComplaintId] = useState<string | null>(null);

  // Outpass form
  const [opType, setOpType] = useState(meta.outpass_types[0] || 'Day outpass');
  const [opDest, setOpDest] = useState('');
  const [opReason, setOpReason] = useState('');
  const [opDep, setOpDep] = useState('');
  const [opRet, setOpRet] = useState('');
  const [opContact, setOpContact] = useState(user.phone || '');
  const [opSaving, setOpSaving] = useState(false);
  const [opMsg, setOpMsg] = useState('');
  const [opErr, setOpErr] = useState('');

  const loadAll = async () => {
    setLoading(true);
    try {
      const [dash, ntf, ops, ems] = await Promise.all([
        apiFetch<{ kpis: typeof kpis }>('/api/dashboard/student'),
        apiFetch<{ items: NotificationItem[]; unread_count: number }>('/api/notifications'),
        apiFetch<{ items: OutpassRequest[] }>('/api/outpasses'),
        apiFetch<{ items: EmergencyIncident[] }>('/api/emergencies'),
      ]);
      setKpis(dash.kpis);
      setNotifications(ntf.items);
      setUnreadCount(ntf.unread_count);
      setOutpasses(ops.items);
      setEmergencies(ems.items);
    } finally {
      setLoading(false);
    }
  };

  const loadComplaints = async () => {
    const qs = new URLSearchParams({
      page: String(page),
      page_size: '10',
      sort: sortBy,
    });
    if (search.trim()) qs.set('search', search.trim());
    if (statusFilter) qs.set('status', statusFilter);
    const res = await apiFetch<{ items: Complaint[]; total_pages: number }>(`/api/complaints?${qs.toString()}`);
    setComplaints(res.items);
    setTotalPages(res.total_pages);
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    loadComplaints();
  }, [page, statusFilter, sortBy]);

  const handleMarkRead = async (id: string) => {
    await apiFetch(`/api/notifications/${id}/read`, { method: 'POST' });
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
    setUnreadCount((c) => Math.max(0, c - 1));
  };

  const handleMarkAllRead = async () => {
    await apiFetch('/api/notifications/read-all', { method: 'POST' });
    setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    setUnreadCount(0);
  };

  const handleCreateOutpass = async (e: React.FormEvent) => {
    e.preventDefault();
    setOpSaving(true);
    setOpMsg('');
    setOpErr('');
    try {
      await apiFetch('/api/outpasses', {
        method: 'POST',
        body: JSON.stringify({
          request_type: opType,
          destination: opDest,
          reason: opReason,
          departure_time: opDep,
          expected_return_time: opRet,
          emergency_contact: opContact,
        }),
      });
      setOpDest('');
      setOpReason('');
      setOpMsg('Outpass request submitted to the Warden Office.');
      await loadAll();
    } catch (err) {
      setOpErr(err instanceof Error ? err.message : 'Failed to submit outpass.');
    } finally {
      setOpSaving(false);
    }
  };

  const navItems: NavItem[] = [
    { id: 'overview', label: 'My Dashboard', icon: LayoutDashboard },
    { id: 'complaints', label: 'My Complaints', icon: FileText, badge: kpis.pending_complaints, badgeTone: 'indigo' },
    { id: 'outpass', label: 'Outpass & Gatepass', icon: CalendarClock, badge: kpis.pending_outpasses, badgeTone: 'amber' },
    { id: 'emergency', label: 'Emergency SOS', icon: Siren, badge: kpis.active_sos, badgeTone: 'rose' },
    { id: 'notifications', label: 'Notifications', icon: Bell, badge: unreadCount, badgeTone: 'indigo' },
  ];

  const ComplaintsTable = ({ items }: { items: Complaint[] }) => (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-card overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase tracking-wider text-[10px]">
            <tr>
              <th className="px-4 py-3 font-bold">Ticket</th>
              <th className="px-4 py-3 font-bold">Issue & Flags</th>
              <th className="px-4 py-3 font-bold">Category</th>
              <th className="px-4 py-3 font-bold">Priority</th>
              <th className="px-4 py-3 font-bold">Department</th>
              <th className="px-4 py-3 font-bold">Status</th>
              <th className="px-4 py-3 font-bold">Created</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-12 text-center text-slate-400">
                  No complaints match your view. Submit a complaint to see AI triage in action.
                </td>
              </tr>
            ) : (
              items.map((c) => (
                <tr
                  key={c.id}
                  onClick={() => setSelectedComplaintId(c.id)}
                  className="hover:bg-indigo-50/40 cursor-pointer transition"
                >
                  <td className="px-4 py-3.5 font-mono font-bold text-indigo-700 whitespace-nowrap">
                    {c.ticket_code}
                  </td>
                  <td className="px-4 py-3.5 max-w-xs">
                    <p className="font-semibold text-slate-900 truncate">{c.title}</p>
                    <FlagPills
                      isConfidential={c.is_confidential}
                      safetyOverride={c.safety_override_triggered}
                      isOverdue={c.is_overdue}
                      incidentCode={c.linked_incident?.incident_code}
                    />
                  </td>
                  <td className="px-4 py-3.5 text-slate-600 whitespace-nowrap">{c.category_label}</td>
                  <td className="px-4 py-3.5 whitespace-nowrap">
                    <PriorityBadge priority={c.priority} />
                  </td>
                  <td className="px-4 py-3.5 text-slate-700 font-medium whitespace-nowrap">
                    {c.department_short_name || 'Pending'}
                  </td>
                  <td className="px-4 py-3.5 whitespace-nowrap">
                    <StatusBadge status={c.status} />
                  </td>
                  <td className="px-4 py-3.5 text-slate-500 whitespace-nowrap">
                    {formatRelativeTime(c.created_at)}
                  </td>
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
      onMarkRead={handleMarkRead}
      onMarkAllRead={handleMarkAllRead}
      onLogout={onLogout}
      onOpenSos={() => setSosOpen(true)}
      pageTitle={`Welcome, ${user.full_name.split(' ')[0]}`}
      pageSubtitle={`${user.hostel_block} · Floor ${user.floor_number} · Room ${user.room_number} · Roll ${user.roll_number}`}
      headerActions={
        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              setSubmitConfidential(false);
              setSubmitOpen(true);
            }}
            className="rounded-xl bg-indigo-600 hover:bg-indigo-700 px-3.5 py-2 text-xs font-bold text-white inline-flex items-center gap-1.5 shadow-sm transition"
          >
            <Plus className="w-4 h-4" />
            <span className="hidden sm:inline">Submit Complaint</span>
          </button>
        </div>
      }
    >
      {tab === 'overview' && (
        <div className="space-y-6">
          {/* KPI Strip */}
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
            <KpiCard label="Total Complaints" value={kpis.total_complaints} icon={FileText} tone="indigo" />
            <KpiCard label="Pending" value={kpis.pending_complaints} icon={Clock} tone="amber" />
            <KpiCard label="In Progress" value={kpis.in_progress_complaints} icon={Loader2} tone="slate" />
            <KpiCard label="Resolved" value={kpis.resolved_complaints} icon={CheckCircle2} tone="emerald" />
            <KpiCard label="Pending Outpass" value={kpis.pending_outpasses} icon={CalendarClock} tone="violet" />
          </div>

          {/* Quick Actions */}
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <button
              onClick={() => {
                setSubmitConfidential(false);
                setSubmitOpen(true);
              }}
              className="rounded-2xl bg-gradient-to-br from-indigo-600 to-indigo-700 hover:from-indigo-500 hover:to-indigo-600 p-5 text-left text-white shadow-soft transition"
            >
              <Sparkles className="w-6 h-6 text-indigo-200" />
              <p className="mt-3 text-sm font-bold">Submit Complaint (AI)</p>
              <p className="mt-1 text-xs text-indigo-100">Type in English, Telugu, or Hindi — auto-routed.</p>
            </button>
            <button
              onClick={() => {
                setSubmitConfidential(true);
                setSubmitOpen(true);
              }}
              className="rounded-2xl bg-white hover:bg-violet-50 border border-violet-200 p-5 text-left transition shadow-card"
            >
              <Lock className="w-6 h-6 text-violet-600" />
              <p className="mt-3 text-sm font-bold text-slate-900">Confidential Complaint</p>
              <p className="mt-1 text-xs text-slate-600">Harassment, ragging & roommate issues → Warden only.</p>
            </button>
            <button
              onClick={() => setTab('outpass')}
              className="rounded-2xl bg-white hover:bg-amber-50 border border-slate-200 p-5 text-left transition shadow-card"
            >
              <CalendarClock className="w-6 h-6 text-amber-600" />
              <p className="mt-3 text-sm font-bold text-slate-900">Request Outpass</p>
              <p className="mt-1 text-xs text-slate-600">Day pass, overnight leave, or return extension.</p>
            </button>
            <button
              onClick={() => setSosOpen(true)}
              className="rounded-2xl bg-red-600 hover:bg-red-700 p-5 text-left text-white shadow-lg shadow-red-600/20 transition"
            >
              <Siren className="w-6 h-6 text-red-100" />
              <p className="mt-3 text-sm font-bold">Emergency SOS</p>
              <p className="mt-1 text-xs text-red-100">Immediate Warden & Security alert (bypasses AI).</p>
            </button>
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-800">Recent Complaints</h2>
              <button onClick={() => setTab('complaints')} className="text-xs font-semibold text-indigo-600 hover:text-indigo-800">
                View all →
              </button>
            </div>
            <ComplaintsTable items={complaints.slice(0, 6)} />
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
                placeholder="Search by ticket code, issue, room..."
                className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white"
            >
              <option value="">All Statuses</option>
              {meta.statuses.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white"
            >
              <option value="newest">Newest First</option>
              <option value="priority">Highest Priority</option>
              <option value="oldest">Oldest First</option>
            </select>
            <button onClick={loadComplaints} className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white">
              Search
            </button>
          </div>

          <ComplaintsTable items={complaints} />

          {totalPages > 1 && (
            <div className="flex items-center justify-end gap-2 text-xs">
              <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white disabled:opacity-40">
                Prev
              </button>
              <span className="font-semibold text-slate-600">Page {page} of {totalPages}</span>
              <button disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white disabled:opacity-40">
                Next
              </button>
            </div>
          )}
        </div>
      )}

      {tab === 'outpass' && (
        <div className="grid lg:grid-cols-5 gap-6">
          <form onSubmit={handleCreateOutpass} className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5 space-y-3.5 shadow-card h-fit">
            <h2 className="text-sm font-bold text-slate-900">New Outpass / Gatepass Request</h2>
            <p className="text-[11px] text-slate-500">Approved exclusively by the Warden Office (never maintenance staff).</p>
            {opErr && <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">{opErr}</div>}
            {opMsg && <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-700">{opMsg}</div>}
            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">Request Type</label>
              <select value={opType} onChange={(e) => setOpType(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white">
                {meta.outpass_types.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">Destination</label>
              <input value={opDest} onChange={(e) => setOpDest(e.target.value)} placeholder="e.g., Home / City Hospital" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" required />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">Reason</label>
              <textarea value={opReason} onChange={(e) => setOpReason(e.target.value)} rows={2} placeholder="Brief reason for leave" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" required />
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">Departure</label>
                <input type="datetime-local" value={opDep} onChange={(e) => setOpDep(e.target.value)} className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs" required />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">Expected Return</label>
                <input type="datetime-local" value={opRet} onChange={(e) => setOpRet(e.target.value)} className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs" required />
              </div>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">Emergency Contact</label>
              <input value={opContact} onChange={(e) => setOpContact(e.target.value)} placeholder="+91-XXXXXXXXXX" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
            </div>
            <button disabled={opSaving} className="w-full rounded-xl bg-indigo-600 hover:bg-indigo-700 py-2.5 text-xs font-bold text-white disabled:opacity-50">
              {opSaving ? 'Submitting...' : 'Submit Outpass Request'}
            </button>
          </form>

          <div className="lg:col-span-3 space-y-3">
            <h2 className="text-sm font-bold text-slate-900">Outpass History</h2>
            {outpasses.length === 0 ? (
              <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-xs text-slate-400">
                No outpass requests submitted yet.
              </div>
            ) : (
              outpasses.map((op) => (
                <div key={op.id} className="bg-white rounded-2xl border border-slate-200 p-4 shadow-card space-y-2">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-indigo-700">{op.request_code}</span>
                      <span className="text-xs font-bold text-slate-900">{op.request_type}</span>
                    </div>
                    <StatusBadge status={op.status} />
                  </div>
                  <p className="text-xs text-slate-700">
                    <strong>{op.destination}</strong> — {op.reason}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    Out: {formatDateTime(op.departure_time)} · Return: {formatDateTime(op.expected_return_time)}
                  </p>
                  {op.reviewer_remarks && (
                    <p className="text-[11px] bg-slate-50 rounded-lg px-3 py-2 text-slate-700 border border-slate-100">
                      <strong>Warden note:</strong> {op.reviewer_remarks}
                    </p>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === 'emergency' && (
        <div className="space-y-6">
          <div className="rounded-2xl bg-red-600 text-white p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4 shadow-lg">
            <div>
              <h2 className="text-lg font-extrabold flex items-center gap-2">
                <Siren className="w-6 h-6" /> Emergency SOS System
              </h2>
              <p className="text-xs text-red-100 mt-1 max-w-xl">
                Bypasses AI & normal queues to alert Warden and Security responders immediately inside the app. Does not
                automatically call external emergency services (112/101/108).
              </p>
            </div>
            <button onClick={() => setSosOpen(true)} className="rounded-xl bg-white text-red-700 hover:bg-red-50 px-5 py-3 text-xs font-extrabold shrink-0 shadow">
              ACTIVATE SOS ALERT
            </button>
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {meta.emergency_contacts.map((ct) => (
              <div key={`${ct.label}-${ct.number}`} className="bg-white rounded-xl border border-slate-200 p-4 flex items-center justify-between">
                <div>
                  <p className="text-xs font-bold text-slate-800">{ct.label}</p>
                  <p className="text-[10px] text-slate-400 uppercase">{ct.type === 'external_manual' ? 'Manual Dial' : 'Hostel Desk'}</p>
                </div>
                <a href={`tel:${ct.number}`} className="inline-flex items-center gap-1 font-mono text-xs font-bold text-red-700 bg-red-50 px-2.5 py-1.5 rounded-lg">
                  <Phone className="w-3.5 h-3.5" /> {ct.number}
                </a>
              </div>
            ))}
          </div>

          <div className="space-y-3">
            <h3 className="text-sm font-bold text-slate-900">Your SOS Alert History</h3>
            {emergencies.length === 0 ? (
              <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-xs text-slate-400">
                No SOS alerts activated.
              </div>
            ) : (
              emergencies.map((em) => (
                <div key={em.id} className="bg-white rounded-xl border border-slate-200 p-4 shadow-card space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-red-700">{em.incident_code}</span>
                      <span className="text-xs font-bold text-slate-900">{em.emergency_type}</span>
                    </div>
                    <StatusBadge status={em.status} />
                  </div>
                  <p className="text-xs text-slate-600">{em.location_details} {em.description ? `— ${em.description}` : ''}</p>
                  {em.responder_notes && <p className="text-[11px] bg-slate-50 rounded px-2.5 py-1.5 text-slate-700">Responder: {em.responder_notes}</p>}
                  <p className="text-[10px] text-slate-400">{formatDateTime(em.created_at)}</p>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === 'notifications' && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <p className="text-xs text-slate-500">{meta.notification_channels.external_delivery_note}</p>
            {unreadCount > 0 && (
              <button onClick={handleMarkAllRead} className="text-xs font-semibold text-indigo-600 hover:text-indigo-800 shrink-0">
                Mark all read
              </button>
            )}
          </div>
          <div className="bg-white rounded-2xl border border-slate-200 divide-y divide-slate-100 shadow-card">
            {notifications.length === 0 ? (
              <p className="p-10 text-center text-xs text-slate-400">No notifications yet.</p>
            ) : (
              notifications.map((n) => (
                <div key={n.id} onClick={() => handleMarkRead(n.id)} className={`p-4 cursor-pointer hover:bg-slate-50 ${n.is_read ? '' : 'bg-indigo-50/40'}`}>
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-bold text-slate-900">{n.title}</p>
                    <span className="text-[10px] text-slate-400">{formatDateTime(n.created_at)}</span>
                  </div>
                  <p className="text-xs text-slate-600 mt-1">{n.message}</p>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      <SubmitComplaintModal
        open={submitOpen}
        defaultConfidential={submitConfidential}
        meta={meta}
        user={user}
        onClose={() => setSubmitOpen(false)}
        onCreated={(id) => {
          loadAll();
          loadComplaints();
          setSelectedComplaintId(id);
        }}
      />

      <EmergencySosModal
        open={sosOpen}
        categories={meta.emergency_categories}
        contacts={meta.emergency_contacts}
        user={user}
        onClose={() => setSosOpen(false)}
        onTriggered={() => loadAll()}
      />

      <ComplaintDrawer
        complaintId={selectedComplaintId}
        user={user}
        departments={meta.departments}
        onClose={() => setSelectedComplaintId(null)}
        onUpdated={() => {
          loadAll();
          loadComplaints();
        }}
      />
    </AppShell>
  );
}
