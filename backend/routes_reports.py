"""Report scheduling persistence for the Reports & Analytics center.

Stores user-requested recurring report preferences durably in SQLite.
This module does NOT send email — there is no SMTP/digest pipeline yet.
Schedules are recorded so a future delivery job can consume them; the API
never claims a message was dispatched.
"""

import re
import sqlite3
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field

from backend.routes_data import get_auth_user
from database.db_connection import get_connection

router = APIRouter(tags=["Reports"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_FREQUENCIES = {"Daily", "Weekly", "Monthly"}
_FORMATS = {"CSV", "PDF"}


class ReportScheduleCreate(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    frequency: str = Field(min_length=1, max_length=20)
    format: str = Field(min_length=1, max_length=10)
    report_scope: Optional[str] = Field(default=None, max_length=200)


def _open_connection():
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    return conn


def _handle_database_error(exc: sqlite3.Error):
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Unable to process the report schedule request.",
    )


_REPORTS_ROLES = {"Super Admin", "Franchise Owner"}


def _require_reports_role(user: dict):
    # Mirrors the frontend canViewReports gate: only roles that can see the
    # Reports & Analytics tab may persist or list report schedules.
    if user.get("role") not in _REPORTS_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Report schedules are available to Super Admin and Franchise Owner roles only.",
        )


@router.post("/reports/schedules", status_code=status.HTTP_201_CREATED)
def create_report_schedule(
    payload: ReportScheduleCreate,
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    _require_reports_role(user)

    email = payload.email.strip()
    frequency = payload.frequency.strip()
    report_format = payload.format.strip()
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="A valid recipient email is required.")
    if frequency not in _FREQUENCIES:
        raise HTTPException(status_code=400, detail="Frequency must be Daily, Weekly, or Monthly.")
    if report_format not in _FORMATS:
        raise HTTPException(status_code=400, detail="Format must be CSV or PDF.")

    conn = _open_connection()
    try:
        cursor = conn.execute(
            """INSERT INTO report_schedules
               (user_id, email, frequency, format, report_scope)
               VALUES (?, ?, ?, ?, ?)""",
            (
                user.get("userId"),
                email,
                frequency,
                report_format,
                (payload.report_scope or "").strip() or None,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM report_schedules WHERE schedule_id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return {"schedule": dict(row)}
    except sqlite3.Error as exc:
        conn.rollback()
        raise _handle_database_error(exc) from exc
    finally:
        conn.close()


@router.get("/reports/schedules")
def list_report_schedules(authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _require_reports_role(user)
    conn = _open_connection()
    try:
        if user.get("role") == "Super Admin":
            rows = conn.execute(
                """SELECT s.*, u.email AS owner_email, u.full_name AS owner_name
                   FROM report_schedules s
                   LEFT JOIN users u ON u.id = s.user_id
                   ORDER BY s.created_at DESC, s.schedule_id DESC"""
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT s.*, u.email AS owner_email, u.full_name AS owner_name
                   FROM report_schedules s
                   LEFT JOIN users u ON u.id = s.user_id
                   WHERE s.user_id = ?
                   ORDER BY s.created_at DESC, s.schedule_id DESC""",
                (user.get("userId"),),
            ).fetchall()
        return {"schedules": [dict(row) for row in rows], "count": len(rows)}
    except sqlite3.Error as exc:
        raise _handle_database_error(exc) from exc
    finally:
        conn.close()
