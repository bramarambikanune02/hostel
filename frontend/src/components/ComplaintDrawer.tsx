import React, { useEffect, useState } from 'react';
import {
  X,
  CheckCircle2,
  Clock,
  Cpu,
  ShieldAlert,
  Lock,
  Link2,
  Upload,
  Download,
  Send,
  RotateCcw,
  ArrowRightLeft,
  AlertTriangle,
  FileText,
  Sparkles,
} from 'lucide-react';
import { apiFetch, downloadAuthenticatedFile, formatDateTime } from '../lib/api';
import { ComplaintDetailResponse, DepartmentMeta, User } from '../types';
import { FlagPills, KindPill, PriorityBadge, StatusBadge } from './Badges';

interface Props {
  complaintId: string | null;
  user: User;
  departments: DepartmentMeta[];
  onClose: () => void;
  onUpdated: () => void;
}

export function ComplaintDrawer({ complaintId, user, departments, onClose, onUpdated }: Props) {
  const [data, setData] = useState<ComplaintDetailResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [tab, setTab] = useState<'details' | 'workflow' | 'history'>('details');

  // Action states
  const [targetStatus, setTargetStatus] = useState('');
  const [remarks, setRemarks] = useState('');
  const [waitingPrompt, setWaitingPrompt] = useState('');
  const [replyText, setReplyText] = useState('');
  const [reopenReason, setReopenReason] = useState('');
  const [reassignSlug, setReassignSlug] = useState('');
  const [reassignReason, setReassignReason] = useState('');
  const [uploading, setUploading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [toast, setToast] = useState('');

  const load = async () => {
    if (!complaintId) return;
    setLoading(true);
    setError('');
    try {
      const res = await apiFetch<ComplaintDetailResponse>(`/api/complaints/${complaintId}`);
      setData(res);
      setTargetStatus(res.allowed_transitions[0] || '');
      setReassignSlug(res.complaint.department_slug || '');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load complaint details.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (complaintId) {
      setTab('details');
      setToast('');
      load();
    } else {
      setData(null);
    }
  }, [complaintId]);

  if (!complaintId) return null;

  const notify = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(''), 3500);
  };

  const handleStatusUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetStatus) return;
    setSubmitting(true);
    setError('');
    try {
      await apiFetch(`/api/complaints/${complaintId}/status`, {
        method: 'PATCH',
        body: JSON.stringify({
          status: targetStatus,
          remarks,
          waiting_info_prompt: waitingPrompt,
        }),
      });
      setRemarks('');
      setWaitingPrompt('');
      notify(`Status updated to ${targetStatus}.`);
      await load();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update status.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleStudentReply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!replyText.trim()) return;
    setSubmitting(true);
    setError('');
    try {
      await apiFetch(`/api/complaints/${complaintId}/reply`, {
        method: 'POST',
        body: JSON.stringify({ message: replyText }),
      });
      setReplyText('');
      notify('Your reply was sent to the assigned team.');
      await load();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to send reply.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleReopen = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reopenReason.trim()) return;
    setSubmitting(true);
    setError('');
    try {
      await apiFetch(`/api/complaints/${complaintId}/reopen`, {
        method: 'POST',
        body: JSON.stringify({ reason: reopenReason }),
      });
      setReopenReason('');
      notify('Complaint reopened.');
      await load();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reopen complaint.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleReassign = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reassignSlug) return;
    setSubmitting(true);
    setError('');
    try {
      await apiFetch(`/api/complaints/${complaintId}/reassign`, {
        method: 'POST',
        body: JSON.stringify({ department_slug: reassignSlug, reason: reassignReason || 'Reassigned by Warden.' }),
      });
      setReassignReason('');
      notify('Complaint reassigned successfully.');
      await load();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reassign.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError('');
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('attachment_kind', user.role === 'student' ? 'complaint' : 'resolution');
      await apiFetch(`/api/complaints/${complaintId}/attachments`, {
        method: 'POST',
        body: fd,
      });
      notify('Evidence uploaded securely.');
      await load();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const handleLinkReview = async (linkId: string, decision: 'confirmed' | 'dismissed') => {
    setError('');
    try {
      await apiFetch(`/api/incidents/links/${linkId}/review`, {
        method: 'POST',
        body: JSON.stringify({ decision }),
      });
      notify(`Related complaint link ${decision}.`);
      await load();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to review link.');
    }
  };

  const c = data?.complaint;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="fixed inset-0 bg-slate-900/45 backdrop-blur-[2px]" onClick={onClose} />
      <div className="relative w-full max-w-2xl bg-white h-full shadow-2xl flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 flex items-start justify-between gap-4 bg-slate-50/70">
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200">
                {c?.ticket_code || 'Loading...'}
              </span>
              {c && <StatusBadge status={c.status} />}
              {c && <PriorityBadge priority={c.priority} />}
            </div>
            <h2 className="mt-1.5 text-lg font-bold text-slate-900 leading-snug truncate">
              {c?.title || 'Complaint Details'}
            </h2>
            {c && (
              <FlagPills
                isConfidential={c.is_confidential}
                safetyOverride={c.safety_override_triggered}
                isOverdue={c.is_overdue}
                incidentCode={c.linked_incident?.incident_code}
              />
            )}
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-2 text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 transition"
            aria-label="Close drawer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Tabs */}
        <div className="px-6 border-b border-slate-200 flex gap-6 bg-white">
          {[
            { id: 'details', label: 'Details & Actions', icon: FileText },
            { id: 'workflow', label: 'Agentic AI Trace (9 Steps)', icon: Cpu },
            { id: 'history', label: 'Status Timeline', icon: Clock },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id as typeof tab)}
              className={`py-3 text-xs sm:text-sm font-semibold border-b-2 transition flex items-center gap-1.5 ${
                tab === t.id
                  ? 'border-indigo-600 text-indigo-700'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              <t.icon className="w-4 h-4" />
              {t.label}
            </button>
          ))}
        </div>

        {/* Alerts */}
        {(error || toast) && (
          <div className="px-6 pt-3">
            {error && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700 font-medium">
                {error}
              </div>
            )}
            {toast && (
              <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-700 font-medium flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4" /> {toast}
              </div>
            )}
          </div>
        )}

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {loading && !data && (
            <div className="py-16 text-center text-sm text-slate-500">Loading complaint details...</div>
          )}

          {data && c && tab === 'details' && (
            <>
              {/* Confidential / Safety Disclaimers */}
              {c.is_confidential && (
                <div className="rounded-xl bg-violet-50 border border-violet-200 p-4 flex gap-3">
                  <Lock className="w-5 h-5 text-violet-600 shrink-0 mt-0.5" />
                  <div className="text-xs text-violet-900 space-y-1">
                    <p className="font-bold">Confidential Complaint — Restricted to Warden Office</p>
                    <p>
                      Ordinary department admins and other students cannot view this complaint. Human review is
                      mandatory; AI does not make disciplinary decisions, medical diagnoses, or final judgments.
                    </p>
                  </div>
                </div>
              )}

              {c.safety_override_triggered && (
                <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 flex gap-3">
                  <ShieldAlert className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
                  <div className="text-xs text-rose-900 space-y-1">
                    <p className="font-bold">Deterministic Safety Guardrail Activated</p>
                    <p>{c.safety_override_reason}</p>
                  </div>
                </div>
              )}

              {/* Core Info Grid */}
              <div className="rounded-xl border border-slate-200 p-4 space-y-3 bg-white">
                <p className="text-sm text-slate-800 whitespace-pre-wrap leading-relaxed">{c.description}</p>
                <div className="pt-3 border-t border-slate-100 grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                  <div>
                    <span className="text-slate-400 block">Category</span>
                    <span className="font-semibold text-slate-800">{c.category_label}</span>
                    {c.subcategory && <span className="block text-slate-500">{c.subcategory}</span>}
                  </div>
                  <div>
                    <span className="text-slate-400 block">Location</span>
                    <span className="font-semibold text-slate-800">
                      {[c.hostel_block, c.floor_number ? `Floor ${c.floor_number}` : '', c.room_number ? `Rm ${c.room_number}` : '']
                        .filter(Boolean)
                        .join(', ') || 'Not specified'}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">Assigned Dept</span>
                    <span className="font-semibold text-slate-800">{c.department_name || 'Pending'}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">Submitted By</span>
                    <span className="font-semibold text-slate-800">{c.student_name}</span>
                    <span className="block text-slate-500 font-mono">{c.roll_number}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">Language Detected</span>
                    <span className="font-semibold text-slate-800 uppercase">{c.original_language}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">SLA Resolution Due</span>
                    <span className={`font-semibold ${c.is_overdue ? 'text-rose-600' : 'text-slate-800'}`}>
                      {formatDateTime(c.sla_resolution_due_at)}
                    </span>
                  </div>
                </div>
                {c.last_remarks && (
                  <div className="pt-3 border-t border-slate-100 text-xs">
                    <span className="text-slate-400 block mb-0.5">Latest Staff Remarks</span>
                    <p className="text-slate-700 font-medium bg-slate-50 rounded-lg px-3 py-2">{c.last_remarks}</p>
                  </div>
                )}
              </div>

              {/* Related / Duplicate Incident Matches */}
              {data.related_complaints.length > 0 && (
                <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-4 space-y-2.5">
                  <div className="flex items-center gap-2 text-xs font-bold text-indigo-900">
                    <Link2 className="w-4 h-4 text-indigo-600" />
                    Linked Shared Incident ({c.linked_incident?.incident_code}) — {data.related_complaints.length} Related Report(s)
                  </div>
                  <p className="text-[11px] text-indigo-800/80">
                    All individual student complaints are preserved and tracked separately. Staff can confirm or dismiss uncertain matches.
                  </p>
                  <div className="space-y-2">
                    {data.related_complaints.map((rc) => (
                      <div key={rc.id} className="rounded-lg bg-white border border-indigo-100 p-2.5 flex items-center justify-between gap-3 text-xs">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="font-mono font-semibold text-indigo-700">{rc.ticket_code}</span>
                            <StatusBadge status={rc.status} />
                            <span className="text-[10px] font-semibold text-slate-500">
                              {Math.round(rc.similarity_score * 100)}% match
                            </span>
                          </div>
                          <p className="text-slate-700 truncate mt-0.5">{rc.title}</p>
                        </div>
                        {user.role !== 'student' && rc.link_status === 'pending_review' && (
                          <div className="flex gap-1.5 shrink-0">
                            <button
                              onClick={() => handleLinkReview(rc.link_id, 'confirmed')}
                              className="px-2 py-1 rounded bg-emerald-600 text-white font-medium hover:bg-emerald-700"
                            >
                              Confirm
                            </button>
                            <button
                              onClick={() => handleLinkReview(rc.link_id, 'dismissed')}
                              className="px-2 py-1 rounded bg-slate-200 text-slate-700 font-medium hover:bg-slate-300"
                            >
                              Dismiss
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Student Waiting Info Reply */}
              {user.role === 'student' && c.status === 'Waiting for Information' && (
                <form onSubmit={handleStudentReply} className="rounded-xl border border-orange-200 bg-orange-50/70 p-4 space-y-2.5">
                  <div className="flex items-center gap-2 text-xs font-bold text-orange-900">
                    <AlertTriangle className="w-4 h-4 text-orange-600" />
                    Additional Information Requested by Staff
                  </div>
                  <p className="text-xs text-orange-800">{c.waiting_info_prompt || c.last_remarks}</p>
                  <textarea
                    value={replyText}
                    onChange={(e) => setReplyText(e.target.value)}
                    rows={2}
                    placeholder="Type your reply here..."
                    className="w-full rounded-lg border border-orange-200 bg-white px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-orange-400"
                    required
                  />
                  <button
                    disabled={submitting}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-orange-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-orange-700 disabled:opacity-50"
                  >
                    <Send className="w-3.5 h-3.5" /> Send Reply
                  </button>
                </form>
              )}

              {/* Student / Warden Reopen Action */}
              {(user.role === 'student' || user.role === 'warden') && ['Resolved', 'Closed'].includes(c.status) && (
                <form onSubmit={handleReopen} className="rounded-xl border border-slate-200 p-4 space-y-2.5 bg-slate-50/60">
                  <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
                    <RotateCcw className="w-4 h-4 text-slate-600" /> Issue Not Resolved? Reopen Complaint
                  </div>
                  <input
                    value={reopenReason}
                    onChange={(e) => setReopenReason(e.target.value)}
                    placeholder="Explain why the issue still persists..."
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    required
                  />
                  <button
                    disabled={submitting}
                    className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-900 disabled:opacity-50"
                  >
                    Reopen Complaint
                  </button>
                </form>
              )}

              {/* Staff Status Update Action */}
              {user.role !== 'student' && data.allowed_transitions.length > 0 && (
                <form onSubmit={handleStatusUpdate} className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3">
                  <h3 className="text-xs font-bold uppercase tracking-wide text-slate-600">Update Complaint Status</h3>
                  <div className="grid sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-600 mb-1">Next Status</label>
                      <select
                        value={targetStatus}
                        onChange={(e) => setTargetStatus(e.target.value)}
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      >
                        {data.allowed_transitions.map((st) => (
                          <option key={st} value={st}>
                            {st}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                  {targetStatus === 'Waiting for Information' && (
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-600 mb-1">Question for Student</label>
                      <input
                        value={waitingPrompt}
                        onChange={(e) => setWaitingPrompt(e.target.value)}
                        placeholder="What additional detail do you need?"
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      />
                    </div>
                  )}
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">Remarks / Action Taken</label>
                    <textarea
                      value={remarks}
                      onChange={(e) => setRemarks(e.target.value)}
                      rows={2}
                      placeholder="Add repair notes, inspection findings, or escalation reason..."
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                  </div>
                  <button
                    disabled={submitting}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50 transition"
                  >
                    <CheckCircle2 className="w-4 h-4" /> Save Status Update
                  </button>
                </form>
              )}

              {/* Warden Reassign */}
              {user.role === 'warden' && !c.is_confidential && (
                <form onSubmit={handleReassign} className="rounded-xl border border-slate-200 p-4 space-y-3 bg-white">
                  <div className="flex items-center gap-2 text-xs font-bold text-slate-700">
                    <ArrowRightLeft className="w-4 h-4 text-indigo-600" /> Warden Department Reassignment
                  </div>
                  <div className="grid sm:grid-cols-2 gap-2.5">
                    <select
                      value={reassignSlug}
                      onChange={(e) => setReassignSlug(e.target.value)}
                      className="rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    >
                      {departments.map((d) => (
                        <option key={d.slug} value={d.slug}>
                          {d.name}
                        </option>
                      ))}
                    </select>
                    <input
                      value={reassignReason}
                      onChange={(e) => setReassignReason(e.target.value)}
                      placeholder="Reason for reassignment"
                      className="rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                  </div>
                  <button
                    disabled={submitting}
                    className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
                  >
                    Reassign Department
                  </button>
                </form>
              )}

              {/* Attachments */}
              <div className="rounded-xl border border-slate-200 p-4 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-bold uppercase tracking-wide text-slate-600">
                    Attachments & Evidence ({data.attachments.length})
                  </h3>
                  <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-lg bg-white border border-slate-300 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition">
                    <Upload className="w-3.5 h-3.5" />
                    {uploading ? 'Uploading...' : user.role === 'student' ? 'Upload Photo' : 'Upload Repair Proof'}
                    <input type="file" accept=".jpg,.jpeg,.png,.webp,.pdf" className="hidden" onChange={handleFileUpload} disabled={uploading} />
                  </label>
                </div>
                {data.attachments.length === 0 ? (
                  <p className="text-xs text-slate-400">No files attached yet.</p>
                ) : (
                  <div className="space-y-2">
                    {data.attachments.map((att) => (
                      <div key={att.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 border border-slate-200/70 text-xs">
                        <div className="min-w-0">
                          <p className="font-medium text-slate-800 truncate">{att.original_filename}</p>
                          <p className="text-[11px] text-slate-500">
                            {att.attachment_kind === 'resolution' ? 'Resolution Evidence' : 'Student Upload'} · {(att.size_bytes / 1024).toFixed(1)} KB
                          </p>
                        </div>
                        <button
                          onClick={() => downloadAuthenticatedFile(`/api/attachments/${att.id}/download`, att.original_filename)}
                          className="inline-flex items-center gap-1 text-indigo-600 hover:text-indigo-800 font-semibold"
                        >
                          <Download className="w-3.5 h-3.5" /> Open
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}

          {data && tab === 'workflow' && (
            <div className="space-y-4">
              {data.ai_analysis && (
                <div className="rounded-xl border border-indigo-200 bg-indigo-50/50 p-4 space-y-2">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-1.5 text-xs font-bold text-indigo-900">
                      <Sparkles className="w-4 h-4 text-indigo-600" />
                      {data.ai_analysis.provider}
                    </div>
                    <span className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded-full bg-white text-indigo-700 ring-1 ring-indigo-200">
                      {data.ai_analysis.mode === 'live_llm' ? 'LIVE LLM' : 'DEMO LOCAL HYBRID'} · {Math.round(data.ai_analysis.confidence * 100)}% conf
                    </span>
                  </div>
                  <p className="text-xs text-slate-700">{data.ai_analysis.reasoning_summary}</p>
                  {data.ai_analysis.disclaimer && (
                    <p className="text-[11px] font-medium text-violet-800 bg-violet-100/70 rounded-lg px-2.5 py-1.5">
                      {data.ai_analysis.disclaimer}
                    </p>
                  )}
                </div>
              )}

              {data.workflow_run ? (
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span>Executed 9-step stateful workflow via validated backend tools</span>
                    <span className="font-mono font-semibold text-slate-700">Total: {data.workflow_run.total_latency_ms} ms</span>
                  </div>
                  <div className="relative space-y-2.5 before:absolute before:left-[15px] before:top-3 before:bottom-3 before:w-px before:bg-slate-200">
                    {data.workflow_run.steps.map((step) => (
                      <div key={step.step} className="relative pl-10">
                        <div className="absolute left-0 top-1.5 h-8 w-8 rounded-full bg-white border-2 border-indigo-500 flex items-center justify-center text-xs font-bold text-indigo-700 shadow-sm">
                          {step.step}
                        </div>
                        <div className="rounded-xl border border-slate-200 bg-white p-3">
                          <div className="flex items-center justify-between gap-2 flex-wrap">
                            <div className="flex items-center gap-2">
                              <span className="text-sm font-bold text-slate-900">{step.name}</span>
                              <KindPill kind={step.kind} />
                            </div>
                            <span className="text-[11px] font-mono text-slate-400">{step.latency_ms} ms</span>
                          </div>
                          <p className="mt-1 text-xs text-slate-600 leading-relaxed">{step.summary}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <p className="text-xs text-slate-500">No workflow run recorded for this ticket.</p>
              )}
            </div>
          )}

          {data && tab === 'history' && (
            <div className="relative space-y-3 before:absolute before:left-3 before:top-2 before:bottom-2 before:w-px before:bg-slate-200">
              {data.history.map((h) => (
                <div key={h.id} className="relative pl-8">
                  <div className="absolute left-1.5 top-2 h-3 w-3 rounded-full bg-indigo-600 ring-4 ring-indigo-50" />
                  <div className="rounded-xl border border-slate-200 bg-white p-3">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <div className="flex items-center gap-2 text-xs">
                        {h.from_status && (
                          <>
                            <span className="text-slate-400">{h.from_status}</span>
                            <span className="text-slate-300">→</span>
                          </>
                        )}
                        <StatusBadge status={h.to_status} />
                      </div>
                      <span className="text-[11px] text-slate-400">{formatDateTime(h.created_at)}</span>
                    </div>
                    <p className="mt-1.5 text-xs text-slate-700">{h.note}</p>
                    <p className="mt-1 text-[10px] text-slate-400 uppercase tracking-wide">
                      By {h.actor_name || h.changed_by_role.replace('_', ' ')} · {h.source.replace('_', ' ')}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
