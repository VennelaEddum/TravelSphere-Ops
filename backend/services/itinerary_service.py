import json
import re
from datetime import datetime


def expected_package_days(duration):
    match = re.search(r"\b(\d+)\s*days?\b", str(duration or ""), re.IGNORECASE)
    return int(match.group(1)) if match else None


def itinerary_snapshot(cursor, itinerary_id):
    cursor.execute("""
        SELECT i.itinerary_id, i.package_id, i.title, i.description, i.number_of_days,
               i.version, i.published_at, p.name AS package_name, p.duration AS package_duration
        FROM itineraries i
        JOIN tour_packages p ON p.package_id=i.package_id
        WHERE i.itinerary_id=?
    """, (itinerary_id,))
    itinerary = cursor.fetchone()
    if not itinerary:
        return None
    data = dict(itinerary)
    cursor.execute("""
        SELECT day_number, day_title, destination, activities, sightseeing,
               breakfast, lunch, dinner, accommodation, additional_notes,
               departure_time, departure_location, arrival_location, transport,
               guide_contact, emergency_contact
        FROM itinerary_days WHERE itinerary_id=? ORDER BY day_number
    """, (itinerary_id,))
    data["days"] = [dict(row) for row in cursor.fetchall()]
    return data


def create_booking_itinerary_snapshot(cursor, booking_id, package_id):
    cursor.execute("SELECT status FROM bookings WHERE booking_id=?", (booking_id,))
    booking = cursor.fetchone()
    if not booking or str(booking["status"]).lower() != "confirmed":
        return None
    cursor.execute("""
        SELECT itinerary_id, version FROM itineraries
        WHERE package_id=? AND status='Published'
    """, (package_id,))
    itinerary = cursor.fetchone()
    if not itinerary:
        return None
    data = itinerary_snapshot(cursor, itinerary["itinerary_id"])
    cursor.execute("""
        INSERT OR IGNORE INTO booking_itinerary_snapshots (
            booking_id, itinerary_id, version, snapshot_json
        ) VALUES (?, ?, ?, ?)
    """, (booking_id, itinerary["itinerary_id"], itinerary["version"], json.dumps(data)))
    cursor.execute("""
        SELECT snapshot_id FROM booking_itinerary_snapshots
        WHERE booking_id=? AND version=?
    """, (booking_id, itinerary["version"]))
    snapshot = cursor.fetchone()
    if snapshot:
        cursor.execute("UPDATE bookings SET itinerary_snapshot_id=? WHERE booking_id=?", (snapshot["snapshot_id"], booking_id))
        return snapshot["snapshot_id"]
    return None


def record_itinerary_change(cursor, itinerary_id, user, action, old_value=None, new_value=None):
    cursor.execute("""
        INSERT INTO itinerary_change_history (
            itinerary_id, actor_id, actor_name, action, old_value, new_value, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        itinerary_id,
        user.get("userId"),
        user.get("name") or user.get("full_name") or user.get("sub") or user.get("role"),
        action,
        json.dumps(old_value, ensure_ascii=True) if old_value is not None else None,
        json.dumps(new_value, ensure_ascii=True) if new_value is not None else None,
        datetime.now().isoformat(),
    ))
