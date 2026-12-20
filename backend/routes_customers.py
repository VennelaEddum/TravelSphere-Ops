import json
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Header, Query
from database.db_connection import get_connection
from backend.routes_data import get_auth_user
from backend.schemas import CustomerCreate, CustomerUpdate

router = APIRouter(prefix="/customers", tags=["Customer Relationship Management"])

def get_customer_scope_filter(user: dict):
    role = user.get("role")
    franchise_id = user.get("franchiseId")
    branch_id = user.get("branchId")
    user_id = user.get("userId")

    if role == "Super Admin":
        return "", [], "Global Network (Super Admin)"
    elif role == "Franchise Owner":
        return "WHERE c.franchise_id = ?", [franchise_id], f"Franchise Level (Franchise #{franchise_id})"
    elif role == "Branch Manager":
        return "WHERE c.branch_id = ?", [branch_id], f"Branch Level (Branch #{branch_id})"
    elif role == "Staff":
        # STRICT STAFF ISOLATION: strictly only assigned customers (never other staff members' records)
        return "WHERE c.assigned_staff_id = ?", [user_id], f"Personal Assigned Staff Scope (Staff #{user_id})"
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

@router.get("")
def list_customers(
    q: Optional[str] = Query(None, description="Search query for name, email, or city"),
    tier: Optional[str] = Query(None, description="Filter by customer tier (Platinum, Gold, Silver, Bronze)"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by customer status"),
    requested_branch_id: Optional[int] = Query(None),
    authorization: Optional[str] = Header(None)
):
    user = get_auth_user(authorization)
    role = user.get("role")
    where_clause, params, scope = get_customer_scope_filter(user)

    conn = get_connection()
    cursor = conn.cursor()

    conditions = []
    if where_clause:
        conditions.append(where_clause.replace("WHERE ", ""))

    if role == "Super Admin" and requested_branch_id:
        conditions.append("c.branch_id = ?")
        params.append(requested_branch_id)

    if tier and tier.lower() != "all":
        conditions.append("LOWER(c.tier) = ?")
        params.append(tier.lower())

    if status_filter and status_filter.lower() != "all":
        conditions.append("LOWER(c.status) = ?")
        params.append(status_filter.lower())

    if q and q.strip():
        search_term = f"%{q.strip().lower()}%"
        conditions.append("(LOWER(c.full_name) LIKE ? OR LOWER(c.email) LIKE ? OR LOWER(c.city) LIKE ? OR LOWER(c.phone) LIKE ?)")
        params.extend([search_term, search_term, search_term, search_term])

    full_where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    query = f"""
        SELECT c.*, b.branch_name, f.franchise_name, u.full_name as assigned_staff_name
        FROM customers c
        LEFT JOIN branches b ON c.branch_id = b.branch_id
        LEFT JOIN franchises f ON c.franchise_id = f.franchise_id
        LEFT JOIN users u ON c.assigned_staff_id = u.id
        {full_where}
        ORDER BY c.total_spend DESC, c.customer_id DESC
    """

    cursor.execute(query, tuple(params))
    raw_customers = cursor.fetchall()
    conn.close()

    customers = []
    for row in raw_customers:
        c_dict = dict(row)
        # Parse JSON communication preferences safely
        if isinstance(c_dict.get("communication_preferences"), str):
            try:
                c_dict["communication_preferences"] = json.loads(c_dict["communication_preferences"])
            except Exception:
                c_dict["communication_preferences"] = {"email": False, "sms": False, "whatsapp": False}
        customers.append(c_dict)

    return {
        "customers": customers,
        "count": len(customers),
        "data_scope": scope,
        "authorized_role": role
    }

@router.get("/stats/summary")
def get_customer_stats(authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    where_clause, params, scope = get_customer_scope_filter(user)

    conn = get_connection()
    cursor = conn.cursor()

    query = f"""
        SELECT 
            COUNT(*) as total_customers,
            COALESCE(SUM(total_spend), 0) as total_revenue,
            COALESCE(AVG(total_spend), 0) as avg_ltv,
            SUM(CASE WHEN tier = 'Platinum' THEN 1 ELSE 0 END) as platinum_count,
            SUM(CASE WHEN tier = 'Gold' THEN 1 ELSE 0 END) as gold_count,
            SUM(CASE WHEN tier = 'Silver' THEN 1 ELSE 0 END) as silver_count,
            SUM(CASE WHEN tier = 'Bronze' THEN 1 ELSE 0 END) as bronze_count,
            SUM(CASE WHEN status = 'Churn Risk' THEN 1 ELSE 0 END) as churn_risk_count,
            SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) as active_count
        FROM customers c
        {where_clause}
    """

    cursor.execute(query, tuple(params))
    stats = dict(cursor.fetchone())
    conn.close()

    return {
        "summary": stats,
        "data_scope": scope
    }

@router.get("/{customer_id}")
def get_customer_detail(customer_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    role = user.get("role")
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT c.*, b.branch_name, f.franchise_name, u.full_name as assigned_staff_name
        FROM customers c
        LEFT JOIN branches b ON c.branch_id = b.branch_id
        LEFT JOIN franchises f ON c.franchise_id = f.franchise_id
        LEFT JOIN users u ON c.assigned_staff_id = u.id
        WHERE c.customer_id = ?
    """, (customer_id,))
    customer = cursor.fetchone()

    if not customer:
        conn.close()
        raise HTTPException(status_code=404, detail="Customer not found.")

    cust_dict = dict(customer)

    # STRICT ROLE-BASED ACCESS ENFORCEMENT & STAFF ISOLATION
    if role == "Staff":
        if cust_dict.get("assigned_staff_id") != user.get("userId"):
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Staff members are strictly restricted to their assigned customers."
            )
    elif role == "Branch Manager":
        if cust_dict.get("branch_id") != user.get("branchId"):
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Customer belongs to another branch."
            )
    elif role == "Franchise Owner":
        if cust_dict.get("franchise_id") != user.get("franchiseId"):
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Customer belongs to another franchise."
            )

    # Parse communication preferences
    if isinstance(cust_dict.get("communication_preferences"), str):
        try:
            cust_dict["communication_preferences"] = json.loads(cust_dict["communication_preferences"])
        except Exception:
            cust_dict["communication_preferences"] = {"email": False, "sms": False, "whatsapp": False}

    # Fetch booking history
    cursor.execute("""
        SELECT booking_id, booking_reference, package_name, travel_date, pax, amount, status, created_at
        FROM bookings
        WHERE customer_id = ? OR customer_name = ?
        ORDER BY travel_date DESC
    """, (customer_id, cust_dict.get("full_name")))
    bookings = [dict(b) for b in cursor.fetchall()]

    # Fetch reviews/feedback
    cursor.execute("""
        SELECT feedback_id, tour_package, rating, nps_score, sentiment, comment, response_status, official_response, created_at
        FROM customer_feedback
        WHERE customer_id = ?
        ORDER BY created_at DESC
    """, (customer_id,))
    feedbacks = [dict(f) for f in cursor.fetchall()]

    # Fetch interactions
    cursor.execute("""
        SELECT interaction_id, channel, interaction_type, message, agent_generated, status, created_at
        FROM customer_interactions
        WHERE customer_id = ?
        ORDER BY created_at DESC
    """, (customer_id,))
    interactions = [dict(i) for i in cursor.fetchall()]

    conn.close()

    cust_dict["booking_history"] = bookings
    cust_dict["feedback_history"] = feedbacks
    cust_dict["interactions"] = interactions
    return cust_dict

@router.post("", status_code=status.HTTP_201_CREATED)
def create_customer(payload: CustomerCreate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    role = user.get("role")
    user_id = user.get("userId")
    user_franchise_id = user.get("franchiseId")
    user_branch_id = user.get("branchId")

    conn = get_connection()
    cursor = conn.cursor()

    # 1. Unique email check
    cursor.execute("SELECT customer_id FROM customers WHERE LOWER(email) = ?", (payload.email.strip().lower(),))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=400, detail="A customer with this email already exists.")

    # 2. Strict Cross-Tenant IDOR Validation
    target_branch_id = payload.branchId

    if role == "Super Admin":
        branch_id = target_branch_id or 1
        cursor.execute("SELECT franchise_id, city FROM branches WHERE branch_id = ?", (branch_id,))
        branch_info = cursor.fetchone()
        if not branch_info:
            conn.close()
            raise HTTPException(status_code=400, detail="Specified branch does not exist.")
        franchise_id = branch_info["franchise_id"]
        city = payload.city or branch_info["city"]
        assigned_staff = payload.assignedStaffId

    elif role == "Franchise Owner":
        if target_branch_id:
            cursor.execute("SELECT franchise_id, city FROM branches WHERE branch_id = ?", (target_branch_id,))
            branch_info = cursor.fetchone()
            if not branch_info:
                conn.close()
                raise HTTPException(status_code=400, detail="Specified branch does not exist.")
            if branch_info["franchise_id"] != user_franchise_id:
                conn.close()
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access Denied: You cannot assign customers to a branch outside your authorized franchise."
                )
            branch_id = target_branch_id
            city = payload.city or branch_info["city"]
        else:
            cursor.execute("SELECT branch_id, city FROM branches WHERE franchise_id = ? ORDER BY branch_id ASC LIMIT 1", (user_franchise_id,))
            branch_info = cursor.fetchone()
            branch_id = branch_info["branch_id"] if branch_info else 1
            city = payload.city or (branch_info["city"] if branch_info else "Mumbai")
        franchise_id = user_franchise_id
        assigned_staff = payload.assignedStaffId

    elif role == "Branch Manager":
        if target_branch_id and target_branch_id != user_branch_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Branch Managers cannot assign customers outside their assigned branch."
            )
        branch_id = user_branch_id
        cursor.execute("SELECT franchise_id, city FROM branches WHERE branch_id = ?", (branch_id,))
        branch_info = cursor.fetchone()
        franchise_id = branch_info["franchise_id"] if branch_info else user_franchise_id
        city = payload.city or (branch_info["city"] if branch_info else "Mumbai")
        assigned_staff = payload.assignedStaffId

    elif role == "Staff":
        if target_branch_id and target_branch_id != user_branch_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Staff cannot assign customers outside their assigned branch."
            )
        branch_id = user_branch_id
        cursor.execute("SELECT franchise_id, city FROM branches WHERE branch_id = ?", (branch_id,))
        branch_info = cursor.fetchone()
        franchise_id = branch_info["franchise_id"] if branch_info else user_franchise_id
        city = payload.city or (branch_info["city"] if branch_info else "Mumbai")
        # Staff can strictly create customers assigned to themselves
        assigned_staff = user_id
    else:
        conn.close()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

    # 3. Communication consent processing
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    consent_val = 1 if payload.communicationConsent else 0
    preferences_json = json.dumps(payload.communicationPreferences or {"email": False, "sms": False, "whatsapp": False})
    consent_date = (payload.consentDate or now_str) if payload.communicationConsent else None

    cursor.execute("""
        INSERT INTO customers (
            full_name, email, phone, city, tier, status, total_spend, bookings_count,
            loyalty_points, preferred_destinations, franchise_id, branch_id, assigned_staff_id, notes,
            communication_consent, communication_preferences, consent_date, consent_updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 0.0, 0, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        payload.fullName.strip(),
        payload.email.strip().lower(),
        payload.phone,
        city,
        payload.tier or "Bronze",
        payload.status or "Active",
        payload.preferredDestinations,
        franchise_id,
        branch_id,
        assigned_staff,
        payload.notes,
        consent_val,
        preferences_json,
        consent_date,
        now_str
    ))
    new_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return {
        "success": True,
        "message": "Customer created successfully.",
        "customer_id": new_id
    }

@router.put("/{customer_id}")
def update_customer(customer_id: int, payload: CustomerUpdate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    role = user.get("role")
    user_id = user.get("userId")
    user_franchise_id = user.get("franchiseId")
    user_branch_id = user.get("branchId")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM customers WHERE customer_id = ?", (customer_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Customer not found.")

    cust_dict = dict(existing)

    # 1. Strict Staff and Role Isolation on Updates
    if role == "Staff":
        if cust_dict.get("assigned_staff_id") != user_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Staff members cannot modify another employee's assigned customer."
            )
        if payload.assignedStaffId is not None and payload.assignedStaffId != user_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff cannot reassign customer ownership.")
        if payload.branchId is not None and payload.branchId != user_branch_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff cannot reassign customer branch.")

    elif role == "Branch Manager":
        if cust_dict.get("branch_id") != user_branch_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot edit customer from another branch.")
        if payload.branchId is not None and payload.branchId != user_branch_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Branch Managers cannot transfer customers out of branch.")

    elif role == "Franchise Owner":
        if cust_dict.get("franchise_id") != user_franchise_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot edit customer from another franchise.")
        if payload.branchId is not None:
            cursor.execute("SELECT franchise_id FROM branches WHERE branch_id = ?", (payload.branchId,))
            b_info = cursor.fetchone()
            if not b_info or b_info["franchise_id"] != user_franchise_id:
                conn.close()
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot reassign customer to a foreign franchise branch.")

    updates = []
    params = []

    if payload.fullName is not None:
        updates.append("full_name = ?")
        params.append(payload.fullName.strip())
    if payload.email is not None:
        clean_email = payload.email.strip().lower()
        cursor.execute(
            "SELECT customer_id FROM customers WHERE LOWER(email) = ? AND customer_id != ?",
            (clean_email, customer_id)
        )
        if cursor.fetchone():
            conn.close()
            raise HTTPException(status_code=400, detail="Another customer with this email already exists.")
        updates.append("email = ?")
        params.append(clean_email)
    if payload.phone is not None:
        updates.append("phone = ?")
        params.append(payload.phone.strip())
    if payload.city is not None:
        updates.append("city = ?")
        params.append(payload.city.strip())
    if payload.tier is not None:
        updates.append("tier = ?")
        params.append(payload.tier)
    if payload.status is not None:
        updates.append("status = ?")
        params.append(payload.status)
    if payload.totalSpend is not None:
        updates.append("total_spend = ?")
        params.append(payload.totalSpend)
    if payload.bookingsCount is not None:
        updates.append("bookings_count = ?")
        params.append(payload.bookingsCount)
    if payload.loyaltyPoints is not None:
        updates.append("loyalty_points = ?")
        params.append(payload.loyaltyPoints)
    if payload.preferredDestinations is not None:
        updates.append("preferred_destinations = ?")
        params.append(payload.preferredDestinations)
    if payload.assignedStaffId is not None:
        updates.append("assigned_staff_id = ?")
        params.append(payload.assignedStaffId)
    if payload.branchId is not None:
        updates.append("branch_id = ?")
        params.append(payload.branchId)
    if payload.notes is not None:
        updates.append("notes = ?")
        params.append(payload.notes)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if payload.communicationConsent is not None:
        consent_val = 1 if payload.communicationConsent else 0
        updates.append("communication_consent = ?")
        params.append(consent_val)
        updates.append("consent_updated_at = ?")
        params.append(now_str)
        if payload.communicationConsent and not cust_dict.get("consent_date"):
            updates.append("consent_date = ?")
            params.append(payload.consentDate or now_str)

    if payload.communicationPreferences is not None:
        updates.append("communication_preferences = ?")
        params.append(json.dumps(payload.communicationPreferences))
        updates.append("consent_updated_at = ?")
        params.append(now_str)

    if updates:
        updates.append("updated_at = CURRENT_TIMESTAMP")
        params.append(customer_id)
        query = f"UPDATE customers SET {', '.join(updates)} WHERE customer_id = ?"
        cursor.execute(query, tuple(params))
        conn.commit()

    conn.close()
    return {"success": True, "message": "Customer updated successfully."}

@router.delete("/{customer_id}")
def delete_customer(customer_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    role = user.get("role")
    if role not in ["Super Admin", "Franchise Owner", "Branch Manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access Denied: Staff members cannot delete customer profiles."
        )

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT branch_id, franchise_id FROM customers WHERE customer_id = ?", (customer_id,))
    target = cursor.fetchone()
    if not target:
        conn.close()
        raise HTTPException(status_code=404, detail="Customer not found.")

    if role == "Branch Manager" and target["branch_id"] != user.get("branchId"):
        conn.close()
        raise HTTPException(status_code=403, detail="Cannot delete customer from another branch.")
    if role == "Franchise Owner" and target["franchise_id"] != user.get("franchiseId"):
        conn.close()
        raise HTTPException(status_code=403, detail="Cannot delete customer from another franchise.")

    cursor.execute("DELETE FROM customers WHERE customer_id = ?", (customer_id,))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Customer deleted successfully."}
