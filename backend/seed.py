"""Development-only demo data seeder.

Guard: never executes automatically when APP_ENV=production unless SEED_DEMO_DATA=true.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

from agent_workflow import WorkflowState, run_complaint_workflow
from config import DEFAULT_EMERGENCY_CONTACTS, DEPARTMENTS, SEED_DEMO_DATA
from db import get_connection, init_db, new_id, transaction, utcnow_iso, write_audit_log
from notifications import notify_users
from security import hash_password


def _iso_offset(hours: float = 0, days: float = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours, days=days)).replace(microsecond=0).isoformat()


def seed_if_empty(force: bool = False) -> bool:
    """Seed core config tables always; seed demo users/records only in development mode."""
    init_db()
    now = utcnow_iso()

    # Always ensure departments, SLA policies, and emergency contacts exist
    with transaction() as conn:
        for dept in DEPARTMENTS:
            existing = conn.execute("SELECT id FROM departments WHERE slug = ?", (dept["slug"],)).fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO departments (id, slug, name, short_name, description, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (new_id("dep"), dept["slug"], dept["name"], dept["short_name"], dept["description"], now),
                )

        default_slas = [
            ("Low", 12.0, 48.0, 0.75, 1),
            ("Medium", 6.0, 24.0, 0.75, 1),
            ("High", 2.0, 8.0, 0.75, 1),
            ("Critical", 0.5, 2.0, 0.75, 1),
        ]
        for prio, resp_h, res_h, warn_r, auto_esc in default_slas:
            conn.execute(
                """
                INSERT OR IGNORE INTO sla_policies (
                    id, priority, response_hours, resolution_hours, warning_ratio, auto_escalate_enabled, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (new_id("sla"), prio, resp_h, res_h, warn_r, auto_esc, now),
            )

        conn.execute(
            """
            INSERT OR IGNORE INTO hostel_settings (key, value_json, updated_at)
            VALUES ('emergency_contacts', ?, ?)
            """,
            (json.dumps(DEFAULT_EMERGENCY_CONTACTS, ensure_ascii=False), now),
        )

    if not SEED_DEMO_DATA and not force:
        return False

    conn = get_connection()
    if conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"] > 0 and not force:
        return False

    print("[seed] Populating development demo data...")
    with transaction() as conn:
        dept_map = {r["slug"]: r["id"] for r in conn.execute("SELECT id, slug FROM departments").fetchall()}

        # Warden
        warden_uid = new_id("usr")
        conn.execute(
            """
            INSERT OR IGNORE INTO users (id, email, full_name, phone, role, department_id, password_hash, is_active, preferred_language, created_at, updated_at)
            VALUES (?, 'warden@hostelos.demo', 'Dr. Meenakshi Sundaram', '+91-98480-10001', 'warden', ?, ?, 1, 'en', ?, ?)
            """,
            (warden_uid, dept_map["warden_office"], hash_password("Warden@123"), now, now),
        )

        # 6 Department Admins
        admins = [
            ("maintenance@hostelos.demo", "Rajesh Kumar", "+91-98480-20001", "maintenance"),
            ("housekeeping@hostelos.demo", "Sunita Devi", "+91-98480-20002", "housekeeping"),
            ("mess@hostelos.demo", "Prakash Reddy", "+91-98480-20003", "mess"),
            ("it@hostelos.demo", "Sneha Iyer", "+91-98480-20004", "it_network"),
            ("electrical@hostelos.demo", "Manoj Sharma", "+91-98480-20005", "electrical"),
            ("security@hostelos.demo", "Inspector Vikram Rao", "+91-98480-20006", "security"),
        ]
        admin_pw = hash_password("Admin@123")
        for email, full_name, phone, slug in admins:
            conn.execute(
                """
                INSERT OR IGNORE INTO users (id, email, full_name, phone, role, department_id, password_hash, is_active, preferred_language, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'department_admin', ?, ?, 1, 'en', ?, ?)
                """,
                (new_id("usr"), email, full_name, phone, dept_map[slug], admin_pw, now, now),
            )

        # 5 Students across Blocks A, B, C
        students_spec = [
            ("aarav@hostelos.demo", "Aarav Patel", "+91-90001-11001", "23CS104", "Block B", "2", "204", 2, "Suresh Patel", "+91-90001-99001", "en"),
            ("ananya@hostelos.demo", "Ananya Rao", "+91-90001-11002", "23EC218", "Block B", "2", "206", 2, "Lakshmi Rao", "+91-90001-99002", "te"),
            ("rohan@hostelos.demo", "Rohan Verma", "+91-90001-11003", "22ME089", "Block B", "2", "208", 3, "Amit Verma", "+91-90001-99003", "hi"),
            ("kavya@hostelos.demo", "Kavya Nair", "+91-90001-11004", "24CS015", "Block A", "1", "105", 1, "Radha Nair", "+91-90001-99004", "en"),
            ("vikram@hostelos.demo", "Vikram Singh", "+91-90001-11005", "22IT142", "Block C", "3", "312", 3, "Harish Singh", "+91-90001-99005", "hi"),
        ]
        student_pw = hash_password("Student@123")
        student_refs = {}
        for email, full_name, phone, roll, block, floor, room, yr, gname, gphone, lang in students_spec:
            uid = new_id("usr")
            sid = new_id("stu")
            conn.execute(
                """
                INSERT OR IGNORE INTO users (id, email, full_name, phone, role, department_id, password_hash, is_active, preferred_language, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'student', NULL, ?, 1, ?, ?, ?)
                """,
                (uid, email, full_name, phone, student_pw, lang, now, now),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO students (id, user_id, roll_number, hostel_block, floor_number, room_number, year_of_study, guardian_name, guardian_phone, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sid, uid, roll, block, floor, room, yr, gname, gphone, now),
            )
            student_refs[email] = {"user_id": uid, "student_id": sid, "block": block, "floor": floor, "room": room, "name": full_name}

    # Run realistic complaints through the REAL 9-step Agentic Workflow!
    demo_complaints = [
        # Duplicate Cluster (3 students reporting Block B Floor 2 water leakage!)
        {
            "email": "aarav@hostelos.demo",
            "title": "Water leaking near room 204",
            "description": "Water is leaking heavily from the corridor pipe near room 204 in Block B second floor since this morning.",
            "ticket_code": "HST-1001",
            "age_hours": -5.5,
            "post_status": "In Progress",
            "remarks": "Plumbing team inspected riser pipe; awaiting replacement elbow joint.",
        },
        {
            "email": "ananya@hostelos.demo",
            "title": "Pipe leakage outside 204",
            "description": "There is a pipe leakage outside room 204 in Block B 2nd floor and water is spreading outside my door.",
            "ticket_code": "HST-1002",
            "age_hours": -4.0,
            "post_status": "Accepted",
            "remarks": "Linked with existing Block B floor 2 riser leak maintenance ticket.",
        },
        {
            "email": "rohan@hostelos.demo",
            "title": "Water collecting in Block B 2nd floor corridor",
            "description": "Water is collecting near the second-floor corridor in Block B outside room 204 and 206, very slippery.",
            "ticket_code": "HST-1003",
            "age_hours": -3.2,
            "post_status": "Assigned",
            "remarks": "",
        },
        # Critical Electrical Safety Override
        {
            "email": "kavya@hostelos.demo",
            "title": "Sparks from switchboard near study desk",
            "description": "There are exposed electrical wires and sparks with a burning smell coming from the switchboard in Block A room 105.",
            "ticket_code": "HST-1004",
            "age_hours": -1.5,
            "post_status": "In Progress",
            "remarks": "MCB isolated immediately by electrician; rewiring switchboard now.",
        },
        # Washing machine (overdue example!)
        {
            "email": "vikram@hostelos.demo",
            "title": "Washing machine not draining water",
            "description": "Ground floor Block C washing machine #2 water is not draining after wash cycle and clothes are wet inside.",
            "ticket_code": "HST-1005",
            "age_hours": -32.0,
            "post_status": "Escalated",
            "overdue": True,
            "escalation_reason": "Automatically escalated: exceeded Medium SLA resolution deadline.",
            "remarks": "Technician visit delayed due to spare drain pump.",
        },
        # Mess & Food (high priority insect hazard)
        {
            "email": "aarav@hostelos.demo",
            "title": "Insects found in dinner sambar",
            "description": "Two students noticed insects in the mess sambar during tonight's dinner service. Immediate hygiene check needed.",
            "ticket_code": "HST-1006",
            "age_hours": -10.5,
            "post_status": "Escalated",
            "overdue": True,
            "escalation_reason": "Automatically escalated: exceeded High SLA resolution deadline.",
            "remarks": "Batch discarded immediately; kitchen inspection report pending.",
        },
        # Housekeeping (resolved example)
        {
            "email": "ananya@hostelos.demo",
            "title": "బాత్రూమ్ శుభ్రం చేయలేదు (Bathroom not cleaned)",
            "description": "Block B 2nd floor bathroom not cleaned for two days and mosquitoes are increasing.",
            "ticket_code": "HST-1007",
            "age_hours": -28.0,
            "post_status": "Resolved",
            "resolved_hours": -18.0,
            "remarks": "Deep-cleaned bathroom and completed evening fogging across Floor 2.",
        },
        # Wi-Fi (Hindi / Hinglish example)
        {
            "email": "rohan@hostelos.demo",
            "title": "Block B room 208 mein wifi nahi chal raha",
            "description": "Mere room 208 Block B mein wifi frequent disconnect ho raha hai aur internet speed bahut slow hai.",
            "ticket_code": "HST-1008",
            "age_hours": -6.0,
            "post_status": "Waiting for Information",
            "waiting_info_prompt": "Please share your device MAC address and whether the issue affects both 2.4GHz and 5GHz bands.",
            "remarks": "Requested signal diagnostics from student.",
        },
        # Confidential personal & roommate complaint (strictly Warden-only!)
        {
            "email": "kavya@hostelos.demo",
            "title": "Confidential: Uncomfortable and bullying by senior",
            "description": "I am feeling unsafe because a senior student has been repeatedly bullying and threatening me near the Block A staircase. Please keep this confidential.",
            "ticket_code": "HST-1009",
            "age_hours": -2.5,
            "post_status": "Assigned",
            "confidential": True,
            "remarks": "",
        },
        # Confidential room change request
        {
            "email": "ananya@hostelos.demo",
            "title": "Confidential room change request",
            "description": "Requesting a room change due to privacy concerns and late-night disturbance with my current roommate.",
            "ticket_code": "HST-1010",
            "age_hours": -14.0,
            "post_status": "Accepted",
            "confidential": True,
            "remarks": "Warden office scheduled a private meeting tomorrow at 11:00 AM.",
        },
        # Other -> Security
        {
            "email": "vikram@hostelos.demo",
            "title": "Loud noise after midnight near Block C terrace",
            "description": "Repeated loud noise complaints after 12:30 AM near Block C 3rd floor corridor disturbing exam preparation.",
            "ticket_code": "HST-1011",
            "age_hours": -20.0,
            "post_status": "Resolved",
            "resolved_hours": -15.5,
            "remarks": "Security patrol intervened and reminded residents of quiet hours.",
        },
        # Other -> Lift
        {
            "email": "aarav@hostelos.demo",
            "title": "Block B lift jerking between floors",
            "description": "The right-side lift in Block B makes a loud sound and jerks when stopping at the 2nd floor.",
            "ticket_code": "HST-1012",
            "age_hours": -18.0,
            "post_status": "Resolved",
            "resolved_hours": -11.0,
            "remarks": "Lift vendor serviced leveling sensor and cleared for safe operation.",
        },
        # Electricity -> Fan not working (normal)
        {
            "email": "rohan@hostelos.demo",
            "title": "Ceiling fan regulator broken",
            "description": "The ceiling fan in Block B room 208 is not working properly; regulator only spins on speed 1.",
            "ticket_code": "HST-1013",
            "age_hours": -40.0,
            "post_status": "Closed",
            "resolved_hours": -30.0,
            "remarks": "Replaced capacitor and wall regulator.",
        },
    ]

    for item in demo_complaints:
        stu = student_refs[item["email"]]
        cid = new_id("cmp")
        created_at = _iso_offset(hours=item["age_hours"])
        with transaction() as conn:
            conn.execute(
                """
                INSERT INTO complaints (
                    id, ticket_code, student_id, user_id, title, description,
                    category, status, hostel_block, floor_number, room_number,
                    is_confidential, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'other', 'Submitted', ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    item["ticket_code"],
                    stu["student_id"],
                    stu["user_id"],
                    item["title"],
                    item["description"],
                    stu["block"],
                    stu["floor"],
                    stu["room"],
                    1 if item.get("confidential") else 0,
                    created_at,
                    created_at,
                ),
            )
            state = WorkflowState(
                complaint_id=cid,
                ticket_code=item["ticket_code"],
                student_id=stu["student_id"],
                user_id=stu["user_id"],
                title=item["title"],
                description=item["description"],
                student_block=stu["block"],
                student_floor=stu["floor"],
                student_room=stu["room"],
                explicit_confidential=bool(item.get("confidential")),
            )
            run_complaint_workflow(conn, state)

            # Adjust timestamps & statuses for realistic history/SLA analytics
            resolved_at = _iso_offset(hours=item["resolved_hours"]) if item.get("resolved_hours") is not None else None
            closed_at = _iso_offset(hours=item["resolved_hours"] + 4) if item["post_status"] == "Closed" and item.get("resolved_hours") is not None else None
            sla_res_due = _iso_offset(hours=item["age_hours"] + (2 if state.analysis["final_priority"] == "Critical" else 8 if state.analysis["final_priority"] == "High" else 24))
            sla_resp_due = _iso_offset(hours=item["age_hours"] + (0.5 if state.analysis["final_priority"] == "Critical" else 2 if state.analysis["final_priority"] == "High" else 6))

            conn.execute(
                """
                UPDATE complaints
                SET status = ?,
                    created_at = ?,
                    updated_at = ?,
                    sla_response_due_at = ?,
                    sla_resolution_due_at = ?,
                    is_overdue = ?,
                    escalated_at = ?,
                    escalation_reason = ?,
                    resolved_at = ?,
                    closed_at = ?,
                    first_responded_at = ?,
                    last_remarks = ?,
                    waiting_info_prompt = ?
                WHERE id = ?
                """,
                (
                    item["post_status"],
                    created_at,
                    resolved_at or now,
                    sla_resp_due,
                    sla_res_due,
                    1 if item.get("overdue") else 0,
                    _iso_offset(hours=-1.0) if item["post_status"] == "Escalated" else None,
                    item.get("escalation_reason", ""),
                    resolved_at,
                    closed_at,
                    _iso_offset(hours=item["age_hours"] + 1.0) if item["post_status"] != "Assigned" else None,
                    item.get("remarks", ""),
                    item.get("waiting_info_prompt", ""),
                    cid,
                ),
            )
            if item["post_status"] != "Assigned":
                conn.execute(
                    """
                    INSERT INTO complaint_status_history (
                        id, complaint_id, from_status, to_status, changed_by_user_id, changed_by_role, note, source, created_at
                    )
                    VALUES (?, ?, 'Assigned', ?, NULL, 'system', ?, 'seed', ?)
                    """,
                    (
                        new_id("csh"),
                        cid,
                        item["post_status"],
                        item.get("remarks") or item.get("escalation_reason") or f"Status updated to {item['post_status']}.",
                        resolved_at or _iso_offset(hours=item["age_hours"] + 1.5),
                    ),
                )

    # Seed Outpass Requests, Emergency SOS Incidents, and welcome audit
    with transaction() as conn:
        warden_row = conn.execute("SELECT id FROM users WHERE role = 'warden' LIMIT 1").fetchone()
        warden_uid = warden_row["id"] if warden_row else None

        outpasses = [
            ("OP-2041", "aarav@hostelos.demo", "Day outpass", "City Central Library", "Reference book borrowing for mini-project", _iso_offset(hours=4), _iso_offset(hours=10), "+91-90001-99001", "Pending", None, ""),
            ("OP-2042", "kavya@hostelos.demo", "Overnight leave", "Home — Hyderabad", "Sister's convocation ceremony", _iso_offset(days=1), _iso_offset(days=2, hours=18), "+91-90001-99004", "Pending", None, ""),
            ("OP-2043", "rohan@hostelos.demo", "Emergency leave", "Metro Hospital", "Accompanying cousin for checkup", _iso_offset(hours=-2), _iso_offset(hours=6), "+91-90001-99003", "Approved", warden_uid, "Approved immediately; carry student ID card."),
            ("OP-2044", "vikram@hostelos.demo", "Return-time extension", "Tech Park Hackathon Venue", "Hackathon demo slot extended till 10:30 PM", _iso_offset(days=-1), _iso_offset(days=-1, hours=4), "+91-90001-99005", "Rejected", warden_uid, "Event letter not attached. Please submit faculty confirmation."),
        ]
        for code, email, rtype, dest, reason, dep, ret, contact, status, rev_by, remarks in outpasses:
            stu = student_refs[email]
            conn.execute(
                """
                INSERT OR IGNORE INTO outpass_requests (
                    id, request_code, student_id, user_id, request_type, destination, reason,
                    departure_time, expected_return_time, emergency_contact, status,
                    reviewed_by_user_id, reviewer_remarks, reviewed_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id("opr"), code, stu["student_id"], stu["user_id"], rtype, dest, reason,
                    dep, ret, contact, status, rev_by, remarks, now if rev_by else None, _iso_offset(hours=-6), now,
                ),
            )

        # Emergency SOS examples
        emergencies = [
            (
                "SOS-901", "kavya@hostelos.demo", "Exposed live wires or electrical sparks",
                "Visible sparking from main floor junction box near Block A 1st floor water cooler.",
                "Block A", "1", "105", "Near Block A 1st Floor staircase", "Acknowledged",
                warden_uid, _iso_offset(hours=-0.8), "Electrical Supervisor & Security dispatched with insulated kit.",
                None, None, None, "",
            ),
            (
                "SOS-902", "vikram@hostelos.demo", "Lift trapping",
                "Lift door momentarily stuck on 2nd floor; exited safely after 3 minutes.",
                "Block C", "2", "312", "Block C main elevator", "Resolved",
                warden_uid, _iso_offset(days=-1, hours=-2), "Maintenance reset door interlock and cleared elevator.",
                warden_uid, _iso_offset(days=-1, hours=-1), None, "",
            ),
            (
                "SOS-903", "rohan@hostelos.demo", "Fire or smoke",
                "False alarm — triggered accidentally while opening dashboard in pocket.",
                "Block B", "2", "208", "Block B Room 208", "Cancelled",
                warden_uid, _iso_offset(days=-2), "Verified via phone call; student safe. Preserved for audit trail without penalty.",
                None, None, _iso_offset(days=-2, hours=0.05), "Accidental pocket activation — no danger present.",
            ),
        ]
        for (
            code, email, etype, desc, blk, flr, rm, loc_det, status,
            ack_by, ack_at, rnotes, res_by, res_at, cancel_at, cancel_reason
        ) in emergencies:
            stu = student_refs[email]
            conn.execute(
                """
                INSERT OR IGNORE INTO emergency_incidents (
                    id, incident_code, student_id, user_id, emergency_type, description,
                    hostel_block, floor_number, room_number, location_details, status,
                    acknowledged_by_user_id, acknowledged_at, responder_notes,
                    resolved_by_user_id, resolved_at, cancelled_at, cancellation_reason,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id("sos"), code, stu["student_id"], stu["user_id"], etype, desc,
                    blk, flr, rm, loc_det, status, ack_by, ack_at, rnotes,
                    res_by, res_at, cancel_at, cancel_reason,
                    ack_at or now, now,
                ),
            )

        if warden_uid:
            notify_users(
                conn,
                [warden_uid],
                title="Active SOS Acknowledged: SOS-901",
                message="Block A 1st Floor electrical sparking incident requires resolution sign-off.",
                notification_type="emergency_sos",
                severity="critical",
                entity_type="emergency",
                entity_id="SOS-901",
            )
            write_audit_log(
                conn,
                actor_user_id=warden_uid,
                actor_role="warden",
                action="demo_seed_initialized",
                entity_type="system",
                entity_id="seed",
                details={"note": "Development demo seed loaded with 13 complaints, 4 outpasses, and 3 SOS records."},
            )

    print("[seed] Demo data ready.")
    return True


if __name__ == "__main__":
    seed_if_empty(force=os.getenv("FORCE_SEED", "false").lower() == "true")
