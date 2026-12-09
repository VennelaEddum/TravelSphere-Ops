import json
import os
import sqlite3
import urllib.request
from typing import Any, Dict, Optional


def analyze_branch_workload(
    conn: sqlite3.Connection,
    *,
    franchise_id: Optional[int] = None,
    branch_id: Optional[int] = None,
    question: Optional[str] = None,
) -> Dict[str, Any]:
    where_clauses = ["LOWER(COALESCE(u.is_active, 1)) IN ('1', 'true', 'yes', 'active')"]
    params: list[Any] = []

    if branch_id is not None:
        where_clauses.append("u.branch_id = ?")
        params.append(branch_id)
    elif franchise_id is not None:
        where_clauses.append("u.franchise_id = ?")
        params.append(franchise_id)

    staff_row = conn.execute(
        f"""
        SELECT COUNT(*) AS active_staff
        FROM users u
        WHERE {' AND '.join(where_clauses)}
          AND LOWER(COALESCE(u.role, '')) IN ('staff', 'branch manager', 'branch_manager', 'manager')
        """,
        params,
    ).fetchone()
    active_staff = int(staff_row["active_staff"] if staff_row else 0)

    leave_where = ["status = 'Approved'", "date('now') BETWEEN date(start_date) AND date(end_date)"]
    leave_params: list[Any] = []
    if branch_id is not None:
        leave_where.append("branch_id = ?")
        leave_params.append(branch_id)
    elif franchise_id is not None:
        leave_where.append("franchise_id = ?")
        leave_params.append(franchise_id)

    on_leave_row = conn.execute(
        f"SELECT COUNT(DISTINCT user_id) AS on_leave FROM leave_requests WHERE {' AND '.join(leave_where)}",
        leave_params,
    ).fetchone()
    on_leave_count = int(on_leave_row["on_leave"] if on_leave_row else 0)
    available_staff = max(0, active_staff - on_leave_count)

    task_where = ["LOWER(COALESCE(status, '')) != 'completed'"]
    task_params: list[Any] = []
    if branch_id is not None:
        task_where.append("branch_id = ?")
        task_params.append(branch_id)
    elif franchise_id is not None:
        task_where.append("franchise_id = ?")
        task_params.append(franchise_id)

    open_tasks = 0
    if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='tasks'").fetchone():
        t_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM tasks WHERE {' AND '.join(task_where)}",
            task_params,
        ).fetchone()
        open_tasks = int(t_row["cnt"] if t_row else 0)

    booking_where = ["LOWER(COALESCE(status, '')) IN ('confirmed', 'pending')"]
    booking_params: list[Any] = []
    if branch_id is not None:
        booking_where.append("branch_id = ?")
        booking_params.append(branch_id)
    elif franchise_id is not None:
        booking_where.append("franchise_id = ?")
        booking_params.append(franchise_id)

    active_bookings = 0
    if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='bookings'").fetchone():
        b_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM bookings WHERE {' AND '.join(booking_where)}",
            booking_params,
        ).fetchone()
        active_bookings = int(b_row["cnt"] if b_row else 0)

    workload_load = open_tasks + active_bookings
    ratio = round(workload_load / available_staff, 2) if available_staff > 0 else float(workload_load)

    if available_staff == 0 and workload_load > 0:
        status_flag = "CRITICAL_UNDERSTAFFED"
        recommendation = "No active staff available for open workload; reassign tasks or approve emergency coverage immediately."
    elif ratio >= 5.0 or on_leave_count >= max(1, active_staff // 2):
        status_flag = "UNDERSTAFFED"
        recommendation = "High task/booking-to-staff load detected; pause non-urgent leaves and prioritize high-priority tasks."
    else:
        status_flag = "BALANCED"
        recommendation = "Current staff availability aligns with open tasks and active bookings."

    metrics = {
        "active_staff": active_staff,
        "on_leave_today": on_leave_count,
        "available_staff": available_staff,
        "open_tasks": open_tasks,
        "active_bookings": active_bookings,
        "workload_per_available_staff": ratio,
    }

    summary = (
        f"Status: {status_flag}. {available_staff}/{active_staff} staff available today "
        f"({on_leave_count} on approved leave) against {open_tasks} open tasks and {active_bookings} active bookings."
    )

    ai_explanation = _gemini_summary_or_fallback(summary, recommendation, question)

    return {
        "status": status_flag,
        "summary": summary,
        "recommendation": recommendation,
        "ai_narrative": ai_explanation,
        "metrics": metrics,
    }


def _gemini_summary_or_fallback(summary: str, recommendation: str, question: Optional[str]) -> str:
    fallback = f"{summary} Recommended action: {recommendation}"
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return fallback

    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    prompt = (
        "Provide a concise 2-sentence workforce operational note based ONLY on these verified facts. "
        "Do not invent any numbers or names.\n"
        f"Facts: {summary} Action: {recommendation}\n"
        f"Context question: {question or 'Branch staffing check'}"
    )
    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            return text or fallback
    except Exception:
        return fallback

