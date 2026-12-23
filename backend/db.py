"""Relational database layer (SQLite default, PostgreSQL migration provided)."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from config import DB_PATH

_local = threading.local()


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_id(prefix: str = "") -> str:
    raw = uuid.uuid4().hex[:12]
    return f"{prefix}_{raw}" if prefix else raw


def get_connection() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        _local.conn = conn
    return conn


@contextmanager
def transaction():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    return dict(row)


def rows_to_dicts(rows: Iterable[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [dict(r) for r in rows]


def init_db() -> None:
    """Create all relational tables and indexes if they do not exist."""
    schema_sql = """
    CREATE TABLE IF NOT EXISTS departments (
        id TEXT PRIMARY KEY,
        slug TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        short_name TEXT NOT NULL,
        description TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        email TEXT UNIQUE NOT NULL,
        full_name TEXT NOT NULL,
        phone TEXT DEFAULT '',
        role TEXT NOT NULL CHECK (role IN ('student', 'department_admin', 'warden')),
        department_id TEXT REFERENCES departments(id) ON DELETE SET NULL,
        password_hash TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1,
        preferred_language TEXT NOT NULL DEFAULT 'en',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS students (
        id TEXT PRIMARY KEY,
        user_id TEXT UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        roll_number TEXT UNIQUE NOT NULL,
        hostel_block TEXT NOT NULL,
        floor_number TEXT NOT NULL,
        room_number TEXT NOT NULL,
        year_of_study INTEGER DEFAULT 1,
        guardian_name TEXT DEFAULT '',
        guardian_phone TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        token_hash TEXT UNIQUE NOT NULL,
        expires_at TEXT NOT NULL,
        created_at TEXT NOT NULL,
        user_agent TEXT DEFAULT '',
        revoked INTEGER NOT NULL DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS sla_policies (
        id TEXT PRIMARY KEY,
        priority TEXT UNIQUE NOT NULL CHECK (priority IN ('Low', 'Medium', 'High', 'Critical')),
        response_hours REAL NOT NULL,
        resolution_hours REAL NOT NULL,
        warning_ratio REAL NOT NULL DEFAULT 0.75,
        auto_escalate_enabled INTEGER NOT NULL DEFAULT 1,
        updated_by TEXT REFERENCES users(id) ON DELETE SET NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS incidents (
        id TEXT PRIMARY KEY,
        incident_code TEXT UNIQUE NOT NULL,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        subcategory TEXT DEFAULT '',
        hostel_block TEXT DEFAULT '',
        floor_number TEXT DEFAULT '',
        room_number TEXT DEFAULT '',
        department_id TEXT REFERENCES departments(id) ON DELETE SET NULL,
        priority TEXT NOT NULL DEFAULT 'Medium',
        status TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open', 'In Progress', 'Resolved', 'Closed')),
        summary TEXT DEFAULT '',
        complaint_count INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS complaints (
        id TEXT PRIMARY KEY,
        ticket_code TEXT UNIQUE NOT NULL,
        student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        description TEXT NOT NULL,
        original_language TEXT NOT NULL DEFAULT 'en',
        category TEXT NOT NULL,
        subcategory TEXT DEFAULT '',
        priority TEXT NOT NULL DEFAULT 'Medium' CHECK (priority IN ('Low', 'Medium', 'High', 'Critical')),
        severity_score INTEGER NOT NULL DEFAULT 2,
        status TEXT NOT NULL DEFAULT 'Submitted',
        hostel_block TEXT DEFAULT '',
        floor_number TEXT DEFAULT '',
        room_number TEXT DEFAULT '',
        location_note TEXT DEFAULT '',
        assigned_department_id TEXT REFERENCES departments(id) ON DELETE SET NULL,
        is_confidential INTEGER NOT NULL DEFAULT 0,
        safety_override_triggered INTEGER NOT NULL DEFAULT 0,
        safety_override_reason TEXT DEFAULT '',
        warden_alerted INTEGER NOT NULL DEFAULT 0,
        requires_human_review INTEGER NOT NULL DEFAULT 0,
        is_overdue INTEGER NOT NULL DEFAULT 0,
        sla_response_due_at TEXT,
        sla_resolution_due_at TEXT,
        sla_warned_at TEXT,
        first_responded_at TEXT,
        resolved_at TEXT,
        closed_at TEXT,
        escalated_at TEXT,
        escalation_reason TEXT DEFAULT '',
        reopen_count INTEGER NOT NULL DEFAULT 0,
        last_remarks TEXT DEFAULT '',
        waiting_info_prompt TEXT DEFAULT '',
        student_reply_note TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS complaint_assignments (
        id TEXT PRIMARY KEY,
        complaint_id TEXT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
        department_id TEXT NOT NULL REFERENCES departments(id) ON DELETE RESTRICT,
        assigned_by_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
        assignment_source TEXT NOT NULL DEFAULT 'agentic_routing',
        reason TEXT DEFAULT '',
        is_current INTEGER NOT NULL DEFAULT 1,
        assigned_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS complaint_status_history (
        id TEXT PRIMARY KEY,
        complaint_id TEXT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
        from_status TEXT DEFAULT '',
        to_status TEXT NOT NULL,
        changed_by_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
        changed_by_role TEXT NOT NULL,
        note TEXT DEFAULT '',
        source TEXT NOT NULL DEFAULT 'user',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS incident_complaint_links (
        id TEXT PRIMARY KEY,
        incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
        complaint_id TEXT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
        similarity_score REAL NOT NULL,
        link_status TEXT NOT NULL DEFAULT 'confirmed' CHECK (link_status IN ('confirmed', 'pending_review', 'dismissed')),
        match_reason TEXT DEFAULT '',
        reviewed_by_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
        reviewed_at TEXT,
        created_at TEXT NOT NULL,
        UNIQUE(incident_id, complaint_id)
    );

    CREATE TABLE IF NOT EXISTS ai_analysis_results (
        id TEXT PRIMARY KEY,
        complaint_id TEXT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
        mode TEXT NOT NULL,
        provider TEXT NOT NULL,
        detected_language TEXT NOT NULL DEFAULT 'en',
        predicted_category TEXT NOT NULL,
        predicted_subcategory TEXT DEFAULT '',
        predicted_priority TEXT NOT NULL,
        final_priority TEXT NOT NULL,
        predicted_department_slug TEXT NOT NULL,
        extracted_location TEXT DEFAULT '{}',
        confidence REAL NOT NULL DEFAULT 0.0,
        safety_rule_triggered INTEGER NOT NULL DEFAULT 0,
        safety_rule_details TEXT DEFAULT '',
        reasoning_summary TEXT DEFAULT '',
        disclaimer TEXT DEFAULT '',
        raw_payload TEXT DEFAULT '{}',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS agent_workflow_runs (
        id TEXT PRIMARY KEY,
        complaint_id TEXT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
        current_step TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'completed',
        steps_json TEXT NOT NULL,
        total_latency_ms INTEGER NOT NULL DEFAULT 0,
        mode TEXT NOT NULL DEFAULT 'demo_local',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS outpass_requests (
        id TEXT PRIMARY KEY,
        request_code TEXT UNIQUE NOT NULL,
        student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        request_type TEXT NOT NULL,
        destination TEXT NOT NULL,
        reason TEXT NOT NULL,
        departure_time TEXT NOT NULL,
        expected_return_time TEXT NOT NULL,
        emergency_contact TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Approved', 'Rejected', 'Cancelled')),
        reviewed_by_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
        reviewer_remarks TEXT DEFAULT '',
        reviewed_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS emergency_incidents (
        id TEXT PRIMARY KEY,
        incident_code TEXT UNIQUE NOT NULL,
        student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        emergency_type TEXT NOT NULL,
        description TEXT DEFAULT '',
        hostel_block TEXT DEFAULT '',
        floor_number TEXT DEFAULT '',
        room_number TEXT DEFAULT '',
        location_details TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'Active' CHECK (status IN ('Active', 'Acknowledged', 'Responding', 'Resolved', 'Cancelled')),
        acknowledged_by_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
        acknowledged_at TEXT,
        responder_notes TEXT DEFAULT '',
        resolved_by_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
        resolved_at TEXT,
        cancelled_at TEXT,
        cancellation_reason TEXT DEFAULT '',
        human_review_note TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS notifications (
        id TEXT PRIMARY KEY,
        recipient_user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        notification_type TEXT NOT NULL DEFAULT 'info',
        severity TEXT NOT NULL DEFAULT 'info' CHECK (severity IN ('info', 'warning', 'critical', 'success')),
        entity_type TEXT DEFAULT '',
        entity_id TEXT DEFAULT '',
        is_read INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS attachments (
        id TEXT PRIMARY KEY,
        complaint_id TEXT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
        uploaded_by_user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        attachment_kind TEXT NOT NULL DEFAULT 'complaint' CHECK (attachment_kind IN ('complaint', 'resolution')),
        original_filename TEXT NOT NULL,
        stored_filename TEXT NOT NULL,
        mime_type TEXT NOT NULL,
        size_bytes INTEGER NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
        id TEXT PRIMARY KEY,
        actor_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
        actor_role TEXT NOT NULL DEFAULT 'system',
        action TEXT NOT NULL,
        entity_type TEXT NOT NULL,
        entity_id TEXT DEFAULT '',
        details_json TEXT DEFAULT '{}',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS hostel_settings (
        key TEXT PRIMARY KEY,
        value_json TEXT NOT NULL,
        updated_by TEXT REFERENCES users(id) ON DELETE SET NULL,
        updated_at TEXT NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_complaints_student ON complaints(student_id);
    CREATE INDEX IF NOT EXISTS idx_complaints_dept ON complaints(assigned_department_id);
    CREATE INDEX IF NOT EXISTS idx_complaints_status ON complaints(status);
    CREATE INDEX IF NOT EXISTS idx_complaints_confidential ON complaints(is_confidential);
    CREATE INDEX IF NOT EXISTS idx_complaints_created ON complaints(created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(recipient_user_id, is_read, created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_history_complaint ON complaint_status_history(complaint_id, created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_emergency_status ON emergency_incidents(status, created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_outpass_student ON outpass_requests(student_id, created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_incident_links_comp ON incident_complaint_links(complaint_id);
    CREATE INDEX IF NOT EXISTS idx_sessions_token ON sessions(token_hash);
    """

    with transaction() as conn:
        conn.executescript(schema_sql)


def write_audit_log(
    conn: sqlite3.Connection,
    actor_user_id: Optional[str],
    actor_role: str,
    action: str,
    entity_type: str,
    entity_id: str = "",
    details: Optional[Dict[str, Any]] = None,
) -> str:
    log_id = new_id("aud")
    conn.execute(
        """
        INSERT INTO audit_logs (id, actor_user_id, actor_role, action, entity_type, entity_id, details_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            log_id,
            actor_user_id,
            actor_role,
            action,
            entity_type,
            entity_id,
            json.dumps(details or {}, ensure_ascii=False),
            utcnow_iso(),
        ),
    )
    return log_id
