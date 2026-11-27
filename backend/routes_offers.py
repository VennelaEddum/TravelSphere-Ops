"""
TRAVELSPHERE OPS - Offers & Promotions Management API
Supports:
- Multi-tier RBAC (Super Admin, Franchise Owner, Branch Manager, Staff read-only)
- Percentage and Fixed discount mechanics with minimum booking & max discount caps
- Tour package associations via offer_packages mapping
- Real-time offer validation engine at checkout
- Safe deactivation and tenant-isolated querying
"""

from typing import Optional, List
from datetime import datetime
from fastapi import APIRouter, HTTPException, status, Header, Query
from database.db_connection import get_connection
from backend.routes_data import get_auth_user
from backend.schemas import OfferCreate, OfferUpdate, OfferValidateRequest, OfferValidateResponse
from agents.customer_marketing_agent import AVAILABLE_PACKAGES

router = APIRouter(prefix="/offers", tags=["Offers & Promotions"])

def get_known_package_names(cursor) -> set:
    """Retrieves all recognized tour package names and IDs from catalog and database bookings."""
    known = {pkg["name"].strip().lower() for pkg in AVAILABLE_PACKAGES}
    for pkg in AVAILABLE_PACKAGES:
        if pkg.get("id"):
            known.add(pkg["id"].strip().lower())
    cursor.execute("SELECT DISTINCT package_name FROM bookings")
    for r in cursor.fetchall():
        if r["package_name"]:
            known.add(r["package_name"].strip().lower())
    cursor.execute("SELECT package_id, name FROM tour_packages")
    for r in cursor.fetchall():
        if r["package_id"]:
            known.add(r["package_id"].strip().lower())
        if r["name"]:
            known.add(r["name"].strip().lower())
    return known

def _resolve_package(cursor, pkg_identifier: str) -> tuple[Optional[str], str]:
    """Resolves a package identifier (ID or name) to (package_id, canonical_name)."""
    clean = pkg_identifier.strip()
    cursor.execute("SELECT package_id, name FROM tour_packages WHERE LOWER(package_id) = ? OR LOWER(name) = ?", (clean.lower(), clean.lower()))
    row = cursor.fetchone()
    if row:
        return row["package_id"], row["name"]
    cursor.execute("SELECT package_id, name FROM tour_packages WHERE LOWER(name) LIKE ? OR LOWER(package_id) LIKE ?", (f"%{clean.lower()}%", f"%{clean.lower()}%"))
    row = cursor.fetchone()
    if row:
        return row["package_id"], row["name"]
    for p in AVAILABLE_PACKAGES:
        if p["id"].lower() == clean.lower() or p["name"].lower() == clean.lower() or clean.lower() in p["name"].lower():
            return p.get("id"), p["name"]
    return None, clean

def _fetch_offer_with_packages(cursor, offer_id: int) -> Optional[dict]:
    """Helper to fetch an offer with its associated package names and IDs."""
    cursor.execute("SELECT * FROM offers WHERE offer_id = ?", (offer_id,))
    row = cursor.fetchone()
    if not row:
        return None
    offer = dict(row)
    cursor.execute("SELECT package_name, package_id FROM offer_packages WHERE offer_id = ?", (offer_id,))
    pkg_rows = cursor.fetchall()
    offer["applicable_packages"] = [r["package_name"] for r in pkg_rows]
    offer["applicable_package_ids"] = [r["package_id"] for r in pkg_rows if r["package_id"]]
    return offer

@router.get("")
def list_offers(
    status_filter: Optional[str] = Query(None, alias="status"),
    branch_id: Optional[int] = Query(None),
    franchise_id: Optional[int] = Query(None),
    authorization: Optional[str] = Header(None)
):
    """
    Lists promotional offers scoped by role and tenant:
    - Super Admin: all offers
    - Franchise Owner: own franchise offers + network-wide
    - Branch Manager: assigned branch offers + franchise/network-wide
    - Staff: read-only access within branch scope
    """
    user = get_auth_user(authorization)
    role = user.get("role")
    user_branch_id = user.get("branchId")
    user_franchise_id = user.get("franchiseId")

    conn = get_connection()
    cursor = conn.cursor()

    conditions = []
    params = []

    # 1. Role-based tenant isolation
    if role == "Super Admin":
        if franchise_id:
            conditions.append("(o.franchise_id = ? OR o.franchise_id IS NULL)")
            params.append(franchise_id)
        if branch_id:
            conditions.append("(o.branch_id = ? OR o.branch_id IS NULL)")
            params.append(branch_id)
    elif role == "Franchise Owner":
        conditions.append("(o.franchise_id = ? OR o.franchise_id IS NULL)")
        params.append(user_franchise_id)
    elif role == "Branch Manager":
        conditions.append("""
            (
                o.branch_id = ? 
                OR (o.branch_id IS NULL AND o.franchise_id = ?) 
                OR (o.branch_id IS NULL AND o.franchise_id IS NULL)
            )
        """)
        params.extend([user_branch_id, user_franchise_id])
    elif role == "Staff":
        conditions.append("""
            (
                o.branch_id = ? 
                OR (o.branch_id IS NULL AND o.franchise_id = ?) 
                OR (o.branch_id IS NULL AND o.franchise_id IS NULL)
            )
        """)
        params.extend([user_branch_id, user_franchise_id])
    else:
        conn.close()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

    if status_filter and status_filter.upper() != "ALL":
        conditions.append("UPPER(o.status) = ?")
        params.append(status_filter.upper().strip())

    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    query = f"""
        SELECT o.*, b.branch_name, f.franchise_name
        FROM offers o
        LEFT JOIN branches b ON o.branch_id = b.branch_id
        LEFT JOIN franchises f ON o.franchise_id = f.franchise_id
        {where_clause}
        ORDER BY o.status ASC, o.end_date DESC
    """
    cursor.execute(query, tuple(params))
    raw_offers = [dict(r) for r in cursor.fetchall()]

    # Attach package associations
    for off in raw_offers:
        cursor.execute("SELECT package_name FROM offer_packages WHERE offer_id = ?", (off["offer_id"],))
        off["applicable_packages"] = [r["package_name"] for r in cursor.fetchall()]

    conn.close()

    return {
        "offers": raw_offers,
        "count": len(raw_offers),
        "authorized_role": role
    }

@router.get("/active")
def list_active_offers(
    authorization: Optional[str] = Header(None)
):
    """Retrieves only currently active and unexpired offers within the user's data scope."""
    user = get_auth_user(authorization)
    role = user.get("role")
    user_branch_id = user.get("branchId")
    user_franchise_id = user.get("franchiseId")
    today_str = datetime.now().strftime("%Y-%m-%d")

    conn = get_connection()
    cursor = conn.cursor()

    conditions = [
        "UPPER(o.status) = 'ACTIVE'",
        "o.start_date <= ?",
        "o.end_date >= ?"
    ]
    params = [today_str, today_str]

    if role == "Super Admin":
        pass
    elif role == "Franchise Owner":
        conditions.append("(o.franchise_id = ? OR o.franchise_id IS NULL)")
        params.append(user_franchise_id)
    elif role in ["Branch Manager", "Staff"]:
        conditions.append("""
            (
                o.branch_id = ? 
                OR (o.branch_id IS NULL AND o.franchise_id = ?) 
                OR (o.branch_id IS NULL AND o.franchise_id IS NULL)
            )
        """)
        params.extend([user_branch_id, user_franchise_id])
    else:
        conn.close()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

    where_clause = "WHERE " + " AND ".join(conditions)

    query = f"""
        SELECT o.*, b.branch_name, f.franchise_name
        FROM offers o
        LEFT JOIN branches b ON o.branch_id = b.branch_id
        LEFT JOIN franchises f ON o.franchise_id = f.franchise_id
        {where_clause}
        ORDER BY o.end_date ASC
    """
    cursor.execute(query, tuple(params))
    raw_offers = [dict(r) for r in cursor.fetchall()]

    for off in raw_offers:
        cursor.execute("SELECT package_name FROM offer_packages WHERE offer_id = ?", (off["offer_id"],))
        off["applicable_packages"] = [r["package_name"] for r in cursor.fetchall()]

    conn.close()

    return {
        "active_offers": raw_offers,
        "count": len(raw_offers),
        "as_of_date": today_str
    }

@router.get("/{offer_id}")
def get_offer_detail(offer_id: int, authorization: Optional[str] = Header(None)):
    """Retrieves detailed information and package associations for an offer."""
    user = get_auth_user(authorization)
    role = user.get("role")
    user_branch_id = user.get("branchId")
    user_franchise_id = user.get("franchiseId")

    conn = get_connection()
    cursor = conn.cursor()

    offer = _fetch_offer_with_packages(cursor, offer_id)
    conn.close()

    if not offer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")

    # Scoping check
    if role == "Super Admin":
        pass
    elif role == "Franchise Owner":
        if offer.get("franchise_id") and offer["franchise_id"] != user_franchise_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to offers outside your franchise.")
    elif role in ["Branch Manager", "Staff"]:
        if offer.get("branch_id") and offer["branch_id"] != user_branch_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to offers outside your branch.")

    return offer

@router.post("", status_code=status.HTTP_201_CREATED)
def create_offer(payload: OfferCreate, authorization: Optional[str] = Header(None)):
    """
    Creates a new promotional offer with package mappings and tenant boundaries:
    - Super Admin: Any franchise or network-wide
    - Franchise Owner: Strictly own franchise
    - Branch Manager: Strictly assigned branch
    - Staff: Strictly FORBIDDEN (403)
    """
    user = get_auth_user(authorization)
    role = user.get("role")
    user_id = user.get("userId")
    user_branch_id = user.get("branchId")
    user_franchise_id = user.get("franchiseId")

    # Staff forbidden from creating offers
    if role == "Staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission Denied: Staff members have read-only access to promotional offers."
        )

    conn = get_connection()
    cursor = conn.cursor()

    # Determine tenant ownership
    if role == "Super Admin":
        branch_id = payload.branchId
        franchise_id = None
        if branch_id:
            cursor.execute("SELECT franchise_id FROM branches WHERE branch_id = ?", (branch_id,))
            b_row = cursor.fetchone()
            if b_row:
                franchise_id = b_row["franchise_id"]
    elif role == "Franchise Owner":
        franchise_id = user_franchise_id
        branch_id = payload.branchId
        if branch_id:
            cursor.execute("SELECT franchise_id FROM branches WHERE branch_id = ?", (branch_id,))
            b_row = cursor.fetchone()
            if not b_row or b_row["franchise_id"] != user_franchise_id:
                conn.close()
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Access Denied: Cannot assign offer to Branch #{branch_id} outside your franchise."
                )
    elif role == "Branch Manager":
        branch_id = user_branch_id
        franchise_id = user_franchise_id
        if payload.branchId and payload.branchId != user_branch_id:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Branch Managers can only create offers for their assigned branch."
            )
    else:
        conn.close()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

    # Validate tour package associations
    if payload.applicablePackages:
        known_pkgs = get_known_package_names(cursor)
        for pkg_name in payload.applicablePackages:
            clean = pkg_name.strip()
            if not any(clean.lower() in kp or kp in clean.lower() for kp in known_pkgs):
                conn.close()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid tour package '{pkg_name}'. Must refer to a valid recognized TravelSphere package."
                )

    # Insert offer
    cursor.execute("""
        INSERT INTO offers (
            title, description, discount_type, discount_value,
            min_booking_amount, max_discount_amount,
            start_date, end_date, status,
            franchise_id, branch_id, created_by
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        payload.title.strip(),
        payload.description.strip() if payload.description else None,
        payload.discountType,
        payload.discountValue,
        payload.minBookingAmount or 0.0,
        payload.maxDiscountAmount,
        payload.startDate,
        payload.endDate,
        payload.status or "ACTIVE",
        franchise_id,
        branch_id,
        user_id
    ))
    new_offer_id = cursor.lastrowid

    # Insert package associations
    if payload.applicablePackages:
        for pkg_name in set(payload.applicablePackages):
            if pkg_name and pkg_name.strip():
                pkg_id, resolved_name = _resolve_package(cursor, pkg_name)
                cursor.execute("""
                    INSERT OR IGNORE INTO offer_packages (offer_id, package_name, package_id)
                    VALUES (?, ?, ?)
                """, (new_offer_id, resolved_name or pkg_name.strip(), pkg_id))

    conn.commit()
    created = _fetch_offer_with_packages(cursor, new_offer_id)
    conn.close()

    return created

@router.put("/{offer_id}")
def update_offer(offer_id: int, payload: OfferUpdate, authorization: Optional[str] = Header(None)):
    """
    Updates an existing offer and its package associations.
    Staff members are strictly prohibited (403).
    """
    user = get_auth_user(authorization)
    role = user.get("role")
    user_branch_id = user.get("branchId")
    user_franchise_id = user.get("franchiseId")

    if role == "Staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission Denied: Staff members cannot modify promotional offers."
        )

    conn = get_connection()
    cursor = conn.cursor()

    existing = _fetch_offer_with_packages(cursor, offer_id)
    if not existing:
        conn.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")

    # Tenant check
    if role == "Franchise Owner":
        if existing.get("franchise_id") and existing["franchise_id"] != user_franchise_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot edit offers from another franchise.")
    elif role == "Branch Manager":
        if existing.get("branch_id") and existing["branch_id"] != user_branch_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot edit offers from another branch.")

    # Determine values
    new_title = payload.title if payload.title is not None else existing["title"]
    new_desc = payload.description if payload.description is not None else existing.get("description")
    new_type = payload.discountType if payload.discountType is not None else existing["discount_type"]
    new_val = payload.discountValue if payload.discountValue is not None else existing["discount_value"]
    new_min = payload.minBookingAmount if payload.minBookingAmount is not None else existing.get("min_booking_amount", 0.0)
    new_max = payload.maxDiscountAmount if payload.maxDiscountAmount is not None else existing.get("max_discount_amount")
    new_start = payload.startDate if payload.startDate is not None else existing["start_date"]
    new_end = payload.endDate if payload.endDate is not None else existing["end_date"]
    new_status = payload.status if payload.status is not None else existing["status"]

    cursor.execute("""
        UPDATE offers
        SET title = ?, description = ?, discount_type = ?, discount_value = ?,
            min_booking_amount = ?, max_discount_amount = ?,
            start_date = ?, end_date = ?, status = ?, updated_at = CURRENT_TIMESTAMP
        WHERE offer_id = ?
    """, (
        new_title, new_desc, new_type, new_val,
        new_min, new_max, new_start, new_end, new_status,
        offer_id
    ))

    # Update packages if supplied
    if payload.applicablePackages is not None:
        known_pkgs = get_known_package_names(cursor)
        for pkg_name in payload.applicablePackages:
            clean = pkg_name.strip()
            if not any(clean.lower() in kp or kp in clean.lower() for kp in known_pkgs):
                conn.close()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid tour package '{pkg_name}'. Must refer to a valid recognized TravelSphere package."
                )
        cursor.execute("DELETE FROM offer_packages WHERE offer_id = ?", (offer_id,))
        for p in set(payload.applicablePackages):
            if p and p.strip():
                pkg_id, resolved_name = _resolve_package(cursor, p)
                cursor.execute("""
                    INSERT OR IGNORE INTO offer_packages (offer_id, package_name, package_id)
                    VALUES (?, ?, ?)
                """, (offer_id, resolved_name or p.strip(), pkg_id))

    conn.commit()
    updated = _fetch_offer_with_packages(cursor, offer_id)
    conn.close()

    return updated

@router.delete("/{offer_id}")
def delete_or_deactivate_offer(offer_id: int, hard_delete: bool = Query(False), authorization: Optional[str] = Header(None)):
    """
    Safely deactivates (status = 'INACTIVE') or removes an offer.
    Staff members are strictly prohibited (403).
    """
    user = get_auth_user(authorization)
    role = user.get("role")
    user_branch_id = user.get("branchId")
    user_franchise_id = user.get("franchiseId")

    if role == "Staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission Denied: Staff members cannot delete promotional offers."
        )

    conn = get_connection()
    cursor = conn.cursor()

    existing = _fetch_offer_with_packages(cursor, offer_id)
    if not existing:
        conn.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")

    if role == "Franchise Owner":
        if existing.get("franchise_id") and existing["franchise_id"] != user_franchise_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete offers from another franchise.")
    elif role == "Branch Manager":
        if existing.get("branch_id") and existing["branch_id"] != user_branch_id:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete offers from another branch.")

    if hard_delete:
        cursor.execute("DELETE FROM offer_packages WHERE offer_id = ?", (offer_id,))
        cursor.execute("DELETE FROM offers WHERE offer_id = ?", (offer_id,))
        msg = f"Offer #{offer_id} permanently deleted."
    else:
        cursor.execute("UPDATE offers SET status = 'INACTIVE', updated_at = CURRENT_TIMESTAMP WHERE offer_id = ?", (offer_id,))
        msg = f"Offer #{offer_id} safely deactivated (status=INACTIVE)."

    conn.commit()
    conn.close()

    return {"success": True, "message": msg, "offer_id": offer_id}

@router.post("/validate", response_model=OfferValidateResponse)
def validate_offer(payload: OfferValidateRequest, authorization: Optional[str] = Header(None)):
    """
    Real-time checkout validation engine:
    Validates offer status, active dates, tour package eligibility, minimum spend,
    and calculates net discount and final customer payable amount.
    """
    user = get_auth_user(authorization) if authorization else {}
    conn = get_connection()
    cursor = conn.cursor()

    # Find offer
    if payload.offerId:
        cursor.execute("SELECT * FROM offers WHERE offer_id = ?", (payload.offerId,))
    elif payload.title:
        cursor.execute("SELECT * FROM offers WHERE LOWER(title) = LOWER(?)", (payload.title.strip(),))
    else:
        conn.close()
        return OfferValidateResponse(
            valid=False,
            reason="Either offerId or title must be provided for validation."
        )

    row = cursor.fetchone()
    if not row:
        conn.close()
        return OfferValidateResponse(
            valid=False,
            reason="Offer does not exist."
        )

    offer = dict(row)
    offer_id = offer["offer_id"]

    # 1. Status Check
    if (offer.get("status") or "").upper() != "ACTIVE":
        conn.close()
        return OfferValidateResponse(
            valid=False,
            offerId=offer_id,
            title=offer["title"],
            reason=f"Offer is not active (current status: {offer.get('status')})."
        )

    # 2. Date Boundary Check
    check_date = payload.travelDate or datetime.now().strftime("%Y-%m-%d")
    if check_date < offer["start_date"] or check_date > offer["end_date"]:
        conn.close()
        return OfferValidateResponse(
            valid=False,
            offerId=offer_id,
            title=offer["title"],
            reason=f"Offer is only valid between {offer['start_date']} and {offer['end_date']} (evaluated date: {check_date})."
        )

    # 3. Package Association Check
    cursor.execute("SELECT package_name, package_id FROM offer_packages WHERE offer_id = ?", (offer_id,))
    pkg_rows = cursor.fetchall()
    if pkg_rows:
        mapped_packages = [r["package_name"].lower() for r in pkg_rows if r["package_name"]]
        mapped_ids = [r["package_id"].lower() for r in pkg_rows if r["package_id"]]
        req_pkg = payload.packageName.strip().lower()
        match = (
            any(req_pkg == mp or mp in req_pkg or req_pkg in mp for mp in mapped_packages) or
            any(req_pkg == mi for mi in mapped_ids)
        )
        if not match:
            conn.close()
            return OfferValidateResponse(
                valid=False,
                offerId=offer_id,
                title=offer["title"],
                reason=f"Offer is not applicable to package '{payload.packageName}'."
            )

    # 4. Minimum Booking Amount Check
    min_amount = offer.get("min_booking_amount") or 0.0
    if payload.bookingAmount < min_amount:
        conn.close()
        return OfferValidateResponse(
            valid=False,
            offerId=offer_id,
            title=offer["title"],
            reason=f"Booking amount (₹{payload.bookingAmount:,.2f}) is below minimum requirement of ₹{min_amount:,.2f}."
        )

    # 5. Calculate Discount
    d_type = offer["discount_type"].upper()
    d_val = float(offer["discount_value"])
    calculated_discount = 0.0

    if d_type == "PERCENTAGE":
        raw_disc = (d_val / 100.0) * payload.bookingAmount
        max_cap = offer.get("max_discount_amount")
        if max_cap and max_cap > 0:
            calculated_discount = min(raw_disc, float(max_cap))
        else:
            calculated_discount = raw_disc
    elif d_type == "FIXED":
        calculated_discount = min(d_val, payload.bookingAmount)

    calculated_discount = round(calculated_discount, 2)
    final_amount = round(max(0.0, payload.bookingAmount - calculated_discount), 2)

    conn.close()

    return OfferValidateResponse(
        valid=True,
        offerId=offer_id,
        title=offer["title"],
        discountType=d_type,
        discountValue=d_val,
        calculatedDiscount=calculated_discount,
        finalAmount=final_amount,
        reason=None
    )
