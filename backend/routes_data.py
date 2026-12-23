import logging
import re
import uuid
from datetime import date, datetime, timezone
from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Header, Query
from pydantic import BaseModel, Field
from database.db_connection import get_connection
from backend.auth_utils import decode_access_token
from backend.schemas import ChatRequest, ChatResponse

router = APIRouter(tags=["Data & Operations Intelligence"])
logger = logging.getLogger(__name__)

def get_auth_user(authorization: Optional[str] = Header(None)):
    """Authenticate and extract user claims from Authorization header."""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required. Please sign in."
        )
    parts = authorization.split(" ")
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization token format."
        )
    token = parts[1]
    
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid token."
        )
    return payload

# Helper function to query tasks with strict scoping
def query_scoped_tasks(user_claims: dict, req_branch_id: Optional[int] = None, req_franchise_id: Optional[int] = None):
    role = user_claims.get("role")
    user_id = user_claims.get("userId")
    user_branch_id = user_claims.get("branchId")
    user_franchise_id = user_claims.get("franchiseId")

    conn = get_connection()
    cursor = conn.cursor()

    base_query = """
        SELECT t.task_id, t.title, t.description, t.assigned_to, t.assigned_by,
               t.branch_id, t.franchise_id, t.due_date, t.priority, t.status,
               u.full_name as assignee_name, u.role as assignee_role,
               b.branch_name, f.franchise_name
        FROM tasks t
        LEFT JOIN users u ON t.assigned_to = u.id
        LEFT JOIN branches b ON t.branch_id = b.branch_id
        LEFT JOIN franchises f ON t.franchise_id = f.franchise_id
    """

    # 1. Staff Level Isolation: strictly own tasks only
    if role == "Staff":
        cursor.execute(base_query + " WHERE t.assigned_to = ? ORDER BY t.due_date ASC", (user_id,))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, "Personal (Staff Level)"

    # 2. Branch Manager Level Isolation: strictly own branch only
    elif role == "Branch Manager":
        if req_branch_id and req_branch_id != user_branch_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Branch Managers are restricted to their assigned branch (Branch #{user_branch_id})."
            )
        cursor.execute(base_query + " WHERE t.branch_id = ? ORDER BY t.due_date ASC", (user_branch_id,))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, f"Branch Level (Branch #{user_branch_id})"

    # 3. Franchise Owner Level Isolation: strictly own franchise only
    elif role == "Franchise Owner":
        if req_franchise_id and req_franchise_id != user_franchise_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Franchise Owners cannot access tasks outside their franchise (Franchise #{user_franchise_id})."
            )
        cursor.execute(base_query + " WHERE t.franchise_id = ? ORDER BY t.due_date ASC", (user_franchise_id,))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, f"Franchise Level (Franchise #{user_franchise_id})"

    # 4. Super Admin Level: Network-wide
    elif role == "Super Admin":
        query = base_query
        params = []
        if req_branch_id:
            query += " WHERE t.branch_id = ?"
            params.append(req_branch_id)
        elif req_franchise_id:
            query += " WHERE t.franchise_id = ?"
            params.append(req_franchise_id)
        query += " ORDER BY t.due_date ASC"
        cursor.execute(query, tuple(params))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, "Global Network (Super Admin)"

    conn.close()
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

@router.get("/workforce/tasks")
def get_tasks(
    requested_branch_id: Optional[int] = Query(None),
    requested_franchise_id: Optional[int] = Query(None),
    authorization: Optional[str] = Header(None)
):
    user = get_auth_user(authorization)
    try:
        records, scope = query_scoped_tasks(user, requested_branch_id, requested_franchise_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Workforce tasks query failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to load workforce tasks.",
        ) from exc
    return {
        "tasks": records,
        "count": len(records),
        "data_scope": scope,
        "authorized_role": user.get("role")
    }

# Helper function to query bookings with strict scoping
def query_scoped_bookings(user_claims: dict, req_branch_id: Optional[int] = None, req_franchise_id: Optional[int] = None):
    role = user_claims.get("role")
    user_id = user_claims.get("userId")
    user_branch_id = user_claims.get("branchId")
    user_franchise_id = user_claims.get("franchiseId")

    conn = get_connection()
    cursor = conn.cursor()

    base_query = """
        SELECT bk.booking_id, bk.booking_reference, bk.customer_name, bk.package_name,
               bk.branch_id, bk.franchise_id, bk.assigned_staff_id, bk.travel_date,
               bk.pax, bk.amount, bk.status, b.branch_name, f.franchise_name,
               u.full_name as assigned_staff_name
        FROM bookings bk
        LEFT JOIN branches b ON bk.branch_id = b.branch_id
        LEFT JOIN franchises f ON bk.franchise_id = f.franchise_id
        LEFT JOIN users u ON bk.assigned_staff_id = u.id
    """

    # 1. Staff Level Isolation: strictly assigned bookings
    if role == "Staff":
        cursor.execute(base_query + " WHERE bk.assigned_staff_id = ? ORDER BY bk.travel_date ASC", (user_id,))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, "Personal (Staff Level)"

    # 2. Branch Manager Level Isolation: strictly own branch
    elif role == "Branch Manager":
        if req_branch_id and req_branch_id != user_branch_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Cannot view bookings outside your assigned branch ({user_branch_id})."
            )
        cursor.execute(base_query + " WHERE bk.branch_id = ? ORDER BY bk.travel_date ASC", (user_branch_id,))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, f"Branch Level (Branch #{user_branch_id})"

    # 3. Franchise Owner Level Isolation: strictly own franchise
    elif role == "Franchise Owner":
        if req_franchise_id and req_franchise_id != user_franchise_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Cannot view bookings outside your franchise ({user_franchise_id})."
            )
        cursor.execute(base_query + " WHERE bk.franchise_id = ? ORDER BY bk.travel_date ASC", (user_franchise_id,))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, f"Franchise Level (Franchise #{user_franchise_id})"

    # 4. Super Admin Level: Network-wide
    elif role == "Super Admin":
        query = base_query
        params = []
        if req_branch_id:
            query += " WHERE bk.branch_id = ?"
            params.append(req_branch_id)
        elif req_franchise_id:
            query += " WHERE bk.franchise_id = ?"
            params.append(req_franchise_id)
        query += " ORDER BY bk.travel_date ASC"
        cursor.execute(query, tuple(params))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, "Global Network (Super Admin)"

    conn.close()
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

@router.get("/bookings")
def get_bookings(
    requested_branch_id: Optional[int] = Query(None),
    requested_franchise_id: Optional[int] = Query(None),
    authorization: Optional[str] = Header(None)
):
    user = get_auth_user(authorization)
    try:
        records, scope = query_scoped_bookings(user, requested_branch_id, requested_franchise_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Bookings query failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to load bookings.",
        ) from exc
    return {
        "bookings": records,
        "count": len(records),
        "data_scope": scope,
        "authorized_role": user.get("role")
    }


# ==============================================================================
# TASK STATUS & CREATION (Module 4 - Workforce & Tasks Agent)
# ==============================================================================

TASK_STATUS_VALUES = {"Pending", "In Progress", "Completed"}
TASK_PRIORITY_VALUES = {"Low", "Medium", "High", "Critical"}


def _normalize_task_status(value: str) -> str:
    normalized = (value or "").strip().lower()
    mapping = {
        "pending": "Pending",
        "in progress": "In Progress",
        "in_progress": "In Progress",
        "in-progress": "In Progress",
        "completed": "Completed",
        "complete": "Completed",
        "done": "Completed",
    }
    if normalized not in mapping:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid task status '{value}'. Allowed: Pending, In Progress, Completed.",
        )
    return mapping[normalized]


def _normalize_task_priority(value: Optional[str]) -> str:
    if not value:
        return "Medium"
    normalized = value.strip().title()
    if normalized not in TASK_PRIORITY_VALUES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid priority '{value}'. Allowed: Low, Medium, High, Critical.",
        )
    return normalized


def _fetch_task_for_update(conn, task_id: int):
    row = conn.execute(
        "SELECT task_id, title, assigned_to, assigned_by, branch_id, franchise_id, status FROM tasks WHERE task_id = ?",
        (task_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    return row


def _assert_task_write_scope(user: dict, task_row):
    """Raise 404 (IDOR hygiene) when the caller cannot touch this task."""
    role = user.get("role")
    if role == "Super Admin":
        return
    if role == "Staff":
        if task_row["assigned_to"] != user.get("userId"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
        return
    if role == "Branch Manager":
        if task_row["branch_id"] != user.get("branchId"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
        return
    if role == "Franchise Owner":
        if task_row["franchise_id"] != user.get("franchiseId"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")


class TaskStatusUpdate(BaseModel):
    status: str = Field(..., min_length=1, max_length=30)


# Strict cap on simultaneously open (non-Completed) tasks per assignee.
# Enforced server-side at creation and when a completed task is reopened.
MAX_OPEN_TASKS_PER_ASSIGNEE = 4

_OPEN_TASK_LIMIT_MESSAGE = (
    "This employee has reached the maximum limit of 4 open tasks. "
    "Complete an existing task before assigning another."
)


def _count_open_tasks(conn, assignee_id: int, exclude_task_id: Optional[int] = None) -> int:
    if exclude_task_id is None:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM tasks WHERE assigned_to = ? AND status != 'Completed'",
            (assignee_id,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM tasks WHERE assigned_to = ? AND status != 'Completed' AND task_id != ?",
            (assignee_id, exclude_task_id),
        ).fetchone()
    return int(row["cnt"])


@router.patch("/workforce/tasks/{task_id}/status")
def update_task_status(
    task_id: int,
    payload: TaskStatusUpdate,
    authorization: Optional[str] = Header(None),
):
    """Update a task's status. Staff may only update tasks assigned to them;
    managers/owners are limited to their branch/franchise scope."""
    user = get_auth_user(authorization)
    new_status = _normalize_task_status(payload.status)
    conn = get_connection()
    try:
        task = _fetch_task_for_update(conn, task_id)
        _assert_task_write_scope(user, task)
        # Reopening a completed task adds one open task — enforce the same
        # per-assignee cap as creation, inside the write transaction.
        if task["status"] == "Completed" and new_status != "Completed":
            conn.execute("BEGIN IMMEDIATE")
            if _count_open_tasks(conn, task["assigned_to"], exclude_task_id=task_id) >= MAX_OPEN_TASKS_PER_ASSIGNEE:
                raise HTTPException(status_code=409, detail=_OPEN_TASK_LIMIT_MESSAGE)
        conn.execute(
            "UPDATE tasks SET status = ? WHERE task_id = ?",
            (new_status, task_id),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT task_id, title, status, assigned_to, branch_id, franchise_id, due_date, priority FROM tasks WHERE task_id = ?",
            (task_id,),
        ).fetchone()
        return {"task": dict(updated), "updated": True}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail="Unable to update task status.") from exc
    finally:
        conn.close()


class TaskCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    description: Optional[str] = Field(None, max_length=1000)
    assigned_to: int = Field(..., ge=1)
    branch_id: int = Field(..., ge=1)
    due_date: date
    priority: Optional[str] = Field(None, max_length=20)


@router.post("/workforce/tasks", status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreateRequest,
    authorization: Optional[str] = Header(None),
):
    """Create a task assigned to a staff member within the caller's scope.
    Staff cannot create tasks; managers are branch-scoped, owners franchise-scoped."""
    user = get_auth_user(authorization)
    role = user.get("role")
    if role == "Staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff accounts cannot create tasks.",
        )
    if role not in {"Super Admin", "Franchise Owner", "Branch Manager"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

    priority = _normalize_task_priority(payload.priority)
    conn = get_connection()
    try:
        branch = conn.execute(
            "SELECT branch_id, franchise_id, is_active FROM branches WHERE branch_id = ?",
            (payload.branch_id,),
        ).fetchone()
        if not branch or not branch["is_active"]:
            raise HTTPException(status_code=404, detail="Branch not found.")

        if role == "Branch Manager" and payload.branch_id != user.get("branchId"):
            raise HTTPException(status_code=404, detail="Branch not found.")
        if role == "Franchise Owner" and branch["franchise_id"] != user.get("franchiseId"):
            raise HTTPException(status_code=404, detail="Branch not found.")

        assignee = conn.execute(
            "SELECT id, branch_id, role, is_active FROM users WHERE id = ?",
            (payload.assigned_to,),
        ).fetchone()
        if not assignee or not assignee["is_active"]:
            raise HTTPException(status_code=422, detail="Assignee must be an active user.")
        if assignee["branch_id"] != payload.branch_id:
            raise HTTPException(
                status_code=422,
                detail="Assignee must belong to the selected branch.",
            )

        # Enforce the open-task cap atomically: BEGIN IMMEDIATE takes the
        # SQLite write lock up front so the count and the INSERT cannot
        # interleave with a concurrent assignment for the same employee.
        conn.execute("BEGIN IMMEDIATE")
        if _count_open_tasks(conn, payload.assigned_to) >= MAX_OPEN_TASKS_PER_ASSIGNEE:
            raise HTTPException(status_code=409, detail=_OPEN_TASK_LIMIT_MESSAGE)

        cursor = conn.execute(
            """INSERT INTO tasks
               (title, description, assigned_to, assigned_by, branch_id, franchise_id, due_date, priority, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending')""",
            (
                payload.title.strip(),
                (payload.description or "").strip() or None,
                payload.assigned_to,
                user.get("userId"),
                payload.branch_id,
                branch["franchise_id"],
                payload.due_date.isoformat(),
                priority,
            ),
        )
        conn.commit()
        task_id = cursor.lastrowid
        created = conn.execute(
            "SELECT task_id, title, status, assigned_to, branch_id, franchise_id, due_date, priority FROM tasks WHERE task_id = ?",
            (task_id,),
        ).fetchone()
        return {"task": dict(created), "created": True}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail="Unable to create task.") from exc
    finally:
        conn.close()


# ==============================================================================
# BOOKING STATUS & CREATION (Module 3 - Booking & Travel Resources Agent)
# ==============================================================================

BOOKING_STATUS_VALUES = {"Pending", "Confirmed", "Completed", "Cancelled"}


def _fetch_booking_for_update(conn, booking_id: int):
    row = conn.execute(
        "SELECT booking_id, booking_reference, status, branch_id, franchise_id FROM bookings WHERE booking_id = ?",
        (booking_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
    return row


def _assert_booking_write_scope(user: dict, booking_row):
    """Raise 404 (IDOR hygiene) when the caller cannot modify this booking."""
    role = user.get("role")
    if role == "Super Admin":
        return
    if role == "Staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff accounts cannot modify bookings.",
        )
    if role == "Branch Manager":
        if booking_row["branch_id"] != user.get("branchId"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
        return
    if role == "Franchise Owner":
        if booking_row["franchise_id"] != user.get("franchiseId"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")


class BookingStatusUpdate(BaseModel):
    status: str = Field(..., min_length=1, max_length=20)


@router.patch("/bookings/{booking_id}/status")
def update_booking_status(
    booking_id: int,
    payload: BookingStatusUpdate,
    authorization: Optional[str] = Header(None),
):
    """Update a booking's status (confirm, complete, cancel) within caller scope."""
    user = get_auth_user(authorization)
    new_status = (payload.status or "").strip().title()
    if new_status not in BOOKING_STATUS_VALUES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid booking status '{payload.status}'. Allowed: Pending, Confirmed, Completed, Cancelled.",
        )
    conn = get_connection()
    try:
        booking = _fetch_booking_for_update(conn, booking_id)
        _assert_booking_write_scope(user, booking)
        if booking["status"] == "Cancelled":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cancelled bookings cannot be modified.",
            )
        conn.execute(
            "UPDATE bookings SET status = ? WHERE booking_id = ?",
            (new_status, booking_id),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT booking_id, booking_reference, status, branch_id, franchise_id FROM bookings WHERE booking_id = ?",
            (booking_id,),
        ).fetchone()
        return {"booking": dict(updated), "updated": True}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail="Unable to update booking status.") from exc
    finally:
        conn.close()


class BookingCreateRequest(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=200)
    package_name: str = Field(..., min_length=2, max_length=200)
    branch_id: int = Field(..., ge=1)
    travel_date: date
    pax: int = Field(..., ge=1, le=50)
    amount: float = Field(..., ge=0)
    assigned_staff_id: Optional[int] = Field(None, ge=1)
    status: str = Field("Pending", max_length=20)


@router.post("/bookings", status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreateRequest,
    authorization: Optional[str] = Header(None),
):
    """Create a booking. Non-admin callers are restricted to their own
    branch (Staff/Branch Manager) or franchise (Franchise Owner)."""
    user = get_auth_user(authorization)
    role = user.get("role")
    if role not in {"Super Admin", "Franchise Owner", "Branch Manager", "Staff"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

    initial_status = (payload.status or "Pending").strip().title()
    if initial_status not in {"Pending", "Confirmed"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New bookings can only be created with status Pending or Confirmed.",
        )

    conn = get_connection()
    try:
        branch = conn.execute(
            "SELECT branch_id, franchise_id, is_active FROM branches WHERE branch_id = ?",
            (payload.branch_id,),
        ).fetchone()
        if not branch or not branch["is_active"]:
            raise HTTPException(status_code=404, detail="Branch not found.")

        if role in {"Staff", "Branch Manager"} and payload.branch_id != user.get("branchId"):
            raise HTTPException(status_code=404, detail="Branch not found.")
        if role == "Franchise Owner" and branch["franchise_id"] != user.get("franchiseId"):
            raise HTTPException(status_code=404, detail="Branch not found.")

        if payload.assigned_staff_id is not None:
            staff = conn.execute(
                "SELECT id, branch_id, role, is_active FROM users WHERE id = ?",
                (payload.assigned_staff_id,),
            ).fetchone()
            if not staff or not staff["is_active"] or staff["role"] != "Staff":
                raise HTTPException(status_code=422, detail="Assigned staff must be an active Staff user.")
            if staff["branch_id"] != payload.branch_id:
                raise HTTPException(status_code=422, detail="Assigned staff must belong to the booking branch.")

        placeholder = f"PENDING-{uuid.uuid4().hex[:16]}"
        cursor = conn.execute(
            """INSERT INTO bookings
               (booking_reference, customer_name, package_name, branch_id, franchise_id,
                assigned_staff_id, travel_date, pax, amount, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                placeholder, payload.customer_name.strip(), payload.package_name.strip(),
                payload.branch_id, branch["franchise_id"], payload.assigned_staff_id,
                payload.travel_date.isoformat(), payload.pax, payload.amount, initial_status,
            ),
        )
        booking_id = cursor.lastrowid
        reference = f"TS-BK-{date.today().year}-{900 + booking_id:03d}"
        conn.execute(
            "UPDATE bookings SET booking_reference = ? WHERE booking_id = ?",
            (reference, booking_id),
        )
        conn.commit()
        created = conn.execute(
            """SELECT bk.booking_id, bk.booking_reference, bk.customer_name, bk.package_name,
                      bk.branch_id, bk.franchise_id, bk.assigned_staff_id, bk.travel_date,
                      bk.pax, bk.amount, bk.status, b.branch_name, f.franchise_name
               FROM bookings bk
               LEFT JOIN branches b ON bk.branch_id = b.branch_id
               LEFT JOIN franchises f ON bk.franchise_id = f.franchise_id
               WHERE bk.booking_id = ?""",
            (booking_id,),
        ).fetchone()
        return {"booking": dict(created), "created": True}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail="Unable to create booking.") from exc
    finally:
        conn.close()


# ==============================================================================
# TRAVELSPHERE AI ASSISTANT ENDPOINT (ROLE-AWARE INTELLIGENCE)
# ==============================================================================
@router.post("/assistant/chat", response_model=ChatResponse)
def assistant_chat(req: ChatRequest, authorization: Optional[str] = Header(None)):
    """
    Role-aware TravelSphere AI Assistant:
    Retrieves information strictly bounded by the user's role and data scope.
    """
    user = get_auth_user(authorization)
    from backend.finance_agent import answer_finance_question

    # Optional UI context: the branch selected in the app header plus any
    # explicit reporting period. The selection can only NARROW the caller's
    # permitted scope — _finance_scope still enforces RBAC server-side.
    context = req.context or {}
    context_branch = context.get("branch") or context.get("branch_name")
    context_start = context.get("start_date")
    context_end = context.get("end_date")
    if not isinstance(context_start, str):
        context_start = None
    if not isinstance(context_end, str):
        context_end = None

    selected_branch_id = None
    if context_branch:
        branch_name = str(context_branch).strip()
        if branch_name and branch_name.casefold() not in {
            "all branches", "all", "network", "network-wide", "network wide",
        }:
            conn = get_connection()
            try:
                row = conn.execute(
                    """SELECT branch_id, branch_name FROM branches
                       WHERE is_active = 1
                         AND (LOWER(branch_name) = LOWER(?) OR LOWER(city) = LOWER(?))""",
                    (branch_name, branch_name),
                ).fetchone()
            finally:
                conn.close()
            if row is None:
                return ChatResponse(
                    reply=(
                        "**[TravelSphere Ops AI - Branch Scope]**\n\n"
                        f"The selected branch \"{branch_name}\" does not match any active branch. "
                        "Please choose a valid branch from the branch selector and try again."
                    ),
                    data_scope="Assistant (Invalid Branch)",
                    authorized_role=user.get("role"),
                    records_accessed=0,
                    is_demo=False,
                )
            selected_branch_id = row["branch_id"]

    try:
        finance_answer = answer_finance_question(
            req.message,
            user,
            start_date=context_start,
            end_date=context_end,
            branch_id=selected_branch_id,
        )
    except HTTPException as exc:
        return ChatResponse(
            reply=(
                "**[TravelSphere Ops AI - Finance Scope]**\n\n"
                f"{exc.detail}"
            ),
            data_scope="Finance (Scope Restricted)",
            authorized_role=user.get("role"),
            records_accessed=0,
            is_demo=False,
        )
    if finance_answer is not None:
        return ChatResponse(**finance_answer)
    role = user.get("role")
    user_id = user.get("userId")
    branch_id = user.get("branchId")
    franchise_id = user.get("franchiseId")
    query = req.message.lower().strip()

    # Booking reference lookup (e.g. "BK-2026-001" or "TS-BK-2026-901"),
    # strictly bounded by the caller's role scope.
    ref_match = re.search(r"(?:TS-)?BK-\d{4}-\d{3,}", req.message, re.IGNORECASE)
    if ref_match:
        reference = ref_match.group(0).upper()
        candidates = {reference}
        if reference.startswith("TS-"):
            candidates.add(reference[3:])
        else:
            candidates.add(f"TS-{reference}")

        scope_clauses = []
        scope_params = []
        if role == "Staff":
            scope_clauses.append("bk.assigned_staff_id = ?")
            scope_params.append(user_id)
        elif role == "Branch Manager":
            scope_clauses.append("bk.branch_id = ?")
            scope_params.append(branch_id)
        elif role == "Franchise Owner":
            scope_clauses.append("bk.franchise_id = ?")
            scope_params.append(franchise_id)

        conditions = ["bk.booking_reference IN (" + ", ".join("?" for _ in candidates) + ")"]
        conditions.extend(scope_clauses)
        conn = None
        try:
            conn = get_connection()
            row = conn.execute(
                """SELECT bk.booking_id, bk.booking_reference, bk.customer_name, bk.package_name,
                          bk.branch_id, bk.franchise_id, bk.assigned_staff_id, bk.travel_date,
                          bk.pax, bk.amount, bk.status, b.branch_name, f.franchise_name,
                          u.full_name as assigned_staff_name
                   FROM bookings bk
                   LEFT JOIN branches b ON bk.branch_id = b.branch_id
                   LEFT JOIN franchises f ON bk.franchise_id = f.franchise_id
                   LEFT JOIN users u ON bk.assigned_staff_id = u.id
                   WHERE """ + " AND ".join(conditions),
                tuple(sorted(candidates) + scope_params),
            ).fetchone()
        except Exception as exc:
            if conn is not None:
                conn.close()
            logger.exception("Assistant booking lookup failed for reference %s", reference)
            return ChatResponse(
                reply=(
                    "**[TravelSphere Ops AI - Booking Lookup]**\n\n"
                    "The booking lookup could not be completed right now due to a "
                    "temporary data service error. Please try again shortly."
                ),
                data_scope="Booking Lookup (Unavailable)",
                authorized_role=role,
                records_accessed=0,
                is_demo=False,
            )

        if row:
            conn.close()
            amount = float(row["amount"] or 0)
            reply = (
                f"**[TravelSphere Ops AI - Booking Lookup]**\n\n"
                f"Booking **{row['booking_reference']}** found within your {role} scope:\n"
                f"• **Customer**: {row['customer_name']}\n"
                f"• **Package**: {row['package_name']}\n"
                f"• **Branch**: {row['branch_name'] or 'Unassigned'}"
                + (f" ({row['franchise_name']})" if row["franchise_name"] else "") + "\n"
                f"• **Travel date**: {row['travel_date']}\n"
                f"• **Passengers**: {row['pax']}\n"
                f"• **Amount**: ₹{amount:,.2f}\n"
                f"• **Status**: {row['status']}\n"
                + (f"• **Assigned staff**: {row['assigned_staff_name']}\n" if row["assigned_staff_name"] else "")
            )
            return ChatResponse(
                reply=reply,
                data_scope="Booking Lookup (Role-Scoped)",
                authorized_role=role,
                records_accessed=1,
                is_demo=False,
            )

        conn.close()
        return ChatResponse(
            reply=(
                f"**[TravelSphere Ops AI - Booking Lookup]**\n\n"
                f"No booking with reference **{reference}** was found in your authorized scope. "
                "The reference may not exist, or it may belong to a branch/franchise outside your permissions."
            ),
            data_scope="Booking Lookup (Role-Scoped)",
            authorized_role=role,
            records_accessed=0,
            is_demo=False,
        )

    conn = get_connection()
    cursor = conn.cursor()

    if role == "Super Admin":
        cursor.execute("SELECT COUNT(*) as active_branches FROM branches WHERE is_active = 1")
        active_branches = cursor.fetchone()["active_branches"]
        cursor.execute(
            "SELECT COALESCE(SUM(revenue), 0) as rev, COALESCE(SUM(bookings), 0) as bks FROM performance_records"
        )
        perf = cursor.fetchone()
        cursor.execute("SELECT COUNT(*) as cnt FROM registration_requests WHERE status = 'PENDING'")
        pending_regs = cursor.fetchone()["cnt"]
        cursor.execute("SELECT COUNT(*) as cnt FROM tasks WHERE status != 'Completed'")
        open_tasks = cursor.fetchone()["cnt"]
        conn.close()

        reply = (
            f"**[TravelSphere Ops AI - Global Network Scope]**\n\n"
            f"Live network operations summary:\n"
            f"• **Active Branches**: {active_branches}\n"
            f"• **Recorded Revenue**: ₹{float(perf['rev']):,.2f} across {int(perf['bks'])} logged bookings\n"
            f"• **Open Tasks**: {open_tasks}\n"
            f"• **Pending Registrations**: {pending_regs}\n\n"
            f"Data retrieved directly from live SQLite records. Ask a specific finance question for detailed branch analytics."
        )
        return ChatResponse(
            reply=reply,
            data_scope="Global Network (Super Admin)",
            authorized_role=role,
            records_accessed=active_branches,
            is_demo=False
        )

    elif role == "Franchise Owner":
        if franchise_id is None:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Franchise scope is not assigned to this account."
            )
        cursor.execute("SELECT franchise_name FROM franchises WHERE franchise_id = ?", (franchise_id,))
        f_row = cursor.fetchone()
        franchise_name = f_row["franchise_name"] if f_row else f"Franchise #{franchise_id}"

        cursor.execute(
            "SELECT COUNT(*) as cnt FROM branches WHERE franchise_id = ? AND is_active = 1",
            (franchise_id,)
        )
        branch_count = cursor.fetchone()["cnt"]

        cursor.execute(
            """SELECT COALESCE(SUM(pr.revenue), 0) as rev, COALESCE(SUM(pr.target), 0) as tgt,
                      COALESCE(SUM(pr.bookings), 0) as bks
               FROM performance_records pr
               JOIN branches b ON pr.branch_id = b.branch_id
               WHERE b.franchise_id = ?""",
            (franchise_id,)
        )
        perf = cursor.fetchone()

        cursor.execute(
            "SELECT COUNT(*) as cnt FROM tasks WHERE franchise_id = ? AND status != 'Completed'",
            (franchise_id,)
        )
        open_tasks = cursor.fetchone()["cnt"]
        conn.close()

        rev_val = float(perf["rev"])
        tgt_val = float(perf["tgt"])
        achievement = f"{(rev_val / tgt_val * 100):.1f}%" if tgt_val > 0 else "Unavailable (zero target)"

        reply = (
            f"**[TravelSphere Ops AI - Franchise Scope: {franchise_name}]**\n\n"
            f"Live summary for your franchise:\n"
            f"• **Active Branches**: {branch_count}\n"
            f"• **Recorded Revenue**: ₹{rev_val:,.2f} (Target attainment: {achievement})\n"
            f"• **Logged Bookings**: {int(perf['bks'])}\n"
            f"• **Open Tasks**: {open_tasks}\n\n"
            f"Data from other franchises is restricted by backend authorization."
        )
        return ChatResponse(
            reply=reply,
            data_scope=f"Franchise Level ({franchise_name})",
            authorized_role=role,
            records_accessed=branch_count,
            is_demo=False
        )

    elif role == "Branch Manager":
        if branch_id is None:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Branch scope is not assigned to this account."
            )
        cursor.execute("SELECT branch_name FROM branches WHERE branch_id = ?", (branch_id,))
        b_row = cursor.fetchone()
        branch_name = b_row["branch_name"] if b_row else f"Branch #{branch_id}"

        cursor.execute(
            "SELECT COUNT(*) as bks, COALESCE(SUM(amount), 0) as rev FROM bookings WHERE branch_id = ?",
            (branch_id,)
        )
        bks_stat = cursor.fetchone()

        cursor.execute(
            "SELECT COUNT(*) as tcnt FROM tasks WHERE branch_id = ? AND status != 'Completed'",
            (branch_id,)
        )
        tcnt = cursor.fetchone()["tcnt"]
        conn.close()

        reply = (
            f"**[TravelSphere Ops AI - Branch Scope: {branch_name}]**\n\n"
            f"Live operational summary for your assigned branch:\n"
            f"• **Branch Bookings**: {int(bks_stat['bks'])} (Total amount: ₹{float(bks_stat['rev']):,.2f})\n"
            f"• **Open Branch Tasks**: {tcnt}\n\n"
            f"Other branches and franchise-wide financial records are restricted from this view."
        )
        return ChatResponse(
            reply=reply,
            data_scope=f"Branch Operations ({branch_name})",
            authorized_role=role,
            records_accessed=int(bks_stat["bks"]) + tcnt,
            is_demo=False
        )

    elif role == "Staff":
        if user_id is None:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User identity is missing from authentication token."
            )
        cursor.execute(
            "SELECT COUNT(*) as cnt FROM tasks WHERE assigned_to = ? AND status != 'Completed'",
            (user_id,)
        )
        tcount = cursor.fetchone()["cnt"]

        cursor.execute(
            "SELECT COUNT(*) as cnt FROM bookings WHERE assigned_staff_id = ?",
            (user_id,)
        )
        bcount = cursor.fetchone()["cnt"]
        conn.close()

        reply = (
            f"**[TravelSphere Ops AI - Personal Staff Scope]**\n\n"
            f"Live personal summary:\n"
            f"• **Your Open Tasks**: {tcount}\n"
            f"• **Your Assigned Bookings**: {bcount}\n\n"
            f"Financial revenue figures and other employees' records are restricted from your role."
        )
        return ChatResponse(
            reply=reply,
            data_scope="Personal (Staff Level)",
            authorized_role=role,
            records_accessed=tcount + bcount,
            is_demo=False
        )

    conn.close()
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Unauthorized role."
    )
