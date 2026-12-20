from typing import Optional, List, Union
from fastapi import APIRouter, HTTPException, status, Header, Query
from database.db_connection import get_connection
from backend.routes_data import get_auth_user
from agents.customer_marketing_agent import CustomerMarketingAgent
from backend.schemas import (
    AgentReengagementRequest,
    AgentCampaignCopyRequest,
    AgentThankYouRequest,
    AgentReminderRequest
)

router = APIRouter(prefix="/agent/customer-marketing", tags=["Customer Engagement & Marketing AI Agent"])

@router.get("/churn-risks")
def get_churn_risks(authorization: Optional[str] = Header(None)):
    """
    Evaluates customer activity, reviews, and sentiment to detect churn risks
    bounded by the user's role and branch scope.
    """
    user = get_auth_user(authorization)
    role = user.get("role")
    branch_id = user.get("branchId") if role in ["Branch Manager", "Staff"] else None
    franchise_id = user.get("franchiseId") if role == "Franchise Owner" else None

    at_risk = CustomerMarketingAgent.get_at_risk_customers(branch_id=branch_id, franchise_id=franchise_id)
    return {
        "at_risk_customers": at_risk,
        "count": len(at_risk),
        "authorized_role": role,
        "data_scope": f"Branch #{branch_id}" if branch_id else f"Franchise #{franchise_id}" if franchise_id else "Global Network"
    }

def check_customer_access(customer_id: int, user: dict) -> dict:
    """Validates customer existence and enforces 4-role tenant isolation."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM customers WHERE customer_id = ?", (customer_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

    cust = dict(row)
    role = user.get("role")
    if role == "Super Admin":
        return cust
    if role == "Franchise Owner":
        if cust.get("franchise_id") != user.get("franchiseId"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Customer belongs to another franchise."
            )
        return cust
    if role == "Branch Manager":
        if cust.get("branch_id") != user.get("branchId"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Customer belongs to another branch."
            )
        return cust
    if role == "Staff":
        if cust.get("assigned_staff_id") != user.get("userId"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Staff members are restricted to their assigned customers."
            )
        return cust

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")


@router.get("/recommendations/{customer_id}")
def get_recommendations(customer_id: int, authorization: Optional[str] = Header(None)):
    """
    Generates intelligent personalized travel recommendations based on customer
    travel history, preferred destinations, and spend profile.
    """
    user = get_auth_user(authorization)
    check_customer_access(customer_id, user)
    try:
        rec = CustomerMarketingAgent.recommend_packages_for_customer(customer_id)
        return rec
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.get("/offer-recommendations/{customer_id}")
def get_offer_recommendations(customer_id: int, authorization: Optional[str] = Header(None)):
    """
    Rule-based personalized offer recommendations based on customer preferred destinations,
    tier, booking history, and active promotional offers with package associations.
    """
    user = get_auth_user(authorization)
    check_customer_access(customer_id, user)
    try:
        offers_rec = CustomerMarketingAgent.recommend_offers_for_customer(customer_id, user_claims=user)
        return offers_rec
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.post("/generate-copy")
def generate_campaign_copy(payload: AgentCampaignCopyRequest, authorization: Optional[str] = Header(None)):
    """
    AI copywriter generating optimized multi-channel marketing campaigns (Meta, SMS, Email).
    """
    user = get_auth_user(authorization)
    copy_assets = CustomerMarketingAgent.generate_campaign_copy(
        destination=payload.destination,
        target_audience=payload.targetAudience,
        season=payload.season or "Winter",
        discount_code=payload.discountCode or "TRAVELSPHERE15"
    )
    return copy_assets

@router.post("/reengage")
def trigger_reengagement(payload: AgentReengagementRequest, authorization: Optional[str] = Header(None)):
    """
    Dispatches automated AI re-engagement touchpoint to an at-risk customer.
    """
    user = get_auth_user(authorization)
    check_customer_access(payload.customerId, user)
    user_id = user.get("userId") or 1
    try:
        result = CustomerMarketingAgent.execute_reengagement(
            customer_id=payload.customerId,
            user_id=user_id,
            discount_pct=payload.discountPercentage or 12,
            custom_message=payload.customMessage
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

def check_booking_access(booking_identifier: Union[int, str], user: dict) -> dict:
    """
    Validates booking existence and enforces multi-tier tenant RBAC:
    - Super Admin: global access
    - Franchise Owner: scoped to franchise
    - Branch Manager: scoped to branch
    - Staff: scoped to explicitly assigned bookings

    Accepts either internal numeric booking_id (e.g. 1) or public booking_reference (e.g. 'TS-BK-2026-948').
    """
    conn = get_connection()
    cursor = conn.cursor()
    row = None
    if isinstance(booking_identifier, int):
        cursor.execute("SELECT * FROM bookings WHERE booking_id = ?", (booking_identifier,))
        row = cursor.fetchone()
    elif isinstance(booking_identifier, str):
        ident_str = booking_identifier.strip()
        cursor.execute("SELECT * FROM bookings WHERE booking_reference = ?", (ident_str,))
        row = cursor.fetchone()
        if not row and ident_str.isdigit():
            cursor.execute("SELECT * FROM bookings WHERE booking_id = ?", (int(ident_str),))
            row = cursor.fetchone()
    conn.close()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Booking '{booking_identifier}' not found."
        )

    bk = dict(row)
    role = user.get("role")

    if role == "Super Admin":
        return bk

    if role == "Franchise Owner":
        user_franchise_id = user.get("franchiseId")
        if bk.get("franchise_id") != user_franchise_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden: You are not authorized to access bookings for Franchise #{bk.get('franchise_id')}."
            )
        return bk

    if role == "Branch Manager":
        user_branch_id = user.get("branchId")
        if bk.get("branch_id") != user_branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden: You are not authorized to access bookings for Branch #{bk.get('branch_id')}."
            )
        return bk

    if role == "Staff":
        user_id = user.get("userId")
        if bk.get("assigned_staff_id") != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Staff members may only generate messages for their explicitly assigned bookings."
            )
        return bk

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Forbidden: Insufficient privileges to access booking."
    )

@router.post("/generate-thank-you")
def generate_thank_you_message(payload: AgentThankYouRequest, authorization: Optional[str] = Header(None)):
    """
    On-demand thank-you message generation for staff preview.
    Enforces multi-tier RBAC and returns multi-channel drafts (Email, SMS, WhatsApp).
    Staff preview only; no external delivery.
    """
    user = get_auth_user(authorization)
    target_identifier = payload.bookingReference or payload.bookingId
    bk = check_booking_access(target_identifier, user)

    try:
        result = CustomerMarketingAgent.generate_thank_you_message(bk["booking_id"])
        return result
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

@router.post("/generate-reminder")
def generate_travel_reminder(payload: AgentReminderRequest, authorization: Optional[str] = Header(None)):
    """
    On-demand travel reminder generation (DESTINATION_10D or PRE_DEPARTURE_3D) for staff preview.
    Enforces multi-tier RBAC and returns multi-channel drafts and operational checklists.
    Staff preview only; no external delivery.
    """
    user = get_auth_user(authorization)
    target_identifier = payload.bookingReference or payload.bookingId
    bk = check_booking_access(target_identifier, user)

    try:
        result = CustomerMarketingAgent.generate_travel_reminder(bk["booking_id"], payload.reminderType)
        return result
    except ValueError as e:
        err_msg = str(e)
        if "Invalid reminder type" in err_msg:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err_msg)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=err_msg)
