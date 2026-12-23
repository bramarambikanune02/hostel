"""Agentic AI Hostel Complaint Management System — REST API Server (Starlette / Uvicorn)."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import mimetypes
import re
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from agent_workflow import WorkflowState, run_complaint_workflow
from ai_engine import analyze_complaint, generate_hostel_insights
from config import (
    ALLOWED_STATUS_TRANSITIONS,
    COMPLAINT_CATEGORIES,
    COMPLAINT_STATUSES,
    COOKIE_NAME,
    COOKIE_SECURE,
    CORS_ORIGINS,
    DEFAULT_EMERGENCY_CONTACTS,
    EMERGENCY_CATEGORIES,
    IS_VERCEL,
    OUTPASS_TYPES,
    PRIORITIES,
    ROLE_DEPT_ADMIN,
    ROLE_STUDENT,
    ROLE_WARDEN,
    SEED_DEMO_DATA,
    UPLOAD_DIR,
    get_ai_provider_status,
)
from db import get_connection, init_db, new_id, row_to_dict, rows_to_dicts, transaction, utcnow_iso, write_audit_log
from notifications import (
    dispatch_external_channels_status,
    get_department_admin_user_ids,
    get_warden_user_ids,
    notify_users,
)
from security import (
    assert_can_view_complaint,
    create_session,
    extract_token,
    get_current_user,
    hash_password,
    require_roles,
    revoke_session,
    sanitize_csv_cell,
    save_validated_upload,
    verify_password,
)
from seed import seed_if_empty
from sla_monitor import run_sla_check_once, sla_background_loop

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"


def _error_json(exc: Exception, status_code: int = 500) -> JSONResponse:
    if isinstance(exc, HTTPException):
        return JSONResponse({"error": exc.detail}, status_code=exc.status_code)
    return JSONResponse({"error": str(exc) or "Internal server error."}, status_code=status_code)


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


async def read_json(request: Request) -> Dict[str, Any]:
    try:
        data = await request.json()
        if not isinstance(data, dict):
            raise HTTPException(status_code=400, detail="JSON body must be an object.")
        return data
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON request body.")


def _get_emergency_contacts(conn) -> List[Dict[str, str]]:
    row = conn.execute("SELECT value_json FROM hostel_settings WHERE key = 'emergency_contacts'").fetchone()
    if row:
        try:
            return json.loads(row["value_json"])
        except Exception:
            pass
    return DEFAULT_EMERGENCY_CONTACTS


def _generate_ticket_code(conn, prefix: str, table: str, col: str, start_num: int) -> str:
    cnt = conn.execute(f"SELECT COUNT(*) AS cnt FROM {table}").fetchone()["cnt"]
    num = start_num + cnt + 1
    code = f"{prefix}-{num}"
    while conn.execute(f"SELECT 1 FROM {table} WHERE {col} = ?", (code,)).fetchone():
        num += 1
        code = f"{prefix}-{num}"
    return code


def _enrich_complaint(conn, row: Dict[str, Any]) -> Dict[str, Any]:
    item = dict(row)
    item["is_confidential"] = bool(item.get("is_confidential"))
    item["safety_override_triggered"] = bool(item.get("safety_override_triggered"))
    item["warden_alerted"] = bool(item.get("warden_alerted"))
    item["requires_human_review"] = bool(item.get("requires_human_review"))
    item["is_overdue"] = bool(item.get("is_overdue"))
    item["category_label"] = COMPLAINT_CATEGORIES.get(item.get("category", ""), {}).get("label", item.get("category", ""))

    link = conn.execute(
        """
        SELECT icl.id AS link_id, icl.incident_id, icl.similarity_score, icl.link_status,
               icl.match_reason, i.incident_code, i.complaint_count
        FROM incident_complaint_links icl
        JOIN incidents i ON i.id = icl.incident_id
        WHERE icl.complaint_id = ? AND icl.link_status != 'dismissed'
        ORDER BY icl.created_at DESC
        LIMIT 1
        """,
        (item["id"],),
    ).fetchone()
    item["linked_incident"] = dict(link) if link else None
    att_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM attachments WHERE complaint_id = ?", (item["id"],)).fetchone()["cnt"]
    item["attachment_count"] = att_cnt
    return item


# ==============================================================================
# HEALTH & METADATA
# ==============================================================================

async def health_check(request: Request) -> JSONResponse:
    return JSONResponse(
        {
            "status": "ok",
            "service": "Agentic AI Hostel Complaint Management System",
            "ai": get_ai_provider_status(),
            "notifications": dispatch_external_channels_status(),
            "timestamp": utcnow_iso(),
        }
    )


async def get_meta(request: Request) -> JSONResponse:
    conn = get_connection()
    depts = rows_to_dicts(conn.execute("SELECT id, slug, name, short_name, description FROM departments ORDER BY name").fetchall())
    contacts = _get_emergency_contacts(conn)

    payload: Dict[str, Any] = {
        "categories": COMPLAINT_CATEGORIES,
        "departments": depts,
        "outpass_types": OUTPASS_TYPES,
        "emergency_categories": EMERGENCY_CATEGORIES,
        "emergency_contacts": contacts,
        "priorities": PRIORITIES,
        "statuses": COMPLAINT_STATUSES,
        "ai_status": get_ai_provider_status(),
        "notification_channels": dispatch_external_channels_status(),
        "demo_mode": SEED_DEMO_DATA,
    }
    if SEED_DEMO_DATA:
        payload["demo_accounts_notice"] = (
            "Development demo accounts only. Never use default passwords in production."
        )
        payload["demo_accounts"] = [
            {"role": "warden", "label": "Warden (Dr. Meenakshi Sundaram)", "email": "warden@hostelos.demo", "password_hint": "Warden@123"},
            {"role": "student", "label": "Student — Aarav Patel (Block B, 204)", "email": "aarav@hostelos.demo", "password_hint": "Student@123"},
            {"role": "student", "label": "Student — Ananya Rao (Block B, 206, Telugu)", "email": "ananya@hostelos.demo", "password_hint": "Student@123"},
            {"role": "student", "label": "Student — Kavya Nair (Block A, 105)", "email": "kavya@hostelos.demo", "password_hint": "Student@123"},
            {"role": "department_admin", "label": "Maintenance Head", "email": "maintenance@hostelos.demo", "password_hint": "Admin@123"},
            {"role": "department_admin", "label": "Electrical Supervisor", "email": "electrical@hostelos.demo", "password_hint": "Admin@123"},
            {"role": "department_admin", "label": "Mess Manager", "email": "mess@hostelos.demo", "password_hint": "Admin@123"},
            {"role": "department_admin", "label": "Housekeeping Head", "email": "housekeeping@hostelos.demo", "password_hint": "Admin@123"},
            {"role": "department_admin", "label": "IT/Network Admin", "email": "it@hostelos.demo", "password_hint": "Admin@123"},
            {"role": "department_admin", "label": "Security Head", "email": "security@hostelos.demo", "password_hint": "Admin@123"},
        ]
    return JSONResponse(payload)


# ==============================================================================
# AUTHENTICATION
# ==============================================================================

async def auth_login(request: Request) -> JSONResponse:
    body = await read_json(request)
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))
    expected_role = str(body.get("role", "")).strip().lower()

    if not email or not password:
        raise HTTPException(status_code=400, detail="Email and password are required.")

    conn = get_connection()
    row = conn.execute(
        """
        SELECT u.*, d.slug AS department_slug, d.name AS department_name, d.short_name AS department_short_name,
               st.id AS student_id, st.roll_number, st.hostel_block, st.floor_number, st.room_number, st.year_of_study
        FROM users u
        LEFT JOIN departments d ON d.id = u.department_id
        LEFT JOIN students st ON st.user_id = u.id
        WHERE LOWER(u.email) = ?
        """,
        (email,),
    ).fetchone()

    if not row or not verify_password(password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not row["is_active"]:
        raise HTTPException(status_code=403, detail="Account is disabled.")
    if expected_role and row["role"] != expected_role:
        raise HTTPException(
            status_code=403,
            detail=f"This account belongs to role '{row['role'].replace('_', ' ')}', not '{expected_role.replace('_', ' ')}'.",
        )

    raw_token, expires_at = create_session(row["id"], request.headers.get("user-agent", ""))
    with transaction() as tconn:
        write_audit_log(tconn, row["id"], row["role"], "user_login", "user", row["id"], {"email": email})

    user_data = dict(row)
    user_data.pop("password_hash", None)
    resp = JSONResponse({"token": raw_token, "expires_at": expires_at, "user": user_data})
    resp.set_cookie(
        COOKIE_NAME,
        raw_token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=60 * 60 * 24,
    )
    return resp


async def auth_register(request: Request) -> JSONResponse:
    """Self-registration is strictly limited to Student accounts."""
    body = await read_json(request)
    full_name = str(body.get("full_name", "")).strip()
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))
    roll_number = str(body.get("roll_number", "")).strip().upper()
    hostel_block = str(body.get("hostel_block", "Block A")).strip()
    floor_number = str(body.get("floor_number", "1")).strip()
    room_number = str(body.get("room_number", "")).strip().upper()
    phone = str(body.get("phone", "")).strip()
    preferred_language = str(body.get("preferred_language", "en")).strip()

    if not full_name or not email or not password or not roll_number or not room_number:
        raise HTTPException(status_code=400, detail="Name, email, password, roll number, and room number are required.")
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    if preferred_language not in {"en", "te", "hi"}:
        preferred_language = "en"

    now = utcnow_iso()
    with transaction() as conn:
        if conn.execute("SELECT 1 FROM users WHERE LOWER(email) = ?", (email,)).fetchone():
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        if conn.execute("SELECT 1 FROM students WHERE UPPER(roll_number) = ?", (roll_number,)).fetchone():
            raise HTTPException(status_code=409, detail="This roll number is already registered.")

        uid = new_id("usr")
        sid = new_id("stu")
        conn.execute(
            """
            INSERT INTO users (id, email, full_name, phone, role, department_id, password_hash, is_active, preferred_language, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'student', NULL, ?, 1, ?, ?, ?)
            """,
            (uid, email, full_name[:100], phone[:24], hash_password(password), preferred_language, now, now),
        )
        conn.execute(
            """
            INSERT INTO students (id, user_id, roll_number, hostel_block, floor_number, room_number, year_of_study, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (sid, uid, roll_number[:24], hostel_block[:24], floor_number[:8], room_number[:16], now),
        )
        write_audit_log(conn, uid, ROLE_STUDENT, "student_registered", "user", uid, {"email": email, "roll": roll_number})

    raw_token, expires_at = create_session(uid, request.headers.get("user-agent", ""))
    user_payload = {
        "id": uid,
        "email": email,
        "full_name": full_name,
        "phone": phone,
        "role": ROLE_STUDENT,
        "student_id": sid,
        "roll_number": roll_number,
        "hostel_block": hostel_block,
        "floor_number": floor_number,
        "room_number": room_number,
        "preferred_language": preferred_language,
    }
    resp = JSONResponse({"token": raw_token, "expires_at": expires_at, "user": user_payload}, status_code=201)
    resp.set_cookie(COOKIE_NAME, raw_token, httponly=True, samesite="lax", secure=COOKIE_SECURE, max_age=60 * 60 * 24)
    return resp


async def auth_logout(request: Request) -> JSONResponse:
    token = extract_token(request)
    if token:
        revoke_session(token)
    resp = JSONResponse({"message": "Logged out successfully."})
    resp.delete_cookie(COOKIE_NAME)
    return resp


async def auth_me(request: Request) -> JSONResponse:
    user = get_current_user(request)
    return JSONResponse({"user": user})


# ==============================================================================
# AI LIVE PREVIEW (Does not mutate DB)
# ==============================================================================

async def ai_preview(request: Request) -> JSONResponse:
    user = get_current_user(request)
    body = await read_json(request)
    description = str(body.get("description", "")).strip()
    title = str(body.get("title", "")).strip()
    if len(description) < 4:
        raise HTTPException(status_code=400, detail="Enter at least a short description to run AI preview.")

    analysis = analyze_complaint(
        description=description,
        title=title,
        hint_category=str(body.get("category", "")).strip(),
        hint_subcategory=str(body.get("subcategory", "")).strip(),
        student_block=user.get("hostel_block") or "",
        student_floor=user.get("floor_number") or "",
        student_room=user.get("room_number") or "",
        explicit_confidential=bool(body.get("is_confidential")),
    )
    conn = get_connection()
    dept_row = conn.execute(
        "SELECT id, slug, name, short_name FROM departments WHERE slug = ?",
        (analysis["predicted_department_slug"],),
    ).fetchone()
    analysis["department"] = dict(dept_row) if dept_row else None
    return JSONResponse({"preview": analysis})


# ==============================================================================
# COMPLAINTS
# ==============================================================================

async def list_complaints(request: Request) -> JSONResponse:
    user = get_current_user(request)
    conn = get_connection()

    params = request.query_params
    search = params.get("search", "").strip()
    status_filter = params.get("status", "").strip()
    priority_filter = params.get("priority", "").strip()
    category_filter = params.get("category", "").strip()
    dept_filter = params.get("department", "").strip()
    confidential_filter = params.get("confidential", "").strip()
    overdue_only = params.get("overdue", "").strip().lower() == "true"
    sort_by = params.get("sort", "newest").strip()
    page = max(1, int(params.get("page", "1") or "1"))
    page_size = min(100, max(5, int(params.get("page_size", "20") or "20")))

    where: List[str] = ["1 = 1"]
    args: List[Any] = []

    # STRICT RBAC SCOPING
    if user["role"] == ROLE_STUDENT:
        where.append("c.student_id = ?")
        args.append(user["student_id"])
    elif user["role"] == ROLE_DEPT_ADMIN:
        where.append("c.assigned_department_id = ?")
        args.append(user["department_id"])
        where.append("c.is_confidential = 0")
    elif user["role"] == ROLE_WARDEN:
        if confidential_filter == "true":
            where.append("c.is_confidential = 1")
        elif confidential_filter == "false":
            where.append("c.is_confidential = 0")
        if dept_filter:
            where.append("d.slug = ?")
            args.append(dept_filter)

    if status_filter:
        where.append("c.status = ?")
        args.append(status_filter)
    if priority_filter:
        where.append("c.priority = ?")
        args.append(priority_filter)
    if category_filter:
        where.append("c.category = ?")
        args.append(category_filter)
    if overdue_only:
        where.append("c.is_overdue = 1")
    if search:
        like = f"%{search}%"
        where.append(
            "(c.ticket_code LIKE ? OR c.title LIKE ? OR c.description LIKE ? OR c.room_number LIKE ? OR c.hostel_block LIKE ? OR u.full_name LIKE ?)"
        )
        args.extend([like, like, like, like, like, like])

    order_sql = {
        "newest": "c.created_at DESC",
        "oldest": "c.created_at ASC",
        "priority": "c.severity_score DESC, c.created_at DESC",
        "due_soon": "CASE WHEN c.sla_resolution_due_at IS NULL THEN 1 ELSE 0 END, c.sla_resolution_due_at ASC",
    }.get(sort_by, "c.created_at DESC")

    where_sql = " AND ".join(where)
    total = conn.execute(
        f"""
        SELECT COUNT(*) AS cnt
        FROM complaints c
        JOIN users u ON u.id = c.user_id
        LEFT JOIN departments d ON d.id = c.assigned_department_id
        WHERE {where_sql}
        """,
        args,
    ).fetchone()["cnt"]

    offset = (page - 1) * page_size
    rows = conn.execute(
        f"""
        SELECT c.*,
               u.full_name AS student_name,
               u.email AS student_email,
               st.roll_number,
               d.slug AS department_slug,
               d.name AS department_name,
               d.short_name AS department_short_name
        FROM complaints c
        JOIN users u ON u.id = c.user_id
        JOIN students st ON st.id = c.student_id
        LEFT JOIN departments d ON d.id = c.assigned_department_id
        WHERE {where_sql}
        ORDER BY {order_sql}
        LIMIT ? OFFSET ?
        """,
        args + [page_size, offset],
    ).fetchall()

    items = [_enrich_complaint(conn, dict(r)) for r in rows]
    return JSONResponse(
        {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, (total + page_size - 1) // page_size),
        }
    )


async def create_complaint(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_STUDENT)

    content_type = request.headers.get("content-type", "")
    uploaded_files: List[Any] = []
    if "multipart/form-data" in content_type:
        form = await request.form()
        title = str(form.get("title", "")).strip()
        description = str(form.get("description", "")).strip()
        hint_category = str(form.get("category", "")).strip()
        hint_subcategory = str(form.get("subcategory", "")).strip()
        location_note = str(form.get("location_note", "")).strip()
        explicit_confidential = str(form.get("is_confidential", "false")).lower() == "true"
        block_override = str(form.get("hostel_block", "")).strip()
        floor_override = str(form.get("floor_number", "")).strip()
        room_override = str(form.get("room_number", "")).strip()
        for key in form:
            if key == "files" or key == "file":
                vals = form.getlist(key)
                for v in vals:
                    if hasattr(v, "read") and getattr(v, "filename", ""):
                        uploaded_files.append(v)
    else:
        body = await read_json(request)
        title = str(body.get("title", "")).strip()
        description = str(body.get("description", "")).strip()
        hint_category = str(body.get("category", "")).strip()
        hint_subcategory = str(body.get("subcategory", "")).strip()
        location_note = str(body.get("location_note", "")).strip()
        explicit_confidential = bool(body.get("is_confidential", False))
        block_override = str(body.get("hostel_block", "")).strip()
        floor_override = str(body.get("floor_number", "")).strip()
        room_override = str(body.get("room_number", "")).strip()

    if len(description) < 6:
        raise HTTPException(status_code=400, detail="Please describe your complaint in at least 6 characters.")
    if not title:
        title = description[:72].rstrip() + ("..." if len(description) > 72 else "")

    now = utcnow_iso()
    cid = new_id("cmp")

    # Pre-read and validate uploads before opening DB transaction
    validated_uploads = []
    for f in uploaded_files[:4]:
        raw = await f.read()
        validated_uploads.append(save_validated_upload(f.filename, raw))

    with transaction() as conn:
        ticket_code = _generate_ticket_code(conn, "HST", "complaints", "ticket_code", 1000)
        blk = block_override or user.get("hostel_block") or ""
        flr = floor_override or user.get("floor_number") or ""
        rm = room_override or user.get("room_number") or ""

        conn.execute(
            """
            INSERT INTO complaints (
                id, ticket_code, student_id, user_id, title, description,
                category, subcategory, status, hostel_block, floor_number, room_number,
                location_note, is_confidential, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Submitted', ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cid,
                ticket_code,
                user["student_id"],
                user["id"],
                title[:160],
                description[:2500],
                hint_category if hint_category in COMPLAINT_CATEGORIES else "other",
                hint_subcategory[:120],
                blk[:32],
                flr[:12],
                rm[:24],
                location_note[:200],
                1 if explicit_confidential else 0,
                now,
                now,
            ),
        )

        # Save validated attachments
        for orig_name, stored_name, mime_type, size_bytes in validated_uploads:
            conn.execute(
                """
                INSERT INTO attachments (
                    id, complaint_id, uploaded_by_user_id, attachment_kind,
                    original_filename, stored_filename, mime_type, size_bytes, created_at
                )
                VALUES (?, ?, ?, 'complaint', ?, ?, ?, ?, ?)
                """,
                (new_id("att"), cid, user["id"], orig_name, stored_name, mime_type, size_bytes, now),
            )

        # Execute 9-step stateful Agentic Workflow
        state = WorkflowState(
            complaint_id=cid,
            ticket_code=ticket_code,
            student_id=user["student_id"],
            user_id=user["id"],
            title=title,
            description=description,
            hint_category=hint_category,
            hint_subcategory=hint_subcategory,
            student_block=blk,
            student_floor=flr,
            student_room=rm,
            explicit_confidential=explicit_confidential,
            location_note=location_note,
        )
        workflow_result = run_complaint_workflow(conn, state)

        row = conn.execute(
            """
            SELECT c.*, u.full_name AS student_name, st.roll_number,
                   d.slug AS department_slug, d.name AS department_name, d.short_name AS department_short_name
            FROM complaints c
            JOIN users u ON u.id = c.user_id
            JOIN students st ON st.id = c.student_id
            LEFT JOIN departments d ON d.id = c.assigned_department_id
            WHERE c.id = ?
            """,
            (cid,),
        ).fetchone()
        complaint_out = _enrich_complaint(conn, dict(row))

    return JSONResponse(
        {
            "complaint": complaint_out,
            "workflow": workflow_result,
        },
        status_code=201,
    )


async def get_complaint_detail(request: Request) -> JSONResponse:
    user = get_current_user(request)
    cid = request.path_params["id"]
    conn = get_connection()
    row = conn.execute(
        """
        SELECT c.*, u.full_name AS student_name, u.email AS student_email, u.phone AS student_phone,
               st.roll_number, d.slug AS department_slug, d.name AS department_name, d.short_name AS department_short_name
        FROM complaints c
        JOIN users u ON u.id = c.user_id
        JOIN students st ON st.id = c.student_id
        LEFT JOIN departments d ON d.id = c.assigned_department_id
        WHERE c.id = ?
        """,
        (cid,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    complaint = _enrich_complaint(conn, dict(row))
    assert_can_view_complaint(user, complaint)

    history = rows_to_dicts(
        conn.execute(
            """
            SELECT h.*, u.full_name AS actor_name
            FROM complaint_status_history h
            LEFT JOIN users u ON u.id = h.changed_by_user_id
            WHERE h.complaint_id = ?
            ORDER BY h.created_at ASC
            """,
            (cid,),
        ).fetchall()
    )
    attachments = rows_to_dicts(
        conn.execute(
            """
            SELECT id, attachment_kind, original_filename, mime_type, size_bytes, created_at
            FROM attachments WHERE complaint_id = ? ORDER BY created_at DESC
            """,
            (cid,),
        ).fetchall()
    )
    ai_res = row_to_dict(
        conn.execute("SELECT * FROM ai_analysis_results WHERE complaint_id = ? ORDER BY created_at DESC LIMIT 1", (cid,)).fetchone()
    )
    if ai_res:
        try:
            ai_res["extracted_location"] = json.loads(ai_res.get("extracted_location") or "{}")
            ai_res["raw_payload"] = json.loads(ai_res.get("raw_payload") or "{}")
        except Exception:
            pass

    workflow_row = row_to_dict(
        conn.execute("SELECT * FROM agent_workflow_runs WHERE complaint_id = ? ORDER BY created_at DESC LIMIT 1", (cid,)).fetchone()
    )
    if workflow_row:
        try:
            workflow_row["steps"] = json.loads(workflow_row.pop("steps_json", "[]"))
        except Exception:
            workflow_row["steps"] = []

    # Related complaints inside same shared incident (strictly non-confidential!)
    related = []
    if not complaint["is_confidential"] and complaint.get("linked_incident"):
        inc_id = complaint["linked_incident"]["incident_id"]
        rel_rows = conn.execute(
            """
            SELECT c.id, c.ticket_code, c.title, c.status, c.priority, c.hostel_block, c.room_number,
                   icl.id AS link_id, icl.similarity_score, icl.link_status, icl.match_reason
            FROM incident_complaint_links icl
            JOIN complaints c ON c.id = icl.complaint_id
            WHERE icl.incident_id = ? AND c.id != ? AND c.is_confidential = 0
            ORDER BY icl.similarity_score DESC
            """,
            (inc_id, cid),
        ).fetchall()
        related = rows_to_dicts(rel_rows)

    return JSONResponse(
        {
            "complaint": complaint,
            "history": history,
            "attachments": attachments,
            "ai_analysis": ai_res,
            "workflow_run": workflow_row,
            "related_complaints": related,
            "allowed_transitions": ALLOWED_STATUS_TRANSITIONS.get(complaint["status"], []),
        }
    )


async def update_complaint_status(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_DEPT_ADMIN, ROLE_WARDEN)
    cid = request.path_params["id"]
    body = await read_json(request)
    new_status = str(body.get("status", "")).strip()
    remarks = str(body.get("remarks", "")).strip()
    waiting_prompt = str(body.get("waiting_info_prompt", "")).strip()

    if new_status not in COMPLAINT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status.")

    conn = get_connection()
    row = conn.execute("SELECT * FROM complaints WHERE id = ?", (cid,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    complaint = dict(row)
    assert_can_view_complaint(user, complaint)

    allowed = ALLOWED_STATUS_TRANSITIONS.get(complaint["status"], [])
    if new_status != complaint["status"] and new_status not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot transition from '{complaint['status']}' to '{new_status}'. Allowed: {', '.join(allowed)}.",
        )

    now = utcnow_iso()
    with transaction() as tconn:
        updates = ["status = ?", "updated_at = ?"]
        vals: List[Any] = [new_status, now]

        if remarks:
            updates.append("last_remarks = ?")
            vals.append(remarks[:800])
        if not complaint.get("first_responded_at") and new_status in {"Accepted", "In Progress", "Waiting for Information", "Resolved"}:
            updates.append("first_responded_at = ?")
            vals.append(now)
        if new_status == "Waiting for Information":
            updates.append("waiting_info_prompt = ?")
            vals.append((waiting_prompt or remarks)[:400])
        if new_status == "Resolved":
            updates.append("resolved_at = ?")
            vals.append(now)
            updates.append("is_overdue = 0")
        if new_status == "Closed":
            updates.append("closed_at = ?")
            vals.append(now)
        if new_status == "Escalated":
            updates.append("escalated_at = ?")
            updates.append("escalation_reason = ?")
            updates.append("warden_alerted = 1")
            vals.extend([now, (remarks or "Escalated manually by staff.")[:400]])

        vals.append(cid)
        tconn.execute(f"UPDATE complaints SET {', '.join(updates)} WHERE id = ?", vals)

        note = remarks or waiting_prompt or f"Status updated to {new_status}."
        tconn.execute(
            """
            INSERT INTO complaint_status_history (
                id, complaint_id, from_status, to_status, changed_by_user_id, changed_by_role, note, source, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'user', ?)
            """,
            (new_id("csh"), cid, complaint["status"], new_status, user["id"], user["role"], note[:500], now),
        )
        write_audit_log(
            tconn, user["id"], user["role"], "complaint_status_updated", "complaint", cid,
            {"ticket_code": complaint["ticket_code"], "from": complaint["status"], "to": new_status, "remarks": remarks[:200]},
        )

        # Notify student
        sev = "success" if new_status in {"Resolved", "Closed"} else ("warning" if new_status in {"Waiting for Information", "Escalated"} else "info")
        notify_users(
            tconn,
            [complaint["user_id"]],
            title=f"{complaint['ticket_code']} → {new_status}",
            message=note[:240],
            notification_type="status_update",
            severity=sev,
            entity_type="complaint",
            entity_id=cid,
        )

        if new_status == "Escalated":
            notify_users(
                tconn,
                get_warden_user_ids(tconn),
                title=f"Escalation Requested: {complaint['ticket_code']}",
                message=f"{user['full_name']} escalated this complaint: {note[:180]}",
                notification_type="escalation",
                severity="critical",
                entity_type="complaint",
                entity_id=cid,
            )

        updated = tconn.execute(
            """
            SELECT c.*, u.full_name AS student_name, st.roll_number,
                   d.slug AS department_slug, d.name AS department_name, d.short_name AS department_short_name
            FROM complaints c
            JOIN users u ON u.id = c.user_id
            JOIN students st ON st.id = c.student_id
            LEFT JOIN departments d ON d.id = c.assigned_department_id
            WHERE c.id = ?
            """,
            (cid,),
        ).fetchone()
        out = _enrich_complaint(tconn, dict(updated))

    return JSONResponse({"complaint": out})


async def student_reply_complaint(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_STUDENT)
    cid = request.path_params["id"]
    body = await read_json(request)
    reply = str(body.get("message", "")).strip()
    if len(reply) < 2:
        raise HTTPException(status_code=400, detail="Please enter your response message.")

    conn = get_connection()
    row = conn.execute("SELECT * FROM complaints WHERE id = ?", (cid,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    complaint = dict(row)
    assert_can_view_complaint(user, complaint)

    now = utcnow_iso()
    with transaction() as tconn:
        new_status = "In Progress" if complaint["status"] == "Waiting for Information" else complaint["status"]
        tconn.execute(
            "UPDATE complaints SET student_reply_note = ?, status = ?, updated_at = ? WHERE id = ?",
            (reply[:600], new_status, now, cid),
        )
        tconn.execute(
            """
            INSERT INTO complaint_status_history (
                id, complaint_id, from_status, to_status, changed_by_user_id, changed_by_role, note, source, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'student_reply', ?)
            """,
            (new_id("csh"), cid, complaint["status"], new_status, user["id"], user["role"], f"Student replied: {reply[:400]}", now),
        )
        recipients = get_warden_user_ids(tconn) if complaint["is_confidential"] else get_department_admin_user_ids(tconn, complaint["assigned_department_id"])
        notify_users(
            tconn, recipients,
            title=f"Student Replied on {complaint['ticket_code']}",
            message=reply[:220],
            notification_type="student_reply",
            severity="info",
            entity_type="complaint",
            entity_id=cid,
        )
    return JSONResponse({"message": "Response sent successfully.", "status": new_status})


async def reopen_complaint(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_STUDENT, ROLE_WARDEN)
    cid = request.path_params["id"]
    body = await read_json(request)
    reason = str(body.get("reason", "")).strip()
    if len(reason) < 5:
        raise HTTPException(status_code=400, detail="Please provide a clear reason to reopen this complaint.")

    conn = get_connection()
    row = conn.execute("SELECT * FROM complaints WHERE id = ?", (cid,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    complaint = dict(row)
    assert_can_view_complaint(user, complaint)
    if complaint["status"] not in {"Resolved", "Closed"}:
        raise HTTPException(status_code=400, detail="Only Resolved or Closed complaints can be reopened.")

    now = utcnow_iso()
    with transaction() as tconn:
        tconn.execute(
            """
            UPDATE complaints
            SET status = 'Reopened', reopen_count = reopen_count + 1, last_remarks = ?, updated_at = ?
            WHERE id = ?
            """,
            (f"Reopened: {reason[:400]}", now, cid),
        )
        tconn.execute(
            """
            INSERT INTO complaint_status_history (
                id, complaint_id, from_status, to_status, changed_by_user_id, changed_by_role, note, source, created_at
            )
            VALUES (?, ?, ?, 'Reopened', ?, ?, ?, 'reopen', ?)
            """,
            (new_id("csh"), cid, complaint["status"], user["id"], user["role"], f"Reopened: {reason[:400]}", now),
        )
        write_audit_log(tconn, user["id"], user["role"], "complaint_reopened", "complaint", cid, {"reason": reason[:200]})
        recipients = get_warden_user_ids(tconn)
        if not complaint["is_confidential"] and complaint["assigned_department_id"]:
            recipients.extend(get_department_admin_user_ids(tconn, complaint["assigned_department_id"]))
        notify_users(
            tconn, recipients,
            title=f"Complaint Reopened: {complaint['ticket_code']}",
            message=reason[:220],
            notification_type="reopened",
            severity="warning",
            entity_type="complaint",
            entity_id=cid,
        )
    return JSONResponse({"message": "Complaint reopened.", "status": "Reopened"})


async def reassign_complaint(request: Request) -> JSONResponse:
    """Only Warden can reassign complaints between departments."""
    user = get_current_user(request)
    require_roles(user, ROLE_WARDEN)
    cid = request.path_params["id"]
    body = await read_json(request)
    dept_slug = str(body.get("department_slug", "")).strip()
    reason = str(body.get("reason", "Reassigned by Warden")).strip()

    conn = get_connection()
    row = conn.execute("SELECT * FROM complaints WHERE id = ?", (cid,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    dept = conn.execute("SELECT id, slug, name FROM departments WHERE slug = ?", (dept_slug,)).fetchone()
    if not dept:
        raise HTTPException(status_code=400, detail="Invalid target department.")

    if row["is_confidential"] and dept["slug"] != "warden_office":
        raise HTTPException(
            status_code=403,
            detail="Confidential personal complaints cannot be reassigned to ordinary operational departments.",
        )

    now = utcnow_iso()
    with transaction() as tconn:
        tconn.execute("UPDATE complaint_assignments SET is_current = 0 WHERE complaint_id = ?", (cid,))
        tconn.execute(
            """
            INSERT INTO complaint_assignments (
                id, complaint_id, department_id, assigned_by_user_id, assignment_source, reason, is_current, assigned_at
            )
            VALUES (?, ?, ?, ?, 'warden_override', ?, 1, ?)
            """,
            (new_id("asg"), cid, dept["id"], user["id"], reason[:280], now),
        )
        tconn.execute(
            "UPDATE complaints SET assigned_department_id = ?, status = 'Assigned', last_remarks = ?, updated_at = ? WHERE id = ?",
            (dept["id"], f"Reassigned to {dept['name']}: {reason[:200]}", now, cid),
        )
        tconn.execute(
            """
            INSERT INTO complaint_status_history (
                id, complaint_id, from_status, to_status, changed_by_user_id, changed_by_role, note, source, created_at
            )
            VALUES (?, ?, ?, 'Assigned', ?, 'warden', ?, 'reassign', ?)
            """,
            (new_id("csh"), cid, row["status"], user["id"], f"Warden reassigned to {dept['name']}. {reason[:200]}", now),
        )
        write_audit_log(
            tconn, user["id"], ROLE_WARDEN, "complaint_reassigned", "complaint", cid,
            {"department_slug": dept["slug"], "reason": reason[:200]},
        )
        notify_users(
            tconn, get_department_admin_user_ids(tconn, dept["id"]),
            title=f"Warden Assigned {row['ticket_code']} to You",
            message=reason[:200],
            notification_type="reassigned",
            severity="warning",
            entity_type="complaint",
            entity_id=cid,
        )
        notify_users(
            tconn, [row["user_id"]],
            title=f"Update: {row['ticket_code']} Reassigned",
            message=f"Your complaint has been reassigned to {dept['name']}.",
            notification_type="reassigned",
            severity="info",
            entity_type="complaint",
            entity_id=cid,
        )
    return JSONResponse({"message": f"Reassigned to {dept['name']}."})


async def upload_complaint_attachment(request: Request) -> JSONResponse:
    user = get_current_user(request)
    cid = request.path_params["id"]
    conn = get_connection()
    row = conn.execute("SELECT * FROM complaints WHERE id = ?", (cid,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    assert_can_view_complaint(user, dict(row))

    form = await request.form()
    kind = str(form.get("attachment_kind", "resolution" if user["role"] != ROLE_STUDENT else "complaint"))
    if kind not in {"complaint", "resolution"}:
        kind = "complaint"
    f = form.get("file")
    if not f or not hasattr(f, "read"):
        raise HTTPException(status_code=400, detail="No file provided.")
    content = await f.read()
    orig_name, stored_name, mime_type, size_bytes = save_validated_upload(getattr(f, "filename", "evidence.png"), content)

    now = utcnow_iso()
    att_id = new_id("att")
    with transaction() as tconn:
        tconn.execute(
            """
            INSERT INTO attachments (
                id, complaint_id, uploaded_by_user_id, attachment_kind,
                original_filename, stored_filename, mime_type, size_bytes, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (att_id, cid, user["id"], kind, orig_name, stored_name, mime_type, size_bytes, now),
        )
        write_audit_log(
            tconn, user["id"], user["role"], "attachment_uploaded", "complaint", cid,
            {"attachment_id": att_id, "kind": kind, "filename": orig_name},
        )
    return JSONResponse(
        {
            "attachment": {
                "id": att_id,
                "attachment_kind": kind,
                "original_filename": orig_name,
                "mime_type": mime_type,
                "size_bytes": size_bytes,
                "created_at": now,
            }
        },
        status_code=201,
    )


async def download_attachment(request: Request) -> Response:
    user = get_current_user(request)
    att_id = request.path_params["id"]
    conn = get_connection()
    row = conn.execute(
        """
        SELECT a.*, c.student_id, c.assigned_department_id, c.is_confidential
        FROM attachments a
        JOIN complaints c ON c.id = a.complaint_id
        WHERE a.id = ?
        """,
        (att_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    assert_can_view_complaint(user, dict(row))

    target = (UPLOAD_DIR / row["stored_filename"]).resolve()
    if not target.exists() or UPLOAD_DIR.resolve() not in target.parents:
        raise HTTPException(status_code=404, detail="File no longer exists on server.")
    return FileResponse(target, media_type=row["mime_type"], filename=row["original_filename"])


# ==============================================================================
# SHARED INCIDENTS & DUPLICATE REVIEW
# ==============================================================================

async def list_incidents(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_DEPT_ADMIN, ROLE_WARDEN)
    conn = get_connection()

    where = "1=1"
    args: List[Any] = []
    if user["role"] == ROLE_DEPT_ADMIN:
        where = "i.department_id = ?"
        args = [user["department_id"]]

    rows = conn.execute(
        f"""
        SELECT i.*, d.short_name AS department_short_name, d.name AS department_name
        FROM incidents i
        LEFT JOIN departments d ON d.id = i.department_id
        WHERE {where}
        ORDER BY i.updated_at DESC
        """,
        args,
    ).fetchall()

    items = []
    for r in rows:
        inc = dict(r)
        links = conn.execute(
            """
            SELECT icl.id AS link_id, icl.complaint_id, icl.similarity_score, icl.link_status, icl.match_reason,
                   c.ticket_code, c.title, c.status, c.hostel_block, c.room_number, u.full_name AS student_name
            FROM incident_complaint_links icl
            JOIN complaints c ON c.id = icl.complaint_id
            JOIN users u ON u.id = c.user_id
            WHERE icl.incident_id = ? AND c.is_confidential = 0
            ORDER BY icl.similarity_score DESC
            """,
            (inc["id"],),
        ).fetchall()
        inc["links"] = rows_to_dicts(links)
        items.append(inc)
    return JSONResponse({"items": items})


async def review_incident_link(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_DEPT_ADMIN, ROLE_WARDEN)
    link_id = request.path_params["id"]
    body = await read_json(request)
    decision = str(body.get("decision", "")).strip()
    if decision not in {"confirmed", "dismissed"}:
        raise HTTPException(status_code=400, detail="Decision must be 'confirmed' or 'dismissed'.")

    now = utcnow_iso()
    with transaction() as conn:
        link = conn.execute(
            """
            SELECT icl.*, i.department_id
            FROM incident_complaint_links icl
            JOIN incidents i ON i.id = icl.incident_id
            WHERE icl.id = ?
            """,
            (link_id,),
        ).fetchone()
        if not link:
            raise HTTPException(status_code=404, detail="Incident link not found.")
        if user["role"] == ROLE_DEPT_ADMIN and link["department_id"] != user["department_id"]:
            raise HTTPException(status_code=403, detail="Cannot review links outside your department.")

        conn.execute(
            "UPDATE incident_complaint_links SET link_status = ?, reviewed_by_user_id = ?, reviewed_at = ? WHERE id = ?",
            (decision, user["id"], now, link_id),
        )
        cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM incident_complaint_links WHERE incident_id = ? AND link_status = 'confirmed'",
            (link["incident_id"],),
        ).fetchone()["cnt"]
        conn.execute("UPDATE incidents SET complaint_count = ?, updated_at = ? WHERE id = ?", (max(1, cnt), now, link["incident_id"]))
        write_audit_log(conn, user["id"], user["role"], "incident_link_reviewed", "incident", link["incident_id"], {"link_id": link_id, "decision": decision})
    return JSONResponse({"message": f"Match {decision}."})


# ==============================================================================
# OUTPASS & GATEPASS (STRICTLY WARDEN APPROVES — NEVER DEPT ADMINS)
# ==============================================================================

async def list_outpasses(request: Request) -> JSONResponse:
    user = get_current_user(request)
    if user["role"] == ROLE_DEPT_ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Department admins cannot access or approve student outpass requests. Only the Warden Office handles outpasses.",
        )
    conn = get_connection()
    if user["role"] == ROLE_STUDENT:
        rows = conn.execute(
            """
            SELECT o.*, u.full_name AS student_name, st.roll_number, st.hostel_block, st.room_number,
                   rv.full_name AS reviewer_name
            FROM outpass_requests o
            JOIN users u ON u.id = o.user_id
            JOIN students st ON st.id = o.student_id
            LEFT JOIN users rv ON rv.id = o.reviewed_by_user_id
            WHERE o.student_id = ?
            ORDER BY o.created_at DESC
            """,
            (user["student_id"],),
        ).fetchall()
    else:
        status_filter = request.query_params.get("status", "").strip()
        if status_filter:
            rows = conn.execute(
                """
                SELECT o.*, u.full_name AS student_name, st.roll_number, st.hostel_block, st.room_number,
                       rv.full_name AS reviewer_name
                FROM outpass_requests o
                JOIN users u ON u.id = o.user_id
                JOIN students st ON st.id = o.student_id
                LEFT JOIN users rv ON rv.id = o.reviewed_by_user_id
                WHERE o.status = ?
                ORDER BY o.created_at DESC
                """,
                (status_filter,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT o.*, u.full_name AS student_name, st.roll_number, st.hostel_block, st.room_number,
                       rv.full_name AS reviewer_name
                FROM outpass_requests o
                JOIN users u ON u.id = o.user_id
                JOIN students st ON st.id = o.student_id
                LEFT JOIN users rv ON rv.id = o.reviewed_by_user_id
                ORDER BY CASE WHEN o.status = 'Pending' THEN 0 ELSE 1 END, o.created_at DESC
                """
            ).fetchall()
    return JSONResponse({"items": rows_to_dicts(rows)})


async def create_outpass(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_STUDENT)
    body = await read_json(request)
    req_type = str(body.get("request_type", "")).strip()
    destination = str(body.get("destination", "")).strip()
    reason = str(body.get("reason", "")).strip()
    departure_time = str(body.get("departure_time", "")).strip()
    expected_return_time = str(body.get("expected_return_time", "")).strip()
    emergency_contact = str(body.get("emergency_contact", "")).strip()

    if req_type not in OUTPASS_TYPES:
        raise HTTPException(status_code=400, detail="Invalid outpass type.")
    if not destination or not reason or not departure_time or not expected_return_time:
        raise HTTPException(status_code=400, detail="Destination, reason, departure time, and expected return time are required.")

    now = utcnow_iso()
    oid = new_id("opr")
    with transaction() as conn:
        code = _generate_ticket_code(conn, "OP", "outpass_requests", "request_code", 2040)
        conn.execute(
            """
            INSERT INTO outpass_requests (
                id, request_code, student_id, user_id, request_type, destination, reason,
                departure_time, expected_return_time, emergency_contact, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, ?)
            """,
            (oid, code, user["student_id"], user["id"], req_type, destination[:160], reason[:400],
             departure_time, expected_return_time, emergency_contact[:32], now, now),
        )
        notify_users(
            conn, get_warden_user_ids(conn),
            title=f"Pending Outpass: {code}",
            message=f"{user['full_name']} ({user.get('room_number', '')}) requested {req_type} to {destination[:80]}.",
            notification_type="outpass_pending",
            severity="warning" if req_type == "Emergency leave" else "info",
            entity_type="outpass",
            entity_id=oid,
        )
        write_audit_log(conn, user["id"], ROLE_STUDENT, "outpass_requested", "outpass", oid, {"code": code, "type": req_type})
        row = conn.execute("SELECT * FROM outpass_requests WHERE id = ?", (oid,)).fetchone()
    return JSONResponse({"outpass": dict(row)}, status_code=201)


async def review_outpass(request: Request) -> JSONResponse:
    """STRICT: Only Warden may approve or reject outpasses."""
    user = get_current_user(request)
    require_roles(user, ROLE_WARDEN)
    oid = request.path_params["id"]
    body = await read_json(request)
    decision = str(body.get("decision", "")).strip()
    remarks = str(body.get("remarks", "")).strip()
    if decision not in {"Approved", "Rejected"}:
        raise HTTPException(status_code=400, detail="Decision must be 'Approved' or 'Rejected'.")

    now = utcnow_iso()
    with transaction() as conn:
        row = conn.execute("SELECT * FROM outpass_requests WHERE id = ?", (oid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Outpass request not found.")
        conn.execute(
            """
            UPDATE outpass_requests
            SET status = ?, reviewed_by_user_id = ?, reviewer_remarks = ?, reviewed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (decision, user["id"], remarks[:400], now, now, oid),
        )
        write_audit_log(
            conn, user["id"], ROLE_WARDEN, f"outpass_{decision.lower()}", "outpass", oid,
            {"code": row["request_code"], "remarks": remarks[:200]},
        )
        notify_users(
            conn, [row["user_id"]],
            title=f"Outpass {row['request_code']} {decision}",
            message=remarks or f"Your {row['request_type']} request has been {decision.lower()} by the Warden.",
            notification_type="outpass_decision",
            severity="success" if decision == "Approved" else "warning",
            entity_type="outpass",
            entity_id=oid,
        )
        updated = conn.execute("SELECT * FROM outpass_requests WHERE id = ?", (oid,)).fetchone()
    return JSONResponse({"outpass": dict(updated)})


# ==============================================================================
# EMERGENCY SOS (IMMEDIATE BYPASS — NO AI QUEUE)
# ==============================================================================

async def list_emergencies(request: Request) -> JSONResponse:
    user = get_current_user(request)
    conn = get_connection()

    if user["role"] == ROLE_STUDENT:
        rows = conn.execute(
            """
            SELECT e.*, u.full_name AS student_name, u.phone AS student_phone, st.roll_number,
                   ak.full_name AS acknowledged_by_name, rs.full_name AS resolved_by_name
            FROM emergency_incidents e
            JOIN users u ON u.id = e.user_id
            JOIN students st ON st.id = e.student_id
            LEFT JOIN users ak ON ak.id = e.acknowledged_by_user_id
            LEFT JOIN users rs ON rs.id = e.resolved_by_user_id
            WHERE e.student_id = ?
            ORDER BY e.created_at DESC
            """,
            (user["student_id"],),
        ).fetchall()
    elif user["role"] == ROLE_WARDEN or (user["role"] == ROLE_DEPT_ADMIN and user.get("department_slug") == "security"):
        rows = conn.execute(
            """
            SELECT e.*, u.full_name AS student_name, u.phone AS student_phone, st.roll_number,
                   ak.full_name AS acknowledged_by_name, rs.full_name AS resolved_by_name
            FROM emergency_incidents e
            JOIN users u ON u.id = e.user_id
            JOIN students st ON st.id = e.student_id
            LEFT JOIN users ak ON ak.id = e.acknowledged_by_user_id
            LEFT JOIN users rs ON rs.id = e.resolved_by_user_id
            ORDER BY CASE WHEN e.status IN ('Active', 'Acknowledged', 'Responding') THEN 0 ELSE 1 END, e.created_at DESC
            """
        ).fetchall()
    else:
        raise HTTPException(status_code=403, detail="Emergency incident monitoring is restricted to Warden and Security Head.")

    return JSONResponse(
        {
            "items": rows_to_dicts(rows),
            "emergency_contacts": _get_emergency_contacts(conn),
            "disclaimer": (
                "In-app hostel responder alert only. This system does NOT automatically contact "
                "external emergency services (112/101/108) unless integrated by your institution."
            ),
        }
    )


async def trigger_emergency_sos(request: Request) -> JSONResponse:
    """Immediate SOS creation: BYPASSES AI queue completely for zero delay."""
    user = get_current_user(request)
    require_roles(user, ROLE_STUDENT)
    body = await read_json(request)
    emergency_type = str(body.get("emergency_type", "")).strip()
    if emergency_type not in EMERGENCY_CATEGORIES:
        raise HTTPException(status_code=400, detail="Please select a valid emergency category.")

    description = str(body.get("description", "")).strip()
    hostel_block = str(body.get("hostel_block", "")).strip() or (user.get("hostel_block") or "")
    floor_number = str(body.get("floor_number", "")).strip() or (user.get("floor_number") or "")
    room_number = str(body.get("room_number", "")).strip() or (user.get("room_number") or "")
    location_details = str(body.get("location_details", "")).strip()

    now = utcnow_iso()
    eid = new_id("sos")
    with transaction() as conn:
        code = _generate_ticket_code(conn, "SOS", "emergency_incidents", "incident_code", 900)
        conn.execute(
            """
            INSERT INTO emergency_incidents (
                id, incident_code, student_id, user_id, emergency_type, description,
                hostel_block, floor_number, room_number, location_details, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Active', ?, ?)
            """,
            (
                eid, code, user["student_id"], user["id"], emergency_type, description[:600],
                hostel_block[:32], floor_number[:12], room_number[:24], location_details[:240], now, now,
            ),
        )
        # Immediate alert to Warden & Security Head (NO AI wait)
        responders = get_warden_user_ids(conn)
        sec_dept = conn.execute("SELECT id FROM departments WHERE slug = 'security'").fetchone()
        if sec_dept:
            responders.extend(get_department_admin_user_ids(conn, sec_dept["id"]))
        notify_users(
            conn, responders,
            title=f"EMERGENCY SOS {code}: {emergency_type}",
            message=f"{user['full_name']} ({hostel_block} Room {room_number}) activated SOS! {location_details or description[:120]}",
            notification_type="emergency_sos",
            severity="critical",
            entity_type="emergency",
            entity_id=eid,
        )
        notify_users(
            conn, [user["id"]],
            title=f"SOS Alert Sent ({code})",
            message="Hostel Warden and Security responders have been alerted immediately inside the app. For life-threatening emergencies, also dial 112/101/108 directly.",
            notification_type="emergency_sos",
            severity="critical",
            entity_type="emergency",
            entity_id=eid,
        )
        write_audit_log(
            conn, user["id"], ROLE_STUDENT, "emergency_sos_activated", "emergency", eid,
            {"code": code, "type": emergency_type, "block": hostel_block, "room": room_number, "bypassed_ai": True},
        )
        row = conn.execute("SELECT * FROM emergency_incidents WHERE id = ?", (eid,)).fetchone()

    return JSONResponse(
        {
            "emergency": dict(row),
            "emergency_contacts": _get_emergency_contacts(get_connection()),
            "disclaimer": "In-app alert sent to hostel responders immediately. This app does not call external emergency services (112/101/108) automatically.",
        },
        status_code=201,
    )


async def update_emergency_status(request: Request) -> JSONResponse:
    user = get_current_user(request)
    if user["role"] != ROLE_WARDEN and not (user["role"] == ROLE_DEPT_ADMIN and user.get("department_slug") == "security"):
        raise HTTPException(status_code=403, detail="Only Warden or Security Head can update emergency incidents.")

    eid = request.path_params["id"]
    body = await read_json(request)
    new_status = str(body.get("status", "")).strip()
    notes = str(body.get("responder_notes", "")).strip()
    human_review_note = str(body.get("human_review_note", "")).strip()
    if new_status not in {"Acknowledged", "Responding", "Resolved"}:
        raise HTTPException(status_code=400, detail="Status must be Acknowledged, Responding, or Resolved.")

    now = utcnow_iso()
    with transaction() as conn:
        row = conn.execute("SELECT * FROM emergency_incidents WHERE id = ?", (eid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Emergency incident not found.")

        updates = ["status = ?", "updated_at = ?"]
        vals: List[Any] = [new_status, now]
        if new_status == "Acknowledged" or not row["acknowledged_at"]:
            updates.extend(["acknowledged_by_user_id = ?", "acknowledged_at = ?"])
            vals.extend([user["id"], now])
        if notes:
            updates.append("responder_notes = ?")
            vals.append(notes[:600])
        if human_review_note:
            updates.append("human_review_note = ?")
            vals.append(human_review_note[:600])
        if new_status == "Resolved":
            updates.extend(["resolved_by_user_id = ?", "resolved_at = ?"])
            vals.extend([user["id"], now])
        vals.append(eid)
        conn.execute(f"UPDATE emergency_incidents SET {', '.join(updates)} WHERE id = ?", vals)

        write_audit_log(
            conn, user["id"], user["role"], f"emergency_sos_{new_status.lower()}", "emergency", eid,
            {"code": row["incident_code"], "notes": notes[:200]},
        )
        notify_users(
            conn, [row["user_id"]],
            title=f"SOS {row['incident_code']} → {new_status}",
            message=notes or f"Hostel responder updated your emergency status to {new_status}.",
            notification_type="emergency_sos",
            severity="success" if new_status == "Resolved" else "critical",
            entity_type="emergency",
            entity_id=eid,
        )
        updated = conn.execute("SELECT * FROM emergency_incidents WHERE id = ?", (eid,)).fetchone()
    return JSONResponse({"emergency": dict(updated)})


async def cancel_emergency_sos(request: Request) -> JSONResponse:
    """Preserves original alert & notifies responders. Never auto-punishes student."""
    user = get_current_user(request)
    require_roles(user, ROLE_STUDENT)
    eid = request.path_params["id"]
    body = await read_json(request)
    reason = str(body.get("reason", "Activated accidentally — I am safe.")).strip()

    now = utcnow_iso()
    with transaction() as conn:
        row = conn.execute("SELECT * FROM emergency_incidents WHERE id = ?", (eid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Emergency incident not found.")
        if row["student_id"] != user["student_id"]:
            raise HTTPException(status_code=403, detail="You can only cancel your own emergency alert.")
        if row["status"] in {"Resolved", "Cancelled"}:
            raise HTTPException(status_code=400, detail="This alert is already closed.")

        conn.execute(
            """
            UPDATE emergency_incidents
            SET status = 'Cancelled', cancelled_at = ?, cancellation_reason = ?, updated_at = ?
            WHERE id = ?
            """,
            (now, reason[:400], now, eid),
        )
        responders = get_warden_user_ids(conn)
        sec_dept = conn.execute("SELECT id FROM departments WHERE slug = 'security'").fetchone()
        if sec_dept:
            responders.extend(get_department_admin_user_ids(conn, sec_dept["id"]))
        notify_users(
            conn, responders,
            title=f"SOS Cancellation Update: {row['incident_code']}",
            message=f"Student submitted cancellation: '{reason[:180]}'. Original alert preserved for audit & optional human follow-up.",
            notification_type="emergency_sos",
            severity="warning",
            entity_type="emergency",
            entity_id=eid,
        )
        write_audit_log(
            conn, user["id"], ROLE_STUDENT, "emergency_sos_cancelled_by_student", "emergency", eid,
            {"code": row["incident_code"], "reason": reason[:200], "original_alert_preserved": True},
        )
        updated = conn.execute("SELECT * FROM emergency_incidents WHERE id = ?", (eid,)).fetchone()
    return JSONResponse({"emergency": dict(updated)})


# ==============================================================================
# NOTIFICATIONS
# ==============================================================================

async def list_notifications(request: Request) -> JSONResponse:
    user = get_current_user(request)
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT * FROM notifications
        WHERE recipient_user_id = ?
        ORDER BY created_at DESC
        LIMIT 50
        """,
        (user["id"],),
    ).fetchall()
    unread = conn.execute(
        "SELECT COUNT(*) AS cnt FROM notifications WHERE recipient_user_id = ? AND is_read = 0",
        (user["id"],),
    ).fetchone()["cnt"]
    return JSONResponse(
        {
            "items": [{**dict(r), "is_read": bool(r["is_read"])} for r in rows],
            "unread_count": unread,
            "channels": dispatch_external_channels_status(),
        }
    )


async def mark_notification_read(request: Request) -> JSONResponse:
    user = get_current_user(request)
    nid = request.path_params["id"]
    with transaction() as conn:
        conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = ? AND recipient_user_id = ?",
            (nid, user["id"]),
        )
    return JSONResponse({"ok": True})


async def mark_all_notifications_read(request: Request) -> JSONResponse:
    user = get_current_user(request)
    with transaction() as conn:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE recipient_user_id = ?", (user["id"],))
    return JSONResponse({"ok": True})


# ==============================================================================
# DASHBOARD ANALYTICS (REAL DATABASE AGGREGATIONS)
# ==============================================================================

def _avg_resolution_hours(rows: List[Dict[str, Any]]) -> float:
    durations: List[float] = []
    for r in rows:
        if r.get("resolved_at") and r.get("created_at"):
            try:
                c = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
                res = datetime.fromisoformat(r["resolved_at"].replace("Z", "+00:00"))
                diff = (res - c).total_seconds() / 3600.0
                if diff >= 0:
                    durations.append(diff)
            except Exception:
                continue
    return round(sum(durations) / len(durations), 1) if durations else 0.0


async def dashboard_student(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_STUDENT)
    conn = get_connection()
    sid = user["student_id"]

    total = conn.execute("SELECT COUNT(*) AS c FROM complaints WHERE student_id = ?", (sid,)).fetchone()["c"]
    pending = conn.execute(
        "SELECT COUNT(*) AS c FROM complaints WHERE student_id = ? AND status IN ('Submitted', 'AI Analysing', 'Assigned', 'Waiting for Information', 'Reopened', 'Escalated')",
        (sid,),
    ).fetchone()["c"]
    in_progress = conn.execute(
        "SELECT COUNT(*) AS c FROM complaints WHERE student_id = ? AND status IN ('Accepted', 'In Progress')",
        (sid,),
    ).fetchone()["c"]
    resolved = conn.execute(
        "SELECT COUNT(*) AS c FROM complaints WHERE student_id = ? AND status IN ('Resolved', 'Closed')",
        (sid,),
    ).fetchone()["c"]
    pending_outpasses = conn.execute(
        "SELECT COUNT(*) AS c FROM outpass_requests WHERE student_id = ? AND status = 'Pending'",
        (sid,),
    ).fetchone()["c"]
    active_sos = conn.execute(
        "SELECT COUNT(*) AS c FROM emergency_incidents WHERE student_id = ? AND status IN ('Active', 'Acknowledged', 'Responding')",
        (sid,),
    ).fetchone()["c"]

    recent_rows = conn.execute(
        """
        SELECT c.*, d.short_name AS department_short_name, d.name AS department_name
        FROM complaints c
        LEFT JOIN departments d ON d.id = c.assigned_department_id
        WHERE c.student_id = ?
        ORDER BY c.created_at DESC
        LIMIT 6
        """,
        (sid,),
    ).fetchall()

    return JSONResponse(
        {
            "kpis": {
                "total_complaints": total,
                "pending_complaints": pending,
                "in_progress_complaints": in_progress,
                "resolved_complaints": resolved,
                "pending_outpasses": pending_outpasses,
                "active_sos": active_sos,
            },
            "recent_complaints": [_enrich_complaint(conn, dict(r)) for r in recent_rows],
            "emergency_contacts": _get_emergency_contacts(conn),
        }
    )


async def dashboard_department(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_DEPT_ADMIN)
    conn = get_connection()
    did = user["department_id"]

    rows = rows_to_dicts(
        conn.execute(
            "SELECT * FROM complaints WHERE assigned_department_id = ? AND is_confidential = 0",
            (did,),
        ).fetchall()
    )
    total = len(rows)
    new_cnt = sum(1 for r in rows if r["status"] in {"Submitted", "AI Analysing", "Assigned", "Reopened"})
    in_prog = sum(1 for r in rows if r["status"] in {"Accepted", "In Progress", "Waiting for Information"})
    resolved = sum(1 for r in rows if r["status"] in {"Resolved", "Closed"})
    overdue = sum(1 for r in rows if r["is_overdue"] and r["status"] not in {"Resolved", "Closed"})
    escalated = sum(1 for r in rows if r["status"] == "Escalated")

    by_status: Dict[str, int] = {}
    by_priority: Dict[str, int] = {}
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        by_priority[r["priority"]] = by_priority.get(r["priority"], 0) + 1

    sla_compliant = sum(1 for r in rows if not r["is_overdue"])
    sla_rate = round((sla_compliant / total) * 100, 1) if total else 100.0

    return JSONResponse(
        {
            "department": {
                "id": did,
                "slug": user["department_slug"],
                "name": user["department_name"],
                "short_name": user["department_short_name"],
            },
            "kpis": {
                "total_assigned": total,
                "new_complaints": new_cnt,
                "in_progress": in_prog,
                "resolved": resolved,
                "overdue": overdue,
                "escalated": escalated,
                "avg_resolution_hours": _avg_resolution_hours(rows),
                "sla_compliance_rate": sla_rate,
            },
            "charts": {
                "by_status": [{"name": k, "value": v} for k, v in by_status.items()],
                "by_priority": [{"name": p, "value": by_priority.get(p, 0)} for p in PRIORITIES],
            },
        }
    )


async def dashboard_warden(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_WARDEN)
    conn = get_connection()

    all_rows = rows_to_dicts(conn.execute("SELECT * FROM complaints").fetchall())
    total = len(all_rows)
    pending = sum(1 for r in all_rows if r["status"] not in {"Resolved", "Closed"})
    critical = sum(1 for r in all_rows if r["priority"] == "Critical" and r["status"] not in {"Resolved", "Closed"})
    escalated = sum(1 for r in all_rows if r["status"] == "Escalated")
    overdue = sum(1 for r in all_rows if r["is_overdue"] and r["status"] not in {"Resolved", "Closed"})
    confidential = sum(1 for r in all_rows if r["is_confidential"])
    resolved = sum(1 for r in all_rows if r["status"] in {"Resolved", "Closed"})
    pending_outpasses = conn.execute("SELECT COUNT(*) AS c FROM outpass_requests WHERE status = 'Pending'").fetchone()["c"]
    active_sos = conn.execute(
        "SELECT COUNT(*) AS c FROM emergency_incidents WHERE status IN ('Active', 'Acknowledged', 'Responding')"
    ).fetchone()["c"]

    # Department distribution
    dept_stats = rows_to_dicts(
        conn.execute(
            """
            SELECT d.slug, d.short_name AS name, d.name AS full_name,
                   COUNT(c.id) AS total,
                   SUM(CASE WHEN c.status IN ('Resolved', 'Closed') THEN 1 ELSE 0 END) AS resolved,
                   SUM(CASE WHEN c.status NOT IN ('Resolved', 'Closed') AND c.id IS NOT NULL THEN 1 ELSE 0 END) AS open,
                   SUM(CASE WHEN c.is_overdue = 1 AND c.status NOT IN ('Resolved', 'Closed') THEN 1 ELSE 0 END) AS overdue
            FROM departments d
            LEFT JOIN complaints c ON c.assigned_department_id = d.id
            GROUP BY d.id
            ORDER BY total DESC
            """
        ).fetchall()
    )
    for ds in dept_stats:
        ds["total"] = ds["total"] or 0
        ds["resolved"] = ds["resolved"] or 0
        ds["open"] = ds["open"] or 0
        ds["overdue"] = ds["overdue"] or 0

    cat_counts: Dict[str, int] = {}
    prio_counts: Dict[str, int] = {p: 0 for p in PRIORITIES}
    block_counts: Dict[str, int] = {}
    for r in all_rows:
        label = COMPLAINT_CATEGORIES.get(r["category"], {}).get("label", r["category"])
        cat_counts[label] = cat_counts.get(label, 0) + 1
        prio_counts[r["priority"]] = prio_counts.get(r["priority"], 0) + 1
        if r.get("hostel_block"):
            block_counts[r["hostel_block"]] = block_counts.get(r["hostel_block"], 0) + 1

    insights = generate_hostel_insights(conn)
    sla_compliant = sum(1 for r in all_rows if not r["is_overdue"])
    sla_rate = round((sla_compliant / total) * 100, 1) if total else 100.0

    return JSONResponse(
        {
            "kpis": {
                "total_complaints": total,
                "pending_complaints": pending,
                "resolved_complaints": resolved,
                "critical_incidents": critical,
                "escalated_complaints": escalated,
                "overdue_complaints": overdue,
                "confidential_complaints": confidential,
                "pending_outpasses": pending_outpasses,
                "active_sos": active_sos,
                "avg_resolution_hours": _avg_resolution_hours(all_rows),
                "sla_compliance_rate": sla_rate,
            },
            "charts": {
                "by_department": dept_stats,
                "by_category": sorted(
                    [{"name": k, "value": v} for k, v in cat_counts.items()],
                    key=lambda x: x["value"],
                    reverse=True,
                ),
                "by_priority": [{"name": p, "value": prio_counts.get(p, 0)} for p in PRIORITIES],
                "by_block": sorted(
                    [{"name": k, "value": v} for k, v in block_counts.items()],
                    key=lambda x: x["name"],
                ),
            },
            "insights": insights,
            "ai_status": get_ai_provider_status(),
            "emergency_contacts": _get_emergency_contacts(conn),
        }
    )


# ==============================================================================
# SETTINGS, SLA, AUDIT LOGS & EXPORT
# ==============================================================================

async def get_sla_policies(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_WARDEN, ROLE_DEPT_ADMIN)
    conn = get_connection()
    rows = rows_to_dicts(conn.execute("SELECT * FROM sla_policies ORDER BY response_hours ASC").fetchall())
    return JSONResponse({"items": rows})


async def update_sla_policy(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_WARDEN)
    body = await read_json(request)
    priority = str(body.get("priority", "")).strip()
    if priority not in PRIORITIES:
        raise HTTPException(status_code=400, detail="Invalid priority.")
    resp_h = float(body.get("response_hours", 4))
    res_h = float(body.get("resolution_hours", 24))
    auto_esc = 1 if body.get("auto_escalate_enabled", True) else 0
    if resp_h <= 0 or res_h <= 0:
        raise HTTPException(status_code=400, detail="SLA hours must be positive numbers.")

    now = utcnow_iso()
    with transaction() as conn:
        conn.execute(
            """
            UPDATE sla_policies
            SET response_hours = ?, resolution_hours = ?, auto_escalate_enabled = ?, updated_by = ?, updated_at = ?
            WHERE priority = ?
            """,
            (resp_h, res_h, auto_esc, user["id"], now, priority),
        )
        write_audit_log(
            conn, user["id"], ROLE_WARDEN, "sla_policy_updated", "sla_policy", priority,
            {"response_hours": resp_h, "resolution_hours": res_h, "auto_escalate_enabled": bool(auto_esc)},
        )
    return JSONResponse({"message": f"Updated SLA policy for {priority}."})


async def trigger_sla_check(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_WARDEN)
    result = run_sla_check_once()
    return JSONResponse({"result": result})


async def update_emergency_contacts(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_WARDEN)
    body = await read_json(request)
    contacts = body.get("contacts")
    if not isinstance(contacts, list) or not contacts:
        raise HTTPException(status_code=400, detail="Contacts must be a non-empty list.")
    cleaned = []
    for c in contacts[:12]:
        if isinstance(c, dict) and c.get("label") and c.get("number"):
            cleaned.append(
                {
                    "label": str(c["label"])[:80],
                    "number": str(c["number"])[:32],
                    "type": "external_manual" if c.get("type") == "external_manual" else "hostel",
                }
            )
    if not cleaned:
        raise HTTPException(status_code=400, detail="No valid contacts provided.")
    now = utcnow_iso()
    with transaction() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO hostel_settings (key, value_json, updated_by, updated_at)
            VALUES ('emergency_contacts', ?, ?, ?)
            """,
            (json.dumps(cleaned, ensure_ascii=False), user["id"], now),
        )
        write_audit_log(conn, user["id"], ROLE_WARDEN, "emergency_contacts_updated", "settings", "emergency_contacts", {"count": len(cleaned)})
    return JSONResponse({"contacts": cleaned})


async def list_audit_logs(request: Request) -> JSONResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_WARDEN)
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT a.*, u.full_name AS actor_name
        FROM audit_logs a
        LEFT JOIN users u ON u.id = a.actor_user_id
        ORDER BY a.created_at DESC
        LIMIT 120
        """
    ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        try:
            d["details"] = json.loads(d.pop("details_json", "{}"))
        except Exception:
            d["details"] = {}
        items.append(d)
    return JSONResponse({"items": items})


async def export_complaints_csv(request: Request) -> StreamingResponse:
    user = get_current_user(request)
    require_roles(user, ROLE_WARDEN)
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT c.ticket_code, c.created_at, u.full_name AS student_name, st.roll_number,
               c.hostel_block, c.floor_number, c.room_number, c.category, c.subcategory,
               c.priority, c.status, d.name AS department_name, c.is_confidential,
               c.is_overdue, c.safety_override_triggered, c.title, c.resolved_at
        FROM complaints c
        JOIN users u ON u.id = c.user_id
        JOIN students st ON st.id = c.student_id
        LEFT JOIN departments d ON d.id = c.assigned_department_id
        ORDER BY c.created_at DESC
        """
    ).fetchall()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Ticket Code", "Created At", "Student", "Roll Number", "Block", "Floor", "Room",
            "Category", "Subcategory", "Priority", "Status", "Department", "Confidential",
            "Overdue", "Safety Override", "Title", "Resolved At",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                sanitize_csv_cell(r["ticket_code"]),
                sanitize_csv_cell(r["created_at"]),
                sanitize_csv_cell(r["student_name"]),
                sanitize_csv_cell(r["roll_number"]),
                sanitize_csv_cell(r["hostel_block"]),
                sanitize_csv_cell(r["floor_number"]),
                sanitize_csv_cell(r["room_number"]),
                sanitize_csv_cell(COMPLAINT_CATEGORIES.get(r["category"], {}).get("label", r["category"])),
                sanitize_csv_cell(r["subcategory"]),
                sanitize_csv_cell(r["priority"]),
                sanitize_csv_cell(r["status"]),
                sanitize_csv_cell(r["department_name"] or ""),
                "Yes" if r["is_confidential"] else "No",
                "Yes" if r["is_overdue"] else "No",
                "Yes" if r["safety_override_triggered"] else "No",
                sanitize_csv_cell(r["title"]),
                sanitize_csv_cell(r["resolved_at"] or ""),
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="hostel_complaints_report.csv"'},
    )


# ==============================================================================
# STATIC SPA FALLBACK (When frontend/dist is built)
# ==============================================================================

async def serve_spa(request: Request) -> Response:
    if not FRONTEND_DIST.exists():
        return JSONResponse(
            {"message": "HostelOS AI Backend API is running. Build frontend or open Vite dev server at http://localhost:5173."}
        )
    req_path = request.path_params.get("path", "")
    candidate = (FRONTEND_DIST / req_path).resolve()
    if req_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
        media_type, _ = mimetypes.guess_type(str(candidate))
        return FileResponse(candidate, media_type=media_type or "application/octet-stream")
    index_file = FRONTEND_DIST / "index.html"
    if index_file.is_file():
        return FileResponse(index_file, media_type="text/html")
    return JSONResponse({"error": "Frontend build not found."}, status_code=404)


# ==============================================================================
# APP LIFESPAN & ROUTING
# ==============================================================================

@asynccontextmanager
async def lifespan(app: Starlette):
    init_db()
    seed_if_empty()
    if IS_VERCEL:
        yield
        return
    stop_event = asyncio.Event()
    task = asyncio.create_task(sla_background_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


routes = [
    Route("/api/health", health_check, methods=["GET"]),
    Route("/api/meta", get_meta, methods=["GET"]),
    # Auth
    Route("/api/auth/login", auth_login, methods=["POST"]),
    Route("/api/auth/register", auth_register, methods=["POST"]),
    Route("/api/auth/logout", auth_logout, methods=["POST"]),
    Route("/api/auth/me", auth_me, methods=["GET"]),
    # AI Preview
    Route("/api/ai/preview", ai_preview, methods=["POST"]),
    # Complaints
    Route("/api/complaints", list_complaints, methods=["GET"]),
    Route("/api/complaints", create_complaint, methods=["POST"]),
    Route("/api/complaints/{id}", get_complaint_detail, methods=["GET"]),
    Route("/api/complaints/{id}/status", update_complaint_status, methods=["PATCH"]),
    Route("/api/complaints/{id}/reply", student_reply_complaint, methods=["POST"]),
    Route("/api/complaints/{id}/reopen", reopen_complaint, methods=["POST"]),
    Route("/api/complaints/{id}/reassign", reassign_complaint, methods=["POST"]),
    Route("/api/complaints/{id}/attachments", upload_complaint_attachment, methods=["POST"]),
    Route("/api/attachments/{id}/download", download_attachment, methods=["GET"]),
    # Incidents / Duplicate Review
    Route("/api/incidents", list_incidents, methods=["GET"]),
    Route("/api/incidents/links/{id}/review", review_incident_link, methods=["POST"]),
    # Outpasses
    Route("/api/outpasses", list_outpasses, methods=["GET"]),
    Route("/api/outpasses", create_outpass, methods=["POST"]),
    Route("/api/outpasses/{id}/review", review_outpass, methods=["POST"]),
    # Emergency SOS
    Route("/api/emergencies", list_emergencies, methods=["GET"]),
    Route("/api/emergencies", trigger_emergency_sos, methods=["POST"]),
    Route("/api/emergencies/{id}/update", update_emergency_status, methods=["PATCH"]),
    Route("/api/emergencies/{id}/cancel", cancel_emergency_sos, methods=["POST"]),
    # Notifications
    Route("/api/notifications", list_notifications, methods=["GET"]),
    Route("/api/notifications/read-all", mark_all_notifications_read, methods=["POST"]),
    Route("/api/notifications/{id}/read", mark_notification_read, methods=["POST"]),
    # Dashboards
    Route("/api/dashboard/student", dashboard_student, methods=["GET"]),
    Route("/api/dashboard/department", dashboard_department, methods=["GET"]),
    Route("/api/dashboard/warden", dashboard_warden, methods=["GET"]),
    # Settings, SLA, Audit, Export
    Route("/api/settings/sla", get_sla_policies, methods=["GET"]),
    Route("/api/settings/sla", update_sla_policy, methods=["PUT"]),
    Route("/api/settings/emergency-contacts", update_emergency_contacts, methods=["PUT"]),
    Route("/api/sla/run-check", trigger_sla_check, methods=["POST"]),
    Route("/api/audit-logs", list_audit_logs, methods=["GET"]),
    Route("/api/reports/export.csv", export_complaints_csv, methods=["GET"]),
    # SPA Fallback
    Route("/{path:path}", serve_spa, methods=["GET"]),
]

middleware = [
    Middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
]

app = Starlette(
    debug=False,
    routes=routes,
    middleware=middleware,
    lifespan=lifespan,
    exception_handlers={HTTPException: http_exception_handler},
)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
