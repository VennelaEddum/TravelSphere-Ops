from datetime import datetime
import json
import re
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Query, status

from database.db_connection import get_connection
from backend.routes_data import get_auth_user
from backend.schemas import (
    PackageCreate,
    PackageUpdate,
    PartnerCreate,
    PartnerUpdate,
    ItineraryCreate,
    ItineraryUpdate,
    ItineraryDayCreate,
)
from backend.services.itinerary_service import (
    create_booking_itinerary_snapshot,
    expected_package_days,
    itinerary_snapshot,
    record_itinerary_change,
)

router = APIRouter(tags=["Module 3 - Packages, Partners & Itineraries"])


def _ensure_mutation_role(user):
    if user.get("role") not in ("Super Admin", "Franchise Owner", "Branch Manager", "Franchise Manager"):
        raise HTTPException(status_code=403, detail="You do not have permission to modify this resource.")


def _ensure_partner_scope(user, partner):
    role = user.get("role")
    if role == "Super Admin":
        return
    if role == "Franchise Owner":
        if not partner.get("franchise_id") or partner.get("franchise_id") != user.get("franchiseId"):
            raise HTTPException(status_code=403, detail="This partner is outside your franchise.")
        return
    if role in ("Branch Manager", "Franchise Manager"):
        if not partner.get("branch_id") or partner.get("branch_id") != user.get("branchId"):
            raise HTTPException(status_code=403, detail="This partner is outside your assigned branch.")
        return
    raise HTTPException(status_code=403, detail="You do not have permission to modify this resource.")


def _ensure_partner_read_scope(user, partner):
    role = user.get("role")
    if role == "Super Admin":
        return
    if role == "Franchise Owner":
        if partner.get("franchise_id") == user.get("franchiseId") or (
            partner.get("franchise_id") is None and partner.get("branch_id") is None
        ):
            return
    elif role in ("Branch Manager", "Franchise Manager"):
        if partner.get("branch_id") in (None, user.get("branchId")) and partner.get("franchise_id") in (None, user.get("franchiseId")):
            return
    elif role == "Staff" and partner.get("branch_id") is None and partner.get("franchise_id") is None:
        return
    raise HTTPException(status_code=403, detail="This partner is outside your authorized scope.")


def _package_row(cursor, package_id):
    cursor.execute("SELECT * FROM tour_packages WHERE package_id = ?", (package_id,))
    row = cursor.fetchone()
    return dict(row) if row else None


def _package_is_global(package):
    return package is not None and package.get("franchise_id") is None and package.get("branch_id") is None


def _package_in_read_scope(user, package):
    """Return True when the user may read a package (and everything derived from it).

    A package with no tenant ownership (franchise_id and branch_id both NULL) is
    part of the shared global catalogue and is visible to every internal role.
    Franchise-scoped packages belong to one franchise; branch-scoped packages
    belong to one branch. Staff can read their assigned branch, their own
    franchise-wide packages, and the shared global catalogue.
    """
    role = user.get("role")
    if role == "Super Admin":
        return True
    if package is None:
        return False
    if _package_is_global(package):
        return True
    if role == "Franchise Owner":
        return package.get("franchise_id") == user.get("franchiseId")
    if role in ("Branch Manager", "Franchise Manager"):
        return (
            package.get("branch_id") == user.get("branchId")
            and package.get("franchise_id") in (None, user.get("franchiseId"))
        )
    if role == "Staff":
        return (
            package.get("branch_id") == user.get("branchId")
            and package.get("franchise_id") in (None, user.get("franchiseId"))
        ) or (
            package.get("branch_id") is None
            and package.get("franchise_id") == user.get("franchiseId")
        )
    return False


def _ensure_package_scope(user, package):
    if not _package_in_read_scope(user, package):
        raise HTTPException(status_code=403, detail="This package is outside your authorized scope.")


def _package_scope_for_itinerary(cursor, itinerary_id):
    """Resolve the tenant ownership of the package an itinerary belongs to."""
    cursor.execute(
        """
        SELECT p.franchise_id AS franchise_id, p.branch_id AS branch_id
        FROM itineraries i
        LEFT JOIN tour_packages p ON p.package_id = i.package_id
        WHERE i.itinerary_id = ?
        """,
        (itinerary_id,),
    )
    row = cursor.fetchone()
    return dict(row) if row else None


def _ensure_itinerary_scope(cursor, itinerary_id, user):
    """Authorize access to an itinerary via its package ownership (404 if missing)."""
    package = _package_scope_for_itinerary(cursor, itinerary_id)
    if package is None:
        raise HTTPException(status_code=404, detail="Itinerary not found.")
    _ensure_package_scope(user, package)


def _validate_itinerary_for_release(cursor, itinerary_id):
    cursor.execute("""
        SELECT i.*, p.duration AS package_duration
        FROM itineraries i JOIN tour_packages p ON p.package_id=i.package_id
        WHERE i.itinerary_id=?
    """, (itinerary_id,))
    itinerary = cursor.fetchone()
    if not itinerary:
        raise HTTPException(status_code=404, detail="Itinerary not found.")
    expected_days = expected_package_days(itinerary["package_duration"])
    if expected_days is not None and itinerary["number_of_days"] != expected_days:
        raise HTTPException(status_code=400, detail=f"Itinerary duration does not match package duration ({expected_days} days).")
    cursor.execute("SELECT * FROM itinerary_days WHERE itinerary_id=? ORDER BY day_number", (itinerary_id,))
    days = [dict(row) for row in cursor.fetchall()]
    day_numbers = [day["day_number"] for day in days]
    required_numbers = list(range(1, itinerary["number_of_days"] + 1))
    if day_numbers != required_numbers:
        missing = sorted(set(required_numbers) - set(day_numbers))
        raise HTTPException(status_code=400, detail=f"Complete every day before release. Missing day(s): {', '.join(map(str, missing))}.")
    for day in days:
        if not (day.get("day_title") or "").strip() or not (day.get("destination") or "").strip() or not (day.get("activities") or "").strip():
            raise HTTPException(status_code=400, detail=f"Day {day['day_number']} requires a title, destination, and activities.")
    return itinerary, days


def _normalize_package(row):
    data = dict(row)
    highlights = data.get("highlights")
    inclusions = data.get("inclusions")
    exclusions = data.get("exclusions")
    data["highlights"] = highlights.split(" | ") if highlights else []
    data["inclusions"] = json.loads(inclusions) if isinstance(inclusions, str) and inclusions.startswith("[") else ([] if not inclusions else [x.strip() for x in inclusions.split(" | ")])
    data["exclusions"] = json.loads(exclusions) if isinstance(exclusions, str) and exclusions.startswith("[") else ([] if not exclusions else [x.strip() for x in exclusions.split(" | ")])
    gallery_images = data.get("gallery_images")
    try:
        data["galleryImages"] = json.loads(gallery_images) if gallery_images else []
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail="A package has invalid stored gallery image data.") from exc
    if not isinstance(data["galleryImages"], list):
        raise HTTPException(status_code=500, detail="A package has invalid stored gallery image data.")
    data["id"] = data["package_id"]
    data["name"] = data.get("name")
    data["code"] = data.get("code")
    data["destination"] = data.get("destination") or data.get("destinations")
    data["price"] = data.get("base_price")
    data["basePrice"] = data.get("base_price")
    data["totalSlots"] = data.get("total_slots") or 0
    data["bookedSlots"] = data.get("booked_slots") or 0
    data["availableSlots"] = data.get("available_slots") or 0
    data["nextDeparture"] = data.get("next_departure")
    data["status"] = data.get("status") or ("Active" if data.get("is_active") else "Seasonal")
    data["duration"] = data.get("duration")
    data["image"] = data.get("image")
    data["termsConditions"] = data.get("terms_conditions")
    data["cancellationPolicy"] = data.get("cancellation_policy")
    data["accommodationCategory"] = data.get("accommodation_category")
    data["mealPlan"] = data.get("meal_plan")
    data["transportationDetails"] = data.get("transportation_details")
    data["minimumGroupSize"] = data.get("minimum_group_size") or 1
    data["maximumGroupSize"] = data.get("maximum_group_size") or 100
    data["createdAt"] = data.get("created_at")
    data["updatedAt"] = data.get("updated_at")
    return data


@router.get("/packages")
def list_packages(
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    authorization: Optional[str] = Header(None),
):
    get_auth_user(authorization)
    conn = get_connection()
    cursor = conn.cursor()
    where, params = [], []
    if search:
        where.append("(LOWER(name) LIKE ? OR LOWER(destination) LIKE ? OR LOWER(code) LIKE ?)")
        value = f"%{search.lower()}%"
        params.extend([value, value, value])
    if category and category != "All":
        where.append("LOWER(category) = LOWER(?)")
        params.append(category)
    if status_filter and status_filter != "All":
        where.append("LOWER(status) = LOWER(?)")
        params.append(status_filter)
    sql = "SELECT * FROM tour_packages"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC"
    cursor.execute(sql, tuple(params))
    records = [_normalize_package(row) for row in cursor.fetchall()]
    conn.close()
    return {"packages": records, "count": len(records)}


@router.get("/packages/stats")
def package_stats(authorization: Optional[str] = Header(None)):
    get_auth_user(authorization)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) AS total, SUM(CASE WHEN status='Active' THEN 1 ELSE 0 END) AS active, SUM(total_slots) AS total_slots, SUM(booked_slots) AS booked_slots, SUM(available_slots) AS available_slots FROM tour_packages")
    row = dict(cursor.fetchone())
    conn.close()
    return {"stats": row}


@router.get("/packages/{package_id}")
def get_package(package_id: str, authorization: Optional[str] = Header(None)):
    get_auth_user(authorization)
    conn = get_connection()
    cursor = conn.cursor()
    row = _package_row(cursor, package_id)
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Package not found.")
    return _normalize_package(row)


@router.delete("/packages/{package_id}")
def delete_package(package_id: str, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE")
    cursor = conn.cursor()
    package = _package_row(cursor, package_id)
    if not package:
        conn.close()
        raise HTTPException(status_code=404, detail="Package not found.")

    cursor.execute(
        "SELECT COUNT(*) AS count FROM bookings WHERE package_id=? OR LOWER(package_name)=LOWER(?)",
        (package_id, package["name"])
    )
    booking_count = cursor.fetchone()["count"]
    cursor.execute("SELECT COUNT(*) AS count FROM itineraries WHERE package_id=?", (package_id,))
    itinerary_count = cursor.fetchone()["count"]
    cursor.execute(
        "SELECT COUNT(*) AS count FROM offer_packages WHERE package_id=? OR LOWER(package_name)=LOWER(?)",
        (package_id, package["name"])
    )
    offer_count = cursor.fetchone()["count"]

    if booking_count or itinerary_count or offer_count:
        conn.close()
        raise HTTPException(
            status_code=409,
            detail=(
                "This package is linked to existing bookings, itineraries, or offers and cannot be deleted. "
                "Set it to Seasonal instead."
            )
        )

    cursor.execute("DELETE FROM tour_packages WHERE package_id=?", (package_id,))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Package deleted."}


@router.post("/packages", status_code=201)
def create_package(payload: PackageCreate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    if payload.bookedSlots > payload.totalSlots:
        raise HTTPException(status_code=400, detail="Booked slots cannot exceed total slots.")
    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE")
    cursor = conn.cursor()
    code = (payload.code or "").strip() or f"PKG-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
    cursor.execute("SELECT 1 FROM tour_packages WHERE LOWER(name)=LOWER(?) OR LOWER(code)=LOWER(?)", (payload.name.strip(), code))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=409, detail="A package with this name or code already exists.")
    package_id = f"PKG-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
    available = payload.totalSlots - payload.bookedSlots
    highlights = " | ".join(payload.highlights or [])
    inclusions = json.dumps(payload.inclusions or [])
    exclusions = json.dumps(payload.exclusions or [])
    cursor.execute("""
        INSERT INTO tour_packages (
            package_id, name, code, category, destinations, destination, base_price,
            ideal_for, highlights, inclusions, exclusions, terms_conditions, cancellation_policy,
            accommodation_category, meal_plan, transportation_details, minimum_group_size,
            maximum_group_size, is_active, status, duration,
            total_slots, booked_slots, available_slots, next_departure, image, gallery_images,
            description, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        package_id, payload.name.strip(), code.strip(), payload.category,
        payload.destination, payload.destination, payload.price,
        payload.description or "", highlights, inclusions, exclusions,
        payload.termsConditions, payload.cancellationPolicy, payload.accommodationCategory,
        payload.mealPlan, payload.transportationDetails, payload.minimumGroupSize,
        payload.maximumGroupSize,
        1 if payload.status == "Active" else 0,
        payload.status or "Active", payload.duration,
        payload.totalSlots, payload.bookedSlots, available,
        payload.nextDeparture or "To be announced", payload.image, json.dumps(payload.galleryImages or []),
        payload.description or "", datetime.now().isoformat(), datetime.now().isoformat()
    ))
    conn.commit()
    row = _package_row(cursor, package_id)
    conn.close()
    return _normalize_package(row)


@router.put("/packages/{package_id}")
def update_package(package_id: str, payload: PackageUpdate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE")
    cursor = conn.cursor()
    existing = _package_row(cursor, package_id)
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Package not found.")
    total = payload.totalSlots if payload.totalSlots is not None else existing["total_slots"]
    booked = existing["booked_slots"] or 0
    if total < booked:
        conn.close()
        raise HTTPException(status_code=400, detail="Total slots cannot be less than booked slots.")
    updates = ["updated_at = ?"]
    params = [datetime.now().isoformat()]
    mapping = [
        ("name", payload.name, "name"),
        ("code", payload.code, "code"),
        ("category", payload.category, "category"),
        ("description", payload.description, "description"),
        ("duration", payload.duration, "duration"),
        ("price", payload.price, "base_price"),
        ("nextDeparture", payload.nextDeparture, "next_departure"),
    ]
    for field_name, value, column in mapping:
        if value is not None:
            updates.append(f"{column} = ?")
            params.append(value.strip() if isinstance(value, str) else value)
    # `destination` is the canonical column; keep the legacy `destinations`
    # column in lock-step so older consumers never read a stale value.
    if payload.destination is not None:
        clean_destination = payload.destination.strip()
        updates.extend(["destination = ?", "destinations = ?"])
        params.extend([clean_destination, clean_destination])
    if payload.name is not None:
        cursor.execute("SELECT 1 FROM tour_packages WHERE LOWER(name)=LOWER(?) AND package_id<>?", (payload.name.strip(), package_id))
        if cursor.fetchone():
            conn.close()
            raise HTTPException(status_code=409, detail="A package with this name already exists.")
    if payload.code is not None:
        cursor.execute("SELECT 1 FROM tour_packages WHERE LOWER(code)=LOWER(?) AND package_id<>?", (payload.code.strip(), package_id))
        if cursor.fetchone():
            conn.close()
            raise HTTPException(status_code=409, detail="A package with this code already exists.")
    minimum_group_size = payload.minimumGroupSize if payload.minimumGroupSize is not None else (existing.get("minimum_group_size") or 1)
    maximum_group_size = payload.maximumGroupSize if payload.maximumGroupSize is not None else (existing.get("maximum_group_size") or 100)
    if minimum_group_size > maximum_group_size:
        conn.close()
        raise HTTPException(status_code=400, detail="Minimum group size cannot exceed maximum group size.")
    if payload.maximumGroupSize is not None:
        cursor.execute(
            "SELECT MAX(pax) AS largest_booking FROM bookings WHERE package_id=? AND LOWER(status)<>'cancelled'",
            (package_id,),
        )
        largest_booking = cursor.fetchone()["largest_booking"] or 0
        if maximum_group_size < largest_booking:
            conn.close()
            raise HTTPException(status_code=409, detail="Maximum group size cannot be less than an existing booking's passenger count.")
    if "image" in payload.model_fields_set:
        updates.append("image = ?")
        params.append(payload.image)
    if "galleryImages" in payload.model_fields_set:
        updates.append("gallery_images = ?")
        params.append(json.dumps(payload.galleryImages or []))
    if payload.status is not None:
        clean = payload.status.strip().title()
        if clean not in ("Active", "Seasonal", "Inactive"):
            conn.close()
            raise HTTPException(status_code=400, detail="Status must be Active, Seasonal, or Inactive.")
        updates.extend(["status = ?", "is_active = ?"])
        params.extend([clean, 1 if clean == "Active" else 0])
    if payload.totalSlots is not None:
        updates.append("total_slots = ?")
        params.append(payload.totalSlots)
        updates.append("available_slots = ?")
        params.append(max(payload.totalSlots - booked, 0))
    if payload.highlights is not None:
        updates.append("highlights = ?")
        params.append(" | ".join(payload.highlights))
    if payload.inclusions is not None:
        updates.append("inclusions = ?")
        params.append(json.dumps(payload.inclusions))
    if payload.exclusions is not None:
        updates.append("exclusions = ?")
        params.append(json.dumps(payload.exclusions))
    package_detail_fields = [
        ("termsConditions", payload.termsConditions, "terms_conditions"),
        ("cancellationPolicy", payload.cancellationPolicy, "cancellation_policy"),
        ("accommodationCategory", payload.accommodationCategory, "accommodation_category"),
        ("mealPlan", payload.mealPlan, "meal_plan"),
        ("transportationDetails", payload.transportationDetails, "transportation_details"),
        ("minimumGroupSize", payload.minimumGroupSize, "minimum_group_size"),
        ("maximumGroupSize", payload.maximumGroupSize, "maximum_group_size"),
    ]
    for _, value, column in package_detail_fields:
        if value is not None:
            updates.append(f"{column} = ?")
            params.append(value.strip() if isinstance(value, str) else value)
    params.append(package_id)
    cursor.execute(f"UPDATE tour_packages SET {', '.join(updates)} WHERE package_id=?", tuple(params))
    conn.commit()
    row = _package_row(cursor, package_id)
    conn.close()
    return _normalize_package(row)


@router.patch("/packages/{package_id}/status")
def set_package_status(package_id: str, status_value: str = Query(..., alias="status"), authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    clean = status_value.strip().title()
    if clean not in ("Active", "Seasonal", "Inactive"):
        raise HTTPException(status_code=400, detail="Status must be Active, Seasonal, or Inactive.")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE tour_packages SET status=?, is_active=?, updated_at=? WHERE package_id=?", (clean, 1 if clean == "Active" else 0, datetime.now().isoformat(), package_id))
    if cursor.rowcount == 0:
        conn.close()
        raise HTTPException(status_code=404, detail="Package not found.")
    conn.commit()
    row = _package_row(cursor, package_id)
    conn.close()
    return _normalize_package(row)


@router.get("/partners")
def list_partners(search: Optional[str] = Query(None), category: Optional[str] = Query(None), contractStatus: Optional[str] = Query(None), authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    conn = get_connection()
    cursor = conn.cursor()
    where, params = [], []
    if user.get("role") == "Franchise Owner":
        where.append("(franchise_id=? OR (franchise_id IS NULL AND branch_id IS NULL))")
        params.append(user.get("franchiseId"))
    elif user.get("role") in ("Branch Manager", "Franchise Manager"):
        where.append("(branch_id=? OR (franchise_id IS NULL AND branch_id IS NULL))")
        params.append(user.get("branchId"))
    elif user.get("role") == "Staff":
        where.append("franchise_id IS NULL AND branch_id IS NULL")
    if search:
        where.append("(LOWER(name) LIKE ? OR LOWER(location) LIKE ? OR LOWER(contact_person) LIKE ?)")
        value = f"%{search.lower()}%"
        params.extend([value, value, value])
    if category and category != "All":
        where.append("LOWER(category)=LOWER(?)")
        params.append(category)
    if contractStatus and contractStatus != "All":
        where.append("LOWER(contract_status)=LOWER(?)")
        params.append(contractStatus)
    sql = "SELECT * FROM travel_partners"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC"
    cursor.execute(sql, tuple(params))
    records = []
    for row in cursor.fetchall():
        p = dict(row)
        p["id"] = p["partner_id"]
        p["name"] = p["name"]
        p["contactPerson"] = p["contact_person"]
        p["commissionRate"] = p["commission_label"] or f"{p['commission_rate']:.1f}%"
        p["contractStatus"] = p["contract_status"]
        p["contractExpiry"] = p["contract_expiry"]
        p["tripsHandled"] = p["trips_handled"]
        p["rating"] = p["rating"]
        records.append(p)
    conn.close()
    return {"partners": records, "count": len(records)}


@router.get("/partners/stats")
def partner_stats(authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    conn = get_connection()
    cursor = conn.cursor()
    where, params = "", []
    if user.get("role") == "Franchise Owner":
        where = " WHERE franchise_id=? OR (franchise_id IS NULL AND branch_id IS NULL)"
        params.append(user.get("franchiseId"))
    elif user.get("role") in ("Branch Manager", "Franchise Manager"):
        where = " WHERE branch_id=? OR (franchise_id IS NULL AND branch_id IS NULL)"
        params.append(user.get("branchId"))
    elif user.get("role") == "Staff":
        where = " WHERE franchise_id IS NULL AND branch_id IS NULL"
    cursor.execute("SELECT COUNT(*) total, SUM(CASE WHEN LOWER(contract_status)= 'active' THEN 1 ELSE 0 END) active, SUM(CASE WHEN LOWER(contract_status) LIKE '%pending%' THEN 1 ELSE 0 END) pending FROM travel_partners" + where, tuple(params))
    stats = dict(cursor.fetchone())
    conn.close()
    return {"stats": stats}


@router.get("/partners/{partner_id}")
def get_partner(partner_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM travel_partners WHERE partner_id=?", (partner_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Partner not found.")
    p = dict(row)
    _ensure_partner_read_scope(user, p)
    p["id"] = p["partner_id"]
    p["contactPerson"] = p["contact_person"]
    p["commissionRate"] = p["commission_label"] or f"{p['commission_rate']:.1f}%"
    p["contractStatus"] = p["contract_status"]
    p["contractExpiry"] = p["contract_expiry"]
    return p


@router.post("/partners", status_code=201)
def create_partner(payload: PartnerCreate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    if payload.phone:
        digits = re.sub(r"\D", "", payload.phone)
        if len(digits) < 7:
            raise HTTPException(status_code=400, detail="Phone number is invalid.")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM travel_partners WHERE LOWER(name)=LOWER(?)", (payload.name.strip(),))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=409, detail="A partner with this name already exists.")
    branch_id = payload.branchId or user.get("branchId")
    franchise_id = payload.franchiseId or user.get("franchiseId")
    if user.get("role") in ("Branch Manager", "Franchise Manager") and branch_id != user.get("branchId"):
        conn.close()
        raise HTTPException(status_code=403, detail="Branch Managers can only register partners for their assigned branch.")
    if user.get("role") == "Franchise Owner" and franchise_id != user.get("franchiseId"):
        conn.close()
        raise HTTPException(status_code=403, detail="Franchise Owners can only register partners for their franchise.")
    if branch_id:
        cursor.execute("SELECT franchise_id FROM branches WHERE branch_id=?", (branch_id,))
        branch_row = cursor.fetchone()
        if not branch_row:
            conn.close()
            raise HTTPException(status_code=400, detail="Selected partner branch does not exist.")
        if franchise_id and branch_row["franchise_id"] != franchise_id:
            conn.close()
            raise HTTPException(status_code=403, detail="Selected partner branch is outside the specified franchise.")
        franchise_id = franchise_id or branch_row["franchise_id"]
    now = datetime.now().isoformat()
    cursor.execute("""
        INSERT INTO travel_partners (
            name, category, location, contact_person, email, phone, commission_rate,
            commission_label, contract_status, contract_expiry, rating, trips_handled,
            is_active, franchise_id, branch_id, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
    """, (
        payload.name.strip(), payload.category.strip(), payload.location,
        payload.contactPerson, payload.email, payload.phone, payload.commissionRate,
        payload.commissionLabel, payload.contractStatus or "Active", payload.contractExpiry,
        payload.rating or 0, payload.tripsHandled or 0, franchise_id, branch_id, now, now
    ))
    partner_id = cursor.lastrowid
    conn.commit()
    cursor.execute("SELECT * FROM travel_partners WHERE partner_id=?", (partner_id,))
    p = dict(cursor.fetchone())
    conn.close()
    p["id"] = p["partner_id"]
    p["contactPerson"] = p["contact_person"]
    p["commissionRate"] = p["commission_label"] or f"{p['commission_rate']:.1f}%"
    p["contractStatus"] = p["contract_status"]
    p["contractExpiry"] = p["contract_expiry"]
    return p


@router.put("/partners/{partner_id}")
def update_partner(partner_id: int, payload: PartnerUpdate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM travel_partners WHERE partner_id=?", (partner_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Partner not found.")
    try:
        _ensure_partner_scope(user, dict(existing))
    except HTTPException:
        conn.close()
        raise
    if payload.name is not None:
        cursor.execute("SELECT 1 FROM travel_partners WHERE LOWER(name)=LOWER(?) AND partner_id<>?", (payload.name.strip(), partner_id))
        if cursor.fetchone():
            conn.close()
            raise HTTPException(status_code=409, detail="A partner with this name already exists.")
    if payload.contractStatus is not None and payload.contractStatus not in ("Active", "Pending Renewal", "Inactive"):
        conn.close()
        raise HTTPException(status_code=400, detail="Contract status must be Active, Pending Renewal, or Inactive.")
    updates, params = [], []
    mapping = [
        ("name", payload.name, "name"), ("category", payload.category, "category"),
        ("location", payload.location, "location"), ("contactPerson", payload.contactPerson, "contact_person"),
        ("email", payload.email, "email"), ("phone", payload.phone, "phone"),
        ("commissionLabel", payload.commissionLabel, "commission_label"),
        ("contractStatus", payload.contractStatus, "contract_status"),
        ("contractExpiry", payload.contractExpiry, "contract_expiry"),
        ("rating", payload.rating, "rating"), ("tripsHandled", payload.tripsHandled, "trips_handled"),
    ]
    for _, value, column in mapping:
        if value is not None:
            updates.append(f"{column}=?")
            params.append(value)
    if payload.commissionRate is not None:
        updates.append("commission_rate=?")
        params.append(payload.commissionRate)
    if payload.isActive is not None:
        updates.append("is_active=?")
        params.append(1 if payload.isActive else 0)
    elif payload.contractStatus is not None:
        updates.append("is_active=?")
        params.append(0 if payload.contractStatus == "Inactive" else 1)
    updates.append("updated_at=?")
    params.append(datetime.now().isoformat())
    params.append(partner_id)
    cursor.execute(f"UPDATE travel_partners SET {', '.join(updates)} WHERE partner_id=?", tuple(params))
    conn.commit()
    cursor.execute("SELECT * FROM travel_partners WHERE partner_id=?", (partner_id,))
    p = dict(cursor.fetchone())
    conn.close()
    p["id"] = p["partner_id"]
    p["contactPerson"] = p["contact_person"]
    p["commissionRate"] = p["commission_label"] or f"{p['commission_rate']:.1f}%"
    p["contractStatus"] = p["contract_status"]
    p["contractExpiry"] = p["contract_expiry"]
    return p


@router.patch("/partners/{partner_id}/status")
def set_partner_status(partner_id: int, active: bool = Query(...), authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM travel_partners WHERE partner_id=?", (partner_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Partner not found.")
    try:
        _ensure_partner_scope(user, dict(row))
    except HTTPException:
        conn.close()
        raise
    contract_status = "Active" if active else "Inactive"
    cursor.execute(
        "UPDATE travel_partners SET is_active=?, contract_status=?, updated_at=? WHERE partner_id=?",
        (1 if active else 0, contract_status, datetime.now().isoformat(), partner_id)
    )
    conn.commit()
    cursor.execute("SELECT * FROM travel_partners WHERE partner_id=?", (partner_id,))
    partner = dict(cursor.fetchone())
    conn.close()
    partner["id"] = partner["partner_id"]
    partner["contactPerson"] = partner["contact_person"]
    partner["commissionRate"] = partner["commission_label"] or f"{partner['commission_rate']:.1f}%"
    partner["contractStatus"] = partner["contract_status"]
    partner["contractExpiry"] = partner["contract_expiry"]
    return partner


@router.delete("/partners/{partner_id}")
def delete_partner(partner_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM travel_partners WHERE partner_id=?", (partner_id,))
    partner = cursor.fetchone()
    if not partner:
        conn.close()
        raise HTTPException(status_code=404, detail="Partner not found.")
    try:
        _ensure_partner_scope(user, dict(partner))
    except HTTPException:
        conn.close()
        raise
    cursor.execute("DELETE FROM travel_partners WHERE partner_id=?", (partner_id,))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Travel partner deleted."}


@router.get("/itineraries")
def list_itineraries(packageId: Optional[str] = Query(None), authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    if user.get("role") not in ("Super Admin", "Franchise Owner", "Branch Manager", "Franchise Manager", "Staff"):
        raise HTTPException(status_code=403, detail="You do not have permission to view package itineraries.")
    conn = get_connection()
    cursor = conn.cursor()
    if packageId:
        package = _package_row(cursor, packageId)
        if not package:
            conn.close()
            raise HTTPException(status_code=404, detail="Package not found.")
        # Cross-tenant filter must be rejected explicitly instead of silently
        # returning an empty (200) result.
        _ensure_package_scope(user, package)
        cursor.execute("SELECT * FROM itineraries WHERE package_id=? ORDER BY itinerary_id DESC", (packageId,))
        records = [dict(row) for row in cursor.fetchall()]
    else:
        cursor.execute("""
            SELECT i.*, p.franchise_id AS pkg_franchise_id, p.branch_id AS pkg_branch_id
            FROM itineraries i
            LEFT JOIN tour_packages p ON p.package_id = i.package_id
            ORDER BY i.itinerary_id DESC
        """)
        records = []
        for row in cursor.fetchall():
            data = dict(row)
            package = {"franchise_id": data.pop("pkg_franchise_id"), "branch_id": data.pop("pkg_branch_id")}
            if _package_in_read_scope(user, package):
                records.append(data)
    conn.close()
    return {"itineraries": records, "count": len(records)}


@router.get("/itineraries/{itinerary_id}")
def get_itinerary(itinerary_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    if user.get("role") not in ("Super Admin", "Franchise Owner", "Branch Manager", "Franchise Manager", "Staff"):
        raise HTTPException(status_code=403, detail="You do not have permission to view package itineraries.")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM itineraries WHERE itinerary_id=?", (itinerary_id,))
    itinerary = cursor.fetchone()
    if not itinerary:
        conn.close()
        raise HTTPException(status_code=404, detail="Itinerary not found.")
    try:
        _ensure_itinerary_scope(cursor, itinerary_id, user)
    except HTTPException:
        conn.close()
        raise
    data = dict(itinerary)
    cursor.execute("SELECT * FROM itinerary_days WHERE itinerary_id=? ORDER BY day_number", (itinerary_id,))
    data["days"] = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return data


@router.post("/itineraries", status_code=201)
def create_itinerary(payload: ItineraryCreate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tour_packages WHERE package_id=?", (payload.packageId,))
    package = cursor.fetchone()
    if not package:
        conn.close()
        raise HTTPException(status_code=404, detail="Package not found.")
    try:
        _ensure_package_scope(user, dict(package))
    except HTTPException:
        conn.close()
        raise
    expected_days = expected_package_days(package["duration"])
    if expected_days is not None and payload.numberOfDays != expected_days:
        conn.close()
        raise HTTPException(status_code=400, detail=f"Itinerary must be {expected_days} days to match this package duration.")
    cursor.execute("SELECT 1 FROM itineraries WHERE package_id=?", (payload.packageId,))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=409, detail="An itinerary already exists for this package.")
    if payload.days:
        numbers = [day.dayNumber for day in payload.days]
        if len(numbers) != len(set(numbers)):
            conn.close()
            raise HTTPException(status_code=400, detail="Duplicate day numbers are not allowed.")
        if max(numbers) > payload.numberOfDays:
            conn.close()
            raise HTTPException(status_code=400, detail="A day number exceeds the itinerary duration.")
    now = datetime.now().isoformat()
    cursor.execute(
        "INSERT INTO itineraries (package_id,title,description,number_of_days,status,version,created_at,updated_at) VALUES (?,?,?,?, 'Draft',0,?,?)",
        (payload.packageId, payload.title.strip(), payload.description, payload.numberOfDays, now, now),
    )
    itinerary_id = cursor.lastrowid
    record_itinerary_change(cursor, itinerary_id, user, "Created", None, {"title": payload.title.strip(), "numberOfDays": payload.numberOfDays})
    for day in payload.days or []:
        cursor.execute(
            """INSERT INTO itinerary_days
            (itinerary_id,day_number,day_title,destination,activities,sightseeing,breakfast,lunch,dinner,accommodation,additional_notes,departure_time,departure_location,arrival_location,transport,guide_contact,emergency_contact,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (itinerary_id, day.dayNumber, day.dayTitle, day.destination, day.activities, day.sightseeing, day.breakfast, day.lunch, day.dinner, day.accommodation, day.additionalNotes, day.departureTime, day.departureLocation, day.arrivalLocation, day.transport, day.guideContact, day.emergencyContact, now, now),
        )
    conn.commit()
    cursor.execute("SELECT * FROM itineraries WHERE itinerary_id=?", (itinerary_id,))
    data = dict(cursor.fetchone())
    cursor.execute("SELECT * FROM itinerary_days WHERE itinerary_id=? ORDER BY day_number", (itinerary_id,))
    data["days"] = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return data


@router.put("/itineraries/{itinerary_id}")
def update_itinerary(itinerary_id: int, payload: ItineraryUpdate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM itineraries WHERE itinerary_id=?", (itinerary_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Itinerary not found.")
    try:
        _ensure_itinerary_scope(cursor, itinerary_id, user)
    except HTTPException:
        conn.close()
        raise
    if payload.numberOfDays is not None:
        cursor.execute("""
            SELECT p.duration FROM itineraries i JOIN tour_packages p ON p.package_id=i.package_id
            WHERE i.itinerary_id=?
        """, (itinerary_id,))
        package = cursor.fetchone()
        expected_days = expected_package_days(package["duration"]) if package else None
        if expected_days is not None and payload.numberOfDays != expected_days:
            conn.close()
            raise HTTPException(status_code=400, detail=f"Itinerary must be {expected_days} days to match this package duration.")
        cursor.execute("SELECT MAX(day_number) AS max_day FROM itinerary_days WHERE itinerary_id=?", (itinerary_id,))
        max_day = cursor.fetchone()["max_day"] or 0
        if payload.numberOfDays < max_day:
            conn.close()
            raise HTTPException(status_code=400, detail="Itinerary duration cannot be shorter than its highest existing day.")
    old_value = dict(existing)
    updates, params = [], []
    if payload.title is not None:
        updates.append("title=?"); params.append(payload.title.strip())
    if payload.description is not None:
        updates.append("description=?"); params.append(payload.description)
    if payload.numberOfDays is not None:
        updates.append("number_of_days=?"); params.append(payload.numberOfDays)
    updates.append("status='Draft'")
    updates.append("updated_at=?"); params.append(datetime.now().isoformat())
    params.append(itinerary_id)
    cursor.execute(f"UPDATE itineraries SET {', '.join(updates)} WHERE itinerary_id=?", tuple(params))
    record_itinerary_change(cursor, itinerary_id, user, "Updated", old_value, payload.model_dump(exclude_unset=True))
    conn.commit()
    cursor.execute("SELECT * FROM itineraries WHERE itinerary_id=?", (itinerary_id,))
    data = dict(cursor.fetchone())
    cursor.execute("SELECT * FROM itinerary_days WHERE itinerary_id=? ORDER BY day_number", (itinerary_id,))
    data["days"] = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return data


@router.post("/itineraries/{itinerary_id}/days", status_code=201)
def add_itinerary_day(itinerary_id: int, payload: ItineraryDayCreate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM itineraries WHERE itinerary_id=?", (itinerary_id,))
    itinerary = cursor.fetchone()
    if not itinerary:
        conn.close()
        raise HTTPException(status_code=404, detail="Itinerary not found.")
    try:
        _ensure_itinerary_scope(cursor, itinerary_id, user)
    except HTTPException:
        conn.close()
        raise
    if payload.dayNumber > itinerary["number_of_days"]:
        conn.close()
        raise HTTPException(status_code=400, detail="Day number exceeds the itinerary duration.")
    cursor.execute("SELECT 1 FROM itinerary_days WHERE itinerary_id=? AND day_number=?", (itinerary_id, payload.dayNumber))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=409, detail="This day number already exists.")
    now = datetime.now().isoformat()
    cursor.execute(
        """INSERT INTO itinerary_days
        (itinerary_id,day_number,day_title,destination,activities,sightseeing,breakfast,lunch,dinner,accommodation,additional_notes,departure_time,departure_location,arrival_location,transport,guide_contact,emergency_contact,created_at,updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (itinerary_id, payload.dayNumber, payload.dayTitle, payload.destination, payload.activities, payload.sightseeing, payload.breakfast, payload.lunch, payload.dinner, payload.accommodation, payload.additionalNotes, payload.departureTime, payload.departureLocation, payload.arrivalLocation, payload.transport, payload.guideContact, payload.emergencyContact, now, now),
    )
    day_id = cursor.lastrowid
    cursor.execute("UPDATE itineraries SET status='Draft', updated_at=? WHERE itinerary_id=?", (now, itinerary_id))
    record_itinerary_change(cursor, itinerary_id, user, "Day Added", None, payload.model_dump())
    conn.commit()
    cursor.execute("SELECT * FROM itinerary_days WHERE day_id=?", (day_id,))
    day = dict(cursor.fetchone())
    conn.close()
    return day


@router.put("/itinerary-days/{day_id}")
def update_itinerary_day(day_id: int, payload: ItineraryDayCreate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT d.*, i.number_of_days FROM itinerary_days d JOIN itineraries i ON i.itinerary_id=d.itinerary_id WHERE d.day_id=?", (day_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Itinerary day not found.")
    try:
        _ensure_itinerary_scope(cursor, existing["itinerary_id"], user)
    except HTTPException:
        conn.close()
        raise
    if payload.dayNumber > existing["number_of_days"]:
        conn.close()
        raise HTTPException(status_code=400, detail="Day number exceeds the itinerary duration.")
    cursor.execute("SELECT 1 FROM itinerary_days WHERE itinerary_id=? AND day_number=? AND day_id<>?", (existing["itinerary_id"], payload.dayNumber, day_id))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=409, detail="This day number already exists.")
    cursor.execute(
        """UPDATE itinerary_days SET day_number=?,day_title=?,destination=?,activities=?,sightseeing=?,
        breakfast=?,lunch=?,dinner=?,accommodation=?,additional_notes=?,departure_time=?,departure_location=?,
        arrival_location=?,transport=?,guide_contact=?,emergency_contact=?,updated_at=? WHERE day_id=?""",
        (payload.dayNumber, payload.dayTitle, payload.destination, payload.activities, payload.sightseeing,
         payload.breakfast, payload.lunch, payload.dinner, payload.accommodation, payload.additionalNotes,
         payload.departureTime, payload.departureLocation, payload.arrivalLocation, payload.transport,
         payload.guideContact, payload.emergencyContact,
         datetime.now().isoformat(), day_id),
    )
    cursor.execute("UPDATE itineraries SET status='Draft', updated_at=? WHERE itinerary_id=?", (datetime.now().isoformat(), existing["itinerary_id"]))
    record_itinerary_change(cursor, existing["itinerary_id"], user, "Day Updated", dict(existing), payload.model_dump())
    conn.commit()
    cursor.execute("SELECT * FROM itinerary_days WHERE day_id=?", (day_id,))
    day = dict(cursor.fetchone())
    conn.close()
    return day


@router.delete("/itinerary-days/{day_id}", status_code=200)
def delete_itinerary_day(day_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM itinerary_days WHERE day_id=?", (day_id,))
    old_day = cursor.fetchone()
    if not old_day:
        conn.close()
        raise HTTPException(status_code=404, detail="Itinerary day not found.")
    try:
        _ensure_itinerary_scope(cursor, old_day["itinerary_id"], user)
    except HTTPException:
        conn.close()
        raise
    cursor.execute("DELETE FROM itinerary_days WHERE day_id=?", (day_id,))
    cursor.execute("UPDATE itineraries SET status='Draft', updated_at=? WHERE itinerary_id=?", (datetime.now().isoformat(), old_day["itinerary_id"]))
    record_itinerary_change(cursor, old_day["itinerary_id"], user, "Day Deleted", dict(old_day), None)
    conn.commit()
    conn.close()
    return {"success": True, "message": "Itinerary day removed."}


@router.post("/itineraries/{itinerary_id}/ready")
def mark_itinerary_ready(itinerary_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE")
    cursor = conn.cursor()
    try:
        _ensure_itinerary_scope(cursor, itinerary_id, user)
        itinerary, _ = _validate_itinerary_for_release(cursor, itinerary_id)
    except HTTPException:
        conn.close()
        raise
    old_status = itinerary["status"]
    cursor.execute("UPDATE itineraries SET status='Ready', updated_at=? WHERE itinerary_id=?", (datetime.now().isoformat(), itinerary_id))
    record_itinerary_change(cursor, itinerary_id, user, "Marked Ready", {"status": old_status}, {"status": "Ready"})
    conn.commit()
    conn.close()
    return {"success": True, "status": "Ready"}


@router.post("/itineraries/{itinerary_id}/publish")
def publish_itinerary(itinerary_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE")
    cursor = conn.cursor()
    try:
        _ensure_itinerary_scope(cursor, itinerary_id, user)
        itinerary, _ = _validate_itinerary_for_release(cursor, itinerary_id)
    except HTTPException:
        conn.close()
        raise
    if itinerary["status"] != "Ready":
        conn.close()
        raise HTTPException(status_code=409, detail="Mark the complete itinerary as Ready before publishing.")

    version = int(itinerary["version"] or 0) + 1
    now = datetime.now().isoformat()
    cursor.execute("""
        UPDATE itineraries SET status='Published', version=?, published_at=?, updated_at=?
        WHERE itinerary_id=?
    """, (version, now, now, itinerary_id))
    record_itinerary_change(cursor, itinerary_id, user, "Published", {"status": itinerary["status"], "version": itinerary["version"]}, {"status": "Published", "version": version})
    snapshot = itinerary_snapshot(cursor, itinerary_id)
    cursor.execute("""
        INSERT INTO itinerary_versions (itinerary_id, version, snapshot_json, published_by, published_by_name, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        itinerary_id, version, json.dumps(snapshot, ensure_ascii=True), user.get("userId"),
        user.get("name") or user.get("full_name") or user.get("sub") or user.get("role"), now
    ))
    cursor.execute("SELECT booking_id FROM bookings WHERE package_id=? AND status='Confirmed' ORDER BY booking_id", (itinerary["package_id"],))
    booking_ids = [row["booking_id"] for row in cursor.fetchall()]
    snapshotted_count = 0
    for booking_id in booking_ids:
        cursor.execute("""
            INSERT OR IGNORE INTO booking_itinerary_snapshots (booking_id, itinerary_id, version, snapshot_json)
            VALUES (?, ?, ?, ?)
        """, (booking_id, itinerary_id, version, json.dumps(snapshot, ensure_ascii=True)))
        snapshotted_count += cursor.rowcount
        cursor.execute("""
            SELECT snapshot_id FROM booking_itinerary_snapshots
            WHERE booking_id=? AND version=?
        """, (booking_id, version))
        snap = cursor.fetchone()
        if snap:
            cursor.execute("""
                UPDATE bookings SET itinerary_snapshot_id=?
                WHERE booking_id=? AND status='Confirmed'
            """, (snap["snapshot_id"], booking_id))
    conn.commit()
    conn.close()
    return {"success": True, "status": "Published", "version": version, "snapshottedBookings": snapshotted_count}


@router.get("/itineraries/{itinerary_id}/history")
def get_itinerary_history(itinerary_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    if user.get("role") not in ("Super Admin", "Franchise Owner", "Branch Manager", "Franchise Manager"):
        raise HTTPException(status_code=403, detail="You do not have permission to view itinerary history.")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM itineraries WHERE itinerary_id=?", (itinerary_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Itinerary not found.")
    try:
        _ensure_itinerary_scope(cursor, itinerary_id, user)
    except HTTPException:
        conn.close()
        raise
    cursor.execute("SELECT * FROM itinerary_change_history WHERE itinerary_id=? ORDER BY history_id DESC", (itinerary_id,))
    history = [dict(row) for row in cursor.fetchall()]
    cursor.execute("SELECT version, snapshot_json, published_by_name, created_at FROM itinerary_versions WHERE itinerary_id=? ORDER BY version DESC", (itinerary_id,))
    versions = []
    for row in cursor.fetchall():
        version = dict(row)
        version["snapshot"] = json.loads(version.pop("snapshot_json"))
        versions.append(version)
    conn.close()
    return {"history": history, "versions": versions}


@router.delete("/itineraries/{itinerary_id}")
def delete_itinerary(itinerary_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    _ensure_mutation_role(user)
    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE")
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM itineraries WHERE itinerary_id=?", (itinerary_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Itinerary not found.")
    try:
        _ensure_itinerary_scope(cursor, itinerary_id, user)
    except HTTPException:
        conn.close()
        raise
    cursor.execute("SELECT COUNT(*) AS count FROM booking_itinerary_snapshots WHERE itinerary_id=?", (itinerary_id,))
    if cursor.fetchone()["count"]:
        conn.close()
        raise HTTPException(
            status_code=409,
            detail="This itinerary has been shared with bookings and cannot be deleted. Edit it to publish a new version instead.",
        )
    cursor.execute("DELETE FROM itineraries WHERE itinerary_id=?", (itinerary_id,))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Itinerary deleted."}
