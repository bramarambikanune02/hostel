"""Stateful 9-Step Agentic AI Workflow Orchestrator.

Explicit state graph:
  1. Intake        [deterministic]  Capture complaint, student context, and metadata
  2. Understand    [ai]             Multilingual NLU & location extraction
  3. Classify      [ai+rule]        Category/subcategory/priority + deterministic safety lock
  4. Deduplicate   [ai]             Semantic similarity & incident cluster linking
  5. Route         [ai+rule]        Intelligent recommendation validated by backend policy
  6. Execute       [deterministic]  Controlled backend tools create assignment & notifications
  7. Monitor       [deterministic]  Attach SLA policy timers for background scheduler
  8. Escalate      [deterministic]  Immediate Warden escalation check for safety/critical alerts
  9. Report        [deterministic]  Record audit log, analysis result, and refresh insight state

The LLM NEVER directly modifies the database; all mutations happen via validated backend tool functions.
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from ai_engine import analyze_complaint, find_similar_complaints
from config import COMPLAINT_CATEGORIES
from db import new_id, utcnow_iso, write_audit_log
from notifications import get_department_admin_user_ids, get_warden_user_ids, notify_users


@dataclass
class WorkflowState:
    complaint_id: str
    ticket_code: str
    student_id: str
    user_id: str
    title: str
    description: str
    hint_category: str = ""
    hint_subcategory: str = ""
    student_block: str = ""
    student_floor: str = ""
    student_room: str = ""
    explicit_confidential: bool = False
    location_note: str = ""
    analysis: Dict[str, Any] = field(default_factory=dict)
    similar_matches: List[Dict[str, Any]] = field(default_factory=list)
    linked_incident_id: Optional[str] = None
    linked_incident_code: Optional[str] = None
    link_status: str = ""
    validated_department_id: str = ""
    validated_department_slug: str = ""
    validated_department_name: str = ""
    sla_response_due_at: str = ""
    sla_resolution_due_at: str = ""
    notifications_sent: int = 0
    escalated_immediately: bool = False
    steps: List[Dict[str, Any]] = field(default_factory=list)


# --- Controlled Backend Tools (explicit allowlist) ---

def tool_validate_routing(
    conn: sqlite3.Connection,
    recommended_slug: str,
    category: str,
    is_confidential: bool,
) -> Dict[str, str]:
    """Deterministic policy validator: confidential -> always Warden Office."""
    final_slug = recommended_slug
    if is_confidential or category == "personal_roommate":
        final_slug = "warden_office"
    elif category == "outpass_gatepass":
        final_slug = "warden_office"

    row = conn.execute(
        "SELECT id, slug, name FROM departments WHERE slug = ?",
        (final_slug,),
    ).fetchone()
    if not row:
        fallback_slug = COMPLAINT_CATEGORIES.get(category, {}).get("default_department", "maintenance")
        row = conn.execute(
            "SELECT id, slug, name FROM departments WHERE slug = ?",
            (fallback_slug,),
        ).fetchone()
    return {"id": row["id"], "slug": row["slug"], "name": row["name"]}


def tool_link_incident(
    conn: sqlite3.Connection,
    state: WorkflowState,
    best_match: Dict[str, Any],
) -> Dict[str, str]:
    """Link related complaints to a shared incident WITHOUT deleting any student complaint."""
    now = utcnow_iso()
    incident_id = best_match.get("incident_id")
    link_status = "confirmed" if best_match["match_tier"] == "probable" else "pending_review"

    if incident_id:
        inc_row = conn.execute("SELECT id, incident_code, complaint_count FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        incident_code = inc_row["incident_code"] if inc_row else ""
        if link_status == "confirmed" and inc_row:
            conn.execute(
                "UPDATE incidents SET complaint_count = complaint_count + 1, updated_at = ? WHERE id = ?",
                (now, incident_id),
            )
    else:
        incident_id = new_id("inc")
        incident_code = f"INC-{int(time.time()) % 100000:05d}-{incident_id[-3:].upper()}"
        loc = state.analysis["location"]
        conn.execute(
            """
            INSERT INTO incidents (
                id, incident_code, title, category, subcategory, hostel_block, floor_number, room_number,
                department_id, priority, status, summary, complaint_count, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Open', ?, ?, ?, ?)
            """,
            (
                incident_id,
                incident_code,
                f"{state.analysis['category_label']} — {state.analysis['subcategory'] or state.title[:48]}",
                state.analysis["final_category"],
                state.analysis["subcategory"],
                loc.get("hostel_block", ""),
                loc.get("floor_number", ""),
                loc.get("room_number", ""),
                state.validated_department_id or None,
                state.analysis["final_priority"],
                f"Auto-clustered related complaints ({best_match['ticket_code']} and {state.ticket_code}).",
                2 if link_status == "confirmed" else 1,
                now,
                now,
            ),
        )
        # Also link the original matched complaint if not yet linked
        conn.execute(
            """
            INSERT OR IGNORE INTO incident_complaint_links (
                id, incident_id, complaint_id, similarity_score, link_status, match_reason, created_at
            )
            VALUES (?, ?, ?, 1.0, 'confirmed', 'Seed complaint for shared incident cluster', ?)
            """,
            (new_id("icl"), incident_id, best_match["complaint_id"], now),
        )

    conn.execute(
        """
        INSERT OR REPLACE INTO incident_complaint_links (
            id, incident_id, complaint_id, similarity_score, link_status, match_reason, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            new_id("icl"),
            incident_id,
            state.complaint_id,
            best_match["similarity_score"],
            link_status,
            best_match["match_reason"],
            now,
        ),
    )
    return {"incident_id": incident_id, "incident_code": incident_code, "link_status": link_status}


def tool_schedule_sla(conn: sqlite3.Connection, priority: str) -> Dict[str, str]:
    policy = conn.execute(
        "SELECT response_hours, resolution_hours FROM sla_policies WHERE priority = ?",
        (priority,),
    ).fetchone()
    resp_h = float(policy["response_hours"]) if policy else 4.0
    res_h = float(policy["resolution_hours"]) if policy else 24.0
    now_dt = datetime.now(timezone.utc)
    return {
        "response_due_at": (now_dt + timedelta(hours=resp_h)).replace(microsecond=0).isoformat(),
        "resolution_due_at": (now_dt + timedelta(hours=res_h)).replace(microsecond=0).isoformat(),
        "response_hours": str(resp_h),
        "resolution_hours": str(res_h),
    }


def tool_create_assignment_and_notify(conn: sqlite3.Connection, state: WorkflowState) -> int:
    now = utcnow_iso()
    conn.execute(
        """
        INSERT INTO complaint_assignments (
            id, complaint_id, department_id, assigned_by_user_id, assignment_source, reason, is_current, assigned_at
        )
        VALUES (?, ?, ?, NULL, 'agentic_routing', ?, 1, ?)
        """,
        (
            new_id("asg"),
            state.complaint_id,
            state.validated_department_id,
            state.analysis["reasoning_summary"][:280],
            now,
        ),
    )

    sent = 0
    is_conf = state.analysis["is_confidential"]
    prio = state.analysis["final_priority"]
    warden_ids = get_warden_user_ids(conn)

    # 1. Notify student
    sent += len(
        notify_users(
            conn,
            [state.user_id],
            title=f"Complaint {state.ticket_code} Assigned",
            message=(
                f"Your {state.analysis['category_label']} complaint ({prio} priority) has been routed to "
                f"{state.validated_department_name}."
                + (" It is marked strictly confidential." if is_conf else "")
            ),
            notification_type="complaint_assigned",
            severity="warning" if prio in {"High", "Critical"} else "info",
            entity_type="complaint",
            entity_id=state.complaint_id,
        )
    )

    # 2. Notify Department Admins (ONLY if NOT confidential!)
    if not is_conf and state.validated_department_slug != "warden_office":
        dept_admin_ids = get_department_admin_user_ids(conn, state.validated_department_id)
        sent += len(
            notify_users(
                conn,
                dept_admin_ids,
                title=f"New {prio} Complaint: {state.ticket_code}",
                message=f"{state.title[:90]} — {state.analysis['location'].get('hostel_block', '')} Room {state.analysis['location'].get('room_number', '')}".strip(),
                notification_type="new_assignment",
                severity="critical" if prio == "Critical" else ("warning" if prio == "High" else "info"),
                entity_type="complaint",
                entity_id=state.complaint_id,
            )
        )

    # 3. Notify Warden immediately for confidential, safety overrides, or critical issues
    if is_conf or state.analysis["warden_alerted"] or prio == "Critical":
        alert_title = (
            f"Confidential Complaint: {state.ticket_code}"
            if is_conf
            else f"Critical Safety Alert: {state.ticket_code}"
        )
        alert_msg = (
            "A confidential personal complaint requires human review in the Warden Vault."
            if is_conf
            else f"{state.analysis['safety_override_reason'] or state.title[:100]} (Routed to {state.validated_department_name})."
        )
        sent += len(
            notify_users(
                conn,
                warden_ids,
                title=alert_title,
                message=alert_msg,
                notification_type="warden_alert",
                severity="critical",
                entity_type="complaint",
                entity_id=state.complaint_id,
            )
        )

    return sent


def _record_step(
    state: WorkflowState,
    index: int,
    name: str,
    kind: str,
    status: str,
    summary: str,
    t_start: float,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    latency_ms = max(1, int((time.perf_counter() - t_start) * 1000))
    state.steps.append(
        {
            "step": index,
            "name": name,
            "kind": kind,  # "ai" | "hybrid" | "deterministic"
            "status": status,
            "summary": summary,
            "latency_ms": latency_ms,
            "details": details or {},
        }
    )


def run_complaint_workflow(conn: sqlite3.Connection, state: WorkflowState) -> Dict[str, Any]:
    """Execute the full 9-step stateful workflow inside an active DB transaction."""
    workflow_start = time.perf_counter()
    now = utcnow_iso()

    # Step 1: Intake (deterministic)
    t = time.perf_counter()
    _record_step(
        state, 1, "Intake", "deterministic", "completed",
        f"Captured complaint {state.ticket_code} ({len(state.description)} chars) from student profile.",
        t, {"ticket_code": state.ticket_code, "explicit_confidential": state.explicit_confidential},
    )

    # Step 2: Understand (AI / Multilingual NLU)
    t = time.perf_counter()
    state.analysis = analyze_complaint(
        description=state.description,
        title=state.title,
        hint_category=state.hint_category,
        hint_subcategory=state.hint_subcategory,
        student_block=state.student_block,
        student_floor=state.student_floor,
        student_room=state.student_room,
        explicit_confidential=state.explicit_confidential,
    )
    loc = state.analysis["location"]
    _record_step(
        state, 2, "Understand", "ai", "completed",
        f"Detected language '{state.analysis['detected_language'].upper()}' via {state.analysis['provider']}. "
        f"Location: {loc.get('hostel_block') or 'N/A'}, Floor {loc.get('floor_number') or 'N/A'}, Room {loc.get('room_number') or 'N/A'}.",
        t, {"language": state.analysis["detected_language"], "location": loc, "mode": state.analysis["mode"]},
    )

    # Step 3: Classify (AI + Deterministic Safety Rules)
    t = time.perf_counter()
    safety_note = (
        f" Safety guardrail locked priority to {state.analysis['final_priority']}."
        if state.analysis["safety_override_triggered"]
        else ""
    )
    _record_step(
        state, 3, "Classify", "hybrid", "completed",
        f"Classified as {state.analysis['category_label']} / {state.analysis['subcategory']} "
        f"at {state.analysis['final_priority']} priority ({int(state.analysis['confidence'] * 100)}% confidence).{safety_note}",
        t,
        {
            "category": state.analysis["final_category"],
            "subcategory": state.analysis["subcategory"],
            "predicted_priority": state.analysis["predicted_priority"],
            "final_priority": state.analysis["final_priority"],
            "safety_override_triggered": state.analysis["safety_override_triggered"],
            "confidential": state.analysis["is_confidential"],
        },
    )

    # Step 4: Deduplicate (Semantic Vector Similarity)
    t = time.perf_counter()
    if state.analysis["is_confidential"]:
        dedup_summary = "Skipped cross-complaint similarity matching to preserve strict privacy for confidential complaint."
    else:
        state.similar_matches = find_similar_complaints(
            conn,
            description=state.description,
            title=state.title,
            category=state.analysis["final_category"],
            hostel_block=loc.get("hostel_block", ""),
            floor_number=loc.get("floor_number", ""),
            room_number=loc.get("room_number", ""),
            is_confidential=False,
            exclude_complaint_id=state.complaint_id,
        )
        if state.similar_matches:
            best = state.similar_matches[0]
            dedup_summary = (
                f"Detected {len(state.similar_matches)} related complaint(s). Top match: {best['ticket_code']} "
                f"({int(best['similarity_score'] * 100)}% similarity, {best['match_tier']}). Original complaint preserved."
            )
        else:
            dedup_summary = "No semantically similar open complaints found in the last 14 days."
    _record_step(
        state, 4, "Deduplicate", "ai", "completed", dedup_summary, t,
        {"match_count": len(state.similar_matches), "top_match": state.similar_matches[0] if state.similar_matches else None},
    )

    # Step 5: Route (AI recommendation + Deterministic policy validation)
    t = time.perf_counter()
    dept = tool_validate_routing(
        conn,
        recommended_slug=state.analysis["predicted_department_slug"],
        category=state.analysis["final_category"],
        is_confidential=state.analysis["is_confidential"],
    )
    state.validated_department_id = dept["id"]
    state.validated_department_slug = dept["slug"]
    state.validated_department_name = dept["name"]
    _record_step(
        state, 5, "Route", "hybrid", "completed",
        f"Validated policy routing to {dept['name']}."
        + (" Confidential isolation enforced." if state.analysis["is_confidential"] else ""),
        t, {"department_slug": dept["slug"], "department_name": dept["name"]},
    )

    # Link shared incident after validated department is known
    if state.similar_matches and not state.analysis["is_confidential"]:
        link_res = tool_link_incident(conn, state, state.similar_matches[0])
        state.linked_incident_id = link_res["incident_id"]
        state.linked_incident_code = link_res["incident_code"]
        state.link_status = link_res["link_status"]

    # Step 6: Execute (Controlled Backend Tools)
    t = time.perf_counter()
    sla_info = tool_schedule_sla(conn, state.analysis["final_priority"])
    state.sla_response_due_at = sla_info["response_due_at"]
    state.sla_resolution_due_at = sla_info["resolution_due_at"]

    # Update complaint record with validated workflow outcomes
    initial_status = "Assigned"
    conn.execute(
        """
        UPDATE complaints
        SET category = ?,
            subcategory = ?,
            original_language = ?,
            priority = ?,
            severity_score = ?,
            status = ?,
            hostel_block = ?,
            floor_number = ?,
            room_number = ?,
            assigned_department_id = ?,
            is_confidential = ?,
            safety_override_triggered = ?,
            safety_override_reason = ?,
            warden_alerted = ?,
            requires_human_review = ?,
            sla_response_due_at = ?,
            sla_resolution_due_at = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            state.analysis["final_category"],
            state.analysis["subcategory"],
            state.analysis["detected_language"],
            state.analysis["final_priority"],
            state.analysis["severity_score"],
            initial_status,
            loc.get("hostel_block", ""),
            loc.get("floor_number", ""),
            loc.get("room_number", ""),
            state.validated_department_id,
            1 if state.analysis["is_confidential"] else 0,
            1 if state.analysis["safety_override_triggered"] else 0,
            state.analysis["safety_override_reason"],
            1 if state.analysis["warden_alerted"] else 0,
            1 if state.analysis["requires_human_review"] else 0,
            state.sla_response_due_at,
            state.sla_resolution_due_at,
            now,
            state.complaint_id,
        ),
    )

    state.notifications_sent = tool_create_assignment_and_notify(conn, state)

    # Status history entries
    conn.execute(
        """
        INSERT INTO complaint_status_history (
            id, complaint_id, from_status, to_status, changed_by_user_id, changed_by_role, note, source, created_at
        )
        VALUES (?, ?, 'Submitted', 'AI Analysing', NULL, 'system', 'Agentic intake & classification started.', 'agent_workflow', ?)
        """,
        (new_id("csh"), state.complaint_id, now),
    )
    conn.execute(
        """
        INSERT INTO complaint_status_history (
            id, complaint_id, from_status, to_status, changed_by_user_id, changed_by_role, note, source, created_at
        )
        VALUES (?, ?, 'AI Analysing', 'Assigned', NULL, 'system', ?, 'agent_workflow', ?)
        """,
        (
            new_id("csh"),
            state.complaint_id,
            f"Assigned to {dept['name']} via validated agentic routing."
            + (f" Linked to {state.linked_incident_code} ({state.link_status})." if state.linked_incident_code else ""),
            now,
        ),
    )
    _record_step(
        state, 6, "Execute", "deterministic", "completed",
        f"Created assignment record for {dept['name']} and dispatched {state.notifications_sent} in-app notification(s).",
        t, {"notifications_sent": state.notifications_sent, "linked_incident_code": state.linked_incident_code},
    )

    # Step 7: Monitor (SLA Timer Registration)
    t = time.perf_counter()
    _record_step(
        state, 7, "Monitor", "deterministic", "completed",
        f"Registered SLA timers (response: {sla_info['response_hours']}h, resolution: {sla_info['resolution_hours']}h) for background scheduler.",
        t, sla_info,
    )

    # Step 8: Escalate (Immediate Safety Check)
    t = time.perf_counter()
    if state.analysis["warden_alerted"] or state.analysis["final_priority"] == "Critical":
        state.escalated_immediately = True
        esc_summary = "Immediate human Warden alert triggered due to safety/confidential/critical rule."
    else:
        esc_summary = "No immediate escalation needed; background SLA monitor will auto-escalate if overdue."
    _record_step(
        state, 8, "Escalate", "deterministic", "completed", esc_summary, t,
        {"warden_alerted": state.escalated_immediately},
    )

    # Step 9: Report (Persist AI analysis + workflow trace + audit log)
    t = time.perf_counter()
    conn.execute(
        """
        INSERT INTO ai_analysis_results (
            id, complaint_id, mode, provider, detected_language, predicted_category,
            predicted_subcategory, predicted_priority, final_priority, predicted_department_slug,
            extracted_location, confidence, safety_rule_triggered, safety_rule_details,
            reasoning_summary, disclaimer, raw_payload, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            new_id("aia"),
            state.complaint_id,
            state.analysis["mode"],
            state.analysis["provider"],
            state.analysis["detected_language"],
            state.analysis["predicted_category"],
            state.analysis["subcategory"],
            state.analysis["predicted_priority"],
            state.analysis["final_priority"],
            state.analysis["predicted_department_slug"],
            json.dumps(loc, ensure_ascii=False),
            state.analysis["confidence"],
            1 if state.analysis["safety_override_triggered"] else 0,
            state.analysis["safety_override_reason"],
            state.analysis["reasoning_summary"],
            state.analysis["disclaimer"],
            json.dumps(state.analysis, ensure_ascii=False),
            now,
        ),
    )
    write_audit_log(
        conn,
        actor_user_id=state.user_id,
        actor_role="agent_workflow",
        action="complaint_agentic_triage",
        entity_type="complaint",
        entity_id=state.complaint_id,
        details={
            "ticket_code": state.ticket_code,
            "mode": state.analysis["mode"],
            "department": state.validated_department_slug,
            "priority": state.analysis["final_priority"],
            "confidential": state.analysis["is_confidential"],
            "safety_override": state.analysis["safety_override_triggered"],
            "linked_incident": state.linked_incident_code,
        },
    )
    _record_step(
        state, 9, "Report", "deterministic", "completed",
        "Persisted AI analysis metadata, audit log entry, and updated hostel analytics state.",
        t, {"audit_logged": True},
    )

    total_latency_ms = max(1, int((time.perf_counter() - workflow_start) * 1000))
    run_id = new_id("wfr")
    conn.execute(
        """
        INSERT INTO agent_workflow_runs (
            id, complaint_id, current_step, status, steps_json, total_latency_ms, mode, created_at, updated_at
        )
        VALUES (?, ?, 'Report', 'completed', ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            state.complaint_id,
            json.dumps(state.steps, ensure_ascii=False),
            total_latency_ms,
            state.analysis["mode"],
            now,
            now,
        ),
    )

    return {
        "workflow_run_id": run_id,
        "total_latency_ms": total_latency_ms,
        "steps": state.steps,
        "analysis": state.analysis,
        "department": dept,
        "linked_incident_id": state.linked_incident_id,
        "linked_incident_code": state.linked_incident_code,
        "link_status": state.link_status,
        "similar_matches": state.similar_matches,
        "sla_response_due_at": state.sla_response_due_at,
        "sla_resolution_due_at": state.sla_resolution_due_at,
    }
