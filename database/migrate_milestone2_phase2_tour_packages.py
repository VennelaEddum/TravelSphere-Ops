"""
TRAVELSPHERE OPS - Milestone 2 Phase 2 Tour Packages & Canonical Mapping Migration
Non-destructively introduces:
1. `tour_packages` canonical relational table
2. Foreign key link `package_id` in `offer_packages`
3. Seeds all 6 canonical packages with full specifications
"""

import sys
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from database.db_connection import get_connection
from agents.customer_marketing_agent import AVAILABLE_PACKAGES

def migrate_tour_packages():
    conn = get_connection()
    cursor = conn.cursor()
    print("Beginning Tour Packages Canonical Schema Migration...")

    # 1. Create canonical tour_packages table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tour_packages (
            package_id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            category TEXT,
            destinations TEXT,
            base_price REAL NOT NULL,
            ideal_for TEXT,
            highlights TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print("Verified/created 'tour_packages' table.")

    # 2. Seed canonical packages from AVAILABLE_PACKAGES
    for pkg in AVAILABLE_PACKAGES:
        dest_str = ", ".join(pkg["destinations"])
        high_str = " | ".join(pkg["highlights"])
        cursor.execute("""
            INSERT OR IGNORE INTO tour_packages (
                package_id, name, category, destinations, base_price, ideal_for, highlights, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
        """, (
            pkg["id"],
            pkg["name"],
            pkg["category"],
            dest_str,
            float(pkg["base_price"]),
            pkg["ideal_for"],
            high_str
        ))
    print(f"Populated {len(AVAILABLE_PACKAGES)} canonical tour packages.")

    # 3. Add package_id to offer_packages non-destructively
    cursor.execute("PRAGMA table_info(offer_packages)")
    cols = [col[1] for col in cursor.fetchall()]
    if "package_id" not in cols:
        cursor.execute("ALTER TABLE offer_packages ADD COLUMN package_id TEXT REFERENCES tour_packages(package_id)")
        print("Added 'package_id' foreign-key reference column to 'offer_packages'.")

    # 4. Backfill package_id for existing offer_packages
    cursor.execute("""
        UPDATE offer_packages
        SET package_id = (SELECT package_id FROM tour_packages WHERE LOWER(tour_packages.name) = LOWER(offer_packages.package_name))
        WHERE package_id IS NULL
    """)

    conn.commit()
    conn.close()
    print("Tour Packages Migration completed successfully!")

if __name__ == "__main__":
    migrate_tour_packages()
