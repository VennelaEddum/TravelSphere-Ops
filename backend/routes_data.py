import logging
import re
import uuid
from datetime import date, datetime, timezone
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Request, status, Header, Query
from pydantic import BaseModel, Field
from database.db_connection import get_connection
from backend.security import authenticate
from backend.schemas import (
    ChatRequest, ChatResponse, BookingCreate, BookingUpdate, RefundRequest,
    TaskCreate, TaskUpdate
)
from backend.routes_workforce import (
    TaskCreateRequest as WorkforceTaskCreateRequest,
    TaskUpdateRequest as WorkforceTaskUpdateRequest,
    create_task as create_workforce_task,
    list_tasks as list_workforce_tasks,
    update_task as update_workforce_task,
)
from backend.services.notification_service import NotificationService
from backend.services.itinerary_service import create_booking_itinerary_snapshot

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Data & Operations Intelligence"])
legacy_task_router = APIRouter(tags=["Legacy task compatibility"])

def get_auth_user(authorization: Optional[str] = Header(None)):
    """
    Authenticate and extract the user's current claims from the Authorization header.

    Delegates to the central Module 1 verifier (backend/security.py): signed JWT only,
    revocation and account-status checks, and role/franchise/branch reloaded from the
    database. Unsigned "demo_jwt_token_*" strings are no longer accepted.
    """
    return authenticate(authorization)

@legacy_task_router.get("/workforce/tasks")
def get_tasks(
    requested_branch_id: Optional[int] = Query(None),
    requested_franchise_id: Optional[int] = Query(None),
    authorization: Optional[str] = Header(None)
):
    user = get_auth_user(authorization)
    return list_workforce_tasks(
        status=None,
        user=user,
        requested_branch_id=requested_branch_id,
        requested_franchise_id=requested_franchise_id,
    )

@legacy_task_router.post("/workforce/tasks", status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    request: Request,
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    if user.get("role") not in {"Super Admin", "Franchise Owner", "Branch Manager"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: only management roles can create tasks."
        )
    workforce_payload = WorkforceTaskCreateRequest(
        title=payload.title,
        description=payload.description or "",
        assignedTo=payload.assignedTo,
        branchId=payload.branchId,
        franchiseId=payload.franchiseId,
        dueDate=payload.dueDate,
        priority=payload.priority or "Medium",
        status=payload.status or "Pending",
    )
    result = create_workforce_task(workforce_payload, request, user)
    return result["task"]


@legacy_task_router.put("/workforce/tasks/{task_id}")
def update_task(
    task_id: int,
    payload: TaskUpdate,
    request: Request,
    authorization: Optional[str] = Header(None),
):
    user = get_auth_user(authorization)
    workforce_payload = WorkforceTaskUpdateRequest(
        title=payload.title,
        description=payload.description,
        assignedTo=payload.assignedTo,
        dueDate=payload.dueDate,
        priority=payload.priority,
        status=payload.status,
    )
    result = update_workforce_task(task_id, workforce_payload, request, user)
    return result["task"]

# Helper function to query bookings with strict scoping
def query_scoped_tasks(
    user_claims: dict,
    req_branch_id: Optional[int] = None,
    req_franchise_id: Optional[int] = None,
):
    result = list_workforce_tasks(
        scope=None,
        status=None,
        requested_branch_id=req_branch_id,
        requested_franchise_id=req_franchise_id,
        user=user_claims,
    )
    return result["tasks"], result["data_scope"]


def query_scoped_bookings(user_claims: dict, req_branch_id: Optional[int] = None, req_franchise_id: Optional[int] = None):
    role = user_claims.get("role")
    user_id = user_claims.get("userId")
    user_branch_id = user_claims.get("branchId")
    user_franchise_id = user_claims.get("franchiseId")

    conn = get_connection()
    cursor = conn.cursor()

    base_query = """
        SELECT bk.booking_id, bk.booking_reference, bk.customer_id, bk.customer_name, bk.package_name,
               bk.branch_id, bk.franchise_id, bk.assigned_staff_id, bk.travel_date,
               bk.pax, bk.amount, bk.status, bk.package_id, bk.payment_status, bk.special_requests,
               bk.created_at, bk.updated_at,
               b.branch_name, f.franchise_name,
               c.full_name as customer_full_name, c.email as customer_email, c.phone as customer_phone,
               u.full_name as assigned_staff_name,
               rc.refund_amount, rc.refund_status, rc.refund_reference, rc.refunded_at
        FROM bookings bk
        LEFT JOIN branches b ON bk.branch_id = b.branch_id
        LEFT JOIN franchises f ON bk.franchise_id = f.franchise_id
        LEFT JOIN customers c ON bk.customer_id = c.customer_id
        LEFT JOIN users u ON bk.assigned_staff_id = u.id
        LEFT JOIN booking_cancellations rc ON rc.cancellation_id = (
            SELECT cancellation_id FROM booking_cancellations
            WHERE booking_id = bk.booking_id AND refund_status IS NOT NULL
            ORDER BY cancellation_id DESC LIMIT 1
        )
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


def _booking_counts_toward_spend(booking_status: Optional[str], payment_status: Optional[str]) -> bool:
    """A booking contributes to customer lifetime spend once it is confirmed/paid."""
    status = str(booking_status or "").strip().title()
    payment = str(payment_status or "").strip().title()
    return status in ("Confirmed", "Completed") or payment == "Paid"


def _sync_customer_spend(cursor, customer_id, booking_id: int, booking_status: Optional[str],
                         payment_status: Optional[str], amount: float):
    """Idempotently keep ``customers.total_spend`` in sync for a single booking.

    The amount currently attributed to the booking is persisted on
    ``bookings.spend_counted`` and only the net delta is applied. Because the
    stored value is compared against the desired value, repeated status flips
    (Confirmed -> Pending -> Confirmed) or amount edits can never double-count,
    and any pre-existing customer totals are preserved.
    """
    if not customer_id:
        return
    cursor.execute("SELECT COALESCE(spend_counted, 0) AS counted FROM bookings WHERE booking_id = ?", (booking_id,))
    row = cursor.fetchone()
    previously_counted = float(row["counted"]) if row and row["counted"] is not None else 0.0
    currently_counted = round(float(amount), 2) if _booking_counts_toward_spend(booking_status, payment_status) else 0.0
    delta = round(currently_counted - previously_counted, 2)
    if delta == 0:
        return
    cursor.execute("""
        UPDATE customers
        SET total_spend = MAX(0.0, COALESCE(total_spend, 0) + ?)
        WHERE customer_id = ?
    """, (delta, customer_id))
    cursor.execute("UPDATE bookings SET spend_counted = ? WHERE booking_id = ?", (currently_counted, booking_id))

@router.get("/bookings")
def get_bookings(
    requested_branch_id: Optional[int] = Query(None),
    requested_franchise_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    payment_status: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None)
):
    user = get_auth_user(authorization)
    records, scope = query_scoped_bookings(user, requested_branch_id, requested_franchise_id)
    if search:
        needle = search.lower()
        records = [
            r for r in records
            if needle in str(r.get("booking_reference", "")).lower()
            or needle in str(r.get("customer_name", "")).lower()
            or needle in str(r.get("package_name", "")).lower()
        ]
    if status_filter and status_filter != "All":
        records = [r for r in records if str(r.get("status", "")).lower() == status_filter.lower()]
    if payment_status and payment_status != "All":
        records = [r for r in records if str(r.get("payment_status", "Pending")).lower() == payment_status.lower()]
    return {
        "bookings": records,
        "count": len(records),
        "data_scope": scope,
        "authorized_role": user.get("role")
    }

@router.get("/bookings/{booking_identifier}")
def get_booking_detail(booking_identifier: str, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    records, _ = query_scoped_bookings(user)
    booking = next(
        (
            record for record in records
            if str(record.get("booking_id")) == booking_identifier
            or str(record.get("booking_reference")) == booking_identifier
        ),
        None
    )
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
    return booking

@router.post("/bookings", status_code=status.HTTP_201_CREATED)
def create_booking(payload: BookingCreate, authorization: Optional[str] = Header(None)):
    """
    Creates a new booking with tenant-boundary enforcement and automatic event notifications:
    - Customer and branch tenant validation
    - RBAC isolation (Super Admin, Franchise Owner, Branch Manager, Staff)
    - Automated in-app thank-you notification dispatch upon confirmation with idempotency key
    """
    user = get_auth_user(authorization)
    role = user.get("role")
    user_id = user.get("userId")
    user_branch_id = user.get("branchId")
    user_franchise_id = user.get("franchiseId")

    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE")
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")

    # 1. Validate Customer
    cursor.execute("SELECT * FROM customers WHERE customer_id = ?", (payload.customerId,))
    customer = cursor.fetchone()
    if not customer:
        conn.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

    cust_dict = dict(customer)
    cust_name = payload.customerName or cust_dict.get("full_name") or "Valued Customer"

    # 2. Determine and validate branch & franchise
    branch_id = payload.branchId or cust_dict.get("branch_id") or user_branch_id or 1
    cursor.execute("SELECT branch_id, franchise_id, branch_name FROM branches WHERE branch_id = ?", (branch_id,))
    branch_row = cursor.fetchone()
    if not branch_row:
        conn.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Branch #{branch_id} does not exist.")

    franchise_id = branch_row["franchise_id"]

    # 3. Role-Based Access Enforcement
    if role == "Super Admin":
        pass
    elif role == "Franchise Owner":
        if franchise_id != user_franchise_id or (payload.franchiseId and payload.franchiseId != user_franchise_id):
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Cannot create bookings outside your franchise (Franchise #{user_franchise_id})."
            )
    elif role == "Branch Manager":
        if branch_id != user_branch_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Cannot create bookings for other branches (Assigned: Branch #{user_branch_id})."
            )
    elif role == "Staff":
        if branch_id != user_branch_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Staff restricted to assigned Branch #{user_branch_id}."
            )
        if payload.assignedStaffId and payload.assignedStaffId != user_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Staff can only assign bookings to themselves."
            )
    else:
        conn.close()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

    assigned_staff = payload.assignedStaffId or (user_id if role == "Staff" else cust_dict.get("assigned_staff_id") or 4)

    # 4. Resolve and validate the real tour package
    package = None
    if payload.packageId:
        cursor.execute("SELECT * FROM tour_packages WHERE package_id=?", (payload.packageId,))
        package = cursor.fetchone()
    if not package:
        cursor.execute("""
            SELECT * FROM tour_packages
            WHERE LOWER(name)=LOWER(?) OR LOWER(package_id)=LOWER(?)
            LIMIT 1
        """, (payload.packageName.strip(), payload.packageName.strip()))
        package = cursor.fetchone()
    if not package:
        legacy_aliases = {
            "goa": "Goa",
            "kerala": "Kerala",
            "himachal": "Himachal",
            "kashmir": "Kashmir",
            "rajasthan": "Rajasthan",
            "andaman": "Andaman",
            "golden triangle": "Rajasthan",
        }
        alias_destination = next((value for key, value in legacy_aliases.items() if key in payload.packageName.lower()), None)
        if alias_destination:
            cursor.execute(
                "SELECT * FROM tour_packages WHERE LOWER(COALESCE(destination, destinations)) LIKE ? OR LOWER(name) LIKE ? LIMIT 1",
                (f"%{alias_destination.lower()}%", f"%{alias_destination.lower()}%")
            )
            package = cursor.fetchone()
    if not package:
        conn.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected tour package not found.")
    package = dict(package)
    package_status = (package.get("status") or ("Active" if package.get("is_active") else "Seasonal")).title()
    if package_status != "Active":
        conn.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This package is inactive and cannot accept new bookings.")
    minimum_group_size = int(package.get("minimum_group_size") or 1)
    maximum_group_size = int(package.get("maximum_group_size") or 100)
    if not minimum_group_size <= payload.pax <= maximum_group_size:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Passenger count must be between {minimum_group_size} and {maximum_group_size} for this package.",
        )

    try:
        travel_date = datetime.strptime(payload.travelDate, "%Y-%m-%d").date()
    except ValueError:
        conn.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Travel date must be a valid YYYY-MM-DD date.")
    if travel_date < datetime.now().date():
        conn.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Travel date cannot be in the past.")

    cursor.execute(
        "SELECT COALESCE(SUM(pax), 0) AS booked FROM bookings WHERE package_id=? AND LOWER(status)<> 'cancelled'",
        (package["package_id"],)
    )
    existing_booked = cursor.fetchone()["booked"]
    total_slots = int(package.get("total_slots") or 0)
    available_slots = max(total_slots - int(existing_booked), 0)
    if payload.pax > available_slots:
        conn.close()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Not enough package slots. Only {available_slots} slots available.")

    trusted_amount = round(float(package["base_price"]) * payload.pax, 2)
    allowed_payments = ("Pending", "Paid", "Partially Paid")
    payment_status = (payload.paymentStatus or "Pending").strip().title()
    if payment_status == "Partially Paid":
        payment_status = "Partially Paid"
    if payment_status not in allowed_payments:
        conn.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Payment status must be Pending, Paid, or Partially Paid. Refunds must be processed through the refund endpoint.")

    # 5. Generate unique booking reference
    cursor.execute("SELECT MAX(booking_id) as max_id FROM bookings")
    max_id_row = cursor.fetchone()
    next_num = 901 + (max_id_row["max_id"] if max_id_row and max_id_row["max_id"] else 0)
    booking_ref = f"TS-BK-2026-{next_num}"
    while True:
        cursor.execute("SELECT 1 FROM bookings WHERE booking_reference = ?", (booking_ref,))
        if not cursor.fetchone():
            break
        next_num += 1
        booking_ref = f"TS-BK-2026-{next_num}"

    # 6. Insert Booking
    booking_status = payload.status or "Pending"
    if booking_status not in ("Confirmed", "Pending", "Completed", "Cancelled"):
        conn.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid booking status.")
    cursor.execute("""
        INSERT INTO bookings (
            booking_reference, customer_id, customer_name, package_name,
            branch_id, franchise_id, assigned_staff_id, travel_date,
            pax, amount, status, package_id, payment_status,
            special_requests, inventory_restored, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
    """, (
        booking_ref,
        payload.customerId,
        cust_name,
        payload.packageName.strip(),
        branch_id,
        franchise_id,
        assigned_staff,
        payload.travelDate,
        payload.pax,
        trusted_amount,
        booking_status,
        package["package_id"],
        payment_status,
        payload.specialRequests,
        datetime.now().isoformat()
    ))
    new_booking_id = cursor.lastrowid

    if booking_status.title() == "Confirmed":
        cursor.execute("""
            UPDATE customers
            SET bookings_count = COALESCE(bookings_count, 0) + 1,
                last_booking_date = ?
            WHERE customer_id = ?
        """, (payload.travelDate, payload.customerId))
    # Idempotent spend attribution (uses the server-trusted amount).
    _sync_customer_spend(cursor, payload.customerId, new_booking_id, booking_status, payment_status, trusted_amount)

    create_booking_itinerary_snapshot(cursor, new_booking_id, package["package_id"])
    cursor.execute(
        "SELECT COALESCE(SUM(pax), 0) AS booked FROM bookings WHERE package_id=? AND LOWER(status)<> 'cancelled'",
        (package["package_id"],)
    )
    new_booked = cursor.fetchone()["booked"]
    cursor.execute(
        "UPDATE tour_packages SET booked_slots=?, available_slots=?, updated_at=? WHERE package_id=?",
        (int(new_booked), max(total_slots - int(new_booked), 0), datetime.now().isoformat(), package["package_id"])
    )
    if booking_status == "Confirmed":
        create_booking_itinerary_snapshot(cursor, new_booking_id, package["package_id"])
    cursor.execute("""
        INSERT INTO booking_audit (booking_id, actor_id, actor_name, action, old_value, new_value)
        VALUES (?, ?, ?, 'Created', NULL, ?)
    """, (
        new_booking_id,
        user_id,
        user.get("name") or user.get("sub") or user.get("role"),
        booking_status,
    ))
    conn.commit()

    # 6. Event Notification: Confirmation Thank-You Notification & Super Admin Upcoming-Trip Alert
    if booking_status.title() == "Confirmed":
        thank_you_msg = (
            f"Thank you {cust_name} for choosing TravelSphere Ops! Your journey '{payload.packageName.strip()}' "
            f"on {payload.travelDate} ({payload.pax} pax) has been confirmed. Ref: {booking_ref}."
        )
        NotificationService.create_notification(
            title=f"Booking Confirmed: {booking_ref}",
            message=thank_you_msg,
            category="Booking",
            priority="High",
            target_role="Staff",
            user_id=assigned_staff,
            franchise_id=franchise_id,
            branch_id=branch_id,
            action_route="/bookings",
            related_record_type="BOOKING",
            related_record_id=new_booking_id,
            idempotency_key=f"booking_confirmed_{new_booking_id}"
        )
        # Recipient-aware operational notification for Branch Manager
        NotificationService.create_notification(
            title=f"Booking Confirmed: {booking_ref}",
            message=f"New confirmed booking for '{payload.packageName.strip()}' at Branch #{branch_id} ({cust_name}). Ref: {booking_ref}.",
            category="Booking",
            priority="Medium",
            target_role="Branch Manager",
            branch_id=branch_id,
            franchise_id=franchise_id,
            action_route="/bookings",
            related_record_type="BOOKING",
            related_record_id=new_booking_id,
            idempotency_key=f"booking_confirmed_{new_booking_id}_bm_{branch_id}"
        )
        # Super Admin upcoming-trip notification (strictly PII-free)
        NotificationService.send_to_super_admin(
            title=f"Upcoming Trip Confirmed: {booking_ref}",
            message=(
                f"Upcoming trip confirmed: Booking {booking_ref} for '{payload.packageName.strip()}' "
                f"departing on {payload.travelDate} ({payload.pax} pax) at {branch_row['branch_name']}."
            ),
            category="Operations",
            priority="Medium",
            action_route="/bookings",
            related_record_type="BOOKING",
            related_record_id=new_booking_id,
            idempotency_key=f"booking_upcoming_admin_{new_booking_id}"
        )
        try:
            from backend.services.travel_reminder_service import TravelReminderService
            TravelReminderService.evaluate_reminders()
        except Exception:
            pass

    # Fetch created record
    cursor.execute("SELECT * FROM bookings WHERE booking_id = ?", (new_booking_id,))
    created_booking = dict(cursor.fetchone())
    conn.close()

    return created_booking

@router.delete("/bookings/{booking_id}")
def delete_booking(booking_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    role = user.get("role")
    if role not in ("Super Admin", "Franchise Owner", "Branch Manager"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to delete bookings.")

    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE")
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM bookings WHERE booking_id=?", (booking_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
    booking = dict(existing)

    if role == "Franchise Owner" and booking.get("franchise_id") != user.get("franchiseId"):
        conn.close()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to bookings outside your franchise.")
    if role == "Branch Manager" and booking.get("branch_id") != user.get("branchId"):
        conn.close()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to bookings outside your assigned branch.")
    if str(booking.get("status", "")).title() != "Pending":
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending bookings can be deleted. Cancel confirmed bookings to preserve their reservation history.",
        )
    if str(booking.get("payment_status", "Pending")).title() not in ("Pending", ""):
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This booking has payment activity and cannot be deleted. Keep it for financial records.",
        )

    dependent_tables = (
        ("booking_payments", "payment"),
        ("booking_invoices", "invoice"),
        ("booking_cancellations", "cancellation"),
        ("booking_audit", "audit history"),
        ("booking_itinerary_snapshots", "itinerary snapshot"),
    )
    for table_name, description in dependent_tables:
        cursor.execute(f"SELECT COUNT(*) AS count FROM {table_name} WHERE booking_id=?", (booking_id,))
        if cursor.fetchone()["count"]:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"This booking has {description} records and cannot be deleted.",
            )

    package_id = booking.get("package_id")
    cursor.execute("DELETE FROM bookings WHERE booking_id=?", (booking_id,))
    if package_id:
        cursor.execute("SELECT total_slots FROM tour_packages WHERE package_id=?", (package_id,))
        package = cursor.fetchone()
        if package:
            cursor.execute(
                "SELECT COALESCE(SUM(pax),0) AS booked FROM bookings WHERE package_id=? AND LOWER(status)<>'cancelled'",
                (package_id,),
            )
            booked = int(cursor.fetchone()["booked"])
            total_slots = int(package["total_slots"] or 0)
            cursor.execute(
                "UPDATE tour_packages SET booked_slots=?, available_slots=?, updated_at=? WHERE package_id=?",
                (booked, max(total_slots - booked, 0), datetime.now().isoformat(), package_id),
            )
    conn.commit()
    conn.close()
    return {"success": True, "message": "Pending booking deleted."}


@router.put("/bookings/{booking_id}")
def update_booking(booking_id: int, payload: BookingUpdate, authorization: Optional[str] = Header(None)):
    """
    Updates an existing booking with strict tenant scoping and state transition alerts:
    - Verifies tenant scope across Super Admin, Franchise Owner, Branch Manager, Staff
    - Emits in-app status update notification only on actual state change
    - Emits thank-you notification if transitioned to 'Confirmed'
    """
    user = get_auth_user(authorization)
    role = user.get("role")
    user_id = user.get("userId")
    user_branch_id = user.get("branchId")
    user_franchise_id = user.get("franchiseId")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM bookings WHERE booking_id = ?", (booking_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")

    booking = dict(existing)
    prev_status = booking["status"]
    b_branch_id = booking["branch_id"]
    b_franchise_id = booking["franchise_id"]
    b_staff_id = booking["assigned_staff_id"]

    # Role Access Check
    if role == "Super Admin":
        pass
    elif role == "Franchise Owner":
        if b_franchise_id != user_franchise_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to bookings outside your franchise.")
        if payload.franchiseId and payload.franchiseId != user_franchise_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot transfer booking outside your franchise.")
    elif role == "Branch Manager":
        if b_branch_id != user_branch_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to bookings outside your assigned branch.")
        if payload.branchId and payload.branchId != user_branch_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot transfer booking to another branch.")
    elif role == "Staff":
        if b_staff_id != user_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied: Staff can only modify their assigned bookings.")
        if payload.assignedStaffId and payload.assignedStaffId != user_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff cannot reassign booking to another staff member.")
    else:
        conn.close()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

    # Determine update values and validate package/inventory/status
    new_customer_name = payload.customerName if payload.customerName is not None else booking["customer_name"]
    new_package = payload.packageName if payload.packageName is not None else booking["package_name"]
    new_travel_date = payload.travelDate if payload.travelDate is not None else booking["travel_date"]
    new_pax = payload.pax if payload.pax is not None else booking["pax"]
    new_amount = payload.amount if payload.amount is not None else booking["amount"]
    new_branch_id = payload.branchId if payload.branchId is not None else booking["branch_id"]
    new_franchise_id = payload.franchiseId if payload.franchiseId is not None else booking["franchise_id"]
    new_staff_id = payload.assignedStaffId if payload.assignedStaffId is not None else booking["assigned_staff_id"]
    new_status = payload.status if payload.status is not None else prev_status
    new_status = new_status.strip().title()

    allowed_transitions = {
        "Pending": {"Confirmed", "Cancelled", "Completed"},
        "Confirmed": {"Cancelled", "Completed"},
        "Completed": set(),
        "Cancelled": set(),
    }
    if new_status != prev_status and new_status not in allowed_transitions.get(prev_status, set()):
        conn.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid booking status transition from {prev_status} to {new_status}.")

    package_id = payload.packageId
    if not package_id:
        cursor.execute("SELECT package_id FROM tour_packages WHERE LOWER(name)=LOWER(?)", (new_package,))
        package_row = cursor.fetchone()
        package_id = package_row["package_id"] if package_row else booking.get("package_id")
    if not package_id:
        conn.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected tour package not found.")
    cursor.execute("SELECT * FROM tour_packages WHERE package_id=?", (package_id,))
    package_row = cursor.fetchone()
    if not package_row:
        conn.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected tour package not found.")
    package = dict(package_row)
    package_status = (package.get("status") or ("Active" if package.get("is_active") else "Seasonal")).title()
    if new_status != "Cancelled" and package_status != "Active":
        conn.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This package is inactive and cannot accept bookings.")
    minimum_group_size = int(package.get("minimum_group_size") or 1)
    maximum_group_size = int(package.get("maximum_group_size") or 100)
    if new_status != "Cancelled" and not minimum_group_size <= new_pax <= maximum_group_size:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Passenger count must be between {minimum_group_size} and {maximum_group_size} for this package.",
        )
    try:
        updated_travel_date = datetime.strptime(new_travel_date, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        conn.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Travel date must be a valid YYYY-MM-DD date.")
    if new_status != "Cancelled" and updated_travel_date < datetime.now().date():
        conn.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Travel date cannot be in the past.")

    if payload.pax is not None or payload.packageId is not None or payload.packageName is not None:
        cursor.execute(
            "SELECT COALESCE(SUM(pax), 0) AS booked FROM bookings WHERE package_id=? AND LOWER(status)<> 'cancelled' AND booking_id<>?",
            (package_id, booking_id)
        )
        other_booked = cursor.fetchone()["booked"]
        if new_status != "Cancelled" and int(other_booked) + new_pax > int(package.get("total_slots") or 0):
            conn.close()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Not enough package slots for this booking update.")

    trusted_amount = round(float(package["base_price"]) * new_pax, 2)
    new_amount = trusted_amount
    if payload.paymentStatus is not None:
        new_payment_status = payload.paymentStatus.strip().title()
        if new_payment_status == "Partially paid":
            new_payment_status = "Partially Paid"
        if new_payment_status not in ("Pending", "Paid", "Partially Paid"):
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payment status must be Pending, Paid, or Partially Paid. Refunds must be processed through the refund endpoint.",
            )
    else:
        new_payment_status = booking.get("payment_status") or "Pending"
        if str(new_payment_status).strip().title() == "Partially paid":
            new_payment_status = "Partially Paid"

    status_changed = new_status.strip().title() != prev_status.strip().title()

    cursor.execute("""
        UPDATE bookings
        SET customer_name = ?, package_name = ?, travel_date = ?, pax = ?,
            amount = ?, branch_id = ?, franchise_id = ?, assigned_staff_id = ?,
            status = ?, package_id = ?, payment_status = ?, updated_at = ?
            , special_requests = ?
        WHERE booking_id = ?
    """, (
        new_customer_name, new_package, new_travel_date, new_pax,
        new_amount, new_branch_id, new_franchise_id, new_staff_id,
        new_status, package_id, new_payment_status, datetime.now().isoformat(),
        payload.specialRequests if payload.specialRequests is not None else booking.get("special_requests"),
        booking_id
    ))
    if payload.paymentStatus is not None and new_payment_status != (booking.get("payment_status") or "Pending"):
        cursor.execute("""
            INSERT INTO booking_audit (
                booking_id, actor_id, actor_name, action, old_value, new_value
            ) VALUES (?, ?, ?, 'Payment Updated', ?, ?)
        """, (
            booking_id,
            user_id,
            user.get("name") or user.get("sub") or user.get("role"),
            booking.get("payment_status") or "Pending",
            new_payment_status,
        ))
    if status_changed:
        cursor.execute("""
            INSERT INTO booking_audit (
                booking_id, actor_id, actor_name, action, old_value, new_value, reason
            ) VALUES (?, ?, ?, 'Status Changed', ?, ?, ?)
        """, (
            booking_id,
            user_id,
            user.get("name") or user.get("sub") or user.get("role"),
            prev_status,
            new_status,
            payload.specialRequests if payload.specialRequests is not None else None,
        ))
    if new_status == "Cancelled" and prev_status != "Cancelled":
        cursor.execute("""
            INSERT INTO booking_cancellations (
                booking_id, requested_by, requested_by_name, reason, status
            )
            SELECT ?, ?, ?, 'Cancelled from booking management', 'Approved'
            WHERE NOT EXISTS (
                SELECT 1 FROM booking_cancellations WHERE booking_id=? AND status='Approved'
            )
        """, (
            booking_id,
            user_id,
            user.get("name") or user.get("sub") or user.get("role"),
            booking_id,
        ))
    inventory_restored = 1 if new_status == "Cancelled" else (booking.get("inventory_restored") or 0)
    cursor.execute("UPDATE bookings SET inventory_restored=? WHERE booking_id=?", (inventory_restored, booking_id))
    if new_status == "Confirmed":
        create_booking_itinerary_snapshot(cursor, booking_id, package_id)

    # Recompute inventory for old and new packages from active booking records.
    package_ids = {package_id}
    if booking.get("package_id"):
        package_ids.add(booking["package_id"])
    for pid in package_ids:
        cursor.execute("SELECT total_slots FROM tour_packages WHERE package_id=?", (pid,))
        prow = cursor.fetchone()
        if not prow:
            continue
        cursor.execute("SELECT COALESCE(SUM(pax),0) AS booked FROM bookings WHERE package_id=? AND LOWER(status)<> 'cancelled'", (pid,))
        booked_count = cursor.fetchone()["booked"]
        total_slots = int(prow["total_slots"] or 0)
        cursor.execute(
            "UPDATE tour_packages SET booked_slots=?, available_slots=?, updated_at=? WHERE package_id=?",
            (int(booked_count), max(total_slots-int(booked_count), 0), datetime.now().isoformat(), pid)
        )
    conn.commit()

    # Event Notifications & Customer Metrics Sync
    status_changed = (new_status.strip().title() != prev_status.strip().title())
    cust_id = booking.get("customer_id")

    if status_changed and cust_id:
        if new_status.strip().title() == "Confirmed":
            cursor.execute("""
                UPDATE customers
                SET bookings_count = COALESCE(bookings_count, 0) + 1,
                    last_booking_date = ?
                WHERE customer_id = ?
            """, (new_travel_date, cust_id))
        elif prev_status.strip().title() == "Confirmed" and new_status.strip().title() == "Cancelled":
            cursor.execute("""
                UPDATE customers
                SET bookings_count = MAX(0, COALESCE(bookings_count, 0) - 1)
                WHERE customer_id = ?
            """, (cust_id,))
    # Idempotent spend attribution: only the net delta is applied, so status
    # round-trips or amount edits never double-count.
    if cust_id:
        _sync_customer_spend(cursor, cust_id, booking_id, new_status, new_payment_status, new_amount)
    conn.commit()

    # Event Notifications
    # 1. Did status become Confirmed?
    if status_changed and new_status.strip().title() == "Confirmed":
        thank_you_msg = (
            f"Thank you {new_customer_name} for choosing TravelSphere Ops! Your journey '{new_package}' "
            f"on {new_travel_date} ({new_pax} pax) has been confirmed. Ref: {booking['booking_reference']}."
        )
        NotificationService.create_notification(
            title=f"Booking Confirmed: {booking['booking_reference']}",
            message=thank_you_msg,
            category="Booking",
            priority="High",
            target_role="Staff",
            user_id=new_staff_id,
            franchise_id=new_franchise_id,
            branch_id=new_branch_id,
            action_route="/bookings",
            related_record_type="BOOKING",
            related_record_id=booking_id,
            idempotency_key=f"booking_confirmed_{booking_id}"
        )
        # Recipient-aware operational notification for Branch Manager
        NotificationService.create_notification(
            title=f"Booking Confirmed: {booking['booking_reference']}",
            message=f"Booking {booking['booking_reference']} confirmed for '{new_package}' at Branch #{new_branch_id}.",
            category="Booking",
            priority="Medium",
            target_role="Branch Manager",
            branch_id=new_branch_id,
            franchise_id=new_franchise_id,
            action_route="/bookings",
            related_record_type="BOOKING",
            related_record_id=booking_id,
            idempotency_key=f"booking_confirmed_{booking_id}_bm_{new_branch_id}"
        )
        # Super Admin upcoming-trip notification (strictly PII-free)
        NotificationService.send_to_super_admin(
            title=f"Upcoming Trip Confirmed: {booking['booking_reference']}",
            message=(
                f"Upcoming trip confirmed: Booking {booking['booking_reference']} for '{new_package}' "
                f"departing on {new_travel_date} ({new_pax} pax) at Branch #{new_branch_id}."
            ),
            category="Operations",
            priority="Medium",
            action_route="/bookings",
            related_record_type="BOOKING",
            related_record_id=booking_id,
            idempotency_key=f"booking_upcoming_admin_{booking_id}"
        )
        try:
            from backend.services.travel_reminder_service import TravelReminderService
            TravelReminderService.evaluate_reminders()
        except Exception:
            pass

    # 2. Status change notification (only on actual change)
    if status_changed:
        status_msg = (
            f"Booking {booking['booking_reference']} for '{new_package}' at Branch #{new_branch_id} "
            f"changed from '{prev_status}' to '{new_status}'."
        )
        NotificationService.create_notification(
            title=f"Booking Status Updated: {booking['booking_reference']}",
            message=status_msg,
            category="Booking",
            priority="Medium",
            target_role="Branch Manager",
            user_id=new_staff_id,
            franchise_id=new_franchise_id,
            branch_id=new_branch_id,
            action_route="/bookings",
            related_record_type="BOOKING",
            related_record_id=booking_id,
            idempotency_key=f"booking_status_{booking_id}_{prev_status.lower()}_{new_status.lower()}"
        )
        if new_staff_id and new_staff_id != user_id:
            NotificationService.send_to_user(
                user_id=new_staff_id,
                title=f"Assigned Booking Status: {booking['booking_reference']}",
                message=status_msg,
                category="Booking",
                priority="Medium",
                action_route="/bookings",
                related_record_type="BOOKING",
                related_record_id=booking_id,
                idempotency_key=f"booking_status_{booking_id}_{prev_status.lower()}_{new_status.lower()}_staff_{new_staff_id}"
            )

    cursor.execute("SELECT * FROM bookings WHERE booking_id = ?", (booking_id,))
    updated_row = dict(cursor.fetchone())
    conn.close()

    return updated_row


@router.post("/bookings/{booking_id}/refund", status_code=status.HTTP_201_CREATED)
def refund_booking(booking_id: int, payload: RefundRequest, authorization: Optional[str] = Header(None)):
    """
    Records a refund in the internal ledger for a cancelled booking.

    This does not contact a payment gateway or move funds. The booking's payment
    status becomes 'Refunded' once the internal refund record is persisted.
    Repeat calls for the same booking are rejected to prevent duplicate records.
    """
    user = get_auth_user(authorization)
    role = user.get("role")
    if role not in ("Super Admin", "Franchise Owner", "Branch Manager"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: only management roles can process refunds.",
        )

    # Reuse the tenant-aware booking scope so cross-tenant refunds are impossible.
    records, _ = query_scoped_bookings(user)
    booking = next((r for r in records if int(r.get("booking_id") or 0) == int(booking_id)), None)
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")

    if str(booking.get("status") or "").strip().title() != "Cancelled":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only cancelled bookings can be refunded.")

    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE")
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")

    cursor.execute(
        "SELECT COUNT(*) AS c FROM booking_cancellations WHERE booking_id=? AND refund_status='Processed'",
        (booking_id,),
    )
    if cursor.fetchone()["c"]:
        conn.close()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A refund has already been processed for this booking.")

    paid_amount = round(float(booking.get("amount") or 0), 2)
    refund_amount = round(float(payload.amount), 2) if payload.amount is not None else paid_amount
    if refund_amount <= 0:
        conn.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Refund amount must be greater than zero.")
    if refund_amount > paid_amount:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Refund amount cannot exceed the booking amount ({paid_amount}).",
        )

    now = datetime.now(timezone.utc).isoformat()
    actor_name = user.get("name") or user.get("sub") or role
    reference = (payload.reference or "").strip() or f"REF-{booking.get('booking_reference') or booking_id}"

    cursor.execute(
        "SELECT cancellation_id FROM booking_cancellations WHERE booking_id=? ORDER BY cancellation_id DESC LIMIT 1",
        (booking_id,),
    )
    existing = cursor.fetchone()
    if existing:
        cursor.execute("""
            UPDATE booking_cancellations
            SET status='Approved', refund_amount=?, refund_status='Processed',
                refund_reference=?, refunded_at=?, reviewed_by=?, reviewed_at=?,
                reason=COALESCE(?, reason)
            WHERE cancellation_id=?
        """, (
            refund_amount, reference, now, user.get("userId"), now,
            payload.reason, existing["cancellation_id"],
        ))
    else:
        cursor.execute("""
            INSERT INTO booking_cancellations (
                booking_id, requested_by, requested_by_name, reason, status,
                refund_amount, refund_status, refund_reference, refunded_at, reviewed_by, reviewed_at
            ) VALUES (?, ?, ?, ?, 'Approved', ?, 'Processed', ?, ?, ?, ?)
        """, (
            booking_id, user.get("userId"), actor_name, payload.reason or "Refund processed",
            refund_amount, reference, now, user.get("userId"), now,
        ))

    cursor.execute("UPDATE bookings SET payment_status='Refunded', updated_at=? WHERE booking_id=?", (now, booking_id))
    _sync_customer_spend(
        cursor,
        booking.get("customer_id"),
        booking_id,
        booking.get("status"),
        "Refunded",
        float(booking.get("amount") or 0),
    )
    cursor.execute("""
        INSERT INTO booking_audit (booking_id, actor_id, actor_name, action, old_value, new_value, reason)
        VALUES (?, ?, ?, 'Refund Processed', ?, 'Refunded', ?)
    """, (booking_id, user.get("userId"), actor_name, booking.get("payment_status"), payload.reason))
    conn.commit()
    conn.close()

    return {
        "success": True,
        "booking_id": booking_id,
        "refund_amount": refund_amount,
        "refund_status": "Processed",
        "refund_reference": reference,
        "refunded_at": now,
        "payment_status": "Refunded",
        "message": "Refund recorded in the internal ledger; no payment gateway was contacted.",
    }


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
    from backend.services import nexus
    from backend.finance_agent import answer_finance_question

    role = user.get("role")
    query = req.message.lower().strip()
    if role == "Staff" and re.search(
        r"\b(revenue|finance|financial|profit|target|sales|expense|expenses|income|earnings|amount|branch performance)\b",
        query,
    ):
        nexus.log(user, "DENIED", "Staff financial question")
        return ChatResponse(
            reply="Finance data is not available for the Staff role.",
            data_scope=nexus.scope_label(user),
            authorized_role=role,
            records_accessed=0,
            is_demo=False,
            agent_source="RULE_BASED_FALLBACK",
            tools_used=["access-control"],
            mode="Policy Guard",
        )

    # Optional UI context: the branch selected in the app header plus any
    # explicit reporting period. The selection can only NARROW the caller's
    # permitted scope — _finance_scope still enforces RBAC server-side.
    context = req.context or {}
    context_branch = req.selectedBranch
    if context_branch is None:
        context_branch = req.branch_id
    if context_branch is None:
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
                if branch_name.isdigit():
                    row = conn.execute(
                        """SELECT branch_id, branch_name FROM branches
                           WHERE is_active = 1 AND branch_id = ?""",
                        (int(branch_name),),
                    ).fetchone()
                else:
                    row = conn.execute(
                        """SELECT branch_id, branch_name FROM branches
                           WHERE is_active = 1
                             AND (LOWER(branch_name) = LOWER(?) OR LOWER(city) = LOWER(?)
                                  OR LOWER(branch_name) = LOWER(?))""",
                        (branch_name, branch_name, branch_name + " Branch"),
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
                    data_scope=nexus.scope_label(user),
                    authorized_role=user.get("role"),
                    records_accessed=0,
                    is_demo=False,
                    agent_source="RULE_BASED_FALLBACK",
                    tools_used=["access-control"],
                    mode="Policy Guard",
                )
            selected_branch_id = row["branch_id"]

    if nexus.branch_access_denied(user, req.message, selected_branch_id):
        return ChatResponse(
            reply="That branch is outside your access.",
            data_scope=nexus.scope_label(user),
            authorized_role=user.get("role"),
            records_accessed=0,
            is_demo=False,
            agent_source="RULE_BASED_FALLBACK",
            tools_used=["access-control"],
            mode="Policy Guard",
        )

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
            data_scope=nexus.scope_label(user, selected_branch_id),
            authorized_role=user.get("role"),
            records_accessed=0,
            is_demo=False,
            agent_source="RULE_BASED_FALLBACK",
            tools_used=["access-control"],
            mode="Policy Guard",
        )
    if finance_answer is not None:
        finance_answer["tools_used"] = ["Finance Agent"]
        source = finance_answer.get("agent_source")
        if source == "AI_GENERATED":
            finance_answer["mode"] = "Gemini Live"
        elif source == "RULE_BASED_FALLBACK":
            finance_answer["mode"] = "Rule-Based Fallback"
        elif finance_answer.get("mode") not in ("Gemini Live", "Rule-Based Fallback"):
            finance_answer["mode"] = None
        return ChatResponse(**finance_answer)
    user_id = user.get("userId")
    branch_id = user.get("branchId")
    franchise_id = user.get("franchiseId")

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
                agent_source="RULE_BASED_FALLBACK",
                tools_used=["Booking Agent"],
                mode="Rule-Based Fallback",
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
                agent_source="RULE_BASED_FALLBACK",
                tools_used=["Booking Agent"],
                mode="Rule-Based Fallback",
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
            agent_source="RULE_BASED_FALLBACK",
            tools_used=["Booking Agent"],
            mode="Rule-Based Fallback",
        )

    # Keep general and operational questions on NEXUS instead of a global summary.
    if query:
        from backend.services import nexus

        try:
            if nexus.too_fast(user):
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many assistant questions. Please wait a minute."
                )

            reply, source, count, proposed_action = nexus.chat(
                user,
                req.message,
                branch_id=req.branch_id,
                selected_branch=selected_branch_id,
                include_metadata=True,
            )

            mode, separator, tool = source.partition(" | ")
            is_gemini = mode == "Gemini Live"
            is_policy_guard = mode == "Policy Guard"

            return ChatResponse(
                reply=reply,
                data_scope=nexus.scope_label(user, selected_branch_id),
                authorized_role=role,
                records_accessed=count,
                is_demo=False,
                agent_source="AI_GENERATED" if is_gemini else "RULE_BASED_FALLBACK",
                tools_used=[tool] if separator and tool else [],
                mode=(
                    "Gemini Live" if is_gemini
                    else "Policy Guard" if is_policy_guard
                    else "Rule-Based Fallback"
                ),
                proposed_action=proposed_action,
            )

        except nexus.Denied as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=str(exc)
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
