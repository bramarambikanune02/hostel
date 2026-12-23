import React, { useEffect, useState } from 'react';
import { X, Sparkles, Lock, Upload, ShieldAlert, Cpu, CheckCircle2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { AppMeta, User, WorkflowStep } from '../types';
import { PriorityBadge } from './Badges';

interface Props {
  open: boolean;
  defaultConfidential?: boolean;
  meta: AppMeta;
  user: User;
  onClose: () => void;
  onCreated: (complaintId: string) => void;
}

const SAMPLE_PROMPTS = [
  { label: 'English (Leak)', text: 'Water is leaking heavily from the pipe near room 204 in Block B since morning.' },
  { label: 'Telugu (Plumbing)', text: 'Block B room 204 బయట పైప్ లీక్ అవుతోంది, నీరు కారుతోంది' },
  { label: 'Hindi (Wi-Fi)', text: 'Mere room 208 Block B mein wifi baar baar disconnect ho raha hai aur speed slow hai' },
  { label: 'Safety (Sparks)', text: 'Exposed electrical wire and sparks with burning smell near switchboard in room 105' },
];

interface PreviewResult {
  mode: string;
  provider: string;
  detected_language: string;
  category_label: string;
  subcategory: string;
  final_priority: string;
  confidence: number;
  is_confidential: boolean;
  safety_override_triggered: boolean;
  safety_override_reason: string;
  disclaimer: string;
  department?: { name: string } | null;
  location?: { hostel_block?: string; floor_number?: string; room_number?: string };
}

export function SubmitComplaintModal({ open, defaultConfidential = false, meta, user, onClose, onCreated }: Props) {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [category, setCategory] = useState('');
  const [subcategory, setSubcategory] = useState('');
  const [isConfidential, setIsConfidential] = useState(defaultConfidential);
  const [hostelBlock, setHostelBlock] = useState(user.hostel_block || 'Block B');
  const [floorNumber, setFloorNumber] = useState(user.floor_number || '2');
  const [roomNumber, setRoomNumber] = useState(user.room_number || '');
  const [files, setFiles] = useState<File[]>([]);

  const [preview, setPreview] = useState<PreviewResult | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [successResult, setSuccessResult] = useState<{ ticket: string; steps: WorkflowStep[]; dept: string; id: string; incident?: string | null } | null>(null);

  useEffect(() => {
    if (open) {
      setIsConfidential(defaultConfidential);
      setTitle('');
      setDescription('');
      setCategory(defaultConfidential ? 'personal_roommate' : '');
      setSubcategory('');
      setFiles([]);
      setPreview(null);
      setError('');
      setSuccessResult(null);
    }
  }, [open, defaultConfidential]);

  // Debounced live AI preview
  useEffect(() => {
    if (!open || description.trim().length < 10 || successResult) {
      setPreview(null);
      return;
    }
    const timer = setTimeout(async () => {
      setPreviewLoading(true);
      try {
        const res = await apiFetch<{ preview: PreviewResult }>('/api/ai/preview', {
          method: 'POST',
          body: JSON.stringify({ description, title, category, subcategory, is_confidential: isConfidential }),
        });
        setPreview(res.preview);
      } catch {
        // ignore silent preview error
      } finally {
        setPreviewLoading(false);
      }
    }, 420);
    return () => clearTimeout(timer);
  }, [description, title, category, subcategory, isConfidential, open, successResult]);

  if (!open) return null;

  const selectedCatMeta = category ? meta.categories[category] : undefined;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (description.trim().length < 6) {
      setError('Please describe the issue in at least a few words.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      const fd = new FormData();
      fd.append('title', title);
      fd.append('description', description);
      fd.append('category', category);
      fd.append('subcategory', subcategory);
      fd.append('is_confidential', String(isConfidential));
      fd.append('hostel_block', hostelBlock);
      fd.append('floor_number', floorNumber);
      fd.append('room_number', roomNumber);
      files.forEach((f) => fd.append('files', f));

      const res = await apiFetch<{
        complaint: { id: string; ticket_code: string; department_name?: string; linked_incident?: { incident_code: string } | null };
        workflow: { steps: WorkflowStep[] };
      }>('/api/complaints', {
        method: 'POST',
        body: fd,
      });

      setSuccessResult({
        id: res.complaint.id,
        ticket: res.complaint.ticket_code,
        dept: res.complaint.department_name || 'Assigned Department',
        steps: res.workflow.steps,
        incident: res.complaint.linked_incident?.incident_code || null,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit complaint.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-[2px]" onClick={onClose} />
      <div className="relative w-full max-w-2xl max-h-[92vh] rounded-2xl bg-white shadow-2xl flex flex-col overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
          <div className="flex items-center gap-2.5">
            <div className={`p-2 rounded-lg ${isConfidential ? 'bg-violet-100 text-violet-700' : 'bg-indigo-100 text-indigo-700'}`}>
              {isConfidential ? <Lock className="w-5 h-5" /> : <Sparkles className="w-5 h-5" />}
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900">
                {isConfidential ? 'Submit Confidential Personal Complaint' : 'AI-Assisted Complaint Submission'}
              </h2>
              <p className="text-xs text-slate-500">
                Describe naturally in English, Telugu, or Hindi — AI extracts category, urgency & routing.
              </p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-2 text-slate-400 hover:text-slate-700 hover:bg-slate-200/70">
            <X className="w-5 h-5" />
          </button>
        </div>

        {successResult ? (
          <div className="p-6 space-y-5 overflow-y-auto">
            <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-4 flex items-start gap-3">
              <CheckCircle2 className="w-6 h-6 text-emerald-600 shrink-0" />
              <div>
                <p className="text-sm font-bold text-emerald-900">
                  Complaint <span className="font-mono">{successResult.ticket}</span> Triaged & Routed!
                </p>
                <p className="text-xs text-emerald-800 mt-0.5">
                  Assigned to <strong>{successResult.dept}</strong> via 9-step validated agentic workflow.
                  {successResult.incident && (
                    <span> Linked to shared incident <strong className="font-mono">{successResult.incident}</strong> (your ticket is preserved separately).</span>
                  )}
                </p>
              </div>
            </div>
            <div className="space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">Agentic Workflow Execution Summary</h3>
              <div className="grid sm:grid-cols-3 gap-2">
                {successResult.steps.map((s) => (
                  <div key={s.step} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs">
                    <div className="flex items-center justify-between font-semibold text-slate-800">
                      <span>{s.step}. {s.name}</span>
                      <span className="text-[10px] font-mono text-slate-400">{s.latency_ms}ms</span>
                    </div>
                    <p className="text-[10px] text-slate-500 uppercase mt-0.5">{s.kind}</p>
                  </div>
                ))}
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                onClick={() => {
                  onCreated(successResult.id);
                  onClose();
                }}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
              >
                Track Complaint & Full Trace
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="flex-1 overflow-y-auto p-6 space-y-4">
            {error && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs font-medium text-rose-700">
                {error}
              </div>
            )}

            {/* Quick multilingual example chips */}
            {!isConfidential && (
              <div className="space-y-1.5">
                <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wide">Try conversational examples:</p>
                <div className="flex flex-wrap gap-1.5">
                  {SAMPLE_PROMPTS.map((sp) => (
                    <button
                      type="button"
                      key={sp.label}
                      onClick={() => setDescription(sp.text)}
                      className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-slate-600 transition border border-slate-200"
                    >
                      {sp.label}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Describe your issue (required)</label>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                rows={3}
                placeholder="e.g., The bathroom tap in my room has been leaking since yesterday..."
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                required
              />
            </div>

            {/* Live AI Extraction Preview */}
            {(previewLoading || preview) && (
              <div className="rounded-xl border border-indigo-200 bg-indigo-50/50 p-3.5 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold text-indigo-900">
                    <Cpu className="w-4 h-4 text-indigo-600" />
                    Live AI Triage Preview
                  </span>
                  {preview && (
                    <span className="text-[10px] font-mono font-semibold text-indigo-700 bg-white px-2 py-0.5 rounded-full ring-1 ring-indigo-200">
                      {preview.mode === 'live_llm' ? 'LIVE LLM' : 'DEMO LOCAL'} · LANG: {preview.detected_language.toUpperCase()}
                    </span>
                  )}
                </div>
                {previewLoading && !preview ? (
                  <p className="text-xs text-indigo-700">Analyzing text & safety rules...</p>
                ) : preview ? (
                  <>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                      <div className="bg-white rounded-lg p-2 border border-indigo-100">
                        <span className="text-[10px] text-slate-400 block">Category</span>
                        <span className="font-semibold text-slate-800">{preview.category_label}</span>
                      </div>
                      <div className="bg-white rounded-lg p-2 border border-indigo-100">
                        <span className="text-[10px] text-slate-400 block">Priority</span>
                        <PriorityBadge priority={preview.final_priority} />
                      </div>
                      <div className="bg-white rounded-lg p-2 border border-indigo-100">
                        <span className="text-[10px] text-slate-400 block">Department</span>
                        <span className="font-semibold text-slate-800">{preview.department?.name || 'Auto'}</span>
                      </div>
                      <div className="bg-white rounded-lg p-2 border border-indigo-100">
                        <span className="text-[10px] text-slate-400 block">Location</span>
                        <span className="font-semibold text-slate-800">
                          {preview.location?.hostel_block || '—'} {preview.location?.room_number ? `Rm ${preview.location.room_number}` : ''}
                        </span>
                      </div>
                    </div>
                    {preview.safety_override_triggered && (
                      <div className="flex items-center gap-1.5 text-[11px] font-semibold text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-2.5 py-1.5">
                        <ShieldAlert className="w-4 h-4 shrink-0" />
                        Safety Rule Override: {preview.safety_override_reason}
                      </div>
                    )}
                    {preview.disclaimer && (
                      <p className="text-[11px] text-violet-800 font-medium">{preview.disclaimer}</p>
                    )}
                  </>
                ) : null}
              </div>
            )}

            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Short Title (optional)</label>
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Auto-generated if left blank"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Category Hint (optional)</label>
                <select
                  value={category}
                  onChange={(e) => {
                    setCategory(e.target.value);
                    setSubcategory('');
                    if (e.target.value === 'personal_roommate') setIsConfidential(true);
                  }}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  <option value="">Let AI decide automatically</option>
                  {Object.entries(meta.categories)
                    .filter(([k]) => k !== 'outpass_gatepass')
                    .map(([k, v]) => (
                      <option key={k} value={k}>
                        {v.code}. {v.label}
                      </option>
                    ))}
                </select>
              </div>
            </div>

            {selectedCatMeta && (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Subcategory</label>
                <select
                  value={subcategory}
                  onChange={(e) => setSubcategory(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  <option value="">Auto-detect subcategory</option>
                  {selectedCatMeta.subcategories.map((sub) => (
                    <option key={sub} value={sub}>
                      {sub}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Hostel Block</label>
                <input
                  value={hostelBlock}
                  onChange={(e) => setHostelBlock(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Floor</label>
                <input
                  value={floorNumber}
                  onChange={(e) => setFloorNumber(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Room No.</label>
                <input
                  value={roomNumber}
                  onChange={(e) => setRoomNumber(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>

            {/* Confidential Toggle */}
            <label className="flex items-start gap-3 rounded-xl border border-violet-200 bg-violet-50/50 p-3 cursor-pointer">
              <input
                type="checkbox"
                checked={isConfidential}
                onChange={(e) => setIsConfidential(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-violet-300 text-violet-600 focus:ring-violet-500"
              />
              <div className="text-xs">
                <span className="font-bold text-violet-900 flex items-center gap-1">
                  <Lock className="w-3.5 h-3.5" /> Mark as Confidential (Warden Only)
                </span>
                <p className="text-violet-800/80 mt-0.5">
                  For roommate conflicts, harassment, ragging, bullying, privacy, or safety concerns. Never shared with department admins.
                </p>
              </div>
            </label>

            {/* File upload */}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Attach Image / Evidence (optional, max 5 MB)</label>
              <label className="flex items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-300 hover:border-indigo-400 bg-slate-50 px-4 py-3 text-xs font-medium text-slate-600 cursor-pointer transition">
                <Upload className="w-4 h-4" />
                {files.length > 0 ? `${files.length} file(s) selected: ${files.map((f) => f.name).join(', ')}` : 'Click to attach JPG, PNG, WEBP, or PDF'}
                <input
                  type="file"
                  multiple
                  accept=".jpg,.jpeg,.png,.webp,.pdf"
                  className="hidden"
                  onChange={(e) => setFiles(Array.from(e.target.files || []).slice(0, 4))}
                />
              </label>
            </div>

            <div className="pt-2 flex justify-end gap-2">
              <button type="button" onClick={onClose} className="rounded-lg px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100">
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className={`rounded-lg px-5 py-2 text-xs font-semibold text-white transition disabled:opacity-50 ${
                  isConfidential ? 'bg-violet-600 hover:bg-violet-700' : 'bg-indigo-600 hover:bg-indigo-700'
                }`}
              >
                {submitting ? 'Running Agentic Workflow...' : 'Submit Complaint'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
