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
from database.migrate_module4_workforce import (
    _make_task_assignee_nullable,
    run_migration as run_module4_migration,
)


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


def test_staff_directory_leadership_visibility_is_scoped_and_opt_in(isolated_client):
    client, get_conn = isolated_client
    conn = get_conn()
    password_hash = conn.execute("SELECT password_hash FROM users WHERE id = 104").fetchone()[0]
    conn.execute("UPDATE users SET is_active = 0 WHERE id = 105")
    conn.execute(
        """
        INSERT INTO users
            (id, email, password_hash, full_name, phone, role, title, franchise_id, branch_id, branch_name, city, is_active)
        VALUES
            (107, 'admin2@test.demo', ?, 'Global Admin', '9000000107', 'Super Admin', 'Administrator', NULL, NULL, NULL, 'Mumbai', 1),
            (108, 'owner2@test.demo', ?, 'Other Franchise Owner', '9000000108', 'Franchise Owner', 'Owner', 2, NULL, NULL, 'Jaipur', 1)
        """,
        (password_hash, password_hash),
    )
    conn.commit()
    conn.close()

    super_admin = _login(client, "admin2@test.demo")
    owner = _login(client, "owner1@test.demo")
    manager = _login(client, "mgr_mum@test.demo")
    staff = _login(client, "staff_mum@test.demo")

    default_response = client.get("/api/v1/workforce/staff", headers=owner)
    explicit_default_response = client.get(
        "/api/v1/workforce/staff?include_leadership=false",
        headers=owner,
    )
    assert default_response.status_code == 200
    assert default_response.json() == explicit_default_response.json()

    owner_rows = client.get(
        "/api/v1/workforce/staff?include_leadership=true",
        headers=owner,
    ).json()["staff"]
    assert {row["role"] for row in owner_rows} == {
        "Franchise Owner",
        "Branch Manager",
        "Staff",
    }
    assert all(row["franchise_id"] == 1 for row in owner_rows)
    assert any(row["id"] == 105 and row["is_active"] == 0 for row in owner_rows)

    manager_rows = client.get(
        "/api/v1/workforce/staff?include_leadership=true",
        headers=manager,
    ).json()["staff"]
    assert {102, 104}.issubset({row["id"] for row in manager_rows})
    assert all(row["branch_id"] == 1 for row in manager_rows)
    assert {row["role"] for row in manager_rows}.issubset({"Branch Manager", "Staff"})

    staff_rows = client.get(
        "/api/v1/workforce/staff?include_leadership=true",
        headers=staff,
    ).json()["staff"]
    assert [row["id"] for row in staff_rows] == [104]

    admin_rows = client.get(
        "/api/v1/workforce/staff?include_leadership=true",
        headers=super_admin,
    ).json()["staff"]
    assert {101, 102, 103, 104, 105, 106, 108}.issubset({row["id"] for row in admin_rows})
    assert 107 not in {row["id"] for row in admin_rows}
    branch_rows = client.get(
        "/api/v1/workforce/staff?include_leadership=true&branch_id=1",
        headers=super_admin,
    ).json()["staff"]
    assert {102, 104}.issubset({row["id"] for row in branch_rows})
    assert all(row["branch_id"] == 1 for row in branch_rows)

    forbidden_branch = client.get(
        "/api/v1/workforce/staff?include_leadership=true&branch_id=3",
        headers=owner,
    )
    assert forbidden_branch.status_code == 403
    manager_forbidden_branch = client.get(
        "/api/v1/workforce/staff?include_leadership=true&branch_id=2",
        headers=manager,
    )
    assert manager_forbidden_branch.status_code == 403
    required_fields = {
        "role",
        "title",
        "branch_id",
        "branch_name",
        "franchise_id",
        "department",
        "shift_timing",
        "is_active",
    }
    assert all(required_fields.issubset(row) for row in owner_rows)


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

    own_leave_rows = client.get("/api/v1/workforce/leaves", headers=staff_mum).json()["leaves"]
    own_leave = next(leave for leave in own_leave_rows if leave["leave_id"] == leave_id)
    assert own_leave["role"] == "Staff"
    assert own_leave["branch_id"] == 1
    assert own_leave["branch_name"] == "Mumbai"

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
    assert repeat_res.status_code == 409


def test_4_input_validation_sql_injection_and_audit_trail(isolated_client):
    client, get_conn = isolated_client
    staff_mum = _login(client, "staff_mum@test.demo")
    mgr_mum = _login(client, "mgr_mum@test.demo")

    bad_dates = client.post(
        "/api/v1/workforce/leaves",
        headers=staff_mum,
        json={"leave_type": "Casual Leave", "start_date": "2026-12-20", "end_date": "2026-12-18", "reason": "Invalid range"},
    )
    assert bad_dates.status_code == 422

    valid_leave = client.post(
        "/api/v1/workforce/leaves",
        headers=staff_mum,
        json={"leave_type": "Casual Leave", "start_date": "2026-12-18", "end_date": "2026-12-19", "reason": "Personal errand"},
    )
    assert valid_leave.status_code == 200

    sqli_status = client.get("/api/v1/workforce/leaves?status=' OR 1=1; DROP TABLE leave_requests;--", headers=mgr_mum)
    assert sqli_status.status_code == 200
    assert sqli_status.json()["leaves"] == []

    assert client.post("/api/v1/workforce/attendance/punch", headers=staff_mum, json={"action": "punch_out"}).status_code == 409
    assert client.post("/api/v1/workforce/attendance/punch", headers=staff_mum, json={"action": "punch_in"}).status_code == 200
    assert client.post("/api/v1/workforce/attendance/punch", headers=staff_mum, json={"action": "punch_out"}).status_code == 200

    conn = get_conn()
    actions = {r["action"] for r in conn.execute("SELECT action FROM activity_logs").fetchall()}
    conn.close()
    assert "WORKFORCE_LEAVE_REQUESTED" in actions


def test_task_pool_scope_claim_and_conflict(isolated_client):
    client, get_conn = isolated_client
    mgr_mum = _login(client, "mgr_mum@test.demo")
    mgr_pun = _login(client, "mgr_pun@test.demo")
    staff_mum = _login(client, "staff_mum@test.demo")
    staff_pun = _login(client, "staff_pun@test.demo")
    conn = get_conn()
    conn.execute(
        """
        INSERT INTO users
            (id, email, password_hash, full_name, phone, role, title, franchise_id, branch_id, branch_name, city, is_active)
        SELECT 107, 'staff_peer@test.demo', password_hash, 'Mumbai Peer', '9000000107',
               'Staff', 'Consultant', 1, 1, 'Mumbai', 'Mumbai', 1
        FROM users WHERE id = 104
        """
    )
    conn.commit()
    conn.close()
    staff_peer = _login(client, "staff_peer@test.demo")

    created = client.post(
        "/api/v1/workforce/tasks",
        headers=mgr_mum,
        json={
            "title": "Unassigned branch task",
            "description": "Available for claiming",
            "assigned_to": None,
            "branch_id": 1,
            "franchise_id": 1,
            "due_date": date.today().isoformat(),
            "priority": "Medium",
        },
    )
    assert created.status_code == 201, created.text
    task_id = created.json()["task_id"]
    assert created.json()["assigned_to"] is None

    peer_task = client.post(
        "/api/v1/workforce/tasks",
        headers=mgr_mum,
        json={
            "title": "Task assigned to branch teammate",
            "assigned_to": 107,
            "branch_id": 1,
            "franchise_id": 1,
            "due_date": date.today().isoformat(),
        },
    )
    assert peer_task.status_code == 201, peer_task.text
    peer_task_id = peer_task.json()["task_id"]

    branch_tasks = client.get(
        "/api/v1/workforce/tasks?scope=branch",
        headers=staff_mum,
    )
    assert branch_tasks.status_code == 200
    branch_task_ids = {task["task_id"] for task in branch_tasks.json()["tasks"]}
    assert {task_id, peer_task_id}.issubset(branch_task_ids)
    branch_task = next(task for task in branch_tasks.json()["tasks"] if task["task_id"] == task_id)
    assert branch_task["assigned_to"] is None
    assert branch_task["assignee_name"] is None
    peer_task_row = next(task for task in branch_tasks.json()["tasks"] if task["task_id"] == peer_task_id)
    assert peer_task_row["assignee_name"] == "Mumbai Peer"

    personal_tasks = client.get(
        "/api/v1/workforce/tasks?scope=personal",
        headers=staff_mum,
    )
    assert personal_tasks.status_code == 200
    assert all(task["assigned_to"] == 104 for task in personal_tasks.json()["tasks"])
    assert all(task["task_id"] not in {task_id, peer_task_id} for task in personal_tasks.json()["tasks"])

    claimed = client.post(f"/api/v1/workforce/tasks/{task_id}/claim", headers=staff_mum)
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["assigned_to"] == 104
    assert claimed.json()["status"] == "In Progress"
    assert claimed.json()["claimed_at"]

    conflict = client.post(f"/api/v1/workforce/tasks/{task_id}/claim", headers=staff_peer)
    assert conflict.status_code == 409
    assert conflict.json()["detail"] == "Task has already been claimed by another employee."

    out_of_branch = client.post(
        "/api/v1/workforce/tasks",
        headers=mgr_pun,
        json={
            "title": "Pune pool task",
            "assigned_to": None,
            "branch_id": 2,
            "franchise_id": 1,
            "due_date": date.today().isoformat(),
        },
    )
    assert out_of_branch.status_code == 201, out_of_branch.text
    denied = client.post(
        f"/api/v1/workforce/tasks/{out_of_branch.json()['task_id']}/claim",
        headers=staff_mum,
    )
    assert denied.status_code == 403

    conn = get_conn()
    claim_logs = conn.execute(
        "SELECT COUNT(*) AS count FROM activity_logs WHERE action = 'WORKFORCE_TASK_CLAIMED' AND resource_id = ?",
        (str(task_id),),
    ).fetchone()["count"]
    claim_notifications = conn.execute(
        "SELECT COUNT(*) AS count FROM notifications WHERE related_record_id = ? AND target_role = 'Branch Manager'",
        (task_id,),
    ).fetchone()["count"]
    conn.close()
    assert claim_logs == 1
    assert claim_notifications == 1


def test_staff_task_status_transitions_and_blocker_audit(isolated_client):
    client, get_conn = isolated_client
    mgr_mum = _login(client, "mgr_mum@test.demo")
    staff_mum = _login(client, "staff_mum@test.demo")
    created = client.post(
        "/api/v1/workforce/tasks",
        headers=mgr_mum,
        json={
            "title": "Status transition task",
            "assigned_to": 104,
            "branch_id": 1,
            "franchise_id": 1,
            "due_date": date.today().isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    task_id = created.json()["task_id"]

    started = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff_mum,
        json={"status": "In Progress"},
    )
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "In Progress"

    blocked = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff_mum,
        json={"status": "Blocked", "status_note": "Waiting on client passport"},
    )
    assert blocked.status_code == 200, blocked.text
    assert blocked.json()["status"] == "Blocked"
    assert blocked.json()["blocked_reason"] == "Waiting on client passport"

    resumed = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff_mum,
        json={"status": "In Progress"},
    )
    assert resumed.status_code == 200
    assert resumed.json()["blocked_reason"] is None
    completed = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff_mum,
        json={"status": "Completed"},
    )
    assert completed.status_code == 200
    assert completed.json()["blocked_reason"] is None
    assert completed.json()["completed_at"]
    reopened = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff_mum,
        json={"status": "Pending"},
    )
    assert reopened.status_code == 409

    conn = get_conn()
    blocked_notification = conn.execute(
        """
        SELECT title, message FROM notifications
        WHERE related_record_type = 'TASK' AND related_record_id = ?
          AND target_role = 'Branch Manager' AND title LIKE 'Task Blocked:%'
        """,
        (task_id,),
    ).fetchone()
    audit = conn.execute(
        """
        SELECT details FROM activity_logs
        WHERE action = 'WORKFORCE_TASK_UPDATED' AND resource_id = ?
          AND details LIKE '%Waiting on client passport%'
        """,
        (str(task_id),),
    ).fetchone()
    conn.close()
    assert blocked_notification is not None
    assert "Waiting on client passport" in blocked_notification["message"]
    assert audit is not None


def test_staff_reassignment_request_is_scoped_and_never_reassigns(isolated_client):
    client, get_conn = isolated_client
    mgr_mum = _login(client, "mgr_mum@test.demo")
    staff_mum = _login(client, "staff_mum@test.demo")
    staff_pun = _login(client, "staff_pun@test.demo")
    created = client.post(
        "/api/v1/workforce/tasks",
        headers=mgr_mum,
        json={
            "title": "Reassignment request task",
            "assigned_to": 104,
            "branch_id": 1,
            "franchise_id": 1,
            "due_date": date.today().isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    task_id = created.json()["task_id"]

    requested = client.post(
        f"/api/v1/workforce/tasks/{task_id}/request-reassignment",
        headers=staff_mum,
        json={"reason": "I am at capacity this week"},
    )
    assert requested.status_code == 200, requested.text

    denied = client.post(
        f"/api/v1/workforce/tasks/{task_id}/request-reassignment",
        headers=staff_pun,
        json={"reason": "Please give this to me"},
    )
    assert denied.status_code == 403

    direct_reassignment = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff_mum,
        json={"assigned_to": 105},
    )
    assert direct_reassignment.status_code == 403

    conn = get_conn()
    task = conn.execute(
        "SELECT assigned_to FROM tasks WHERE task_id = ?",
        (task_id,),
    ).fetchone()
    manager_notice = conn.execute(
        """
        SELECT message FROM notifications
        WHERE related_record_type = 'TASK' AND related_record_id = ?
          AND branch_id = 1 AND target_role = 'Branch Manager'
          AND title LIKE 'Reassignment Requested:%'
        """,
        (task_id,),
    ).fetchone()
    reassignment_log = conn.execute(
        """
        SELECT details FROM activity_logs
        WHERE action = 'WORKFORCE_REASSIGNMENT_REQUESTED' AND resource_id = ?
        """,
        (str(task_id),),
    ).fetchone()
    conn.execute(
        """
        UPDATE users SET is_active = 0
        WHERE branch_id = 1
          AND LOWER(REPLACE(COALESCE(role, ''), '_', ' ')) = 'branch manager'
        """
    )
    conn.commit()
    conn.close()
    assert task["assigned_to"] == 104
    assert manager_notice is not None
    assert "Mumbai Staff" in manager_notice["message"]
    assert "Reassignment request task" in manager_notice["message"]
    assert "I am at capacity this week" in manager_notice["message"]
    assert reassignment_log is not None

    owner_fallback = client.post(
        f"/api/v1/workforce/tasks/{task_id}/request-reassignment",
        headers=staff_mum,
        json={"reason": "Still need a different workload"},
    )
    assert owner_fallback.status_code == 200, owner_fallback.text
    conn = get_conn()
    owner_notice = conn.execute(
        """
        SELECT franchise_id FROM notifications
        WHERE related_record_type = 'TASK' AND related_record_id = ?
          AND franchise_id = 1 AND target_role = 'Franchise Owner'
          AND title LIKE 'Reassignment Requested:%'
        """,
        (task_id,),
    ).fetchone()
    conn.close()
    assert owner_notice is not None


def test_reassignment_request_is_persisted_exposed_and_cleared(isolated_client):
    client, get_conn = isolated_client
    mgr_mum = _login(client, "mgr_mum@test.demo")
    staff_mum = _login(client, "staff_mum@test.demo")
    conn = get_conn()
    conn.execute(
        """
        INSERT INTO users
            (id, email, password_hash, full_name, phone, role, title, franchise_id, branch_id, branch_name, city, is_active)
        SELECT 107, 'staff_reassign@test.demo', password_hash, 'Reassign Staff', '9000000107',
               'Staff', 'Consultant', 1, 1, 'Mumbai', 'Mumbai', 1
        FROM users WHERE id = 104
        """
    )
    conn.commit()
    conn.close()
    staff_peer = _login(client, "staff_reassign@test.demo")

    created = client.post(
        "/api/v1/workforce/tasks",
        headers=mgr_mum,
        json={
            "title": "Persist reassignment request",
            "assigned_to": 104,
            "branch_id": 1,
            "franchise_id": 1,
            "due_date": date.today().isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    task_id = created.json()["task_id"]

    request_result = client.post(
        f"/api/v1/workforce/tasks/{task_id}/request-reassignment",
        headers=staff_mum,
        json={"reason": "Need help with this workload"},
    )
    assert request_result.status_code == 200, request_result.text

    task_response = client.get("/api/v1/workforce/tasks", headers=mgr_mum)
    persisted_task = next(
        task for task in task_response.json()["tasks"] if task["task_id"] == task_id
    )
    assert persisted_task["reassignment_requested"] is True
    assert persisted_task["reassignment_reason"] == "Need help with this workload"

    reassigned = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=mgr_mum,
        json={"assigned_to": 107},
    )
    assert reassigned.status_code == 200, reassigned.text
    task_response = client.get("/api/v1/workforce/tasks", headers=mgr_mum)
    reassigned_task = next(
        task for task in task_response.json()["tasks"] if task["task_id"] == task_id
    )
    assert reassigned_task["reassignment_requested"] is False
    assert reassigned_task["reassignment_reason"] is None

    new_request = client.post(
        f"/api/v1/workforce/tasks/{task_id}/request-reassignment",
        headers=staff_peer,
        json={"reason": "This request should clear on completion"},
    )
    assert new_request.status_code == 200, new_request.text
    started = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=mgr_mum,
        json={"status": "In Progress"},
    )
    assert started.status_code == 200, started.text
    completed = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=mgr_mum,
        json={"status": "Completed"},
    )
    assert completed.status_code == 200, completed.text
    task_response = client.get("/api/v1/workforce/tasks", headers=mgr_mum)
    completed_task = next(
        task for task in task_response.json()["tasks"] if task["task_id"] == task_id
    )
    assert completed_task["reassignment_requested"] is False
    assert completed_task["reassignment_reason"] is None


def test_attendance_history_ranges_preserve_role_scoping(isolated_client):
    client, get_conn = isolated_client
    today = date.today()
    conn = get_conn()
    conn.execute(
        """
        INSERT INTO users
            (id, email, password_hash, full_name, phone, role, title, franchise_id, branch_id, branch_name, city, is_active)
        SELECT 107, 'superadmin@test.demo', password_hash, 'Test Super Admin', '9000000107',
               'Super Admin', 'Administrator', NULL, NULL, NULL, 'Global', 1
        FROM users WHERE id = 104
        """
    )
    attendance_rows = []
    for user_id, branch_id in ((104, 1), (105, 2)):
        for days_ago in (0, 6, 7, 29, 30):
            attendance_rows.append(
                (user_id, 1, branch_id, (today - timedelta(days=days_ago)).isoformat())
            )
    conn.executemany(
        """
        INSERT INTO attendance_logs (user_id, franchise_id, branch_id, work_date)
        VALUES (?, ?, ?, ?)
        """,
        attendance_rows,
    )
    conn.commit()
    conn.close()

    staff = _login(client, "staff_mum@test.demo")
    manager = _login(client, "mgr_mum@test.demo")
    owner = _login(client, "owner1@test.demo")
    super_admin = _login(client, "superadmin@test.demo")
    target = today.isoformat()

    default_today = client.get("/api/v1/workforce/attendance", headers=owner)
    explicit_today = client.get(
        f"/api/v1/workforce/attendance?range_mode=today&work_date={target}",
        headers=owner,
    )
    assert default_today.status_code == explicit_today.status_code == 200
    assert default_today.json()["attendance"] == explicit_today.json()["attendance"]
    assert {row["branch_id"] for row in default_today.json()["attendance"]} == {1, 2}
    attendance_metadata = {"role", "branch_id", "branch_name"}
    assert all(
        attendance_metadata.issubset(row)
        and row["role"]
        and row["branch_name"]
        for row in default_today.json()["attendance"]
    )

    weekly_staff = client.get(
        "/api/v1/workforce/attendance?range_mode=weekly",
        headers=staff,
    )
    assert weekly_staff.status_code == 200
    staff_rows = weekly_staff.json()["attendance"]
    assert len(staff_rows) == 2
    assert {row["user_id"] for row in staff_rows} == {104}
    assert {row["work_date"] for row in staff_rows} == {
        target,
        (today - timedelta(days=6)).isoformat(),
    }

    weekly_manager = client.get(
        "/api/v1/workforce/attendance?range_mode=weekly",
        headers=manager,
    )
    assert weekly_manager.status_code == 200
    assert {row["branch_id"] for row in weekly_manager.json()["attendance"]} == {1}
    assert len(weekly_manager.json()["attendance"]) == 2

    monthly_owner = client.get(
        "/api/v1/workforce/attendance?range_mode=monthly",
        headers=owner,
    )
    assert monthly_owner.status_code == 200
    monthly_owner_rows = monthly_owner.json()["attendance"]
    assert len(monthly_owner_rows) == 8
    assert {row["franchise_id"] for row in monthly_owner_rows} == {1}
    assert (today - timedelta(days=29)).isoformat() in {
        row["work_date"] for row in monthly_owner_rows
    }
    assert (today - timedelta(days=30)).isoformat() not in {
        row["work_date"] for row in monthly_owner_rows
    }
    assert [
        (row["work_date"], row["attendance_id"]) for row in monthly_owner_rows
    ] == sorted(
        ((row["work_date"], row["attendance_id"]) for row in monthly_owner_rows),
        reverse=True,
    )

    monthly_global = client.get(
        "/api/v1/workforce/attendance?range_mode=monthly",
        headers=super_admin,
    )
    assert monthly_global.status_code == 200
    assert len(monthly_global.json()["attendance"]) == 8
    assert {row["branch_id"] for row in monthly_global.json()["attendance"]} == {1, 2}

    invalid_range = client.get(
        "/api/v1/workforce/attendance?range_mode=annual",
        headers=manager,
    )
    assert invalid_range.status_code == 422


def test_task_migration_rebuild_preserves_rows_indexes_and_triggers(tmp_path):
    test_db = tmp_path / "task_migration.db"
    conn = sqlite3.connect(str(test_db))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY)")
    conn.execute("CREATE TABLE branches (branch_id INTEGER PRIMARY KEY)")
    conn.execute("CREATE TABLE franchises (franchise_id INTEGER PRIMARY KEY)")
    conn.executemany("INSERT INTO users (id) VALUES (?)", [(42,), (43,)])
    conn.execute("INSERT INTO branches (branch_id) VALUES (3)")
    conn.execute("INSERT INTO franchises (franchise_id) VALUES (7)")
    conn.execute(
        """
        CREATE TABLE tasks (
            task_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            assigned_to INTEGER NOT NULL REFERENCES users(id),
            assigned_by INTEGER REFERENCES users(id),
            branch_id INTEGER REFERENCES branches(branch_id),
            franchise_id INTEGER REFERENCES franchises(franchise_id)
        )
        """
    )
    conn.execute("CREATE INDEX idx_tasks_branch_test ON tasks(branch_id)")
    conn.execute(
        "CREATE TRIGGER trg_tasks_title_test AFTER UPDATE OF title ON tasks "
        "BEGIN SELECT 1; END"
    )
    conn.execute(
        "INSERT INTO tasks (title, assigned_to, assigned_by, branch_id, franchise_id) "
        "VALUES ('Keep this task', 42, 43, 3, 7)"
    )
    conn.execute(
        "INSERT INTO tasks (task_id, title, assigned_to, branch_id) VALUES (80, 'Sequence marker', 42, 3)"
    )
    conn.execute("DELETE FROM tasks WHERE task_id = 80")
    conn.commit()

    _make_task_assignee_nullable(conn)

    columns = {row["name"]: row for row in conn.execute("PRAGMA table_info(tasks)")}
    assert columns["assigned_to"]["notnull"] == 0
    assert "claimed_at" in columns
    assert dict(conn.execute("SELECT * FROM tasks").fetchone()) == {
        "task_id": 1,
        "title": "Keep this task",
        "assigned_to": 42,
        "assigned_by": 43,
        "branch_id": 3,
        "franchise_id": 7,
        "claimed_at": None,
    }
    assert {row["table"] for row in conn.execute("PRAGMA foreign_key_list(tasks)")} == {
        "users",
        "branches",
        "franchises",
    }
    assert conn.execute("PRAGMA foreign_key_check(tasks)").fetchone() is None
    objects = {
        (row["type"], row["name"])
        for row in conn.execute("SELECT type, name FROM sqlite_master WHERE tbl_name = 'tasks'")
    }
    assert ("index", "idx_tasks_branch_test") in objects
    assert ("trigger", "trg_tasks_title_test") in objects
    conn.execute(
        "INSERT INTO tasks (title, assigned_to, branch_id, franchise_id) "
        "VALUES ('New unassigned task', NULL, 3, 7)"
    )
    assert conn.execute("SELECT task_id FROM tasks WHERE title = 'New unassigned task'").fetchone()["task_id"] == 81
    _make_task_assignee_nullable(conn)
    conn.close()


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
    for index in range(25):
        conn.execute(
            """
            INSERT INTO tasks (title, description, assigned_to, assigned_by, branch_id, franchise_id, due_date, priority, status)
            VALUES (?, 'Workload threshold test', 104, 102, 1, 1, ?, 'High', 'Pending')
            """,
            (f"Workload task {index}", today),
        )
    conn.commit()

    captured_payloads = []

    def _fake_post(url, *args, **kwargs):
        payload = kwargs.get("json")
        captured_payloads.append(json.dumps(payload) if payload is not None else "")
        class _Resp:
            status_code = 200
            def raise_for_status(self): return None
            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": "Verified summary."}]}}]}
        return _Resp()

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-key")
    with patch("httpx.post", side_effect=_fake_post):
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


def test_6_staff_provisioning_enforces_scope_and_keeps_security_role_fixed(isolated_client):
    client, get_conn = isolated_client
    mgr_mum = _login(client, "mgr_mum@test.demo")
    mgr_pun = _login(client, "mgr_pun@test.demo")
    owner = _login(client, "owner1@test.demo")

    payload = {
        "full_name": "New Mumbai Staff",
        "email": "new.staff@test.demo",
        "title": "Senior Consultant",
        "department": "Operations",
        "branch_id": 1,
        "phone": "9000000099",
        "shift_timing": "08:00 AM - 05:00 PM",
    }
    created = client.post("/api/v1/workforce/staff", headers=mgr_mum, json=payload)
    assert created.status_code == 201, created.text
    result = created.json()
    assert result["temporaryPassword"]

    conn = get_conn()
    new_user = conn.execute(
        "SELECT id, role, title, branch_id, franchise_id, password_hash FROM users WHERE id = ?",
        (result["user_id"],),
    ).fetchone()
    profile = conn.execute(
        "SELECT employee_code, department, shift_timing, leave_balance FROM staff_profiles WHERE user_id = ?",
        (result["user_id"],),
    ).fetchone()
    action_logged = conn.execute(
        "SELECT 1 FROM activity_logs WHERE action = 'WORKFORCE_STAFF_CREATED' AND resource_id = ?",
        (str(result["user_id"]),),
    ).fetchone()
    assert new_user["role"] == "Staff"
    assert new_user["title"] == "Senior Consultant"
    assert (new_user["branch_id"], new_user["franchise_id"]) == (1, 1)
    assert bcrypt.checkpw(result["temporaryPassword"].encode(), new_user["password_hash"].encode())
    assert profile["employee_code"] == f"EMP-{result['user_id']:03d}"
    assert profile["department"] == "Operations"
    assert profile["shift_timing"] == "08:00 AM - 05:00 PM"
    assert profile["leave_balance"] == 15
    assert action_logged
    conn.close()

    out_of_scope = {**payload, "email": "other.branch@test.demo", "branch_id": 2}
    assert client.post("/api/v1/workforce/staff", headers=mgr_mum, json=out_of_scope).status_code == 403
    assert client.post(
        "/api/v1/workforce/staff",
        headers=mgr_pun,
        json={**payload, "email": "cross-branch@test.demo", "branch_id": 1},
    ).status_code == 403
    assert client.post(
        "/api/v1/workforce/staff",
        headers=owner,
        json={**payload, "email": "cross-franchise@test.demo", "branch_id": 3},
    ).status_code == 403

    changed = client.put(
        f"/api/v1/workforce/staff/{result['user_id']}",
        headers=mgr_mum,
        json={
            "title": "Operations Lead",
            "phone": "9000000000",
            "is_active": False,
            "role": "Super Admin",
        },
    )
    assert changed.status_code == 200, changed.text
    conn = get_conn()
    updated = conn.execute(
        "SELECT role, title, phone, is_active FROM users WHERE id = ?",
        (result["user_id"],),
    ).fetchone()
    conn.close()
    assert updated["role"] == "Staff"
    assert updated["title"] == "Operations Lead"
    assert updated["phone"] == "9000000000"
    assert updated["is_active"] == 0


def test_7_deadline_reminders_are_scoped_and_idempotent_per_day(isolated_client):
    client, get_conn = isolated_client
    mgr_mum = _login(client, "mgr_mum@test.demo")
    today = date.today()
    due_dates = [today, today + timedelta(days=1), today - timedelta(days=1)]

    conn = get_conn()
    for index, due_date in enumerate(due_dates):
        conn.execute(
            """
            INSERT INTO tasks
                (title, description, assigned_to, assigned_by, branch_id, franchise_id, due_date, priority, status)
            VALUES (?, 'Reminder test', 104, 102, 1, 1, ?, 'High', 'Pending')
            """,
            (f"Due task {index}", due_date.isoformat()),
        )
    other_branch_id = conn.execute(
        """
        INSERT INTO tasks
            (title, description, assigned_to, assigned_by, branch_id, franchise_id, due_date, priority, status)
        VALUES ('Other branch task', 'Should not be notified', 105, 103, 2, 1, ?, 'High', 'Pending')
        """,
        (today.isoformat(),),
    ).lastrowid
    completed_task_id = conn.execute(
        """
        INSERT INTO tasks
            (title, description, assigned_to, assigned_by, branch_id, franchise_id, due_date, priority, status)
        VALUES ('Completed task', 'Should not be notified', 104, 102, 1, 1, ?, 'High', 'Completed')
        """,
        (today.isoformat(),),
    ).lastrowid
    expected_rows = conn.execute(
        """
        SELECT t.task_id, t.assigned_to
        FROM tasks t
        JOIN users assignee ON assignee.id = t.assigned_to AND assignee.is_active = 1
        WHERE date(t.due_date) <= date(?)
          AND LOWER(TRIM(COALESCE(t.status, ''))) NOT IN ('completed', 'done')
          AND t.branch_id = 1
          AND assignee.branch_id = 1
        """,
        [(today + timedelta(days=1)).isoformat()],
    ).fetchall()
    expected_recipients = {row["task_id"]: row["assigned_to"] for row in expected_rows}
    conn.commit()
    conn.close()

    first = client.post("/api/v1/workforce/tasks/send-reminders", headers=mgr_mum)
    assert first.status_code == 200, first.text
    assert first.json()["reminders_sent"] == len(expected_recipients)

    second = client.post("/api/v1/workforce/tasks/send-reminders", headers=mgr_mum)
    assert second.status_code == 200, second.text
    assert second.json()["reminders_sent"] == 0
    assert second.json()["already_notified"] == len(expected_recipients)

    conn = get_conn()
    notifications = conn.execute(
        "SELECT user_id, related_record_id, idempotency_key FROM notifications WHERE idempotency_key GLOB 'task_deadline_reminder_*'"
    ).fetchall()
    actions = {
        row["action"]
        for row in conn.execute(
            "SELECT action FROM activity_logs WHERE action = 'WORKFORCE_TASK_DEADLINE_REMINDERS_SENT'"
        ).fetchall()
    }
    conn.close()
    assert {row["related_record_id"] for row in notifications} == set(expected_recipients)
    assert {row["user_id"] for row in notifications} == set(expected_recipients.values())
    assert other_branch_id not in expected_recipients
    assert completed_task_id not in expected_recipients
    assert all(today.isoformat() in row["idempotency_key"] for row in notifications)
    assert "WORKFORCE_TASK_DEADLINE_REMINDERS_SENT" in actions




