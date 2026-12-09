import json
import sqlite3
from datetime import date, timedelta
from unittest.mock import patch

import bcrypt
import pytest
from fastapi.testclient import TestClient

import database.db_connection as db_conn
from backend.server import app
from backend.workforce_agent import analyze_branch_workload
from database.create_auth_tables import create_auth_tables
from database.create_tables import create_tables
from database.migrate_four_roles_hierarchy import migrate_database as run_hierarchy_migration
from database.migrate_module4_workforce import run_migration as run_module4_migration


@pytest.fixture()
def isolated_client(tmp_path, monkeypatch):
    test_db = tmp_path / "test_module4_security.db"

    def _get_test_connection():
        conn = sqlite3.connect(str(test_db))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    monkeypatch.setattr(db_conn, "get_connection", _get_test_connection)
    for mod_path in [
        "backend.server",
        "backend.security",
        "backend.routes_auth",
        "backend.routes_workforce",
        "backend.services.notification_service",
        "database.create_tables",
        "database.create_auth_tables",
        "database.migrate_four_roles_hierarchy",
        "database.migrate_module4_workforce",
    ]:
        try:
            mod = __import__(mod_path, fromlist=["get_connection"])
            if hasattr(mod, "get_connection"):
                monkeypatch.setattr(mod, "get_connection", _get_test_connection)
        except Exception:
            pass

    create_tables()
    create_auth_tables()

    init_conn = _get_test_connection()
    for bid, bname, city in [
        (1, "Mumbai", "Mumbai"),
        (2, "Pune", "Pune"),
        (3, "Hyderabad", "Hyderabad"),
        (4, "Nagpur", "Nagpur"),
        (5, "Bengaluru", "Bengaluru"),
    ]:
        init_conn.execute(
            "INSERT OR IGNORE INTO branches (branch_id, branch_name, city) VALUES (?, ?, ?)",
            (bid, bname, city),
        )
    init_conn.commit()
    init_conn.close()

    run_hierarchy_migration()
    run_module4_migration()

    conn = _get_test_connection()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS revoked_tokens (
            jti TEXT PRIMARY KEY,
            user_id INTEGER,
            revoked_at TEXT DEFAULT CURRENT_TIMESTAMP,
            expires_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS notifications (
            notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            category TEXT DEFAULT 'General',
            priority TEXT DEFAULT 'Medium',
            target_role TEXT DEFAULT 'All',
            user_id INTEGER,
            franchise_id INTEGER,
            branch_id INTEGER,
            action_route TEXT,
            related_record_type TEXT,
            related_record_id INTEGER,
            idempotency_key TEXT UNIQUE,
            is_read INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS activity_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            user_email TEXT,
            role TEXT,
            action TEXT NOT NULL,
            resource_type TEXT,
            resource_id TEXT,
            franchise_id INTEGER,
            branch_id INTEGER,
            ip_address TEXT,
            outcome TEXT DEFAULT 'SUCCESS',
            details TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    conn.execute("UPDATE users SET is_active = 0 WHERE id IN (1, 2, 3, 4)")

    pwd_hash = bcrypt.hashpw(b"Test@123", bcrypt.gensalt()).decode("utf-8")
    conn.execute("INSERT OR IGNORE INTO franchises (franchise_id, franchise_name, code) VALUES (1, 'West Coast Tours', 'WCT-01')")
    conn.execute("INSERT OR IGNORE INTO franchises (franchise_id, franchise_name, code) VALUES (2, 'Deccan Holidays', 'DCH-02')")
    conn.execute("INSERT OR IGNORE INTO branches (branch_id, franchise_id, branch_name, city) VALUES (1, 1, 'Mumbai', 'Mumbai')")
    conn.execute("INSERT OR IGNORE INTO branches (branch_id, franchise_id, branch_name, city) VALUES (2, 1, 'Pune', 'Pune')")
    conn.execute("INSERT OR IGNORE INTO branches (branch_id, franchise_id, branch_name, city) VALUES (3, 2, 'Jaipur', 'Jaipur')")

    users = [
        (101, "owner1@test.demo", pwd_hash, "Owner One", "9000000001", "Franchise Owner", "Owner", 1, None, None, "Mumbai", 1),
        (102, "mgr_mum@test.demo", pwd_hash, "Mumbai Manager", "9000000002", "Branch Manager", "Manager", 1, 1, "Mumbai", "Mumbai", 1),
        (103, "mgr_pun@test.demo", pwd_hash, "Pune Manager", "9000000003", "Branch Manager", "Manager", 1, 2, "Pune", "Pune", 1),
        (104, "staff_mum@test.demo", pwd_hash, "Mumbai Staff", "9000000004", "Staff", "Consultant", 1, 1, "Mumbai", "Mumbai", 1),
        (105, "staff_pun@test.demo", pwd_hash, "Pune Staff", "9000000005", "Staff", "Consultant", 1, 2, "Pune", "Pune", 1),
        (106, "mgr_jai@test.demo", pwd_hash, "Jaipur Manager", "9000000006", "Branch Manager", "Manager", 2, 3, "Jaipur", "Jaipur", 1),
    ]
    for u in users:
        conn.execute(
            """
            INSERT OR REPLACE INTO users
                (id, email, password_hash, full_name, phone, role, title, franchise_id, branch_id, branch_name, city, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            u,
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO staff_profiles (user_id, employee_code, department, shift_timing, leave_balance, productivity_score)
            VALUES (?, ?, 'Operations', '09:30 AM - 06:30 PM', 15, 90)
            """,
            (u[0], f"EMP-{u[0]}"),
        )
    conn.commit()
    conn.close()

    with TestClient(app) as client:
        yield client, _get_test_connection


def _login(client: TestClient, email: str) -> dict:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": "Test@123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_1_unauthenticated_and_invalid_token_denied(isolated_client):
    client, _ = isolated_client
    assert client.get("/api/v1/workforce/staff").status_code == 401
    assert client.get("/api/v1/workforce/leaves").status_code == 401
    assert client.get("/api/v1/workforce/staff", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401


def test_2_staff_self_isolation_and_leave_approval_blocked(isolated_client):
    client, _ = isolated_client
    staff_mum = _login(client, "staff_mum@test.demo")
    staff_pun = _login(client, "staff_pun@test.demo")

    staff_res = client.get("/api/v1/workforce/staff", headers=staff_mum)
    assert staff_res.status_code == 200
    ids = [s["id"] for s in staff_res.json()["staff"]]
    assert ids == [104]

    today = date.today().isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    create_res = client.post(
        "/api/v1/workforce/leaves",
        headers=staff_mum,
        json={"leave_type": "Casual Leave", "start_date": today, "end_date": tomorrow, "reason": "Family event"},
    )
    assert create_res.status_code == 200
    leave_id = create_res.json()["leave_id"]

    pun_leaves = client.get("/api/v1/workforce/leaves", headers=staff_pun).json()["leaves"]
    assert all(lv["leave_id"] != leave_id for lv in pun_leaves)

    deny_res = client.put(
        f"/api/v1/workforce/leaves/{leave_id}/review",
        headers=staff_mum,
        json={"decision": "Approved"},
    )
    assert deny_res.status_code == 403

    assert client.post("/api/v1/workforce/agent/analyze", headers=staff_mum).status_code == 403


def test_3_cross_branch_and_cross_franchise_isolation(isolated_client):
    client, _ = isolated_client
    staff_mum = _login(client, "staff_mum@test.demo")
    mgr_mum = _login(client, "mgr_mum@test.demo")
    mgr_pun = _login(client, "mgr_pun@test.demo")
    mgr_jai = _login(client, "mgr_jai@test.demo")

    today = date.today().isoformat()
    leave_res = client.post(
        "/api/v1/workforce/leaves",
        headers=staff_mum,
        json={"leave_type": "Sick Leave", "start_date": today, "end_date": today, "reason": "Fever"},
    )
    leave_id = leave_res.json()["leave_id"]

    assert client.put(f"/api/v1/workforce/leaves/{leave_id}/review", headers=mgr_pun, json={"decision": "Approved"}).status_code == 403
    assert client.put(f"/api/v1/workforce/leaves/{leave_id}/review", headers=mgr_jai, json={"decision": "Approved"}).status_code == 403

    assert client.get("/api/v1/workforce/staff?branch_id=1", headers=mgr_pun).status_code == 403
    assert client.post("/api/v1/workforce/agent/analyze?branch_id=1", headers=mgr_pun).status_code == 403

    ok_res = client.put(f"/api/v1/workforce/leaves/{leave_id}/review", headers=mgr_mum, json={"decision": "Approved"})
    assert ok_res.status_code == 200
    assert ok_res.json()["leave"]["status"] == "Approved"

    repeat_res = client.put(f"/api/v1/workforce/leaves/{leave_id}/review", headers=mgr_mum, json={"decision": "Approved"})
    assert repeat_res.status_code == 400


def test_4_input_validation_sql_injection_and_audit_trail(isolated_client):
    client, get_conn = isolated_client
    staff_mum = _login(client, "staff_mum@test.demo")
    mgr_mum = _login(client, "mgr_mum@test.demo")

    bad_dates = client.post(
        "/api/v1/workforce/leaves",
        headers=staff_mum,
        json={"leave_type": "Casual Leave", "start_date": "2026-12-20", "end_date": "2026-12-18", "reason": "Invalid range"},
    )
    assert bad_dates.status_code == 400

    valid_leave = client.post(
        "/api/v1/workforce/leaves",
        headers=staff_mum,
        json={"leave_type": "Casual Leave", "start_date": "2026-12-18", "end_date": "2026-12-19", "reason": "Personal errand"},
    )
    assert valid_leave.status_code == 200

    sqli_status = client.get("/api/v1/workforce/leaves?status=' OR 1=1; DROP TABLE leave_requests;--", headers=mgr_mum)
    assert sqli_status.status_code == 200
    assert sqli_status.json()["leaves"] == []

    assert client.post("/api/v1/workforce/attendance/punch", headers=staff_mum, json={"action": "punch_out"}).status_code == 400
    assert client.post("/api/v1/workforce/attendance/punch", headers=staff_mum, json={"action": "punch_in"}).status_code == 200
    assert client.post("/api/v1/workforce/attendance/punch", headers=staff_mum, json={"action": "punch_out"}).status_code == 200

    conn = get_conn()
    actions = {r["action"] for r in conn.execute("SELECT action FROM activity_logs").fetchall()}
    conn.close()
    assert "WORKFORCE_LEAVE_REQUESTED" in actions


def test_5_workforce_agent_numerical_accuracy_and_pii_minimization(isolated_client, monkeypatch):
    _, get_conn = isolated_client
    conn = get_conn()

    today = date.today().isoformat()
    conn.execute(
        """
        INSERT INTO leave_requests (user_id, franchise_id, branch_id, leave_type, start_date, end_date, days_count, reason, status)
        VALUES (104, 1, 1, 'Sick Leave', ?, ?, 1, 'Confidential medical reason', 'Approved')
        """,
        (today, today),
    )
    conn.execute(
        """
        INSERT INTO tasks (title, description, assigned_to, assigned_by, branch_id, franchise_id, due_date, priority, status)
        VALUES ('Test Task', 'Check docs', 104, 102, 1, 1, ?, 'High', 'Pending')
        """,
        (today,),
    )
    conn.commit()

    captured_payloads = []

    def _fake_urlopen(req, timeout=12):
        captured_payloads.append(req.data.decode("utf-8"))
        class _Resp:
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def read(self):
                return json.dumps({"candidates": [{"content": {"parts": [{"text": "Verified summary."}]}}]}).encode("utf-8")
        return _Resp()

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-key")
    with patch("urllib.request.urlopen", side_effect=_fake_urlopen):
        result = analyze_branch_workload(conn, franchise_id=1, branch_id=1)
    conn.close()

    assert result["metrics"]["active_staff"] >= 2
    assert result["metrics"]["on_leave_today"] == 1
    assert result["metrics"]["available_staff"] == result["metrics"]["active_staff"] - 1
    assert result["status"] in ("UNDERSTAFFED", "CRITICAL_UNDERSTAFFED")

    assert len(captured_payloads) == 1
    sent_text = captured_payloads[0]
    assert "staff_mum@test.demo" not in sent_text
    assert "9000000004" not in sent_text
    assert "Mumbai Staff" not in sent_text
    assert "Confidential medical reason" not in sent_text




