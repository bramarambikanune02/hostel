export type Role = 'student' | 'department_admin' | 'warden';
export type Priority = 'Low' | 'Medium' | 'High' | 'Critical';

export interface User {
  id: string;
  email: string;
  full_name: string;
  phone: string;
  role: Role;
  department_id?: string | null;
  department_slug?: string | null;
  department_name?: string | null;
  department_short_name?: string | null;
  student_id?: string | null;
  roll_number?: string | null;
  hostel_block?: string | null;
  floor_number?: string | null;
  room_number?: string | null;
  preferred_language?: string;
}

export interface CategoryMeta {
  code: string;
  label: string;
  default_department: string;
  confidential: boolean;
  subcategories: string[];
}

export interface DepartmentMeta {
  id: string;
  slug: string;
  name: string;
  short_name: string;
  description: string;
}

export interface EmergencyContact {
  label: string;
  number: string;
  type: 'hostel' | 'external_manual';
}

export interface DemoAccount {
  role: Role;
  label: string;
  email: string;
  password_hint: string;
}

export interface AIStatus {
  mode: 'demo_local' | 'live_llm';
  provider: string;
  model: string;
  embeddings: string;
  label: string;
}

export interface ChannelStatus {
  configured: boolean;
  status: string;
  label: string;
}

export interface AppMeta {
  categories: Record<string, CategoryMeta>;
  departments: DepartmentMeta[];
  outpass_types: string[];
  emergency_categories: string[];
  emergency_contacts: EmergencyContact[];
  priorities: Priority[];
  statuses: string[];
  ai_status: AIStatus;
  notification_channels: {
    in_app: ChannelStatus;
    email: ChannelStatus;
    sms: ChannelStatus;
    whatsapp: ChannelStatus;
    external_delivery_note: string;
  };
  demo_mode: boolean;
  demo_accounts_notice?: string;
  demo_accounts?: DemoAccount[];
}

export interface LinkedIncident {
  link_id: string;
  incident_id: string;
  incident_code: string;
  similarity_score: number;
  link_status: 'confirmed' | 'pending_review' | 'dismissed';
  match_reason: string;
  complaint_count: number;
}

export interface Complaint {
  id: string;
  ticket_code: string;
  student_id: string;
  student_name?: string;
  student_email?: string;
  student_phone?: string;
  roll_number?: string;
  title: string;
  description: string;
  original_language: string;
  category: string;
  category_label: string;
  subcategory: string;
  priority: Priority;
  severity_score: number;
  status: string;
  hostel_block: string;
  floor_number: string;
  room_number: string;
  location_note: string;
  assigned_department_id: string | null;
  department_slug?: string | null;
  department_name?: string | null;
  department_short_name?: string | null;
  is_confidential: boolean;
  safety_override_triggered: boolean;
  safety_override_reason: string;
  warden_alerted: boolean;
  requires_human_review: boolean;
  is_overdue: boolean;
  sla_response_due_at?: string | null;
  sla_resolution_due_at?: string | null;
  resolved_at?: string | null;
  closed_at?: string | null;
  escalated_at?: string | null;
  escalation_reason?: string;
  reopen_count: number;
  last_remarks: string;
  waiting_info_prompt: string;
  student_reply_note: string;
  linked_incident: LinkedIncident | null;
  attachment_count: number;
  created_at: string;
  updated_at: string;
}

export interface WorkflowStep {
  step: number;
  name: string;
  kind: 'ai' | 'hybrid' | 'deterministic';
  status: string;
  summary: string;
  latency_ms: number;
  details: Record<string, unknown>;
}

export interface ComplaintDetailResponse {
  complaint: Complaint;
  history: Array<{
    id: string;
    from_status: string;
    to_status: string;
    changed_by_role: string;
    actor_name?: string;
    note: string;
    source: string;
    created_at: string;
  }>;
  attachments: Array<{
    id: string;
    attachment_kind: 'complaint' | 'resolution';
    original_filename: string;
    mime_type: string;
    size_bytes: number;
    created_at: string;
  }>;
  ai_analysis: {
    mode: string;
    provider: string;
    detected_language: string;
    predicted_category: string;
    predicted_subcategory: string;
    predicted_priority: string;
    final_priority: string;
    predicted_department_slug: string;
    confidence: number;
    safety_rule_triggered: number;
    safety_rule_details: string;
    reasoning_summary: string;
    disclaimer: string;
    extracted_location: {
      hostel_block?: string;
      floor_number?: string;
      room_number?: string;
      extracted_from_text?: boolean;
    };
  } | null;
  workflow_run: {
    id: string;
    total_latency_ms: number;
    mode: string;
    steps: WorkflowStep[];
    created_at: string;
  } | null;
  related_complaints: Array<{
    id: string;
    ticket_code: string;
    title: string;
    status: string;
    priority: string;
    hostel_block: string;
    room_number: string;
    link_id: string;
    similarity_score: number;
    link_status: string;
    match_reason: string;
  }>;
  allowed_transitions: string[];
}

export interface OutpassRequest {
  id: string;
  request_code: string;
  student_name?: string;
  roll_number?: string;
  hostel_block?: string;
  room_number?: string;
  request_type: string;
  destination: string;
  reason: string;
  departure_time: string;
  expected_return_time: string;
  emergency_contact: string;
  status: 'Pending' | 'Approved' | 'Rejected' | 'Cancelled';
  reviewer_name?: string;
  reviewer_remarks: string;
  reviewed_at?: string;
  created_at: string;
}

export interface EmergencyIncident {
  id: string;
  incident_code: string;
  student_name?: string;
  student_phone?: string;
  roll_number?: string;
  emergency_type: string;
  description: string;
  hostel_block: string;
  floor_number: string;
  room_number: string;
  location_details: string;
  status: 'Active' | 'Acknowledged' | 'Responding' | 'Resolved' | 'Cancelled';
  acknowledged_by_name?: string;
  acknowledged_at?: string;
  responder_notes: string;
  resolved_by_name?: string;
  resolved_at?: string;
  cancelled_at?: string;
  cancellation_reason: string;
  human_review_note: string;
  created_at: string;
}

export interface NotificationItem {
  id: string;
  title: string;
  message: string;
  notification_type: string;
  severity: 'info' | 'warning' | 'critical' | 'success';
  entity_type: string;
  entity_id: string;
  is_read: boolean;
  created_at: string;
}

export interface SharedIncident {
  id: string;
  incident_code: string;
  title: string;
  category: string;
  hostel_block: string;
  floor_number: string;
  department_short_name?: string;
  priority: string;
  status: string;
  summary: string;
  complaint_count: number;
  updated_at: string;
  links: Array<{
    link_id: string;
    complaint_id: string;
    ticket_code: string;
    title: string;
    status: string;
    student_name: string;
    hostel_block: string;
    room_number: string;
    similarity_score: number;
    link_status: 'confirmed' | 'pending_review' | 'dismissed';
    match_reason: string;
  }>;
}

export interface HostelInsight {
  id: string;
  type: string;
  severity: 'info' | 'warning' | 'critical';
  title: string;
  description: string;
  metric: string;
}

export interface SLAPolicy {
  id: string;
  priority: Priority;
  response_hours: number;
  resolution_hours: number;
  warning_ratio: number;
  auto_escalate_enabled: number;
  updated_at: string;
}

export interface AuditLogEntry {
  id: string;
  actor_name?: string;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id: string;
  details: Record<string, unknown>;
  created_at: string;
}
