import os
import sys
import json

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from database.db_connection import get_connection


def migrate_module3():
    conn = get_connection()
    cursor = conn.cursor()

    package_cols = {row[1] for row in cursor.execute("PRAGMA table_info(tour_packages)").fetchall()}
    additions = {
        "code": "TEXT",
        "destination": "TEXT",
        "duration": "TEXT",
        "total_slots": "INTEGER DEFAULT 0",
        "booked_slots": "INTEGER DEFAULT 0",
        "available_slots": "INTEGER DEFAULT 0",
        "status": "TEXT DEFAULT 'Active'",
        "next_departure": "TEXT",
        "image": "TEXT",
        "description": "TEXT",
        "inclusions": "TEXT",
        "exclusions": "TEXT NOT NULL DEFAULT '[]'",
        "terms_conditions": "TEXT",
        "cancellation_policy": "TEXT",
        "accommodation_category": "TEXT",
        "meal_plan": "TEXT",
        "transportation_details": "TEXT",
        "minimum_group_size": "INTEGER NOT NULL DEFAULT 1",
        "maximum_group_size": "INTEGER NOT NULL DEFAULT 100",
        "updated_at": "TIMESTAMP",
        # Tenant ownership. NULL/NULL means the package is part of the shared
        # global catalogue and is visible to every internal role.
        "franchise_id": "INTEGER",
        "branch_id": "INTEGER",
    }
    for column, column_type in additions.items():
        if column not in package_cols:
            cursor.execute(f"ALTER TABLE tour_packages ADD COLUMN {column} {column_type}")
    if "gallery_images" not in package_cols:
        cursor.execute("ALTER TABLE tour_packages ADD COLUMN gallery_images TEXT NOT NULL DEFAULT '[]'")

    cursor.execute("""
        UPDATE tour_packages
        SET code = COALESCE(code, 'PKG-' || package_id),
            destination = COALESCE(destination, destinations, 'Destination TBD'),
            duration = COALESCE(duration, '5 Days / 4 Nights'),
            total_slots = CASE WHEN total_slots IS NULL OR total_slots < 0 THEN 30 ELSE total_slots END,
            booked_slots = CASE WHEN booked_slots IS NULL OR booked_slots < 0 THEN 0 ELSE booked_slots END,
            status = COALESCE(status, CASE WHEN is_active = 1 THEN 'Active' ELSE 'Seasonal' END),
            next_departure = COALESCE(next_departure, 'To be announced'),
            description = COALESCE(description, ideal_for, ''),
            updated_at = COALESCE(updated_at, created_at)
    """)
    cursor.execute("UPDATE tour_packages SET available_slots = MAX(total_slots - booked_slots, 0)")
    cursor.execute("""
        UPDATE tour_packages
        SET total_slots = 30,
            available_slots = 30,
            booked_slots = 0
        WHERE total_slots = 0
    """)

    package_images = {
        "PKG-01": "https://images.unsplash.com/photo-1626621341517-bbf3d9990a23?w=600&auto=format&fit=crop&q=80",
        "PKG-02": "https://images.unsplash.com/photo-1602216056096-3b40cc0c9944?w=600&auto=format&fit=crop&q=80",
        "PKG-03": "https://images.unsplash.com/photo-1566837945700-30057527ade0?w=600&auto=format&fit=crop&q=80",
        "PKG-04": "https://images.unsplash.com/photo-1512343879784-a960bf40e7f2?w=600&auto=format&fit=crop&q=80",
        "PKG-05": "https://images.unsplash.com/photo-1477587458883-47145ed94245?w=600&auto=format&fit=crop&q=80",
        "PKG-06": "https://images.unsplash.com/photo-1589182373726-e4f658ab50f0?w=600&auto=format&fit=crop&q=80",
    }
    for package_id, image_url in package_images.items():
        cursor.execute(
            "UPDATE tour_packages SET image = ? WHERE package_id = ? AND (image IS NULL OR TRIM(image) = '')",
            (image_url, package_id)
        )

    additional_packages = [
        ("PKG-07", "Golden Triangle Heritage Circuit", "Golden Triangle", "India", 62500, "6 Days / 5 Nights", 30, "Delhi, Agra and Jaipur heritage tour with guided monument visits.", "https://images.unsplash.com/photo-1564507592333-c60657eea523?w=600&auto=format&fit=crop&q=80", "Delhi Red Fort | Taj Mahal sunrise | Jaipur Amber Fort", ["4-star hotels", "Daily breakfast", "AC transfers", "Local guide"]),
        ("PKG-08", "Ranthambore Wildlife Safari", "Wildlife & Safaris", "Rajasthan", 48500, "4 Days / 3 Nights", 24, "Wildlife safari experience with park permits and naturalist-guided excursions.", "https://images.unsplash.com/photo-1561731216-c3a4d99437d5?w=600&auto=format&fit=crop&q=80", "Tiger reserve safari | Naturalist guide | Ranthambore Fort", ["Resort stay", "Breakfast and dinner", "Two shared safaris", "Park transfers"]),
        ("PKG-09", "Varanasi Spiritual & Ganga Aarti", "Pilgrimage & Spiritual", "Uttar Pradesh", 28500, "4 Days / 3 Nights", 30, "Explore Varanasi ghats, temples and the evening Ganga Aarti with a local guide.", "https://images.unsplash.com/photo-1561361513-2d000a50f0dc?w=600&auto=format&fit=crop&q=80", "Sunrise boat ride | Ganga Aarti | Sarnath visit", ["Heritage hotel", "Breakfast", "Boat ride", "Airport transfers"]),
        ("PKG-10", "Ladakh High Pass Adventure", "Adventure & Trekking", "Ladakh", 89500, "8 Days / 7 Nights", 20, "High-altitude Ladakh circuit through Leh, Nubra Valley and Pangong Lake.", "https://images.unsplash.com/photo-1581793745862-99fde7fa73d2?w=600&auto=format&fit=crop&q=80", "Khardung La | Nubra Valley | Pangong Lake", ["Leh hotel and camps", "Breakfast and dinner", "Inner-line permits", "Oxygen support vehicle"]),
        ("PKG-11", "Hampi Heritage Explorer", "Culture & Heritage", "Karnataka", 36500, "5 Days / 4 Nights", 26, "Discover Hampi's UNESCO-listed temples, bazaars and dramatic boulder landscapes.", "https://thumb.wikimedia.org/wikipedia/commons/thumb/d/dd/Wide_angle_of_Galigopuram_of_Virupaksha_Temple%2C_Hampi_%2804%29_%28cropped%29.jpg/960px-Wide_angle_of_Galigopuram_of_Virupaksha_Temple%2C_Hampi_%2804%29_%28cropped%29.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail", "Virupaksha Temple | Vittala Temple | Coracle ride", ["Boutique stay", "Breakfast", "Certified guide", "Local transfers"]),
        ("PKG-12", "Lakshadweep Island Escape", "Island & Beach", "Lakshadweep", 78500, "5 Days / 4 Nights", 18, "Island stay with lagoon snorkeling and guided marine activities.", "https://images.unsplash.com/photo-1519046904884-53103b34b206?w=600&auto=format&fit=crop&q=80", "Agatti lagoon | Snorkeling | Island village walk", ["Beach cottage", "Full board meals", "Ferry transfers", "Snorkeling equipment"]),
        ("PKG-13", "Rishikesh Yoga & Wellness Retreat", "Wellness & Ayurveda", "Uttarakhand", 42500, "5 Days / 4 Nights", 22, "A restorative retreat with yoga, meditation and riverside wellness sessions.", "https://images.unsplash.com/photo-1545389336-cf090694435e?w=600&auto=format&fit=crop&q=80", "Daily yoga | Ganga-side meditation | Ayurveda consultation", ["Wellness resort", "Vegetarian meals", "Yoga sessions", "Local transfers"]),
        ("PKG-14", "Sikkim & Darjeeling Mountain Journey", "Mountains & Nature", "Sikkim and West Bengal", 56800, "7 Days / 6 Nights", 24, "Explore Gangtok, Tsomgo Lake and Darjeeling's tea gardens and Himalayan viewpoints.", "https://images.unsplash.com/photo-1544735716-392fe2489ffa?w=600&auto=format&fit=crop&q=80", "Tsomgo Lake | Tiger Hill sunrise | Tea garden visit", ["Hill-view hotels", "Breakfast and dinner", "Permit assistance", "Private transfers"]),
        ("PKG-15", "Mumbai City & Culinary Trails", "City & Culinary", "Maharashtra", 24800, "3 Days / 2 Nights", 28, "See Mumbai's landmarks and explore its renowned street food with a local host.", "https://images.unsplash.com/photo-1570168007204-dfb528c6958f?w=600&auto=format&fit=crop&q=80", "Gateway of India | Heritage walk | Guided food trail", ["City hotel", "Breakfast", "Food tasting tour", "Airport transfers"]),
        ("PKG-16", "Nepal Kathmandu & Pokhara Discovery", "International Escapes", "Nepal", 73500, "7 Days / 6 Nights", 20, "A cross-border cultural journey through Kathmandu's heritage sites and Pokhara's lakeside scenery.", "https://images.unsplash.com/photo-1544735716-392fe2489ffa?w=600&auto=format&fit=crop&q=80", "Kathmandu Durbar Square | Pokhara lake | Himalayan viewpoint", ["Hotels", "Breakfast", "Private intercity transfers", "Local guide"]),
    ]
    for package in additional_packages:
        package_id, name, category, destination, price, duration, slots, description, image, highlights, inclusions = package
        cursor.execute("""
            INSERT OR IGNORE INTO tour_packages (
                package_id, name, code, category, destinations, destination, base_price,
                ideal_for, highlights, inclusions, is_active, status, duration,
                total_slots, booked_slots, available_slots, next_departure, image,
                description, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'Active', ?, ?, 0, ?, 'To be announced', ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """, (
            package_id, name, package_id, category, destination, destination,
            price, "Families and independent travelers", highlights,
            json.dumps(inclusions), duration, slots, slots, image, description
        ))

    cursor.execute(
        "UPDATE tour_packages SET image = ? WHERE package_id = 'PKG-11' AND (image IS NULL OR TRIM(image) = '' OR image LIKE '%photo-1600100397608%')",
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/d/dd/Wide_angle_of_Galigopuram_of_Virupaksha_Temple%2C_Hampi_%2804%29_%28cropped%29.jpg/960px-Wide_angle_of_Galigopuram_of_Virupaksha_Temple%2C_Hampi_%2804%29_%28cropped%29.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail",)
    )

    booking_cols = {row[1] for row in cursor.execute("PRAGMA table_info(bookings)").fetchall()}
    booking_additions = {
        "package_id": "TEXT",
        "payment_status": "TEXT DEFAULT 'Pending'",
        "inventory_restored": "INTEGER DEFAULT 0",
        "special_requests": "TEXT",
        "updated_at": "TEXT",
        # Amount currently counted towards customers.total_spend for this
        # booking. Enables idempotent spend sync (net-delta only).
        "spend_counted": "REAL DEFAULT 0",
    }
    for column, column_type in booking_additions.items():
        if column not in booking_cols:
            cursor.execute(f"ALTER TABLE bookings ADD COLUMN {column} {column_type}")
    legacy_package_terms = {
        "PKG-01": ("Himachal", "Shimla", "Manali", "Solang"),
        "PKG-02": ("Kerala", "Alleppey", "Munnar", "Houseboat"),
        "PKG-03": ("Kashmir", "Gulmarg", "Dal Lake", "Pahalgam"),
        "PKG-04": ("Goa", "Baga", "Mandovi"),
        "PKG-05": ("Rajasthan", "Jaipur", "Jodhpur", "Udaipur"),
        "PKG-06": ("Andaman", "Havelock", "Port Blair"),
        "PKG-07": ("Golden Triangle", "Taj Mahal"),
    }
    cursor.execute("SELECT booking_id, package_name FROM bookings WHERE package_id IS NULL")
    for booking in cursor.fetchall():
        name = booking["package_name"].lower()
        cursor.execute(
            "SELECT package_id FROM tour_packages WHERE LOWER(name)=? LIMIT 1",
            (name,)
        )
        match = cursor.fetchone()
        if not match:
            for package_id, terms in legacy_package_terms.items():
                if any(term.lower() in name for term in terms):
                    match = {"package_id": package_id}
                    break
        if match:
            cursor.execute(
                "UPDATE bookings SET package_id=? WHERE booking_id=?",
                (match["package_id"], booking["booking_id"])
            )
    cursor.execute("""
        UPDATE bookings
        SET payment_status = CASE
            WHEN status = 'Cancelled' THEN 'Refunded'
            WHEN status = 'Confirmed' OR status = 'Completed' THEN 'Paid'
            ELSE 'Pending'
        END
        WHERE payment_status IS NULL OR payment_status = ''
    """)
    cursor.execute("UPDATE bookings SET inventory_restored = 0 WHERE inventory_restored IS NULL")
    cursor.execute("""
        UPDATE tour_packages
        SET booked_slots = (
            SELECT COALESCE(SUM(b.pax), 0) FROM bookings b
            WHERE b.package_id = tour_packages.package_id
              AND LOWER(b.status) <> 'cancelled'
        ),
        available_slots = MAX(total_slots - (
            SELECT COALESCE(SUM(b.pax), 0) FROM bookings b
            WHERE b.package_id = tour_packages.package_id
              AND LOWER(b.status) <> 'cancelled'
        ), 0)
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS travel_partners (
            partner_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            category TEXT NOT NULL,
            location TEXT,
            contact_person TEXT,
            email TEXT,
            phone TEXT,
            commission_rate REAL DEFAULT 0,
            commission_label TEXT,
            contract_status TEXT DEFAULT 'Active',
            contract_expiry TEXT,
            rating REAL DEFAULT 0,
            trips_handled INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            franchise_id INTEGER,
            branch_id INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (franchise_id) REFERENCES franchises(franchise_id),
            FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        )
    """)
        # Backfill missing columns if an older travel_partners table already exists
    existing_tp_cols = {
        row[1] for row in cursor.execute("PRAGMA table_info(travel_partners)").fetchall()
    }
    for col_name, col_def in [
        ("commission_label", "TEXT"),
        ("contract_status", "TEXT DEFAULT 'Active'"),
        ("contract_expiry", "TEXT"),
        ("is_active", "INTEGER DEFAULT 1"),
        ("franchise_id", "INTEGER"),
        ("branch_id", "INTEGER"),
        ("updated_at", "TEXT"),
    ]:
        if col_name not in existing_tp_cols:
            cursor.execute(f"ALTER TABLE travel_partners ADD COLUMN {col_name} {col_def}")

    if "status" in existing_tp_cols:
        cursor.execute(
            "UPDATE travel_partners SET contract_status = COALESCE(NULLIF(contract_status, ''), status, 'Active')"
        )
    cursor.execute(
        "UPDATE travel_partners SET commission_label = COALESCE(NULLIF(commission_label, ''), printf('%g%%', COALESCE(commission_rate, 0)))"
    )
    cursor.execute("UPDATE travel_partners SET is_active = 1 WHERE is_active IS NULL")
    cursor.execute("UPDATE travel_partners SET updated_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_travel_partners_category ON travel_partners(category)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_travel_partners_status ON travel_partners(contract_status)")
    partner_seed = [
        ("Taj Hotels & Resorts (IHCL)", "Hotels & Resorts", "Pan-India (Goa, Kerala, Rajasthan)", "Siddharth Roy", "siddharth.roy@ihcltata.com", "+91 22 6665 3366", 14.5, "14.5%", "Active", "2027-12-31", 4.9, 142),
        ("IndiGo Airlines (InterGlobe Aviation)", "Airlines", "Corporate HQ, Gurugram", "Neha Kapoor", "corporate.desk@goindigo.in", "+91 124 435 2000", 5.0, "5.0%", "Active", "2027-06-30", 4.7, 310),
        ("Kumarakom Luxury Houseboat Operators", "Local Tour Services", "Alleppey & Kumarakom, Kerala", "Babu Varghese", "babu.v@keralahouseboats.org", "+91 477 224 4800", 18.0, "18.0%", "Active", "2027-03-31", 4.8, 88),
        ("Sharma Luxury Fleet & Tourist Coaches", "Transport", "Mumbai & Pune Hubs", "Anand Sharma", "anand@sharmatravels.in", "+91 20 2612 8844", 12.0, "12.0%", "Active", "2027-10-15", 4.6, 125),
        ("Himalayan Sherpa Mountain Guides Association", "Tour Guides", "Manali, Himachal Pradesh", "Tenzing Norbu", "tenzing@himalayanguides.in", "+91 1902 252 110", 0.0, "Fixed ₹2,500/day", "Active", "2027-11-30", 5.0, 94),
        ("Lemon Tree Hotels & Premier Resorts", "Hotels & Resorts", "Bengaluru, Hyderabad, Goa", "Ravi Malhotra", "ravi.m@lemontreehotels.com", "+91 11 4605 0101", 12.5, "12.5%", "Pending Renewal", "2026-12-15", 4.4, 76),
    ]
    # Idempotent per-row seeding: `name` is UNIQUE, so re-running the migration
    # never duplicates the seeded vendors.
    for partner in partner_seed:
        cursor.execute("""
            INSERT OR IGNORE INTO travel_partners (
                name, category, location, contact_person, email, phone, commission_rate,
                commission_label, contract_status, contract_expiry, rating, trips_handled, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
        """, partner)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS itineraries (
            itinerary_id INTEGER PRIMARY KEY AUTOINCREMENT,
            package_id TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            number_of_days INTEGER NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (package_id) REFERENCES tour_packages(package_id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS itinerary_days (
            day_id INTEGER PRIMARY KEY AUTOINCREMENT,
            itinerary_id INTEGER NOT NULL,
            day_number INTEGER NOT NULL,
            day_title TEXT,
            destination TEXT,
            activities TEXT,
            sightseeing TEXT,
            breakfast TEXT,
            lunch TEXT,
            dinner TEXT,
            accommodation TEXT,
            additional_notes TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (itinerary_id) REFERENCES itineraries(itinerary_id) ON DELETE CASCADE,
            UNIQUE(itinerary_id, day_number)
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_itinerary_days_itinerary ON itinerary_days(itinerary_id)")

    itinerary_cols = {row[1] for row in cursor.execute("PRAGMA table_info(itineraries)").fetchall()}
    if "status" not in itinerary_cols:
        cursor.execute("ALTER TABLE itineraries ADD COLUMN status TEXT NOT NULL DEFAULT 'Draft'")
    if "version" not in itinerary_cols:
        cursor.execute("ALTER TABLE itineraries ADD COLUMN version INTEGER NOT NULL DEFAULT 0")
    if "published_at" not in itinerary_cols:
        cursor.execute("ALTER TABLE itineraries ADD COLUMN published_at TEXT")
    cursor.execute("UPDATE itineraries SET status='Draft', version=0 WHERE published_at IS NULL AND status='Draft'")

    booking_cols = {row[1] for row in cursor.execute("PRAGMA table_info(bookings)").fetchall()}
    if "itinerary_snapshot_id" not in booking_cols:
        cursor.execute("ALTER TABLE bookings ADD COLUMN itinerary_snapshot_id INTEGER")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS itinerary_change_history (
            history_id INTEGER PRIMARY KEY AUTOINCREMENT,
            itinerary_id INTEGER NOT NULL,
            actor_id INTEGER,
            actor_name TEXT,
            action TEXT NOT NULL,
            old_value TEXT,
            new_value TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (itinerary_id) REFERENCES itineraries(itinerary_id) ON DELETE CASCADE
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS booking_itinerary_snapshots (
            snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER NOT NULL,
            itinerary_id INTEGER NOT NULL,
            version INTEGER NOT NULL,
            snapshot_json TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(booking_id, version),
            FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE CASCADE,
            FOREIGN KEY (itinerary_id) REFERENCES itineraries(itinerary_id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS itinerary_versions (
            version_id INTEGER PRIMARY KEY AUTOINCREMENT,
            itinerary_id INTEGER NOT NULL,
            version INTEGER NOT NULL,
            snapshot_json TEXT NOT NULL,
            published_by INTEGER,
            published_by_name TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(itinerary_id, version),
            FOREIGN KEY (itinerary_id) REFERENCES itineraries(itinerary_id) ON DELETE CASCADE
        )
    """)

    day_cols = {row[1] for row in cursor.execute("PRAGMA table_info(itinerary_days)").fetchall()}
    day_additions = {
        "departure_time": "TEXT",
        "departure_location": "TEXT",
        "arrival_location": "TEXT",
        "transport": "TEXT",
        "guide_contact": "TEXT",
        "emergency_contact": "TEXT",
    }
    for column, column_type in day_additions.items():
        if column not in day_cols:
            cursor.execute(f"ALTER TABLE itinerary_days ADD COLUMN {column} {column_type}")

    # ------------------------------------------------------------------
    # Booking lifecycle / payment / invoice / refund / audit tables.
    # These are queried by backend/routes_data.py (booking deletion guards,
    # cancellation history, audit trail) but were never created by a
    # migration. All statements are idempotent.
    # ------------------------------------------------------------------
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS booking_payments (
            payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER NOT NULL,
            amount REAL NOT NULL DEFAULT 0,
            payment_method TEXT,
            payment_status TEXT DEFAULT 'Pending',
            transaction_reference TEXT,
            paid_at TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            payment_date TEXT,
            notes TEXT,
            recorded_by INTEGER,
            recorded_by_name TEXT,
            FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE CASCADE
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_booking_payments_booking ON booking_payments(booking_id)")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS booking_invoices (
            invoice_id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER NOT NULL,
            invoice_number TEXT,
            amount REAL NOT NULL DEFAULT 0,
            tax_amount REAL DEFAULT 0,
            status TEXT DEFAULT 'Issued',
            issued_at TEXT DEFAULT CURRENT_TIMESTAMP,
            subtotal_amount REAL DEFAULT 0,
            issued_by INTEGER,
            issued_by_name TEXT,
            FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE CASCADE
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_booking_invoices_booking ON booking_invoices(booking_id)")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS booking_cancellations (
            cancellation_id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER NOT NULL,
            requested_by INTEGER,
            requested_by_name TEXT,
            reason TEXT,
            status TEXT DEFAULT 'Pending',
            refund_amount REAL DEFAULT 0,
            refund_status TEXT,
            refund_reference TEXT,
            refunded_at TEXT,
            reviewed_by INTEGER,
            reviewed_at TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE CASCADE
        )
    """)
    # Backfill refund tracking columns on pre-existing cancellation tables.
    cancellation_cols = {row[1] for row in cursor.execute("PRAGMA table_info(booking_cancellations)").fetchall()}
    for column, column_type in {
        "refund_status": "TEXT",
        "refund_reference": "TEXT",
        "refunded_at": "TEXT",
    }.items():
        if column not in cancellation_cols:
            cursor.execute(f"ALTER TABLE booking_cancellations ADD COLUMN {column} {column_type}")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS booking_audit (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER NOT NULL,
            actor_id INTEGER,
            actor_name TEXT,
            action TEXT NOT NULL,
            old_value TEXT,
            new_value TEXT,
            reason TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE CASCADE
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_booking_audit_booking ON booking_audit(booking_id)")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS booking_deletion_audit_archive (
            archive_id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER,
            booking_reference TEXT,
            audit_json TEXT,
            deleted_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ------------------------------------------------------------------
    # Seed a couple of itinerary plans so the Itineraries tab is not empty.
    # Idempotent: only runs when no itinerary exists yet.
    # ------------------------------------------------------------------
    from backend.services.itinerary_service import expected_package_days

    cursor.execute("SELECT COUNT(*) AS count FROM itineraries")
    if cursor.fetchone()["count"] == 0:
        cursor.execute("""
            SELECT package_id, name, duration, COALESCE(destination, destinations) AS destination
            FROM tour_packages
            WHERE is_active = 1
            ORDER BY package_id
            LIMIT 2
        """)
        for package in cursor.fetchall():
            number_of_days = expected_package_days(package["duration"])
            if not number_of_days:
                continue
            cursor.execute("""
                INSERT INTO itineraries (
                    package_id, title, description, number_of_days, status, version, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'Draft', 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """, (
                package["package_id"],
                f"{package['name']} — Standard Itinerary",
                f"Day-by-day plan for {package['name']}.",
                number_of_days,
            ))
            itinerary_id = cursor.lastrowid
            for day_number in range(1, number_of_days + 1):
                cursor.execute("""
                    INSERT INTO itinerary_days (
                        itinerary_id, day_number, day_title, destination, activities,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """, (
                    itinerary_id, day_number, f"Day {day_number}",
                    package["destination"] or "Destination to be confirmed",
                    "Sightseeing and leisure activities as per the package plan.",
                ))

    conn.commit()
    conn.close()
    print("Milestone 3 Module 3 migration completed.")


if __name__ == "__main__":
    migrate_module3()
