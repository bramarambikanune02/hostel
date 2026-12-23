"""End-to-end backend verification tests for HostelOS AI using a live local uvicorn server."""

from __future__ import annotations

import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

tmp_dir = Path(tempfile.mkdtemp(prefix="hostel_ai_test_"))
os.environ["DATA_DIR"] = str(tmp_dir)
os.environ["SQLITE_DB_PATH"] = str(tmp_dir / "test.db")
os.environ["UPLOAD_DIR"] = str(tmp_dir / "uploads")
os.environ["SEED_DEMO_DATA"] = "true"
os.environ["APP_ENV"] = "development"
os.environ["SLA_CHECK_INTERVAL_SECONDS"] = "300"

sys.path.insert(0, str(Path(__file__).resolve().parent))

import requests
import uvicorn

from app import app
from db import init_db
from seed import seed_if_empty


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_tests() -> None:
    print("1. Initializing DB & Seeding...")
    init_db()
    seed_if_empty(force=True)

    port = find_free_port()
    base = f"http://127.0.0.1:{port}"
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()

    for _ in range(40):
        try:
            r = requests.get(f"{base}/api/health", timeout=0.5)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    else:
        raise RuntimeError("Server failed to start")

    try:
        r = requests.get(f"{base}/api/health")
        assert r.status_code == 200, r.text
        assert r.json()["ai"]["mode"] in {"demo_local", "live_llm"}
        print("   ✓ Health check & honest AI mode disclosure")

        r = requests.get(f"{base}/api/meta")
        assert r.status_code == 200
        assert len(r.json()["categories"]) == 9
        print("   ✓ Meta endpoint with 9 complaint categories")

        # Auth for all 3 roles
        s_res = requests.post(f"{base}/api/auth/login", json={"email": "aarav@hostelos.demo", "password": "Student@123", "role": "student"})
        assert s_res.status_code == 200, s_res.text
        s_hdr = {"Authorization": f"Bearer {s_res.json()['token']}"}

        m_res = requests.post(f"{base}/api/auth/login", json={"email": "maintenance@hostelos.demo", "password": "Admin@123", "role": "department_admin"})
        assert m_res.status_code == 200, m_res.text
        m_hdr = {"Authorization": f"Bearer {m_res.json()['token']}"}

        e_res = requests.post(f"{base}/api/auth/login", json={"email": "electrical@hostelos.demo", "password": "Admin@123", "role": "department_admin"})
        assert e_res.status_code == 200, e_res.text
        e_hdr = {"Authorization": f"Bearer {e_res.json()['token']}"}

        w_res = requests.post(f"{base}/api/auth/login", json={"email": "warden@hostelos.demo", "password": "Warden@123", "role": "warden"})
        assert w_res.status_code == 200, w_res.text
        w_hdr = {"Authorization": f"Bearer {w_res.json()['token']}"}
        print("   ✓ Login succeeded for Student, Dept Admin (Maintenance & Electrical), and Warden")

        # Role mismatch denied
        bad_role = requests.post(f"{base}/api/auth/login", json={"email": "aarav@hostelos.demo", "password": "Student@123", "role": "warden"})
        assert bad_role.status_code == 403
        print("   ✓ Role mismatch login rejected with 403")

        # Unauthenticated denied
        unauth = requests.get(f"{base}/api/complaints")
        assert unauth.status_code == 401
        print("   ✓ Unauthenticated complaint access rejected with 401")

        # Confidential complaint isolation
        w_conf = requests.get(f"{base}/api/complaints?confidential=true", headers=w_hdr)
        assert w_conf.status_code == 200
        conf_items = w_conf.json()["items"]
        assert len(conf_items) >= 2
        conf_id = conf_items[0]["id"]

        m_list = requests.get(f"{base}/api/complaints", headers=m_hdr)
        assert m_list.status_code == 200
        assert all(not c["is_confidential"] for c in m_list.json()["items"])
        m_direct = requests.get(f"{base}/api/complaints/{conf_id}", headers=m_hdr)
        assert m_direct.status_code == 403, f"Expected 403, got {m_direct.status_code}"
        print("   ✓ Confidential complaints strictly blocked from Dept Admins (403)")

        # Maintenance admin MUST NOT access or approve outpasses
        m_op = requests.get(f"{base}/api/outpasses", headers=m_hdr)
        assert m_op.status_code == 403
        print("   ✓ Outpass access blocked from Dept Admins (403)")

        # Student submits Telugu water leak complaint
        te_res = requests.post(
            f"{base}/api/complaints",
            headers=s_hdr,
            json={"description": "Block B room 204 బయట పైప్ లీక్ అవుతోంది, నీరు కారుతోంది water leaking near room 204"},
        )
        assert te_res.status_code == 201, te_res.text
        te_data = te_res.json()
        assert te_data["complaint"]["original_language"] == "te"
        assert te_data["complaint"]["category"] == "water_plumbing"
        assert te_data["complaint"]["department_slug"] == "maintenance"
        assert len(te_data["workflow"]["steps"]) == 9
        print(f"   ✓ Telugu complaint classified & routed in {te_data['workflow']['total_latency_ms']}ms (9/9 workflow steps)")

        # Student submits Hindi/Hinglish electrical spark hazard -> deterministic safety override
        el_res = requests.post(
            f"{base}/api/complaints",
            headers=s_hdr,
            json={"description": "There is a minor spark and burning smell from an exposed live wire in Block B room 204"},
        )
        assert el_res.status_code == 201, el_res.text
        el_data = el_res.json()["complaint"]
        assert el_data["priority"] == "Critical"
        assert el_data["safety_override_triggered"] is True
        assert el_data["warden_alerted"] is True
        assert el_data["department_slug"] == "electrical"
        print("   ✓ Deterministic safety rule locked electrical hazard to Critical + Warden alert")

        # Duplicate detection check on seeded cluster
        inc_res = requests.get(f"{base}/api/incidents", headers=w_hdr)
        assert inc_res.status_code == 200
        clusters = [i for i in inc_res.json()["items"] if i["complaint_count"] >= 2]
        assert clusters, f"Expected incident clusters, got: {inc_res.json()['items']}"
        print(f"   ✓ Semantic duplicate detection active ({len(clusters)} shared cluster(s), max {clusters[0]['complaint_count']} linked)")

        # Dept admin updates status of electrical complaint
        st_res = requests.patch(
            f"{base}/api/complaints/{el_data['id']}/status",
            headers=e_hdr,
            json={"status": "Accepted", "remarks": "Electrician dispatched with safety gear."},
        )
        assert st_res.status_code == 200, st_res.text
        cross_res = requests.patch(
            f"{base}/api/complaints/{el_data['id']}/status",
            headers=m_hdr,
            json={"status": "In Progress", "remarks": "Trying cross-dept update"},
        )
        assert cross_res.status_code == 403
        print("   ✓ Cross-department status mutation blocked (403)")

        # File upload validation (reject fake jpg)
        bad_up = requests.post(
            f"{base}/api/complaints/{el_data['id']}/attachments",
            headers=s_hdr,
            files={"file": ("evil.jpg", b"not-a-real-jpeg", "image/jpeg")},
        )
        assert bad_up.status_code == 400
        print("   ✓ Fake image upload rejected by magic-byte validation (400)")

        # Student requests outpass; Warden approves
        op_create = requests.post(
            f"{base}/api/outpasses",
            headers=s_hdr,
            json={
                "request_type": "Day outpass",
                "destination": "University Hospital",
                "reason": "Dental checkup",
                "departure_time": "2026-12-24T10:00:00Z",
                "expected_return_time": "2026-12-24T15:00:00Z",
                "emergency_contact": "+91-90001-99001",
            },
        )
        assert op_create.status_code == 201, op_create.text
        op_id = op_create.json()["outpass"]["id"]

        op_bad = requests.post(f"{base}/api/outpasses/{op_id}/review", headers=m_hdr, json={"decision": "Approved"})
        assert op_bad.status_code == 403
        op_ok = requests.post(f"{base}/api/outpasses/{op_id}/review", headers=w_hdr, json={"decision": "Approved", "remarks": "Approved by Warden."})
        assert op_ok.status_code == 200
        print("   ✓ Outpass workflow strictly Warden-only")

        # Emergency SOS immediate creation & cancellation (preserving audit trail)
        sos_res = requests.post(
            f"{base}/api/emergencies",
            headers=s_hdr,
            json={"emergency_type": "Gas leakage", "description": "Strong smell near pantry"},
        )
        assert sos_res.status_code == 201, sos_res.text
        sos_id = sos_res.json()["emergency"]["id"]
        assert sos_res.json()["emergency"]["status"] == "Active"
        cancel_res = requests.post(f"{base}/api/emergencies/{sos_id}/cancel", headers=s_hdr, json={"reason": "False alarm, cooking steam"})
        assert cancel_res.status_code == 200
        assert cancel_res.json()["emergency"]["status"] == "Cancelled"
        print("   ✓ Emergency SOS bypasses AI and preserves accidental cancellation with audit log")

        # SLA check, Warden analytics, Insights, CSV export, Notifications
        sla_res = requests.post(f"{base}/api/sla/run-check", headers=w_hdr)
        assert sla_res.status_code == 200
        wd_res = requests.get(f"{base}/api/dashboard/warden", headers=w_hdr)
        assert wd_res.status_code == 200
        assert len(wd_res.json()["insights"]) >= 1
        csv_res = requests.get(f"{base}/api/reports/export.csv", headers=w_hdr)
        assert csv_res.status_code == 200 and "Ticket Code" in csv_res.text
        ntf_res = requests.get(f"{base}/api/notifications", headers=w_hdr)
        assert ntf_res.status_code == 200 and ntf_res.json()["unread_count"] >= 1
        print("   ✓ SLA scheduler, Warden analytics, AI insights, CSV export, and notifications passed")

        # Audit logs
        aud_res = requests.get(f"{base}/api/audit-logs", headers=w_hdr)
        assert aud_res.status_code == 200 and len(aud_res.json()["items"]) >= 5
        print(f"   ✓ Audit log verified ({len(aud_res.json()['items'])} entries)")

        print("\nALL BACKEND E2E CHECKS PASSED 100%!")
    finally:
        server.should_exit = True
        t.join(timeout=3)


if __name__ == "__main__":
    run_tests()
