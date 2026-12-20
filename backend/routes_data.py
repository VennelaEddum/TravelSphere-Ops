from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Header, Query
from database.db_connection import get_connection
from backend.auth_utils import decode_access_token
from backend.schemas import (
    ChatRequest, ChatResponse, BookingCreate, BookingUpdate,
    TaskCreate, TaskUpdate
)
from backend.services.notification_service import NotificationService

router = APIRouter(tags=["Data & Operations Intelligence"])

def get_auth_user(authorization: Optional[str] = Header(None)):
    """Authenticate and extract user claims from Authorization header."""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required. Please sign in."
        )
    parts = authorization.split(" ")
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization token format."
        )
    token = parts[1]
    
    # Handle demo JWT tokens
    if token.startswith("demo_jwt_token_"):
        if "super_admin" in token:
            return {"userId": 1, "role": "Super Admin", "franchiseId": None, "branchId": None}
        elif "franchise_owner" in token:
            return {"userId": 2, "role": "Franchise Owner", "franchiseId": 1, "branchId": None}
        elif "branch_manager" in token or "franchise_manager" in token:
            return {"userId": 3, "role": "Branch Manager", "franchiseId": 1, "branchId": 1}
        elif "staff" in token:
            return {"userId": 4, "role": "Staff", "franchiseId": 1, "branchId": 1}

    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid token."
        )
    return payload

# Helper function to query tasks with strict scoping
def query_scoped_tasks(user_claims: dict, req_branch_id: Optional[int] = None, req_franchise_id: Optional[int] = None):
    role = user_claims.get("role")
    user_id = user_claims.get("userId")
    user_branch_id = user_claims.get("branchId")
    user_franchise_id = user_claims.get("franchiseId")

    conn = get_connection()
    cursor = conn.cursor()

    base_query = """
        SELECT t.task_id, t.title, t.description, t.assigned_to, t.assigned_by,
               t.branch_id, t.franchise_id, t.due_date, t.priority, t.status,
               u.full_name as assignee_name, u.role as assignee_role,
               b.branch_name, f.franchise_name
        FROM tasks t
        LEFT JOIN users u ON t.assigned_to = u.id
        LEFT JOIN branches b ON t.branch_id = b.branch_id
        LEFT JOIN franchises f ON t.franchise_id = f.franchise_id
    """

    # 1. Staff Level Isolation: strictly own tasks only
    if role == "Staff":
        cursor.execute(base_query + " WHERE t.assigned_to = ? ORDER BY t.due_date ASC", (user_id,))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, "Personal (Staff Level)"

    # 2. Branch Manager Level Isolation: strictly own branch only
    elif role == "Branch Manager":
        if req_branch_id and req_branch_id != user_branch_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Branch Managers are restricted to their assigned branch (Branch #{user_branch_id})."
            )
        cursor.execute(base_query + " WHERE t.branch_id = ? ORDER BY t.due_date ASC", (user_branch_id,))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, f"Branch Level (Branch #{user_branch_id})"

    # 3. Franchise Owner Level Isolation: strictly own franchise only
    elif role == "Franchise Owner":
        if req_franchise_id and req_franchise_id != user_franchise_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Franchise Owners cannot access tasks outside their franchise (Franchise #{user_franchise_id})."
            )
        cursor.execute(base_query + " WHERE t.franchise_id = ? ORDER BY t.due_date ASC", (user_franchise_id,))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, f"Franchise Level (Franchise #{user_franchise_id})"

    # 4. Super Admin Level: Network-wide
    elif role == "Super Admin":
        query = base_query
        params = []
        if req_branch_id:
            query += " WHERE t.branch_id = ?"
            params.append(req_branch_id)
        elif req_franchise_id:
            query += " WHERE t.franchise_id = ?"
            params.append(req_franchise_id)
        query += " ORDER BY t.due_date ASC"
        cursor.execute(query, tuple(params))
        records = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return records, "Global Network (Super Admin)"

    conn.close()
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

@router.get("/workforce/tasks")
def get_tasks(
    requested_branch_id: Optional[int] = Query(None),
    requested_franchise_id: Optional[int] = Query(None),
    authorization: Optional[str] = Header(None)
):
    user = get_auth_user(authorization)
    records, scope = query_scoped_tasks(user, requested_branch_id, requested_franchise_id)
    return {
        "tasks": records,
        "count": len(records),
        "data_scope": scope,
        "authorized_role": user.get("role")
    }

@router.post("/workforce/tasks", status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, authorization: Optional[str] = Header(None)):
    """
    Creates a new operational task with strict role-based scoping and assignment notifications:
    - Super Admin: Can create and assign tasks across any franchise and branch.
    - Franchise Owner: Can create and assign tasks strictly within their franchise.
    - Branch Manager: Can create and assign tasks strictly within their branch.
    - Staff: Forbidden (403) from creating or delegating tasks to others.
    - Dispatches in-app notification to the assigned user via NotificationService.
    """
    user = get_auth_user(authorization)
    role = user.get("role")
    user_id = user.get("userId")
    user_branch_id = user.get("branchId")
    user_franchise_id = user.get("franchiseId")

    if role == "Staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access Denied: Staff members cannot create or delegate tasks."
        )

    conn = get_connection()
    cursor = conn.cursor()

    # Verify assignee user exists
    cursor.execute("SELECT id, full_name, role, branch_id, franchise_id FROM users WHERE id = ?", (payload.assignedTo,))
    assignee = cursor.fetchone()
    if not assignee:
        conn.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignee user not found.")

    assignee_dict = dict(assignee)
    task_branch_id = payload.branchId or assignee_dict.get("branch_id") or user_branch_id or 1
    task_franchise_id = payload.franchiseId or assignee_dict.get("franchise_id") or user_franchise_id or 1

    # Role tenant scoping check
    if role == "Franchise Owner":
        if task_franchise_id != user_franchise_id or assignee_dict.get("franchise_id") != user_franchise_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Cannot assign tasks outside your franchise (Franchise #{user_franchise_id})."
            )
    elif role == "Branch Manager":
        if task_branch_id != user_branch_id or assignee_dict.get("branch_id") != user_branch_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Cannot assign tasks outside your branch (Branch #{user_branch_id})."
            )

    now_iso = datetime.now().isoformat()
    cursor.execute("""
        INSERT INTO tasks (
            title, description, assigned_to, assigned_by,
            branch_id, franchise_id, due_date, priority, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        payload.title.strip(),
        payload.description.strip() if payload.description else "",
        payload.assignedTo,
        user_id,
        task_branch_id,
        task_franchise_id,
        payload.dueDate,
        payload.priority or "Medium",
        payload.status or "Pending",
        now_iso
    ))
    new_task_id = cursor.lastrowid
    conn.commit()

    # Dispatch assignment notification to assigned user
    NotificationService.send_to_user(
        user_id=payload.assignedTo,
        title=f"New Task Assigned: {payload.title.strip()}",
        message=f"You have been assigned task '{payload.title.strip()}' (Priority: {payload.priority or 'Medium'}). Due: {payload.dueDate}.",
        category="Operations",
        priority=payload.priority or "Medium",
        action_route="/workforce",
        related_record_type="TASK",
        related_record_id=new_task_id,
        idempotency_key=f"task_assigned_{new_task_id}_{payload.assignedTo}"
    )

    cursor.execute("""
        SELECT t.*, u.full_name as assignee_name, u.role as assignee_role,
               b.branch_name, f.franchise_name
        FROM tasks t
        LEFT JOIN users u ON t.assigned_to = u.id
        LEFT JOIN branches b ON t.branch_id = b.branch_id
        LEFT JOIN franchises f ON t.franchise_id = f.franchise_id
        WHERE t.task_id = ?
    """, (new_task_id,))
    created_task = dict(cursor.fetchone())
    conn.close()
    return created_task

@router.put("/workforce/tasks/{task_id}")
def update_task(task_id: int, payload: TaskUpdate, authorization: Optional[str] = Header(None)):
    """
    Updates a task with strict role scoping and notification dispatch on reassignment or status changes:
    - Super Admin: Can update any task.
    - Franchise Owner: Restricted to tasks within their franchise.
    - Branch Manager: Restricted to tasks within their branch.
    - Staff: Strictly can only update status of tasks assigned to themselves. Cannot reassign.
    - If reassigned: Dispatches notification to new assignee.
    - If status changed: Dispatches notification to task assigner / branch manager.
    """
    user = get_auth_user(authorization)
    role = user.get("role")
    user_id = user.get("userId")
    user_branch_id = user.get("branchId")
    user_franchise_id = user.get("franchiseId")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")

    task = dict(existing)
    prev_assigned_to = task["assigned_to"]
    prev_status = task["status"]
    task_branch_id = task["branch_id"]
    task_franchise_id = task["franchise_id"]
    assigned_by = task["assigned_by"]

    # Role scoping checks
    if role == "Staff":
        if prev_assigned_to != user_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Staff can only update their own assigned tasks."
            )
        if payload.assignedTo is not None and payload.assignedTo != user_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Staff cannot reassign tasks to others."
            )
    elif role == "Branch Manager":
        if task_branch_id != user_branch_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Cannot modify tasks outside Branch #{user_branch_id}."
            )
    elif role == "Franchise Owner":
        if task_franchise_id != user_franchise_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Cannot modify tasks outside Franchise #{user_franchise_id}."
            )

    new_title = payload.title.strip() if payload.title is not None else task["title"]
    new_desc = payload.description.strip() if payload.description is not None else task["description"]
    new_assigned_to = payload.assignedTo if payload.assignedTo is not None else prev_assigned_to
    new_due_date = payload.dueDate if payload.dueDate is not None else task["due_date"]
    new_priority = payload.priority if payload.priority is not None else task["priority"]
    new_status = payload.status if payload.status is not None else prev_status

    cursor.execute("""
        UPDATE tasks
        SET title = ?, description = ?, assigned_to = ?, due_date = ?,
            priority = ?, status = ?
        WHERE task_id = ?
    """, (
        new_title, new_desc, new_assigned_to, new_due_date,
        new_priority, new_status, task_id
    ))
    conn.commit()

    # 1. Did reassignment occur?
    if new_assigned_to != prev_assigned_to:
        NotificationService.send_to_user(
            user_id=new_assigned_to,
            title=f"Task Reassigned: {new_title}",
            message=f"Task '{new_title}' has been reassigned to you. Priority: {new_priority}, Due: {new_due_date}.",
            category="Operations",
            priority=new_priority,
            action_route="/workforce",
            related_record_type="TASK",
            related_record_id=task_id,
            idempotency_key=f"task_reassigned_{task_id}_{new_assigned_to}"
        )

    # 2. Did status change?
    if new_status.lower() != prev_status.lower():
        status_msg = f"Task '{new_title}' status updated from '{prev_status}' to '{new_status}'."
        if assigned_by and assigned_by != user_id:
            NotificationService.send_to_user(
                user_id=assigned_by,
                title=f"Task Status Updated: {new_title}",
                message=status_msg,
                category="Operations",
                priority="Medium",
                action_route="/workforce",
                related_record_type="TASK",
                related_record_id=task_id,
                idempotency_key=f"task_status_{task_id}_{prev_status.lower()}_{new_status.lower()}_user_{assigned_by}"
            )
        else:
            NotificationService.create_notification(
                title=f"Task Status Updated: {new_title}",
                message=status_msg,
                category="Operations",
                priority="Medium",
                target_role="Branch Manager",
                branch_id=task_branch_id,
                franchise_id=task_franchise_id,
                action_route="/workforce",
                related_record_type="TASK",
                related_record_id=task_id,
                idempotency_key=f"task_status_{task_id}_{prev_status.lower()}_{new_status.lower()}_bm_{task_branch_id}"
            )

    cursor.execute("""
        SELECT t.*, u.full_name as assignee_name, u.role as assignee_role,
               b.branch_name, f.franchise_name
        FROM tasks t
        LEFT JOIN users u ON t.assigned_to = u.id
        LEFT JOIN branches b ON t.branch_id = b.branch_id
        LEFT JOIN franchises f ON t.franchise_id = f.franchise_id
        WHERE t.task_id = ?
    """, (task_id,))
    updated_task = dict(cursor.fetchone())
    conn.close()
    return updated_task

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
    while True:
        cursor.execute("SELECT 1 FROM bookings WHERE booking_reference = ?", (booking_ref,))
        if not cursor.fetchone():
            break
        next_num += 1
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

    if booking_status.title() == "Confirmed":
        cursor.execute("""
            UPDATE customers
            SET bookings_count = COALESCE(bookings_count, 0) + 1,
                total_spend = COALESCE(total_spend, 0) + ?,
                last_booking_date = ?
            WHERE customer_id = ?
        """, (payload.amount, payload.travelDate, payload.customerId))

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

    # Event Notifications & Customer Metrics Sync
    status_changed = (new_status.strip().title() != prev_status.strip().title())
    cust_id = booking.get("customer_id")

    if status_changed and cust_id:
        if new_status.strip().title() == "Confirmed":
            cursor.execute("""
                UPDATE customers
                SET bookings_count = COALESCE(bookings_count, 0) + 1,
                    total_spend = COALESCE(total_spend, 0) + ?,
                    last_booking_date = ?
                WHERE customer_id = ?
            """, (new_amount, new_travel_date, cust_id))
            conn.commit()
        elif prev_status.strip().title() == "Confirmed" and new_status.strip().title() == "Cancelled":
            cursor.execute("""
                UPDATE customers
                SET bookings_count = MAX(0, COALESCE(bookings_count, 0) - 1),
                    total_spend = MAX(0.0, COALESCE(total_spend, 0) - ?)
                WHERE customer_id = ?
            """, (booking["amount"], cust_id))
            conn.commit()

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
