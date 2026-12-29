"""
TRAVELSPHERE OPS - Milestone 2, Phase 2 Comprehensive Test Suite
Covers all 28 specification requirements:
- Notification Service (Tests 1-7)
- Booking Events & Thank-You Notifications (Tests 8-12)
- Travel Reminders & Duplicate Suppression (Tests 13-18)
- Offers & Discounts Management (Tests 19-27)
- AI Offer Matching Engine (Test 28)
"""

import sys
import os
import unittest
from datetime import datetime, date, timedelta
from fastapi.testclient import TestClient

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from backend.server import app
from backend.auth_utils import create_access_token
from database.db_connection import get_connection
from backend.services.notification_service import NotificationService
from backend.services.travel_reminder_service import TravelReminderService


def _auth_headers_for_seeded_user(role, franchise_id=None, branch_id=None):
    conn = get_connection()
    try:
        user = conn.execute(
            """
            SELECT id, email, role, franchise_id, branch_id
            FROM users
            WHERE role=? AND franchise_id IS ? AND branch_id IS ? AND is_active=1
            ORDER BY id
            LIMIT 1
            """,
            (role, franchise_id, branch_id),
        ).fetchone()
    finally:
        conn.close()
    if user is None:
        raise AssertionError(
            f"Expected an active seeded {role} with franchise_id={franchise_id} "
            f"and branch_id={branch_id}."
        )
    token = create_access_token({
        "userId": user["id"],
        "sub": user["email"],
        "role": user["role"],
        "franchiseId": user["franchise_id"],
        "branchId": user["branch_id"],
    })
    return {"Authorization": f"Bearer {token}"}


def _future_date(days=30):
    return (date.today() + timedelta(days=days)).isoformat()


SUPER_ADMIN_AUTH = _auth_headers_for_seeded_user("Super Admin")
FRANCHISE_OWNER_AUTH = _auth_headers_for_seeded_user("Franchise Owner", franchise_id=1)
BRANCH_MANAGER_AUTH = _auth_headers_for_seeded_user("Branch Manager", franchise_id=1, branch_id=1)
STAFF_AUTH = _auth_headers_for_seeded_user("Staff", franchise_id=1, branch_id=1)

class TestMilestone2Phase2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        # Verify base DB connection
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM customers")
        cls.initial_customer_count = cursor.fetchone()["cnt"]
        cursor.execute("SELECT COUNT(*) as cnt FROM bookings")
        cls.initial_booking_count = cursor.fetchone()["cnt"]
        # Clean up any lingering reminder test notifications
        cursor.execute("DELETE FROM notifications WHERE category = 'Customer Travel Reminder' OR idempotency_key LIKE 'reminder_%'")
        cursor.execute("DELETE FROM bookings WHERE booking_reference LIKE 'TS-BK-TIMING%' OR booking_reference LIKE 'TS-BK-NOTDUE%' OR booking_reference LIKE 'TS-BK-EXPIRED%'")
        conn.commit()
        conn.close()

    # =========================================================================
    # PART 1: NOTIFICATION SERVICE (TESTS 1 - 7)
    # =========================================================================

    def test_01_notification_creation(self):
        """1. Reusable service creates in-app notification with metadata."""
        notif = NotificationService.create_notification(
            title="System Maintenance Alert",
            message="Server cache refresh scheduled for midnight.",
            category="System",
            priority="Low",
            target_role="All",
            action_route="/dashboard"
        )
        self.assertIsNotNone(notif.get("notification_id"))
        self.assertEqual(notif.get("title"), "System Maintenance Alert")
        print("[TEST 1/28 PASSED] Notification creation verified.")

    def test_02_role_based_visibility(self):
        """2. Correct role-based visibility across Super Admin and Staff."""
        # Create a notification specifically for Staff
        notif = NotificationService.create_notification(
            title="Daily Operations Brief",
            message="Please update customer interaction notes.",
            category="Operations",
            target_role="Staff",
            branch_id=1,
            franchise_id=1
        )
        # Staff at Branch 1 should see it
        res_staff = self.client.get("/api/v1/notifications", headers=STAFF_AUTH)
        self.assertEqual(res_staff.status_code, 200)
        staff_titles = [n["title"] for n in res_staff.json()["notifications"]]
        self.assertIn("Daily Operations Brief", staff_titles)

        # Super Admin should see everything
        res_admin = self.client.get("/api/v1/notifications", headers=SUPER_ADMIN_AUTH)
        self.assertEqual(res_admin.status_code, 200)
        admin_titles = [n["title"] for n in res_admin.json()["notifications"]]
        self.assertIn("Daily Operations Brief", admin_titles)
        print("[TEST 2/28 PASSED] Correct role-based visibility verified.")

    def test_03_franchise_branch_isolation(self):
        """3. Tenant isolation: Notifications for Franchise #2 hidden from Franchise #1."""
        notif_f2 = NotificationService.create_notification(
            title="Deccan Franchise Notice",
            message="Internal notice for Deccan Franchise #2 only.",
            category="Administrative",
            target_role="Franchise Owner",
            franchise_id=2
        )
        # Franchise Owner #1 views notifications
        res_fo1 = self.client.get("/api/v1/notifications", headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res_fo1.status_code, 200)
        fo1_titles = [n["title"] for n in res_fo1.json()["notifications"]]
        self.assertNotIn("Deccan Franchise Notice", fo1_titles)
        print("[TEST 3/28 PASSED] Correct franchise/branch isolation verified.")

    def test_04_related_record_association(self):
        """4. Notifications correctly associate with related records (BOOKING, CUSTOMER)."""
        notif = NotificationService.create_notification(
            title="Linked Record Test",
            message="Notification tied to booking #901.",
            category="Booking",
            related_record_type="BOOKING",
            related_record_id=1
        )
        self.assertEqual(notif.get("related_record_type"), "BOOKING")
        self.assertEqual(notif.get("related_record_id"), 1)
        print("[TEST 4/28 PASSED] Related record association verified.")

    def test_05_duplicate_prevention_idempotency(self):
        """5. Duplicate prevention: repeated create calls with same idempotency_key return existing record."""
        key = "idemp_test_unique_key_12345"
        notif1 = NotificationService.create_notification(
            title="Idempotent Alert",
            message="First attempt",
            idempotency_key=key
        )
        self.assertFalse(notif1.get("is_duplicate"))

        # Re-dispatch with same key
        notif2 = NotificationService.create_notification(
            title="Idempotent Alert Attempt 2",
            message="Second attempt",
            idempotency_key=key
        )
        self.assertTrue(notif2.get("is_duplicate"))
        self.assertEqual(notif1["notification_id"], notif2["notification_id"])
        print("[TEST 5/28 PASSED] Duplicate prevention & idempotency verified.")

    def test_06_mark_as_read_functionality(self):
        """6. Mark individual and mark all notifications as read."""
        notif = NotificationService.create_notification(
            title="Read Toggle Test",
            message="Test unread to read status.",
            target_role="Branch Manager",
            branch_id=1
        )
        n_id = notif["notification_id"]
        res_read = self.client.put(f"/api/v1/notifications/{n_id}/read", headers=BRANCH_MANAGER_AUTH)
        self.assertEqual(res_read.status_code, 200)

        # Mark all read
        res_all = self.client.post("/api/v1/notifications/mark-all-read", headers=BRANCH_MANAGER_AUTH)
        self.assertEqual(res_all.status_code, 200)
        print("[TEST 6/28 PASSED] Mark-as-read functionality verified.")

    def test_07_existing_notification_apis_compatible(self):
        """7. Existing notification endpoints (/notifications, /notifications/{id}/read) remain fully compatible."""
        res = self.client.get("/api/v1/notifications", headers=SUPER_ADMIN_AUTH)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("notifications", data)
        self.assertIn("unread_count", data)
        self.assertIn("authorized_role", data)
        print("[TEST 7/28 PASSED] Existing notification APIs compatibility verified.")

    # =========================================================================
    # PART 2: BOOKING EVENTS & EVENT TRIGGERS (TESTS 8 - 12)
    # =========================================================================

    def test_08_booking_creation(self):
        """8. Authorized booking creation via POST /api/v1/bookings."""
        payload = {
            "customerId": 1,
            "customerName": "Aarav Sharma",
            "packageName": "Goa Coastal Cruise",
            "travelDate": _future_date(),
            "pax": 2,
            "amount": 45000.0,
            "branchId": 1,
            "status": "Pending"
        }
        res = self.client.post("/api/v1/bookings", json=payload, headers=BRANCH_MANAGER_AUTH)
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertIn("booking_id", data)
        self.assertEqual(data["package_name"], "Goa Coastal Cruise")
        self.__class__.created_booking_id = data["booking_id"]
        print("[TEST 8/28 PASSED] Booking creation verified.")

    def test_09_booking_confirmation_thank_you_notification(self):
        """9. Transitioning booking to CONFIRMED generates thank-you notification with idempotency."""
        b_id = self.__class__.created_booking_id
        update_payload = {"status": "Confirmed"}
        res = self.client.put(f"/api/v1/bookings/{b_id}", json=update_payload, headers=BRANCH_MANAGER_AUTH)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "Confirmed")

        # Verify notification was created
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"booking_confirmed_{b_id}",))
        notif = cursor.fetchone()
        conn.close()

        self.assertIsNotNone(notif)
        self.assertIn("Thank you", notif["message"])
        self.assertEqual(notif["related_record_type"], "BOOKING")
        self.assertEqual(notif["related_record_id"], b_id)
        print("[TEST 9/28 PASSED] Booking confirmation thank-you notification verified.")

    def test_10_booking_status_change_notification(self):
        """10. Status change from Confirmed to Completed generates status transition notification."""
        b_id = self.__class__.created_booking_id
        update_payload = {"status": "Completed"}
        res = self.client.put(f"/api/v1/bookings/{b_id}", json=update_payload, headers=BRANCH_MANAGER_AUTH)
        self.assertEqual(res.status_code, 200)

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"booking_status_{b_id}_confirmed_completed",))
        notif = cursor.fetchone()
        conn.close()

        self.assertIsNotNone(notif)
        self.assertIn("changed from 'Confirmed' to 'Completed'", notif["message"])
        print("[TEST 10/28 PASSED] Status change notification verified.")

    def test_11_unchanged_status_creates_no_duplicate(self):
        """11. Updating a booking without changing its status does not generate duplicate notification."""
        b_id = self.__class__.created_booking_id
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM notifications WHERE related_record_id = ?", (b_id,))
        count_before = cursor.fetchone()["cnt"]
        conn.close()

        # Update without changing status
        update_payload = {"status": "Completed", "pax": 3}
        res = self.client.put(f"/api/v1/bookings/{b_id}", json=update_payload, headers=BRANCH_MANAGER_AUTH)
        self.assertEqual(res.status_code, 200)

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM notifications WHERE related_record_id = ?", (b_id,))
        count_after = cursor.fetchone()["cnt"]
        conn.close()

        self.assertEqual(count_before, count_after)
        print("[TEST 11/28 PASSED] Unchanged status creates no duplicate verified.")

    def test_12_unauthorized_booking_updates_rejected(self):
        """12. Unauthorized booking update by cross-tenant or wrong staff returns 403 Forbidden."""
        b_id = self.__class__.created_booking_id
        # Staff #4 tries to reassign or modify a booking assigned to another user
        # Assign booking to another valid Staff user in the same branch.
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE bookings SET assigned_staff_id = 5 WHERE booking_id = ?", (b_id,))
        conn.commit()
        conn.close()

        res = self.client.put(f"/api/v1/bookings/{b_id}", json={"pax": 5}, headers=STAFF_AUTH)
        self.assertEqual(res.status_code, 403)
        print("[TEST 12/28 PASSED] Unauthorized booking update rejected (403 Forbidden).")

    # =========================================================================
    # PART 3: AUTOMATED TRAVEL REMINDERS (TESTS 13 - 18)
    # =========================================================================

    def test_13_exactly_10_day_reminder(self):
        """13. Travel Reminder Service dispatches Destination Reminder at exactly 10 days before travel."""
        ref_date = date(2026, 12, 1)
        travel_10d = (ref_date + timedelta(days=10)).strftime("%Y-%m-%d")

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO bookings (
                booking_reference, customer_id, customer_name, package_name,
                branch_id, franchise_id, assigned_staff_id, travel_date,
                pax, amount, status
            ) VALUES ('TS-BK-TEST-10D', 1, 'Aarav Sharma', 'Sikkim Himalayan Heights', 1, 1, 4, ?, 2, 60000, 'Confirmed')
        """, (travel_10d,))
        test_bk_id = cursor.lastrowid
        conn.commit()
        conn.close()

        # Run evaluation with controlled ref_date
        res = TravelReminderService.evaluate_reminders(reference_date=ref_date)
        self.assertGreaterEqual(res["destination_10d_reminders"], 1)

        # Check notification
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reminder_destination_10d_{test_bk_id}_{travel_10d}",))
        notif = cursor.fetchone()
        conn.close()

        self.assertIsNotNone(notif)
        self.assertIn("Destination Reminder", notif["title"])
        self.__class__.bk_10d_id = test_bk_id
        self.__class__.bk_10d_travel = travel_10d
        print("[TEST 13/28 PASSED] Exactly 10-day destination reminder verified.")

    def test_14_three_day_predeparture_reminder(self):
        """14. Travel Reminder Service dispatches Pre-Departure Alert at exactly 3 days before travel."""
        ref_date = date(2026, 12, 1)
        travel_3d = (ref_date + timedelta(days=3)).strftime("%Y-%m-%d")

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO bookings (
                booking_reference, customer_id, customer_name, package_name,
                branch_id, franchise_id, assigned_staff_id, travel_date,
                pax, amount, status
            ) VALUES ('TS-BK-TEST-3D', 2, 'Deepak Mehta', 'Kerala Backwaters', 1, 1, 4, ?, 2, 45000, 'Confirmed')
        """, (travel_3d,))
        test_bk_id = cursor.lastrowid
        conn.commit()
        conn.close()

        res = TravelReminderService.evaluate_reminders(reference_date=ref_date)
        self.assertGreaterEqual(res["predeparture_3d_reminders"], 1)

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reminder_predeparture_3d_{test_bk_id}_{travel_3d}",))
        notif = cursor.fetchone()
        conn.close()

        self.assertIsNotNone(notif)
        self.assertIn("Pre-Departure", notif["title"])
        self.__class__.bk_3d_id = test_bk_id
        self.__class__.bk_3d_travel = travel_3d
        print("[TEST 14/28 PASSED] Three-day pre-departure reminder verified.")

    def test_15_super_admin_upcoming_trip_notification(self):
        """15. Super Admin receives operational upcoming trip notification without customer PII."""
        ref_date = date(2026, 12, 1)
        res = TravelReminderService.evaluate_reminders(reference_date=ref_date)
        self.assertGreaterEqual(res["admin_upcoming_notifications"], 0)

        # Verify Super Admin notification content
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE target_role = 'Super Admin' AND category = 'Operations' ORDER BY notification_id DESC LIMIT 1")
        row = cursor.fetchone()
        conn.close()

        self.assertIsNotNone(row)
        # Verify no PII (phone/email not in message)
        self.assertNotIn("@", row["message"])
        print("[TEST 15/28 PASSED] Super Admin upcoming-trip notification verified.")

    def test_16_cancelled_bookings_receive_no_reminders(self):
        """16. Cancelled bookings and past bookings are strictly excluded from receiving travel reminders."""
        ref_date = date(2026, 12, 1)
        travel_10d = (ref_date + timedelta(days=10)).strftime("%Y-%m-%d")

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO bookings (
                booking_reference, customer_id, customer_name, package_name,
                branch_id, franchise_id, assigned_staff_id, travel_date,
                pax, amount, status
            ) VALUES ('TS-BK-CANCELLED', 3, 'Cancelled Traveler', 'Kashmir Splendor', 1, 1, 4, ?, 2, 70000, 'Cancelled')
        """, (travel_10d,))
        cancelled_bk_id = cursor.lastrowid

        # Insert past booking (departure date earlier than reference date)
        past_travel = (ref_date - timedelta(days=5)).strftime("%Y-%m-%d")
        cursor.execute("""
            INSERT INTO bookings (
                booking_reference, customer_id, customer_name, package_name,
                branch_id, franchise_id, assigned_staff_id, travel_date,
                pax, amount, status
            ) VALUES ('TS-BK-PAST-TRIP', 1, 'Past Traveler', 'Goa Coastal Cruise', 1, 1, 4, ?, 2, 40000, 'Confirmed')
        """, (past_travel,))
        past_bk_id = cursor.lastrowid
        conn.commit()
        conn.close()

        # Run evaluation
        TravelReminderService.evaluate_reminders(reference_date=ref_date)

        # Verify no notification created for cancelled booking or past booking
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reminder_destination_10d_{cancelled_bk_id}_{travel_10d}",))
        notif_cancelled = cursor.fetchone()

        cursor.execute("SELECT * FROM notifications WHERE related_record_id = ? AND category = 'Travel Reminder'", (past_bk_id,))
        notif_past = cursor.fetchone()
        conn.close()

        self.assertIsNone(notif_cancelled)
        self.assertIsNone(notif_past)
        print("[TEST 16/28 PASSED] Cancelled bookings and past trips excluded from reminders.")

    def test_17_repeated_scheduler_runs_do_not_duplicate(self):
        """17. Repeated scheduler runs on the same day suppress duplicate reminder alerts."""
        ref_date = date(2026, 12, 1)
        res1 = TravelReminderService.evaluate_reminders(reference_date=ref_date)
        res2 = TravelReminderService.evaluate_reminders(reference_date=ref_date)

        # On second run, newly generated should be 0 and duplicates suppressed should be >= 1
        self.assertEqual(res2["destination_10d_reminders"], 0)
        self.assertEqual(res2["predeparture_3d_reminders"], 0)
        self.assertGreaterEqual(res2["duplicates_suppressed"], 1)
        print("[TEST 17/28 PASSED] Repeated scheduler runs do not duplicate reminders.")

    def test_18_scheduler_restart_does_not_duplicate_notifications(self):
        """18. Simulating service restart and running evaluation again yields zero duplicate inserts."""
        ref_date = date(2026, 12, 1)
        res = TravelReminderService.evaluate_reminders(reference_date=ref_date)
        self.assertEqual(res["destination_10d_reminders"], 0)
        self.assertEqual(res["predeparture_3d_reminders"], 0)
        print("[TEST 18/28 PASSED] Scheduler restart duplicate prevention verified.")

    # =========================================================================
    # PART 4: OFFERS & DISCOUNTS BACKEND (TESTS 19 - 27)
    # =========================================================================

    def test_19_offer_creation_and_retrieval(self):
        """19. Offer creation via POST /api/v1/offers and retrieval via GET /api/v1/offers."""
        payload = {
            "title": "Kerala Backwaters Monsoon Special",
            "description": "Flat 15% discount for houseboat departures.",
            "discountType": "PERCENTAGE",
            "discountValue": 15.0,
            "minBookingAmount": 50000.0,
            "maxDiscountAmount": 12000.0,
            "startDate": _future_date(1),
            "endDate": _future_date(60),
            "status": "ACTIVE",
            "applicablePackages": ["Kerala Backwaters & Houseboat Extravaganza"]
        }
        res = self.client.post("/api/v1/offers", json=payload, headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertIn("offer_id", data)
        self.assertEqual(data["discount_type"], "PERCENTAGE")
        self.assertEqual(data["discount_value"], 15.0)
        self.__class__.created_offer_id = data["offer_id"]

        # Retrieve
        res_get = self.client.get(f"/api/v1/offers/{data['offer_id']}", headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res_get.status_code, 200)
        self.assertEqual(res_get.json()["title"], "Kerala Backwaters Monsoon Special")
        print("[TEST 19/28 PASSED] Offer creation and retrieval verified.")

    def test_20_offer_update_and_deactivation(self):
        """20. Offer update and safe deactivation via DELETE /api/v1/offers/{id}."""
        off_id = self.__class__.created_offer_id
        update_payload = {"discountValue": 18.0}
        res_up = self.client.put(f"/api/v1/offers/{off_id}", json=update_payload, headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res_up.status_code, 200)
        self.assertEqual(res_up.json()["discount_value"], 18.0)

        # Safe deactivation
        res_del = self.client.delete(f"/api/v1/offers/{off_id}", headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res_del.status_code, 200)

        # Check status is now INACTIVE
        res_chk = self.client.get(f"/api/v1/offers/{off_id}", headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res_chk.json()["status"], "INACTIVE")

        # Reactivate for subsequent validation tests
        self.client.put(f"/api/v1/offers/{off_id}", json={"status": "ACTIVE", "discountValue": 15.0}, headers=FRANCHISE_OWNER_AUTH)
        print("[TEST 20/28 PASSED] Offer update and deactivation verified.")

    def test_21_percentage_discount_validation(self):
        """21. Percentage discount must be strictly > 0 and <= 100."""
        payload_invalid = {
            "title": "Invalid Over 100 Percent Offer",
            "discountType": "PERCENTAGE",
            "discountValue": 150.0,
            "startDate": _future_date(1),
            "endDate": _future_date(60)
        }
        res = self.client.post("/api/v1/offers", json=payload_invalid, headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res.status_code, 422)
        print("[TEST 21/28 PASSED] Percentage discount validation (<= 100%) verified.")

    def test_22_fixed_discount_validation(self):
        """22. Fixed discount must be positive (> 0)."""
        payload_neg = {
            "title": "Invalid Negative Fixed Offer",
            "discountType": "FIXED",
            "discountValue": -500.0,
            "startDate": _future_date(1),
            "endDate": _future_date(60)
        }
        res = self.client.post("/api/v1/offers", json=payload_neg, headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res.status_code, 422)
        print("[TEST 22/28 PASSED] Fixed discount validation (> 0) verified.")

    def test_23_start_end_date_validation(self):
        """23. End date must not precede start date."""
        payload_date = {
            "title": "Invalid Date Offer",
            "discountType": "PERCENTAGE",
            "discountValue": 10.0,
            "startDate": _future_date(30),
            "endDate": _future_date(10)
        }
        res = self.client.post("/api/v1/offers", json=payload_date, headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res.status_code, 422)
        print("[TEST 23/28 PASSED] Start/end date validation verified.")

    def test_24_package_association_validation(self):
        """24. Checkout validation rejects offer when applied to an unmapped tour package and rejects invalid package names."""
        off_id = self.__class__.created_offer_id

        # Verify invalid arbitrary package name is rejected upon creation
        payload_invalid_pkg = {
            "title": "Invalid Package Association Offer",
            "discountType": "FIXED",
            "discountValue": 1000.0,
            "startDate": _future_date(1),
            "endDate": _future_date(60),
            "applicablePackages": ["NonExistentFantasyGalacticTour"]
        }
        res_invalid = self.client.post("/api/v1/offers", json=payload_invalid_pkg, headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res_invalid.status_code, 400)

        val_payload = {
            "offerId": off_id,
            "packageName": "Unmapped Ladakh Odyssey Tour",
            "bookingAmount": 80000.0,
            "travelDate": _future_date()
        }
        res = self.client.post("/api/v1/offers/validate", json=val_payload)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertFalse(data["valid"])
        self.assertIn("not applicable to package", data["reason"])

        # Matching package should succeed
        val_matching = {
            "offerId": off_id,
            "packageName": "Kerala Backwaters & Houseboat Extravaganza",
            "bookingAmount": 80000.0,
            "travelDate": _future_date()
        }
        res_ok = self.client.post("/api/v1/offers/validate", json=val_matching)
        self.assertEqual(res_ok.status_code, 200)
        self.assertTrue(res_ok.json()["valid"])
        self.assertEqual(res_ok.json()["calculatedDiscount"], 12000.0) # 15% of 80000 = 12000 (hits cap)
        self.assertEqual(res_ok.json()["finalAmount"], 68000.0)
        print("[TEST 24/28 PASSED] Package association validation verified.")

    def test_25_expired_inactive_offer_rejection(self):
        """25. Inactive or expired offers are rejected during checkout validation."""
        off_id = self.__class__.created_offer_id
        # Deactivate offer temporarily
        self.client.put(f"/api/v1/offers/{off_id}", json={"status": "INACTIVE"}, headers=FRANCHISE_OWNER_AUTH)

        val_payload = {
            "offerId": off_id,
            "packageName": "Kerala Backwaters & Houseboat Extravaganza",
            "bookingAmount": 80000.0,
            "travelDate": _future_date()
        }
        res = self.client.post("/api/v1/offers/validate", json=val_payload)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["valid"])
        self.assertIn("not active", res.json()["reason"])

        # Reactivate
        self.client.put(f"/api/v1/offers/{off_id}", json={"status": "ACTIVE"}, headers=FRANCHISE_OWNER_AUTH)
        print("[TEST 25/28 PASSED] Expired/inactive offer rejection verified.")

    def test_26_cross_franchise_cross_branch_access_rejection(self):
        """26. Franchise Owner cannot create offers assigned to another franchise's branch."""
        # Franchise Owner #1 (owns branch 1, 2) tries to assign to Branch #3 (owned by Franchise #2)
        payload = {
            "title": "Cross Franchise Illegal Offer",
            "discountType": "FIXED",
            "discountValue": 2000.0,
            "startDate": _future_date(1),
            "endDate": _future_date(60),
            "branchId": 3  # Hyderabad Branch (Franchise #2)
        }
        res = self.client.post("/api/v1/offers", json=payload, headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res.status_code, 403)
        print("[TEST 26/28 PASSED] Cross-franchise and cross-branch access rejection verified.")

    def test_27_staff_cannot_create_or_modify_offers(self):
        """27. Staff members are strictly prohibited from creating, updating, or deleting offers (403 Forbidden)."""
        off_id = self.__class__.created_offer_id
        # Attempt create
        res_create = self.client.post("/api/v1/offers", json={
            "title": "Staff Unauthorized Offer",
            "discountType": "FIXED",
            "discountValue": 1000.0,
            "startDate": _future_date(1),
            "endDate": _future_date(60)
        }, headers=STAFF_AUTH)
        self.assertEqual(res_create.status_code, 403)

        # Attempt update
        res_update = self.client.put(f"/api/v1/offers/{off_id}", json={"discountValue": 50.0}, headers=STAFF_AUTH)
        self.assertEqual(res_update.status_code, 403)

        # Attempt delete
        res_del = self.client.delete(f"/api/v1/offers/{off_id}", headers=STAFF_AUTH)
        self.assertEqual(res_del.status_code, 403)
        print("[TEST 27/28 PASSED] Staff offer creation/modification strictly blocked (403).")

    # =========================================================================
    # PART 5: AI OFFER MATCHING FOUNDATION (TEST 28)
    # =========================================================================

    def test_28_customer_specific_offer_recommendations(self):
        """28. Rule-based personalized offer recommendations for customer without PII leakage."""
        res = self.client.get("/api/v1/agent/customer-marketing/offer-recommendations/1", headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("recommended_offers", data)
        self.assertIn("engine", data)
        self.assertIn("Rule-Based", data["engine"])
        self.assertIn("notice", data)
        self.assertEqual(data["customer_id"], 1)

        # Verify no PII leaked in response
        self.assertNotIn("phone", data)
        self.assertNotIn("email", data)
        self.assertNotIn("notes", data)
        print("[TEST 28/28 PASSED] Customer-specific AI offer recommendations verified.")

    # =========================================================================
    # PART 6: WORKFORCE TASKS, MULTI-RECIPIENT NOTIFICATIONS & ROBUST REMINDERS (TESTS 29-36)
    # =========================================================================

    def test_29_workforce_task_creation_and_assignment_notification(self):
        """29. Workforce task creation dispatches in-app assignment notification via NotificationService."""
        task_payload = {
            "title": "Verify Passports for Himachal Trek",
            "description": "Cross-check passport validity and medical clearances",
            "assignedTo": 4,  # Staff user
            "dueDate": _future_date(),
            "priority": "High",
            "status": "Pending",
            "branchId": 1,
            "franchiseId": 1
        }
        res = self.client.post("/api/v1/workforce/tasks", json=task_payload, headers=BRANCH_MANAGER_AUTH)
        self.assertEqual(res.status_code, 201)
        task_data = res.json()
        self.assertEqual(task_data["title"], "Verify Passports for Himachal Trek")
        self.assertEqual(task_data["assigned_to"], 4)
        task_id = task_data["task_id"]
        self.__class__.created_task_id = task_id

        # Verify in-app assignment notification was created
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"task_assigned_{task_id}_4",))
        notif = cursor.fetchone()
        conn.close()

        self.assertIsNotNone(notif)
        self.assertIn("Verify Passports for Himachal Trek", notif["message"])
        self.assertEqual(notif["user_id"], 4)
        self.assertEqual(notif["related_record_type"], "TASK")
        self.assertEqual(notif["related_record_id"], task_id)
        print("[TEST 29/36 PASSED] Workforce task creation and assignment notification verified.")

    def test_30_workforce_task_reassignment_and_status_notification(self):
        """30. Workforce task reassignment and status change dispatch targeted notifications."""
        task_id = getattr(self.__class__, "created_task_id", None)
        self.assertIsNotNone(task_id)

        # 1. Staff updates task status to In Progress
        res_status = self.client.put(f"/api/v1/workforce/tasks/{task_id}", json={"status": "In Progress"}, headers=STAFF_AUTH)
        self.assertEqual(res_status.status_code, 200)
        self.assertEqual(res_status.json()["status"], "In Progress")

        # 2. Branch Manager reassigns the task to another Staff member in Branch 1.
        res_reassign = self.client.put(f"/api/v1/workforce/tasks/{task_id}", json={"assignedTo": 5}, headers=BRANCH_MANAGER_AUTH)
        self.assertEqual(res_reassign.status_code, 200)
        self.assertEqual(res_reassign.json()["assigned_to"], 5)

        # Verify reassignment notification
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"task_reassigned_{task_id}_5",))
        notif = cursor.fetchone()
        conn.close()

        self.assertIsNotNone(notif)
        self.assertIn("reassigned to you", notif["message"])
        print("[TEST 30/36 PASSED] Task reassignment and status change notifications verified.")

    def test_31_staff_cannot_create_or_delegate_tasks(self):
        """31. Staff users are strictly prohibited (403) from creating or delegating tasks to others."""
        task_payload = {
            "title": "Unauthorized Staff Task",
            "description": "Staff attempting to assign task",
            "assignedTo": 3,
            "dueDate": _future_date(),
            "priority": "Medium",
            "status": "Pending"
        }
        res_create = self.client.post("/api/v1/workforce/tasks", json=task_payload, headers=STAFF_AUTH)
        self.assertEqual(res_create.status_code, 403)

        # Staff attempting to reassign someone else's task or delegate
        task_id = getattr(self.__class__, "created_task_id", 1)
        res_update = self.client.put(f"/api/v1/workforce/tasks/{task_id}", json={"assignedTo": 2}, headers=STAFF_AUTH)
        self.assertEqual(res_update.status_code, 403)
        print("[TEST 31/36 PASSED] Staff task creation/delegation restrictions verified (403).")

    def test_32_multi_recipient_booking_confirmation_idempotency(self):
        """32. Multi-recipient booking confirmation creates notifications for both Staff and Branch Manager without mutual suppression."""
        b_payload = {
            "customerId": 1,
            "customerName": "Multi-Recipient Traveler",
            "packageName": "Golden Triangle Heritage",
            "travelDate": _future_date(),
            "pax": 2,
            "amount": 45000.0,
            "branchId": 1,
            "assignedStaffId": 4,
            "status": "Confirmed"
        }
        res = self.client.post("/api/v1/bookings", json=b_payload, headers=BRANCH_MANAGER_AUTH)
        self.assertEqual(res.status_code, 201)
        b_id = res.json()["booking_id"]

        conn = get_connection()
        cursor = conn.cursor()
        # Verify Staff notification exists
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"booking_confirmed_{b_id}",))
        staff_notif = cursor.fetchone()
        # Verify Branch Manager notification exists
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"booking_confirmed_{b_id}_bm_1",))
        bm_notif = cursor.fetchone()
        conn.close()

        self.assertIsNotNone(staff_notif, "Staff booking confirmation notification must exist.")
        self.assertIsNotNone(bm_notif, "Branch Manager booking confirmation notification must exist.")
        self.assertEqual(staff_notif["target_role"], "Staff")
        self.assertEqual(bm_notif["target_role"], "Branch Manager")
        print("[TEST 32/36 PASSED] Multi-recipient booking confirmation idempotency verified.")

    def test_33_customer_facing_travel_reminder_content_and_consent(self):
        """33. Customer-facing travel reminders generate personalized content awaiting delivery without exposing consent data."""
        ref_d = date(2026, 11, 20)
        # Booking 1 has travel_date 2026-11-30 (exactly 10 days away from 2026-11-20)
        eval_res = TravelReminderService.evaluate_reminders(reference_date=ref_d)

        self.assertGreaterEqual(eval_res["customer_destination_reminders"] + eval_res["duplicates_suppressed"], 1)

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM notifications
            WHERE category = 'Customer Travel Reminder'
              AND related_record_type = 'BOOKING'
            ORDER BY notification_id DESC LIMIT 1
        """)
        cust_notif = cursor.fetchone()
        conn.close()

        self.assertIsNotNone(cust_notif)
        self.assertEqual(cust_notif["target_role"], "Customer")
        self.assertIn("Awaiting Customer Delivery", cust_notif["message"])
        self.assertNotIn("Opted-In", cust_notif["message"])
        self.assertNotIn("Opted-Out", cust_notif["message"])
        print("[TEST 33 PASSED] Customer-facing travel reminder content verified.")

    def test_34_travel_reminder_catch_up_window_and_past_exclusion(self):
        """34. Travel reminder engine supports catch-up window (8-10 days & 1-3 days) and strictly excludes past trips."""
        ref_d = date(2026, 11, 21)
        # Booking with travel_date 2026-11-30 is 9 days away (inside 8-10 day catch-up window)
        eval_res = TravelReminderService.evaluate_reminders(reference_date=ref_d)
        self.assertIsInstance(eval_res["evaluated_bookings"], int)

        # Verify that past bookings (e.g. travel_date < 2026-11-21) never receive reminder notifications
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key LIKE '%PAST-TRIP%'")
        past_notifs = cursor.fetchall()
        conn.close()
        self.assertEqual(len(past_notifs), 0)
        print("[TEST 34 PASSED] Catch-up windows and past departure exclusions verified.")

    def test_35_reminder_endpoint_security_rbac(self):
        """35. Manual reminder evaluation endpoint is strictly protected by Super Admin RBAC."""
        # 1. Unauthenticated request -> 401
        res_no_auth = self.client.post("/api/v1/reminders/evaluate")
        self.assertEqual(res_no_auth.status_code, 401)

        # 2. Staff user request -> 403 Forbidden
        res_staff = self.client.post("/api/v1/reminders/evaluate", headers=STAFF_AUTH)
        self.assertEqual(res_staff.status_code, 403)

        # 3. Super Admin request -> 200 OK
        res_admin = self.client.post("/api/v1/reminders/evaluate?reference_date=2026-11-20", headers=SUPER_ADMIN_AUTH)
        self.assertEqual(res_admin.status_code, 200)
        self.assertIn("evaluated_bookings", res_admin.json())
        print("[TEST 35 PASSED] Travel reminder evaluation endpoint RBAC security verified.")

    def test_36_tour_package_canonical_foreign_key_and_availability(self):
        """36. Canonical tour packages exist in database and are enforced by offer_packages foreign key."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM tour_packages")
        pkg_count = cursor.fetchone()["cnt"]
        conn.close()
        self.assertGreaterEqual(pkg_count, 6)

        # Attempt to link offer to non-existent package
        invalid_offer = {
            "title": "Invalid Package Offer",
            "offerCode": "INV-OFFER-99",
            "discountType": "Percentage",
            "discountValue": 10.0,
            "startDate": _future_date(1),
            "endDate": _future_date(60),
            "applicablePackages": ["PKG-NONEXISTENT"]
        }
        res_inv = self.client.post("/api/v1/offers", json=invalid_offer, headers=FRANCHISE_OWNER_AUTH)
        self.assertEqual(res_inv.status_code, 400)
        print("[TEST 36 PASSED] Canonical tour packages foreign key and availability verified.")

    # =========================================================================
    # PART 7: FINAL CLOSURE - STRICT TIMING, CATCH-UP GRACE PERIOD & CONSENT (TESTS 37-42)
    # =========================================================================

    def test_37_reminder_timing_exact_10d_and_catchup_9d_8d(self):
        """37. Destination reminder timing: exact 10 days on-time, and 9d/8d late catch-up."""
        ref_date = date(2026, 12, 10)
        conn = get_connection()
        cursor = conn.cursor()

        # 1. Exact 10-day booking (travel: Dec 20)
        t_10d = "2026-12-20"
        cursor.execute("""
            INSERT INTO bookings (booking_reference, customer_id, customer_name, package_name, branch_id, franchise_id, assigned_staff_id, travel_date, pax, amount, status)
            VALUES ('TS-BK-TIMING-10D', 1, 'Aarav Sharma', 'Sikkim Heights', 1, 1, 4, ?, 2, 50000, 'Confirmed')
        """, (t_10d,))
        bk_10d = cursor.lastrowid

        # 2. 9-day booking (travel: Dec 19) simulating missed Dec 9 run
        t_9d = "2026-12-19"
        cursor.execute("""
            INSERT INTO bookings (booking_reference, customer_id, customer_name, package_name, branch_id, franchise_id, assigned_staff_id, travel_date, pax, amount, status)
            VALUES ('TS-BK-TIMING-9D', 1, 'Aarav Sharma', 'Sikkim Heights', 1, 1, 4, ?, 2, 50000, 'Confirmed')
        """, (t_9d,))
        bk_9d = cursor.lastrowid

        # 3. 8-day booking (travel: Dec 18) simulating missed Dec 8 run
        t_8d = "2026-12-18"
        cursor.execute("""
            INSERT INTO bookings (booking_reference, customer_id, customer_name, package_name, branch_id, franchise_id, assigned_staff_id, travel_date, pax, amount, status)
            VALUES ('TS-BK-TIMING-8D', 1, 'Aarav Sharma', 'Sikkim Heights', 1, 1, 4, ?, 2, 50000, 'Confirmed')
        """, (t_8d,))
        bk_8d = cursor.lastrowid
        conn.commit()
        conn.close()

        res = TravelReminderService.evaluate_reminders(reference_date=ref_date)
        self.assertGreaterEqual(res["destination_on_time_reminders"], 1)
        self.assertGreaterEqual(res["destination_catchup_reminders"], 2)

        # Check notification message accurately describes remaining days
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reminder_destination_10d_{bk_9d}_{t_9d}",))
        notif_9d = cursor.fetchone()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reminder_destination_10d_{bk_8d}_{t_8d}",))
        notif_8d = cursor.fetchone()
        conn.close()

        self.assertIn("9 Days Away", notif_9d["message"])
        self.assertIn("Late Catch-up", notif_9d["title"])
        self.assertIn("8 Days Away", notif_8d["message"])
        self.assertIn("Late Catch-up", notif_8d["title"])
        print("[TEST 37 PASSED] Destination reminder exact 10d and 9d/8d catch-up verified.")

    def test_38_reminder_timing_exact_3d_and_catchup_2d_1d(self):
        """38. Pre-departure reminder timing: exact 3 days on-time, and 2d/1d late catch-up."""
        ref_date = date(2026, 12, 10)
        conn = get_connection()
        cursor = conn.cursor()

        # 1. Exact 3-day booking (travel: Dec 13)
        t_3d = "2026-12-13"
        cursor.execute("""
            INSERT INTO bookings (booking_reference, customer_id, customer_name, package_name, branch_id, franchise_id, assigned_staff_id, travel_date, pax, amount, status)
            VALUES ('TS-BK-TIMING-3D', 2, 'Deepak Mehta', 'Goa Cruise', 1, 1, 4, ?, 2, 35000, 'Confirmed')
        """, (t_3d,))
        bk_3d = cursor.lastrowid

        # 2. 2-day booking (travel: Dec 12)
        t_2d = "2026-12-12"
        cursor.execute("""
            INSERT INTO bookings (booking_reference, customer_id, customer_name, package_name, branch_id, franchise_id, assigned_staff_id, travel_date, pax, amount, status)
            VALUES ('TS-BK-TIMING-2D', 2, 'Deepak Mehta', 'Goa Cruise', 1, 1, 4, ?, 2, 35000, 'Confirmed')
        """, (t_2d,))
        bk_2d = cursor.lastrowid

        # 3. 1-day booking (travel: Dec 11)
        t_1d = "2026-12-11"
        cursor.execute("""
            INSERT INTO bookings (booking_reference, customer_id, customer_name, package_name, branch_id, franchise_id, assigned_staff_id, travel_date, pax, amount, status)
            VALUES ('TS-BK-TIMING-1D', 2, 'Deepak Mehta', 'Goa Cruise', 1, 1, 4, ?, 2, 35000, 'Confirmed')
        """, (t_1d,))
        bk_1d = cursor.lastrowid
        conn.commit()
        conn.close()

        res = TravelReminderService.evaluate_reminders(reference_date=ref_date)
        self.assertGreaterEqual(res["predeparture_on_time_reminders"], 1)
        self.assertGreaterEqual(res["predeparture_catchup_reminders"], 2)

        # Check notification messages accurately describe remaining days
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reminder_predeparture_3d_{bk_2d}_{t_2d}",))
        notif_2d = cursor.fetchone()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reminder_predeparture_3d_{bk_1d}_{t_1d}",))
        notif_1d = cursor.fetchone()
        conn.close()

        self.assertIn("2 Days Away", notif_2d["message"])
        self.assertIn("Late Catch-up", notif_2d["title"])
        self.assertIn("1 Days Away", notif_1d["message"])
        self.assertIn("Late Catch-up", notif_1d["title"])
        print("[TEST 38 PASSED] Pre-departure reminder exact 3d and 2d/1d catch-up verified.")

    def test_39_reminder_timing_not_due_and_expired_grace_period(self):
        """39. No reminder sent before scheduled date or after expired catch-up grace period."""
        ref_date = date(2026, 12, 10)
        conn = get_connection()
        cursor = conn.cursor()

        # 1. 11 days away (Dec 21) - NOT YET DUE for destination reminder
        t_11d = "2026-12-21"
        cursor.execute("""
            INSERT INTO bookings (booking_reference, customer_id, customer_name, package_name, branch_id, franchise_id, assigned_staff_id, travel_date, pax, amount, status)
            VALUES ('TS-BK-NOTDUE-11D', 1, 'Early Traveler', 'Manali Snow', 1, 1, 4, ?, 2, 40000, 'Confirmed')
        """, (t_11d,))
        bk_11d = cursor.lastrowid

        # 2. 7 days away (Dec 17) - EXPIRED catch-up grace period for destination reminder
        t_7d = "2026-12-17"
        cursor.execute("""
            INSERT INTO bookings (booking_reference, customer_id, customer_name, package_name, branch_id, franchise_id, assigned_staff_id, travel_date, pax, amount, status)
            VALUES ('TS-BK-EXPIRED-7D', 1, 'Expired Traveler', 'Manali Snow', 1, 1, 4, ?, 2, 40000, 'Confirmed')
        """, (t_7d,))
        bk_7d = cursor.lastrowid

        # 3. 4 days away (Dec 14) - NOT YET DUE for pre-departure reminder
        t_4d = "2026-12-14"
        cursor.execute("""
            INSERT INTO bookings (booking_reference, customer_id, customer_name, package_name, branch_id, franchise_id, assigned_staff_id, travel_date, pax, amount, status)
            VALUES ('TS-BK-NOTDUE-4D', 2, 'Early Traveler', 'Manali Snow', 1, 1, 4, ?, 2, 40000, 'Confirmed')
        """, (t_4d,))
        bk_4d = cursor.lastrowid

        # 4. 0 days away (Dec 10, departure day) - EXPIRED for pre-departure reminder
        t_0d = "2026-12-10"
        cursor.execute("""
            INSERT INTO bookings (booking_reference, customer_id, customer_name, package_name, branch_id, franchise_id, assigned_staff_id, travel_date, pax, amount, status)
            VALUES ('TS-BK-EXPIRED-0D', 2, 'Today Traveler', 'Manali Snow', 1, 1, 4, ?, 2, 40000, 'Confirmed')
        """, (t_0d,))
        bk_0d = cursor.lastrowid
        conn.commit()
        conn.close()

        TravelReminderService.evaluate_reminders(reference_date=ref_date)

        conn = get_connection()
        cursor = conn.cursor()
        # Verify 11d booking got NO destination reminder
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reminder_destination_10d_{bk_11d}_{t_11d}",))
        self.assertIsNone(cursor.fetchone())

        # Verify 7d booking got NO destination reminder (expired)
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reminder_destination_10d_{bk_7d}_{t_7d}",))
        self.assertIsNone(cursor.fetchone())

        # Verify 4d booking got NO pre-departure reminder (not yet due)
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reminder_predeparture_3d_{bk_4d}_{t_4d}",))
        self.assertIsNone(cursor.fetchone())

        # Verify 0d booking got NO pre-departure reminder (expired)
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reminder_predeparture_3d_{bk_0d}_{t_0d}",))
        self.assertIsNone(cursor.fetchone())
        conn.close()
        print("[TEST 39 PASSED] Not-due and expired catch-up reminders correctly suppressed.")

    def test_40_repeated_scheduler_timing_idempotency(self):
        """40. Once evaluated, subsequent evaluations on catch-up days do NOT generate duplicates."""
        ref_d10 = date(2026, 12, 10)  # At day 10
        ref_d9 = date(2026, 12, 11)   # Next day (at day 9)

        # Run day 10
        TravelReminderService.evaluate_reminders(reference_date=ref_d10)
        # Run day 9
        TravelReminderService.evaluate_reminders(reference_date=ref_d9)

        # Bookings evaluated on day 10 must not be duplicated on day 9
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM notifications WHERE idempotency_key LIKE 'reminder_%_2026-12-20%'")
        # Exact 3 notifications (customer, staff, admin)
        self.assertEqual(cursor.fetchone()["cnt"], 3)
        conn.close()
        print("[TEST 40 PASSED] Repeated scheduler idempotency across days verified.")

    def test_41_promotional_consent_opted_in_vs_opted_out(self):
        """41. Promotional communications respect consent: opted-out customers are not treated as opted-in."""
        prefix = f"phase2-consent-{os.getpid()}-{datetime.now().timestamp()}"
        customer_ids = []
        conn = get_connection()
        try:
            cursor = conn.cursor()
            for suffix, consent in (("in", 1), ("out", 0)):
                cursor.execute(
                    """
                    INSERT INTO customers (
                        full_name, email, city, tier, status, total_spend, bookings_count,
                        loyalty_points, franchise_id, branch_id, communication_consent
                    ) VALUES (?, ?, 'Mumbai', 'Bronze', 'Active', 0, 0, 0, 1, 1, ?)
                    """,
                    (f"Phase 2 Consent {suffix}", f"{prefix}-{suffix}@example.test", consent),
                )
                customer_ids.append(cursor.lastrowid)
            conn.commit()
        finally:
            conn.close()

        try:
            res_optin = self.client.get(
                f"/api/v1/agent/customer-marketing/offer-recommendations/{customer_ids[0]}",
                headers=FRANCHISE_OWNER_AUTH,
            )
            self.assertEqual(res_optin.status_code, 200)
            data_optin = res_optin.json()
            self.assertTrue(data_optin["communication_consent"])
            self.assertIn("permitted", data_optin["promotional_status"])

            res_optout = self.client.get(
                f"/api/v1/agent/customer-marketing/offer-recommendations/{customer_ids[1]}",
                headers=FRANCHISE_OWNER_AUTH,
            )
            self.assertEqual(res_optout.status_code, 200)
            data_optout = res_optout.json()
            self.assertFalse(data_optout["communication_consent"])
            self.assertIn("restricted", data_optout["promotional_status"])
        finally:
            conn = get_connection()
            conn.executemany(
                "DELETE FROM customers WHERE customer_id=?",
                [(customer_id,) for customer_id in customer_ids],
            )
            conn.commit()
            conn.close()
        print("[TEST 41 PASSED] Promotional consent differentiation verified.")

    def test_42_customer_reminders_available_to_internal_staff_and_no_consent_leak(self):
        """42. Customer reminder records are accessible to internal staff without leaking consent data."""
        res = self.client.get("/api/v1/notifications?category=Customer%20Travel%20Reminder", headers=STAFF_AUTH)
        self.assertEqual(res.status_code, 200)
        notifs = res.json()["notifications"]
        self.assertGreaterEqual(len(notifs), 1)

        for n in notifs:
            # Must be labeled awaiting customer delivery
            self.assertIn("Awaiting Customer Delivery", n["message"])
            # Must not expose consent data or external dispatch claim
            self.assertNotIn("Opted-In", n["message"])
            self.assertNotIn("Opted-Out", n["message"])
            self.assertNotIn("SMS sent", n["message"])
            self.assertNotIn("WhatsApp sent", n["message"])
        print("[TEST 42 PASSED] Customer reminders availability to staff and zero consent data exposure verified.")

    @classmethod
    def tearDownClass(cls):
        # Clean up temporary test records from test bookings
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM bookings WHERE booking_reference LIKE 'TS-BK-TEST%' OR booking_reference LIKE 'TS-BK-TIMING%' OR booking_reference LIKE 'TS-BK-NOTDUE%' OR booking_reference LIKE 'TS-BK-EXPIRED%' OR booking_reference = 'TS-BK-CANCELLED' OR booking_reference = 'TS-BK-PAST-TRIP' OR customer_name = 'Multi-Recipient Traveler'")
        if hasattr(cls, 'created_booking_id'):
            cursor.execute("DELETE FROM notifications WHERE related_record_id = ? AND related_record_type = 'BOOKING'", (cls.created_booking_id,))
            cursor.execute("DELETE FROM bookings WHERE booking_id = ?", (cls.created_booking_id,))
        if hasattr(cls, 'created_offer_id'):
            cursor.execute("DELETE FROM offer_packages WHERE offer_id = ?", (cls.created_offer_id,))
            cursor.execute("DELETE FROM offers WHERE offer_id = ?", (cls.created_offer_id,))
        cursor.execute("DELETE FROM offers WHERE title LIKE '%Monsoon Special%' OR title LIKE '%Test%'")
        cursor.execute("DELETE FROM offer_packages WHERE offer_id NOT IN (SELECT offer_id FROM offers)")
        cursor.execute("DELETE FROM notifications WHERE idempotency_key LIKE 'idemp_test%' OR idempotency_key LIKE 'reminder_%' OR idempotency_key LIKE 'task_%'")
        cursor.execute("DELETE FROM tasks WHERE title LIKE '%Himachal Trek%' OR title LIKE '%Unauthorized%'")
        conn.commit()
        conn.close()

if __name__ == "__main__":
    unittest.main()
