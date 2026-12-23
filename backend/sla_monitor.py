"""Deterministic background SLA monitoring & auto-escalation scheduler.

Does NOT rely on any LLM running in the background. Uses database timestamps
and configured sla_policies to warn before deadlines and escalate overdue issues.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List

from config import SLA_CHECK_INTERVAL_SECONDS
from db import new_id, transaction, utcnow_iso, write_audit_log
from notifications import get_department_admin_user_ids, get_warden_user_ids, notify_users


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def run_sla_check_once() -> Dict[str, Any]:
    """Scan all open complaints and enforce warning/overdue/escalation policies."""
    now_dt = datetime.now(timezone.utc)
    now_iso = utcnow_iso()
    warned = 0
    marked_overdue = 0
    escalated = 0
    checked = 0

    with transaction() as conn:
        policies = {
            r["priority"]: dict(r)
            for r in conn.execute("SELECT * FROM sla_policies").fetchall()
        }
        warden_ids = get_warden_user_ids(conn)

        rows = conn.execute(
            """
            SELECT c.*, d.name AS dept_name
            FROM complaints c
            LEFT JOIN departments d ON d.id = c.assigned_department_id
            WHERE c.status NOT IN ('Resolved', 'Closed')
              AND c.sla_resolution_due_at IS NOT NULL
            """
        ).fetchall()

        checked = len(rows)
        for r in rows:
            due_dt = _parse_iso(r["sla_resolution_due_at"])
            created_dt = _parse_iso(r["created_at"])
            if not due_dt or not created_dt:
                continue

            policy = policies.get(r["priority"], {"warning_ratio": 0.75, "auto_escalate_enabled": 1})
            total_span = max(60.0, (due_dt - created_dt).total_seconds())
            elapsed = (now_dt - created_dt).total_seconds()
            warning_ratio = float(policy.get("warning_ratio", 0.75))

            # 1. Approaching deadline warning
            if (
                now_dt < due_dt
                and elapsed >= total_span * warning_ratio
                and not r["sla_warned_at"]
            ):
                conn.execute(
                    "UPDATE complaints SET sla_warned_at = ?, updated_at = ? WHERE id = ?",
                    (now_iso, now_iso, r["id"]),
                )
                recipients: List[str] = []
                if not r["is_confidential"] and r["assigned_department_id"]:
                    recipients.extend(get_department_admin_user_ids(conn, r["assigned_department_id"]))
                else:
                    recipients.extend(warden_ids)
                notify_users(
                    conn,
                    recipients,
                    title=f"SLA Deadline Approaching: {r['ticket_code']}",
                    message=f"{r['title'][:90]} is at {int(min(99, (elapsed / total_span) * 100))}% of its resolution deadline.",
                    notification_type="sla_warning",
                    severity="warning",
                    entity_type="complaint",
                    entity_id=r["id"],
                )
                warned += 1

            # 2. Overdue detection & automatic escalation
            if now_dt >= due_dt:
                was_overdue = bool(r["is_overdue"])
                if not was_overdue:
                    conn.execute(
                        "UPDATE complaints SET is_overdue = 1, updated_at = ? WHERE id = ?",
                        (now_iso, r["id"]),
                    )
                    marked_overdue += 1

                if policy.get("auto_escalate_enabled", 1) and r["status"] != "Escalated":
                    reason = f"Automatically escalated: exceeded {r['priority']} SLA resolution deadline ({r['sla_resolution_due_at']})."
                    conn.execute(
                        """
                        UPDATE complaints
                        SET status = 'Escalated',
                            is_overdue = 1,
                            escalated_at = ?,
                            escalation_reason = ?,
                            warden_alerted = 1,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (now_iso, reason, now_iso, r["id"]),
                    )
                    conn.execute(
                        """
                        INSERT INTO complaint_status_history (
                            id, complaint_id, from_status, to_status, changed_by_user_id, changed_by_role, note, source, created_at
                        )
                        VALUES (?, ?, ?, 'Escalated', NULL, 'system', ?, 'sla_monitor', ?)
                        """,
                        (new_id("csh"), r["id"], r["status"], reason, now_iso),
                    )
                    write_audit_log(
                        conn,
                        actor_user_id=None,
                        actor_role="sla_monitor",
                        action="sla_auto_escalated",
                        entity_type="complaint",
                        entity_id=r["id"],
                        details={"ticket_code": r["ticket_code"], "priority": r["priority"], "from_status": r["status"]},
                    )
                    notify_users(
                        conn,
                        warden_ids,
                        title=f"SLA Breach Escalated: {r['ticket_code']}",
                        message=f"{r['title'][:90]} ({r['dept_name'] or 'Unassigned'}) missed its {r['priority']} SLA deadline.",
                        notification_type="sla_escalated",
                        severity="critical",
                        entity_type="complaint",
                        entity_id=r["id"],
                    )
                    if not r["is_confidential"] and r["assigned_department_id"]:
                        notify_users(
                            conn,
                            get_department_admin_user_ids(conn, r["assigned_department_id"]),
                            title=f"Overdue & Escalated: {r['ticket_code']}",
                            message="This complaint has breached its SLA and was escalated to the Warden.",
                            notification_type="sla_escalated",
                            severity="critical",
                            entity_type="complaint",
                            entity_id=r["id"],
                        )
                    notify_users(
                        conn,
                        [r["user_id"]],
                        title=f"Update: {r['ticket_code']} Escalated to Warden",
                        message="Because resolution exceeded the target timeline, our system escalated your complaint to the Warden for priority attention.",
                        notification_type="sla_escalated",
                        severity="warning",
                        entity_type="complaint",
                        entity_id=r["id"],
                    )
                    escalated += 1

    return {
        "checked_at": now_iso,
        "checked": checked,
        "warned": warned,
        "marked_overdue": marked_overdue,
        "escalated": escalated,
    }


async def sla_background_loop(stop_event: asyncio.Event) -> None:
    """Periodic asyncio loop running inside FastAPI/Starlette lifespan."""
    while not stop_event.is_set():
        try:
            run_sla_check_once()
        except Exception:
            # Never crash the API server on a transient check error
            pass
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=SLA_CHECK_INTERVAL_SECONDS)
        except asyncio.TimeoutError:
            continue
