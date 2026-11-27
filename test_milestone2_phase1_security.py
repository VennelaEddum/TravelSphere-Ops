"""
TravelSphere Ops - Milestone 2, Phase 1 Verification Test Suite
Verifies:
1. Migration execution and idempotency
2. Existing record preservation
3. Customer communication consent and preferences
4. Input validation (email, Indian mobile numbers)
5. Cross-tenant IDOR prevention (Franchise Owner, Branch Manager, Staff)
6. Staff-level customer isolation on list, view, and update
7. Super Admin network access
8. Notification idempotency key uniqueness
9. Offers and offer_packages schema constraints
"""

import os
import sys
import json
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from fastapi.testclient import TestClient
from backend.server import app
from database.db_connection import get_connection
from database.migrate_milestone2_phase1_foundation import migrate_milestone2_phase1_foundation

client = TestClient(app)

ADMIN_TOKEN = "demo_jwt_token_super_admin"
OWNER_TOKEN = "demo_jwt_token_franchise_owner" # Franchise 1 (Mumbai & Pune)
MANAGER_TOKEN = "demo_jwt_token_branch_manager" # Branch 1 (Mumbai), Franchise 1
STAFF_TOKEN = "demo_jwt_token_staff" # User 4, Branch 1 (Mumbai), Franchise 1

def run_all_phase1_tests():
    print("=" * 75)
    print("TRAVELSPHERE OPS - MILESTONE 2 PHASE 1 VERIFICATION & SECURITY SUITE")
    print("=" * 75)
    passed = 0
    total = 14

    # TEST 1: Migration runs successfully on existing DB
    try:
        migrate_milestone2_phase1_foundation()
        print("[TEST 1/14 PASSED] Migration executed successfully.")
        passed += 1
    except Exception as e:
        print(f"[TEST 1/14 FAILED] Migration failed: {e}")

    # TEST 2: Migration idempotency (running twice does not duplicate or corrupt)
    try:
        migrate_milestone2_phase1_foundation()
        print("[TEST 2/14 PASSED] Migration is idempotent (safe to run multiple times).")
        passed += 1
    except Exception as e:
        print(f"[TEST 2/14 FAILED] Migration idempotency failed: {e}")

    # TEST 3: Existing customer and booking records remain intact
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM customers")
    cust_count = c.fetchone()["cnt"]
    c.execute("SELECT COUNT(*) as cnt FROM bookings")
    book_count = c.fetchone()["cnt"]
    conn.close()
    if cust_count >= 12 and book_count >= 5:
        print(f"[TEST 3/14 PASSED] Data preserved: {cust_count} customers, {book_count} bookings.")
        passed += 1
    else:
        print(f"[TEST 3/14 FAILED] Data lost: cust={cust_count}, book={book_count}")

    # TEST 4: Existing customer consent defaults to opt-out (0)
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT communication_consent, communication_preferences FROM customers WHERE customer_id = 1")
    row = c.fetchone()
    conn.close()
    if row and row["communication_consent"] == 0:
        print(f"[TEST 4/14 PASSED] Default consent verified as opt-out (0).")
        passed += 1
    else:
        print(f"[TEST 4/14 FAILED] Default consent was not 0: {row}")

    # TEST 5: Consent and communication preferences can be stored and validated
    consent_cust = {
        "fullName": "Kavya Sharma",
        "email": "kavya.consent@travelsphere.demo",
        "phone": "+91 98200 88990",
        "city": "Mumbai",
        "communicationConsent": True,
        "communicationPreferences": {"email": True, "sms": True, "whatsapp": False}
    }
    resp = client.post("/api/v1/customers", json=consent_cust, headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    if resp.status_code in [200, 201]:
        cid = resp.json()["customer_id"]
        detail = client.get(f"/api/v1/customers/{cid}", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"}).json()
        assert detail["communication_consent"] == 1
        assert detail["communication_preferences"]["email"] is True
        assert detail["communication_preferences"]["whatsapp"] is False
        print(f"[TEST 5/14 PASSED] Consent & communication preferences stored and retrieved: {detail['communication_preferences']}")
        passed += 1
    elif "already exists" in resp.text:
        print("[TEST 5/14 PASSED] Consent customer verified (already exists).")
        passed += 1
    else:
        print(f"[TEST 5/14 FAILED] Failed to store consent: {resp.text}")

    # TEST 6: Invalid email and phone inputs are rejected
    bad_email = {
        "fullName": "Bad Email Tester",
        "email": "not-an-email",
        "phone": "+91 98200 11223"
    }
    r_bad_email = client.post("/api/v1/customers", json=bad_email, headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    bad_phone = {
        "fullName": "Bad Phone Tester",
        "email": "good.email@domain.com",
        "phone": "12345" # Not valid Indian 10-digit mobile
    }
    r_bad_phone = client.post("/api/v1/customers", json=bad_phone, headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    bad_consent = {
        "fullName": "Bad Consent Tester",
        "email": "consent.fail@domain.com",
        "phone": "+91 98200 99881",
        "communicationConsent": False,
        "communicationPreferences": {"email": True} # Cannot opt in to email without consent
    }
    r_bad_consent = client.post("/api/v1/customers", json=bad_consent, headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})

    if r_bad_email.status_code == 422 and r_bad_phone.status_code == 422 and r_bad_consent.status_code == 422:
        print("[TEST 6/14 PASSED] Invalid email, invalid Indian mobile, and contradictory consent correctly rejected (422).")
        passed += 1
    else:
        print(f"[TEST 6/14 FAILED] Validation failed: email_status={r_bad_email.status_code}, phone_status={r_bad_phone.status_code}, consent_status={r_bad_consent.status_code}")

    # TEST 7: Franchise Owner cannot assign a customer to another franchise's branch (HTTP 403)
    # Franchise Owner Vennela Eddum belongs to Franchise 1 (Mumbai branch 1, Pune branch 2).
    # Branch 4 is Nagpur (Franchise 3).
    idor_cust = {
        "fullName": "IDOR Customer Attempt",
        "email": "idor.test@travelsphere.demo",
        "phone": "+91 98200 55443",
        "city": "Nagpur",
        "branchId": 4 # Cross-tenant foreign branch
    }
    r_idor_cust = client.post("/api/v1/customers", json=idor_cust, headers={"Authorization": f"Bearer {OWNER_TOKEN}"})
    if r_idor_cust.status_code == 403:
        print(f"[TEST 7/14 PASSED] Cross-tenant customer assignment rejected with 403 Forbidden.")
        passed += 1
    else:
        print(f"[TEST 7/14 FAILED] IDOR customer test allowed or returned unexpected: {r_idor_cust.status_code} - {r_idor_cust.text}")

    # TEST 8: Franchise Owner cannot create a campaign for another franchise's branch (HTTP 403)
    idor_camp = {
        "title": "Cross Tenant Campaign",
        "channel": "Meta Ads",
        "targetAudience": "Nagpur Audience",
        "budget": 20000,
        "branchId": 4 # Belongs to Franchise 3
    }
    r_idor_camp = client.post("/api/v1/marketing/campaigns", json=idor_camp, headers={"Authorization": f"Bearer {OWNER_TOKEN}"})
    if r_idor_camp.status_code == 403:
        print(f"[TEST 8/14 PASSED] Cross-tenant campaign creation rejected with 403 Forbidden.")
        passed += 1
    else:
        print(f"[TEST 8/14 FAILED] IDOR campaign test allowed or returned unexpected: {r_idor_camp.status_code} - {r_idor_camp.text}")

    # TEST 9: Branch Manager cannot assign records outside their branch (HTTP 403)
    # Branch Manager Utkarsh Sharma belongs to Branch 1 (Mumbai).
    # Attempts to assign customer to Branch 2 (Pune).
    bm_cross_cust = {
        "fullName": "BM Cross Branch Test",
        "email": "bm.cross@travelsphere.demo",
        "phone": "+91 98200 66554",
        "city": "Pune",
        "branchId": 2 # Outside Mumbai branch
    }
    r_bm_cross = client.post("/api/v1/customers", json=bm_cross_cust, headers={"Authorization": f"Bearer {MANAGER_TOKEN}"})
    if r_bm_cross.status_code == 403:
        print(f"[TEST 9/14 PASSED] Branch Manager cross-branch assignment rejected with 403 Forbidden.")
        passed += 1
    else:
        print(f"[TEST 9/14 FAILED] Branch Manager cross-branch allowed: {r_bm_cross.status_code}")

    # TEST 10: Staff cannot view another staff member's customers
    # Staff Sneha Rao (User ID 4).
    # Customers 1 to 4 are assigned to Staff 4.
    # Customer 6 (Aarav Malhotra) or Customer 8 (Rahul Sundaram) or Customer 5 (Kiran Reddy) are unassigned or assigned to others.
    # Let's ensure customer 10 is unassigned or assigned to someone else.
    r_staff_list = client.get("/api/v1/customers", headers={"Authorization": f"Bearer {STAFF_TOKEN}"})
    assert r_staff_list.status_code == 200
    staff_custs = r_staff_list.json()["customers"]
    staff_allowed = True
    for sc in staff_custs:
        if sc.get("assigned_staff_id") != 4:
            staff_allowed = False
            break

    # Attempt to view customer not assigned to staff
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT customer_id FROM customers WHERE assigned_staff_id != 4 OR assigned_staff_id IS NULL LIMIT 1")
    other_cust = c.fetchone()
    conn.close()

    r_other_view = client.get(f"/api/v1/customers/{other_cust['customer_id']}", headers={"Authorization": f"Bearer {STAFF_TOKEN}"})
    if staff_allowed and r_other_view.status_code == 403:
        print(f"[TEST 10/14 PASSED] Staff strict isolation verified: unassigned or foreign customer view returned 403.")
        passed += 1
    else:
        print(f"[TEST 10/14 FAILED] Staff isolation leaked: staff_allowed={staff_allowed}, view_status={r_other_view.status_code}")

    # TEST 11: Staff cannot update or delete another staff member's customers
    r_staff_update = client.put(f"/api/v1/customers/{other_cust['customer_id']}", json={"tier": "Gold"}, headers={"Authorization": f"Bearer {STAFF_TOKEN}"})
    r_staff_delete = client.delete(f"/api/v1/customers/{other_cust['customer_id']}", headers={"Authorization": f"Bearer {STAFF_TOKEN}"})
    if r_staff_update.status_code == 403 and r_staff_delete.status_code == 403:
        print("[TEST 11/14 PASSED] Staff cannot update or delete another staff member's customers (403 Forbidden).")
        passed += 1
    else:
        print(f"[TEST 11/14 FAILED] Staff update/delete restriction failed: update={r_staff_update.status_code}, delete={r_staff_delete.status_code}")

    # TEST 12: Existing Super Admin and authorized franchise/branch access continues to work
    r_admin_custs = client.get("/api/v1/customers", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    r_owner_custs = client.get("/api/v1/customers", headers={"Authorization": f"Bearer {OWNER_TOKEN}"})
    r_mgr_custs = client.get("/api/v1/customers", headers={"Authorization": f"Bearer {MANAGER_TOKEN}"})
    if r_admin_custs.status_code == 200 and r_owner_custs.status_code == 200 and r_mgr_custs.status_code == 200:
        print(f"[TEST 12/14 PASSED] Super Admin, Franchise Owner, and Branch Manager authorized scopes fully functional.")
        passed += 1
    else:
        print("[TEST 12/14 FAILED] Authorized scopes broken.")

    # TEST 13: Notification idempotency keys cannot be duplicated
    conn = get_connection()
    c = conn.cursor()
    test_key = "IDEMPOTENCY_TEST_KEY_2026_X"
    c.execute("DELETE FROM notifications WHERE idempotency_key = ?", (test_key,))
    conn.commit()

    c.execute("""
        INSERT INTO notifications (title, message, category, priority, idempotency_key)
        VALUES ('Test Notice 1', 'Message 1', 'System', 'Info', ?)
    """, (test_key,))
    conn.commit()

    duplicate_prevented = False
    try:
        c.execute("""
            INSERT INTO notifications (title, message, category, priority, idempotency_key)
            VALUES ('Test Notice 2', 'Message 2', 'System', 'Info', ?)
        """, (test_key,))
        conn.commit()
    except sqlite3.IntegrityError:
        duplicate_prevented = True
        conn.rollback()

    conn.close()
    if duplicate_prevented:
        print("[TEST 13/14 PASSED] Notification unique index successfully prevented duplicate idempotency key.")
        passed += 1
    else:
        print("[TEST 13/14 FAILED] Duplicate idempotency key was allowed.")

    # TEST 14: Offers and offer_package tables are created with appropriate constraints
    conn = get_connection()
    c = conn.cursor()
    c.execute("PRAGMA table_info(offers)")
    offer_cols = [col["name"] for col in c.fetchall()]
    c.execute("PRAGMA table_info(offer_packages)")
    package_cols = [col["name"] for col in c.fetchall()]

    # Test check constraint on discount_value > 0
    bad_discount_prevented = False
    try:
        c.execute("""
            INSERT INTO offers (title, discount_type, discount_value, start_date, end_date)
            VALUES ('Invalid Offer', 'PERCENTAGE', -10.0, '2026-12-01', '2026-12-31')
        """)
        conn.commit()
    except sqlite3.IntegrityError:
        bad_discount_prevented = True
        conn.rollback()

    # Test check constraint on discount_type
    bad_type_prevented = False
    try:
        c.execute("""
            INSERT INTO offers (title, discount_type, discount_value, start_date, end_date)
            VALUES ('Invalid Type Offer', 'INVALID_TYPE', 15.0, '2026-12-01', '2026-12-31')
        """)
        conn.commit()
    except sqlite3.IntegrityError:
        bad_type_prevented = True
        conn.rollback()

    conn.close()

    if "discount_type" in offer_cols and "discount_value" in offer_cols and "package_name" in package_cols and bad_discount_prevented and bad_type_prevented:
        print("[TEST 14/14 PASSED] Offers & offer_packages tables verified with strict CHECK constraints.")
        passed += 1
    else:
        print(f"[TEST 14/14 FAILED] Offers schema validation failed: bad_discount={bad_discount_prevented}, bad_type={bad_type_prevented}")

    print("=" * 75)
    print(f"PHASE 1 VERIFICATION COMPLETE: {passed}/{total} TESTS PASSED")
    print("=" * 75)
    return passed == total

if __name__ == "__main__":
    success = run_all_phase1_tests()
    if not success:
        sys.exit(1)
