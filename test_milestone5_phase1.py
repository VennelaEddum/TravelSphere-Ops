"""
TRAVELSPHERE OPS - Module 5 Gap Closure (Phase 1) Automated Test Suite
Verifies:
1. Thank-you message generation with valid booking (HTTP 200, preview flag).
2. Nonexistent booking ID (HTTP 404).
3. Travel reminder generation for DESTINATION_10D and PRE_DEPARTURE_3D (HTTP 200).
4. Invalid reminder type (HTTP 400).
5. Staff cannot generate message for booking outside assigned scope (HTTP 403).
6. Branch Manager cross-branch generation blocked (HTTP 403).
7. Super Admin receives in-app notification after registration submission.
8. Duplicate registration submission retry does not create duplicate notification.
9. Approval creates notification for newly activated user account.
10. Rejection notifies only when a valid user recipient exists (and does not disclose internal notes).
11. Failed operations generate zero success notifications.
12. Notification idempotency and role visibility intact.
"""

import sys
import os
import unittest
import time
from fastapi.testclient import TestClient

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from backend.server import app
from database.db_connection import get_connection
from backend.services.notification_service import NotificationService

SUPER_ADMIN_AUTH = {"Authorization": "Bearer demo_jwt_token_super_admin"}
FRANCHISE_OWNER_AUTH = {"Authorization": "Bearer demo_jwt_token_franchise_owner"}  # franchiseId: 1
BRANCH_MANAGER_AUTH = {"Authorization": "Bearer demo_jwt_token_branch_manager"}    # branchId: 1, franchiseId: 1
STAFF_AUTH = {"Authorization": "Bearer demo_jwt_token_staff"}                      # userId: 4, branchId: 1, franchiseId: 1

class TestModule5Phase1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.cleanup_registration_refs = []
        cls.cleanup_notification_keys = []
        cls.cleanup_user_emails = []

    @classmethod
    def tearDownClass(cls):
        conn = get_connection()
        cursor = conn.cursor()
        for ref in cls.cleanup_registration_refs:
            cursor.execute("DELETE FROM registration_requests WHERE reference_id = ?", (ref,))
            cursor.execute("DELETE FROM notifications WHERE related_record_type = 'REGISTRATION' AND idempotency_key LIKE ?", (f"%{ref}%",))
        for key in cls.cleanup_notification_keys:
            cursor.execute("DELETE FROM notifications WHERE idempotency_key = ?", (key,))
        for email in cls.cleanup_user_emails:
            cursor.execute("DELETE FROM users WHERE LOWER(email) = ?", (email.lower(),))
        conn.commit()
        conn.close()

    # -------------------------------------------------------------------------
    # TEST 1: Thank-you message generation with valid booking (HTTP 200, preview)
    # -------------------------------------------------------------------------
    def test_01_thank_you_message_generation_valid_booking(self):
        # Booking 1 is confirmed and assigned to staff #4
        resp = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": 1},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertTrue(data.get("preview_mode"))
        self.assertFalse(data.get("external_delivery"))
        self.assertEqual(data.get("booking_id"), 1)
        self.assertIn("channel_templates", data)
        self.assertIn("EMAIL", data["channel_templates"])
        self.assertIn("SMS", data["channel_templates"])
        self.assertIn("WHATSAPP", data["channel_templates"])
        self.assertIn("disclaimer", data)
        self.assertIn("Staff preview draft only", data["disclaimer"])

    # -------------------------------------------------------------------------
    # TEST 2: Nonexistent booking ID returns HTTP 404
    # -------------------------------------------------------------------------
    def test_02_nonexistent_booking_404(self):
        # Thank-you endpoint
        resp_ty = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": 999999},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_ty.status_code, 404)
        self.assertIn("not found", resp_ty.json()["detail"].lower())

        # Reminder endpoint
        resp_rem = self.client.post(
            "/api/v1/agent/customer-marketing/generate-reminder",
            json={"bookingId": 999999, "reminderType": "DESTINATION_10D"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_rem.status_code, 404)
        self.assertIn("not found", resp_rem.json()["detail"].lower())

    # -------------------------------------------------------------------------
    # TEST 3: Travel reminder generation for DESTINATION_10D & PRE_DEPARTURE_3D
    # -------------------------------------------------------------------------
    def test_03_travel_reminder_generation_valid_types(self):
        # 10-day destination reminder
        resp_10d = self.client.post(
            "/api/v1/agent/customer-marketing/generate-reminder",
            json={"bookingId": 1, "reminderType": "DESTINATION_10D"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_10d.status_code, 200, resp_10d.text)
        data_10d = resp_10d.json()
        self.assertTrue(data_10d.get("preview_mode"))
        self.assertFalse(data_10d.get("external_delivery"))
        self.assertEqual(data_10d.get("reminder_type"), "DESTINATION_10D")
        self.assertIsInstance(data_10d.get("checklist"), list)
        self.assertGreater(len(data_10d["checklist"]), 0)

        # 3-day pre-departure reminder
        resp_3d = self.client.post(
            "/api/v1/agent/customer-marketing/generate-reminder",
            json={"bookingId": 1, "reminderType": "PRE_DEPARTURE_3D"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_3d.status_code, 200, resp_3d.text)
        data_3d = resp_3d.json()
        self.assertTrue(data_3d.get("preview_mode"))
        self.assertFalse(data_3d.get("external_delivery"))
        self.assertEqual(data_3d.get("reminder_type"), "PRE_DEPARTURE_3D")
        self.assertIsInstance(data_3d.get("checklist"), list)
        self.assertGreater(len(data_3d["checklist"]), 0)

    # -------------------------------------------------------------------------
    # TEST 4: Invalid reminder type returns HTTP 400
    # -------------------------------------------------------------------------
    def test_04_invalid_reminder_type_400(self):
        resp = self.client.post(
            "/api/v1/agent/customer-marketing/generate-reminder",
            json={"bookingId": 1, "reminderType": "INVALID_REMINDER_TYPE"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("invalid reminder type", resp.json()["detail"].lower())

    # -------------------------------------------------------------------------
    # TEST 5: Staff cannot generate message for booking outside assigned scope
    # -------------------------------------------------------------------------
    def test_05_staff_scope_restriction_403(self):
        # Booking 6 has assigned_staff_id = 99 (not staff #4)
        resp_ty = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": 6},
            headers=STAFF_AUTH
        )
        self.assertEqual(resp_ty.status_code, 403)
        self.assertIn("assigned", resp_ty.json()["detail"].lower())

        resp_rem = self.client.post(
            "/api/v1/agent/customer-marketing/generate-reminder",
            json={"bookingId": 6, "reminderType": "DESTINATION_10D"},
            headers=STAFF_AUTH
        )
        self.assertEqual(resp_rem.status_code, 403)

        # But for Booking 1 (assigned to staff #4), staff can generate:
        resp_assigned = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": 1},
            headers=STAFF_AUTH
        )
        self.assertEqual(resp_assigned.status_code, 200)

    # -------------------------------------------------------------------------
    # TEST 6: Branch Manager cross-branch generation blocked (HTTP 403)
    # -------------------------------------------------------------------------
    def test_06_branch_manager_cross_branch_blocked_403(self):
        # Booking 5 has branch_id = 3, franchise_id = 2
        # Branch manager has branch_id = 1
        resp_bm = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": 5},
            headers=BRANCH_MANAGER_AUTH
        )
        self.assertEqual(resp_bm.status_code, 403)
        self.assertIn("branch", resp_bm.json()["detail"].lower())

        # Franchise owner has franchise_id = 1 -> also blocked from Booking 5
        resp_fo = self.client.post(
            "/api/v1/agent/customer-marketing/generate-reminder",
            json={"bookingId": 5, "reminderType": "DESTINATION_10D"},
            headers=FRANCHISE_OWNER_AUTH
        )
        self.assertEqual(resp_fo.status_code, 403)
        self.assertIn("franchise", resp_fo.json()["detail"].lower())

    # -------------------------------------------------------------------------
    # TEST 7: Super Admin receives in-app notification after registration submission
    # -------------------------------------------------------------------------
    def test_07_super_admin_registration_notification(self):
        unique_ts = int(time.time() * 1000)
        test_email = f"applicant_{unique_ts}@testfranchise.com"
        self.cleanup_user_emails.append(test_email)

        reg_payload = {
            "fullName": "Test Franchise Partner",
            "email": test_email,
            "phone": "9876543210",
            "accountType": "Franchise Owner",
            "orgName": f"Partner Enterprise {unique_ts}",
            "branchName": "Pune Central Hub",
            "location": "Pune, Maharashtra",
            "licenseType": "Standard Unit Franchise",
            "password": "Password@123"
        }

        resp = self.client.post("/api/v1/auth/register", json=reg_payload)
        self.assertEqual(resp.status_code, 201, resp.text)
        ref_id = resp.json()["referenceId"]
        self.cleanup_registration_refs.append(ref_id)

        # Verify Super Admin in-app notification exists in database
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reg_submitted_{ref_id}",))
        notif = cursor.fetchone()
        conn.close()

        self.assertIsNotNone(notif, "Notification for registration submission was not created")
        notif_dict = dict(notif)
        self.assertEqual(notif_dict["target_role"], "Super Admin")
        self.assertEqual(notif_dict["category"], "Administrative")
        self.assertEqual(notif_dict["priority"], "High")
        self.assertEqual(notif_dict["action_route"], "/franchise-management")
        self.assertEqual(notif_dict["related_record_type"], "REGISTRATION")

    # -------------------------------------------------------------------------
    # TEST 8: Duplicate registration submission retry does not create duplicate
    # -------------------------------------------------------------------------
    def test_08_registration_notification_idempotency(self):
        ref_id = self.cleanup_registration_refs[-1] if self.cleanup_registration_refs else "REG-TEST-0001"
        key = f"reg_submitted_{ref_id}"

        # Re-dispatch with identical idempotency_key
        res1 = NotificationService.send_to_super_admin(
            title=f"Retry Test {ref_id}",
            message="Idempotency test payload",
            category="Administrative",
            idempotency_key=key
        )
        self.assertTrue(res1.get("is_duplicate"), "Expected duplicate flag on repeated submission")

        # Verify exactly 1 notification exists in DB
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM notifications WHERE idempotency_key = ?", (key,))
        cnt = cursor.fetchone()["cnt"]
        conn.close()
        self.assertEqual(cnt, 1, "Duplicate notifications were created with the same idempotency key")

    # -------------------------------------------------------------------------
    # TEST 9: Approval creates notification for newly activated user account
    # -------------------------------------------------------------------------
    def test_09_approval_creates_user_notification(self):
        ref_id = self.cleanup_registration_refs[-1]

        # Super admin approves registration
        resp = self.client.post(
            f"/api/v1/admin/registrations/{ref_id}/approve",
            json={"reviewed_by": "Super Admin Auditor", "notes": "Approved for onboarding"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        user_id = resp.json()["user_id"]

        # Verify user notification created with idempotency key
        approval_key = f"reg_approved_{ref_id}"
        self.cleanup_notification_keys.append(approval_key)

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (approval_key,))
        notif = cursor.fetchone()
        conn.close()

        self.assertIsNotNone(notif, "Approval notification was not created")
        notif_dict = dict(notif)
        self.assertEqual(notif_dict["user_id"], user_id)
        self.assertEqual(notif_dict["target_role"], "Franchise Owner")
        self.assertEqual(notif_dict["category"], "Administrative")
        self.assertIn("approved", notif_dict["message"].lower())

    # -------------------------------------------------------------------------
    # TEST 10: Rejection notifies only when a valid user recipient exists
    # -------------------------------------------------------------------------
    def test_10_rejection_notification_behavior(self):
        # Case A: Rejection with linked user (the approved registration from test 9)
        ref_id_with_user = self.cleanup_registration_refs[-1]
        rejection_key = f"reg_rejected_{ref_id_with_user}"
        self.cleanup_notification_keys.append(rejection_key)

        resp_rej1 = self.client.post(
            f"/api/v1/admin/registrations/{ref_id_with_user}/reject",
            json={"reason": "Audit verification revoked", "reviewed_by": "Super Admin"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_rej1.status_code, 200)

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (rejection_key,))
        notif_rej = cursor.fetchone()
        self.assertIsNotNone(notif_rej, "Rejection notification for linked user should exist")
        notif_dict = dict(notif_rej)
        self.assertIsNotNone(notif_dict["user_id"])
        # Non-disclosure: message must not contain private internal notes/reasons
        self.assertNotIn("Audit verification revoked", notif_dict["message"])
        self.assertIn("not approved at this time", notif_dict["message"])

        # Case B: Rejection for fresh pending registration with NO user account
        unique_ts = int(time.time() * 1000)
        test_email = f"pending_only_{unique_ts}@testfranchise.com"
        reg_payload = {
            "fullName": "Unapproved Applicant",
            "email": test_email,
            "phone": "9876543211",
            "accountType": "Franchise Owner",
            "orgName": f"Enterprise {unique_ts}",
            "branchName": "Surat Hub",
            "location": "Surat, Gujarat",
            "licenseType": "Standard Unit Franchise",
            "password": "Password@123"
        }
        resp_reg = self.client.post("/api/v1/auth/register", json=reg_payload)
        self.assertEqual(resp_reg.status_code, 201)
        ref_pending = resp_reg.json()["referenceId"]
        self.cleanup_registration_refs.append(ref_pending)

        # Reject immediately before any approval
        resp_rej2 = self.client.post(
            f"/api/v1/admin/registrations/{ref_pending}/reject",
            json={"reason": "Incomplete business profile", "reviewed_by": "Super Admin"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_rej2.status_code, 200)

        # Verify NO notification with fake user_id was inserted
        cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (f"reg_rejected_{ref_pending}",))
        self.assertIsNone(cursor.fetchone(), "Rejection should not create notification when no user record exists")
        conn.close()

    # -------------------------------------------------------------------------
    # TEST 11: Failed operations generate zero success notifications
    # -------------------------------------------------------------------------
    def test_11_failed_operations_generate_zero_notifications(self):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM notifications")
        cnt_before = cursor.fetchone()["cnt"]

        # Invalid registration (invalid email, too short password)
        invalid_payload = {
            "fullName": "X",
            "email": "not-an-email",
            "phone": "123",
            "accountType": "Franchise Owner",
            "password": "short"
        }
        resp = self.client.post("/api/v1/auth/register", json=invalid_payload)
        self.assertIn(resp.status_code, [400, 422])

        cursor.execute("SELECT COUNT(*) as cnt FROM notifications")
        cnt_after = cursor.fetchone()["cnt"]
        conn.close()

        self.assertEqual(cnt_before, cnt_after, "Failed registration must not create any notifications")

    # -------------------------------------------------------------------------
    # TEST 12: Notification idempotency and role visibility intact
    # -------------------------------------------------------------------------
    def test_12_role_visibility_and_isolation(self):
        # Staff list notifications: should NOT include Super Admin notifications
        resp_staff = self.client.get("/api/v1/notifications", headers=STAFF_AUTH)
        self.assertEqual(resp_staff.status_code, 200)
        data_staff = resp_staff.json()
        staff_notifs = data_staff.get("notifications", [])

        for n in staff_notifs:
            self.assertNotEqual(n.get("target_role"), "Super Admin", "Staff should not see Super Admin scoped notifications")

        # Super Admin list notifications: can view system notifications
        resp_admin = self.client.get("/api/v1/notifications", headers=SUPER_ADMIN_AUTH)
        self.assertEqual(resp_admin.status_code, 200)
        data_admin = resp_admin.json()
        self.assertIn("notifications", data_admin)
        self.assertIsInstance(data_admin["notifications"], list)

    # -------------------------------------------------------------------------
    # TEST 13: Booking reference string (e.g. TS-BK-2026-948) thank-you generation
    # -------------------------------------------------------------------------
    def test_13_booking_reference_string_thank_you_generation(self):
        # 1. Super Admin with public string booking reference
        resp = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": "TS-BK-2026-948"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertEqual(data.get("booking_reference"), "TS-BK-2026-948")
        self.assertEqual(data.get("booking_id"), 133)
        self.assertTrue(data.get("preview_mode"))
        self.assertFalse(data.get("external_delivery"))
        self.assertIn("channel_templates", data)

        # 2. Assigned staff member (#4) generating thank-you message
        resp_staff = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": "TS-BK-2026-948"},
            headers=STAFF_AUTH
        )
        self.assertEqual(resp_staff.status_code, 200, resp_staff.text)
        self.assertEqual(resp_staff.json().get("booking_reference"), "TS-BK-2026-948")

        # 3. Using bookingReference parameter explicitly
        resp_explicit = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingReference": "TS-BK-2026-948"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_explicit.status_code, 200, resp_explicit.text)
        self.assertEqual(resp_explicit.json().get("booking_reference"), "TS-BK-2026-948")

    # -------------------------------------------------------------------------
    # TEST 14: Booking reference string travel reminder generation
    # -------------------------------------------------------------------------
    def test_14_booking_reference_string_travel_reminder_generation(self):
        # 1. DESTINATION_10D reminder with public booking reference
        resp_10d = self.client.post(
            "/api/v1/agent/customer-marketing/generate-reminder",
            json={"bookingId": "TS-BK-2026-948", "reminderType": "DESTINATION_10D"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_10d.status_code, 200, resp_10d.text)
        data_10d = resp_10d.json()
        self.assertEqual(data_10d.get("booking_reference"), "TS-BK-2026-948")
        self.assertEqual(data_10d.get("reminder_type"), "DESTINATION_10D")
        self.assertIsInstance(data_10d.get("checklist"), list)
        self.assertGreater(len(data_10d["checklist"]), 0)

        # 2. PRE_DEPARTURE_3D reminder with public booking reference
        resp_3d = self.client.post(
            "/api/v1/agent/customer-marketing/generate-reminder",
            json={"bookingId": "TS-BK-2026-948", "reminderType": "PRE_DEPARTURE_3D"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_3d.status_code, 200, resp_3d.text)
        data_3d = resp_3d.json()
        self.assertEqual(data_3d.get("booking_reference"), "TS-BK-2026-948")
        self.assertEqual(data_3d.get("reminder_type"), "PRE_DEPARTURE_3D")
        self.assertIsInstance(data_3d.get("checklist"), list)
        self.assertGreater(len(data_3d["checklist"]), 0)

    # -------------------------------------------------------------------------
    # TEST 15: Invalid and nonexistent booking reference rejection
    # -------------------------------------------------------------------------
    def test_15_invalid_and_nonexistent_booking_reference_rejection(self):
        # Nonexistent booking reference returns HTTP 404
        resp_404_ty = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": "TS-BK-NONEXISTENT-999"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_404_ty.status_code, 404)
        self.assertIn("not found", resp_404_ty.json()["detail"].lower())

        resp_404_rem = self.client.post(
            "/api/v1/agent/customer-marketing/generate-reminder",
            json={"bookingId": "TS-BK-NONEXISTENT-999", "reminderType": "DESTINATION_10D"},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_404_rem.status_code, 404)
        self.assertIn("not found", resp_404_rem.json()["detail"].lower())

        # Empty string identifier returns HTTP 422
        resp_empty = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": "   "},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_empty.status_code, 422)

        # Negative integer identifier returns HTTP 422
        resp_neg = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": -10},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_neg.status_code, 422)

        # Missing identifier completely returns HTTP 422
        resp_missing = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={},
            headers=SUPER_ADMIN_AUTH
        )
        self.assertEqual(resp_missing.status_code, 422)

    # -------------------------------------------------------------------------
    # TEST 16: RBAC isolation preserved with public booking reference
    # -------------------------------------------------------------------------
    def test_16_rbac_isolation_with_public_booking_reference(self):
        # Booking TS-BK-2026-905 belongs to Branch #3 / Franchise #2
        # Branch Manager for Branch #1 must be blocked (HTTP 403)
        resp_bm_cross = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": "TS-BK-2026-905"},
            headers=BRANCH_MANAGER_AUTH
        )
        self.assertEqual(resp_bm_cross.status_code, 403)
        self.assertIn("branch", resp_bm_cross.json()["detail"].lower())

        # Booking TS-BK-2026-906 has assigned_staff_id = 99
        # Staff #4 must be blocked from generating thank-you for unassigned booking
        resp_staff_unassigned = self.client.post(
            "/api/v1/agent/customer-marketing/generate-thank-you",
            json={"bookingId": "TS-BK-2026-906"},
            headers=STAFF_AUTH
        )
        self.assertEqual(resp_staff_unassigned.status_code, 403)
        self.assertIn("assigned", resp_staff_unassigned.json()["detail"].lower())

if __name__ == "__main__":
    unittest.main()
