"""
TRAVELSPHERE OPS - Automated Travel Reminder Engine
Enterprise Evaluation Service & Background Scheduler.

Timing Specification:
- Destination Reminder:
  - Intended Due Date: Exactly 10 days before departure (days_away == 10).
  - Late Catch-up Grace Period: 2 Days (days_away == 9 or days_away == 8).
  - Before Scheduled Date (days_away > 10): Strictly not sent (not yet due).
  - Expired Catch-up Period (days_away < 8): Strictly not sent (grace period expired).
- Pre-Departure Reminder:
  - Intended Due Date: Exactly 3 days before departure (days_away == 3).
  - Late Catch-up Grace Period: 2 Days (days_away == 2 or days_away == 1).
  - Before Scheduled Date (days_away > 3): Strictly not sent (not yet due).
  - Expired Catch-up Period (days_away < 1): Strictly not sent (grace period expired).
- Past Departures (days_away < 0): Strictly excluded.
- Customer Recipient Model:
  - No external customer portal or customer login role exists in the 4-role hierarchy.
  - Generates personalized customer-facing reminder content awaiting customer delivery/handover.
  - Made accessible to authorized internal staff (user_id = staff_id) and branch managers.
  - Tagged as 'Customer Travel Reminder' with target_role = 'Customer'.
  - Does NOT leak customer consent preferences or PII into the notification message.
  - Zero external SMS, email, or WhatsApp sending.
"""

import asyncio
import json
import logging
from datetime import datetime, date, timedelta
from typing import Optional, Dict, Any, List
from database.db_connection import get_connection
from backend.services.notification_service import NotificationService

logger = logging.getLogger("travel_reminder_service")

# Clearly defined Late Catch-up Grace Period: 2 calendar days
LATE_CATCHUP_GRACE_PERIOD_DAYS = 2

class TravelReminderService:
    """
    Automated evaluation service for travel reminders with strict timing,
    injectable reference date support, and deterministic deduplication.
    """

    @staticmethod
    def evaluate_reminders(reference_date: Optional[date] = None) -> Dict[str, Any]:
        """
        Evaluates confirmed bookings against the reference date and dispatches in-app notifications.
        - Exactly 10 days before departure: Destination Reminder (on-time).
        - 9 and 8 days before departure: Destination Reminder (late catch-up).
        - Exactly 3 days before departure: Pre-Departure Alert (on-time).
        - 2 and 1 days before departure: Pre-Departure Alert (late catch-up).
        - Excludes any booking before its scheduled date or after its catch-up grace period.
        - Excludes past trips (days_away < 0) and cancelled/inactive bookings.
        - Dispatches customer-facing reminders (labeled awaiting customer delivery, no consent data exposure).
        - Dispatches internal staff operational alerts.
        - Dispatches Super Admin executive tour departure alerts.
        - Deterministic idempotency keys guarantee zero duplicates across scheduler runs and restarts.
        """
        ref = reference_date or datetime.now().date()
        target_10d = (ref + timedelta(days=10)).strftime("%Y-%m-%d")
        target_3d = (ref + timedelta(days=3)).strftime("%Y-%m-%d")

        conn = get_connection()
        cursor = conn.cursor()

        ref_str = ref.strftime("%Y-%m-%d")

        # Query only active and confirmed future bookings joined with customer profile and branch info
        cursor.execute("""
            SELECT bk.*, b.branch_name, f.franchise_name,
                   c.full_name as cust_full_name, c.email as cust_email,
                   c.phone as cust_phone, c.city as cust_city,
                   c.preferred_destinations, c.communication_consent,
                   c.communication_preferences
            FROM bookings bk
            LEFT JOIN branches b ON bk.branch_id = b.branch_id
            LEFT JOIN franchises f ON bk.franchise_id = f.franchise_id
            LEFT JOIN customers c ON bk.customer_id = c.customer_id
            WHERE LOWER(bk.status) IN ('confirmed', 'active')
              AND bk.travel_date >= ?
        """, (ref_str,))
        confirmed_bookings = [dict(r) for r in cursor.fetchall()]
        conn.close()

        results = {
            "reference_date": ref.strftime("%Y-%m-%d"),
            "evaluated_bookings": len(confirmed_bookings),
            "target_10d": target_10d,
            "target_3d": target_3d,
            "late_catchup_grace_period_days": LATE_CATCHUP_GRACE_PERIOD_DAYS,
            "destination_10d_reminders": 0,       # Total destination reminders dispatched
            "destination_on_time_reminders": 0,  # Exact 10d
            "destination_catchup_reminders": 0,  # Catch-up (8d-9d)
            "predeparture_3d_reminders": 0,       # Total predeparture reminders dispatched
            "predeparture_on_time_reminders": 0, # Exact 3d
            "predeparture_catchup_reminders": 0, # Catch-up (1d-2d)
            "customer_destination_reminders": 0,
            "customer_predeparture_reminders": 0,
            "staff_destination_reminders": 0,
            "staff_predeparture_reminders": 0,
            "admin_upcoming_notifications": 0,
            "duplicates_suppressed": 0,
            "dispatched_details": []
        }

        for bk in confirmed_bookings:
            t_date = bk.get("travel_date")
            b_id = bk["booking_id"]
            b_ref = bk["booking_reference"]
            pkg_name = bk["package_name"]
            c_name = bk.get("customer_name") or bk.get("cust_full_name") or "Traveler"
            branch_id = bk.get("branch_id")
            franchise_id = bk.get("franchise_id")
            staff_id = bk.get("assigned_staff_id") or 4
            branch_name = bk.get("branch_name") or f"Branch #{branch_id}"
            franchise_name = bk.get("franchise_name") or f"Franchise #{franchise_id}"

            try:
                t_date_obj = datetime.strptime(t_date, "%Y-%m-%d").date()
                days_away = (t_date_obj - ref).days
            except (ValueError, TypeError):
                continue

            # Strict exclusion of past departures
            if days_away < 0:
                continue

            # -------------------------------------------------------------
            # A. DESTINATION REMINDER: Scheduled at 10 Days (Grace: 9 & 8 Days)
            # -------------------------------------------------------------
            is_dest_on_time = (days_away == 10)
            is_dest_catch_up = (8 <= days_away <= 9)

            if is_dest_on_time or is_dest_catch_up:
                # 1. Customer-Facing Reminder Record (Awaiting internal staff delivery, no consent data exposure)
                cust_key_10d = f"reminder_customer_destination_{b_id}_{t_date}"
                if is_dest_on_time:
                    cust_title_10d = f"Upcoming Journey: {pkg_name} (10 Days Away)"
                    cust_msg_10d = (
                        f"[Customer Reminder Content - Awaiting Customer Delivery] Dear {c_name}, "
                        f"your journey '{pkg_name}' departs on {t_date} (10 days away)! "
                        f"Please review your tour itinerary and packing checklist. Ref: {b_ref}."
                    )
                else:
                    cust_title_10d = f"Upcoming Journey: {pkg_name} ({days_away} Days Away)"
                    cust_msg_10d = (
                        f"[Customer Reminder Content - Awaiting Customer Delivery] Dear {c_name}, "
                        f"your journey '{pkg_name}' departs on {t_date} ({days_away} days away)! "
                        f"Please review your tour itinerary and packing checklist. Ref: {b_ref}."
                    )

                res_cust_10d = NotificationService.create_notification(
                    title=cust_title_10d,
                    message=cust_msg_10d,
                    category="Customer Travel Reminder",
                    priority="Medium",
                    target_role="Customer",
                    user_id=staff_id,  # Associated with assigned staff member
                    branch_id=branch_id,
                    franchise_id=franchise_id,
                    action_route="/bookings",
                    related_record_type="BOOKING",
                    related_record_id=b_id,
                    idempotency_key=cust_key_10d
                )
                if res_cust_10d.get("is_duplicate"):
                    results["duplicates_suppressed"] += 1
                else:
                    results["customer_destination_reminders"] += 1

                # 2. Staff Operational Preparation Alert
                key_10d = f"reminder_destination_10d_{b_id}_{t_date}"
                if is_dest_on_time:
                    staff_title_10d = f"Destination Reminder: {pkg_name} (10 Days)"
                    staff_msg_10d = (
                        f"Destination Reminder (10 Days Away): Customer '{c_name}' is scheduled to depart on {t_date} "
                        f"for '{pkg_name}'. Please verify itinerary details, local operator contacts, and prepare customer reminder handover. Ref: {b_ref}."
                    )
                else:
                    staff_title_10d = f"Destination Reminder [Late Catch-up]: {pkg_name} ({days_away} Days)"
                    staff_msg_10d = (
                        f"Late Catch-up Destination Reminder ({days_away} Days Away): Scheduled 10-day reminder missed. "
                        f"Customer '{c_name}' departs on {t_date} for '{pkg_name}' ({days_away} days remaining). "
                        f"Please expedite itinerary verification and contact customer. Ref: {b_ref}."
                    )

                res_10d = NotificationService.create_notification(
                    title=staff_title_10d,
                    message=staff_msg_10d,
                    category="Travel Reminder",
                    priority="Medium",
                    target_role="Staff",
                    user_id=staff_id,
                    branch_id=branch_id,
                    franchise_id=franchise_id,
                    action_route="/bookings",
                    related_record_type="BOOKING",
                    related_record_id=b_id,
                    idempotency_key=key_10d
                )
                if res_10d.get("is_duplicate"):
                    results["duplicates_suppressed"] += 1
                else:
                    results["destination_10d_reminders"] += 1
                    if is_dest_on_time:
                        results["destination_on_time_reminders"] += 1
                    else:
                        results["destination_catchup_reminders"] += 1
                    results["staff_destination_reminders"] += 1
                    results["dispatched_details"].append({
                        "type": "destination_10d" if is_dest_on_time else "destination_catchup",
                        "booking": b_ref,
                        "days_away": days_away
                    })

                # 3. Super Admin Executive Tour Alert
                admin_key_10d = f"reminder_admin_upcoming_{b_id}_{t_date}_10d"
                if is_dest_on_time:
                    admin_title_10d = f"Executive Tour Alert: {b_ref} (10 Days)"
                    admin_msg_10d = (
                        f"Upcoming Tour Departure (10 Days): Booking {b_ref} for '{pkg_name}' departs on {t_date} "
                        f"under {franchise_name} ({branch_name}). Status: Confirmed."
                    )
                else:
                    admin_title_10d = f"Executive Tour Alert [Late Catch-up]: {b_ref} ({days_away} Days)"
                    admin_msg_10d = (
                        f"Upcoming Tour Departure [Late Catch-up] ({days_away} Days): Booking {b_ref} for '{pkg_name}' "
                        f"departs on {t_date} under {franchise_name} ({branch_name}). Status: Confirmed."
                    )

                admin_res_10d = NotificationService.send_to_super_admin(
                    title=admin_title_10d,
                    message=admin_msg_10d,
                    category="Operations",
                    priority="Medium",
                    action_route="/bookings",
                    related_record_type="BOOKING",
                    related_record_id=b_id,
                    idempotency_key=admin_key_10d
                )
                if admin_res_10d.get("is_duplicate"):
                    results["duplicates_suppressed"] += 1
                else:
                    results["admin_upcoming_notifications"] += 1

            # -------------------------------------------------------------
            # B. PRE-DEPARTURE REMINDER: Scheduled at 3 Days (Grace: 2 & 1 Days)
            # -------------------------------------------------------------
            is_prep_on_time = (days_away == 3)
            is_prep_catch_up = (1 <= days_away <= 2)

            if is_prep_on_time or is_prep_catch_up:
                # 1. Customer-Facing Pre-Departure Notice (Awaiting internal delivery)
                cust_key_3d = f"reminder_customer_predeparture_{b_id}_{t_date}"
                if is_prep_on_time:
                    cust_title_3d = f"Pre-Departure Notice: {pkg_name} (3 Days Away)"
                    cust_msg_3d = (
                        f"[Customer Pre-Departure Notice - Awaiting Customer Delivery] Dear {c_name}, "
                        f"final preparation for '{pkg_name}'! Your departure is in 3 days on {t_date}. "
                        f"Please confirm your travel documents and vouchers. Ref: {b_ref}."
                    )
                else:
                    cust_title_3d = f"Pre-Departure Notice: {pkg_name} ({days_away} Day(s) Away)"
                    cust_msg_3d = (
                        f"[Customer Pre-Departure Notice - Awaiting Customer Delivery] Dear {c_name}, "
                        f"final preparation for '{pkg_name}'! Your departure is in {days_away} day(s) on {t_date}. "
                        f"Please confirm your travel documents and vouchers. Ref: {b_ref}."
                    )

                res_cust_3d = NotificationService.create_notification(
                    title=cust_title_3d,
                    message=cust_msg_3d,
                    category="Customer Travel Reminder",
                    priority="High",
                    target_role="Customer",
                    user_id=staff_id,
                    branch_id=branch_id,
                    franchise_id=franchise_id,
                    action_route="/bookings",
                    related_record_type="BOOKING",
                    related_record_id=b_id,
                    idempotency_key=cust_key_3d
                )
                if res_cust_3d.get("is_duplicate"):
                    results["duplicates_suppressed"] += 1
                else:
                    results["customer_predeparture_reminders"] += 1

                # 2. Staff Operational Alert
                key_3d = f"reminder_predeparture_3d_{b_id}_{t_date}"
                if is_prep_on_time:
                    staff_title_3d = f"Pre-Departure Alert: {b_ref} (3 Days)"
                    staff_msg_3d = (
                        f"Pre-Departure Alert (3 Days Away): Booking {b_ref} for '{pkg_name}' departs on {t_date}. "
                        f"Please confirm ground transport, accommodation vouchers, and finalize passenger manifest."
                    )
                else:
                    staff_title_3d = f"Pre-Departure Alert [Late Catch-up]: {b_ref} ({days_away} Days)"
                    staff_msg_3d = (
                        f"Late Catch-up Pre-Departure Alert ({days_away} Days Away): Scheduled 3-day reminder missed. "
                        f"Booking {b_ref} for '{pkg_name}' departs on {t_date} ({days_away} day(s) remaining). "
                        f"Immediate manifest finalization required."
                    )

                res_3d = NotificationService.create_notification(
                    title=staff_title_3d,
                    message=staff_msg_3d,
                    category="Travel Reminder",
                    priority="High",
                    target_role="Staff",
                    user_id=staff_id,
                    branch_id=branch_id,
                    franchise_id=franchise_id,
                    action_route="/bookings",
                    related_record_type="BOOKING",
                    related_record_id=b_id,
                    idempotency_key=key_3d
                )
                if res_3d.get("is_duplicate"):
                    results["duplicates_suppressed"] += 1
                else:
                    results["predeparture_3d_reminders"] += 1
                    if is_prep_on_time:
                        results["predeparture_on_time_reminders"] += 1
                    else:
                        results["predeparture_catchup_reminders"] += 1
                    results["staff_predeparture_reminders"] += 1
                    results["dispatched_details"].append({
                        "type": "predeparture_3d" if is_prep_on_time else "predeparture_catchup",
                        "booking": b_ref,
                        "days_away": days_away
                    })

                # 3. Super Admin Executive Tour Alert
                admin_key_3d = f"reminder_admin_upcoming_{b_id}_{t_date}_3d"
                if is_prep_on_time:
                    admin_title_3d = f"Executive Tour Alert: {b_ref} (3 Days)"
                    admin_msg_3d = (
                        f"Upcoming Tour Departure (3 Days): Booking {b_ref} for '{pkg_name}' departs on {t_date} "
                        f"under {franchise_name} ({branch_name}). Status: Confirmed."
                    )
                else:
                    admin_title_3d = f"Executive Tour Alert [Late Catch-up]: {b_ref} ({days_away} Days)"
                    admin_msg_3d = (
                        f"Upcoming Tour Departure [Late Catch-up] ({days_away} Days): Booking {b_ref} for '{pkg_name}' "
                        f"departs on {t_date} under {franchise_name} ({branch_name}). Status: Confirmed."
                    )

                admin_res_3d = NotificationService.send_to_super_admin(
                    title=admin_title_3d,
                    message=admin_msg_3d,
                    category="Operations",
                    priority="High",
                    action_route="/bookings",
                    related_record_type="BOOKING",
                    related_record_id=b_id,
                    idempotency_key=admin_key_3d
                )
                if admin_res_3d.get("is_duplicate"):
                    results["duplicates_suppressed"] += 1
                else:
                    results["admin_upcoming_notifications"] += 1

        return results

# ==============================================================================
# BACKGROUND SCHEDULER IMPLEMENTATION
# ==============================================================================

_reminder_task: Optional[asyncio.Task] = None
_shutdown_event: Optional[asyncio.Event] = None

async def _reminder_loop(interval_seconds: int = 3600):
    """Periodic reminder evaluation loop running in the background."""
    logger.info("TravelSphere Travel Reminder background scheduler started.")
    while _shutdown_event and not _shutdown_event.is_set():
        try:
            res = TravelReminderService.evaluate_reminders()
            logger.info(
                f"Travel Reminder evaluation run complete: "
                f"{res['customer_destination_reminders']} cust-10d, {res['customer_predeparture_reminders']} cust-3d, "
                f"{res['destination_10d_reminders']} staff-10d, {res['predeparture_3d_reminders']} staff-3d, "
                f"{res['duplicates_suppressed']} duplicates suppressed."
            )
        except Exception as e:
            logger.error(f"Error during periodic travel reminder evaluation: {e}")

        try:
            await asyncio.wait_for(_shutdown_event.wait(), timeout=interval_seconds)
        except asyncio.TimeoutError:
            pass
    logger.info("TravelSphere Travel Reminder background scheduler stopped.")

def start_travel_reminder_scheduler(interval_seconds: int = 3600) -> Optional[asyncio.Task]:
    """Starts the travel reminder background task within FastAPI lifespan with single-instance protection."""
    global _reminder_task, _shutdown_event
    if _reminder_task is not None and not _reminder_task.done():
        logger.info("TravelSphere Travel Reminder background scheduler is already running; skipping duplicate start.")
        return _reminder_task
    _shutdown_event = asyncio.Event()
    _reminder_task = asyncio.create_task(_reminder_loop(interval_seconds))
    return _reminder_task

async def stop_travel_reminder_scheduler():
    """Safely terminates the travel reminder background task upon server shutdown."""
    global _reminder_task, _shutdown_event
    if _shutdown_event:
        _shutdown_event.set()
    if _reminder_task:
        _reminder_task.cancel()
        try:
            await _reminder_task
        except asyncio.CancelledError:
            pass
        _reminder_task = None
