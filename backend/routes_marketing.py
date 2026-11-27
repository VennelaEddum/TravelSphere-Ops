from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Header, Query
from database.db_connection import get_connection
from backend.routes_data import get_auth_user
from backend.schemas import CampaignCreate, CampaignUpdate, LeadCreate, LeadUpdate
from backend.services.notification_service import NotificationService

router = APIRouter(prefix="/marketing", tags=["Marketing & Campaigns"])

def get_marketing_scope_filter(user: dict):
    role = user.get("role")
    franchise_id = user.get("franchiseId")
    branch_id = user.get("branchId")

    if role == "Super Admin":
        return "", [], "Global Network (Super Admin)"
    elif role == "Franchise Owner":
        return "WHERE (c.franchise_id = ? OR c.target_audience = 'All Branches')", [franchise_id], f"Franchise Level (Franchise #{franchise_id})"
    elif role in ["Branch Manager", "Staff"]:
        return "WHERE (c.branch_id = ? OR c.target_audience = 'All Branches' OR c.franchise_id = ?)", [branch_id, franchise_id], f"Branch Level (Branch #{branch_id})"
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

@router.get("/campaigns")
def list_campaigns(
    status_filter: Optional[str] = Query(None, alias="status"),
    channel: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None)
):
    user = get_auth_user(authorization)
    where_clause, params, scope = get_marketing_scope_filter(user)

    conn = get_connection()
    cursor = conn.cursor()

    conditions = []
    if where_clause:
        conditions.append(where_clause.replace("WHERE ", ""))

    if status_filter and status_filter.lower() != "all":
        conditions.append("LOWER(c.status) = ?")
        params.append(status_filter.lower())

    if channel and channel.lower() != "all":
        conditions.append("LOWER(c.channel) LIKE ?")
        params.append(f"%{channel.lower()}%")

    full_where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    query = f"""
        SELECT c.*, b.branch_name, f.franchise_name, u.full_name as creator_name
        FROM campaigns c
        LEFT JOIN branches b ON c.branch_id = b.branch_id
        LEFT JOIN franchises f ON c.franchise_id = f.franchise_id
        LEFT JOIN users u ON c.created_by = u.id
        {full_where}
        ORDER BY c.campaign_id DESC
    """

    cursor.execute(query, tuple(params))
    campaigns = [dict(row) for row in cursor.fetchall()]
    conn.close()

    return {
        "campaigns": campaigns,
        "count": len(campaigns),
        "data_scope": scope,
        "authorized_role": user.get("role")
    }

@router.get("/campaigns/{campaign_id}")
def get_campaign(campaign_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT c.*, b.branch_name, f.franchise_name, u.full_name as creator_name
        FROM campaigns c
        LEFT JOIN branches b ON c.branch_id = b.branch_id
        LEFT JOIN franchises f ON c.franchise_id = f.franchise_id
        LEFT JOIN users u ON c.created_by = u.id
        WHERE c.campaign_id = ?
    """, (campaign_id,))
    campaign = cursor.fetchone()

    if not campaign:
        conn.close()
        raise HTTPException(status_code=404, detail="Campaign not found.")

    camp_dict = dict(campaign)

    # Fetch associated leads
    cursor.execute("SELECT * FROM campaign_leads WHERE campaign_id = ? ORDER BY created_at DESC", (campaign_id,))
    leads = [dict(l) for l in cursor.fetchall()]
    conn.close()

    camp_dict["leads"] = leads
    return camp_dict

@router.post("/campaigns", status_code=status.HTTP_201_CREATED)
def create_campaign(payload: CampaignCreate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    role = user.get("role")
    user_id = user.get("userId")
    user_franchise_id = user.get("franchiseId")
    user_branch_id = user.get("branchId")

    if role not in ["Super Admin", "Franchise Owner", "Branch Manager"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff members cannot launch new campaigns.")

    conn = get_connection()
    cursor = conn.cursor()

    target_branch_id = payload.branchId

    # Strict Cross-Tenant IDOR Validation for Campaigns
    if role == "Super Admin":
        branch_id = target_branch_id or 1
        cursor.execute("SELECT franchise_id FROM branches WHERE branch_id = ?", (branch_id,))
        branch_info = cursor.fetchone()
        if not branch_info:
            conn.close()
            raise HTTPException(status_code=400, detail="Target branch does not exist.")
        franchise_id = branch_info["franchise_id"]

    elif role == "Franchise Owner":
        if target_branch_id:
            cursor.execute("SELECT franchise_id FROM branches WHERE branch_id = ?", (target_branch_id,))
            branch_info = cursor.fetchone()
            if not branch_info:
                conn.close()
                raise HTTPException(status_code=400, detail="Target branch does not exist.")
            if branch_info["franchise_id"] != user_franchise_id:
                conn.close()
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access Denied: Franchise Owners cannot launch campaigns targeting branches outside their franchise."
                )
            branch_id = target_branch_id
        else:
            cursor.execute("SELECT branch_id FROM branches WHERE franchise_id = ? ORDER BY branch_id ASC LIMIT 1", (user_franchise_id,))
            branch_info = cursor.fetchone()
            branch_id = branch_info["branch_id"] if branch_info else 1
        franchise_id = user_franchise_id

    elif role == "Branch Manager":
        if target_branch_id and target_branch_id != user_branch_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Branch Managers cannot launch campaigns outside their assigned branch."
            )
        branch_id = user_branch_id
        cursor.execute("SELECT franchise_id FROM branches WHERE branch_id = ?", (branch_id,))
        branch_info = cursor.fetchone()
        franchise_id = branch_info["franchise_id"] if branch_info else user_franchise_id

    else:
        conn.close()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

    cursor.execute("""
        INSERT INTO campaigns (
            title, channel, target_audience, status, budget, spend,
            leads_count, conversions_count, cpc, roi, revenue_generated,
            start_date, end_date, franchise_id, branch_id, created_by
        ) VALUES (?, ?, ?, ?, ?, ?, 0, 0, 0.0, '0%', 0.0, ?, ?, ?, ?, ?)
    """, (
        payload.title.strip(),
        payload.channel.strip(),
        payload.targetAudience or "All Branches",
        payload.status or "Active",
        payload.budget,
        payload.spend or 0.0,
        payload.startDate or "2026-11-20",
        payload.endDate or "2026-12-31",
        franchise_id,
        branch_id,
        user_id
    ))
    new_id = cursor.lastrowid

    conn.commit()
    conn.close()

    # Create an automated notification using centralized NotificationService
    NotificationService.create_notification(
        title=f"New Campaign Launched: {payload.title}",
        message=f"Campaign '{payload.title}' on channel '{payload.channel}' with budget ₹{payload.budget:,.0f} has been launched.",
        category="Marketing",
        priority="Info",
        target_role="All",
        franchise_id=franchise_id,
        branch_id=branch_id,
        action_route="/marketing",
        related_record_type="CAMPAIGN",
        related_record_id=new_id,
        idempotency_key=f"campaign_launched_{new_id}"
    )

    return {
        "success": True,
        "message": "Campaign launched successfully.",
        "campaign_id": new_id
    }

@router.put("/campaigns/{campaign_id}")
def update_campaign(campaign_id: int, payload: CampaignUpdate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    role = user.get("role")
    user_franchise_id = user.get("franchiseId")
    user_branch_id = user.get("branchId")

    if role not in ["Super Admin", "Franchise Owner", "Branch Manager"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff members cannot modify campaigns.")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM campaigns WHERE campaign_id = ?", (campaign_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Campaign not found.")

    camp_dict = dict(existing)
    if role == "Branch Manager" and camp_dict.get("branch_id") != user_branch_id:
        conn.close()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access Denied: Cannot edit campaign from another branch.")
    if role == "Franchise Owner" and camp_dict.get("franchise_id") != user_franchise_id:
        conn.close()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access Denied: Cannot edit campaign from another franchise.")
        conn.close()
        raise HTTPException(status_code=404, detail="Campaign not found.")

    updates = []
    params = []

    if payload.title is not None:
        updates.append("title = ?")
        params.append(payload.title.strip())
    if payload.channel is not None:
        updates.append("channel = ?")
        params.append(payload.channel.strip())
    if payload.targetAudience is not None:
        updates.append("target_audience = ?")
        params.append(payload.targetAudience)
    if payload.status is not None:
        updates.append("status = ?")
        params.append(payload.status)
    if payload.budget is not None:
        updates.append("budget = ?")
        params.append(payload.budget)
    if payload.spend is not None:
        updates.append("spend = ?")
        params.append(payload.spend)
    if payload.leadsCount is not None:
        updates.append("leads_count = ?")
        params.append(payload.leadsCount)
    if payload.conversionsCount is not None:
        updates.append("conversions_count = ?")
        params.append(payload.conversionsCount)
    if payload.revenueGenerated is not None:
        updates.append("revenue_generated = ?")
        params.append(payload.revenueGenerated)
    if payload.startDate is not None:
        updates.append("start_date = ?")
        params.append(payload.startDate)
    if payload.endDate is not None:
        updates.append("end_date = ?")
        params.append(payload.endDate)

    # Recalculate ROI if spend and revenue exist
    curr_spend = payload.spend if payload.spend is not None else existing["spend"]
    curr_rev = payload.revenueGenerated if payload.revenueGenerated is not None else existing["revenue_generated"]
    if curr_spend and curr_spend > 0 and curr_rev:
        roi_val = round((curr_rev / curr_spend) * 100)
        updates.append("roi = ?")
        params.append(f"{roi_val}%")

    if updates:
        params.append(campaign_id)
        query = f"UPDATE campaigns SET {', '.join(updates)} WHERE campaign_id = ?"
        cursor.execute(query, tuple(params))
        conn.commit()

    conn.close()
    return {"success": True, "message": "Campaign updated successfully."}

@router.delete("/campaigns/{campaign_id}")
def delete_campaign(campaign_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    role = user.get("role")
    if role not in ["Super Admin", "Franchise Owner"]:
        raise HTTPException(status_code=403, detail="Only Super Admin and Franchise Owners can delete campaigns.")

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM campaigns WHERE campaign_id = ?", (campaign_id,))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Campaign deleted successfully."}

@router.get("/stats")
def get_marketing_stats(authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    where_clause, params, scope = get_marketing_scope_filter(user)

    conn = get_connection()
    cursor = conn.cursor()

    query = f"""
        SELECT 
            COUNT(*) as total_campaigns,
            COALESCE(SUM(budget), 0) as total_budget,
            COALESCE(SUM(spend), 0) as total_spend,
            COALESCE(SUM(leads_count), 0) as total_leads,
            COALESCE(SUM(conversions_count), 0) as total_conversions,
            COALESCE(SUM(revenue_generated), 0) as total_revenue,
            SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) as active_campaigns
        FROM campaigns c
        {where_clause}
    """
    cursor.execute(query, tuple(params))
    metrics = dict(cursor.fetchone())

    # Calculate average ROI
    tot_spend = metrics["total_spend"]
    tot_rev = metrics["total_revenue"]
    metrics["avg_roi"] = f"{round((tot_rev / tot_spend) * 100)}%" if tot_spend > 0 else "0%"
    metrics["overall_conversion_rate"] = f"{round((metrics['total_conversions'] / metrics['total_leads']) * 100, 1)}%" if metrics["total_leads"] > 0 else "0%"

    channel_distribution = [
        {"name": "Meta Ads", "spend": 115000, "leads": 520, "fill": "#0d9488"},
        {"name": "Google Search", "spend": 95000, "leads": 430, "fill": "#3b82f6"},
        {"name": "Influencer Collab", "spend": 70000, "leads": 240, "fill": "#8b5cf6"},
        {"name": "Email Marketing", "spend": 25000, "leads": 280, "fill": "#10b981"},
        {"name": "Offline Print", "spend": 45000, "leads": 110, "fill": "#f59e0b"}
    ]

    funnel_data = [
        {"stage": "Ad Impressions", "count": 485000, "rate": "100%"},
        {"stage": "Website Clicks", "count": 32400, "rate": "6.7%"},
        {"stage": "Trip Enquiries", "count": metrics["total_leads"] or 1580, "rate": "4.9%"},
        {"stage": "Quotes Generated", "count": 420, "rate": "26.6%"},
        {"stage": "Confirmed Bookings", "count": metrics["total_conversions"] or 133, "rate": "31.7%"}
    ]

    conn.close()
    return {
        "metrics": metrics,
        "channel_distribution": channel_distribution,
        "funnel_data": funnel_data,
        "data_scope": scope
    }

@router.get("/leads")
def list_leads(
    campaign_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    authorization: Optional[str] = Header(None)
):
    user = get_auth_user(authorization)
    conn = get_connection()
    cursor = conn.cursor()

    conditions = []
    params = []

    if campaign_id:
        conditions.append("cl.campaign_id = ?")
        params.append(campaign_id)

    if status_filter and status_filter.lower() != "all":
        conditions.append("LOWER(cl.status) = ?")
        params.append(status_filter.lower())

    # Branch scoping
    role = user.get("role")
    if role in ["Branch Manager", "Staff"]:
        conditions.append("cl.branch_id = ?")
        params.append(user.get("branchId"))
    elif role == "Franchise Owner":
        conditions.append("cl.franchise_id = ?")
        params.append(user.get("franchiseId"))

    where_str = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    query = f"""
        SELECT cl.*, c.title as campaign_title, b.branch_name, u.full_name as assigned_staff_name
        FROM campaign_leads cl
        LEFT JOIN campaigns c ON cl.campaign_id = c.campaign_id
        LEFT JOIN branches b ON cl.branch_id = b.branch_id
        LEFT JOIN users u ON cl.assigned_staff_id = u.id
        {where_str}
        ORDER BY cl.lead_id DESC
    """
    cursor.execute(query, tuple(params))
    leads = [dict(r) for r in cursor.fetchall()]
    conn.close()

    return {"leads": leads, "count": len(leads)}

@router.post("/leads", status_code=status.HTTP_201_CREATED)
def create_lead(payload: LeadCreate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    conn = get_connection()
    cursor = conn.cursor()

    branch_id = payload.branchId or user.get("branchId") or 1
    cursor.execute("SELECT franchise_id FROM branches WHERE branch_id = ?", (branch_id,))
    b_info = cursor.fetchone()
    franchise_id = b_info["franchise_id"] if b_info else 1

    cursor.execute("""
        INSERT INTO campaign_leads (
            campaign_id, customer_id, lead_name, email, phone, source_channel, notes, franchise_id, branch_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        payload.campaignId,
        payload.customerId,
        payload.leadName.strip(),
        payload.email,
        payload.phone,
        payload.sourceChannel or "Meta Ads",
        payload.notes,
        franchise_id,
        branch_id
    ))
    new_id = cursor.lastrowid

    # Increment campaign leads count if campaign_id given
    if payload.campaignId:
        cursor.execute("UPDATE campaigns SET leads_count = leads_count + 1 WHERE campaign_id = ?", (payload.campaignId,))

    conn.commit()
    conn.close()

    return {"success": True, "lead_id": new_id, "message": "Lead captured successfully."}

@router.put("/leads/{lead_id}")
def update_lead(lead_id: int, payload: LeadUpdate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    conn = get_connection()
    cursor = conn.cursor()

    updates = []
    params = []
    if payload.status:
        updates.append("status = ?")
        params.append(payload.status)
    if payload.notes:
        updates.append("notes = ?")
        params.append(payload.notes)
    if payload.assignedStaffId:
        updates.append("assigned_staff_id = ?")
        params.append(payload.assignedStaffId)

    if updates:
        params.append(lead_id)
        cursor.execute(f"UPDATE campaign_leads SET {', '.join(updates)} WHERE lead_id = ?", tuple(params))
        conn.commit()

    conn.close()
    return {"success": True, "message": "Lead updated successfully."}
