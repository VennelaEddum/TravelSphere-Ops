"""
TRAVELSPHERE OPS - Milestone 2, Phase 1 Database Foundation Migration
Non-destructively extends schema with:
1. Customer Communication Consent & Preferences
2. Notification Relationship & Idempotency Key Fields
3. Dedicated Offers & Offer Packages Mapping Tables with Constraints
4. Performance & Tenant Isolation Indexes
"""

import sqlite3
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from database.db_connection import get_connection

def migrate_milestone2_phase1_foundation():
    conn = get_connection()
    cursor = conn.cursor()
    print("Beginning Milestone 2, Phase 1 Foundation Migration for TravelSphere Ops...")

    # =========================================================================
    # A. CUSTOMER COMMUNICATION CONSENT FIELDS
    # =========================================================================
    cursor.execute("PRAGMA table_info(customers)")
    customer_cols = [col[1] for col in cursor.fetchall()]

    if "communication_consent" not in customer_cols:
        cursor.execute("ALTER TABLE customers ADD COLUMN communication_consent INTEGER DEFAULT 0")
        print("Added 'communication_consent' column to 'customers'.")

    if "communication_preferences" not in customer_cols:
        cursor.execute("""
            ALTER TABLE customers ADD COLUMN communication_preferences TEXT 
            DEFAULT '{"email": false, "sms": false, "whatsapp": false}'
        """)
        print("Added 'communication_preferences' column to 'customers'.")

    if "consent_date" not in customer_cols:
        cursor.execute("ALTER TABLE customers ADD COLUMN consent_date TEXT")
        print("Added 'consent_date' column to 'customers'.")

    if "consent_updated_at" not in customer_cols:
        cursor.execute("ALTER TABLE customers ADD COLUMN consent_updated_at TEXT")
        print("Added 'consent_updated_at' column to 'customers'.")

    # Ensure existing customers default to opt-out (consent = 0)
    cursor.execute("""
        UPDATE customers 
        SET communication_consent = 0 
        WHERE communication_consent IS NULL
    """)
    cursor.execute("""
        UPDATE customers 
        SET communication_preferences = '{"email": false, "sms": false, "whatsapp": false}'
        WHERE communication_preferences IS NULL OR communication_preferences = ''
    """)

    # =========================================================================
    # B. NOTIFICATION RELATIONSHIP & IDEMPOTENCY FIELDS
    # =========================================================================
    cursor.execute("PRAGMA table_info(notifications)")
    notification_cols = [col[1] for col in cursor.fetchall()]

    if "related_record_type" not in notification_cols:
        cursor.execute("ALTER TABLE notifications ADD COLUMN related_record_type TEXT")
        print("Added 'related_record_type' column to 'notifications'.")

    if "related_record_id" not in notification_cols:
        cursor.execute("ALTER TABLE notifications ADD COLUMN related_record_id INTEGER")
        print("Added 'related_record_id' column to 'notifications'.")

    if "idempotency_key" not in notification_cols:
        cursor.execute("ALTER TABLE notifications ADD COLUMN idempotency_key TEXT")
        print("Added 'idempotency_key' column to 'notifications'.")

    # Partial unique index for non-null idempotency keys to prevent duplicates
    cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_idempotency 
        ON notifications(idempotency_key) 
        WHERE idempotency_key IS NOT NULL
    """)
    print("Verified unique index 'idx_notifications_idempotency'.")

    # =========================================================================
    # C. OFFERS FOUNDATION & PACKAGE MAPPING TABLES
    # =========================================================================
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS offers (
            offer_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            discount_type TEXT NOT NULL CHECK(discount_type IN ('PERCENTAGE', 'FIXED')),
            discount_value REAL NOT NULL CHECK(discount_value > 0),
            min_booking_amount REAL DEFAULT 0.0,
            max_discount_amount REAL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            status TEXT DEFAULT 'ACTIVE' CHECK(status IN ('ACTIVE', 'INACTIVE', 'EXPIRED')),
            franchise_id INTEGER REFERENCES franchises(franchise_id),
            branch_id INTEGER REFERENCES branches(branch_id),
            created_by INTEGER REFERENCES users(id),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Ensure min_booking_amount and max_discount_amount exist if table was already created
    cursor.execute("PRAGMA table_info(offers)")
    offer_cols = [col[1] for col in cursor.fetchall()]
    if "min_booking_amount" not in offer_cols:
        cursor.execute("ALTER TABLE offers ADD COLUMN min_booking_amount REAL DEFAULT 0.0")
        print("Added 'min_booking_amount' column to 'offers'.")
    if "max_discount_amount" not in offer_cols:
        cursor.execute("ALTER TABLE offers ADD COLUMN max_discount_amount REAL")
        print("Added 'max_discount_amount' column to 'offers'.")
    print("Verified/created 'offers' table with constraints.")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS offer_packages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            offer_id INTEGER NOT NULL REFERENCES offers(offer_id) ON DELETE CASCADE,
            package_name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(offer_id, package_name)
        )
    """)
    print("Verified/created 'offer_packages' mapping table.")

    # =========================================================================
    # D. PERFORMANCE & TENANT ISOLATION INDEXES
    # =========================================================================
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_offers_dates ON offers(start_date, end_date)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_offers_status ON offers(status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_offers_franchise ON offers(franchise_id, branch_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_offer_packages_offer ON offer_packages(offer_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_customers_branch_franchise ON customers(branch_id, franchise_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_customers_staff ON customers(assigned_staff_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON notifications(user_id, is_read)")
    print("Verified database indexes for offers, customers, and notifications.")

    conn.commit()
    conn.close()
    print("Milestone 2, Phase 1 Foundation Migration completed successfully!")

if __name__ == "__main__":
    migrate_milestone2_phase1_foundation()
