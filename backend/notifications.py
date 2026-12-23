"""In-app notification service + honest optional external channel interfaces."""

from __future__ import annotations

import sqlite3
from typing import Any, Dict, Iterable, List, Optional

from config import get_notification_channel_status
from db import new_id, utcnow_iso


def create_notification(
    conn: sqlite3.Connection,
    recipient_user_id: str,
    title: str,
    message: str,
    notification_type: str = "complaint",
    severity: str = "info",
    entity_type: str = "",
    entity_id: str = "",
) -> str:
    nid = new_id("ntf")
    conn.execute(
        """
        INSERT INTO notifications (
            id, recipient_user_id, title, message, notification_type, severity, entity_type, entity_id, is_read, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (
            nid,
            recipient_user_id,
            title[:160],
            message[:600],
            notification_type,
            severity if severity in {"info", "warning", "critical", "success"} else "info",
            entity_type,
            entity_id,
            utcnow_iso(),
        ),
    )
    return nid


def get_warden_user_ids(conn: sqlite3.Connection) -> List[str]:
    rows = conn.execute("SELECT id FROM users WHERE role = 'warden' AND is_active = 1").fetchall()
    return [r["id"] for r in rows]


def get_department_admin_user_ids(conn: sqlite3.Connection, department_id: str) -> List[str]:
    rows = conn.execute(
        "SELECT id FROM users WHERE role = 'department_admin' AND department_id = ? AND is_active = 1",
        (department_id,),
    ).fetchall()
    return [r["id"] for r in rows]


def notify_users(
    conn: sqlite3.Connection,
    user_ids: Iterable[str],
    title: str,
    message: str,
    notification_type: str = "complaint",
    severity: str = "info",
    entity_type: str = "",
    entity_id: str = "",
) -> List[str]:
    created: List[str] = []
    seen = set()
    for uid in user_ids:
        if not uid or uid in seen:
            continue
        seen.add(uid)
        created.append(
            create_notification(
                conn,
                recipient_user_id=uid,
                title=title,
                message=message,
                notification_type=notification_type,
                severity=severity,
                entity_type=entity_type,
                entity_id=entity_id,
            )
        )
    return created


def dispatch_external_channels_status() -> Dict[str, Any]:
    """Return honest status of optional external delivery channels. Never fakes delivery."""
    statuses = get_notification_channel_status()
    return {
        "in_app": statuses["in_app"],
        "email": statuses["email"],
        "sms": statuses["sms"],
        "whatsapp": statuses["whatsapp"],
        "external_delivery_note": (
            "Only in-app notifications are active. Email, SMS, and WhatsApp remain "
            "marked as Not Configured until real provider credentials are set via environment variables."
        ),
    }
