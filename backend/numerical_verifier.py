"""Independent, deterministic Numerical Answer Verification Engine for Module 2.

Computes ground-truth reference metrics directly from SQLite (never using an LLM)
and compares AI-generated numerical claims against them.
"""

from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Optional

from backend.routes_finance import _date_conditions, _finance_scope, _where
from database.db_connection import get_connection

SUPPORTED_METRICS = {
    "revenue",
    "target",
    "expenses",
    "bookings",
    "cancellations",
    "cancellation_rate",
    "target_achievement",
    "net_profit",
}

DEFAULT_CURRENCY_ABS_TOL = 1.0      # INR 1.00 tolerance for rounding
DEFAULT_PERCENT_ABS_TOL = 0.1       # 0.1 percentage point tolerance
DEFAULT_REL_TOL = 0.005             # 0.5% relative tolerance


def _to_decimal(value: Any) -> Optional[Decimal]:
    if value is None or isinstance(value, bool):
        return None
    try:
        dec = Decimal(str(value))
        if not dec.is_finite():
            return None
        return dec
    except (InvalidOperation, ValueError, TypeError):
        return None


def _round_value(value: Optional[Decimal], places: int = 2) -> Optional[float]:
    if value is None:
        return None
    quant = Decimal("1") if places == 0 else Decimal("0." + "0" * places)
    return float(value.quantize(quant, rounding=ROUND_HALF_UP))


def compute_reference_metrics(
    user: dict,
    branch_id: Optional[int] = None,
    franchise_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[str, Optional[Decimal]]:
    """Compute trusted ground-truth financial metrics directly from SQLite."""
    conn = get_connection()
    try:
        scope, scope_params = _finance_scope(conn, user, branch_id, franchise_id)

        perf_dates, perf_params = _date_conditions("p.record_date", start_date, end_date)
        perf_row = conn.execute(
            """SELECT
                   COUNT(p.record_id) AS record_count,
                   COALESCE(SUM(p.revenue), 0) AS revenue,
                   COALESCE(SUM(p.target), 0) AS target,
                   COALESCE(SUM(p.bookings), 0) AS bookings,
                   COALESCE(SUM(p.cancellations), 0) AS cancellations
               FROM performance_records p
               JOIN branches b ON b.branch_id = p.branch_id"""
            + _where(perf_dates + scope),
            tuple(perf_params + scope_params),
        ).fetchone()

        exp_dates, exp_params = _date_conditions("e.expense_date", start_date, end_date)
        exp_row = conn.execute(
            """SELECT
                   COUNT(e.expense_id) AS expense_count,
                   COALESCE(SUM(e.amount), 0) AS expenses
               FROM finance_expenses e
               JOIN branches b ON b.branch_id = e.branch_id"""
            + _where(exp_dates + scope),
            tuple(exp_params + scope_params),
        ).fetchone()
    finally:
        conn.close()

    has_perf = int(perf_row["record_count"] or 0) > 0
    has_exp = int(exp_row["expense_count"] or 0) > 0

    revenue = _to_decimal(perf_row["revenue"]) if has_perf else None
    target = _to_decimal(perf_row["target"]) if has_perf else None
    bookings = _to_decimal(perf_row["bookings"]) if has_perf else None
    cancellations = _to_decimal(perf_row["cancellations"]) if has_perf else None
    expenses = _to_decimal(exp_row["expenses"]) if has_exp else None

    cancellation_rate: Optional[Decimal] = None
    if has_perf and bookings is not None and bookings > 0 and cancellations is not None:
        cancellation_rate = (cancellations / bookings) * Decimal("100")

    target_achievement: Optional[Decimal] = None
    if has_perf and target is not None and target > 0 and revenue is not None:
        target_achievement = (revenue / target) * Decimal("100")

    net_profit: Optional[Decimal] = None
    if revenue is not None and expenses is not None:
        net_profit = revenue - expenses

    return {
        "revenue": revenue,
        "target": target,
        "expenses": expenses,
        "bookings": bookings,
        "cancellations": cancellations,
        "cancellation_rate": cancellation_rate,
        "target_achievement": target_achievement,
        "net_profit": net_profit,
    }


def verify_metric_claim(
    metric_name: str,
    generated_value: Any,
    reference_value: Optional[Decimal],
    reporting_period: str,
    abs_tol: Optional[float] = None,
    rel_tol: float = DEFAULT_REL_TOL,
) -> dict[str, Any]:
    """Compare one AI-generated numerical claim against its trusted reference value."""
    normalized_metric = metric_name.strip().lower()
    gen_dec = _to_decimal(generated_value)

    if normalized_metric not in SUPPORTED_METRICS:
        return {
            "metric_name": metric_name,
            "generated_value": _round_value(gen_dec),
            "reference_value": None,
            "absolute_difference": None,
            "relative_difference": None,
            "reporting_period": reporting_period,
            "status": "UNVERIFIABLE",
            "reason": f"Unsupported metric '{metric_name}'.",
        }

    if gen_dec is None:
        return {
            "metric_name": metric_name,
            "generated_value": None,
            "reference_value": _round_value(reference_value),
            "absolute_difference": None,
            "relative_difference": None,
            "reporting_period": reporting_period,
            "status": "NOT_APPLICABLE",
            "reason": "No numerical claim supplied.",
        }

    if reference_value is None:
        return {
            "metric_name": metric_name,
            "generated_value": _round_value(gen_dec),
            "reference_value": None,
            "absolute_difference": None,
            "relative_difference": None,
            "reporting_period": reporting_period,
            "status": "UNVERIFIABLE",
            "reason": "Underlying database records are missing or denominator is zero.",
        }

    is_percent = normalized_metric in {"cancellation_rate", "target_achievement"}
    is_count = normalized_metric in {"bookings", "cancellations"}
    effective_abs_tol = (
        Decimal(str(abs_tol))
        if abs_tol is not None
        else (
            Decimal("0")
            if is_count
            else (Decimal(str(DEFAULT_PERCENT_ABS_TOL)) if is_percent else Decimal(str(DEFAULT_CURRENCY_ABS_TOL)))
        )
    )

    abs_diff = abs(gen_dec - reference_value)
    rel_diff = (abs_diff / abs(reference_value)) if reference_value != 0 else (Decimal("0") if abs_diff == 0 else None)

    within_abs = abs_diff <= effective_abs_tol
    within_rel = (rel_diff is not None and rel_diff <= Decimal(str(rel_tol))) and not is_count
    status = "VERIFIED" if (within_abs or within_rel) else "MISMATCH"

    places = 0 if is_count else 2
    return {
        "metric_name": metric_name,
        "generated_value": _round_value(gen_dec, places),
        "reference_value": _round_value(reference_value, places),
        "absolute_difference": _round_value(abs_diff, 4),
        "relative_difference": _round_value(rel_diff * Decimal("100"), 4) if rel_diff is not None else None,
        "reporting_period": reporting_period,
        "status": status,
        "reason": "Matches reference value within tolerance." if status == "VERIFIED" else "Exceeds verification tolerance.",
    }


def verify_claims(
    user: dict,
    claims: dict[str, Any],
    branch_id: Optional[int] = None,
    franchise_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    abs_tol: Optional[float] = None,
    rel_tol: float = DEFAULT_REL_TOL,
) -> dict[str, Any]:
    """Verify a mapping of AI-generated financial claims against database ground truth."""
    references = compute_reference_metrics(
        user=user,
        branch_id=branch_id,
        franchise_id=franchise_id,
        start_date=start_date,
        end_date=end_date,
    )
    period_label = (
        f"{start_date.isoformat() if start_date else 'ALL'} to {end_date.isoformat() if end_date else 'ALL'}"
    )
    results = [
        verify_metric_claim(
            metric_name=metric,
            generated_value=val,
            reference_value=references.get(metric.strip().lower()),
            reporting_period=period_label,
            abs_tol=abs_tol,
            rel_tol=rel_tol,
        )
        for metric, val in claims.items()
    ]
    summary = {
        "total": len(results),
        "verified": sum(1 for r in results if r["status"] == "VERIFIED"),
        "mismatch": sum(1 for r in results if r["status"] == "MISMATCH"),
        "unverifiable": sum(1 for r in results if r["status"] == "UNVERIFIABLE"),
        "not_applicable": sum(1 for r in results if r["status"] == "NOT_APPLICABLE"),
    }
    return {
        "reporting_period": period_label,
        "authorized_role": user.get("role"),
        "source_of_truth": "SQLite deterministic aggregation (no LLM)",
        "summary": summary,
        "results": results,
    }
