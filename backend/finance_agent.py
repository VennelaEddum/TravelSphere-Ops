"""Database-backed analysis tools for the role-scoped Finance Agent."""

import json
import logging
import os
import re
import time
from datetime import date, datetime, timedelta

logger = logging.getLogger(__name__)

import requests
from fastapi import HTTPException

from backend.routes_finance import _date_conditions, _finance_scope, _where
from database.db_connection import get_connection


_FLEX_DATE_TOKEN = (
    r"\d{4}-\d{2}-\d{2}"                               # 2026-11-15
    r"|\d{1,2}\s+[A-Za-z]{3,9}\.?\s*,?\s*\d{4}"         # 15 November 2026 / 15 Nov, 2026
    r"|[A-Za-z]{3,9}\.?\s+\d{1,2},?\s*\d{4}"           # November 15, 2026 / Nov 15 2026
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{4}"                  # 15-11-2026 / 15/11/2026 (day-first)
)
_FLEX_DATE_RE = re.compile(_FLEX_DATE_TOKEN, re.IGNORECASE)
_DATE_RANGE_RE = re.compile(
    r"(" + _FLEX_DATE_TOKEN + r")\s*(?:to|until|till|through|and|[-–—])\s*(" + _FLEX_DATE_TOKEN + r")",
    re.IGNORECASE,
)
_FLEX_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d %B %Y", "%d %b %Y", "%d %B, %Y", "%d %b, %Y",
    "%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%b %d %Y",
    "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y",
)


def _parse_flexible_date(raw: str):
    text = raw.strip().rstrip(",")
    for fmt in _FLEX_DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _has_unparsed_date_expression(question: str) -> bool:
    text = question.lower()
    if re.search(
        r"\b(january|february|march|april|may|june|july|august|september|october|"
        r"november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\b",
        text,
    ):
        return True
    return bool(re.search(r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b", text))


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

    # Explicit range first: "15 November 2026 to 18 November 2026",
    # "2026-11-15 - 2026-11-18", "between 15/11/2026 and 18/11/2026", ...
    range_match = _DATE_RANGE_RE.search(text)
    if range_match:
        start = _parse_flexible_date(range_match.group(1))
        end = _parse_flexible_date(range_match.group(2))
        if start and end:
            if start > end:
                start, end = end, start
            return start.isoformat(), end.isoformat()

    matched = _FLEX_DATE_RE.search(text)
    if matched:
        single = _parse_flexible_date(matched.group(0))
        if single:
            return single.isoformat(), single.isoformat()
    return None, None


def _mentioned_branch_scope(question: str) -> int | None:
    """Return a branch_id only when the question unambiguously names exactly
    one active branch and is not asking for a multi-branch/network comparison.
    The result is still passed through _finance_scope, so it can never widen
    the caller's permitted scope."""
    text = question.casefold()
    # Only suppress auto-scoping on explicit multi-branch/network requests.
    # Bare "network"/"network-wide" is deliberately NOT a suppressor: users
    # often write "do not include network-wide figures" while asking about a
    # single branch, and that must not widen the scope back to network.
    if re.search(
        r"\b(all branches|every branch|each branch|all locations|all outlets|"
        r"across all branches|company[- ]wide|pan india|all franchises)\b",
        text,
    ):
        return None
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT branch_id, branch_name, city FROM branches WHERE is_active = 1"
        ).fetchall()
    finally:
        conn.close()
    mentioned = []
    seen = set()
    for row in rows:
        if row["branch_id"] in seen:
            continue
        names = [n for n in (row["branch_name"], row["city"]) if n]
        if any(re.search(r"\b" + re.escape(n.casefold()) + r"\b", text) for n in names):
            seen.add(row["branch_id"])
            mentioned.append(row["branch_id"])
    if len(mentioned) == 1 and _intent_for(question) != "branch_comparison":
        return mentioned[0]
    return None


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
                   COALESCE(p.perf_records, 0) AS perf_records,
                   COALESCE(e.expenses, 0) AS expenses,
                   COALESCE(e.expense_records, 0) AS expense_records
            FROM branches b
            LEFT JOIN (
                SELECT branch_id, SUM(revenue) revenue, SUM(target) target,
                       SUM(bookings) bookings, SUM(cancellations) cancellations,
                       COUNT(*) AS perf_records
                FROM performance_records
        """ + performance_filter + " GROUP BY branch_id) p ON p.branch_id = b.branch_id\n"""
        query += """
            LEFT JOIN (
                SELECT branch_id, SUM(amount) expenses, COUNT(*) AS expense_records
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
        expense_records = sum(int(row["expense_records"] or 0) for row in conn.execute(
            "SELECT COUNT(*) AS expense_records FROM finance_expenses e JOIN branches b ON b.branch_id=e.branch_id"
            + _where(expense_trend_conditions), tuple(trend_expense_params + scope_params)
        ).fetchall())
        bookings = sum(int(branch["bookings"] or 0) for branch in branches)
        cancellations = sum(int(branch["cancellations"] or 0) for branch in branches)
        branch_count = len(branches)
        performance_records = sum(int(branch["perf_records"] or 0) for branch in branches)
        return {
            "period": {"start_date": start_date, "end_date": end_date},
            "summary": {
                "revenue": revenue, "target": target, "expenses": expenses,
                "branch_count": branch_count,
                "average_revenue_per_branch": (
                    revenue / branch_count if branch_count and performance_records else None
                ),
                "performance_records": performance_records,
                "performance_evidence_status": (
                    "AVAILABLE" if performance_records else "NO_MATCHING_RECORDS"
                ),
                "branches_without_performance_records": sum(
                    1 for branch in branches if not branch["perf_records"]
                ),
                "net_after_expenses": revenue - expenses if expense_records else None,
                "net_after_expenses_status": "CALCULATED" if expense_records else "UNVERIFIABLE",
                "expense_evidence_status": "AVAILABLE" if expense_records else "NO_RECORDED_EXPENSES",
                "expense_records": expense_records, "bookings": bookings,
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
    if not api_key or not api_key.strip():
        logger.warning("Gemini fallback: GEMINI_API_KEY is not configured.")
        return None
    model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        logger.warning("Gemini fallback: invalid GEMINI_MODEL value %r.", model)
        return None
    prompt = (
        "You explain an already-calculated finance report to management. "
        "Use only the supplied aggregate facts and backend-calculated metrics. "
        "Do not invent facts, causes, customer names, or employee details, and do not recalculate or invent figures. "
        "If you reference any figure, copy it exactly from the supplied JSON. "
        "Write metric names in plain words (e.g. 'cancellation rate', 'target gap'), never snake_case. "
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
                    "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1024},
                },
                timeout=(3, 15),
            )
        except requests.Timeout:
            logger.warning("Gemini request timed out (attempt %d, model=%s).", attempt + 1, model)
            if attempt == 0:
                time.sleep(0.25)
                continue
            return None
        except requests.RequestException as exc:
            logger.warning("Gemini request failed (attempt %d, model=%s): %s", attempt + 1, model, type(exc).__name__)
            if attempt == 0:
                time.sleep(0.25)
                continue
            return None
        if response.status_code == 429 or response.status_code >= 500:
            logger.warning("Gemini transient HTTP %d (attempt %d, model=%s).", response.status_code, attempt + 1, model)
            if attempt == 0:
                time.sleep(0.25)
                continue
            return None
        break

    try:
        if response.status_code >= 400:
            logger.warning("Gemini HTTP error %d (model=%s).", response.status_code, model)
            return None
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            logger.warning("Gemini parse error: response JSON is not an object.")
            return None
        candidates = payload.get("candidates")
        if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
            logger.warning("Gemini parse error: no valid candidates returned.")
            return None
        content = candidates[0].get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list):
            logger.warning("Gemini parse error: candidate content has no parts list.")
            return None
        texts = [
            part.get("text", "")
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ]
        explanation = "\n".join(texts).strip()
        if not explanation:
            logger.warning("Gemini validation failure: empty explanation text.")
            return None
        if len(explanation) > 4000:
            logger.warning("Gemini validation failure: explanation exceeded 4000 characters (%d).", len(explanation))
            return None
        return explanation
    except (requests.RequestException, ValueError, TypeError, AttributeError) as exc:
        logger.warning("Gemini response handling failed: %s", type(exc).__name__)
        return None


def _rule_based_explanation(facts: dict) -> str:
    summary = facts["summary"]
    top = facts["top_revenue_branch"]
    if not summary.get("performance_records"):
        return (
            "No performance records were found for the selected scope and period. "
            "Revenue, target, bookings and cancellations are unavailable for this "
            "period — this does not indicate zero activity; the records may simply "
            "not have been entered for these dates."
        )
    if summary["revenue"] == 0 and summary["expenses"] == 0:
        return "No financial records were found for the selected scope and period. Add verified performance and expense records before drawing conclusions."
    findings = []
    if len(facts["requested_branches"]) == 1:
        branch = facts["requested_branches"][0]
        if not branch.get("perf_records"):
            findings.append(
                f"{branch['branch_name']} has no performance records for the selected period; "
                "revenue, target, bookings and cancellations are unavailable rather than zero."
            )
        else:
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
        def _expense_text(branch):
            if branch.get("expense_records"):
                return (
                    f"expenses {branch['expenses']:,.2f} and net after recorded expenses "
                    f"{branch['revenue'] - branch['expenses']:,.2f}"
                )
            return "expenses UNVERIFIABLE (no recorded expense data)"
        selected = facts["requested_branch_comparison"]
        findings.append("Requested branch comparison: " + "; ".join(
            f"{branch['branch_name']} recorded revenue {branch['revenue']:,.2f}, {_expense_text(branch)}"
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


_METRIC_LABELS = {
    "cancellation_rate_percent": "cancellation rate",
    "target_achievement_percent": "target achievement",
    "remaining_target_gap": "remaining target gap",
    "underperforming_branch_names": "underperforming branches",
    "expense_records": "expense records",
    "net_after_expenses": "net after expenses",
    "net_after_expenses_status": "net status",
    "expense_evidence_status": "expense evidence status",
    "branch_count": "branch count",
    "average_revenue_per_branch": "average revenue per branch",
    "high_cancellation_rate": "high cancellation rate",
    "high_expenses_vs_scope_average": "high expenses",
    "below_target": "below target",
    "requested_branches": "requested branches",
    "requested_branch_comparison": "requested branch comparison",
    "top_revenue_branch": "top revenue branch",
    "highest_expense_branch": "highest expense branch",
}


def _humanize_metrics(text: str) -> str:
    """Replace snake_case metric keys with readable labels so markdown
    renderers never turn them into stray italics (e.g. cancellation*rate*)."""
    for key, label in _METRIC_LABELS.items():
        text = re.sub(r"\b" + key + r"\b", label, text)
    return text


def _llm_safe_facts(facts: dict) -> dict:
    """Facts copy for the LLM: missing expense evidence is null + flagged,
    never a numeric zero the model could quote as '₹0 expenses'."""
    import copy
    safe = copy.deepcopy(facts)
    if not safe["summary"].get("performance_records"):
        for key in (
            "revenue", "target", "bookings", "cancellations", "expenses",
            "net_after_expenses", "target_achievement_percent",
            "cancellation_rate_percent", "remaining_target_gap",
            "average_revenue_per_branch",
        ):
            safe["summary"][key] = None
        safe["performance_evidence_note"] = (
            "No performance records match this scope and reporting period; "
            "revenue, target, bookings, cancellations and all derived metrics "
            "are UNVERIFIABLE — never report them as zero and never infer that "
            "the branch had no business activity."
        )
        safe["top_revenue_branch"] = None
        safe["underperforming_branch_names"] = []
    if not safe["summary"].get("expense_records"):
        safe["summary"]["expenses"] = None
        safe["summary"]["net_after_expenses"] = None
    for branch in safe["branches"]:
        if not branch.get("perf_records"):
            for key in ("revenue", "target", "bookings", "cancellations"):
                branch[key] = None
        if not branch.get("expense_records"):
            branch["expenses"] = None
    safe["expense_evidence_note"] = (
        "No expense records are available for this reporting period; "
        "actual expenses and net profit are UNVERIFIABLE and must never be "
        "reported as zero or ₹0."
    )
    return safe


# Fields in the LLM-bound facts copy that hold monetary amounts.
_LLM_MONEY_FIELDS = frozenset({
    "revenue", "target", "expenses", "net_after_expenses",
    "remaining_target_gap", "average_revenue_per_branch", "amount",
})


def _inr_display(value: float) -> str:
    """Indian-grouped currency string: 940000 -> '₹9,40,000.00'."""
    negative = value < 0
    int_part, _, frac = f"{abs(value):.2f}".partition(".")
    if len(int_part) > 3:
        head, tail = int_part[:-3], int_part[-3:]
        groups = []
        while head:
            groups.append(head[-2:])
            head = head[:-2]
        int_part = ",".join(reversed(groups)) + "," + tail
    return f"{'-' if negative else ''}₹{int_part}.{frac}"


def _percent_display(value: float) -> str:
    """Percentage display: 67.142857 -> '67.1%'. Facts fields ending in
    '_percent' already store percentages (x100 applied at calculation time);
    there are no 0-1 ratio fields in the facts payload."""
    return f"{value:.1f}%"


def _format_facts_for_llm(facts: dict) -> dict:
    """Deep-copied facts with monetary/percentage fields converted to display
    strings so Gemini can quote figures verbatim in the expected format.
    Integer counts and None values are preserved; the input is not mutated
    and no underlying calculation changes."""
    import copy
    formatted = copy.deepcopy(facts)

    def _fmt_mapping(mapping):
        if not isinstance(mapping, dict):
            return
        for key in _LLM_MONEY_FIELDS & mapping.keys():
            value = mapping[key]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                mapping[key] = _inr_display(float(value))
        for key, value in mapping.items():
            if (
                key.endswith("_percent")
                and isinstance(value, (int, float))
                and not isinstance(value, bool)
            ):
                mapping[key] = _percent_display(float(value))

    _fmt_mapping(formatted.get("summary"))
    for key in (
        "branches", "requested_branches", "requested_branch_comparison",
        "expense_categories", "anomalies",
    ):
        entries = formatted.get(key)
        if isinstance(entries, list):
            for entry in entries:
                _fmt_mapping(entry)
    return formatted


def _scope_consistency_leaks(reply: str, branch_id: int | None) -> list[str]:
    """Final guard: when the resolved scope is a single branch, the reply must
    not name any other active branch (which would indicate network/global data
    leaked into a branch-specific response)."""
    if branch_id is None:
        return []
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT branch_name FROM branches WHERE is_active = 1 AND branch_id != ?",
            (branch_id,),
        ).fetchall()
    finally:
        conn.close()
    text = reply.casefold()
    return [
        row["branch_name"]
        for row in rows
        if row["branch_name"]
        and re.search(r"\b" + re.escape(row["branch_name"].casefold()) + r"\b", text)
    ]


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
    if start_date is None and end_date is None and _has_unparsed_date_expression(question):
        return {
            "reply": (
                "I couldn't interpret the date range in your request. "
                "Please specify explicit dates, for example "
                "\"15 November 2026 to 18 November 2026\" or \"2026-11-15 to 2026-11-18\", "
                "or use phrases like \"this month\" or \"last month\"."
            ),
            "agent_source": "RULE_BASED_FALLBACK",
            "priority": "LOW",
            "recommendations": [],
            "data_scope": user.get("role"),
            "authorized_role": user.get("role"),
            "records_accessed": 0,
            "is_demo": False,
        }
    if branch_id is None:
        branch_id = _mentioned_branch_scope(question)
    snapshot = get_finance_snapshot(user, start_date, end_date, branch_id)
    facts = _facts_for_intent(snapshot, _intent_for(question), question)
    explanation = _gemini_explanation(_format_facts_for_llm(_llm_safe_facts(facts)))
    agent_source = "AI_GENERATED" if explanation is not None else "RULE_BASED_FALLBACK"
    if explanation is None:
        explanation = _rule_based_explanation(facts)
    explanation = _humanize_metrics(explanation)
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
    scope_branch = snapshot["branches"][0]["branch_name"] if len(snapshot["branches"]) == 1 else None
    actions = []
    if identify_underperforming_branches(snapshot):
        actions.append(
            f"{scope_branch} branch is below target — review its lead conversion and booking pipeline."
            if scope_branch else
            "Review lead conversion and booking pipeline for branches below target."
        )
    if any(item["type"] == "high_cancellation_rate" for item in anomalies):
        actions.append(
            f"Review cancellation reasons and booking confirmation practices for the {scope_branch} branch."
            if scope_branch else
            "Review cancellation reasons and booking confirmation practices."
        )
    if any(item["type"] == "high_expenses_vs_scope_average" for item in anomalies):
        actions.append("Check unusually high expense totals and validate supporting entries.")
    expense_over_revenue = [
        b for b in snapshot["branches"]
        if b.get("perf_records") and b["expenses"] > b["revenue"]
    ]
    if expense_over_revenue:
        names = ", ".join(b["branch_name"] for b in expense_over_revenue)
        actions.append(f"Review recorded expenses exceeding revenue in {names}.")
    recommendation_text = " ".join(actions) or "No threshold-based action is recommended from the current records."
    has_perf_records = bool(summary.get("performance_records"))
    priority = "NOT_ASSESSABLE" if not has_perf_records else (
        "HIGH" if any(
            branch["expenses"] > branch["revenue"] or
            (branch["target"] and branch["revenue"] / branch["target"] < 0.60) or
            (branch["bookings"] and branch["cancellations"] / branch["bookings"] > 0.20)
            for branch in snapshot["branches"]
        ) else "MEDIUM" if anomalies else "LOW"
    )
    if has_perf_records:
        performance_sentence = (
            f"Revenue {summary['revenue']:,.2f}; target {summary['target']:,.2f}; "
            f"bookings {summary['bookings']}; cancellations {summary['cancellations']}. "
        )
    else:
        performance_sentence = (
            "Revenue, target, bookings and cancellations: UNVERIFIABLE — "
            "no performance records match this scope and reporting period. "
        )
    if summary.get("expense_records"):
        expense_sentence = (
            f"recorded expenses {summary['expenses']:,.2f}; "
            f"net after recorded expenses {summary['net_after_expenses']:,.2f}.\n\n"
        )
    else:
        expense_sentence = (
            "No expense records are available for this reporting period. "
            "Actual expenses and net profit therefore remain UNVERIFIABLE.\n\n"
        )
    if has_perf_records:
        supporting_metrics = (
            f"Bookings: {summary['bookings']}; cancellations: {summary['cancellations']}; "
            f"cancellation rate: {cancellation_text}; "
            f"target achievement: {target_text}; remaining target gap: {gap_text}."
        )
    else:
        supporting_metrics = (
            "Bookings, cancellations, cancellation rate, target achievement and "
            "remaining target gap: UNVERIFIABLE (no matching performance records)."
        )
    response = (
        f"### Agent source\n{agent_source}\n\n"
        "### Financial Summary\n"
        + performance_sentence
        + expense_sentence
        + "### Key Findings\n" + explanation + "\n\n"
        "### Risks\n" + risk_text + "\n\n"
        "### Recommendations\n" + recommendation_text + "\n\n"
        f"### Priority\n{priority}\n\n"
        "### Supporting Data\n"
        f"Period: {snapshot['period']['start_date'] or 'beginning'} to {snapshot['period']['end_date'] or 'present'}; "
        + supporting_metrics
    )
    if facts["requested_branches"]:
        branch_lines = []
        for branch in facts["requested_branches"]:
            if branch.get("expense_records"):
                expense_part = (
                    f"recorded expenses {branch['expenses']:,.2f}; "
                    f"net after recorded expenses {branch['revenue'] - branch['expenses']:,.2f}; "
                )
            else:
                expense_part = (
                    "no expense records on file — expenses and net profit UNVERIFIABLE; "
                )
            if branch.get("perf_records"):
                perf_part = (
                    f"revenue {branch['revenue']:,.2f}; target {branch['target']:,.2f}; "
                )
            else:
                perf_part = (
                    "revenue, target, bookings, cancellations: UNVERIFIABLE "
                    "(no performance records for this period); "
                )
            if branch.get("perf_records"):
                volume_part = f"bookings {branch['bookings']}; cancellations {branch['cancellations']}"
            else:
                volume_part = ""
            branch_lines.append(
                (
                    f"{branch['branch_name']}: " + perf_part + expense_part + volume_part
                ).rstrip().rstrip(";")
            )
        response += "\n\n" + "\n".join(branch_lines)
    scope_leaks = _scope_consistency_leaks(response, branch_id)
    if scope_leaks:
        logger.warning(
            "Assistant reply scope leak: branch_id=%s reply mentions out-of-scope branches %s",
            branch_id, scope_leaks,
        )
    scope_label = user.get("role")
    if branch_id is not None:
        scoped_branch = next(
            (b for b in snapshot["branches"] if b["branch_id"] == branch_id), None
        )
        if scoped_branch:
            scope_label = f"{scope_label} · {scoped_branch['branch_name']}"
    return {
        "reply": response,
        "agent_source": agent_source,
        "priority": priority,
        "recommendations": actions,
        "data_scope": scope_label,
        "authorized_role": user.get("role"),
        "records_accessed": len(snapshot["branches"]),
        "is_demo": False,
    }
