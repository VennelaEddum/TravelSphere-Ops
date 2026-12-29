import unittest
import uuid

from fastapi.testclient import TestClient

from backend.server import app
from backend.auth_utils import create_access_token
from database.db_connection import get_connection


def _headers_for_seeded_user(email):
    conn = get_connection()
    try:
        user = conn.execute(
            "SELECT id, email FROM users WHERE LOWER(email)=LOWER(?) AND is_active=1",
            (email,),
        ).fetchone()
    finally:
        conn.close()
    if user is None:
        raise AssertionError(f"Expected seeded active user {email!r}.")
    token = create_access_token({"userId": user["id"], "sub": user["email"]})
    return {"Authorization": f"Bearer {token}"}


SUPER_ADMIN = _headers_for_seeded_user("admin@travelsphere.demo")


class TestModule3Packages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_context = TestClient(app)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)

    def create_package(self, **overrides):
        suffix = uuid.uuid4().hex[:8]
        payload = {
            "name": f"Image Test {suffix}",
            "code": f"IMAGE-{suffix}",
            "destination": "Test Destination",
            "category": "Testing",
            "duration": "2 Days / 1 Night",
            "price": 1000,
            "totalSlots": 10,
        }
        payload.update(overrides)
        return self.client.post("/api/v1/packages", headers=SUPER_ADMIN, json=payload)

    def test_primary_and_gallery_images_persist_and_update(self):
        primary = "https://images.example.test/package.jpg"
        gallery = [
            "https://images.example.test/gallery-1.jpg",
            "https://images.example.test/gallery-2.jpg",
        ]
        created = self.create_package(image=primary, galleryImages=gallery)
        self.assertEqual(created.status_code, 201, created.text)
        package = created.json()

        try:
            detail = self.client.get(f"/api/v1/packages/{package['package_id']}", headers=SUPER_ADMIN)
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(detail.json()["image"], primary)
            self.assertEqual(detail.json()["galleryImages"], gallery)

            updated = self.client.put(
                f"/api/v1/packages/{package['package_id']}",
                headers=SUPER_ADMIN,
                json={"image": None, "galleryImages": []},
            )
            self.assertEqual(updated.status_code, 200, updated.text)
            self.assertIsNone(updated.json()["image"])
            self.assertEqual(updated.json()["galleryImages"], [])
        finally:
            self.client.delete(f"/api/v1/packages/{package['package_id']}", headers=SUPER_ADMIN)

    def test_package_images_require_https(self):
        invalid_primary = self.create_package(image="http://images.example.test/package.jpg")
        self.assertEqual(invalid_primary.status_code, 422)

        invalid_gallery = self.create_package(galleryImages=["javascript:alert(1)"])
        self.assertEqual(invalid_gallery.status_code, 422)

    def test_package_codes_are_unique(self):
        code = f"IMAGE-{uuid.uuid4().hex[:8]}"
        created = self.create_package(code=code)
        self.assertEqual(created.status_code, 201, created.text)
        package_id = created.json()["package_id"]
        try:
            duplicate = self.create_package(code=code)
            self.assertEqual(duplicate.status_code, 409, duplicate.text)
        finally:
            self.client.delete(f"/api/v1/packages/{package_id}", headers=SUPER_ADMIN)

    def test_package_policy_and_group_size_fields_persist(self):
        created = self.create_package(
            exclusions=["Flights", "Personal expenses"],
            termsConditions="Valid photo ID required.",
            cancellationPolicy="Full refund up to 14 days before departure.",
            accommodationCategory="4-star hotel",
            mealPlan="Breakfast",
            transportationDetails="Private AC coach",
            minimumGroupSize=3,
            maximumGroupSize=12,
        )
        self.assertEqual(created.status_code, 201, created.text)
        package_id = created.json()["package_id"]
        try:
            package = self.client.get(f"/api/v1/packages/{package_id}", headers=SUPER_ADMIN).json()
            self.assertEqual(package["exclusions"], ["Flights", "Personal expenses"])
            self.assertEqual(package["termsConditions"], "Valid photo ID required.")
            self.assertEqual(package["cancellationPolicy"], "Full refund up to 14 days before departure.")
            self.assertEqual(package["accommodationCategory"], "4-star hotel")
            self.assertEqual(package["mealPlan"], "Breakfast")
            self.assertEqual(package["transportationDetails"], "Private AC coach")
            self.assertEqual(package["minimumGroupSize"], 3)
            self.assertEqual(package["maximumGroupSize"], 12)

            updated = self.client.put(
                f"/api/v1/packages/{package_id}",
                headers=SUPER_ADMIN,
                json={"exclusions": ["Airfare"], "minimumGroupSize": 4, "maximumGroupSize": 10},
            )
            self.assertEqual(updated.status_code, 200, updated.text)
            self.assertEqual(updated.json()["exclusions"], ["Airfare"])
            self.assertEqual(updated.json()["minimumGroupSize"], 4)
            self.assertEqual(updated.json()["maximumGroupSize"], 10)
        finally:
            self.client.delete(f"/api/v1/packages/{package_id}", headers=SUPER_ADMIN)

    def test_minimum_group_size_cannot_exceed_maximum(self):
        response = self.create_package(minimumGroupSize=8, maximumGroupSize=4)
        self.assertEqual(response.status_code, 422, response.text)


if __name__ == "__main__":
    unittest.main()
