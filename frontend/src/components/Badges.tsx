import React from 'react';
import { Lock, ShieldAlert, AlertTriangle, Link2 } from 'lucide-react';

export function PriorityBadge({ priority }: { priority: string }) {
  const styles: Record<string, string> = {
    Low: 'bg-slate-100 text-slate-700 ring-slate-200',
    Medium: 'bg-sky-50 text-sky-700 ring-sky-200',
    High: 'bg-amber-50 text-amber-800 ring-amber-200',
    Critical: 'bg-rose-50 text-rose-700 ring-rose-200 font-semibold',
  };
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${
        styles[priority] || styles.Medium
      }`}
    >
      {priority === 'Critical' && <span className="h-1.5 w-1.5 rounded-full bg-rose-600 animate-pulse" />}
      {priority}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    Submitted: 'bg-slate-100 text-slate-700 ring-slate-200',
    'AI Analysing': 'bg-indigo-50 text-indigo-700 ring-indigo-200',
    Assigned: 'bg-blue-50 text-blue-700 ring-blue-200',
    Accepted: 'bg-cyan-50 text-cyan-800 ring-cyan-200',
    'In Progress': 'bg-amber-50 text-amber-800 ring-amber-200',
    'Waiting for Information': 'bg-orange-50 text-orange-800 ring-orange-200',
    Resolved: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
    Closed: 'bg-slate-100 text-slate-600 ring-slate-200',
    Reopened: 'bg-fuchsia-50 text-fuchsia-700 ring-fuchsia-200',
    Escalated: 'bg-rose-100 text-rose-800 ring-rose-300 font-semibold',
    Pending: 'bg-amber-50 text-amber-800 ring-amber-200',
    Approved: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
    Rejected: 'bg-rose-50 text-rose-700 ring-rose-200',
    Active: 'bg-red-600 text-white ring-red-700 font-semibold',
    Acknowledged: 'bg-amber-500 text-white ring-amber-600 font-semibold',
    Responding: 'bg-blue-600 text-white ring-blue-700 font-semibold',
    Cancelled: 'bg-slate-200 text-slate-700 ring-slate-300',
  };
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${
        styles[status] || styles.Submitted
      }`}
    >
      {status}
    </span>
  );
}

export function FlagPills({
  isConfidential,
  safetyOverride,
  isOverdue,
  incidentCode,
}: {
  isConfidential?: boolean;
  safetyOverride?: boolean;
  isOverdue?: boolean;
  incidentCode?: string | null;
}) {
  return (
    <div className="flex flex-wrap items-center gap-1 mt-1">
      {isConfidential && (
        <span className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-semibold bg-violet-50 text-violet-700 ring-1 ring-violet-200">
          <Lock className="w-2.5 h-2.5" /> Confidential
        </span>
      )}
      {safetyOverride && (
        <span className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-semibold bg-rose-50 text-rose-700 ring-1 ring-rose-200">
          <ShieldAlert className="w-2.5 h-2.5" /> Safety Rule
        </span>
      )}
      {isOverdue && (
        <span className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-semibold bg-red-50 text-red-700 ring-1 ring-red-200">
          <AlertTriangle className="w-2.5 h-2.5" /> Overdue
        </span>
      )}
      {incidentCode && (
        <span className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-mono font-medium bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200">
          <Link2 className="w-2.5 h-2.5" /> {incidentCode}
        </span>
      )}
    </div>
  );
}

export function KindPill({ kind }: { kind: 'ai' | 'hybrid' | 'deterministic' }) {
  const styles = {
    ai: 'bg-indigo-50 text-indigo-700 ring-indigo-200',
    hybrid: 'bg-violet-50 text-violet-700 ring-violet-200',
    deterministic: 'bg-slate-100 text-slate-700 ring-slate-200',
  };
  const labels = { ai: 'AI Intelligence', hybrid: 'AI + Safety Rule', deterministic: 'Deterministic Rule' };
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ring-inset ${styles[kind]}`}>
      {labels[kind]}
    </span>
  );
}

export function KpiCard({
  label,
  value,
  sublabel,
  icon: Icon,
  tone = 'slate',
}: {
  label: string;
  value: string | number;
  sublabel?: string;
  icon: React.ComponentType<{ className?: string }>;
  tone?: 'slate' | 'indigo' | 'emerald' | 'amber' | 'rose' | 'violet';
}) {
  const tones = {
    slate: 'bg-slate-100 text-slate-700',
    indigo: 'bg-indigo-50 text-indigo-600',
    emerald: 'bg-emerald-50 text-emerald-600',
    amber: 'bg-amber-50 text-amber-600',
    rose: 'bg-rose-50 text-rose-600',
    violet: 'bg-violet-50 text-violet-600',
  };
  return (
    <div className="rounded-xl bg-white p-4 sm:p-5 border border-slate-200/80 shadow-card hover:shadow-soft transition-shadow">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
          <p className="mt-1.5 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 tabular-nums">
            {value}
          </p>
          {sublabel && <p className="mt-1 text-xs text-slate-500">{sublabel}</p>}
        </div>
        <div className={`rounded-lg p-2.5 ${tones[tone]}`}>
          <Icon className="w-5 h-5" />
        </div>
      </div>
    </div>
  );
}
