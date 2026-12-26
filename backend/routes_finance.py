import sqlite3
import json
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Header, HTTPException, Query, status
from pydantic import BaseModel, Field

from backend.routes_data import get_auth_user
from backend.services.task_service import insert_task_record
from database.db_connection import get_connection


router = APIRouter(prefix="/finance", tags=["Finance & Branch Performance"])
logger = logging.getLogger(__name__)


class RecommendationReview(BaseModel):
    status: Literal["APPROVED", "REJECTED"]
    notes: Optional[str] = Field(None, max_length=2000)


class FinanceAgentAnalyzeRequest(BaseModel):
    question: str = Field(..., min_length=5, max_length=2000)
    branch_id: Optional[int] = Field(None, ge=1)
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class FinanceAgentAnalyzeResponse(BaseModel):
    reply: str
    agent_source: Literal["AI_GENERATED", "RULE_BASED_FALLBACK"]
    priority: Literal["HIGH", "MEDIUM", "LOW"]
    recommendations: list[str]
    data_scope: str
    authorized_role: str
    records_accessed: int
    is_demo: bool


def _recommendation_scope(conn, user: dict, branch_id: Optional[int]):
    return _finance_scope(conn, user, branch_id)


def _fetch_scoped_recommendation(conn, user: dict, recommendation_id: int):
    row = conn.execute(
        """SELECT r.*, b.branch_name, b.franchise_id
           FROM finance_recommendations r
           LEFT JOIN branches b ON b.branch_id = r.branch_id
           WHERE r.recommendation_id = ?""",
        (recommendation_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Recommendation not found.")
    if row["branch_id"] is None:
        if user.get("role") != "Super Admin":
            raise HTTPException(status_code=404, detail="Recommendation not found.")
    else:
        try:
            _recommendation_scope(conn, user, row["branch_id"])
        except HTTPException as exc:
            if exc.status_code == status.HTTP_403_FORBIDDEN:
                raise HTTPException(status_code=404, detail="Recommendation not found.") from exc
            raise
    return row


def _open_connection():
    try:
        return get_connection()
    except sqlite3.Error as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to access finance data.",
        ) from exc


def _validate_date_range(start_date: Optional[date], end_date: Optional[date]) -> None:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=422,
            detail="start_date must be on or before end_date.",
        )


def _date_conditions(
    column: str, start_date: Optional[date], end_date: Optional[date]
) -> tuple[list[str], list[str]]:
    conditions = []
    params = []
    if start_date:
        conditions.append(f"{column} >= ?")
        params.append(start_date.isoformat())
    if end_date:
        conditions.append(f"{column} <= ?")
        params.append(end_date.isoformat())
    return conditions, params


def _finance_scope(
    conn,
    user: dict,
    requested_branch_id: Optional[int],
    requested_franchise_id: Optional[int] = None,
) -> tuple[list[str], list[int]]:
    """Return SQL conditions that enforce the caller's finance data scope."""
    role = user.get("role")
    conditions = []
    params = []

    if role == "Super Admin":
        if requested_branch_id is not None:
            exists = conn.execute(
                "SELECT 1 FROM branches WHERE branch_id = ?", (requested_branch_id,)
            ).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Branch not found.")
        if requested_franchise_id is not None:
            exists = conn.execute(
                "SELECT 1 FROM franchises WHERE franchise_id = ?", (requested_franchise_id,)
            ).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Franchise not found.")
            conditions.append("b.franchise_id = ?")
            params.append(requested_franchise_id)
    elif role == "Franchise Owner":
        franchise_id = user.get("franchiseId")
        if not isinstance(franchise_id, int) or franchise_id <= 0:
            raise HTTPException(status_code=403, detail="Finance access is not assigned to this account.")
        if requested_franchise_id is not None and requested_franchise_id != franchise_id:
            raise HTTPException(status_code=403, detail="Franchise is outside your assigned scope.")
        conditions.append("b.franchise_id = ?")
        params.append(franchise_id)
        if requested_branch_id is not None:
            branch = conn.execute(
                "SELECT 1 FROM branches WHERE branch_id = ? AND franchise_id = ?",
                (requested_branch_id, franchise_id),
            ).fetchone()
            if not branch:
                raise HTTPException(status_code=403, detail="Branch is outside your franchise scope.")
    elif role == "Branch Manager":
        branch_id = user.get("branchId")
        if not isinstance(branch_id, int) or branch_id <= 0:
            raise HTTPException(status_code=403, detail="Finance access is not assigned to this account.")
        if requested_branch_id is not None and requested_branch_id != branch_id:
            raise HTTPException(status_code=403, detail="Branch Managers can only access their assigned branch.")
        if requested_franchise_id is not None and requested_franchise_id != user.get("franchiseId"):
            raise HTTPException(status_code=403, detail="Franchise is outside your assigned scope.")
        conditions.append("b.branch_id = ?")
        params.append(branch_id)
    else:
        # Staff and unknown roles are not permitted to see financial information.
        raise HTTPException(status_code=403, detail="This role cannot access financial information.")

    if requested_branch_id is not None and role != "Branch Manager":
        conditions.append("b.branch_id = ?")
        params.append(requested_branch_id)
    return conditions, params


def _where(conditions: list[str]) -> str:
    return " WHERE " + " AND ".join(conditions) if conditions else ""


def _handle_database_error(exc: sqlite3.Error) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Unable to retrieve finance data.",
    )


def _handle_unexpected_error(exc: Exception, context: str) -> HTTPException:
    """Log the full traceback and return a structured 500.

    Without this, unexpected (non-sqlite) failures escape as a bare Starlette
    500, which the frontend can only display as a generic axios message.
    """
    logger.exception("Unexpected finance error in %s", context)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Unable to retrieve finance data.",
    )


@router.get("/summary")
def get_finance_summary(
    branch_id: Optional[int] = Query(None, ge=1),
    franchise_id: Optional[int] = Query(None, ge=1),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    category: Optional[str] = Query(None, min_length=1, max_length=100),
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    _validate_date_range(start_date, end_date)
    conn = _open_connection()
    try:
        scope, scope_params = _finance_scope(conn, user, branch_id, franchise_id)
        performance_conditions, performance_dates = _date_conditions(
            "p.record_date", start_date, end_date
        )
        expense_conditions, expense_dates = _date_conditions(
            "e.expense_date", start_date, end_date
        )
        if category:
            expense_conditions.append("e.category = ?")
            expense_dates.append(category.strip())
        performance_conditions.extend(scope)
        expense_conditions.extend(scope)

        performance = conn.execute(
            """
            SELECT COALESCE(SUM(p.revenue), 0) AS revenue,
                   COALESCE(SUM(p.target), 0) AS target,
                   COALESCE(SUM(p.bookings), 0) AS bookings,
                   COALESCE(SUM(p.cancellations), 0) AS cancellations
            FROM performance_records p
            JOIN branches b ON b.branch_id = p.branch_id
            """ + _where(performance_conditions),
            tuple(performance_dates + scope_params),
        ).fetchone()
        branch_count = conn.execute(
            "SELECT COUNT(*) AS branch_count FROM branches b" + _where(scope),
            tuple(scope_params),
        ).fetchone()["branch_count"]
        expense_evidence = conn.execute(
            """
            SELECT COUNT(*) AS expense_records, COALESCE(SUM(e.amount), 0) AS expenses
            FROM finance_expenses e
            JOIN branches b ON b.branch_id = e.branch_id
            """ + _where(expense_conditions),
            tuple(expense_dates + scope_params),
        ).fetchone()
        expenses = float(expense_evidence["expenses"] or 0)
        expense_status = "AVAILABLE" if expense_evidence["expense_records"] else "UNVERIFIABLE"
        expense_categories = conn.execute(
            """SELECT e.category, COALESCE(SUM(e.amount), 0) AS amount
               FROM finance_expenses e JOIN branches b ON b.branch_id = e.branch_id"""
            + _where(expense_conditions) + " GROUP BY e.category ORDER BY amount DESC",
            tuple(expense_dates + scope_params),
        ).fetchall()

        revenue = float(performance["revenue"] or 0)
        target = float(performance["target"] or 0)
        branch_count = int(branch_count or 0)
        bookings = int(performance["bookings"] or 0)
        cancellations = int(performance["cancellations"] or 0)
        target_gap = max(target - revenue, 0) if target else None
        return {
            "role": user.get("role"),
            "filters": {
                "branch_id": branch_id,
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": end_date.isoformat() if end_date else None,
            },
            "summary": {
                "revenue": revenue,
                "target": target,
                "branch_count": branch_count,
                "average_revenue_per_branch": revenue / branch_count if branch_count else None,
                "target_achievement_percent": revenue / target * 100 if target else None,
                "remaining_target_gap": target_gap,
                "revenue_gap": target_gap,
                "expenses": expenses, "recorded_expenses": expenses,
                "expense_evidence_status": expense_status,
                "net_after_expenses": revenue - expenses if expense_evidence["expense_records"] else None,
                "bookings": bookings,
                "cancellations": cancellations,
                "cancellation_rate_percent": (cancellations / bookings * 100) if bookings else None,
                "expense_categories": [dict(row) for row in expense_categories],
            },
        }
    except sqlite3.Error as exc:
        raise _handle_database_error(exc) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise _handle_unexpected_error(exc, "get_finance_summary") from exc
    finally:
        conn.close()


@router.get("/branches")
def get_finance_branches(
    branch_id: Optional[int] = Query(None, ge=1),
    franchise_id: Optional[int] = Query(None, ge=1),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    category: Optional[str] = Query(None, min_length=1, max_length=100),
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    _validate_date_range(start_date, end_date)
    conn = _open_connection()
    try:
        scope, scope_params = _finance_scope(conn, user, branch_id, franchise_id)
        performance_conditions, performance_dates = _date_conditions(
            "record_date", start_date, end_date
        )
        expense_conditions, expense_dates = _date_conditions(
            "expense_date", start_date, end_date
        )
        if category:
            expense_conditions.append("category = ?")
            expense_dates.append(category.strip())
        query = """
            SELECT b.branch_id, b.branch_name, b.city, b.franchise_id, f.franchise_name,
                   COALESCE(p.revenue, 0) AS revenue,
                   COALESCE(p.target, 0) AS target,
                   COALESCE(p.bookings, 0) AS bookings,
                   COALESCE(p.cancellations, 0) AS cancellations,
                   COALESCE(e.expenses, 0) AS expenses
            FROM branches b
            LEFT JOIN franchises f ON f.franchise_id = b.franchise_id
            LEFT JOIN (
                SELECT branch_id, SUM(revenue) AS revenue, SUM(target) AS target,
                       SUM(bookings) AS bookings, SUM(cancellations) AS cancellations
                FROM performance_records
        """
        if performance_conditions:
            query += _where(performance_conditions)
        query += " GROUP BY branch_id) p ON p.branch_id = b.branch_id"
        query += """
            LEFT JOIN (
                SELECT branch_id, SUM(amount) AS expenses
                FROM finance_expenses
        """
        if expense_conditions:
            query += _where(expense_conditions)
        query += " GROUP BY branch_id) e ON e.branch_id = b.branch_id"
        query += _where(scope) + " ORDER BY b.branch_name COLLATE NOCASE"
        rows = conn.execute(
            query,
            tuple(performance_dates + expense_dates + scope_params),
        ).fetchall()
        branches = [dict(row) for row in rows]
        count_conditions = [condition.replace("expense_date", "e.expense_date").replace("category =", "e.category =") for condition in expense_conditions] + scope
        expense_counts = {row["branch_id"]: row["expense_records"] for row in conn.execute(
            "SELECT e.branch_id, COUNT(*) AS expense_records FROM finance_expenses e JOIN branches b ON b.branch_id = e.branch_id" + _where(count_conditions) + " GROUP BY e.branch_id",
            tuple(expense_dates + scope_params),
        ).fetchall()}
        for branch in branches:
            revenue = float(branch["revenue"] or 0)
            target = float(branch["target"] or 0)
            bookings = int(branch["bookings"] or 0)
            cancellations = int(branch["cancellations"] or 0)
            expenses = float(branch["expenses"] or 0)
            achievement = revenue / target * 100 if target else None
            branch["target_achievement_percent"] = achievement
            branch["remaining_target_gap"] = max(target - revenue, 0) if target else None
            branch["revenue_gap"] = branch["remaining_target_gap"]
            branch["cancellation_rate_percent"] = cancellations / bookings * 100 if bookings else None
            branch["recorded_expenses"] = expenses
            branch["expense_evidence_status"] = "AVAILABLE" if expense_counts.get(branch["branch_id"], 0) else "UNVERIFIABLE"
            branch["net_after_expenses"] = revenue - expenses if expense_counts.get(branch["branch_id"], 0) else None
            branch["performance_status"] = (
                "NO_TARGET" if achievement is None else
                "TARGET_ACHIEVED" if achievement >= 100 else
                "WATCH" if achievement >= 90 else
                "AT_RISK" if achievement >= 80 else "BELOW_TARGET"
            )
        ranked = sorted(branches, key=lambda branch: (-float(branch["revenue"] or 0), branch["branch_name"].casefold()))
        for rank, branch in enumerate(ranked, start=1):
            branch["revenue_rank"] = rank
        eligible = [branch for branch in branches if branch["target_achievement_percent"] is not None]
        best = max(eligible, key=lambda branch: branch["target_achievement_percent"], default=None)
        worst = min(eligible, key=lambda branch: branch["target_achievement_percent"], default=None)
        underperforming = [
            {"branch_id": branch["branch_id"], "branch_name": branch["branch_name"]}
            for branch in branches
            if branch["performance_status"] == "BELOW_TARGET"
        ]
        return {
            "branches": branches,
            "count": len(branches),
            "best_performing_branch": best["branch_name"] if best else None,
            "worst_performing_branch": worst["branch_name"] if worst else None,
            "underperforming_branches": underperforming,
        }
    except sqlite3.Error as exc:
        logger.exception("Finance branches query failed")
        raise _handle_database_error(exc) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise _handle_unexpected_error(exc, "get_finance_branches") from exc
    finally:
        conn.close()


@router.get("/trends")
def get_finance_trends(
    branch_id: Optional[int] = Query(None, ge=1),
    franchise_id: Optional[int] = Query(None, ge=1),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    category: Optional[str] = Query(None, min_length=1, max_length=100),
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    _validate_date_range(start_date, end_date)
    conn = _open_connection()
    try:
        scope, scope_params = _finance_scope(conn, user, branch_id, franchise_id)
        performance_conditions, performance_dates = _date_conditions(
            "p.record_date", start_date, end_date
        )
        expense_conditions, expense_dates = _date_conditions(
            "e.expense_date", start_date, end_date
        )
        if category:
            expense_conditions.append("e.category = ?")
            expense_dates.append(category.strip())
        performance_conditions.extend(scope)
        expense_conditions.extend(scope)
        performance_rows = conn.execute(
            """
            SELECT p.record_date AS date, COALESCE(SUM(p.revenue), 0) AS revenue,
                   COALESCE(SUM(p.target), 0) AS target,
                   COALESCE(SUM(p.bookings), 0) AS bookings,
                   COALESCE(SUM(p.cancellations), 0) AS cancellations
            FROM performance_records p
            JOIN branches b ON b.branch_id = p.branch_id
            """ + _where(performance_conditions) + " GROUP BY p.record_date",
            tuple(performance_dates + scope_params),
        ).fetchall()
        expense_rows = conn.execute(
            """
            SELECT e.expense_date AS date, COALESCE(SUM(e.amount), 0) AS expenses
            FROM finance_expenses e
            JOIN branches b ON b.branch_id = e.branch_id
            """ + _where(expense_conditions) + " GROUP BY e.expense_date",
            tuple(expense_dates + scope_params),
        ).fetchall()

        trends = {}
        for row in performance_rows:
            trends[row["date"]] = {
                "date": row["date"],
                "revenue": float(row["revenue"] or 0),
                "target": float(row["target"] or 0),
                "bookings": int(row["bookings"] or 0),
                "cancellations": int(row["cancellations"] or 0),
                "expenses": 0.0,
            }
        for row in expense_rows:
            trends.setdefault(
                row["date"],
                {
                    "date": row["date"],
                    "revenue": 0.0,
                    "target": 0.0,
                    "bookings": 0,
                    "cancellations": 0,
                    "expenses": 0.0,
                },
            )["expenses"] = float(row["expenses"] or 0)
        results = [trends[day] for day in sorted(trends)]
        expense_dates_present = {row["date"] for row in expense_rows}
        for item in results:
            item["recorded_expenses"] = item["expenses"]
            item["expense_evidence_status"] = "AVAILABLE" if item["date"] in expense_dates_present else "UNVERIFIABLE"
            item["net_after_expenses"] = item["revenue"] - item["expenses"] if item["date"] in expense_dates_present else None
        period_change = None
        revenue_results = [item for item in results if item["date"] in {row["date"] for row in performance_rows}]
        if len(revenue_results) > 1 and revenue_results[0]["revenue"]:
            period_change = (
                (revenue_results[-1]["revenue"] - revenue_results[0]["revenue"])
                / revenue_results[0]["revenue"] * 100
            )
        return {"trends": results, "count": len(results), "revenue_change_percent": period_change}
    except sqlite3.Error as exc:
        raise _handle_database_error(exc) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise _handle_unexpected_error(exc, "get_finance_trends") from exc
    finally:
        conn.close()


@router.get("/expenses")
def get_finance_expenses(
    branch_id: Optional[int] = Query(None, ge=1),
    franchise_id: Optional[int] = Query(None, ge=1),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    category: Optional[str] = Query(None, min_length=1, max_length=100),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    _validate_date_range(start_date, end_date)
    conn = _open_connection()
    try:
        conditions, params = _finance_scope(conn, user, branch_id, franchise_id)
        dates, date_params = _date_conditions("e.expense_date", start_date, end_date)
        conditions.extend(dates)
        params.extend(date_params)
        if category:
            conditions.append("e.category = ?")
            params.append(category.strip())
        rows = conn.execute(
            """
            SELECT e.expense_id, e.branch_id, b.branch_name, e.expense_date,
                   e.category, e.description, e.amount, e.payment_method,
                   e.created_by, e.created_at
            FROM finance_expenses e
            JOIN branches b ON b.branch_id = e.branch_id
            """ + _where(conditions) + " ORDER BY e.expense_date DESC, e.expense_id DESC LIMIT ? OFFSET ?",
            tuple(params + [limit, offset]),
        ).fetchall()
        return {"expenses": [dict(row) for row in rows], "count": len(rows), "limit": limit, "offset": offset}
    except sqlite3.Error as exc:
        raise _handle_database_error(exc) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise _handle_unexpected_error(exc, "get_finance_expenses") from exc
    finally:
        conn.close()


@router.post("/agent/analyze", response_model=FinanceAgentAnalyzeResponse)
def analyze_finance_agent(
    request: FinanceAgentAnalyzeRequest,
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    _validate_date_range(request.start_date, request.end_date)
    from backend.finance_agent import answer_finance_question

    answer = answer_finance_question(
        request.question,
        user,
        request.start_date.isoformat() if request.start_date else None,
        request.end_date.isoformat() if request.end_date else None,
        request.branch_id,
        force_finance=True,
    )
    return answer


@router.get("/recommendations")
def list_finance_recommendations(
    branch_id: Optional[int] = Query(None, ge=1),
    recommendation_status: Optional[str] = Query(None, alias="status", pattern="^(PENDING|APPROVED|REJECTED|COMPLETED)$"),
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    conn = _open_connection()
    try:
        scope, params = _recommendation_scope(conn, user, branch_id)
        conditions = list(scope)
        if recommendation_status:
            conditions.append("r.status = ?")
            params.append(recommendation_status)
        rows = conn.execute(
            """SELECT r.*, b.branch_name
               FROM finance_recommendations r
               LEFT JOIN branches b ON b.branch_id = r.branch_id"""
            + _where(conditions) + " ORDER BY r.created_at DESC, r.recommendation_id DESC",
            tuple(params),
        ).fetchall()
        return {"recommendations": [dict(row) for row in rows], "count": len(rows)}
    except sqlite3.Error as exc:
        raise _handle_database_error(exc) from exc
    finally:
        conn.close()


@router.post("/recommendations/generate")
def generate_finance_recommendations(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    _validate_date_range(start_date, end_date)
    from backend.finance_agent import get_finance_snapshot

    snapshot = get_finance_snapshot(
        user,
        start_date.isoformat() if start_date else None,
        end_date.isoformat() if end_date else None,
    )
    now = datetime.now(timezone.utc)
    duplicate_since = (now - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    user_id = user.get("userId")
    generated = []
    conn = _open_connection()
    try:
        # Serialize generation so concurrent requests cannot pass the duplicate check together.
        conn.execute("BEGIN IMMEDIATE")
        for branch in snapshot["branches"]:
            revenue = float(branch["revenue"] or 0)
            target = float(branch["target"] or 0)
            expenses = float(branch["expenses"] or 0)
            bookings = int(branch["bookings"] or 0)
            cancellations = int(branch["cancellations"] or 0)
            if not any((revenue, target, expenses, bookings, cancellations)):
                continue
            candidates = []
            if target > 0 and revenue / target < 0.80:
                achievement = revenue / target * 100
                gap = target - revenue
                candidates.append((
                    "REVENUE_BELOW_TARGET", "HIGH" if achievement < 60 else "MEDIUM",
                    "Revenue is below the recorded target",
                    f"Revenue is {achievement:.1f}% of target for {branch['branch_name']} in the selected period.",
                    "Review lead conversion, booking pipeline, and local demand before changing the branch plan.",
                    gap,
                    {"revenue": revenue, "target": target, "achievement_percent": achievement, "target_gap": gap},
                ))
            if bookings >= 10 and cancellations / bookings > 0.10:
                rate = cancellations / bookings * 100
                candidates.append((
                    "HIGH_CANCELLATION_RATE", "HIGH" if rate > 20 else "MEDIUM",
                    "Cancellation rate needs review",
                    f"{branch['branch_name']} recorded a {rate:.1f}% cancellation rate in the selected period.",
                    "Review cancellation reasons and confirmation steps with branch staff.",
                    None,
                    {"bookings": bookings, "cancellations": cancellations, "cancellation_rate_percent": rate},
                ))
            if expenses > revenue and expenses > 0:
                candidates.append((
                    "EXPENSES_EXCEED_REVENUE", "HIGH",
                    "Recorded expenses exceed revenue",
                    f"Recorded expenses exceed recorded revenue for {branch['branch_name']} in the selected period.",
                    "Review expense categories and verify entries before approving cost changes.",
                    None,
                    {"revenue": revenue, "recorded_expenses": expenses, "net_after_expenses": revenue - expenses},
                ))

            for recommendation_type, priority, title, description, action, estimated_impact, evidence in candidates:
                existing = conn.execute(
                    """SELECT recommendation_id FROM finance_recommendations
                       WHERE branch_id = ? AND recommendation_type = ?
                       AND created_at >= ? LIMIT 1""",
                    (branch["branch_id"], recommendation_type, duplicate_since),
                ).fetchone()
                if existing:
                    continue
                cursor = conn.execute(
                    """INSERT INTO finance_recommendations
                       (branch_id, recommendation_type, priority, title, description,
                        suggested_action, estimated_impact, status, generated_by)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)""",
                    (branch["branch_id"], recommendation_type, priority, title, description,
                     action, estimated_impact, str(user_id) if user_id is not None else "system"),
                )
                recommendation_id = cursor.lastrowid
                conn.execute(
                    """INSERT INTO finance_activity_log
                       (recommendation_id, branch_id, user_id, action, details)
                       VALUES (?, ?, ?, 'GENERATED', ?)""",
                    (recommendation_id, branch["branch_id"], user_id, json.dumps(evidence)),
                )
                generated.append({
                    "recommendation_id": recommendation_id,
                    "branch_id": branch["branch_id"],
                    "type": recommendation_type,
                    "estimated_impact": estimated_impact,
                })
        conn.commit()
        return {"generated": generated, "count": len(generated), "period": snapshot["period"]}
    except sqlite3.Error as exc:
        conn.rollback()
        raise _handle_database_error(exc) from exc
    finally:
        conn.close()


@router.get("/recommendations/{recommendation_id}/activity")
def get_recommendation_activity(
    recommendation_id: int,
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    conn = _open_connection()
    try:
        _fetch_scoped_recommendation(conn, user, recommendation_id)
        rows = conn.execute(
            """SELECT activity_id, recommendation_id, branch_id, user_id, action, details, created_at
               FROM finance_activity_log WHERE recommendation_id = ? ORDER BY created_at, activity_id""",
            (recommendation_id,),
        ).fetchall()
        return {"activities": [dict(row) for row in rows], "count": len(rows)}
    except sqlite3.Error as exc:
        raise _handle_database_error(exc) from exc
    finally:
        conn.close()


def _create_recommendation_task(conn, recommendation, user):
    task_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'tasks'"
    ).fetchone()
    if not task_table or recommendation["branch_id"] is None:
        return None
    branch = conn.execute(
        "SELECT franchise_id FROM branches WHERE branch_id = ?", (recommendation["branch_id"],)
    ).fetchone()
    manager = conn.execute(
        """SELECT id FROM users WHERE branch_id = ? AND role IN ('Branch Manager', 'Franchise Manager')
           AND is_active = 1 ORDER BY id LIMIT 1""",
        (recommendation["branch_id"],),
    ).fetchone()
    if not branch or not manager:
        return None
    recommendation_id = (
        recommendation["recommendation_id"]
        if "recommendation_id" in recommendation.keys()
        else None
    )
    return insert_task_record(
        conn,
        title=f"Review finance recommendation: {recommendation['title']}",
        description=recommendation["suggested_action"],
        assigned_to=manager["id"],
        assigned_by=user.get("userId"),
        branch_id=recommendation["branch_id"],
        franchise_id=branch["franchise_id"],
        due_date=(date.today() + timedelta(days=7)).isoformat(),
        priority=recommendation["priority"].title(),
        source_recommendation_id=recommendation_id,
    )


@router.post("/recommendations/{recommendation_id}/review")
def review_finance_recommendation(
    recommendation_id: int,
    request: RecommendationReview,
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    if request.status == "REJECTED" and not (request.notes or "").strip():
        raise HTTPException(status_code=422, detail="A rejection reason is required.")
    conn = _open_connection()
    try:
        recommendation = _fetch_scoped_recommendation(conn, user, recommendation_id)
        if recommendation["status"] != "PENDING":
            raise HTTPException(status_code=409, detail="Only pending recommendations can be reviewed.")
        reviewer_id = user.get("userId")
        reviewer_name = user.get("sub") or (str(reviewer_id) if reviewer_id is not None else "unknown")
        reviewed_at = datetime.now(timezone.utc).isoformat()
        update = conn.execute(
            """UPDATE finance_recommendations
               SET status = ?, reviewed_by = ?, reviewed_at = ?, review_notes = ?
               WHERE recommendation_id = ? AND status = 'PENDING'""",
            (request.status, reviewer_name, reviewed_at,
             (request.notes or "").strip() or None, recommendation_id),
        )
        if update.rowcount != 1:
            raise HTTPException(status_code=409, detail="This recommendation was already reviewed.")
        task_id = _create_recommendation_task(conn, recommendation, user) if request.status == "APPROVED" else None
        conn.execute(
            """INSERT INTO finance_activity_log
               (recommendation_id, branch_id, user_id, action, details)
               VALUES (?, ?, ?, ?, ?)""",
            (recommendation_id, recommendation["branch_id"], reviewer_id, request.status,
             json.dumps({"notes": (request.notes or "").strip() or None, "task_id": task_id})),
        )
        conn.commit()
        return {"recommendation_id": recommendation_id, "status": request.status, "task_id": task_id}
    except sqlite3.Error as exc:
        conn.rollback()
        raise _handle_database_error(exc) from exc
    finally:
        conn.close()


@router.post("/recommendations/{recommendation_id}/complete")
def complete_finance_recommendation(
    recommendation_id: int,
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    conn = _open_connection()
    try:
        recommendation = _fetch_scoped_recommendation(conn, user, recommendation_id)
        if recommendation["status"] != "APPROVED":
            raise HTTPException(status_code=409, detail="Only approved recommendations can be completed.")
        user_id = user.get("userId")
        update = conn.execute(
            "UPDATE finance_recommendations SET status = 'COMPLETED' WHERE recommendation_id = ? AND status = 'APPROVED'",
            (recommendation_id,),
        )
        if update.rowcount != 1:
            raise HTTPException(status_code=409, detail="This recommendation was already completed.")
        conn.execute(
            """INSERT INTO finance_activity_log
               (recommendation_id, branch_id, user_id, action, details)
               VALUES (?, ?, ?, 'COMPLETED', ?)""",
            (recommendation_id, recommendation["branch_id"], user_id, "{}"),
        )
        conn.commit()
        return {"recommendation_id": recommendation_id, "status": "COMPLETED"}
    except sqlite3.Error as exc:
        conn.rollback()
        raise _handle_database_error(exc) from exc
    finally:
        conn.close()


class VerifyClaimsRequest(BaseModel):
    claims: dict[str, Optional[float]] = Field(..., min_length=1)
    branch_id: Optional[int] = Field(None, ge=1)
    franchise_id: Optional[int] = Field(None, ge=1)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    abs_tol: Optional[float] = Field(None, ge=0)
    rel_tol: float = Field(0.005, ge=0, le=1)


class RecommendationFeedbackRequest(BaseModel):
    outcome_notes: str = Field(..., min_length=3, max_length=2000)
    evidence_summary: Optional[str] = Field(None, max_length=2000)


@router.get("/dataset-info")
def get_finance_dataset_info(
    branch_id: Optional[int] = Query(None, ge=1),
    franchise_id: Optional[int] = Query(None, ge=1),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    authorization: Optional[str] = Header(None),
):
    """Return transparent, role-scoped dataset coverage and availability metadata."""
    user = get_auth_user(authorization)
    _validate_date_range(start_date, end_date)
    conn = _open_connection()
    try:
        scope, scope_params = _finance_scope(conn, user, branch_id, franchise_id)

        # Overall available date range across authorized scope (not restricted by requested dates)
        avail_row = conn.execute(
            """SELECT MIN(p.record_date) AS min_date, MAX(p.record_date) AS max_date
               FROM performance_records p
               JOIN branches b ON b.branch_id = p.branch_id"""
            + _where(scope),
            tuple(scope_params),
        ).fetchone()

        perf_dates, perf_params = _date_conditions("p.record_date", start_date, end_date)
        exp_dates, exp_params = _date_conditions("e.expense_date", start_date, end_date)

        branch_rows = conn.execute(
            """SELECT b.branch_id, b.branch_name,
                      COALESCE(p.cnt, 0) AS performance_records,
                      COALESCE(e.cnt, 0) AS expense_records
               FROM branches b
               LEFT JOIN (
                   SELECT branch_id, COUNT(1) AS cnt
                   FROM performance_records p"""
            + _where(perf_dates)
            + """ GROUP BY branch_id
               ) p ON p.branch_id = b.branch_id
               LEFT JOIN (
                   SELECT branch_id, COUNT(1) AS cnt
                   FROM finance_expenses e"""
            + _where(exp_dates)
            + """ GROUP BY branch_id
               ) e ON e.branch_id = b.branch_id"""
            + _where(scope)
            + " ORDER BY b.branch_name COLLATE NOCASE",
            tuple(perf_params + exp_params + scope_params),
        ).fetchall()

        by_branch = [dict(r) for r in branch_rows]
        total_perf = sum(r["performance_records"] for r in by_branch)
        total_exp = sum(r["expense_records"] for r in by_branch)

        return {
            "source_database": "SQLite (database/travelspere.db)",
            "source_tables": ["performance_records", "finance_expenses", "branches", "franchises"],
            "reporting_period": {
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": end_date.isoformat() if end_date else None,
            },
            "available_date_range": {
                "min_date": avail_row["min_date"],
                "max_date": avail_row["max_date"],
            },
            "matching_records": {
                "performance_records": total_perf,
                "expense_records": total_exp,
            },
            "matching_records_by_branch": by_branch,
            "data_availability": {
                "revenue": "AVAILABLE" if total_perf > 0 else "NO_MATCHING_RECORDS",
                "target": "AVAILABLE" if total_perf > 0 else "NO_MATCHING_RECORDS",
                "bookings_and_cancellations": "AVAILABLE" if total_perf > 0 else "NO_MATCHING_RECORDS",
                "expenses": "AVAILABLE" if total_exp > 0 else "NO_RECORDED_EXPENSES",
            },
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
    finally:
        conn.close()


@router.post("/verify-claims")
def verify_finance_claims(
    request: VerifyClaimsRequest,
    authorization: Optional[str] = Header(None),
):
    """Independently verify AI-generated financial numerical claims against SQLite."""
    user = get_auth_user(authorization)
    _validate_date_range(request.start_date, request.end_date)
    from backend.numerical_verifier import verify_claims

    return verify_claims(
        user=user,
        claims=request.claims,
        branch_id=request.branch_id,
        franchise_id=request.franchise_id,
        start_date=request.start_date,
        end_date=request.end_date,
        abs_tol=request.abs_tol,
        rel_tol=request.rel_tol,
    )


@router.get("/recommendations/{recommendation_id}/outcome")
def get_recommendation_outcome(
    recommendation_id: int,
    authorization: Optional[str] = Header(None),
):
    """Return recommendation lifecycle, linked task status, and observed before/after metrics."""
    user = get_auth_user(authorization)
    conn = _open_connection()
    try:
        rec = _fetch_scoped_recommendation(conn, user, recommendation_id)
        branch_id = rec["branch_id"]

        activity_rows = conn.execute(
            """SELECT action, details, created_at, user_id
               FROM finance_activity_log
               WHERE recommendation_id = ?
               ORDER BY created_at ASC""",
            (recommendation_id,),
        ).fetchall()
        activity = []
        linked_task_id = None
        for row in activity_rows:
            try:
                details = json.loads(row["details"]) if row["details"] else {}
            except (TypeError, ValueError):
                details = {}
            activity.append({
                "action": row["action"],
                "details": details,
                "created_at": row["created_at"],
                "user_id": row["user_id"],
            })
            if row["action"] == "APPROVED" and details.get("task_id"):
                linked_task_id = details["task_id"]

        # finance_recommendations has no task_id column; the linked Workforce
        # task is recorded in the APPROVED activity entry's details payload.
        linked_task = None
        if linked_task_id:
            t_row = conn.execute(
                "SELECT task_id, title, status, priority, due_date FROM tasks WHERE task_id = ? AND branch_id = ?",
                (linked_task_id, branch_id),
            ).fetchone()
            if t_row:
                linked_task = dict(t_row)

        # Compare branch performance summary (observed only — never claims causation)
        metrics_row = conn.execute(
            """SELECT COALESCE(SUM(revenue), 0) AS revenue,
                      COALESCE(SUM(target), 0) AS target,
                      COALESCE(SUM(bookings), 0) AS bookings,
                      COALESCE(SUM(cancellations), 0) AS cancellations
               FROM performance_records
               WHERE branch_id = ?""",
            (branch_id,),
        ).fetchone()
        expenses_row = conn.execute(
            """SELECT COUNT(*) AS expense_records, COALESCE(SUM(amount), 0) AS expenses
               FROM finance_expenses WHERE branch_id = ?""",
            (branch_id,),
        ).fetchone()
        expense_records = int(expenses_row["expense_records"] or 0)

        return {
            "recommendation_id": recommendation_id,
            "branch_id": branch_id,
            "branch_name": rec["branch_name"],
            "status": rec["status"],
            "linked_task": linked_task,
            "observed_metrics": {
                "revenue": float(metrics_row["revenue"] or 0),
                "target": float(metrics_row["target"] or 0),
                # Null (not 0) when no expense rows exist — a recorded sum of
                # zero is only reported when expense evidence is present.
                "expenses": float(expenses_row["expenses"] or 0) if expense_records else None,
                "expense_evidence_status": "AVAILABLE" if expense_records else "UNVERIFIABLE",
                "bookings": int(metrics_row["bookings"] or 0),
                "cancellations": int(metrics_row["cancellations"] or 0),
            },
            "causation_notice": (
                "Observed financial metrics reflect correlation with the reporting period only "
                "and do not prove that changes were caused by this recommendation."
            ),
            "outcome_recorded": rec["status"] == "COMPLETED" or any(
                a["action"] in {"COMPLETED", "FEEDBACK_RECORDED"} for a in activity
            ),
            "activity_log": activity,
        }
    finally:
        conn.close()


@router.post("/recommendations/{recommendation_id}/feedback")
def record_recommendation_feedback(
    recommendation_id: int,
    request: RecommendationFeedbackRequest,
    authorization: Optional[str] = Header(None),
):
    """Record manager completion feedback and evidence into the recommendation audit trail."""
    user = get_auth_user(authorization)
    if user.get("role") not in {"Super Admin", "Franchise Owner", "Branch Manager"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only authorized managers, owners, or admins can record recommendation feedback.",
        )
    conn = _open_connection()
    try:
        rec = _fetch_scoped_recommendation(conn, user, recommendation_id)
        if rec["status"] not in {"APPROVED", "COMPLETED"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Feedback can only be recorded for approved or completed recommendations.",
            )
        existing_feedback = conn.execute(
            """SELECT 1 FROM finance_activity_log
               WHERE recommendation_id = ? AND action = 'FEEDBACK_RECORDED'
               LIMIT 1""",
            (recommendation_id,),
        ).fetchone()
        if existing_feedback:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Feedback has already been recorded for this recommendation.",
            )
        details = json.dumps({
            "outcome_notes": request.outcome_notes,
            "evidence_summary": request.evidence_summary,
            "recorded_by_role": user.get("role"),
        })
        conn.execute(
            """INSERT INTO finance_activity_log
               (recommendation_id, branch_id, user_id, action, details)
               VALUES (?, ?, ?, 'FEEDBACK_RECORDED', ?)""",
            (recommendation_id, rec["branch_id"], user.get("userId"), details),
        )
        conn.commit()
        return {
            "recommendation_id": recommendation_id,
            "status": rec["status"],
            "feedback_recorded": True,
        }
    except sqlite3.Error as exc:
        conn.rollback()
        raise _handle_database_error(exc) from exc
    finally:
        conn.close()
