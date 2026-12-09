from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Request, status, Header, Query
from database.db_connection import get_connection
from backend.security import authenticate
from backend.schemas import (
    ChatRequest, ChatResponse, BookingCreate, BookingUpdate,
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
    records, scope = query_scoped_bookings(user, requested_branch_id, requested_franchise_id)
    return {
        "bookings": records,
        "count": len(records),
        "data_scope": scope,
        "authorized_role": user.get("role")
    }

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
    cursor = conn.cursor()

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

    # 4. Generate unique booking reference
    cursor.execute("SELECT MAX(booking_id) as max_id FROM bookings")
    max_id_row = cursor.fetchone()
    next_num = 901 + (max_id_row["max_id"] if max_id_row and max_id_row["max_id"] else 0)
    booking_ref = f"TS-BK-2026-{next_num}"

    # 5. Insert Booking
    booking_status = payload.status or "Confirmed"
    cursor.execute("""
        INSERT INTO bookings (
            booking_reference, customer_id, customer_name, package_name,
            branch_id, franchise_id, assigned_staff_id, travel_date,
            pax, amount, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
        payload.amount,
        booking_status
    ))
    new_booking_id = cursor.lastrowid
    conn.commit()

    # 6. Event Notification: Confirmation Thank-You Notification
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

    # Fetch created record
    cursor.execute("SELECT * FROM bookings WHERE booking_id = ?", (new_booking_id,))
    created_booking = dict(cursor.fetchone())
    conn.close()

    return created_booking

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

    # Determine update values
    new_customer_name = payload.customerName if payload.customerName is not None else booking["customer_name"]
    new_package = payload.packageName if payload.packageName is not None else booking["package_name"]
    new_travel_date = payload.travelDate if payload.travelDate is not None else booking["travel_date"]
    new_pax = payload.pax if payload.pax is not None else booking["pax"]
    new_amount = payload.amount if payload.amount is not None else booking["amount"]
    new_branch_id = payload.branchId if payload.branchId is not None else booking["branch_id"]
    new_franchise_id = payload.franchiseId if payload.franchiseId is not None else booking["franchise_id"]
    new_staff_id = payload.assignedStaffId if payload.assignedStaffId is not None else booking["assigned_staff_id"]
    new_status = payload.status if payload.status is not None else prev_status

    cursor.execute("""
        UPDATE bookings
        SET customer_name = ?, package_name = ?, travel_date = ?, pax = ?,
            amount = ?, branch_id = ?, franchise_id = ?, assigned_staff_id = ?,
            status = ?
        WHERE booking_id = ?
    """, (
        new_customer_name, new_package, new_travel_date, new_pax,
        new_amount, new_branch_id, new_franchise_id, new_staff_id,
        new_status, booking_id
    ))
    conn.commit()

    # Event Notifications
    status_changed = (new_status.strip().title() != prev_status.strip().title())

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
    role = user.get("role")
    user_id = user.get("userId")
    branch_id = user.get("branchId")
    franchise_id = user.get("franchiseId")
    query = req.message.lower().strip()

    conn = get_connection()
    cursor = conn.cursor()

    if role == "Super Admin":
        # Global Network queries
        cursor.execute("SELECT COUNT(*) as branches, SUM(revenue) as rev, SUM(bookings) as bks FROM performance_records")
        perf = cursor.fetchone()
        cursor.execute("SELECT COUNT(*) as cnt FROM registration_requests WHERE status = 'PENDING'")
        pending_regs = cursor.fetchone()["cnt"]
        conn.close()

        reply = (
            f"**[TravelSphere Ops AI - Global Network Scope]**\n\n"
            f"Hello Administrator. Network operations summary across all franchises:\n"
            f"• **Active Branches**: 5 regional hubs (Mumbai, Pune, Hyderabad, Nagpur, Bengaluru)\n"
            f"• **Network Revenue**: ₹{perf['rev']:,.2f} with {perf['bks']} total bookings logged\n"
            f"• **Registration Authorizations**: {pending_regs} pending franchise partner application(s) awaiting review in Franchise Intelligence\n"
            f"• **Top Performing Outlet**: Bengaluru (112.5% target achievement)\n\n"
            f"I have full visibility into all franchise territories, audit compliance records, and consolidated booking streams."
        )
        return ChatResponse(
            reply=reply,
            data_scope="Global Network (Super Admin)",
            authorized_role=role,
            records_accessed=5,
            is_demo=True
        )

    elif role == "Franchise Owner":
        # Franchise-level queries (own branches: Mumbai & Pune)
        cursor.execute("""
            SELECT b.branch_name, pr.revenue, pr.target, pr.bookings, pr.cancellations
            FROM performance_records pr
            JOIN branches b ON pr.branch_id = b.branch_id
            WHERE b.franchise_id = ?
            ORDER BY pr.record_date DESC LIMIT 5
        """, (franchise_id or 1,))
        records = cursor.fetchall()
        conn.close()

        reply = (
            f"**[TravelSphere Ops AI - Franchise Territory Scope]**\n\n"
            f"Welcome Principal Vennela Eddum. Territory report for **West Coast Tourism Holdings**:\n"
            f"• **Governed Branches**: Mumbai Hub (Branch #1) and Pune Gateway (Branch #2)\n"
            f"• **Franchise Performance**: Mumbai is operating at 104.2% of target revenue; Pune is at 91.8%.\n"
            f"• **Workforce Tasks**: 3 pending operational tasks across your branch personnel.\n"
            f"• **Territorial Compliance**: Franchise license active through 2028.\n\n"
            f"*(Notice: Other franchise holdings such as Deccan Travel Enterprises are restricted from this view under strict franchise isolation policy.)*"
        )
        return ChatResponse(
            reply=reply,
            data_scope="Franchise Level (West Coast Holdings)",
            authorized_role=role,
            records_accessed=len(records),
            is_demo=True
        )

    elif role == "Branch Manager":
        # Branch-level queries (Mumbai only)
        cursor.execute("""
            SELECT COUNT(*) as bks, SUM(amount) as rev 
            FROM bookings 
            WHERE branch_id = ?
        """, (branch_id or 1,))
        bks_stat = cursor.fetchone()

        cursor.execute("SELECT COUNT(*) as tcnt FROM tasks WHERE branch_id = ?", (branch_id or 1,))
        tcnt = cursor.fetchone()["tcnt"]
        conn.close()

        reply = (
            f"**[TravelSphere Ops AI - Branch Operations Scope]**\n\n"
            f"Hello Manager Utkarsh. Operational snapshot for **Mumbai Branch**:\n"
            f"• **Assigned Bookings**: {bks_stat['bks']} active branch bookings totaling ₹{bks_stat['rev']:,.2f}\n"
            f"• **Branch Tasks**: {tcnt} active team tasks scheduled for execution\n"
            f"• **Tour Fleet Status**: Coastal bus service reconfirmed for Goa Explorer\n"
            f"• **Next Milestone**: Conduct weekly ground safety briefing with tour consultants\n\n"
            f"*(Notice: Strategic franchise finances and other branch cities are restricted from your operations view.)*"
        )
        return ChatResponse(
            reply=reply,
            data_scope="Branch Operations (Mumbai)",
            authorized_role=role,
            records_accessed=bks_stat['bks'],
            is_demo=True
        )

    elif role == "Staff":
        # Staff-level queries (personal assignments only)
        cursor.execute("SELECT COUNT(*) as cnt FROM tasks WHERE assigned_to = ?", (user_id or 4,))
        tcount = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) as cnt FROM bookings WHERE assigned_staff_id = ?", (user_id or 4,))
        bcount = cursor.fetchone()["cnt"]
        conn.close()

        reply = (
            f"**[TravelSphere Ops AI - Personal Staff Scope]**\n\n"
            f"Hello Sneha. Here is your personalized daily work briefing:\n"
            f"• **Your Assigned Tasks**: {tcount} pending tasks (Next: *Verify Visa Documents for Swiss Alps Tour* by Nov 22)\n"
            f"• **Your Bookings**: {bcount} passenger itineraries in your portfolio\n"
            f"• **Client Follow-ups**: Follow up with Kerala Backwaters warm leads from weekend campaign\n"
            f"• **Today's Shift**: 09:30 AM - 06:30 PM (Attendance status: Logged In)\n\n"
            f"*(Notice: In accordance with our personal privacy policy, other employees' records and branch revenue metrics are hidden.)*"
        )
        return ChatResponse(
            reply=reply,
            data_scope="Personal (Staff Level)",
            authorized_role=role,
            records_accessed=tcount + bcount,
            is_demo=True
        )

    conn.close()
    return ChatResponse(
        reply="Hello! I am your TravelSphere Ops Intelligent Assistant. How can I assist you with your operations today?",
        data_scope="Standard Scope",
        authorized_role=role or "Guest",
        is_demo=True
    )
