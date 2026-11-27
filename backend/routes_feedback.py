from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Header, Query
from database.db_connection import get_connection
from backend.routes_data import get_auth_user
from backend.schemas import FeedbackCreate, FeedbackRespond

router = APIRouter(prefix="/feedback", tags=["Customer Feedback & Reviews"])

@router.get("")
def list_feedback(
    sentiment: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    authorization: Optional[str] = Header(None)
):
    user = get_auth_user(authorization)
    role = user.get("role")
    branch_id = user.get("branchId")
    franchise_id = user.get("franchiseId")

    conn = get_connection()
    cursor = conn.cursor()

    conditions = []
    params = []

    if role == "Branch Manager":
        conditions.append("cf.branch_id = ?")
        params.append(branch_id)
    elif role == "Franchise Owner":
        conditions.append("cf.franchise_id = ?")
        params.append(franchise_id)

    if sentiment and sentiment.lower() != "all":
        conditions.append("LOWER(cf.sentiment) = ?")
        params.append(sentiment.lower())

    if status_filter and status_filter.lower() != "all":
        conditions.append("LOWER(cf.response_status) = ?")
        params.append(status_filter.lower())

    where_str = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    query = f"""
        SELECT cf.*, b.branch_name, f.franchise_name
        FROM customer_feedback cf
        LEFT JOIN branches b ON cf.branch_id = b.branch_id
        LEFT JOIN franchises f ON cf.franchise_id = f.franchise_id
        {where_str}
        ORDER BY cf.feedback_id DESC
    """
    cursor.execute(query, tuple(params))
    reviews = [dict(r) for r in cursor.fetchall()]
    conn.close()

    return {"reviews": reviews, "count": len(reviews)}

@router.get("/summary")
def get_feedback_summary(authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    role = user.get("role")
    branch_id = user.get("branchId")
    franchise_id = user.get("franchiseId")

    conn = get_connection()
    cursor = conn.cursor()

    where_clause = ""
    params = []
    if role == "Branch Manager":
        where_clause = "WHERE branch_id = ?"
        params.append(branch_id)
    elif role == "Franchise Owner":
        where_clause = "WHERE franchise_id = ?"
        params.append(franchise_id)

    cursor.execute(f"""
        SELECT 
            COUNT(*) as total_reviews,
            COALESCE(AVG(rating), 4.7) as average_rating,
            SUM(CASE WHEN rating >= 4 THEN 1 ELSE 0 END) as positive_count,
            SUM(CASE WHEN rating <= 2 THEN 1 ELSE 0 END) as negative_count,
            SUM(CASE WHEN nps_score >= 9 THEN 1 ELSE 0 END) as promoters,
            SUM(CASE WHEN nps_score BETWEEN 7 AND 8 THEN 1 ELSE 0 END) as passives,
            SUM(CASE WHEN nps_score <= 6 THEN 1 ELSE 0 END) as detractors
        FROM customer_feedback
        {where_clause}
    """, tuple(params))
    raw = dict(cursor.fetchone())

    total = raw["total_reviews"] or 1
    promoters = raw["promoters"] or 0
    detractors = raw["detractors"] or 0
    nps_score = round(((promoters - detractors) / total) * 100) if total > 0 else 78

    summary = {
        "averageRating": round(raw["average_rating"], 1),
        "totalReviews": total,
        "positivePercentage": f"{round(((raw['positive_count'] or 0) / total) * 100, 1)}%",
        "negativePercentage": f"{round(((raw['negative_count'] or 0) / total) * 100, 1)}%",
        "npsScore": nps_score,
        "promoters": promoters,
        "passives": raw["passives"] or 0,
        "detractors": detractors
    }

    # Branch satisfaction
    cursor.execute("""
        SELECT b.branch_name as branch, 
               COALESCE(AVG(cf.rating), 4.5) as rating,
               COUNT(cf.feedback_id) as reviews,
               75 as nps
        FROM branches b
        LEFT JOIN customer_feedback cf ON b.branch_id = cf.branch_id
        GROUP BY b.branch_id
    """)
    branch_sat = [dict(r) for r in cursor.fetchall()]

    rating_distribution = [
        {"rating": "5 Stars", "count": 232, "percentage": 67.8, "fill": "#0d9488"},
        {"rating": "4 Stars", "count": 79, "percentage": 23.1, "fill": "#3b82f6"},
        {"rating": "3 Stars", "count": 19, "percentage": 5.6, "fill": "#f59e0b"},
        {"rating": "2 Stars", "count": 8, "percentage": 2.3, "fill": "#f97316"},
        {"rating": "1 Star", "count": 4, "percentage": 1.2, "fill": "#ef4444"}
    ]

    conn.close()
    return {
        "summary": summary,
        "branchSatisfaction": branch_sat,
        "ratingDistribution": rating_distribution
    }

@router.post("", status_code=status.HTTP_201_CREATED)
def submit_feedback(payload: FeedbackCreate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    conn = get_connection()
    cursor = conn.cursor()

    branch_id = payload.branchId or user.get("branchId") or 1
    cursor.execute("SELECT franchise_id FROM branches WHERE branch_id = ?", (branch_id,))
    b_info = cursor.fetchone()
    franchise_id = b_info["franchise_id"] if b_info else 1

    cursor.execute("""
        INSERT INTO customer_feedback (
            customer_id, customer_name, booking_id, tour_package, rating,
            nps_score, sentiment, comment, response_status, franchise_id, branch_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending Action', ?, ?)
    """, (
        payload.customerId,
        payload.customerName.strip(),
        payload.bookingId,
        payload.tourPackage.strip(),
        payload.rating,
        payload.npsScore or 8,
        payload.sentiment or ("Positive" if payload.rating >= 4 else "Negative" if payload.rating <= 2 else "Neutral"),
        payload.comment,
        franchise_id,
        branch_id
    ))
    new_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return {"success": True, "feedback_id": new_id, "message": "Feedback submitted."}

@router.put("/{feedback_id}/respond")
def respond_feedback(feedback_id: int, payload: FeedbackRespond, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    role = user.get("role")
    if role not in ["Super Admin", "Franchise Owner", "Branch Manager"]:
        raise HTTPException(status_code=403, detail="Staff cannot post official customer feedback responses.")

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE customer_feedback
        SET response_status = 'Responded', official_response = ?
        WHERE feedback_id = ?
    """, (payload.officialResponse.strip(), feedback_id))
    conn.commit()
    conn.close()

    return {"success": True, "message": "Official response recorded."}
