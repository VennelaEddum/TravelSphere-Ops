import re
import secrets
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend.auth_utils import hash_password
from backend.security import (
    can_access_branch,
    can_access_franchise,
    client_ip,
    deny,
    get_current_user,
    log_activity,
    normalize_role,
    require_roles,
)
from backend.services.notification_service import NotificationService
from backend.services.task_service import insert_task_record
from backend.workforce_agent import analyze_branch_workload
from database.db_connection import get_connection

router = APIRouter(prefix="/api/v1/workforce", tags=["Module 4 - Workforce & Tasks"])


class StaffProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=30)
    title: Optional[str] = Field(default=None, min_length=1, max_length=100)
    department: Optional[str] = Field(default=None, max_length=80)
    shift_timing: Optional[str] = Field(default=None, max_length=80)
    is_active: Optional[bool] = None


class StaffCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=30)
    title: str = Field(default="Travel Consultant", min_length=1, max_length=100)
    branch_id: int = Field(ge=1)
    department: Optional[str] = Field(default="Operations", max_length=80)
    shift_timing: Optional[str] = Field(default="09:30 AM - 06:30 PM", max_length=80)
    password: Optional[str] = Field(default=None, min_length=8, max_length=72)


class LeaveCreateRequest(BaseModel):
    leave_type: str = Field(default="Casual Leave", min_length=2, max_length=60)
    start_date: str
    end_date: str
    reason: str = Field(min_length=3, max_length=500)


class LeaveReviewRequest(BaseModel):
    decision: str
    review_note: Optional[str] = Field(default=None, max_length=400)


class TaskCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: Optional[str] = Field(default="", max_length=1000)
    assigned_to: Optional[int] = None
    assignedTo: Optional[int] = None
    branch_id: Optional[int] = None
    branchId: Optional[int] = None
    franchise_id: Optional[int] = None
    franchiseId: Optional[int] = None
    due_date: Optional[str] = None
    dueDate: Optional[str] = None
    priority: str = Field(default="Medium")
    status: Optional[str] = None


class TaskUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    assigned_to: Optional[int] = None
    assignedTo: Optional[int] = None
    due_date: Optional[str] = None
    dueDate: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    status_note: Optional[str] = Field(default=None, max_length=300)


class TaskReassignmentRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class PunchRequest(BaseModel):
    action: str


def _role_key(raw_role: Optional[str]) -> str:
    r = (normalize_role(raw_role) or raw_role or "").strip().lower().replace("_", " ")
    if r == "franchise manager":
        return "branch manager"
    return r


def _normalize_status(val: Optional[str]) -> str:
    mapping = {
        "pending": "Pending",
        "in_progress": "In Progress",
        "in progress": "In Progress",
        "completed": "Completed",
        "done": "Completed",
    }
    if not val:
        return "Pending"
    return mapping.get(val.strip().lower(), val.strip())


def _normalize_priority(val: Optional[str]) -> str:
    mapping = {
        "low": "Low",
        "medium": "Medium",
        "high": "High",
        "critical": "Critical",
        "urgent": "Urgent",
    }
    if not val:
        return "Medium"
    return mapping.get(val.strip().lower(), val.strip())


def _get_branch_franchise_id(conn, branch_id: Optional[int]) -> Optional[int]:
    if branch_id is None:
        return None
    row = conn.execute("SELECT franchise_id FROM branches WHERE branch_id = ?", (branch_id,)).fetchone()
    return row["franchise_id"] if row else None


@router.get("/staff")
def list_staff(
    branch_id: Optional[int] = Query(default=None),
    include_leadership: bool = Query(default=False),
    user: Dict[str, Any] = Depends(get_current_user),
):
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        sql = """
            SELECT
                u.id,
                u.email,
                u.full_name,
                u.phone,
                u.role,
                u.title,
                u.franchise_id,
                u.branch_id,
                COALESCE(b.branch_name, u.branch_name) AS branch_name,
                COALESCE(b.city, u.city) AS city,
                u.is_active,
                COALESCE(sp.employee_code, printf('EMP-%03d', u.id)) AS employee_code,
                COALESCE(sp.department, 'Operations') AS department,
                COALESCE(sp.shift_timing, '09:30 AM - 06:30 PM') AS shift_timing,
                COALESCE(sp.leave_balance, 15) AS leave_balance,
                COALESCE(sp.productivity_score, 85) AS productivity_score
            FROM users u
            LEFT JOIN branches b ON u.branch_id = b.branch_id
            LEFT JOIN staff_profiles sp ON u.id = sp.user_id
            WHERE 1=1
        """
        params: List[Any] = []

        if include_leadership:
            directory_roles = (
                " AND LOWER(REPLACE(COALESCE(u.role, ''), '_', ' ')) "
                "IN ('franchise owner', 'branch manager', 'franchise manager', 'staff')"
            )
            manager_roles = (
                " AND LOWER(REPLACE(COALESCE(u.role, ''), '_', ' ')) "
                "IN ('branch manager', 'franchise manager', 'staff')"
            )
            if role == "super admin":
                if branch_id is not None:
                    sql += " AND u.branch_id = ?"
                    params.append(branch_id)
                sql += directory_roles
            elif role == "franchise owner":
                sql += " AND u.franchise_id = ?"
                params.append(user.get("franchiseId"))
                if branch_id is not None:
                    b_fran = _get_branch_franchise_id(conn, branch_id)
                    if not can_access_branch(user, branch_id, b_fran):
                        deny(user, "Branch outside your franchise scope", "branch", branch_id)
                    sql += " AND u.branch_id = ?"
                    params.append(branch_id)
                sql += directory_roles
            elif role == "branch manager":
                if branch_id is not None and branch_id != user.get("branchId"):
                    deny(user, "Branch outside your manager scope", "branch", branch_id)
                sql += " AND u.branch_id = ?"
                params.append(user.get("branchId"))
                sql += manager_roles
            else:
                sql += " AND u.id = ?"
                params.append(user.get("userId"))
        else:
            if role == "super admin":
                if branch_id is not None:
                    sql += " AND u.branch_id = ?"
                    params.append(branch_id)
            elif role == "franchise owner":
                sql += " AND u.franchise_id = ?"
                params.append(user.get("franchiseId"))
                if branch_id is not None:
                    b_fran = _get_branch_franchise_id(conn, branch_id)
                    if not can_access_branch(user, branch_id, b_fran):
                        deny(user, "Branch outside your franchise scope", "branch", branch_id)
                    sql += " AND u.branch_id = ?"
                    params.append(branch_id)
            elif role == "branch manager":
                if branch_id is not None and branch_id != user.get("branchId"):
                    b_fran = _get_branch_franchise_id(conn, branch_id)
                    if not can_access_branch(user, branch_id, b_fran):
                        deny(user, "Branch outside your manager scope", "branch", branch_id)
                sql += " AND u.branch_id = ?"
                params.append(user.get("branchId"))
            else:
                sql += " AND u.id = ?"
                params.append(user.get("userId"))

        sql += " ORDER BY u.full_name ASC"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        return {"staff": rows, "count": len(rows)}
    finally:
        conn.close()


@router.post("/staff", status_code=201)
def create_staff_profile(
    payload: StaffCreateRequest,
    request: Request,
    user: Dict[str, Any] = Depends(
        require_roles("Super Admin", "Franchise Owner", "Branch Manager")
    ),
):
    email = payload.email.strip().lower()
    full_name = payload.full_name.strip()
    title = payload.title.strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=422, detail="A valid email address is required.")
    if not full_name:
        raise HTTPException(status_code=422, detail="A staff member name is required.")
    if not title:
        raise HTTPException(status_code=422, detail="A job designation is required.")

    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        branch = conn.execute(
            """
            SELECT branch_id, branch_name, franchise_id, city, is_active
            FROM branches WHERE branch_id = ?
            """,
            (payload.branch_id,),
        ).fetchone()
        if not branch or not branch["is_active"] or branch["franchise_id"] is None:
            raise HTTPException(status_code=400, detail="Branch must be active and linked to a franchise.")
        if role != "super admin" and not can_access_branch(
            user, branch["branch_id"], branch["franchise_id"]
        ):
            deny(user, "Cannot create staff outside your authorized branch/franchise", "branch", payload.branch_id)

        if conn.execute(
            "SELECT 1 FROM users WHERE LOWER(email) = ?", (email,)
        ).fetchone():
            raise HTTPException(status_code=409, detail="An account with this email already exists.")

        temporary_password = None
        password = payload.password
        if not password:
            temporary_password = secrets.token_urlsafe(9) + "Aa1"
            password = temporary_password

        cursor = conn.execute(
            """
            INSERT INTO users
                (email, password_hash, full_name, phone, role, title, branch_id,
                 branch_name, franchise_id, city, is_active)
            VALUES (?, ?, ?, ?, 'Staff', ?, ?, ?, ?, ?, 1)
            """,
            (
                email,
                hash_password(password),
                full_name,
                (payload.phone or "").strip() or None,
                title,
                branch["branch_id"],
                branch["branch_name"],
                branch["franchise_id"],
                branch["city"],
            ),
        )
        user_id = cursor.lastrowid
        conn.execute(
            """
            INSERT INTO staff_profiles
                (user_id, employee_code, department, shift_timing, leave_balance, updated_at)
            VALUES (?, ?, ?, ?, 15, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                employee_code = excluded.employee_code,
                department = excluded.department,
                shift_timing = excluded.shift_timing,
                leave_balance = 15,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                user_id,
                f"EMP-{user_id:03d}",
                (payload.department or "").strip() or "Operations",
                (payload.shift_timing or "").strip() or "09:30 AM - 06:30 PM",
            ),
        )
        conn.commit()
        log_activity(
            "WORKFORCE_STAFF_CREATED",
            user=user,
            resource_type="user",
            resource_id=user_id,
            details=f"Branch #{branch['branch_id']}",
            ip=client_ip(request),
        )
        response = {
            "message": f"Staff account created successfully for {full_name}.",
            "user_id": user_id,
        }
        if temporary_password:
            response["temporaryPassword"] = temporary_password
        return response
    finally:
        conn.close()


@router.put("/staff/{target_user_id}")
def update_staff_profile(
    target_user_id: int,
    payload: StaffProfileUpdate,
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
):
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        target = conn.execute(
            "SELECT id, full_name, phone, title, is_active, franchise_id, branch_id FROM users WHERE id = ?",
            (target_user_id,),
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Staff member not found")
        if payload.full_name is not None and not payload.full_name.strip():
            raise HTTPException(status_code=422, detail="A staff member name is required.")
        if payload.title is not None and not payload.title.strip():
            raise HTTPException(status_code=422, detail="A job designation is required.")

        is_self = target["id"] == user.get("userId")
        b_fran = _get_branch_franchise_id(conn, target["branch_id"]) or target["franchise_id"]
        manager_allowed = (
            role == "super admin"
            or (role == "franchise owner" and can_access_franchise(user, b_fran))
            or (role == "branch manager" and can_access_branch(user, target["branch_id"], b_fran))
        )
        self_profile_only = (
            is_self
            and payload.title is None
            and payload.department is None
            and payload.shift_timing is None
            and payload.is_active is None
        )
        allowed = manager_allowed or self_profile_only
        if not allowed:
            deny(user, "Not authorized to update this staff profile", "user", target_user_id)

        new_name = payload.full_name.strip() if payload.full_name else target["full_name"]
        new_phone = payload.phone.strip() if payload.phone is not None else target["phone"]
        new_title = payload.title.strip() if payload.title is not None else target["title"]
        new_is_active = int(payload.is_active) if payload.is_active is not None else target["is_active"]

        conn.execute(
            "UPDATE users SET full_name = ?, phone = ?, title = ?, is_active = ? WHERE id = ?",
            (new_name, new_phone, new_title, new_is_active, target_user_id),
        )
        conn.execute(
            """
            INSERT INTO staff_profiles (user_id, department, shift_timing, updated_at)
            VALUES (?, COALESCE(?, 'Operations'), COALESCE(?, '09:30 AM - 06:30 PM'), CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                department = COALESCE(?, staff_profiles.department),
                shift_timing = COALESCE(?, staff_profiles.shift_timing),
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                target_user_id,
                payload.department,
                payload.shift_timing,
                payload.department,
                payload.shift_timing,
            ),
        )
        conn.commit()
        log_activity(
            "WORKFORCE_STAFF_UPDATED",
            user=user,
            resource_type="user",
            resource_id=target_user_id,
            ip=client_ip(request),
        )
        return {"message": "Staff profile updated", "user_id": target_user_id}
    finally:
        conn.close()


@router.get("/leaves")
def list_leaves(
    status: Optional[str] = Query(default=None),
    user: Dict[str, Any] = Depends(get_current_user),
):
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        sql = """
            SELECT
                lr.*,
                u.full_name AS staff_name,
                u.email AS staff_email,
                u.role AS staff_role,
                u.role AS role,
                COALESCE(b.branch_name, u.branch_name) AS branch_name,
                rev.full_name AS reviewer_name
            FROM leave_requests lr
            JOIN users u ON lr.user_id = u.id
            LEFT JOIN branches b ON lr.branch_id = b.branch_id
            LEFT JOIN users rev ON lr.reviewed_by = rev.id
            WHERE 1=1
        """
        params: List[Any] = []

        if role == "super admin":
            pass
        elif role == "franchise owner":
            sql += " AND lr.franchise_id = ?"
            params.append(user.get("franchiseId"))
        elif role == "branch manager":
            sql += " AND lr.branch_id = ?"
            params.append(user.get("branchId"))
        else:
            sql += " AND lr.user_id = ?"
            params.append(user.get("userId"))

        if status and status.lower() != "all":
            sql += " AND LOWER(lr.status) = LOWER(?)"
            params.append(status.strip())

        sql += " ORDER BY lr.created_at DESC, lr.leave_id DESC"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        return {"leaves": rows, "count": len(rows)}
    finally:
        conn.close()


@router.post("/leaves")
def create_leave(
    payload: LeaveCreateRequest,
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
):
    start_dt = date.fromisoformat(payload.start_date)
    end_dt = date.fromisoformat(payload.end_date)
    if end_dt < start_dt:
        raise HTTPException(status_code=400, detail="end_date cannot be earlier than start_date")

    days_count = (end_dt - start_dt).days + 1
    conn = get_connection()
    try:
        u_row = conn.execute(
            "SELECT id, full_name, franchise_id, branch_id FROM users WHERE id = ?",
            (user.get("userId"),),
        ).fetchone()
        if not u_row:
            raise HTTPException(status_code=404, detail="User not found")

        cur = conn.execute(
            """
            INSERT INTO leave_requests
                (user_id, franchise_id, branch_id, leave_type, start_date, end_date, days_count, reason, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending')
            """,
            (
                u_row["id"],
                u_row["franchise_id"],
                u_row["branch_id"],
                payload.leave_type.strip(),
                start_dt.isoformat(),
                end_dt.isoformat(),
                days_count,
                payload.reason.strip(),
            ),
        )
        leave_id = cur.lastrowid
        conn.commit()

        if u_row["branch_id"]:
            NotificationService.send_to_branch(
                branch_id=u_row["branch_id"],
                target_role="Branch Manager",
                title="New Leave Request",
                message=f"{u_row['full_name']} requested {days_count} day(s) of {payload.leave_type} ({start_dt} to {end_dt}).",
                category="Workforce",
                priority="Medium",
                action_route="/workforce",
                related_record_type="leave_request",
                related_record_id=leave_id,
                idempotency_key=f"leave_created_{leave_id}",
            )

        log_activity(
            "WORKFORCE_LEAVE_REQUESTED",
            user=user,
            resource_type="leave_request",
            resource_id=leave_id,
            ip=client_ip(request),
        )
        row = dict(conn.execute("SELECT * FROM leave_requests WHERE leave_id = ?", (leave_id,)).fetchone())
        return {"leave": row, "leave_id": leave_id}
    finally:
        conn.close()


@router.put("/leaves/{leave_id}/review")
def review_leave(
    leave_id: int,
    payload: LeaveReviewRequest,
    request: Request,
    user: Dict[str, Any] = Depends(require_roles("Super Admin", "Franchise Owner", "Branch Manager")),
):
    decision = payload.decision.strip().capitalize()
    if decision not in {"Approved", "Rejected"}:
        raise HTTPException(status_code=400, detail="decision must be Approved or Rejected")

    conn = get_connection()
    try:
        leave = conn.execute("SELECT * FROM leave_requests WHERE leave_id = ?", (leave_id,)).fetchone()
        if not leave:
            raise HTTPException(status_code=404, detail="Leave request not found")

        if (leave["status"] or "").lower() != "pending":
            raise HTTPException(status_code=400, detail=f"Leave request is already {leave['status']}")

        b_fran = _get_branch_franchise_id(conn, leave["branch_id"]) or leave["franchise_id"]
        if not can_access_branch(user, leave["branch_id"], b_fran):
            deny(user, "Cannot review leave request outside your authorized branch/franchise", "leave_request", leave_id)

        conn.execute(
            """
            UPDATE leave_requests
            SET status = ?, reviewed_by = ?, review_note = ?, reviewed_at = CURRENT_TIMESTAMP
            WHERE leave_id = ?
            """,
            (decision, user.get("userId"), (payload.review_note or "").strip() or None, leave_id),
        )

        if decision == "Approved":
            conn.execute(
                """
                UPDATE staff_profiles
                SET leave_balance = MAX(0, leave_balance - ?), updated_at = CURRENT_TIMESTAMP
                WHERE user_id = ?
                """,
                (leave["days_count"], leave["user_id"]),
            )

        conn.commit()

        NotificationService.send_to_user(
            user_id=leave["user_id"],
            title=f"Leave Request {decision}",
            message=f"Your {leave['leave_type']} ({leave['start_date']} to {leave['end_date']}) was {decision.lower()}.",
            category="Workforce",
            priority="Medium",
            action_route="/workforce",
            related_record_type="leave_request",
            related_record_id=leave_id,
            idempotency_key=f"leave_{decision.lower()}_{leave_id}",
        )

        log_activity(
            f"WORKFORCE_LEAVE_{decision.upper()}",
            user=user,
            resource_type="leave_request",
            resource_id=leave_id,
            ip=client_ip(request),
        )
        updated = dict(conn.execute("SELECT * FROM leave_requests WHERE leave_id = ?", (leave_id,)).fetchone())
        return {"leave": updated}
    finally:
        conn.close()


@router.get("/tasks")
def list_tasks(
    scope: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    requested_branch_id: Optional[int] = Query(default=None),
    requested_franchise_id: Optional[int] = Query(default=None),
    user: Dict[str, Any] = Depends(get_current_user),
):
    role = _role_key(user.get("role"))
    scope_key = (scope or "").strip().lower()
    if scope_key not in {"", "branch", "personal"}:
        raise HTTPException(status_code=422, detail="scope must be 'branch' or 'personal'.")
    if scope_key == "personal" and role != "staff":
        raise HTTPException(status_code=400, detail="Personal task scope is only available to Staff.")

    conn = get_connection()
    try:
        sql = """
            SELECT
                t.*,
                u_to.full_name AS assignee_name,
                u_to.role AS assignee_role,
                u_by.full_name AS assigned_by_name,
                COALESCE(b.branch_name, u_to.branch_name) AS branch_name,
                f.franchise_name
            FROM tasks t
            LEFT JOIN users u_to ON t.assigned_to = u_to.id
            LEFT JOIN users u_by ON t.assigned_by = u_by.id
            LEFT JOIN branches b ON t.branch_id = b.branch_id
            LEFT JOIN franchises f ON t.franchise_id = f.franchise_id
            WHERE 1=1
        """
        params: List[Any] = []

        if role == "super admin":
            if requested_branch_id is not None:
                sql += " AND t.branch_id = ?"
                params.append(requested_branch_id)
            elif requested_franchise_id is not None:
                sql += " AND t.franchise_id = ?"
                params.append(requested_franchise_id)
        elif role == "franchise owner":
            if requested_franchise_id is not None and requested_franchise_id != user.get("franchiseId"):
                deny(user, "Cannot access tasks outside your franchise", "franchise", requested_franchise_id)
            sql += " AND t.franchise_id = ?"
            params.append(user.get("franchiseId"))
            if requested_branch_id is not None:
                branch_franchise_id = _get_branch_franchise_id(conn, requested_branch_id)
                if not can_access_branch(user, requested_branch_id, branch_franchise_id):
                    deny(user, "Cannot access tasks outside your franchise", "branch", requested_branch_id)
                sql += " AND t.branch_id = ?"
                params.append(requested_branch_id)
        elif role == "branch manager":
            if requested_branch_id is not None and requested_branch_id != user.get("branchId"):
                deny(user, "Cannot access tasks outside your branch", "branch", requested_branch_id)
            if requested_franchise_id is not None and requested_franchise_id != user.get("franchiseId"):
                deny(user, "Cannot access tasks outside your franchise", "franchise", requested_franchise_id)
            sql += " AND t.branch_id = ?"
            params.append(user.get("branchId"))
        elif role == "staff" and scope_key == "branch":
            branch_id = user.get("branchId")
            if branch_id is None:
                deny(user, "Your account is missing its branch scope", "branch")
            if requested_branch_id is not None and requested_branch_id != branch_id:
                deny(user, "Cannot access tasks outside your branch", "branch", requested_branch_id)
            sql += " AND t.branch_id = ?"
            params.append(branch_id)
        else:
            sql += " AND t.assigned_to = ?"
            params.append(user.get("userId"))

        if status and status.lower() != "all":
            sql += " AND LOWER(t.status) = LOWER(?)"
            params.append(_normalize_status(status))

        sql += " ORDER BY t.task_id DESC"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        for row in rows:
            row["reassignment_requested"] = bool(row.get("reassignment_requested", 0))
            row["reassignment_reason"] = row.get("reassignment_reason")
            row["blocked_reason"] = row.get("blocked_reason")
        if role == "super admin":
            data_scope = "Global Network (Super Admin)"
        elif role == "franchise owner":
            data_scope = f"Franchise Level (Franchise #{user.get('franchiseId')})"
        elif role == "branch manager":
            data_scope = f"Branch Level (Branch #{user.get('branchId')})"
        elif role == "staff" and scope_key == "branch":
            data_scope = f"Branch Task Pool (Branch #{user.get('branchId')})"
        else:
            data_scope = "Personal (Staff Level)"
        return {
            "tasks": rows,
            "count": len(rows),
            "data_scope": data_scope,
            "authorized_role": user.get("role"),
        }
    finally:
        conn.close()


def _validate_assignee_scope(conn, assignee_id: int, franchise_id: int | None, branch_id: int | None) -> None:
    row = conn.execute(
        "SELECT id, role, franchise_id, branch_id, is_active FROM users WHERE id = ?",
        (assignee_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Assigned user not found")
    if _role_key(row["role"]) != "staff":
        raise HTTPException(status_code=400, detail="Tasks can only be assigned to Staff accounts.")
    if row["is_active"] is not None and int(row["is_active"]) == 0:
        raise HTTPException(status_code=400, detail="Cannot assign tasks to an inactive user")
    if franchise_id is not None and row["franchise_id"] != franchise_id:
        raise HTTPException(status_code=403, detail="Cannot assign task to a user outside its franchise")
    if branch_id is not None and row["branch_id"] != branch_id:
        raise HTTPException(status_code=403, detail="Cannot assign task to a user outside its branch")


@router.post("/tasks", status_code=201)
def create_task(
    payload: TaskCreateRequest,
    request: Request,
    user: Dict[str, Any] = Depends(require_roles("Super Admin", "Franchise Owner", "Branch Manager")),
):
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        if payload.branch_id is not None:
            target_branch_id = payload.branch_id
        elif payload.branchId is not None:
            target_branch_id = payload.branchId
        else:
            target_branch_id = user.get("branchId")
        assignee_id = payload.assigned_to if payload.assigned_to is not None else payload.assignedTo
        due_dt = payload.due_date or payload.dueDate

        if due_dt is None:
            raise HTTPException(status_code=422, detail="A task due date is required.")
        try:
            datetime.strptime(due_dt, "%Y-%m-%d")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="due date must use YYYY-MM-DD format") from exc

        assignee = None
        if assignee_id is not None:
            assignee = conn.execute(
                "SELECT id, branch_id, franchise_id FROM users WHERE id = ?",
                (assignee_id,),
            ).fetchone()
            if not assignee:
                raise HTTPException(status_code=404, detail="Assigned user not found")
        if target_branch_id is None:
            target_branch_id = assignee["branch_id"] if assignee else None
        if target_branch_id is None:
            raise HTTPException(status_code=400, detail="A branch is required to create a task.")

        branch_franchise_id = _get_branch_franchise_id(conn, target_branch_id)
        if branch_franchise_id is None:
            raise HTTPException(status_code=400, detail="Invalid task branch.")
        requested_franchise_id = (
            payload.franchise_id if payload.franchise_id is not None else payload.franchiseId
        )
        if requested_franchise_id is not None and requested_franchise_id != branch_franchise_id:
            raise HTTPException(status_code=400, detail="The task branch does not belong to the supplied franchise.")
        b_fran = branch_franchise_id
        if role != "super admin" and not can_access_branch(user, target_branch_id, b_fran):
            deny(user, "Cannot assign tasks outside your authorized branch/franchise", "task", target_branch_id)

        if assignee_id is not None:
            _validate_assignee_scope(conn, assignee_id, b_fran, target_branch_id)

        norm_prio = _normalize_priority(payload.priority)
        if norm_prio not in {"Low", "Medium", "High", "Critical", "Urgent"}:
            raise HTTPException(status_code=422, detail="Invalid task priority.")
        norm_status = _normalize_status(payload.status)
        if norm_status not in {"Pending", "In Progress", "Completed", "Blocked"}:
            raise HTTPException(status_code=422, detail="Invalid task status.")

        task_id = insert_task_record(
            conn,
            title=payload.title.strip(),
            description=(payload.description or "").strip(),
            assigned_to=assignee_id,
            assigned_by=user.get("userId"),
            branch_id=target_branch_id,
            franchise_id=b_fran,
            due_date=due_dt,
            priority=norm_prio,
            status=norm_status,
            update_timestamp=True,
        )
        conn.commit()

        if assignee_id is not None:
            NotificationService.send_to_user(
                user_id=assignee_id,
                title=f"New Task Assigned: {payload.title.strip()}",
                message=f"You have been assigned task '{payload.title.strip()}' (Priority: {norm_prio}). Due: {due_dt}.",
                category="Operations",
                priority=norm_prio,
                action_route="/workforce",
                related_record_type="TASK",
                related_record_id=task_id,
                idempotency_key=f"task_assigned_{task_id}_{assignee_id}",
            )

        log_activity(
            "WORKFORCE_TASK_CREATED",
            user=user,
            resource_type="task",
            resource_id=task_id,
            ip=client_ip(request),
        )
        row = dict(conn.execute(
            """
            SELECT t.*, u.full_name AS assignee_name, u.role AS assignee_role,
                   b.branch_name, f.franchise_name
            FROM tasks t
            LEFT JOIN users u ON t.assigned_to = u.id
            LEFT JOIN branches b ON t.branch_id = b.branch_id
            LEFT JOIN franchises f ON t.franchise_id = f.franchise_id
            WHERE t.task_id = ?
            """,
            (task_id,),
        ).fetchone())
        return {**row, "task": row, "task_id": task_id}
    finally:
        conn.close()


@router.post("/tasks/{task_id}/claim")
def claim_task(
    task_id: int,
    request: Request,
    user: Dict[str, Any] = Depends(require_roles("Staff")),
):
    branch_id = user.get("branchId")
    if branch_id is None:
        deny(user, "Your account is missing its branch scope", "branch")

    conn = get_connection()
    try:
        task = conn.execute(
            "SELECT task_id, title, branch_id FROM tasks WHERE task_id = ?",
            (task_id,),
        ).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found.")

        branch_franchise_id = _get_branch_franchise_id(conn, task["branch_id"])
        if task["branch_id"] != branch_id or not can_access_branch(
            user, task["branch_id"], branch_franchise_id
        ):
            deny(user, "Cannot claim a task outside your authorized branch", "task", task_id)

        cursor = conn.execute(
            """
            UPDATE tasks
            SET assigned_to = ?, status = 'In Progress',
                claimed_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE task_id = ? AND branch_id = ? AND assigned_to IS NULL
            """,
            (user.get("userId"), task_id, branch_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=409,
                detail="Task has already been claimed by another employee.",
            )
        conn.commit()

        claimer_name = user.get("name") or user.get("email") or "A staff member"
        NotificationService.send_to_branch(
            branch_id=branch_id,
            target_role="Branch Manager",
            title=f"Task Claimed: {task['title']}",
            message=f"{claimer_name} claimed task '{task['title']}'.",
            category="Operations",
            priority="Medium",
            action_route="/workforce",
            related_record_type="TASK",
            related_record_id=task_id,
            idempotency_key=f"task_claimed_{task_id}_{user.get('userId')}",
        )
        log_activity(
            "WORKFORCE_TASK_CLAIMED",
            user=user,
            resource_type="task",
            resource_id=task_id,
            ip=client_ip(request),
        )
        updated = dict(conn.execute(
            """
            SELECT t.*, u.full_name AS assignee_name, u.role AS assignee_role,
                   b.branch_name, f.franchise_name
            FROM tasks t
            LEFT JOIN users u ON t.assigned_to = u.id
            LEFT JOIN branches b ON t.branch_id = b.branch_id
            LEFT JOIN franchises f ON t.franchise_id = f.franchise_id
            WHERE t.task_id = ?
            """,
            (task_id,),
        ).fetchone())
        return {**updated, "task": updated}
    finally:
        conn.close()


@router.put("/tasks/{task_id}")
def update_task(
    task_id: int,
    payload: TaskUpdateRequest,
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
):
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        task = conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")

        is_assignee = task["assigned_to"] == user.get("userId")
        b_fran = _get_branch_franchise_id(conn, task["branch_id"]) or task["franchise_id"]
        is_manager_in_scope = role == "super admin" or (
            role in {"franchise owner", "branch manager"} and can_access_branch(user, task["branch_id"], b_fran)
        )

        if not (is_manager_in_scope or is_assignee):
            deny(user, "Not authorized to modify this task", "task", task_id)

        requested_assignee = payload.assigned_to if payload.assigned_to is not None else payload.assignedTo
        if not is_manager_in_scope and (
            (requested_assignee is not None and requested_assignee != user.get("userId"))
            or payload.title is not None
            or payload.priority is not None
        ):
            deny(user, "Staff cannot reassign tasks or change task title/priority", "task", task_id)

        new_title = payload.title.strip() if payload.title else task["title"]
        new_desc = payload.description.strip() if payload.description is not None else task["description"]
        new_assigned_to = requested_assignee if requested_assignee is not None else task["assigned_to"]
        requested_due = payload.due_date if payload.due_date is not None else payload.dueDate
        new_due = requested_due if requested_due is not None else task["due_date"]
        new_prio = _normalize_priority(payload.priority) if payload.priority else task["priority"]
        new_status = _normalize_status(payload.status) if payload.status else task["status"]
        status_note = (payload.status_note or "").strip() or None
        if payload.status_note is not None and not status_note:
            raise HTTPException(status_code=422, detail="status_note cannot be blank.")
        if new_prio not in {"Low", "Medium", "High", "Critical", "Urgent"}:
            raise HTTPException(status_code=422, detail="Invalid task priority.")
        if new_status not in {"Pending", "In Progress", "Completed", "Blocked"}:
            raise HTTPException(status_code=422, detail="Invalid task status.")
        if requested_due is not None:
            try:
                datetime.strptime(requested_due, "%Y-%m-%d")
            except ValueError as exc:
                raise HTTPException(status_code=422, detail="due date must use YYYY-MM-DD format") from exc

        if new_assigned_to != task["assigned_to"]:
            _validate_assignee_scope(conn, new_assigned_to, b_fran, task["branch_id"])
        clear_reassignment = (
            (is_manager_in_scope and new_assigned_to != task["assigned_to"])
            or new_status == "Completed"
        )
        completed_at = datetime.utcnow().isoformat() if new_status == "Completed" else None

        conn.execute(
            """
            UPDATE tasks
            SET title = ?, description = ?, assigned_to = ?, due_date = ?, priority = ?, status = ?,
                updated_at = CURRENT_TIMESTAMP,
                completed_at = CASE
                    WHEN ? = 'Completed' THEN COALESCE(completed_at, ?)
                    ELSE NULL
                END,
                reassignment_requested = CASE WHEN ? THEN 0 ELSE reassignment_requested END,
                reassignment_reason = CASE WHEN ? THEN NULL ELSE reassignment_reason END,
                blocked_reason = CASE
                    WHEN ? = 'Blocked' THEN COALESCE(?, blocked_reason)
                    ELSE NULL
                END
            WHERE task_id = ?
            """,
            (
                new_title,
                new_desc,
                new_assigned_to,
                new_due,
                new_prio,
                new_status,
                new_status,
                completed_at,
                int(clear_reassignment),
                int(clear_reassignment),
                new_status,
                status_note,
                task_id,
            ),
        )
        conn.commit()

        if new_assigned_to != task["assigned_to"]:
            NotificationService.send_to_user(
                user_id=new_assigned_to,
                title=f"Task Reassigned: {new_title}",
                message=f"Task '{new_title}' has been reassigned to you. Priority: {new_prio}, Due: {new_due}.",
                category="Operations",
                priority=new_prio,
                action_route="/workforce",
                related_record_type="TASK",
                related_record_id=task_id,
                idempotency_key=f"task_reassigned_{task_id}_{new_assigned_to}",
            )

        if new_status.lower() != task["status"].lower():
            status_message = f"Task '{new_title}' status updated from '{task['status']}' to '{new_status}'."
            if new_status == "Blocked":
                if status_note:
                    status_message += f" Reason: {status_note}"
                NotificationService.send_to_branch(
                    branch_id=task["branch_id"],
                    target_role="Branch Manager",
                    title=f"Task Blocked: {new_title}",
                    message=status_message,
                    category="Operations",
                    priority="High",
                    action_route="/workforce",
                    related_record_type="TASK",
                    related_record_id=task_id,
                    idempotency_key=(
                        f"task_status_{task_id}_{task['status'].lower()}_"
                        f"{new_status.lower()}_bm_{task['branch_id']}"
                    ),
                )
            else:
                assigned_by = task["assigned_by"]
                if assigned_by and assigned_by != user.get("userId"):
                    NotificationService.send_to_user(
                        user_id=assigned_by,
                        title=f"Task Status Updated: {new_title}",
                        message=status_message,
                        category="Operations",
                        priority="Medium",
                        action_route="/workforce",
                        related_record_type="TASK",
                        related_record_id=task_id,
                        idempotency_key=(
                            f"task_status_{task_id}_{task['status'].lower()}_"
                            f"{new_status.lower()}_user_{assigned_by}"
                        ),
                    )
                else:
                    NotificationService.create_notification(
                        title=f"Task Status Updated: {new_title}",
                        message=status_message,
                        category="Operations",
                        priority="Medium",
                        target_role="Branch Manager",
                        branch_id=task["branch_id"],
                        franchise_id=task["franchise_id"],
                        action_route="/workforce",
                        related_record_type="TASK",
                        related_record_id=task_id,
                        idempotency_key=(
                            f"task_status_{task_id}_{task['status'].lower()}_"
                            f"{new_status.lower()}_bm_{task['branch_id']}"
                        ),
                    )

        audit_details = []
        if payload.status is not None:
            audit_details.append(f"status={new_status}")
        if status_note:
            audit_details.append(f"status_note={status_note}")
        if new_assigned_to != task["assigned_to"]:
            audit_details.append(f"assigned_to={new_assigned_to}")

        log_activity(
            "WORKFORCE_TASK_UPDATED",
            user=user,
            resource_type="task",
            resource_id=task_id,
            details="; ".join(audit_details) or None,
            ip=client_ip(request),
        )
        updated = dict(conn.execute(
            """
            SELECT t.*, u.full_name AS assignee_name, u.role AS assignee_role,
                   b.branch_name, f.franchise_name
            FROM tasks t
            LEFT JOIN users u ON t.assigned_to = u.id
            LEFT JOIN branches b ON t.branch_id = b.branch_id
            LEFT JOIN franchises f ON t.franchise_id = f.franchise_id
            WHERE t.task_id = ?
            """,
            (task_id,),
        ).fetchone())
        return {**updated, "task": updated}
    finally:
        conn.close()


@router.post("/tasks/{task_id}/request-reassignment")
def request_task_reassignment(
    task_id: int,
    payload: TaskReassignmentRequest,
    request: Request,
    user: Dict[str, Any] = Depends(require_roles("Staff")),
):
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise HTTPException(status_code=422, detail="reason must contain at least 3 characters.")

    conn = get_connection()
    try:
        task = conn.execute(
            """
            SELECT t.task_id, t.title, t.assigned_to, t.branch_id, t.franchise_id,
                   u.full_name AS staff_name
            FROM tasks t
            LEFT JOIN users u ON u.id = t.assigned_to
            WHERE t.task_id = ?
            """,
            (task_id,),
        ).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found.")
        if task["assigned_to"] != user.get("userId"):
            deny(user, "Only the current task assignee can request reassignment", "task", task_id)

        conn.execute(
            """
            UPDATE tasks
            SET reassignment_requested = 1,
                reassignment_reason = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE task_id = ?
            """,
            (reason, task_id),
        )
        conn.commit()

        branch_manager = conn.execute(
            """
            SELECT id FROM users
            WHERE branch_id = ?
              AND LOWER(REPLACE(COALESCE(role, ''), '_', ' ')) = 'branch manager'
              AND (is_active IS NULL OR is_active = 1)
            LIMIT 1
            """,
            (task["branch_id"],),
        ).fetchone()
        franchise_id = task["franchise_id"] or _get_branch_franchise_id(conn, task["branch_id"])
        message = (
            f"{task['staff_name'] or 'A staff member'} requested reassignment of "
            f"'{task['title']}': {reason}"
        )
        notification = {
            "title": f"Reassignment Requested: {task['title']}",
            "message": message,
            "category": "Operations",
            "priority": "Medium",
            "action_route": "/workforce",
            "related_record_type": "TASK",
            "related_record_id": task_id,
        }
        if branch_manager:
            NotificationService.send_to_branch(
                branch_id=task["branch_id"],
                target_role="Branch Manager",
                **notification,
            )
        elif franchise_id is not None:
            NotificationService.send_to_franchise(
                franchise_id=franchise_id,
                target_role="Franchise Owner",
                **notification,
            )
        else:
            raise HTTPException(
                status_code=400,
                detail="Cannot resolve a branch manager or franchise owner for this task.",
            )

        log_activity(
            "WORKFORCE_REASSIGNMENT_REQUESTED",
            user=user,
            resource_type="task",
            resource_id=task_id,
            details=f"reason={reason}",
            ip=client_ip(request),
        )
        return {
            "message": "Reassignment request sent.",
            "task_id": task_id,
            "reassignment_requested": True,
            "reassignment_reason": reason,
        }
    finally:
        conn.close()


@router.post("/tasks/send-reminders")
def send_task_deadline_reminders(
    request: Request,
    user: Dict[str, Any] = Depends(
        require_roles("Super Admin", "Franchise Owner", "Branch Manager")
    ),
):
    role = _role_key(user.get("role"))
    today = date.today()
    tomorrow = today + timedelta(days=1)
    conn = get_connection()
    try:
        sql = """
            SELECT t.task_id, t.title, t.due_date, t.assigned_to, t.branch_id, t.franchise_id
            FROM tasks t
            JOIN users assignee ON assignee.id = t.assigned_to AND assignee.is_active = 1
            WHERE date(t.due_date) <= date(?)
              AND LOWER(TRIM(COALESCE(t.status, ''))) NOT IN ('completed', 'done')
        """
        params: List[Any] = [tomorrow.isoformat()]
        if role == "franchise owner":
            franchise_id = user.get("franchiseId")
            if franchise_id is None:
                deny(user, "Your account is missing its franchise scope", "franchise")
            sql += """
                AND t.franchise_id = ?
                AND t.branch_id IN (SELECT branch_id FROM branches WHERE franchise_id = ?)
                AND assignee.franchise_id = ?
                AND assignee.branch_id = t.branch_id
            """
            params.extend([franchise_id, franchise_id, franchise_id])
        elif role == "branch manager":
            branch_id = user.get("branchId")
            if branch_id is None:
                deny(user, "Your account is missing its branch scope", "branch")
            sql += " AND t.branch_id = ? AND assignee.branch_id = ?"
            params.extend([branch_id, branch_id])

        eligible_tasks = conn.execute(sql, params).fetchall()
        sent_count = 0
        duplicate_count = 0
        for task in eligible_tasks:
            if task["assigned_to"] is None:
                continue
            result = NotificationService.send_to_user(
                user_id=task["assigned_to"],
                title=f"Task deadline reminder: {task['title']}",
                message=f"This task is due {task['due_date']}. Please review its status.",
                category="Operations",
                priority="High",
                action_route="/workforce",
                related_record_type="TASK",
                related_record_id=task["task_id"],
                idempotency_key=f"task_deadline_reminder_{task['task_id']}_{today.isoformat()}",
            )
            if result.get("is_duplicate"):
                duplicate_count += 1
            else:
                sent_count += 1

        log_activity(
            "WORKFORCE_TASK_DEADLINE_REMINDERS_SENT",
            user=user,
            resource_type="task",
            details=f"Sent {sent_count}; duplicate reminders skipped {duplicate_count}",
            ip=client_ip(request),
        )
        return {
            "reminders_sent": sent_count,
            "already_notified": duplicate_count,
            "eligible_tasks": len(eligible_tasks),
        }
    finally:
        conn.close()


@router.get("/attendance")
def list_attendance(
    work_date: Optional[str] = Query(default=None),
    range_mode: Optional[str] = Query(default="today"),
    user: Dict[str, Any] = Depends(get_current_user),
):
    range_key = (range_mode or "today").strip().lower()
    if range_key not in {"today", "weekly", "monthly"}:
        raise HTTPException(
            status_code=422,
            detail="range_mode must be one of: today, weekly, monthly.",
        )

    target_date = work_date or date.today().isoformat()
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        sql = """
            SELECT
                al.*,
                u.full_name AS staff_name,
                u.role AS staff_role,
                u.role AS role,
                COALESCE(b.branch_name, u.branch_name) AS branch_name
            FROM attendance_logs al
            JOIN users u ON al.user_id = u.id
            LEFT JOIN branches b ON al.branch_id = b.branch_id
        """
        if range_key == "today":
            sql += " WHERE al.work_date = ?"
            params: List[Any] = [target_date]
        elif range_key == "weekly":
            sql += " WHERE al.work_date >= date(?, '-6 days') AND al.work_date <= ?"
            params = [target_date, target_date]
        else:
            sql += " WHERE al.work_date >= date(?, '-29 days') AND al.work_date <= ?"
            params = [target_date, target_date]

        if role == "super admin":
            pass
        elif role == "franchise owner":
            sql += " AND al.franchise_id = ?"
            params.append(user.get("franchiseId"))
        elif role == "branch manager":
            sql += " AND al.branch_id = ?"
            params.append(user.get("branchId"))
        else:
            sql += " AND al.user_id = ?"
            params.append(user.get("userId"))

        if range_key == "today":
            sql += " ORDER BY u.full_name ASC"
        else:
            sql += " ORDER BY al.work_date DESC, al.attendance_id DESC"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        return {"attendance": rows, "date": target_date, "count": len(rows)}
    finally:
        conn.close()


@router.post("/attendance/punch")
def punch_attendance(
    payload: PunchRequest,
    user: Dict[str, Any] = Depends(get_current_user),
):
    action = payload.action.strip().lower()
    if action not in {"punch_in", "punch_out"}:
        raise HTTPException(status_code=400, detail="action must be punch_in or punch_out")

    today_str = date.today().isoformat()
    now_time = datetime.now().strftime("%H:%M:%S")
    conn = get_connection()
    try:
        u_row = conn.execute(
            "SELECT id, franchise_id, branch_id FROM users WHERE id = ?",
            (user.get("userId"),),
        ).fetchone()
        if not u_row:
            raise HTTPException(status_code=404, detail="User not found")

        existing = conn.execute(
            "SELECT * FROM attendance_logs WHERE user_id = ? AND work_date = ?",
            (u_row["id"], today_str),
        ).fetchone()

        if action == "punch_in":
            if existing:
                conn.execute(
                    "UPDATE attendance_logs SET punch_in = COALESCE(punch_in, ?), status = 'Checked In' WHERE attendance_id = ?",
                    (now_time, existing["attendance_id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO attendance_logs (user_id, franchise_id, branch_id, work_date, punch_in, status)
                    VALUES (?, ?, ?, ?, ?, 'Checked In')
                    """,
                    (u_row["id"], u_row["franchise_id"], u_row["branch_id"], today_str, now_time),
                )
        else:
            if not existing:
                raise HTTPException(status_code=400, detail="Punch in before punching out")
            conn.execute(
                "UPDATE attendance_logs SET punch_out = ?, status = 'Checked Out' WHERE attendance_id = ?",
                (now_time, existing["attendance_id"]),
            )

        conn.commit()
        row = dict(
            conn.execute(
                "SELECT * FROM attendance_logs WHERE user_id = ? AND work_date = ?",
                (u_row["id"], today_str),
            ).fetchone()
        )
        return {"attendance": row}
    finally:
        conn.close()


@router.post("/agent/analyze")
def workforce_agent_analyze(
    branch_id: Optional[int] = Query(default=None),
    question: Optional[str] = Query(default=None),
    user: Dict[str, Any] = Depends(require_roles("Super Admin", "Franchise Owner", "Branch Manager")),
):
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        scoped_branch_id = branch_id
        scoped_franchise_id = user.get("franchiseId")

        if role == "branch manager":
            if branch_id is not None and branch_id != user.get("branchId"):
                b_fran = _get_branch_franchise_id(conn, branch_id)
                if not can_access_branch(user, branch_id, b_fran):
                    deny(user, "Cannot analyze workload for another branch", "branch", branch_id)
            scoped_branch_id = user.get("branchId")
        elif role == "franchise owner" and branch_id is not None:
            b_fran = _get_branch_franchise_id(conn, branch_id)
            if not can_access_branch(user, branch_id, b_fran):
                deny(user, "Cannot analyze workload outside your franchise", "branch", branch_id)
        elif role == "super admin":
            scoped_franchise_id = None if branch_id is None else _get_branch_franchise_id(conn, branch_id)

        result = analyze_branch_workload(
            conn,
            franchise_id=scoped_franchise_id,
            branch_id=scoped_branch_id,
            question=question,
        )
        return result
    finally:
        conn.close()
