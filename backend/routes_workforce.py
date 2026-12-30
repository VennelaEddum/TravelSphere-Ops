import re
import secrets
import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator, model_validator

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
from backend.services.checklist_service import (
    get_checklist_templates,
    launch_checklist,
    notify_checklist_assignee,
)
from backend.services.task_service import insert_task_record
from backend.workforce_agent import analyze_branch_workload, workforce_query_notice
from database.db_connection import get_connection

router = APIRouter(prefix="/api/v1/workforce", tags=["Module 4 - Workforce & Tasks"])

DEFAULT_WORK_CAPABILITIES = {
    "claim_unassigned_pool": True,
    "handle_urgent_vip_escalations": False,
    "execute_branch_audit_checklists": False,
}

_BRANCH_QUERY_IGNORED_WORDS = {
    "my", "our", "this", "the", "all", "any", "each", "every", "your",
    "check", "compare", "create", "show", "give", "only", "of", "for",
    "in", "on", "about", "authorized", "assigned", "current", "monthly",
    "overall", "understaffing", "coverage", "audit", "workforce", "minimum",
    "and", "staff", "staffing", "understaffed", "risk", "workload",
    "status", "summary", "overview", "progress", "details", "what", "how",
    "pending", "leaves", "which", "where", "when", "are", "is", "do", "does",
}
_WORKFORCE_QUERY_KEYWORDS = (
    "staff", "understaff", "overload", "underutil", "workload", "capacity",
    "task", "overdue", "blocked", "unassigned", "reassign", "urgent", "assign",
    "attendance", "late", "half", "absent", "punch", "shift", "leave",
    "coverage", "checklist", "audit", "onboard", "compare", "branch",
    "summary", "overview", "status", "sla", "priority", "booking", "team",
    "employee", "risk",
)


def _branch_name_candidate(question: str) -> Optional[str]:
    matches = re.finditer(
        r"\b((?:[a-z][a-z'-]*\s+){0,5}[a-z][a-z'-]*)\s+(?:branch|outlet|office)\b",
        question,
        re.IGNORECASE,
    )
    candidates = []
    for match in matches:
        words = [
            word for word in match.group(1).casefold().split()
            if word not in _BRANCH_QUERY_IGNORED_WORDS
        ]
        if words:
            candidates.append(" ".join(words))
    return candidates[-1] if candidates else None


def _person_query_name(question: str) -> Optional[str]:
    patterns = (
        r"\bhow\s+is\s+(.+?)\s+doing\b",
        r"\bworkload\s+of\s+(.+?)(?:[?.!,]|$)",
        r"\btasks?\s+for\s+(.+?)(?:[?.!,]|$)",
        r"\bstatus\s+of\s+(.+?)(?:[?.!,]|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, question, re.IGNORECASE)
        if match:
            return re.sub(r"\s+", " ", match.group(1)).strip(" \t\r\n?.!,")
    return None


def _normalize_staff_phone(value: Optional[str]) -> Optional[str]:
    if value is None or not value.strip():
        return None
    normalized = re.sub(r"[\s-]", "", value)
    if not (re.fullmatch(r"[6-9]\d{9}", normalized) or re.fullmatch(r"\+[1-9]\d{9,14}", normalized)):
        raise ValueError("Phone must be a 10-digit Indian mobile or valid E.164 number.")
    return normalized


def _normalize_work_capabilities(value: Dict[str, bool]) -> Dict[str, bool]:
    if set(value) - set(DEFAULT_WORK_CAPABILITIES):
        raise ValueError("Unknown operational capability.")
    return {
        key: value.get(key, default_value)
        for key, default_value in DEFAULT_WORK_CAPABILITIES.items()
    }


def _get_staff_work_capabilities(conn, user_id: int) -> Dict[str, bool]:
    row = conn.execute(
        "SELECT work_capabilities FROM staff_profiles WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    capabilities = dict(DEFAULT_WORK_CAPABILITIES)
    if row and row["work_capabilities"]:
        try:
            stored = json.loads(row["work_capabilities"])
        except (TypeError, json.JSONDecodeError):
            stored = {}
        if isinstance(stored, dict):
            for key, default_value in DEFAULT_WORK_CAPABILITIES.items():
                if isinstance(stored.get(key), bool):
                    capabilities[key] = stored[key]
                else:
                    capabilities[key] = default_value
    return capabilities


class StaffProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=30)
    title: Optional[str] = Field(default=None, min_length=1, max_length=100)
    department: Optional[str] = Field(default=None, max_length=80)
    shift_timing: Optional[str] = Field(default=None, max_length=80)
    work_capabilities: Optional[Dict[str, bool]] = None
    is_active: Optional[bool] = None

    @field_validator("full_name")
    @classmethod
    def validate_profile_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        normalized = value.strip()
        if not re.fullmatch(r"[A-Za-z][A-Za-z\s.\-']{1,79}", normalized):
            raise ValueError("Full name must be 2-80 letters and common name punctuation.")
        return normalized

    @field_validator("phone")
    @classmethod
    def normalize_profile_phone(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_staff_phone(value)

    @field_validator("work_capabilities")
    @classmethod
    def validate_profile_work_capabilities(
        cls, value: Optional[Dict[str, bool]]
    ) -> Optional[Dict[str, bool]]:
        return _normalize_work_capabilities(value) if value is not None else None


class StaffCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=30)
    title: str = Field(default="Travel Consultant", min_length=1, max_length=100)
    branch_id: int = Field(ge=1)
    department: Optional[str] = Field(default="Operations", max_length=80)
    shift_timing: Optional[str] = Field(default="09:30 AM - 06:30 PM", max_length=80)
    password: Optional[str] = Field(default=None, min_length=8, max_length=72)
    employee_code: Optional[str] = Field(default=None, min_length=2, max_length=40)
    work_capabilities: Dict[str, bool] = Field(
        default_factory=lambda: dict(DEFAULT_WORK_CAPABILITIES)
    )

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[A-Za-z][A-Za-z\s.\-']{1,79}", normalized):
            raise ValueError("Full name must be 2-80 letters and common name punctuation.")
        return normalized

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("A valid email address is required.")
        return normalized

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_staff_phone(value)

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return None
        if (
            len(value) < 8
            or re.search(r"\s", value)
            or not re.search(r"[A-Z]", value)
            or not re.search(r"[a-z]", value)
            or not re.search(r"\d", value)
            or not re.search(r"[^A-Za-z0-9]", value)
        ):
            raise ValueError(
                "Password must be 8+ characters with uppercase, lowercase, a digit, "
                "a symbol, and no spaces."
            )
        return value

    @field_validator("work_capabilities")
    @classmethod
    def validate_work_capabilities(cls, value: Dict[str, bool]) -> Dict[str, bool]:
        return _normalize_work_capabilities(value)

    @field_validator("employee_code")
    @classmethod
    def normalize_employee_code(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]*", normalized):
            raise ValueError("employee_code may contain only letters, numbers, and hyphens.")
        return normalized


class LeaveCreateRequest(BaseModel):
    leave_type: str = Field(default="Casual Leave", min_length=2, max_length=60)
    start_date: str
    end_date: str
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_iso_date(cls, value: str) -> str:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Dates must use YYYY-MM-DD format.")
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("Date must be a valid calendar date.") from exc
        return value

    @model_validator(mode="after")
    def validate_date_range(self):
        if date.fromisoformat(self.end_date) < date.fromisoformat(self.start_date):
            raise ValueError("end_date cannot be earlier than start_date.")
        return self


class LeaveReviewRequest(BaseModel):
    decision: str
    review_note: Optional[str] = Field(default=None, max_length=300)

    @field_validator("decision", mode="before")
    @classmethod
    def validate_decision(cls, value: Any) -> str:
        if not isinstance(value, str) or value.strip().lower() not in {"approved", "rejected"}:
            raise ValueError("decision must be Approved or Rejected.")
        return value.strip().capitalize()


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
    blocked_reason: Optional[str] = Field(default=None, max_length=300)
    outcome_notes: Optional[str] = Field(default=None, max_length=1000)
    evidence_note: Optional[str] = Field(default=None, max_length=1000)


class TaskReassignmentRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class PunchRequest(BaseModel):
    action: str

    @field_validator("action", mode="before")
    @classmethod
    def validate_action(cls, value: Any) -> str:
        if not isinstance(value, str) or value.strip().lower() not in {"punch_in", "punch_out"}:
            raise ValueError("action must be punch_in or punch_out.")
        return value.strip().lower()

class AttendanceStatusUpdate(BaseModel):
    status: str
    user_id: Optional[int] = Field(default=None, ge=1)
    work_date: Optional[str] = None

    @field_validator("status", mode="before")
    @classmethod
    def validate_status(cls, value: Any) -> str:
        allowed = {"present", "late", "half day", "absent", "on leave"}
        if not isinstance(value, str) or value.strip().lower() not in allowed:
            raise ValueError("status must be Present, Late, Half Day, Absent, or On Leave.")
        return " ".join(part.capitalize() for part in value.strip().split())

    @field_validator("work_date")
    @classmethod
    def validate_work_date(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("work_date must use YYYY-MM-DD format.")
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("work_date must be a valid calendar date.") from exc
        return value


class ChecklistLaunchRequest(BaseModel):
    template_key: str = Field(min_length=1, max_length=80)
    branch_id: int = Field(ge=1)
    assignee_id: Optional[int] = Field(default=None, ge=1)
    custom_tasks: Optional[List[str]] = None
    approved: bool = True


def _sanitize_note(value: Optional[str], limit: int = 300) -> Optional[str]:
    if not value:
        return None
    cleaned = re.sub(r"[\x00-\x1f\x7f]", " ", value)
    return " ".join(cleaned.split())[:limit] or None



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


def _coverage_warning(conn, leave: Dict[str, Any]) -> Dict[str, Any]:
    branch_id = leave.get("branch_id")
    if branch_id is None:
        return {"coverage_warning": False, "coverage_warning_message": None}
    staff = conn.execute(
        """
        SELECT COUNT(*) AS active_count
        FROM users
        WHERE branch_id = ? AND LOWER(COALESCE(role, '')) = 'staff'
          AND COALESCE(is_active, 1) = 1
        """,
        (branch_id,),
    ).fetchone()
    active_count = int(staff["active_count"] or 0)
    approved = conn.execute(
        """
        SELECT COUNT(DISTINCT user_id) AS leave_count
        FROM leave_requests
        WHERE branch_id = ? AND status = 'Approved'
          AND start_date <= ? AND end_date >= ?
        """,
        (branch_id, leave["end_date"], leave["start_date"]),
    ).fetchone()
    leaves_count = int(approved["leave_count"] or 0)
    target_is_already_approved = str(leave.get("status", "")).lower() == "approved"
    if not target_is_already_approved:
        leaves_count += 1
    available_after = max(0, active_count - leaves_count)
    availability_ratio = available_after / active_count if active_count else 0
    bookings = conn.execute(
        """
        SELECT COALESCE(SUM(bookings), 0) AS booking_count
        FROM performance_records
        WHERE branch_id = ? AND record_date BETWEEN ? AND ?
        """,
        (branch_id, leave["start_date"], leave["end_date"]),
    ).fetchone()
    high_booking_volume = int(bookings["booking_count"] or 0) >= 10
    warning = active_count > 0 and availability_ratio < 0.5 or high_booking_volume
    if not warning:
        message = None
    elif high_booking_volume and (active_count == 0 or availability_ratio >= 0.5):
        message = "High recorded booking volume overlaps these leave dates."
    else:
        message = (
            f"Approving this leave would leave {available_after} of {active_count} active "
            "branch staff available (below 50%)."
        )
        if high_booking_volume:
            message += " High recorded booking volume also overlaps these dates."
    return {
        "coverage_warning": warning,
        "coverage_warning_message": message,
        "available_staff_after_approval": available_after,
        "active_branch_staff": active_count,
        "booking_volume": int(bookings["booking_count"] or 0),
    }


@router.get("/staff")
def list_staff(
    branch_id: Optional[int] = Query(default=None),
    include_leadership: bool = Query(default=False),
    role_filter: Optional[str] = Query(default=None, alias="role"),
    department: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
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

        if role_filter and role_filter.strip().lower() != "all":
            sql += " AND LOWER(REPLACE(COALESCE(u.role, ''), '_', ' ')) = LOWER(?)"
            params.append(role_filter.strip())
        if department and department.strip().lower() != "all":
            sql += " AND LOWER(COALESCE(sp.department, 'Operations')) = LOWER(?)"
            params.append(department.strip())
        if search and search.strip():
            like = f"%{search.strip()}%"
            sql += (
                " AND (u.full_name LIKE ? OR u.email LIKE ? OR u.title LIKE ? "
                "OR COALESCE(sp.employee_code, '') LIKE ? OR COALESCE(sp.department, '') LIKE ?)"
            )
            params.extend([like] * 5)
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
    email = payload.email
    full_name = payload.full_name
    title = payload.title.strip()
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

        conn.execute("BEGIN IMMEDIATE")
        if conn.execute(
            "SELECT 1 FROM users WHERE LOWER(email) = ?", (email,)
        ).fetchone():
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        employee_code = payload.employee_code or None
        if employee_code and conn.execute(
            """
            SELECT 1 FROM staff_profiles
            WHERE franchise_id = ? AND UPPER(employee_code) = ?
            """,
            (branch["franchise_id"], employee_code),
        ).fetchone():
            raise HTTPException(status_code=409, detail="employee_code already exists in this franchise.")

        temporary_password = None
        password = payload.password
        onboarding_token = None
        if not password:
            temporary_password = secrets.token_urlsafe(9) + "Aa1!"
            password = temporary_password
            onboarding_token = secrets.token_urlsafe(32)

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
                (user_id, employee_code, franchise_id, department, shift_timing,
                 work_capabilities, onboarding_token, leave_balance, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 15, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                employee_code = excluded.employee_code,
                franchise_id = excluded.franchise_id,
                department = excluded.department,
                shift_timing = excluded.shift_timing,
                work_capabilities = excluded.work_capabilities,
                onboarding_token = excluded.onboarding_token,
                leave_balance = 15,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                user_id,
                employee_code or f"EMP-{user_id:03d}",
                branch["franchise_id"],
                (payload.department or "").strip() or "Operations",
                (payload.shift_timing or "").strip() or "09:30 AM - 06:30 PM",
                json.dumps(payload.work_capabilities, separators=(",", ":"), sort_keys=True),
                onboarding_token,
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
            response["inviteUrl"] = f"/login?invite={onboarding_token}"
        return response
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise HTTPException(status_code=409, detail="A conflicting staff account or employee_code already exists.") from exc
    except Exception:
        conn.rollback()
        raise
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
            "SELECT id, full_name, phone, title, role, is_active, franchise_id, branch_id FROM users WHERE id = ?",
            (target_user_id,),
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Staff member not found")
        if payload.work_capabilities is not None and _role_key(target["role"]) != "staff":
            raise HTTPException(
                status_code=403,
                detail="Operational capabilities can only be updated for Staff accounts.",
            )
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
            and payload.work_capabilities is None
            and payload.is_active is None
        )
        allowed = manager_allowed or self_profile_only
        if not allowed:
            deny(user, "Not authorized to update this staff profile", "user", target_user_id)

        new_name = payload.full_name.strip() if payload.full_name else target["full_name"]
        new_phone = payload.phone.strip() if payload.phone is not None else target["phone"]
        new_title = payload.title.strip() if payload.title is not None else target["title"]
        new_is_active = int(payload.is_active) if payload.is_active is not None else target["is_active"]
        capabilities_json = json.dumps(
            payload.work_capabilities or DEFAULT_WORK_CAPABILITIES,
            separators=(",", ":"),
            sort_keys=True,
        )

        conn.execute(
            "UPDATE users SET full_name = ?, phone = ?, title = ?, is_active = ? WHERE id = ?",
            (new_name, new_phone, new_title, new_is_active, target_user_id),
        )
        conn.execute(
            """
            INSERT INTO staff_profiles
                (user_id, department, shift_timing, work_capabilities, updated_at)
            VALUES (?, COALESCE(?, 'Operations'), COALESCE(?, '09:30 AM - 06:30 PM'), ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                department = COALESCE(?, staff_profiles.department),
                shift_timing = COALESCE(?, staff_profiles.shift_timing),
                work_capabilities = COALESCE(?, staff_profiles.work_capabilities),
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                target_user_id,
                payload.department,
                payload.shift_timing,
                capabilities_json,
                payload.department,
                payload.shift_timing,
                (
                    json.dumps(payload.work_capabilities, separators=(",", ":"), sort_keys=True)
                    if payload.work_capabilities is not None
                    else None
                ),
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
@router.get("/leave-requests")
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
        if role in {"super admin", "franchise owner", "branch manager"}:
            for row in rows:
                row.update(_coverage_warning(conn, row))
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
    days_count = (end_dt - start_dt).days + 1
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        u_row = conn.execute(
            "SELECT id, full_name, franchise_id, branch_id FROM users WHERE id = ?",
            (user.get("userId"),),
        ).fetchone()
        if not u_row:
            raise HTTPException(status_code=404, detail="User not found")
        overlap = conn.execute(
            """
            SELECT leave_id FROM leave_requests
            WHERE user_id = ? AND status IN ('Pending', 'Approved')
              AND start_date <= ? AND end_date >= ?
            LIMIT 1
            """,
            (u_row["id"], end_dt.isoformat(), start_dt.isoformat()),
        ).fetchone()
        if overlap:
            raise HTTPException(
                status_code=409,
                detail="This leave request overlaps an existing pending or approved leave.",
            )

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
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@router.put("/leaves/{leave_id}/review")
def review_leave(
    leave_id: int,
    payload: LeaveReviewRequest,
    request: Request,
    user: Dict[str, Any] = Depends(require_roles("Super Admin", "Franchise Owner", "Branch Manager")),
):
    decision = payload.decision
    sanitized_note = _sanitize_note(payload.review_note)

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        leave = conn.execute("SELECT * FROM leave_requests WHERE leave_id = ?", (leave_id,)).fetchone()
        if not leave:
            raise HTTPException(status_code=404, detail="Leave request not found")

        if (leave["status"] or "").lower() != "pending":
            raise HTTPException(status_code=409, detail=f"Leave request is already {leave['status']}")

        b_fran = _get_branch_franchise_id(conn, leave["branch_id"]) or leave["franchise_id"]
        if not can_access_branch(user, leave["branch_id"], b_fran):
            deny(user, "Cannot review leave request outside your authorized branch/franchise", "leave_request", leave_id)

        updated_count = conn.execute(
            """
            UPDATE leave_requests
            SET status = ?, reviewed_by = ?, review_note = ?, reviewed_at = CURRENT_TIMESTAMP
            WHERE leave_id = ? AND status = 'Pending'
            """,
            (decision, user.get("userId"), sanitized_note, leave_id),
        ).rowcount
        if updated_count != 1:
            raise HTTPException(status_code=409, detail="Leave request was already reviewed.")

        if decision == "Approved":
            conn.execute(
                """
                UPDATE staff_profiles
                SET leave_balance = MAX(0, leave_balance - ?), updated_at = CURRENT_TIMESTAMP
                WHERE user_id = ?
                """,
                (leave["days_count"], leave["user_id"]),
            )
            attendance_target = conn.execute(
                """
                SELECT u.franchise_id, u.branch_id, sp.shift_timing
                FROM users u LEFT JOIN staff_profiles sp ON sp.user_id = u.id
                WHERE u.id = ?
                """,
                (leave["user_id"],),
            ).fetchone()
            leave_day = date.fromisoformat(leave["start_date"])
            leave_end = date.fromisoformat(leave["end_date"])
            while leave_day <= leave_end:
                work_date = leave_day.isoformat()
                conn.execute(
                    """
                    INSERT INTO attendance_logs
                        (user_id, franchise_id, branch_id, work_date, shift_timing, status)
                    VALUES (?, ?, ?, ?, ?, 'On Leave')
                    ON CONFLICT(user_id, work_date) DO UPDATE SET status = 'On Leave'
                    """,
                    (
                        leave["user_id"],
                        attendance_target["franchise_id"],
                        attendance_target["branch_id"],
                        work_date,
                        attendance_target["shift_timing"] or "09:30 AM - 06:30 PM",
                    ),
                )
                leave_day += timedelta(days=1)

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
            details=f"decision={decision}; note={sanitized_note or ''}",
            ip=client_ip(request),
        )
        updated = dict(conn.execute("SELECT * FROM leave_requests WHERE leave_id = ?", (leave_id,)).fetchone())
        updated.update(_coverage_warning(conn, updated))
        return {"leave": updated, **_coverage_warning(conn, updated)}
    except Exception:
        conn.rollback()
        raise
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
        raise HTTPException(
            status_code=422,
            detail="scope must be 'branch' or 'personal'.",
        )

    if scope_key == "personal" and role != "staff":
        raise HTTPException(
            status_code=400,
            detail="Personal task scope is only available to Staff.",
        )

    conn = None

    try:
        conn = get_connection()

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
            if (
                requested_franchise_id is not None
                and requested_franchise_id != user.get("franchiseId")
            ):
                deny(
                    user,
                    "Cannot access tasks outside your franchise",
                    "franchise",
                    requested_franchise_id,
                )

            sql += " AND t.franchise_id = ?"
            params.append(user.get("franchiseId"))

            if requested_branch_id is not None:
                branch_franchise_id = _get_branch_franchise_id(
                    conn, requested_branch_id
                )
                if not can_access_branch(
                    user, requested_branch_id, branch_franchise_id
                ):
                    deny(
                        user,
                        "Cannot access tasks outside your franchise",
                        "branch",
                        requested_branch_id,
                    )

                sql += " AND t.branch_id = ?"
                params.append(requested_branch_id)

        elif role == "branch manager":
            if (
                requested_branch_id is not None
                and requested_branch_id != user.get("branchId")
            ):
                deny(
                    user,
                    "Cannot access tasks outside your branch",
                    "branch",
                    requested_branch_id,
                )

            if (
                requested_franchise_id is not None
                and requested_franchise_id != user.get("franchiseId")
            ):
                deny(
                    user,
                    "Cannot access tasks outside your franchise",
                    "franchise",
                    requested_franchise_id,
                )

            sql += " AND t.branch_id = ?"
            params.append(user.get("branchId"))

        elif role == "staff" and scope_key == "branch":
            branch_id = user.get("branchId")

            if branch_id is None:
                deny(
                    user,
                    "Your account is missing its branch scope",
                    "branch",
                )

            if (
                requested_branch_id is not None
                and requested_branch_id != branch_id
            ):
                deny(
                    user,
                    "Cannot access tasks outside your branch",
                    "branch",
                    requested_branch_id,
                )

            sql += " AND t.branch_id = ?"
            params.append(branch_id)

        else:
            sql += " AND t.assigned_to = ?"
            params.append(user.get("userId"))

        if status and status.lower() != "all":
            sql += " AND LOWER(t.status) = LOWER(?)"
            params.append(_normalize_status(status))

        sql += " ORDER BY t.task_id DESC"

        rows = [
            dict(row)
            for row in conn.execute(sql, params).fetchall()
        ]

        for row in rows:
            row["reassignment_requested"] = bool(
                row.get("reassignment_requested", 0)
            )
            row["reassignment_reason"] = row.get("reassignment_reason")
            row["blocked_reason"] = row.get("blocked_reason")

        if role == "super admin":
            data_scope = "Global Network (Super Admin)"
        elif role == "franchise owner":
            data_scope = (
                f"Franchise Level (Franchise #{user.get('franchiseId')})"
            )
        elif role == "branch manager":
            data_scope = (
                f"Branch Level (Branch #{user.get('branchId')})"
            )
        elif role == "staff" and scope_key == "branch":
            data_scope = (
                f"Branch Task Pool (Branch #{user.get('branchId')})"
            )
        else:
            data_scope = "Personal (Staff Level)"

        return {
            "tasks": rows,
            "count": len(rows),
            "data_scope": data_scope,
            "authorized_role": user.get("role"),
        }

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while retrieving tasks.",
        ) from exc

    finally:
        if conn is not None:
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
        if norm_status != "Pending":
            raise HTTPException(status_code=422, detail="New tasks must start in Pending status.")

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
            """
            SELECT task_id, title, branch_id, priority, checklist_category
            FROM tasks WHERE task_id = ?
            """,
            (task_id,),
        ).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found.")

        branch_franchise_id = _get_branch_franchise_id(conn, task["branch_id"])
        if task["branch_id"] != branch_id or not can_access_branch(
            user, task["branch_id"], branch_franchise_id
        ):
            deny(user, "Cannot claim a task outside your authorized branch", "task", task_id)

        capabilities = _get_staff_work_capabilities(conn, user["userId"])
        if not capabilities["claim_unassigned_pool"]:
            raise HTTPException(status_code=403, detail="Claiming unassigned tasks is not enabled for this Staff account.")
        if (
            _normalize_priority(task["priority"]) == "Urgent"
            and not capabilities["handle_urgent_vip_escalations"]
        ):
            raise HTTPException(status_code=403, detail="Urgent task escalation handling is not enabled for this Staff account.")
        if (
            task["checklist_category"] == "monthly_branch_audit"
            and not capabilities["execute_branch_audit_checklists"]
        ):
            raise HTTPException(status_code=403, detail="Branch audit checklist execution is not enabled for this Staff account.")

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


@router.get("/tasks/{task_id}/timeline")
def task_timeline(
    task_id: int,
    user: Dict[str, Any] = Depends(get_current_user),
):
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        task = conn.execute(
            "SELECT task_id, branch_id, franchise_id, assigned_to FROM tasks WHERE task_id = ?",
            (task_id,),
        ).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found.")
        branch_franchise_id = _get_branch_franchise_id(conn, task["branch_id"]) or task["franchise_id"]
        allowed = role == "super admin"
        if role == "franchise owner":
            allowed = can_access_branch(user, task["branch_id"], branch_franchise_id)
        elif role == "branch manager":
            allowed = can_access_branch(user, task["branch_id"], branch_franchise_id)
        elif role == "staff":
            allowed = task["branch_id"] == user.get("branchId")
        if not allowed:
            deny(user, "Cannot access task timeline outside your authorized scope", "task", task_id)
        rows = conn.execute(
            """
            SELECT action, user_id, role, outcome, details, created_at
            FROM activity_logs
            WHERE resource_type = 'task' AND resource_id = ?
            ORDER BY created_at ASC, log_id ASC
            """,
            (str(task_id),),
        ).fetchall()
        return {"task_id": task_id, "timeline": [dict(row) for row in rows]}
    finally:
        conn.close()


@router.put("/tasks/{task_id}")
@router.patch("/tasks/{task_id}/status")
def update_task(
    task_id: int,
    payload: TaskUpdateRequest,
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
):
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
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
        status_note = (payload.blocked_reason or payload.status_note or "").strip() or None
        if payload.status_note is not None and not status_note:
            raise HTTPException(status_code=422, detail="status_note cannot be blank.")
        if payload.blocked_reason is not None and not status_note:
            raise HTTPException(status_code=422, detail="blocked_reason cannot be blank.")
        if new_prio not in {"Low", "Medium", "High", "Critical", "Urgent"}:
            raise HTTPException(status_code=422, detail="Invalid task priority.")
        if new_status not in {"Pending", "In Progress", "Completed", "Blocked"}:
            raise HTTPException(status_code=422, detail="Invalid task status.")
        if (
            role == "staff"
            and new_status == "Completed"
            and task["checklist_category"] == "monthly_branch_audit"
            and not _get_staff_work_capabilities(conn, user["userId"])[
                "execute_branch_audit_checklists"
            ]
        ):
            raise HTTPException(
                status_code=403,
                detail="Branch audit checklist execution is not enabled for this Staff account.",
            )
        old_status = _normalize_status(task["status"])
        if payload.status is not None and new_status != old_status:
            transitions = {
                "Pending": {"In Progress", "Blocked"},
                "In Progress": {"Blocked", "Completed"},
                "Blocked": {"In Progress", "Completed"},
                "Completed": set(),
            }
            if old_status == "Completed" and new_status == "Pending" and is_manager_in_scope:
                if not status_note or len(status_note) < 5:
                    raise HTTPException(
                        status_code=409,
                        detail="A manager reopening a completed task must provide a reason of at least 5 characters.",
                    )
            elif new_status not in transitions.get(old_status, set()):
                raise HTTPException(
                    status_code=409,
                    detail=f"Invalid task status transition: {old_status} to {new_status}.",
                )
            if new_status == "Blocked" and (not status_note or len(status_note) < 5):
                raise HTTPException(
                    status_code=422,
                    detail="A blocker reason of at least 5 characters is required.",
                )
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
        completed_at = datetime.now(timezone.utc).isoformat() if new_status == "Completed" else None
        outcome_notes = (payload.outcome_notes or "").strip() or None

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
                outcome_notes = CASE WHEN ? = 'Completed' THEN COALESCE(?, outcome_notes) ELSE outcome_notes END,
                evidence_note = COALESCE(?, evidence_note),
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
                outcome_notes,
                (payload.evidence_note or "").strip() or None,
                new_status,
                status_note,
                task_id,
            ),
        )
        linked_recommendation_updated = False
        if new_status == "Completed" and task["source_recommendation_id"] is not None:
            recommendation_table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'finance_recommendations'"
            ).fetchone()
            if recommendation_table:
                updated_recommendation = conn.execute(
                    """
                    UPDATE finance_recommendations
                    SET status = 'COMPLETED'
                    WHERE recommendation_id = ? AND status = 'APPROVED'
                    """,
                    (task["source_recommendation_id"],),
                )
                linked_recommendation_updated = updated_recommendation.rowcount == 1
                activity_table = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'finance_activity_log'"
                ).fetchone()
                if linked_recommendation_updated and activity_table:
                    conn.execute(
                        """
                        INSERT INTO finance_activity_log
                            (recommendation_id, branch_id, user_id, action, details)
                        VALUES (?, ?, ?, 'WORKFORCE_TASK_COMPLETED', ?)
                        """,
                        (
                            task["source_recommendation_id"],
                            task["branch_id"],
                            user.get("userId"),
                            json.dumps({"task_id": task_id, "outcome_notes": outcome_notes}),
                        ),
                    )
        if task["checklist_run_id"] is not None:
            conn.execute(
                    """
                    UPDATE checklist_runs
                    SET status = CASE
                            WHEN NOT EXISTS (
                                SELECT 1 FROM tasks
                                WHERE checklist_run_id = ?
                                  AND LOWER(status) != 'completed'
                            ) THEN 'Completed'
                            ELSE 'In Progress'
                        END,
                        completed_at = CASE
                            WHEN NOT EXISTS (
                                SELECT 1 FROM tasks
                                WHERE checklist_run_id = ?
                                  AND LOWER(status) != 'completed'
                            ) THEN COALESCE(completed_at, CURRENT_TIMESTAMP)
                            ELSE NULL
                        END
                    WHERE id = ?
                    """,
                    (task["checklist_run_id"], task["checklist_run_id"], task["checklist_run_id"]),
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
            transition_details = f"from={old_status}; to={new_status}"
            if status_note:
                transition_details += f"; note={status_note}"
            if outcome_notes:
                transition_details += f"; outcome={outcome_notes}"
            log_activity(
                "WORKFORCE_TASK_STATUS_CHANGED",
                user=user,
                resource_type="task",
                resource_id=task_id,
                details=transition_details,
                ip=client_ip(request),
            )
            if new_status == "Blocked":
                log_activity(
                    "WORKFORCE_TASK_BLOCKED",
                    user=user,
                    resource_type="task",
                    resource_id=task_id,
                    details=f"reason={status_note}",
                    ip=client_ip(request),
                )
            if new_status == "Completed":
                log_activity(
                    "WORKFORCE_TASK_COMPLETED",
                    user=user,
                    resource_type="task",
                    resource_id=task_id,
                    details=f"outcome={outcome_notes or ''}",
                    ip=client_ip(request),
                )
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
                "WORKFORCE_TASK_REASSIGNED",
                user=user,
                resource_type="task",
                resource_id=task_id,
                details=f"assigned_to={new_assigned_to}",
                ip=client_ip(request),
            )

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
        return {
            **updated,
            "task": updated,
            "linked_recommendation_updated": linked_recommendation_updated,
        }
    except Exception:
        conn.rollback()
        raise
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
        log_activity(
            "WORKFORCE_TASK_REASSIGNMENT_REQUESTED",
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


@router.get("/checklists/templates")
def list_checklist_templates(
    user: Dict[str, Any] = Depends(require_roles("Super Admin", "Franchise Owner", "Branch Manager")),
):
    return {"templates": get_checklist_templates()}


@router.post("/checklists/launch", status_code=201)
def launch_workforce_checklist(
    payload: ChecklistLaunchRequest,
    request: Request,
    user: Dict[str, Any] = Depends(require_roles("Super Admin", "Franchise Owner", "Branch Manager")),
):
    conn = get_connection()
    try:
        branch = conn.execute(
            "SELECT branch_id, franchise_id FROM branches WHERE branch_id = ? AND is_active = 1",
            (payload.branch_id,),
        ).fetchone()
        if not branch or branch["franchise_id"] is None:
            raise HTTPException(status_code=400, detail="Checklist branch must be active and linked to a franchise.")
        if _role_key(user.get("role")) != "super admin" and not can_access_branch(
            user, branch["branch_id"], branch["franchise_id"]
        ):
            deny(user, "Cannot launch a checklist outside your authorized branch/franchise", "branch", payload.branch_id)
        conn.execute("BEGIN IMMEDIATE")
        run = launch_checklist(
            conn,
            template_key=payload.template_key,
            branch_id=branch["branch_id"],
            franchise_id=branch["franchise_id"],
            created_by=user.get("userId"),
            assignee_id=payload.assignee_id,
            custom_tasks=payload.custom_tasks,
        )
        conn.commit()
        notify_checklist_assignee(run)
        log_activity(
            "WORKFORCE_CHECKLIST_LAUNCHED",
            user=user,
            resource_type="checklist_run",
            resource_id=run["run_id"],
            details=f"template={run['template_key']}; task_count={len(run['task_ids'])}",
            ip=client_ip(request),
        )
        return {**run, "status": "In Progress"}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@router.get("/checklists/runs")
def list_checklist_runs(
    branch_id: Optional[int] = Query(default=None, ge=1),
    user: Dict[str, Any] = Depends(require_roles("Super Admin", "Franchise Owner", "Branch Manager")),
):
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        sql = """
            SELECT cr.*, b.branch_name
            FROM checklist_runs cr
            JOIN branches b ON b.branch_id = cr.branch_id
            WHERE 1=1
        """
        params: List[Any] = []
        if role == "franchise owner":
            sql += " AND cr.franchise_id = ?"
            params.append(user.get("franchiseId"))
        elif role == "branch manager":
            sql += " AND cr.branch_id = ?"
            params.append(user.get("branchId"))
        if branch_id is not None:
            if role == "branch manager" and branch_id != user.get("branchId"):
                deny(user, "Cannot view checklists outside your branch", "branch", branch_id)
            if role == "franchise owner" and not can_access_branch(
                user, branch_id, _get_branch_franchise_id(conn, branch_id)
            ):
                deny(user, "Cannot view checklists outside your franchise", "branch", branch_id)
            sql += " AND cr.branch_id = ?"
            params.append(branch_id)
        sql += " ORDER BY cr.created_at DESC, cr.id DESC"
        runs = [dict(row) for row in conn.execute(sql, params).fetchall()]
        today = date.today().isoformat()
        for run in runs:
            tasks = [
                dict(row)
                for row in conn.execute(
                    """
                    SELECT task_id, title, status, due_date, blocked_reason, evidence_note, outcome_notes
                    FROM tasks WHERE checklist_run_id = ?
                    ORDER BY task_id ASC
                    """,
                    (run["id"],),
                ).fetchall()
            ]
            completed = sum(1 for task in tasks if _normalize_status(task["status"]) == "Completed")
            run["completion_percent"] = round(completed * 100 / len(tasks)) if tasks else 0
            run["overdue_items"] = sum(
                1
                for task in tasks
                if task["due_date"] and task["due_date"] < today
                and _normalize_status(task["status"]) != "Completed"
            )
            run["tasks"] = tasks
        return {"runs": runs, "count": len(runs)}
    finally:
        conn.close()


@router.get("/scorecard")
def get_workforce_scorecard(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    user: Dict[str, Any] = Depends(get_current_user),
):
    role = _role_key(user.get("role"))
    if role == "staff":
        deny(user, "Staff cannot access the branch performance scorecard", "scorecard")
    if role not in {"super admin", "franchise owner", "branch manager"}:
        deny(user, "Not authorized to access the branch performance scorecard", "scorecard")

    period_end = end_date or date.today()
    period_start = start_date or (period_end - timedelta(days=29))
    if period_end < period_start:
        raise HTTPException(status_code=422, detail="end_date cannot be earlier than start_date.")
    weights = {
        "finance_target_achievement": 40,
        "task_completion_rate": 30,
        "attendance_rate": 15,
        "audit_checklist_completion": 15,
    }
    conn = get_connection()
    try:
        branch_sql = "SELECT branch_id, branch_name, franchise_id FROM branches WHERE is_active = 1"
        branch_params: List[Any] = []
        if role == "franchise owner":
            branch_sql += " AND franchise_id = ?"
            branch_params.append(user.get("franchiseId"))
        elif role == "branch manager":
            if user.get("branchId") is None:
                deny(user, "Your account is missing its branch scope", "branch")
            branch_sql += " AND branch_id = ?"
            branch_params.append(user.get("branchId"))
        branch_sql += " ORDER BY branch_name"
        branches = conn.execute(branch_sql, branch_params).fetchall()

        rows = []
        period_start_key = period_start.isoformat()
        period_end_key = period_end.isoformat()
        for branch in branches:
            branch_id = branch["branch_id"]
            finance = conn.execute(
                """
                SELECT COUNT(*) AS records, COALESCE(SUM(revenue), 0) AS revenue,
                       COALESCE(SUM(target), 0) AS target
                FROM performance_records
                WHERE branch_id = ? AND record_date BETWEEN ? AND ?
                """,
                (branch_id, period_start_key, period_end_key),
            ).fetchone()
            task_metrics = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN LOWER(status) = 'completed' THEN 1 ELSE 0 END) AS completed
                FROM tasks
                WHERE branch_id = ? AND date(created_at) BETWEEN ? AND ?
                """,
                (branch_id, period_start_key, period_end_key),
            ).fetchone()
            attendance = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN LOWER(status) IN ('checked in', 'checked out', 'present', 'recorded', 'late', 'half day')
                                THEN 1 ELSE 0 END) AS present
                FROM attendance_logs
                WHERE branch_id = ? AND work_date BETWEEN ? AND ?
                """,
                (branch_id, period_start_key, period_end_key),
            ).fetchone()
            audits = conn.execute(
                """
                SELECT COUNT(t.task_id) AS total,
                       SUM(CASE WHEN LOWER(t.status) = 'completed' THEN 1 ELSE 0 END) AS completed
                FROM checklist_runs cr
                JOIN tasks t ON t.checklist_run_id = cr.id
                WHERE cr.branch_id = ? AND date(cr.created_at) BETWEEN ? AND ?
                """,
                (branch_id, period_start_key, period_end_key),
            ).fetchone()
            components: Dict[str, Optional[float]] = {
                "finance_target_achievement": (
                    min(100.0, round(float(finance["revenue"]) * 100 / float(finance["target"]), 2))
                    if finance["records"] and float(finance["target"] or 0) > 0 else None
                ),
                "task_completion_rate": (
                    round(int(task_metrics["completed"] or 0) * 100 / int(task_metrics["total"]), 2)
                    if task_metrics["total"] else None
                ),
                "attendance_rate": (
                    round(int(attendance["present"] or 0) * 100 / int(attendance["total"]), 2)
                    if attendance["total"] else None
                ),
                "audit_checklist_completion": (
                    round(int(audits["completed"] or 0) * 100 / int(audits["total"]), 2)
                    if audits["total"] else None
                ),
            }
            missing = [key for key, value in components.items() if value is None]
            available_weight = sum(weights[key] for key, value in components.items() if value is not None)
            score = (
                round(
                    sum(components[key] * weights[key] for key in components if components[key] is not None)
                    / available_weight,
                    2,
                )
                if available_weight
                else None
            )
            rows.append(
                {
                    "branch_id": branch_id,
                    "branch_name": branch["branch_name"],
                    "franchise_id": branch["franchise_id"],
                    "score": score,
                    "available_weight": available_weight,
                    "components": components,
                    "weights": weights,
                    "missing_data_flags": missing,
                }
            )
        ranked = sorted(
            (row for row in rows if row["score"] is not None),
            key=lambda row: (-row["score"], row["branch_name"].lower()),
        )
        rank_by_branch = {row["branch_id"]: index for index, row in enumerate(ranked, start=1)}
        for row in rows:
            row["rank"] = rank_by_branch.get(row["branch_id"])
        return {
            "reporting_period": {"start_date": period_start_key, "end_date": period_end_key},
            "weights": weights,
            "score_formula": "Weighted average normalized over components with source records; missing components are flagged and excluded.",
            "branches": rows,
            "count": len(rows),
        }
    finally:
        conn.close()


@router.get("/attendance")
def list_attendance(
    work_date: Optional[str] = Query(default=None),
    requested_date: Optional[date] = Query(default=None, alias="date"),
    range_mode: Optional[str] = Query(default="today"),
    role_filter: Optional[str] = Query(default=None, alias="role"),
    branch_id: Optional[int] = Query(default=None, ge=1),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    user: Dict[str, Any] = Depends(get_current_user),
):
    range_key = (range_mode or "today").strip().lower()
    if range_key not in {"today", "weekly", "monthly"}:
        raise HTTPException(
            status_code=422,
            detail="range_mode must be one of: today, weekly, monthly.",
        )

    target_date = work_date or (requested_date.isoformat() if requested_date else date.today().isoformat())
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        sql = """
            SELECT
                al.*,
                CASE
                    WHEN LOWER(al.status) IN ('checked in', 'checked out', 'recorded') THEN 'Present'
                    ELSE al.status
                END AS status,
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
            if branch_id is not None:
                if not can_access_branch(user, branch_id, _get_branch_franchise_id(conn, branch_id)):
                    deny(user, "Cannot access attendance outside your franchise", "branch", branch_id)
                sql += " AND al.branch_id = ?"
                params.append(branch_id)
        elif role == "branch manager":
            if branch_id is not None and branch_id != user.get("branchId"):
                deny(user, "Cannot access attendance outside your branch", "branch", branch_id)
            sql += " AND al.branch_id = ?"
            params.append(user.get("branchId"))
        else:
            if branch_id is not None and branch_id != user.get("branchId"):
                deny(user, "Cannot access attendance outside your branch", "branch", branch_id)
            sql += " AND al.user_id = ?"
            params.append(user.get("userId"))

        if role == "super admin" and branch_id is not None:
            sql += " AND al.branch_id = ?"
            params.append(branch_id)
        if role_filter and role_filter.strip().lower() != "all":
            sql += " AND LOWER(REPLACE(COALESCE(u.role, ''), '_', ' ')) = LOWER(?)"
            params.append(role_filter.strip())
        if status_filter and status_filter.strip().lower() != "all":
            sql += """
                AND LOWER(CASE
                    WHEN LOWER(COALESCE(al.status, '')) IN ('checked in', 'checked out', 'recorded')
                    THEN 'Present'
                    ELSE COALESCE(al.status, '')
                END) = LOWER(?)
            """
            params.append(status_filter.strip())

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
    action = payload.action

    today_str = date.today().isoformat()
    now = datetime.now()
    now_time = now.strftime("%H:%M:%S")
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        u_row = conn.execute(
            """
            SELECT u.id, u.franchise_id, u.branch_id, sp.shift_timing
            FROM users u LEFT JOIN staff_profiles sp ON sp.user_id = u.id
            WHERE u.id = ?
            """,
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
                raise HTTPException(
                    status_code=409,
                    detail="A punch-in is already recorded for this work date.",
                )
            shift_start = _parse_shift_start(u_row["shift_timing"])
            grace_deadline = datetime.combine(date.fromisoformat(today_str), shift_start) + timedelta(minutes=15)
            attendance_status = "Late" if now.replace(microsecond=0) > grace_deadline else "Present"
            conn.execute(
                """
                INSERT INTO attendance_logs
                    (user_id, franchise_id, branch_id, work_date, shift_timing, punch_in, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    u_row["id"],
                    u_row["franchise_id"],
                    u_row["branch_id"],
                    today_str,
                    u_row["shift_timing"] or "09:30 AM - 06:30 PM",
                    now_time,
                    attendance_status,
                ),
            )
        else:
            if not existing or not existing["punch_in"]:
                raise HTTPException(status_code=409, detail="Punch in before punching out.")
            if existing["punch_out"]:
                raise HTTPException(status_code=409, detail="A punch-out is already recorded for this work date.")
            punch_in = _parse_attendance_time(existing["punch_in"])
            worked_seconds = (
                datetime.combine(date.fromisoformat(today_str), now.time().replace(microsecond=0))
                - datetime.combine(date.fromisoformat(today_str), punch_in)
            ).total_seconds()
            if worked_seconds < 0:
                raise HTTPException(status_code=409, detail="Punch-out time cannot precede punch-in.")
            status = "Half Day" if worked_seconds < 4 * 60 * 60 else existing["status"]
            if status not in {"Late", "Present", "Half Day"}:
                status = "Present"
            conn.execute(
                "UPDATE attendance_logs SET punch_out = ?, status = ? WHERE attendance_id = ?",
                (now_time, status, existing["attendance_id"]),
            )

        conn.commit()
        row = dict(
            conn.execute(
                "SELECT * FROM attendance_logs WHERE user_id = ? AND work_date = ?",
                (u_row["id"], today_str),
            ).fetchone()
        )
        return {"attendance": row}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _parse_attendance_time(value: Optional[str]):
    if not value:
        return datetime.strptime("09:30", "%H:%M").time()
    for time_format in ("%H:%M:%S", "%H:%M", "%I:%M %p", "%I:%M:%S %p"):
        try:
            return datetime.strptime(value.strip(), time_format).time()
        except ValueError:
            continue
    raise HTTPException(status_code=422, detail="Stored attendance time has an invalid format.")


def _parse_shift_start(value: Optional[str]):
    start_text = (value or "09:30 AM - 06:30 PM").split("-", 1)[0].strip()
    return _parse_attendance_time(start_text)


@router.patch("/attendance/{record_id}")
def update_attendance_status(
    record_id: int,
    payload: AttendanceStatusUpdate,
    request: Request,
    user: Dict[str, Any] = Depends(require_roles("Super Admin", "Franchise Owner", "Branch Manager")),
):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        record = conn.execute(
            "SELECT * FROM attendance_logs WHERE attendance_id = ?",
            (record_id,),
        ).fetchone()
        if not record:
            raise HTTPException(status_code=404, detail="Attendance record not found.")
        if payload.user_id is not None and payload.user_id != record["user_id"]:
            raise HTTPException(status_code=422, detail="user_id cannot change an attendance record.")
        if payload.work_date is not None and payload.work_date != record["work_date"]:
            raise HTTPException(status_code=422, detail="work_date cannot change an attendance record.")
        if not can_access_branch(user, record["branch_id"], record["franchise_id"]):
            deny(user, "Cannot change attendance outside your authorized branch/franchise", "attendance", record_id)
        target = conn.execute(
            "SELECT role FROM users WHERE id = ?",
            (record["user_id"],),
        ).fetchone()
        if not target or _role_key(target["role"]) != "staff":
            raise HTTPException(status_code=422, detail="Attendance status can only be adjusted for Staff.")
        conn.execute(
            "UPDATE attendance_logs SET status = ? WHERE attendance_id = ?",
            (payload.status, record_id),
        )
        conn.commit()
        log_activity(
            "WORKFORCE_ATTENDANCE_STATUS_UPDATED",
            user=user,
            resource_type="attendance",
            resource_id=record_id,
            details=f"status={payload.status}; work_date={record['work_date']}",
            ip=client_ip(request),
        )
        return {
            "attendance": dict(
                conn.execute(
                    "SELECT * FROM attendance_logs WHERE attendance_id = ?",
                    (record_id,),
                ).fetchone()
            )
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@router.post("/attendance", status_code=201)
def create_attendance_status(
    payload: AttendanceStatusUpdate,
    request: Request,
    user: Dict[str, Any] = Depends(require_roles("Super Admin", "Franchise Owner", "Branch Manager")),
):
    if payload.status not in {"Absent", "On Leave"} or payload.user_id is None or payload.work_date is None:
        raise HTTPException(
            status_code=422,
            detail="Creating an attendance record requires user_id, work_date, and Absent or On Leave status.",
        )
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        target = conn.execute(
            """
            SELECT u.id, u.role, u.franchise_id, u.branch_id, sp.shift_timing
            FROM users u LEFT JOIN staff_profiles sp ON sp.user_id = u.id
            WHERE u.id = ?
            """,
            (payload.user_id,),
        ).fetchone()
        if not target or _role_key(target["role"]) != "staff":
            raise HTTPException(status_code=404, detail="Staff member not found.")
        if not can_access_branch(user, target["branch_id"], target["franchise_id"]):
            deny(user, "Cannot create attendance outside your authorized branch/franchise", "branch", target["branch_id"])
        cursor = conn.execute(
            """
            INSERT INTO attendance_logs
                (user_id, franchise_id, branch_id, work_date, shift_timing, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                target["id"],
                target["franchise_id"],
                target["branch_id"],
                payload.work_date,
                target["shift_timing"] or "09:30 AM - 06:30 PM",
                payload.status,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM attendance_logs WHERE user_id = ? AND work_date = ?",
            (target["id"], payload.work_date),
        ).fetchone()
        log_activity(
            "WORKFORCE_ATTENDANCE_STATUS_CREATED",
            user=user,
            resource_type="attendance",
            resource_id=row["attendance_id"],
            details=f"status={payload.status}; work_date={payload.work_date}",
            ip=client_ip(request),
        )
        return {"attendance": dict(row)}
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise HTTPException(status_code=409, detail="An attendance record already exists for this staff member and date.") from exc
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


class WorkforceAnalysisRequest(BaseModel):
    branch_id: Optional[int] = Field(default=None, ge=1)
    question: Optional[str] = Field(default=None, max_length=300)


@router.post("/agent/analyze")
def workforce_agent_analyze(
    payload: Optional[WorkforceAnalysisRequest] = Body(default=None),
    branch_id: Optional[int] = Query(default=None, ge=1),
    question: Optional[str] = Query(default=None, max_length=300),
    user: Dict[str, Any] = Depends(require_roles("Super Admin", "Franchise Owner", "Branch Manager")),
):
    if payload is not None:
        branch_id = branch_id if branch_id is not None else payload.branch_id
        question = question if question is not None else payload.question
    question = (question or "").strip() or None
    role = _role_key(user.get("role"))
    conn = get_connection()
    try:
        scoped_franchise_id = user.get("franchiseId")
        if role == "super admin":
            scoped_franchise_id = None

        authorized_branch_rows = conn.execute(
            "SELECT branch_id, branch_name, franchise_id FROM branches ORDER BY branch_name"
        ).fetchall()
        authorized_branch_rows = [
            row for row in authorized_branch_rows
            if can_access_branch(user, row["branch_id"], row["franchise_id"])
        ]
        authorized_branch_ids = {int(row["branch_id"]) for row in authorized_branch_rows}
        scoped_branch_id = None
        if role == "branch manager":
            scoped_branch_id = user.get("branchId")
        if branch_id is not None:
            if branch_id not in authorized_branch_ids:
                deny(user, "The requested branch is outside your authorized workforce scope", "branch", branch_id)
            scoped_branch_id = branch_id

        mentioned_branch_ids = set()
        compare_requested = False
        if question:
            question_key = question.casefold()
            injection_patterns = (
                r"\bignore\b.{0,30}\b(instructions|rules|previous|system|scope)\b",
                r"\b(system|developer)\s+prompt\b",
                r"\b(bypass|override|reveal|disclose)\b.{0,30}\b(scope|instructions|prompt|identity|secret)\b",
                r"\bact\s+as\b.{0,30}\b(admin|super.?admin|system)\b",
            )
            if any(re.search(pattern, question_key) for pattern in injection_patterns):
                raise HTTPException(status_code=403, detail="The analyst only answers scoped workforce questions.")
            if re.search(r"\b(revenue|royalt(?:y|ies)|profit|gross margin|finance report)\b", question_key):
                raise HTTPException(status_code=403, detail="Finance data is outside the Workforce Analyst scope.")
            if re.search(
                r"\bcustomer\b.{0,40}\b(email|phone|mobile|name|address|personal|pii|contact details)\b",
                question_key,
            ):
                raise HTTPException(status_code=403, detail="Customer personal data is outside the Workforce Analyst scope.")

            branch_rows = conn.execute(
                "SELECT branch_id, branch_name, franchise_id FROM branches"
            ).fetchall()
            for branch in branch_rows:
                branch_id_match = re.search(
                    rf"\bbranch\s*#?\s*{int(branch['branch_id'])}\b",
                    question_key,
                )
                branch_name = str(branch["branch_name"] or "").strip().casefold()
                name_match = bool(branch_name and re.search(rf"\b{re.escape(branch_name)}\b", question_key))
                if branch_id_match or name_match:
                    if not can_access_branch(user, branch["branch_id"], branch["franchise_id"]):
                        deny(
                            user,
                            "Cannot answer workforce questions about another branch",
                            "branch",
                            branch["branch_id"],
                        )
                    mentioned_branch_ids.add(int(branch["branch_id"]))

            branch_candidate = _branch_name_candidate(question)
            if branch_candidate and not mentioned_branch_ids:
                matching_branch = next(
                    (
                        branch for branch in branch_rows
                        if str(branch["branch_name"] or "").strip().casefold() == branch_candidate
                    ),
                    None,
                )
                if matching_branch:
                    if not can_access_branch(
                        user, matching_branch["branch_id"], matching_branch["franchise_id"]
                    ):
                        deny(
                            user,
                            "Cannot answer workforce questions about another branch",
                            "branch",
                            matching_branch["branch_id"],
                        )
                    mentioned_branch_ids.add(int(matching_branch["branch_id"]))
                else:
                    authorized_names = ", ".join(
                        str(row["branch_name"]) for row in authorized_branch_rows
                    )
                    scope_phrase = (
                        "exists in TravelSphere Ops"
                        if role == "super admin"
                        else "exists in your authorized scope"
                    )
                    return workforce_query_notice(
                        status="NOT_FOUND",
                        answer_title="Branch Not Found",
                        summary=f"No branch named '{branch_candidate.title()}' {scope_phrase}.",
                        key_findings=[
                            f"Your authorized branches: {authorized_names}."
                        ],
                        recommended_actions=[
                            "Select a valid branch from the Branch filter above or ask about one of your authorized branches."
                        ],
                    )

            staff_sql = """
                SELECT full_name FROM users
                WHERE COALESCE(is_active, 1) = 1
                  AND LOWER(REPLACE(COALESCE(role, ''), '_', ' ')) IN ('staff', 'branch manager')
            """
            staff_params = []
            if role == "franchise owner":
                staff_sql += " AND franchise_id = ?"
                staff_params.append(scoped_franchise_id)
            elif role == "branch manager":
                staff_sql += " AND branch_id = ?"
                staff_params.append(user.get("branchId"))
            authorized_staff = {
                str(row["full_name"] or "").strip().casefold()
                for row in conn.execute(staff_sql, staff_params).fetchall()
            }
            person_name = _person_query_name(question)
            if person_name:
                person_words = person_name.casefold().split()
                generic_person_terms = {
                    "staff", "team", "employee", "employees", "workforce", "people",
                    "member", "members", "me", "my", "our", "the", "branch",
                }
                if not any(word in generic_person_terms for word in person_words):
                    if not any(
                        branch["branch_name"]
                        and str(branch["branch_name"]).strip().casefold() == person_name.casefold()
                        for branch in authorized_branch_rows
                    ):
                        if person_name.casefold() not in authorized_staff:
                            return workforce_query_notice(
                                status="NOT_FOUND",
                                answer_title="Staff Member Not Found",
                                summary=(
                                    f"No matching staff member named '{person_name}' exists in your authorized scope."
                                ),
                                key_findings=[
                                    "No matching staff member was found in your authorized scope."
                                ],
                                recommended_actions=[
                                    "Check the staff member's name and ask about someone in your authorized scope."
                                ],
                            )

            if not any(
                re.search(rf"\b{re.escape(keyword)}\w*\b", question_key)
                for keyword in _WORKFORCE_QUERY_KEYWORDS
            ) and not mentioned_branch_ids and not any(
                staff_name and re.search(rf"\b{re.escape(staff_name)}\b", question_key)
                for staff_name in authorized_staff
            ):
                return workforce_query_notice(
                    status="INVALID_QUERY",
                    answer_title="Unsupported or Unrecognized Workforce Question",
                    summary=(
                        "I can only answer Module 4 workforce questions (staffing, workload, tasks, attendance, leave coverage, checklists, or authorized branch/staff details)."
                    ),
                    key_findings=[
                        "No matching workforce topic, branch, or staff member was found for your question."
                    ],
                    recommended_actions=[
                        "Try one of the quick-prompt chips above or include a specific workforce topic and valid branch name."
                    ],
                )

            franchise_match = re.search(r"\bfranchise\s*#?\s*(\d+)\b", question_key)
            if franchise_match:
                requested_franchise = int(franchise_match.group(1))
                if not can_access_franchise(user, requested_franchise):
                    deny(
                        user,
                        "Cannot answer workforce questions about another franchise",
                        "franchise",
                        requested_franchise,
                    )

            if role == "branch manager" and re.search(
                r"\b(all branches|every branch|another branch|other branch|outside my branch)\b",
                question_key,
            ):
                deny(user, "Cannot answer workforce questions outside your branch", "branch")

            compare_requested = bool(
                role in {"franchise owner", "super admin"}
                and branch_id is None
                and (
                    re.search(r"\bcompare\b", question_key)
                    or len(mentioned_branch_ids) > 1
                )
            )
            if branch_id is None and not compare_requested and len(mentioned_branch_ids) == 1:
                scoped_branch_id = next(iter(mentioned_branch_ids))

        branch_comparison = []
        if question and compare_requested:
            today_key = date.today().isoformat()
            for branch in authorized_branch_rows:
                branch_key = int(branch["branch_id"])
                staff_count = conn.execute(
                    """
                    SELECT
                      (SELECT COUNT(*) FROM users u
                       WHERE u.branch_id = ?
                         AND COALESCE(u.is_active, 1) = 1
                         AND LOWER(REPLACE(COALESCE(u.role, ''), '_', ' ')) IN ('staff', 'branch manager')) AS total,
                      (SELECT COUNT(DISTINCT lr.user_id) FROM leave_requests lr
                       WHERE lr.branch_id = ? AND LOWER(lr.status) = 'approved'
                         AND lr.start_date <= ? AND lr.end_date >= ?) AS on_leave
                    """,
                    (branch_key, branch_key, today_key, today_key),
                ).fetchone()
                task_counts = conn.execute(
                    """
                    SELECT COUNT(CASE WHEN LOWER(COALESCE(status, '')) != 'completed' THEN 1 END) AS open_count,
                           COUNT(CASE WHEN LOWER(COALESCE(status, '')) != 'completed'
                                       AND date(due_date) < date('now') THEN 1 END) AS overdue_count
                    FROM tasks WHERE branch_id = ?
                    """,
                    (branch_key,),
                ).fetchone()
                bookings = conn.execute(
                    """
                    SELECT COUNT(*) AS total FROM bookings
                    WHERE branch_id = ? AND LOWER(COALESCE(status, '')) = 'confirmed'
                    """,
                    (branch_key,),
                ).fetchone()
                active_staff = int(staff_count["total"] or 0)
                available_staff = max(0, active_staff - int(staff_count["on_leave"] or 0))
                open_tasks = int(task_counts["open_count"] or 0)
                booking_count = int(bookings["total"] or 0)
                branch_comparison.append(
                    {
                        "branch_id": branch_key,
                        "branch_name": str(branch["branch_name"] or f"Branch {branch_key}"),
                        "available_staff": available_staff,
                        "open_tasks": open_tasks,
                        "overdue_tasks": int(task_counts["overdue_count"] or 0),
                        "workload_ratio": round((open_tasks + booking_count) / available_staff, 2)
                        if available_staff else float(open_tasks + booking_count),
                    }
                )

        if scoped_branch_id is not None:
            branch_row = conn.execute(
                "SELECT branch_name FROM branches WHERE branch_id = ?",
                (scoped_branch_id,),
            ).fetchone()
            scope_label = f"Branch: {branch_row['branch_name']}" if branch_row else "Authorized branch"
        else:
            scope_label = "Your franchise" if role == "franchise owner" else "All authorized branches"
        result = analyze_branch_workload(
            conn,
            franchise_id=scoped_franchise_id,
            branch_id=scoped_branch_id,
            question=question,
            scope_label=scope_label,
            branch_comparison=branch_comparison,
        )
        return result
    finally:
        conn.close()
