"""Permission-checked workforce operations for future NEXUS/TRAVIA integrations."""

from contextlib import contextmanager
from datetime import date
from typing import Any, Dict, Iterator, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field

from backend.security import can_access_branch, can_access_franchise, log_activity, normalize_role
from backend.services.checklist_service import launch_checklist, notify_checklist_assignee
from backend.services.task_service import insert_task_record
from database import db_connection


MANAGER_ROLES = {"super admin", "franchise owner", "branch manager"}


class FollowupTaskPayload(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    branch_id: Optional[int] = Field(default=None, ge=1)
    assigned_to: Optional[int] = Field(default=None, ge=1)
    due_date: str = Field(min_length=10, max_length=10)
    priority: str = "Medium"
    approved: bool = False


def _role_key(value: Optional[str]) -> str:
    return (normalize_role(value) or value or "").strip().lower().replace("_", " ")


def _load_live_user(current_user: Dict[str, Any]) -> Dict[str, Any]:
    user_id = current_user.get("userId") or current_user.get("id")
    if user_id is None:
        raise HTTPException(status_code=401, detail="A live authenticated workforce user is required.")
    conn = db_connection.get_connection()
    try:
        row = conn.execute(
            """
            SELECT id, role, franchise_id, branch_id, is_active
            FROM users WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
    finally:
        conn.close()
    if row is None or row["is_active"] == 0:
        raise HTTPException(status_code=403, detail="Workforce tools require an active user account.")
    live = dict(row)
    live["role"] = normalize_role(live["role"])
    live["userId"] = live["id"]
    live["branchId"] = live["branch_id"]
    live["franchiseId"] = live["franchise_id"]
    return live


def _branch_scope(conn, user: Dict[str, Any], requested_branch_id: Optional[int]) -> Optional[int]:
    role = _role_key(user.get("role"))
    branch_id = requested_branch_id
    if role == "branch manager":
        if user.get("branch_id") is None:
            raise HTTPException(status_code=403, detail="Manager account is missing its branch scope.")
        if branch_id is not None and branch_id != user["branch_id"]:
            raise HTTPException(status_code=403, detail="Cannot access workforce data outside your branch.")
        return user["branch_id"]
    if role == "franchise owner":
        if user.get("franchise_id") is None:
            raise HTTPException(status_code=403, detail="Owner account is missing its franchise scope.")
        if branch_id is not None:
            row = conn.execute(
                "SELECT franchise_id FROM branches WHERE branch_id = ?",
                (branch_id,),
            ).fetchone()
            if not row or not can_access_branch(user, branch_id, row["franchise_id"]):
                raise HTTPException(status_code=403, detail="Cannot access workforce data outside your franchise.")
        elif not can_access_franchise(user, user["franchise_id"]):
            raise HTTPException(status_code=403, detail="Cannot access workforce data outside your franchise.")
        return branch_id
    if role == "super admin":
        return branch_id
    if role == "staff":
        own_branch = user.get("branch_id")
        if own_branch is None or (branch_id is not None and branch_id != own_branch):
            raise HTTPException(status_code=403, detail="Cannot access workforce data outside your branch.")
        return own_branch
    raise HTTPException(status_code=403, detail="Role is not authorized for workforce tools.")


@contextmanager
def _tool_audit(user: Dict[str, Any], tool_name: str) -> Iterator[None]:
    outcome = "SUCCESS"
    try:
        yield
    except Exception:
        outcome = "FAILURE"
        raise
    finally:
        log_activity(
            f"WORKFORCE_TOOL_{tool_name.upper()}",
            user=user,
            resource_type="workforce_tool",
            details=f"outcome={outcome}",
            outcome=outcome,
        )


def get_pending_tasks(
    current_user: Dict[str, Any],
    branch_id: Optional[int] = None,
) -> Dict[str, Any]:
    user = _load_live_user(current_user)
    with _tool_audit(user, "get_pending_tasks"):
        conn = db_connection.get_connection()
        try:
            scoped_branch = _branch_scope(conn, user, branch_id)
            sql = """
                SELECT task_id, title, status, due_date, priority, assigned_to
                FROM tasks
                WHERE LOWER(status) IN ('pending', 'in progress', 'blocked')
            """
            params = []
            if scoped_branch is not None:
                sql += " AND branch_id = ?"
                params.append(scoped_branch)
            elif _role_key(user["role"]) == "franchise owner":
                sql += " AND franchise_id = ?"
                params.append(user["franchise_id"])
            if _role_key(user["role"]) == "staff":
                sql += " AND (assigned_to = ? OR assigned_to IS NULL)"
                params.append(user["userId"])
            sql += " ORDER BY due_date ASC, task_id ASC LIMIT 100"
            rows = conn.execute(sql, params).fetchall()
            return {
                "tasks": [
                    {
                        "task_id": row["task_id"],
                        "title": row["title"],
                        "status": row["status"],
                        "due_date": row["due_date"],
                        "priority": row["priority"],
                        "is_assigned": row["assigned_to"] is not None,
                    }
                    for row in rows
                ],
                "count": len(rows),
            }
        finally:
            conn.close()


def get_workforce_summary(
    current_user: Dict[str, Any],
    branch_id: Optional[int] = None,
) -> Dict[str, Any]:
    user = _load_live_user(current_user)
    with _tool_audit(user, "get_workforce_summary"):
        conn = db_connection.get_connection()
        try:
            scoped_branch = _branch_scope(conn, user, branch_id)
            scoped_franchise = (
                user.get("franchise_id")
                if scoped_branch is None and _role_key(user["role"]) == "franchise owner"
                else None
            )
            params = (
                scoped_branch,
                scoped_branch,
                scoped_franchise,
                scoped_franchise,
            )
            counts = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN LOWER(status) = 'pending' THEN 1 ELSE 0 END) AS pending,
                       SUM(CASE WHEN LOWER(status) = 'in progress' THEN 1 ELSE 0 END) AS in_progress,
                       SUM(CASE WHEN LOWER(status) = 'blocked' THEN 1 ELSE 0 END) AS blocked,
                       SUM(CASE WHEN LOWER(status) = 'completed' THEN 1 ELSE 0 END) AS completed
                FROM tasks
                WHERE (? IS NULL OR branch_id = ?)
                  AND (? IS NULL OR franchise_id = ?)
                """,
                params,
            ).fetchone()
            staff_count = conn.execute(
                """
                SELECT COUNT(*) FROM users
                WHERE LOWER(role) = 'staff' AND COALESCE(is_active, 1) = 1
                  AND (? IS NULL OR branch_id = ?)
                  AND (? IS NULL OR franchise_id = ?)
                """,
                params,
            ).fetchone()[0]
            return {
                "tasks": {key: int(counts[key] or 0) for key in ("total", "pending", "in_progress", "blocked", "completed")},
                "active_staff_count": int(staff_count or 0),
            }
        finally:
            conn.close()


def get_staff_availability(
    current_user: Dict[str, Any],
    branch_id: Optional[int] = None,
    target_date: Optional[date] = None,
) -> Dict[str, Any]:
    user = _load_live_user(current_user)
    with _tool_audit(user, "get_staff_availability"):
        conn = db_connection.get_connection()
        try:
            scoped_branch = _branch_scope(conn, user, branch_id)
            work_date = (target_date or date.today()).isoformat()
            sql = """
                SELECT COUNT(*) FROM users
                WHERE LOWER(role) = 'staff' AND COALESCE(is_active, 1) = 1
            """
            params = []
            if scoped_branch is not None:
                sql += " AND branch_id = ?"
                params.append(scoped_branch)
            elif _role_key(user["role"]) == "franchise owner":
                sql += " AND franchise_id = ?"
                params.append(user["franchise_id"])
            active_count = int(conn.execute(sql, params).fetchone()[0] or 0)
            leave_sql = """
                SELECT COUNT(DISTINCT user_id) FROM leave_requests
                WHERE status = 'Approved' AND start_date <= ? AND end_date >= ?
            """
            leave_params = [work_date, work_date]
            if scoped_branch is not None:
                leave_sql += " AND branch_id = ?"
                leave_params.append(scoped_branch)
            elif _role_key(user["role"]) == "franchise owner":
                leave_sql += " AND franchise_id = ?"
                leave_params.append(user["franchise_id"])
            on_leave = int(conn.execute(leave_sql, leave_params).fetchone()[0] or 0)
            return {
                "date": work_date,
                "active_staff_count": active_count,
                "on_leave_count": on_leave,
                "available_staff_count": max(0, active_count - on_leave),
            }
        finally:
            conn.close()


def create_followup_task(
    current_user: Dict[str, Any],
    payload: FollowupTaskPayload,
) -> Dict[str, Any]:
    user = _load_live_user(current_user)
    with _tool_audit(user, "create_followup_task"):
        if _role_key(user["role"]) not in MANAGER_ROLES:
            raise HTTPException(status_code=403, detail="Only management roles can create follow-up tasks.")
        if not payload.approved:
            raise HTTPException(status_code=403, detail="Explicit approved=True is required to create a task.")
        try:
            date.fromisoformat(payload.due_date)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="due_date must use YYYY-MM-DD format.") from exc
        conn = db_connection.get_connection()
        try:
            branch_id = _branch_scope(conn, user, payload.branch_id)
            if branch_id is None:
                raise HTTPException(status_code=422, detail="A branch_id is required to create a task.")
            branch = conn.execute(
                "SELECT franchise_id FROM branches WHERE branch_id = ? AND is_active = 1",
                (branch_id,),
            ).fetchone()
            if not branch or branch["franchise_id"] is None:
                raise HTTPException(status_code=422, detail="Task branch must be active and linked to a franchise.")
            assignee_id = payload.assigned_to
            if assignee_id is not None:
                assignee = conn.execute(
                    "SELECT role, branch_id, franchise_id, is_active FROM users WHERE id = ?",
                    (assignee_id,),
                ).fetchone()
                if (
                    not assignee
                    or _role_key(assignee["role"]) != "staff"
                    or assignee["branch_id"] != branch_id
                    or assignee["franchise_id"] != branch["franchise_id"]
                    or assignee["is_active"] == 0
                ):
                    raise HTTPException(status_code=403, detail="Assignee must be active staff in the authorized branch.")
            conn.execute("BEGIN IMMEDIATE")
            task_id = insert_task_record(
                conn,
                title=payload.title.strip(),
                description=(payload.description or "").strip(),
                assigned_to=assignee_id,
                assigned_by=user["userId"],
                branch_id=branch_id,
                franchise_id=branch["franchise_id"],
                due_date=payload.due_date,
                priority=payload.priority.title(),
            )
            conn.commit()
            return {"task_id": task_id, "branch_id": branch_id, "status": "Pending"}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def create_audit_checklist(
    current_user: Dict[str, Any],
    template_key: str,
    branch_id: Optional[int] = None,
    approved: bool = False,
) -> Dict[str, Any]:
    user = _load_live_user(current_user)
    with _tool_audit(user, "create_audit_checklist"):
        if _role_key(user["role"]) not in MANAGER_ROLES:
            raise HTTPException(status_code=403, detail="Only management roles can launch checklists.")
        if not approved:
            raise HTTPException(status_code=403, detail="Explicit approved=True is required to launch a checklist.")
        conn = db_connection.get_connection()
        try:
            scoped_branch = _branch_scope(conn, user, branch_id)
            if scoped_branch is None:
                raise HTTPException(status_code=422, detail="A branch_id is required to launch a checklist.")
            branch = conn.execute(
                "SELECT franchise_id FROM branches WHERE branch_id = ? AND is_active = 1",
                (scoped_branch,),
            ).fetchone()
            if not branch or branch["franchise_id"] is None:
                raise HTTPException(status_code=422, detail="Checklist branch must be active and linked to a franchise.")
            conn.execute("BEGIN IMMEDIATE")
            run = launch_checklist(
                conn,
                template_key=template_key,
                branch_id=scoped_branch,
                franchise_id=branch["franchise_id"],
                created_by=user["userId"],
            )
            conn.commit()
            notify_checklist_assignee(run)
            return {"run_id": run["run_id"], "task_count": len(run["task_ids"]), "status": "In Progress"}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
