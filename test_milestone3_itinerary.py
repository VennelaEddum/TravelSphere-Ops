import unittest
import uuid

from fastapi.testclient import TestClient

from backend.server import app
from backend.auth_utils import create_access_token
from database.db_connection import get_connection
from backend.services.itinerary_service import create_booking_itinerary_snapshot


SUPER_ADMIN = {"Authorization": "Bearer demo_jwt_token_super_admin"}


class TestModule3ItineraryWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_context = TestClient(app)
        cls.client = cls.client_context.__enter__()
        package = cls.client.post("/api/v1/packages", headers=SUPER_ADMIN, json={
            "name": f"Itinerary Test {uuid.uuid4().hex[:8]}",
            "destination": "Test Destination",
            "category": "Testing",
            "duration": "2 Days / 1 Night",
            "price": 1000,
            "totalSlots": 10,
        })
        if package.status_code != 201:
            raise AssertionError(f"Unable to create test package: {package.text}")
        cls.package_id = package.json()["package_id"]

    @classmethod
    def tearDownClass(cls):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT itinerary_id FROM itineraries WHERE package_id=?", (cls.package_id,))
        itinerary = cursor.fetchone()
        if itinerary:
            itinerary_id = itinerary["itinerary_id"]
            cursor.execute("DELETE FROM itinerary_change_history WHERE itinerary_id=?", (itinerary_id,))
            cursor.execute("DELETE FROM itinerary_days WHERE itinerary_id=?", (itinerary_id,))
            cursor.execute("DELETE FROM itineraries WHERE itinerary_id=?", (itinerary_id,))
        cursor.execute("DELETE FROM tour_packages WHERE package_id=?", (cls.package_id,))
        conn.commit()
        conn.close()
        cls.client_context.__exit__(None, None, None)

    def test_duration_completeness_publish_version_and_history(self):
        mismatch = self.client.post("/api/v1/itineraries", headers=SUPER_ADMIN, json={
            "packageId": self.package_id,
            "title": "Incorrect Duration",
            "numberOfDays": 3,
        })
        self.assertEqual(mismatch.status_code, 400)

        created = self.client.post("/api/v1/itineraries", headers=SUPER_ADMIN, json={
            "packageId": self.package_id,
            "title": "Test itinerary",
            "description": "Two day test trip",
            "numberOfDays": 2,
        })
        self.assertEqual(created.status_code, 201, created.text)
        itinerary_id = created.json()["itinerary_id"]

        incomplete = self.client.post(f"/api/v1/itineraries/{itinerary_id}/publish", headers=SUPER_ADMIN)
        self.assertEqual(incomplete.status_code, 400)

        day_one = {"dayNumber": 1, "dayTitle": "Arrival", "destination": "Test City", "activities": "Check in"}
        added = self.client.post(f"/api/v1/itineraries/{itinerary_id}/days", headers=SUPER_ADMIN, json=day_one)
        self.assertEqual(added.status_code, 201, added.text)
        missing_day = self.client.post(f"/api/v1/itineraries/{itinerary_id}/publish", headers=SUPER_ADMIN)
        self.assertEqual(missing_day.status_code, 400)

        day_two = {"dayNumber": 2, "dayTitle": "Departure", "destination": "Test City", "activities": "Check out"}
        self.assertEqual(self.client.post(
            f"/api/v1/itineraries/{itinerary_id}/days",
            headers=SUPER_ADMIN,
            json=day_two,
        ).status_code, 201)
        ready = self.client.post(f"/api/v1/itineraries/{itinerary_id}/ready", headers=SUPER_ADMIN)
        self.assertEqual(ready.status_code, 200, ready.text)
        published = self.client.post(f"/api/v1/itineraries/{itinerary_id}/publish", headers=SUPER_ADMIN)
        self.assertEqual(published.status_code, 200, published.text)
        self.assertEqual(published.json()["version"], 1)

        detail = self.client.get(f"/api/v1/itineraries/{itinerary_id}", headers=SUPER_ADMIN)
        self.assertEqual(detail.json()["status"], "Published")
        self.assertEqual(detail.json()["version"], 1)

        history = self.client.get(f"/api/v1/itineraries/{itinerary_id}/history", headers=SUPER_ADMIN)
        self.assertTrue(any(event["action"] == "Published" for event in history.json()["history"]))
        self.assertEqual(history.json()["versions"][0]["version"], 1)

        conn = get_connection()
        cursor = conn.cursor()
        booking_ref = f"TS-SNAPSHOT-{uuid.uuid4().hex[:8]}"
        cursor.execute("""
            INSERT INTO bookings (
                booking_reference, customer_name, package_name, branch_id, franchise_id,
                travel_date, pax, amount, status, package_id, payment_status
            ) VALUES (?, 'Snapshot Test', 'Test Package', 1, 1, '2027-01-01', 1, 1000, 'Pending', ?, 'Pending')
        """, (booking_ref, self.package_id))
        booking_id = cursor.lastrowid
        cursor.execute("""
            INSERT INTO booking_itinerary_snapshots (booking_id, itinerary_id, version, snapshot_json)
            VALUES (?, ?, 1, '{}')
        """, (booking_id, itinerary_id))
        conn.commit()
        conn.close()
        blocked_delete = self.client.delete(f"/api/v1/itineraries/{itinerary_id}", headers=SUPER_ADMIN)
        self.assertEqual(blocked_delete.status_code, 409, blocked_delete.text)

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM booking_itinerary_snapshots WHERE booking_id=?", (booking_id,))
        cursor.execute("DELETE FROM bookings WHERE booking_id=?", (booking_id,))
        conn.commit()
        conn.close()

    def test_customer_cannot_read_internal_itinerary_endpoint(self):
        customer_token = create_access_token({"userId": 9999, "role": "Customer", "sub": "customer@example.test"})
        response = self.client.get(
            "/api/v1/itineraries",
            headers={"Authorization": f"Bearer {customer_token}"},
        )
        self.assertEqual(response.status_code, 403)

    def test_pending_booking_does_not_receive_itinerary_snapshot(self):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT itinerary_id FROM itineraries WHERE package_id=?", (self.package_id,))
        existing = cursor.fetchone()
        if existing:
            existing_id = existing["itinerary_id"]
            cursor.execute("DELETE FROM booking_itinerary_snapshots WHERE itinerary_id=?", (existing_id,))
            cursor.execute("DELETE FROM itinerary_change_history WHERE itinerary_id=?", (existing_id,))
            cursor.execute("DELETE FROM itinerary_versions WHERE itinerary_id=?", (existing_id,))
            cursor.execute("DELETE FROM itinerary_days WHERE itinerary_id=?", (existing_id,))
            cursor.execute("DELETE FROM itineraries WHERE itinerary_id=?", (existing_id,))
        conn.commit()
        conn.close()

        created = self.client.post("/api/v1/itineraries", headers=SUPER_ADMIN, json={
            "packageId": self.package_id,
            "title": "Snapshot eligibility test",
            "numberOfDays": 2,
        })
        self.assertEqual(created.status_code, 201, created.text)
        itinerary_id = created.json()["itinerary_id"]

        for day_number in (1, 2):
            day = self.client.post(
                f"/api/v1/itineraries/{itinerary_id}/days",
                headers=SUPER_ADMIN,
                json={
                    "dayNumber": day_number,
                    "dayTitle": f"Day {day_number}",
                    "destination": "Test City",
                    "activities": "Sightseeing",
                },
            )
            self.assertEqual(day.status_code, 201, day.text)

        self.assertEqual(
            self.client.post(f"/api/v1/itineraries/{itinerary_id}/ready", headers=SUPER_ADMIN).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/api/v1/itineraries/{itinerary_id}/publish", headers=SUPER_ADMIN).status_code,
            200,
        )

        conn = get_connection()
        cursor = conn.cursor()
        prefix = uuid.uuid4().hex[:8]
        cursor.execute("""
            INSERT INTO bookings (
                booking_reference, customer_name, package_name, branch_id, franchise_id,
                travel_date, pax, amount, status, package_id, payment_status
            ) VALUES (?, 'Pending Snapshot Test', 'Test Package', 1, 1, '2027-02-01', 1, 1000, 'Pending', ?, 'Pending')
        """, (f"TS-PENDING-{prefix}", self.package_id))
        pending_id = cursor.lastrowid
        conn.commit()
        conn.close()

        cursor_conn = get_connection()
        cursor = cursor_conn.cursor()
        create_booking_itinerary_snapshot(cursor, pending_id, self.package_id)
        cursor_conn.commit()
        cursor.execute(
            "SELECT COUNT(*) AS count FROM booking_itinerary_snapshots WHERE booking_id=?",
            (pending_id,),
        )
        snapshot_count = cursor.fetchone()["count"]
        cursor.execute("DELETE FROM booking_itinerary_snapshots WHERE booking_id=?", (pending_id,))
        cursor.execute("DELETE FROM bookings WHERE booking_id=?", (pending_id,))
        cursor.execute("DELETE FROM itinerary_change_history WHERE itinerary_id=?", (itinerary_id,))
        cursor.execute("DELETE FROM itinerary_versions WHERE itinerary_id=?", (itinerary_id,))
        cursor.execute("DELETE FROM itinerary_days WHERE itinerary_id=?", (itinerary_id,))
        cursor.execute("DELETE FROM itineraries WHERE itinerary_id=?", (itinerary_id,))
        cursor_conn.commit()
        cursor_conn.close()

        self.assertEqual(snapshot_count, 0)

    def test_booking_status_edit_payment_and_cancellation_workflow(self):
        prefix = uuid.uuid4().hex[:8]
        created = self.client.post("/api/v1/bookings", headers=SUPER_ADMIN, json={
            "customerId": 1,
            "customerName": "Booking Workflow Test",
            "packageName": "Test Package",
            "packageId": self.package_id,
            "travelDate": "2027-03-10",
            "pax": 1,
            "branchId": 1,
            "status": "Pending",
            "paymentStatus": "Pending",
        })
        self.assertEqual(created.status_code, 201, created.text)
        booking = created.json()
        booking_id = booking["booking_id"]

        edited = self.client.put(
            f"/api/v1/bookings/{booking_id}",
            headers=SUPER_ADMIN,
            json={
                "customerName": "Booking Workflow Updated",
                "travelDate": "2027-03-11",
                "pax": 2,
                "paymentStatus": "Paid",
                "specialRequests": "Airport transfer",
            },
        )
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertEqual(edited.json()["amount"], 2000)
        self.assertEqual(edited.json()["payment_status"], "Paid")

        confirmed = self.client.put(
            f"/api/v1/bookings/{booking_id}",
            headers=SUPER_ADMIN,
            json={"status": "Confirmed"},
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)

        completed = self.client.put(
            f"/api/v1/bookings/{booking_id}",
            headers=SUPER_ADMIN,
            json={"status": "Completed"},
        )
        self.assertEqual(completed.status_code, 200, completed.text)
        self.assertEqual(completed.json()["status"], "Completed")

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM booking_audit WHERE booking_id=?", (booking_id,))
        cursor.execute("DELETE FROM booking_cancellations WHERE booking_id=?", (booking_id,))
        cursor.execute("DELETE FROM booking_itinerary_snapshots WHERE booking_id=?", (booking_id,))
        cursor.execute("DELETE FROM bookings WHERE booking_id=?", (booking_id,))
        conn.commit()
        conn.close()

    def test_delete_unshared_itinerary(self):
        created = self.client.post("/api/v1/itineraries", headers=SUPER_ADMIN, json={
            "packageId": self.package_id,
            "title": "Itinerary to delete",
            "numberOfDays": 2,
        })
        self.assertEqual(created.status_code, 201, created.text)
        itinerary_id = created.json()["itinerary_id"]

        deleted = self.client.delete(f"/api/v1/itineraries/{itinerary_id}", headers=SUPER_ADMIN)
        self.assertEqual(deleted.status_code, 200, deleted.text)
        missing = self.client.get(f"/api/v1/itineraries/{itinerary_id}", headers=SUPER_ADMIN)
        self.assertEqual(missing.status_code, 404)

    def test_delete_partner(self):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO travel_partners (name, category) VALUES (?, ?)",
            (f"Delete Test {uuid.uuid4().hex[:8]}", "Testing"),
        )
        partner_id = cursor.lastrowid
        conn.commit()
        conn.close()

        deleted = self.client.delete(f"/api/v1/partners/{partner_id}", headers=SUPER_ADMIN)
        self.assertEqual(deleted.status_code, 200, deleted.text)
        missing = self.client.get(f"/api/v1/partners/{partner_id}", headers=SUPER_ADMIN)
        self.assertEqual(missing.status_code, 404)

    def test_delete_pending_booking_and_block_confirmed_booking(self):
        conn = get_connection()
        cursor = conn.cursor()
        prefix = uuid.uuid4().hex[:8]
        booking_ids = {}
        for suffix, booking_status in (("pending", "Pending"), ("confirmed", "Confirmed")):
            cursor.execute("""
                INSERT INTO bookings (
                    booking_reference, customer_name, package_name, branch_id, franchise_id,
                    travel_date, pax, amount, status, package_id, payment_status
                ) VALUES (?, ?, ?, 1, 1, '2027-01-01', 1, 1000, ?, ?, 'Pending')
            """, (f"TS-DELETE-{prefix}-{suffix}", "Test Customer", "Test Package", booking_status, self.package_id))
            booking_ids[suffix] = cursor.lastrowid
        conn.commit()
        conn.close()

        deleted = self.client.delete(f"/api/v1/bookings/{booking_ids['pending']}", headers=SUPER_ADMIN)
        self.assertEqual(deleted.status_code, 200, deleted.text)
        blocked = self.client.delete(f"/api/v1/bookings/{booking_ids['confirmed']}", headers=SUPER_ADMIN)
        self.assertEqual(blocked.status_code, 409, blocked.text)

        conn = get_connection()
        conn.execute("DELETE FROM bookings WHERE booking_id=?", (booking_ids["confirmed"],))
        conn.commit()
        conn.close()


if __name__ == "__main__":
    unittest.main()
