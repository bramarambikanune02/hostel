import React, { useState } from 'react';
import { X, Siren, Phone, AlertTriangle, CheckCircle2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { EmergencyContact, EmergencyIncident, User } from '../types';

interface Props {
  open: boolean;
  categories: string[];
  contacts: EmergencyContact[];
  user: User;
  onClose: () => void;
  onTriggered: (incident: EmergencyIncident) => void;
}

export function EmergencySosModal({ open, categories, contacts, user, onClose, onTriggered }: Props) {
  const [selectedType, setSelectedType] = useState(categories[0] || 'Fire or smoke');
  const [description, setDescription] = useState('');
  const [locationDetails, setLocationDetails] = useState(
    [user.hostel_block, user.floor_number ? `Floor ${user.floor_number}` : '', user.room_number ? `Room ${user.room_number}` : '']
      .filter(Boolean)
      .join(', ')
  );
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [sentIncident, setSentIncident] = useState<EmergencyIncident | null>(null);
  const [cancelReason, setCancelReason] = useState('');

  if (!open) return null;

  const handleTrigger = async () => {
    setSending(true);
    setError('');
    try {
      const res = await apiFetch<{ emergency: EmergencyIncident }>('/api/emergencies', {
        method: 'POST',
        body: JSON.stringify({
          emergency_type: selectedType,
          description,
          location_details: locationDetails,
          hostel_block: user.hostel_block || '',
          floor_number: user.floor_number || '',
          room_number: user.room_number || '',
        }),
      });
      setSentIncident(res.emergency);
      onTriggered(res.emergency);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to send SOS alert.');
    } finally {
      setSending(false);
    }
  };

  const handleCancelAccidental = async () => {
    if (!sentIncident) return;
    setSending(true);
    try {
      const res = await apiFetch<{ emergency: EmergencyIncident }>(`/api/emergencies/${sentIncident.id}/cancel`, {
        method: 'POST',
        body: JSON.stringify({ reason: cancelReason || 'Activated accidentally — I am safe.' }),
      });
      setSentIncident(res.emergency);
      onTriggered(res.emergency);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Cancellation update failed.');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-950/65 backdrop-blur-sm" onClick={onClose} />
      <div className="relative w-full max-w-xl max-h-[92vh] rounded-2xl bg-white shadow-2xl overflow-hidden flex flex-col border-2 border-red-500">
        <div className="bg-red-600 text-white px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-full bg-white/20">
              <Siren className="w-6 h-6" />
            </div>
            <div>
              <h2 className="text-lg font-extrabold tracking-tight">Emergency SOS Alert</h2>
              <p className="text-xs text-red-100">Bypasses AI & normal queue · Immediate Warden & Security alert</p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-red-100 hover:bg-white/15">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {/* Honest Emergency Service Disclosure */}
          <div className="rounded-xl bg-amber-50 border border-amber-200 px-3.5 py-2.5 flex gap-2.5 text-xs text-amber-900">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <p>
              <strong>Important:</strong> This sends an immediate <strong>in-app alert</strong> to hostel Warden and Security
              responders. It does <strong>not</strong> automatically call external emergency services (112/101/108). For
              life-threatening danger, dial emergency numbers directly below.
            </p>
          </div>

          {error && (
            <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs font-semibold text-rose-700">
              {error}
            </div>
          )}

          {sentIncident ? (
            <div className="space-y-4">
              <div className="rounded-xl bg-red-50 border border-red-200 p-4 text-center space-y-2">
                <CheckCircle2 className="w-10 h-10 text-red-600 mx-auto" />
                <p className="text-base font-bold text-red-900">
                  {sentIncident.status === 'Cancelled'
                    ? `Cancellation Recorded (${sentIncident.incident_code})`
                    : `SOS Alert Dispatched (${sentIncident.incident_code})`}
                </p>
                <p className="text-xs text-red-800">
                  {sentIncident.status === 'Cancelled'
                    ? 'Responders were notified of your cancellation update. The original alert is preserved in the audit log without automatic penalty.'
                    : 'Warden & Security Head have been alerted immediately inside the app. Stay in a safe area if possible.'}
                </p>
              </div>

              {sentIncident.status !== 'Cancelled' && (
                <div className="rounded-xl border border-slate-200 p-4 space-y-2.5 bg-slate-50">
                  <p className="text-xs font-bold text-slate-700">Activated accidentally?</p>
                  <input
                    value={cancelReason}
                    onChange={(e) => setCancelReason(e.target.value)}
                    placeholder="Optional note (e.g., Accidental press, I am safe)"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                  />
                  <button
                    onClick={handleCancelAccidental}
                    disabled={sending}
                    className="rounded-lg bg-slate-800 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-900 disabled:opacity-50"
                  >
                    Send Cancellation Update (Preserves Record)
                  </button>
                </div>
              )}
            </div>
          ) : (
            <>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-2">Select Emergency Type</label>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {categories.map((cat) => (
                    <button
                      type="button"
                      key={cat}
                      onClick={() => setSelectedType(cat)}
                      className={`text-left rounded-lg px-3 py-2 text-xs font-semibold border transition ${
                        selectedType === cat
                          ? 'bg-red-600 text-white border-red-600 shadow-sm'
                          : 'bg-white text-slate-700 border-slate-200 hover:border-red-300 hover:bg-red-50/40'
                      }`}
                    >
                      {cat}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">Current Location (pre-filled, edit if needed)</label>
                <input
                  value={locationDetails}
                  onChange={(e) => setLocationDetails(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-red-500"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">Quick Details (optional — do not delay alert)</label>
                <textarea
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  rows={2}
                  placeholder="Optional details for responders..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-red-500"
                />
              </div>

              <button
                type="button"
                onClick={handleTrigger}
                disabled={sending}
                className="w-full rounded-xl bg-red-600 hover:bg-red-700 py-3.5 text-sm font-extrabold text-white shadow-lg shadow-red-600/30 transition flex items-center justify-center gap-2 disabled:opacity-60"
              >
                <Siren className="w-5 h-5" />
                {sending ? 'DISPATCHING IMMEDIATE ALERT...' : 'SEND EMERGENCY SOS NOW'}
              </button>
            </>
          )}

          {/* Configurable Hostel Emergency Contacts */}
          <div className="pt-2 border-t border-slate-200 space-y-2">
            <p className="text-[11px] font-bold uppercase tracking-wide text-slate-500 flex items-center gap-1.5">
              <Phone className="w-3.5 h-3.5" /> Hostel & Manual Emergency Contacts
            </p>
            <div className="grid sm:grid-cols-2 gap-2">
              {contacts.map((ct) => (
                <a
                  key={`${ct.label}-${ct.number}`}
                  href={`tel:${ct.number}`}
                  className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 px-3 py-2 text-xs transition"
                >
                  <span className="font-medium text-slate-700 truncate pr-2">{ct.label}</span>
                  <span className="font-mono font-bold text-red-700 shrink-0">{ct.number}</span>
                </a>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
