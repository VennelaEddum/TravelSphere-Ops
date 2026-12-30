from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import json
import re
from threading import Barrier

import pytest
from fastapi import HTTPException

from test_module4_workforce_security import _login, isolated_client


def _create_task(
    client,
    headers,
    *,
    assigned_to=None,
    title="M4 feature task",
    priority="Medium",
):
    response = client.post(
        "/api/v1/workforce/tasks",
        headers=headers,
        json={
            "title": title,
            "assigned_to": assigned_to,
            "branch_id": 1,
            "franchise_id": 1,
            "due_date": date.today().isoformat(),
            "priority": priority,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["task_id"]


def test_concurrent_claim_is_atomic(isolated_client):
    client, _ = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    staff_one = _login(client, "staff_mum@test.demo")
    conn = isolated_client[1]()
    conn.execute(
        """
        INSERT INTO users
            (id, email, password_hash, full_name, phone, role, title, franchise_id, branch_id, branch_name, city, is_active)
        SELECT 107, 'claim_peer@test.demo', password_hash, 'Claim Peer', '9000000107',
               'Staff', 'Consultant', 1, 1, 'Mumbai', 'Mumbai', 1
        FROM users WHERE id = 104
        """
    )
    conn.commit()
    conn.close()
    staff_two = _login(client, "claim_peer@test.demo")
    task_id = _create_task(client, manager, title="Concurrent claim")
    barrier = Barrier(2)

    def claim(headers):
        barrier.wait()
        return client.post(f"/api/v1/workforce/tasks/{task_id}/claim", headers=headers).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(claim, (staff_one, staff_two)))
    assert sorted(statuses) == [200, 409]


def test_leave_overlap_strict_dates_and_double_approval(isolated_client):
    client, get_conn = isolated_client
    staff = _login(client, "staff_mum@test.demo")
    manager = _login(client, "mgr_mum@test.demo")
    start = date.today().isoformat()
    end = (date.today() + timedelta(days=2)).isoformat()
    request = {
        "leave_type": "Casual Leave",
        "start_date": start,
        "end_date": end,
        "reason": "Family commitment",
    }
    conn = get_conn()
    conn.execute(
        "UPDATE performance_records SET bookings = 10 WHERE branch_id = 1 AND record_date = ?",
        (start,),
    )
    if conn.execute(
        "SELECT changes()"
    ).fetchone()[0] == 0:
        conn.execute(
            """
            INSERT INTO performance_records (branch_id, record_date, bookings)
            VALUES (1, ?, 10)
            """,
            (start,),
        )
    conn.commit()
    conn.close()
    created = client.post("/api/v1/workforce/leaves", headers=staff, json=request)
    assert created.status_code == 200
    manager_view = client.get("/api/v1/workforce/leave-requests", headers=manager)
    warning = next(
        row for row in manager_view.json()["leaves"]
        if row["leave_id"] == created.json()["leave_id"]
    )
    assert warning["coverage_warning"] is True
    assert warning["coverage_warning_message"]
    overlapping = client.post(
        "/api/v1/workforce/leaves",
        headers=staff,
        json={**request, "start_date": end, "end_date": end},
    )
    assert overlapping.status_code == 409
    malformed = client.post(
        "/api/v1/workforce/leaves",
        headers=staff,
        json={**request, "start_date": "2026-2-01"},
    )
    assert malformed.status_code == 422

    conn = get_conn()
    before = conn.execute("SELECT leave_balance FROM staff_profiles WHERE user_id = 104").fetchone()[0]
    conn.close()
    leave_id = created.json()["leave_id"]
    approved = client.put(
        f"/api/v1/workforce/leaves/{leave_id}/review",
        headers=manager,
        json={"decision": "Approved", "review_note": "Coverage reviewed"},
    )
    repeated = client.put(
        f"/api/v1/workforce/leaves/{leave_id}/review",
        headers=manager,
        json={"decision": "Approved"},
    )
    assert approved.status_code == 200
    assert repeated.status_code == 409
    conn = get_conn()
    after = conn.execute("SELECT leave_balance FROM staff_profiles WHERE user_id = 104").fetchone()[0]
    leave_attendance = conn.execute(
        "SELECT status FROM attendance_logs WHERE user_id = 104 AND work_date = ?",
        (start,),
    ).fetchone()
    conn.close()
    assert before - after == created.json()["leave"]["days_count"]
    assert leave_attendance["status"] == "On Leave"


def test_attendance_punch_integrity(isolated_client):
    client, _ = isolated_client
    staff = _login(client, "staff_mum@test.demo")
    punch_out_first = client.post(
        "/api/v1/workforce/attendance/punch",
        headers=staff,
        json={"action": "punch_out"},
    )
    assert punch_out_first.status_code == 409
    assert client.post(
        "/api/v1/workforce/attendance/punch",
        headers=staff,
        json={"action": "punch_in"},
    ).status_code == 200
    assert client.post(
        "/api/v1/workforce/attendance/punch",
        headers=staff,
        json={"action": "punch_in"},
    ).status_code == 409
    assert client.post(
        "/api/v1/workforce/attendance/punch",
        headers=staff,
        json={"action": "punch_out"},
    ).status_code == 200
    assert client.post(
        "/api/v1/workforce/attendance/punch",
        headers=staff,
        json={"action": "punch_out"},
    ).status_code == 409
    assert client.post(
        "/api/v1/workforce/attendance/punch",
        headers=staff,
        json={"action": "invalid"},
    ).status_code == 422


def test_staff_creation_validation_and_capabilities(isolated_client):
    client, get_conn = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    base = {
        "full_name": "Capability Test",
        "email": "capability.test@test.demo",
        "branch_id": 1,
        "work_capabilities": {
            "claim_unassigned_pool": False,
            "handle_urgent_vip_escalations": True,
            "execute_branch_audit_checklists": True,
        },
    }
    assert client.post(
        "/api/v1/workforce/staff",
        headers=manager,
        json={**base, "email": "phone.reject@test.demo", "phone": "133"},
    ).status_code == 422
    assert client.post(
        "/api/v1/workforce/staff",
        headers=manager,
        json={**base, "email": "name.reject@test.demo", "full_name": "123456"},
    ).status_code == 422
    assert client.post(
        "/api/v1/workforce/staff",
        headers=manager,
        json={**base, "email": "password.reject@test.demo", "password": "weakpass"},
    ).status_code == 422

    created = client.post(
        "/api/v1/workforce/staff",
        headers=manager,
        json={**base, "phone": "+91 98765 43210"},
    )
    assert created.status_code == 201, created.text
    conn = get_conn()
    user = conn.execute("SELECT phone FROM users WHERE id = ?", (created.json()["user_id"],)).fetchone()
    profile = conn.execute(
        "SELECT work_capabilities FROM staff_profiles WHERE user_id = ?",
        (created.json()["user_id"],),
    ).fetchone()
    conn.close()
    import json

    assert user["phone"] == "+919876543210"
    assert json.loads(profile["work_capabilities"]) == base["work_capabilities"]


def test_staff_operational_capabilities_gate_claims_and_audit_completion(isolated_client):
    client, get_conn = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    staff = _login(client, "staff_mum@test.demo")
    capabilities = {
        "claim_unassigned_pool": False,
        "handle_urgent_vip_escalations": False,
        "execute_branch_audit_checklists": False,
    }

    def save_capabilities():
        conn = get_conn()
        conn.execute(
            "UPDATE staff_profiles SET work_capabilities = ? WHERE user_id = 104",
            (json.dumps(capabilities),),
        )
        conn.commit()
        conn.close()

    save_capabilities()
    pool_task = _create_task(client, manager, title="Pool capability disabled")
    assert client.post(
        f"/api/v1/workforce/tasks/{pool_task}/claim",
        headers=staff,
    ).status_code == 403

    capabilities["claim_unassigned_pool"] = True
    save_capabilities()
    enabled_pool_task = _create_task(client, manager, title="Pool capability enabled")
    assert client.post(
        f"/api/v1/workforce/tasks/{enabled_pool_task}/claim",
        headers=staff,
    ).status_code == 200

    urgent_task = _create_task(
        client,
        manager,
        title="Urgent capability disabled",
        priority="Urgent",
    )
    assert client.post(
        f"/api/v1/workforce/tasks/{urgent_task}/claim",
        headers=staff,
    ).status_code == 403

    capabilities["handle_urgent_vip_escalations"] = True
    save_capabilities()
    enabled_urgent_task = _create_task(
        client,
        manager,
        title="Urgent capability enabled",
        priority="Urgent",
    )
    assert client.post(
        f"/api/v1/workforce/tasks/{enabled_urgent_task}/claim",
        headers=staff,
    ).status_code == 200

    audit_task = _create_task(client, manager, title="Audit claim disabled")
    conn = get_conn()
    conn.execute(
        "UPDATE tasks SET checklist_category = 'weekly_shift_handover' WHERE task_id = ?",
        (audit_task,),
    )
    conn.commit()
    conn.close()
    assert client.post(
        f"/api/v1/workforce/tasks/{audit_task}/claim",
        headers=staff,
    ).status_code == 403

    capabilities["execute_branch_audit_checklists"] = True
    save_capabilities()
    enabled_audit_task = _create_task(client, manager, title="Audit claim enabled")
    conn = get_conn()
    conn.execute(
        "UPDATE tasks SET checklist_category = 'weekly_shift_handover' WHERE task_id = ?",
        (enabled_audit_task,),
    )
    conn.commit()
    conn.close()
    assert client.post(
        f"/api/v1/workforce/tasks/{enabled_audit_task}/claim",
        headers=staff,
    ).status_code == 200

    capabilities["execute_branch_audit_checklists"] = False
    save_capabilities()
    completion_task = _create_task(
        client,
        manager,
        assigned_to=104,
        title="Audit completion capability",
    )
    conn = get_conn()
    conn.execute(
        "UPDATE tasks SET checklist_category = 'weekly_shift_handover' WHERE task_id = ?",
        (completion_task,),
    )
    conn.commit()
    conn.close()
    in_progress = client.patch(
        f"/api/v1/workforce/tasks/{completion_task}/status",
        headers=staff,
        json={"status": "In Progress"},
    )
    assert in_progress.status_code == 200, in_progress.text
    assert client.patch(
        f"/api/v1/workforce/tasks/{completion_task}/status",
        headers=staff,
        json={"status": "Completed"},
    ).status_code == 403

    capabilities["execute_branch_audit_checklists"] = True
    save_capabilities()
    assert client.patch(
        f"/api/v1/workforce/tasks/{completion_task}/status",
        headers=staff,
        json={"status": "Completed"},
    ).status_code == 200


def test_staff_profile_update_saves_capabilities_and_custom_fields(isolated_client):
    client, get_conn = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    capabilities = {
        "claim_unassigned_pool": True,
        "handle_urgent_vip_escalations": True,
        "execute_branch_audit_checklists": False,
    }
    updated = client.put(
        "/api/v1/workforce/staff/104",
        headers=manager,
        json={
            "title": "Custom Travel Designer",
            "department": "Regional Growth",
            "work_capabilities": capabilities,
        },
    )
    assert updated.status_code == 200, updated.text

    conn = get_conn()
    user = conn.execute("SELECT title FROM users WHERE id = 104").fetchone()
    profile = conn.execute(
        "SELECT department, work_capabilities FROM staff_profiles WHERE user_id = 104"
    ).fetchone()
    conn.close()
    assert user["title"] == "Custom Travel Designer"
    assert profile["department"] == "Regional Growth"
    assert json.loads(profile["work_capabilities"]) == capabilities


def test_attendance_status_calculation_and_manager_adjustment(isolated_client, monkeypatch):
    client, get_conn = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    late_staff = _login(client, "staff_mum@test.demo")
    conn = get_conn()
    password_hash = conn.execute("SELECT password_hash FROM users WHERE id = 104").fetchone()[0]
    conn.execute(
        """
        INSERT INTO users
            (id, email, password_hash, full_name, phone, role, title, franchise_id,
             branch_id, branch_name, city, is_active)
        SELECT 109, 'attendance.present@test.demo', password_hash, 'Present Tester',
               '9000000109', 'Staff', 'Consultant', franchise_id, branch_id,
               branch_name, city, 1
        FROM users WHERE id = 104
        """,
    )
    conn.commit()
    conn.close()
    present_staff = _login(client, "attendance.present@test.demo")

    import backend.routes_workforce as workforce_routes

    class FixedDateTime(datetime):
        current = datetime.combine(date.today(), datetime.min.time()).replace(hour=10)

        @classmethod
        def now(cls, tz=None):
            return cls.current

    monkeypatch.setattr(workforce_routes, "datetime", FixedDateTime)
    late_punch = client.post(
        "/api/v1/workforce/attendance/punch",
        headers=late_staff,
        json={"action": "punch_in"},
    )
    assert late_punch.status_code == 200
    assert late_punch.json()["attendance"]["status"] == "Late"
    FixedDateTime.current = FixedDateTime.current.replace(hour=13, minute=59)
    half_day = client.post(
        "/api/v1/workforce/attendance/punch",
        headers=late_staff,
        json={"action": "punch_out"},
    )
    assert half_day.status_code == 200
    assert half_day.json()["attendance"]["status"] == "Half Day"

    FixedDateTime.current = FixedDateTime.current.replace(hour=9, minute=40)
    present = client.post(
        "/api/v1/workforce/attendance/punch",
        headers=present_staff,
        json={"action": "punch_in"},
    )
    assert present.status_code == 200
    assert present.json()["attendance"]["status"] == "Present"
    record_id = present.json()["attendance"]["attendance_id"]
    adjusted = client.patch(
        f"/api/v1/workforce/attendance/{record_id}",
        headers=manager,
        json={"status": "Late"},
    )
    assert adjusted.status_code == 200
    late_rows = client.get(
        "/api/v1/workforce/attendance",
        headers=manager,
        params={"status": "Late"},
    ).json()["attendance"]
    assert any(row["attendance_id"] == record_id and row["status"] == "Late" for row in late_rows)


def test_task_state_machine_and_blocker_reason(isolated_client):
    client, _ = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    staff = _login(client, "staff_mum@test.demo")
    task_id = _create_task(client, manager, assigned_to=104, title="State machine task")
    assert client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff,
        json={"status": "Completed"},
    ).status_code == 409
    timeline = client.get(
        f"/api/v1/workforce/tasks/{task_id}/timeline",
        headers=staff,
    )
    assert timeline.status_code == 200
    assert any("TASK_CREATED" in item["action"] for item in timeline.json()["timeline"])
    assert client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff,
        json={"status": "Blocked"},
    ).status_code == 422
    assert client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff,
        json={"status": "Blocked", "blocked_reason": "No"},
    ).status_code == 422
    assert client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff,
        json={"status": "In Progress"},
    ).status_code == 200
    blocked = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff,
        json={"status": "Blocked", "blocked_reason": "Waiting for customer documents"},
    )
    assert blocked.status_code == 200
    completed = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff,
        json={"status": "Completed", "outcome_notes": "Documents received"},
    )
    assert completed.status_code == 200
    assert completed.json()["outcome_notes"] == "Documents received"
    assert client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff,
        json={"status": "Pending"},
    ).status_code == 409


def test_employee_code_is_unique_per_franchise(isolated_client):
    client, get_conn = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    owner = _login(client, "owner1@test.demo")
    conn = get_conn()
    password_hash = conn.execute("SELECT password_hash FROM users WHERE id = 101").fetchone()[0]
    conn.execute(
        """
        INSERT INTO users
            (id, email, password_hash, full_name, phone, role, title, franchise_id, is_active)
        VALUES (108, 'owner2@test.demo', ?, 'Owner Two', '9000000108',
                'Franchise Owner', 'Owner', 2, 1)
        """,
        (password_hash,),
    )
    conn.commit()
    conn.close()
    owner_two = _login(client, "owner2@test.demo")
    payload = {
        "full_name": "Code Test One",
        "email": "code.one@test.demo",
        "branch_id": 1,
        "employee_code": "code-unique-01",
    }
    created = client.post("/api/v1/workforce/staff", headers=manager, json=payload)
    assert created.status_code == 201, created.text
    same_franchise = client.post(
        "/api/v1/workforce/staff",
        headers=owner,
        json={**payload, "full_name": "Code Test Two", "email": "code.two@test.demo", "branch_id": 2, "employee_code": "CODE-UNIQUE-01"},
    )
    assert same_franchise.status_code == 409
    different_franchise = client.post(
        "/api/v1/workforce/staff",
        headers=owner_two,
        json={**payload, "full_name": "Code Test Three", "email": "code.three@test.demo", "branch_id": 3},
    )
    assert different_franchise.status_code == 201, different_franchise.text


def test_checklist_launch_progress_and_staff_denial(isolated_client):
    client, _ = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    staff = _login(client, "staff_mum@test.demo")
    assert client.get("/api/v1/workforce/checklists/templates", headers=staff).status_code == 403
    launched = client.post(
        "/api/v1/workforce/checklists/launch",
        headers=manager,
        json={"template_key": "new_staff_onboarding", "branch_id": 1, "assignee_id": 104},
    )
    assert launched.status_code == 201, launched.text
    task_id = launched.json()["task_ids"][0]
    assert client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff,
        json={"status": "In Progress"},
    ).status_code == 200
    assert client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=staff,
        json={"status": "Completed", "evidence_note": "Orientation signed off"},
    ).status_code == 200
    runs = client.get("/api/v1/workforce/checklists/runs?branch_id=1", headers=manager)
    run = next(run for run in runs.json()["runs"] if run["id"] == launched.json()["run_id"])
    assert run["completion_percent"] == 20
    assert run["tasks"][0]["evidence_note"] == "Orientation signed off"


def test_scorecard_scope_and_staff_forbidden(isolated_client):
    client, get_conn = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    owner = _login(client, "owner1@test.demo")
    staff = _login(client, "staff_mum@test.demo")
    conn = get_conn()
    conn.execute("DELETE FROM performance_records WHERE branch_id = 1")
    conn.execute(
        """
        INSERT INTO attendance_logs
            (user_id, franchise_id, branch_id, work_date, status)
        VALUES (104, 1, 1, ?, 'Present')
        ON CONFLICT(user_id, work_date) DO UPDATE SET status = 'Present'
        """,
        (date.today().isoformat(),),
    )
    password_hash = conn.execute("SELECT password_hash FROM users WHERE id = 104").fetchone()[0]
    conn.execute(
        """
        INSERT INTO users
            (id, email, password_hash, full_name, phone, role, title, is_active)
        VALUES (107, 'admin.scorecard@test.demo', ?, 'Scorecard Admin', '9000000107',
                'Super Admin', 'Administrator', 1)
        """,
        (password_hash,),
    )
    conn.commit()
    conn.close()
    task_id = _create_task(client, manager, assigned_to=104, title="Partial scorecard task")
    assert client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=manager,
        json={"status": "In Progress"},
    ).status_code == 200
    assert client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=manager,
        json={"status": "Completed"},
    ).status_code == 200
    admin = _login(client, "admin.scorecard@test.demo")
    assert client.get("/api/v1/workforce/scorecard", headers=staff).status_code == 403
    admin_rows = client.get("/api/v1/workforce/scorecard", headers=admin).json()["branches"]
    owner_rows = client.get("/api/v1/workforce/scorecard", headers=owner).json()["branches"]
    manager_rows = client.get("/api/v1/workforce/scorecard", headers=manager).json()["branches"]
    assert len(admin_rows) >= len(owner_rows) >= len(manager_rows) == 1
    assert {row["branch_id"] for row in owner_rows}.issubset({1, 2})
    assert manager_rows[0]["branch_id"] == 1
    assert set(manager_rows[0]["weights"].values()) == {40, 30, 15}
    assert manager_rows[0]["missing_data_flags"]
    assert "finance_target_achievement" in manager_rows[0]["missing_data_flags"]
    assert manager_rows[0]["score"] is not None
    assert manager_rows[0]["available_weight"] == 45
    assert 0 <= manager_rows[0]["score"] <= 100


def test_workforce_analyst_answers_scoped_questions_distinctly(isolated_client, monkeypatch):
    client, get_conn = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    staff = _login(client, "staff_mum@test.demo")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    overdue_date = (date.today() - timedelta(days=2)).isoformat()
    task_ids = [
        _create_task(client, manager, assigned_to=104, title=f"Analyst workload task {index}")
        for index in range(4)
    ]
    for index, task_id in enumerate(task_ids):
        body = {"due_date": overdue_date}
        if index == 0:
            body.update({"status": "Blocked", "blocked_reason": "Waiting for required documents"})
        updated = client.put(
            f"/api/v1/workforce/tasks/{task_id}",
            headers=manager,
            json=body,
        )
        assert updated.status_code == 200, updated.text
    assert client.post(
        f"/api/v1/workforce/tasks/{task_ids[1]}/request-reassignment",
        headers=staff,
        json={"reason": "Need help with workload"},
    ).status_code == 200
    _create_task(client, manager, title="Analyst unassigned task")

    conn = get_conn()
    contact_values = [
        str(value)
        for row in conn.execute(
            "SELECT email, phone FROM users WHERE branch_id = 1"
        ).fetchall()
        for value in (row["email"], row["phone"])
        if value
    ]
    for offset, status in ((2, "Late"), (3, "Half Day")):
        work_date = (date.today() - timedelta(days=offset)).isoformat()
        conn.execute(
            """
            INSERT INTO attendance_logs
                (user_id, franchise_id, branch_id, work_date, status)
            VALUES (104, 1, 1, ?, ?)
            ON CONFLICT(user_id, work_date) DO UPDATE SET status = excluded.status
            """,
            (work_date, status),
        )
    conn.commit()
    conn.close()

    questions = [
        "Who is overloaded?",
        "Show overdue and blocked tasks",
        "Summarize late and half-day attendance",
    ]
    responses = [
        client.post("/api/v1/workforce/agent/analyze", headers=manager, params={"question": question})
        for question in questions
    ]
    assert all(response.status_code == 200 for response in responses)
    answers = [response.json()["answer"] for response in responses]
    assert len(set(answers)) == 3
    assert "overloaded" in answers[0].lower()
    assert "overdue" in answers[1].lower() and "blocked" in answers[1].lower()
    assert "late" in answers[2].lower() and "half-day" in answers[2].lower()
    answer_titles = [response.json()["answer_title"] for response in responses]
    assert len(set(answer_titles)) == 3
    for response in responses:
        body = response.json()
        assert 3 <= len(body["key_findings"]) <= 5
        assert 2 <= len(body["recommended_actions"]) <= 3
        assert all(isinstance(item, str) and item.strip() for item in body["key_findings"])
        assert all(isinstance(item, str) and item.strip() for item in body["recommended_actions"])
        assert not re.search(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", response.text, re.IGNORECASE)
        assert all(contact not in response.text for contact in contact_values)
    workload_member = next(
        member for member in responses[0].json()["workload_radar"]
        if member["staff_id"] == 104
    )
    assert workload_member["staff_name"] != "Team member 1"
    assert workload_member["designation"]
    assert "Analyst workload task 0" in " ".join(responses[1].json()["key_findings"])
    assert "Waiting for required documents" in " ".join(responses[1].json()["key_findings"])
    assert responses[0].json()["ai_mode"] == "rule_based_fallback"
    assert responses[0].json()["scope"].startswith("Branch:")
    cross_branch = client.post(
        "/api/v1/workforce/agent/analyze",
        headers=manager,
        params={"question": "Show staffing risk for branch 2"},
    )
    assert cross_branch.status_code == 403


def test_workforce_analyst_branch_filters_and_question_intents(isolated_client, monkeypatch):
    client, get_conn = isolated_client
    owner = _login(client, "owner1@test.demo")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    conn = get_conn()
    owner_row = conn.execute(
        "SELECT franchise_id FROM users WHERE email = 'owner1@test.demo'"
    ).fetchone()
    branches = {
        str(row["branch_name"]).casefold(): dict(row)
        for row in conn.execute(
            """
            SELECT branch_id, branch_name, franchise_id
            FROM branches WHERE franchise_id = ?
            """,
            (owner_row["franchise_id"],),
        ).fetchall()
    }
    mumbai = branches["mumbai"]
    pune = branches["pune"]
    branch_ids = {"mumbai": int(mumbai["branch_id"]), "pune": int(pune["branch_id"])}
    staff_counts = {
        name: int(conn.execute(
            """
            SELECT COUNT(*) FROM users
            WHERE branch_id = ? AND COALESCE(is_active, 1) = 1
              AND LOWER(REPLACE(COALESCE(role, ''), '_', ' ')) IN ('staff', 'branch manager')
            """,
            (branch_id,),
        ).fetchone()[0])
        for name, branch_id in branch_ids.items()
    }
    password_hash = conn.execute(
        "SELECT password_hash FROM users WHERE id = 104"
    ).fetchone()[0]
    target_staff_branch = min(staff_counts, key=staff_counts.get)
    extra_staff = max(staff_counts.values()) - staff_counts[target_staff_branch] + 1
    for offset in range(extra_staff):
        user_id = 900100 + offset
        branch = branches[target_staff_branch]
        conn.execute(
            """
            INSERT INTO users
                (id, email, password_hash, full_name, phone, role, title, franchise_id,
                 branch_id, branch_name, city, is_active)
            VALUES (?, ?, ?, ?, ?, 'Staff', 'Analyst Test', ?, ?, ?, ?, 1)
            """,
            (
                user_id,
                f"analyst.branch.{user_id}@test.demo",
                password_hash,
                f"Analyst Branch Staff {offset}",
                f"90000{user_id:05d}",
                branch["franchise_id"],
                branch["branch_id"],
                branch["branch_name"],
                branch["branch_name"],
            ),
        )

    open_counts = {
        name: int(conn.execute(
            """
            SELECT COUNT(*) FROM tasks
            WHERE branch_id = ? AND LOWER(COALESCE(status, '')) != 'completed'
            """,
            (branch_id,),
        ).fetchone()[0])
        for name, branch_id in branch_ids.items()
    }
    task_target = min(open_counts, key=open_counts.get)
    extra_tasks = max(open_counts.values()) - open_counts[task_target] + 1
    conn.commit()
    conn.close()
    for index in range(extra_tasks):
        created = client.post(
            "/api/v1/workforce/tasks",
            headers=owner,
            json={
                "title": f"Analyst branch scope task {index}",
                "branch_id": branch_ids[task_target],
                "franchise_id": owner_row["franchise_id"],
                "due_date": date.today().isoformat(),
                "priority": "Medium",
            },
        )
        assert created.status_code == 201, created.text

    mumbai_response = client.post(
        "/api/v1/workforce/agent/analyze",
        headers=owner,
        json={"question": "give only of mumbai branch"},
    )
    pune_response = client.post(
        "/api/v1/workforce/agent/analyze",
        headers=owner,
        json={"question": "give only of pune branch"},
    )
    assert mumbai_response.status_code == pune_response.status_code == 200
    mumbai_result = mumbai_response.json()
    pune_result = pune_response.json()
    assert mumbai_result["scope"] == "Branch: Mumbai"
    assert pune_result["scope"] == "Branch: Pune"
    assert mumbai_result["answer_title"] == "Branch Workforce Brief — Mumbai"
    assert pune_result["answer_title"] == "Branch Workforce Brief — Pune"
    assert mumbai_result["metrics"]["active_staff"] != pune_result["metrics"]["active_staff"]
    assert mumbai_result["metrics"]["open_tasks"] != pune_result["metrics"]["open_tasks"]

    explicit_branch = client.post(
        "/api/v1/workforce/agent/analyze",
        headers=owner,
        json={"branch_id": branch_ids["mumbai"], "question": "Show staffing risk"},
    )
    assert explicit_branch.status_code == 200
    assert explicit_branch.json()["scope"] == "Branch: Mumbai"
    conn = get_conn()
    unauthorized_branch = conn.execute(
        """
        SELECT branch_id FROM branches
        WHERE franchise_id != ? ORDER BY branch_id LIMIT 1
        """,
        (owner_row["franchise_id"],),
    ).fetchone()
    conn.close()
    forbidden_branch = client.post(
        "/api/v1/workforce/agent/analyze",
        headers=owner,
        json={"branch_id": unauthorized_branch["branch_id"], "question": "Show staffing risk"},
    )
    assert forbidden_branch.status_code == 403

    selected_staff = mumbai_result["workload_radar"][0]
    staff_response = client.post(
        "/api/v1/workforce/agent/analyze",
        headers=owner,
        json={"question": f"Show workload details for {selected_staff['staff_name']}"},
    )
    assert staff_response.status_code == 200
    staff_result = staff_response.json()
    assert staff_result["focus_section"] == "staff_detail"
    assert staff_result["staff_detail"]["staff_id"] == selected_staff["staff_id"]
    assert staff_result["staff_detail"]["branch_name"] == "Mumbai"
    assert "overdue_tasks" in staff_result["staff_detail"]
    assert "available_today" in staff_result["staff_detail"]

    comparison = client.post(
        "/api/v1/workforce/agent/analyze",
        headers=owner,
        json={"question": "Compare Mumbai and Pune branch workload and risk"},
    )
    assert comparison.status_code == 200
    comparison_result = comparison.json()
    assert comparison_result["focus_section"] == "branch_comparison"
    assert {row["branch_name"] for row in comparison_result["branch_comparison"]} == {"Mumbai", "Pune"}
    assert all(
        {"available_staff", "open_tasks", "overdue_tasks", "workload_ratio"}.issubset(row)
        for row in comparison_result["branch_comparison"]
    )


def test_workforce_analyst_rejects_nonexistent_branches_for_all_roles(isolated_client, monkeypatch):
    client, get_conn = isolated_client
    owner = _login(client, "owner1@test.demo")
    manager = _login(client, "mgr_mum@test.demo")
    conn = get_conn()
    password_hash = conn.execute(
        "SELECT password_hash FROM users WHERE id = 104"
    ).fetchone()[0]
    conn.execute(
        """
        INSERT INTO users
            (id, email, password_hash, full_name, phone, role, title, is_active)
        VALUES (910000099, 'query.admin@test.demo', ?, 'Query Admin', '9000000099',
                'Super Admin', 'Administrator', 1)
        """,
        (password_hash,),
    )
    conn.commit()
    conn.close()
    admin = _login(client, "query.admin@test.demo")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    for headers in (admin, owner, manager):
        response = client.post(
            "/api/v1/workforce/agent/analyze",
            headers=headers,
            json={"question": "give of london branch"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "NOT_FOUND"
        assert body["focus_section"] == "not_found"
        assert body["hide_metrics"] is True
        assert body["metrics"] == {}
        assert body["workload_radar"] == []
        assert body["sla_at_risk_tasks"] == []
        assert "active_staff" not in response.text
        assert "open_tasks" not in response.text
        if headers == admin:
            assert body["summary"] == "No branch named 'London' exists in TravelSphere Ops."
        else:
            assert body["summary"] == "No branch named 'London' exists in your authorized scope."


def test_workforce_analyst_rejects_invalid_and_unknown_staff_questions(isolated_client, monkeypatch):
    client, _ = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    invalid = client.post(
        "/api/v1/workforce/agent/analyze",
        headers=manager,
        json={"question": "what is the weather in mars"},
    )
    assert invalid.status_code == 200
    assert invalid.json()["status"] == "INVALID_QUERY"
    assert invalid.json()["hide_metrics"] is True
    assert invalid.json()["metrics"] == {}
    assert invalid.json()["workload_radar"] == []
    assert invalid.json()["sla_at_risk_tasks"] == []

    unknown_staff = client.post(
        "/api/v1/workforce/agent/analyze",
        headers=manager,
        json={"question": "how is john wick doing"},
    )
    assert unknown_staff.status_code == 200
    assert unknown_staff.json()["status"] == "NOT_FOUND"
    assert unknown_staff.json()["answer_title"] == "Staff Member Not Found"
    assert unknown_staff.json()["hide_metrics"] is True
    assert unknown_staff.json()["metrics"] == {}


def test_workforce_analyst_quick_prompts_return_live_metrics(isolated_client, monkeypatch):
    client, _ = isolated_client
    owner = _login(client, "owner1@test.demo")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    questions = [
        "Check branch understaffing risk",
        "Who is overloaded and underutilized?",
        "Show overdue, blocked, unassigned tasks and reassignment requests",
        "Summarize late, half-day, and absent attendance",
        "What pending leaves create branch coverage risk?",
        "Who should take the next urgent task?",
        "Check audit & onboarding checklist progress",
        "Compare branch workload & risk",
    ]
    for question in questions:
        response = client.post(
            "/api/v1/workforce/agent/analyze",
            headers=owner,
            json={"question": question},
        )
        assert response.status_code == 200, (question, response.text)
        body = response.json()
        assert not body.get("hide_metrics"), question
        assert body["metrics"], question


def test_workforce_analyst_redacts_staff_pii_from_gemini_payload(isolated_client, monkeypatch):
    client, get_conn = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    staff = _login(client, "staff_mum@test.demo")
    conn = get_conn()
    staff_row = conn.execute(
        "SELECT full_name, email, phone FROM users WHERE id = 104"
    ).fetchone()
    conn.close()
    private_reason = "PrivateLeaveReasonSentinel"
    start_date = (date.today() + timedelta(days=20)).isoformat()
    leave = client.post(
        "/api/v1/workforce/leaves",
        headers=staff,
        json={
            "leave_type": "Casual Leave",
            "start_date": start_date,
            "end_date": start_date,
            "reason": private_reason,
        },
    )
    assert leave.status_code == 200, leave.text

    captured_payloads = []

    class MockGeminiResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [{"content": {"parts": [{"text": "Scoped summary."}]}}]
            }

    def fake_httpx_post(url, **request):
        assert url.startswith("https://")
        assert request["timeout"] == 4.0
        captured_payloads.append(json.dumps(request["json"]))
        return MockGeminiResponse()

    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key")
    monkeypatch.setattr("backend.workforce_agent.httpx.post", fake_httpx_post)
    question = (
        f"Review {staff_row['full_name']} {staff_row['email']} {staff_row['phone']} "
        f"and {private_reason} workload."
    )
    response = client.post(
        "/api/v1/workforce/agent/analyze",
        headers=manager,
        params={"question": question},
    )
    assert response.status_code == 200, response.text
    assert len(captured_payloads) == 1
    payload = captured_payloads[0]
    assert staff_row["full_name"] not in payload
    assert staff_row["email"] not in payload
    assert str(staff_row["phone"]) not in payload
    assert private_reason not in payload
    assert staff_row["email"] not in response.text
    assert str(staff_row["phone"]) not in response.text


def test_finance_recommendation_task_closed_loop(isolated_client, monkeypatch):
    client, get_conn = isolated_client
    manager = _login(client, "mgr_mum@test.demo")
    import backend.routes_finance as finance_routes

    monkeypatch.setattr(finance_routes, "get_connection", get_conn)
    conn = get_conn()
    conn.execute(
        """
        INSERT INTO finance_recommendations
            (recommendation_id, branch_id, recommendation_type, priority, title, description,
             suggested_action, status, generated_by)
        VALUES (501, 1, 'TEST', 'HIGH', 'Test recommendation', 'Test description',
                'Review the booking process', 'PENDING', 'test')
        """
    )
    conn.commit()
    conn.close()
    approval = client.post(
        "/api/v1/finance/recommendations/501/review",
        headers=manager,
        json={"status": "APPROVED", "notes": "Approved for follow-up"},
    )
    assert approval.status_code == 200, approval.text
    task_id = approval.json()["task_id"]
    conn = get_conn()
    task = conn.execute("SELECT source_recommendation_id, assigned_to FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
    conn.close()
    assert task["source_recommendation_id"] == 501
    reassigned = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=manager,
        json={"assigned_to": 104},
    )
    assert reassigned.status_code == 200, reassigned.text
    assert client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=manager,
        json={"status": "In Progress"},
    ).status_code == 200
    completed = client.put(
        f"/api/v1/workforce/tasks/{task_id}",
        headers=manager,
        json={"status": "Completed", "outcome_notes": "Supplier confirmed"},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["linked_recommendation_updated"] is True
    conn = get_conn()
    recommendation = conn.execute(
        "SELECT status FROM finance_recommendations WHERE recommendation_id = 501"
    ).fetchone()
    activity = conn.execute(
        "SELECT action, details FROM finance_activity_log WHERE recommendation_id = 501 ORDER BY activity_id DESC LIMIT 1"
    ).fetchone()
    conn.close()
    assert recommendation["status"] == "COMPLETED"
    assert activity["action"] == "WORKFORCE_TASK_COMPLETED"
    assert "Supplier confirmed" in activity["details"]


def test_workforce_tools_enforce_scope_and_approval(isolated_client):
    _, get_conn = isolated_client
    from backend.workforce_tools import (
        FollowupTaskPayload,
        create_audit_checklist,
        create_followup_task,
        get_pending_tasks,
        get_staff_availability,
        get_workforce_summary,
    )

    manager = {"userId": 102}
    staff = {"userId": 104}
    assert isinstance(get_pending_tasks(manager, branch_id=1)["tasks"], list)
    assert get_workforce_summary(manager, branch_id=1)["active_staff_count"] >= 1
    assert get_staff_availability(manager, branch_id=1)["available_staff_count"] >= 0
    with pytest.raises(HTTPException) as cross_scope:
        get_pending_tasks(manager, branch_id=2)
    assert cross_scope.value.status_code == 403
    with pytest.raises(HTTPException) as staff_write:
        create_followup_task(
            staff,
            FollowupTaskPayload(
                title="Unapproved follow-up",
                branch_id=1,
                due_date=date.today().isoformat(),
                approved=True,
            ),
        )
    assert staff_write.value.status_code == 403
    with pytest.raises(HTTPException) as unapproved:
        create_followup_task(
            manager,
            FollowupTaskPayload(
                title="Unapproved follow-up",
                branch_id=1,
                due_date=date.today().isoformat(),
            ),
        )
    assert unapproved.value.status_code == 403
    created = create_followup_task(
        manager,
        FollowupTaskPayload(
            title="Approved follow-up",
            branch_id=1,
            due_date=date.today().isoformat(),
            approved=True,
        ),
    )
    assert created["status"] == "Pending"
    with pytest.raises(HTTPException) as checklist_unapproved:
        create_audit_checklist(manager, "weekly_shift_handover", branch_id=1)
    assert checklist_unapproved.value.status_code == 403
    checklist = create_audit_checklist(
        manager,
        "weekly_shift_handover",
        branch_id=1,
        approved=True,
    )
    assert checklist["task_count"] == 5
    conn = get_conn()
    tool_logs = conn.execute(
        "SELECT COUNT(*) FROM activity_logs WHERE resource_type = 'workforce_tool'"
    ).fetchone()[0]
    conn.close()
    assert tool_logs >= 8
