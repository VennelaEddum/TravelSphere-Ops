"""Database-backed analysis tools for the role-scoped Finance Agent."""

import json
import os
import re
import time
from datetime import date, timedelta

import requests
from fastapi import HTTPException

from backend.routes_finance import _date_conditions, _finance_scope, _where
from database.db_connection import get_connection


def _requested_period(question: str) -> tuple[str | None, str | None]:
    today = date.today()
    text = question.lower()
    if "this month" in text or "month to date" in text:
        return date(today.year, today.month, 1).isoformat(), today.isoformat()
    if "last month" in text:
        end = date(today.year, today.month, 1) - timedelta(days=1)
        return date(end.year, end.month, 1).isoformat(), end.isoformat()
    if "this quarter" in text or "quarter to date" in text:
        return date(today.year, ((today.month - 1) // 3) * 3 + 1, 1).isoformat(), today.isoformat()
    if "year to date" in text or "this year" in text:
        return date(today.year, 1, 1).isoformat(), today.isoformat()
    matched = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if matched:
        return matched.group(1), matched.group(1)
    return None, None


def get_finance_snapshot(
    user: dict,
    start_date: str | None = None,
    end_date: str | None = None,
    branch_id: int | None = None,
) -> dict:
    """Load only aggregate finance data visible to the authenticated role."""
    conn = get_connection()
    try:
        parsed_start, parsed_end = _as_date(start_date), _as_date(end_date)
        if parsed_start and parsed_end and parsed_start > parsed_end:
            raise HTTPException(status_code=422, detail="start_date must be on or before end_date.")
        scope, scope_params = _finance_scope(conn, user, branch_id)
        performance_dates, performance_params = _date_conditions("record_date", parsed_start, parsed_end)
        expense_dates, expense_params = _date_conditions("expense_date", parsed_start, parsed_end)
        performance_filter = _where(performance_dates)
        expense_filter = _where(expense_dates)
        query = """
            SELECT b.branch_id, b.branch_name, b.franchise_id,
                   COALESCE(p.revenue, 0) AS revenue, COALESCE(p.target, 0) AS target,
                   COALESCE(p.bookings, 0) AS bookings, COALESCE(p.cancellations, 0) AS cancellations,
                   COALESCE(e.expenses, 0) AS expenses
            FROM branches b
            LEFT JOIN (
                SELECT branch_id, SUM(revenue) revenue, SUM(target) target,
                       SUM(bookings) bookings, SUM(cancellations) cancellations
                FROM performance_records
        """ + performance_filter + " GROUP BY branch_id) p ON p.branch_id = b.branch_id\n"""
        query += """
            LEFT JOIN (
                SELECT branch_id, SUM(amount) expenses
                FROM finance_expenses
        """ + expense_filter + " GROUP BY branch_id) e ON e.branch_id = b.branch_id\n"
        query += _where(scope) + " ORDER BY b.branch_name COLLATE NOCASE"
        branches = [dict(row) for row in conn.execute(
            query,
            tuple(performance_params + expense_params + scope_params),
        ).fetchall()]

        performance_trend_conditions, trend_performance_params = _date_conditions(
            "p.record_date", parsed_start, parsed_end
        )
        performance_trend_conditions.extend(scope)
        expense_trend_conditions, trend_expense_params = _date_conditions(
            "e.expense_date", parsed_start, parsed_end
        )
        expense_trend_conditions.extend(scope)
        performance_rows = conn.execute(
            """SELECT p.record_date AS date, SUM(p.revenue) revenue, SUM(p.target) target,
                      SUM(p.bookings) bookings, SUM(p.cancellations) cancellations
               FROM performance_records p JOIN branches b ON b.branch_id = p.branch_id"""
            + _where(performance_trend_conditions) + " GROUP BY p.record_date ORDER BY p.record_date",
            tuple(trend_performance_params + scope_params),
        ).fetchall()
        expense_rows = conn.execute(
            """SELECT e.expense_date AS date, SUM(e.amount) expenses
               FROM finance_expenses e JOIN branches b ON b.branch_id = e.branch_id"""
            + _where(expense_trend_conditions) + " GROUP BY e.expense_date ORDER BY e.expense_date",
            tuple(trend_expense_params + scope_params),
        ).fetchall()
        category_rows = conn.execute(
            """SELECT e.category, SUM(e.amount) amount
               FROM finance_expenses e JOIN branches b ON b.branch_id = e.branch_id"""
            + _where(expense_trend_conditions) + " GROUP BY e.category ORDER BY amount DESC",
            tuple(trend_expense_params + scope_params),
        ).fetchall()
        trends = {}
        for row in performance_rows:
            trends[row["date"]] = {
                "date": row["date"], "revenue": float(row["revenue"] or 0),
                "target": float(row["target"] or 0), "bookings": int(row["bookings"] or 0),
                "cancellations": int(row["cancellations"] or 0), "expenses": 0.0,
            }
        for row in expense_rows:
            trends.setdefault(row["date"], {
                "date": row["date"], "revenue": 0.0, "target": 0.0,
                "bookings": 0, "cancellations": 0, "expenses": 0.0,
            })["expenses"] = float(row["expenses"] or 0)

        revenue = sum(float(branch["revenue"] or 0) for branch in branches)
        target = sum(float(branch["target"] or 0) for branch in branches)
        expenses = sum(float(branch["expenses"] or 0) for branch in branches)
        bookings = sum(int(branch["bookings"] or 0) for branch in branches)
        cancellations = sum(int(branch["cancellations"] or 0) for branch in branches)
        branch_count = len(branches)
        return {
            "period": {"start_date": start_date, "end_date": end_date},
            "summary": {
                "revenue": revenue, "target": target, "expenses": expenses,
                "branch_count": branch_count,
                "average_revenue_per_branch": revenue / branch_count if branch_count else None,
                "net_after_expenses": revenue - expenses, "bookings": bookings,
                "cancellations": cancellations,
                "cancellation_rate_percent": cancellations / bookings * 100 if bookings else None,
                "target_achievement_percent": revenue / target * 100 if target else None,
                "remaining_target_gap": max(target - revenue, 0) if target else None,
            },
            "branches": branches,
            "trends": list(trends.values()),
            "expense_categories": [dict(row) for row in category_rows],
        }
    finally:
        conn.close()


def _as_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Dates must use YYYY-MM-DD format.") from exc


def get_finance_summary(snapshot: dict) -> dict:
    return snapshot["summary"]


def get_branch_performance(snapshot: dict) -> list[dict]:
    return snapshot["branches"]


def get_revenue_trends(snapshot: dict) -> list[dict]:
    return snapshot["trends"]


def get_expense_summary(snapshot: dict) -> list[dict]:
    return snapshot["expense_categories"]


def get_booking_statistics(snapshot: dict) -> dict:
    return {"bookings": snapshot["summary"]["bookings"]}


def get_cancellation_statistics(snapshot: dict) -> dict:
    return {
        "cancellations": snapshot["summary"]["cancellations"],
        "cancellation_rate_percent": snapshot["summary"]["cancellation_rate_percent"],
    }


def compare_branches(snapshot: dict) -> list[dict]:
    return sorted(snapshot["branches"], key=lambda branch: branch["revenue"], reverse=True)


def get_target_achievement(snapshot: dict) -> dict:
    summary = snapshot["summary"]
    return {"achievement_percent": summary["target_achievement_percent"], "remaining_gap": summary["remaining_target_gap"]}


def identify_underperforming_branches(snapshot: dict) -> list[dict]:
    return [branch for branch in snapshot["branches"] if branch["target"] > 0 and branch["revenue"] < branch["target"]]


def get_financial_anomalies(snapshot: dict) -> list[dict]:
    branches = snapshot["branches"]
    expense_values = [branch["expenses"] for branch in branches]
    average_expense = sum(expense_values) / len(expense_values) if expense_values else 0
    anomalies = []
    for branch in branches:
        if branch["revenue"] < branch["target"] and branch["target"] > 0:
            anomalies.append({"branch_id": branch["branch_id"], "branch_name": branch["branch_name"], "type": "below_target"})
        if branch["bookings"] and branch["cancellations"] / branch["bookings"] > 0.10:
            anomalies.append({"branch_id": branch["branch_id"], "branch_name": branch["branch_name"], "type": "high_cancellation_rate"})
        if average_expense > 0 and branch["expenses"] > average_expense * 1.5:
            anomalies.append({"branch_id": branch["branch_id"], "branch_name": branch["branch_name"], "type": "high_expenses_vs_scope_average"})
    return anomalies


def _intent_for(question: str) -> str:
    text = question.lower()
    if any(word in text for word in ("compare", "highest", "lowest", "top branch", "rank")):
        return "branch_comparison"
    if any(word in text for word in ("cancel", "cancellation")):
        return "cancellation_analysis"
    if any(phrase in text for phrase in ("total bookings", "booking statistics", "booking count", "booking trends")):
        return "booking_statistics"
    if any(word in text for word in ("expense", "cost")):
        return "expense_analysis"
    if any(word in text for word in ("decline", "growth", "trend", "over time")):
        return "revenue_trend_analysis"
    if any(word in text for word in ("target", "underperform", "below", "gap")):
        return "target_analysis"
    if any(word in text for word in ("improve", "action", "recommend", "risk", "anomal")):
        return "risk_and_action_analysis"
    return "financial_summary"


def _is_finance_question(question: str, role: str | None = None) -> bool:
    text = question.lower()
    if re.search(
        r"\b(finance|financial|revenue|profit|expense|expenses|costs?|target|cancellations?|cancel rate|"
        r"underperform(?:ing)?|margin|risk|anomal(?:y|ies))\b", text
    ):
        return True
    if re.search(r"\b(compare|comparison)\b", text) and re.search(r"\bbranches\b", text):
        return True
    booking_metrics = re.search(r"\b(total bookings|booking statistics|booking count|booking trends)\b", text)
    return bool(booking_metrics and role in {"Super Admin", "Franchise Owner", "Branch Manager"})


def _facts_for_intent(snapshot: dict, intent: str, question: str) -> dict:
    branches = snapshot["branches"]
    top = max(branches, key=lambda branch: branch["revenue"], default=None)
    high_expense = max(branches, key=lambda branch: branch["expenses"], default=None)
    underperformers = identify_underperforming_branches(snapshot)
    question_text = question.casefold()
    mentioned = [branch for branch in branches if branch["branch_name"].casefold() in question_text]
    if not mentioned and len(branches) == 1 and re.search(r"\b(my|this|assigned) branch\b", question_text):
        mentioned = branches
    return {
        "period": snapshot["period"],
        "summary": snapshot["summary"],
        "branches": branches,
        "top_revenue_branch": top["branch_name"] if top else None,
        "highest_expense_branch": high_expense["branch_name"] if high_expense else None,
        "requested_branches": mentioned,
        "requested_branch_comparison": mentioned if len(mentioned) > 1 else [],
        "underperforming_branch_names": [branch["branch_name"] for branch in underperformers],
        "anomalies": get_financial_anomalies(snapshot),
        "expense_categories": snapshot["expense_categories"],
        "intent": intent,
    }


def _gemini_explanation(facts: dict) -> str | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        return None
    prompt = (
        "You explain an already-calculated finance report to management. "
        "Use only the supplied aggregate facts. Do not invent facts, actions, causes, or figures. "
        "Do not output numerals, number words, percentages, currency amounts, customer names, or employee details. "
        "Clearly label assumptions. In 3 short bullets, explain likely operational meaning and practical next steps.\n"
        + json.dumps(facts, separators=(",", ":"), ensure_ascii=False)
    )
    response = None
    for attempt in range(2):
        try:
            response = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json={
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.2, "maxOutputTokens": 256},
                },
                timeout=(3, 15),
            )
        except requests.RequestException:
            if attempt == 0:
                time.sleep(0.25)
                continue
            return None
        if response.status_code == 429 or response.status_code >= 500:
            if attempt == 0:
                time.sleep(0.25)
                continue
            return None
        break

    try:
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            return None
        candidates = payload.get("candidates")
        if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
            return None
        content = candidates[0].get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list):
            return None
        texts = [
            part.get("text", "")
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ]
        explanation = "\n".join(texts).strip()
        if not explanation or len(explanation) > 2200 or re.search(
            r"\d|[%$₹]|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|first|second|third|percent|percentage|hundred|thousand|million)\b",
            explanation,
            re.IGNORECASE,
        ):
            return None
        return explanation
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        return None


def _rule_based_explanation(facts: dict) -> str:
    summary = facts["summary"]
    top = facts["top_revenue_branch"]
    if summary["revenue"] == 0 and summary["expenses"] == 0:
        return "No financial records were found for the selected scope and period. Add verified performance and expense records before drawing conclusions."
    findings = []
    if len(facts["requested_branches"]) == 1:
        branch = facts["requested_branches"][0]
        achievement = branch["revenue"] / branch["target"] * 100 if branch["target"] else None
        cancellation = branch["cancellations"] / branch["bookings"] * 100 if branch["bookings"] else None
        findings.append(
            f"{branch['branch_name']} recorded revenue {branch['revenue']:,.2f}, "
            f"against target {branch['target']:,.2f}; "
            f"achievement is {achievement:.1f}%" if achievement is not None else
            f"{branch['branch_name']} recorded revenue {branch['revenue']:,.2f} with no target recorded"
        )
        if cancellation is not None:
            findings.append(f"Its recorded cancellation rate is {cancellation:.1f}%.")
    if facts["intent"] == "branch_comparison" and len(facts["requested_branch_comparison"]) > 1:
        selected = facts["requested_branch_comparison"]
        findings.append("Requested branch comparison: " + "; ".join(
            f"{branch['branch_name']} recorded revenue {branch['revenue']:,.2f}, "
            f"expenses {branch['expenses']:,.2f}, and net after recorded expenses "
            f"{branch['revenue'] - branch['expenses']:,.2f}"
            for branch in selected
        ) + ".")
    if top:
        findings.append(f"{top} has the highest recorded revenue in the visible scope.")
    if facts["underperforming_branch_names"]:
        findings.append("Some branches are below their recorded targets; review their booking pipeline and local operating constraints.")
    if summary["cancellation_rate_percent"] is not None and summary["cancellation_rate_percent"] > 10:
        findings.append("The cancellation rate is elevated; review cancellation reasons and booking confirmation practices.")
    if not findings:
        findings.append("No threshold-based underperformance or cancellation risk was detected in the available records.")
    return " ".join(findings)


def answer_finance_question(
    question: str,
    user: dict,
    start_date: str | None = None,
    end_date: str | None = None,
    branch_id: int | None = None,
    force_finance: bool = False,
) -> dict | None:
    """Answer a finance intent with calculated facts plus optional qualitative Gemini context."""
    if not force_finance and not _is_finance_question(question, user.get("role")):
        return None
    if user.get("role") not in {"Super Admin", "Franchise Owner", "Branch Manager"}:
        raise HTTPException(status_code=403, detail="This role cannot access financial information.")
    parsed_start, parsed_end = _requested_period(question)
    start_date = start_date or parsed_start
    end_date = end_date or parsed_end
    snapshot = get_finance_snapshot(user, start_date, end_date, branch_id)
    facts = _facts_for_intent(snapshot, _intent_for(question), question)
    explanation = _gemini_explanation(facts)
    agent_source = "AI_GENERATED" if explanation is not None else "RULE_BASED_FALLBACK"
    if explanation is None:
        explanation = _rule_based_explanation(facts)
    summary = snapshot["summary"]
    cancellation = summary["cancellation_rate_percent"]
    target = summary["target_achievement_percent"]
    gap = summary["remaining_target_gap"]
    cancellation_text = f"{cancellation:.1f}%" if cancellation is not None else "not available"
    target_text = f"{target:.1f}%" if target is not None else "not available"
    gap_text = f"{gap:,.2f}" if gap is not None else "not available"
    anomalies = get_financial_anomalies(snapshot)
    risk_text = "; ".join(
        f"{item['branch_name']}: {item['type'].replace('_', ' ')}" for item in anomalies
    ) or "No rule-based risk thresholds were met in the available records."
    actions = []
    if identify_underperforming_branches(snapshot):
        actions.append("Review lead conversion and booking pipeline for branches below target.")
    if any(item["type"] == "high_cancellation_rate" for item in anomalies):
        actions.append("Review cancellation reasons and booking confirmation practices.")
    if any(item["type"] == "high_expenses_vs_scope_average" for item in anomalies):
        actions.append("Check unusually high expense totals and validate supporting entries.")
    if any(branch["expenses"] > branch["revenue"] for branch in snapshot["branches"]):
        actions.append("Review branches where recorded expenses exceed recorded revenue.")
    recommendation_text = " ".join(actions) or "No threshold-based action is recommended from the current records."
    priority = "HIGH" if any(
        branch["expenses"] > branch["revenue"] or
        (branch["target"] and branch["revenue"] / branch["target"] < 0.60) or
        (branch["bookings"] and branch["cancellations"] / branch["bookings"] > 0.20)
        for branch in snapshot["branches"]
    ) else "MEDIUM" if anomalies else "LOW"
    response = (
        f"### Agent source\n{agent_source}\n\n"
        "### Financial Summary\n"
        f"Revenue {summary['revenue']:,.2f}; recorded expenses {summary['expenses']:,.2f}; "
        f"net after recorded expenses {summary['net_after_expenses']:,.2f}.\n\n"
        "### Key Findings\n" + explanation + "\n\n"
        "### Risks\n" + risk_text + "\n\n"
        "### Recommendations\n" + recommendation_text + "\n\n"
        f"### Priority\n{priority}\n\n"
        "### Supporting Data\n"
        f"Bookings: {summary['bookings']}; cancellations: {summary['cancellations']}; "
        f"cancellation rate: {cancellation_text}; "
        f"target achievement: {target_text}; remaining target gap: {gap_text}."
    )
    if facts["requested_branches"]:
        response += "\n\n" + "\n".join(
            f"{branch['branch_name']}: revenue {branch['revenue']:,.2f}; target {branch['target']:,.2f}; "
            f"recorded expenses {branch['expenses']:,.2f}; net after recorded expenses "
            f"{branch['revenue'] - branch['expenses']:,.2f}; bookings {branch['bookings']}; "
            f"cancellations {branch['cancellations']}"
            for branch in facts["requested_branches"]
        )
    return {
        "reply": response,
        "agent_source": agent_source,
        "priority": priority,
        "recommendations": actions,
        "data_scope": user.get("role"),
        "authorized_role": user.get("role"),
        "records_accessed": len(snapshot["branches"]),
        "is_demo": False,
    }
