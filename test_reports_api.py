"""API tests for report schedule persistence (Reports & Analytics)."""

import os
import tempfile
import unittest

os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-for-report-schedule-tests")
os.environ["GEMINI_API_KEY"] = ""

from fastapi import FastAPI
from starlette.testclient import TestClient

from backend.auth_utils import create_access_token
from backend.routes_data import router as data_router
from backend.routes_reports import router as reports_router
from database import db_connection
from database.create_tables import create_tables


class ReportScheduleApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handle, cls.database_path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        cls.original_database_path = db_connection.DB_PATH
        db_connection.DB_PATH = cls.database_path

        create_tables()
        conn = db_connection.get_connection()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                email TEXT,
                full_name TEXT,
                role TEXT,
                franchise_id INTEGER,
                branch_id INTEGER,
                branch_name TEXT,
                is_active INTEGER DEFAULT 1
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS revoked_tokens (
                jti TEXT PRIMARY KEY,
                expires_at TEXT,
                revoked_at TEXT
            )
        """)
        conn.executemany(
            """INSERT INTO users (id, email, full_name, role, franchise_id, branch_id, branch_name, is_active)
               VALUES (?, ?, ?, ?, ?, ?, ?, 1)""",
            [
                (1, "admin@t.demo", "Admin", "Super Admin", None, None, None),
                (3, "manager@t.demo", "Manager", "Branch Manager", 1, 1, "Alpha"),
                (4, "staff@t.demo", "Staff", "Staff", 1, 1, "Alpha"),
                (5, "owner@t.demo", "Owner", "Franchise Owner", 1, None, None),
            ],
        )
        conn.commit()
        conn.close()

        cls.app = FastAPI()
        cls.app.include_router(reports_router, prefix="/api/v1")
        cls.app.include_router(data_router, prefix="/api/v1")
        cls.client = TestClient(cls.app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        db_connection.DB_PATH = cls.original_database_path
        try:
            os.remove(cls.database_path)
        except PermissionError:
            pass

    def setUp(self):
        conn = db_connection.get_connection()
        conn.execute("DELETE FROM report_schedules")
        conn.commit()
        conn.close()

    def headers(self, role="super_admin"):
        claims = {
            "super_admin": {"sub": "admin@t.demo", "userId": 1, "role": "Super Admin"},
            "branch_manager": {"sub": "manager@t.demo", "userId": 3, "role": "Branch Manager", "branchId": 1},
            "staff": {"sub": "staff@t.demo", "userId": 4, "role": "Staff", "branchId": 1},
            "franchise_owner": {"sub": "owner@t.demo", "userId": 5, "role": "Franchise Owner", "franchiseId": 1},
        }[role]
        return {"Authorization": f"Bearer {create_access_token(claims)}"}

    def test_create_and_list_schedule_persists(self):
        res = self.client.post(
            "/api/v1/reports/schedules",
            json={"email": "ops@travelsphere.demo", "frequency": "Weekly", "format": "CSV", "report_scope": "All Branches"},
            headers=self.headers(),
        )
        self.assertEqual(res.status_code, 201, res.text)
        schedule = res.json()["schedule"]
        self.assertEqual(schedule["email"], "ops@travelsphere.demo")
        self.assertEqual(schedule["frequency"], "Weekly")
        self.assertEqual(schedule["user_id"], 1)

        res = self.client.get("/api/v1/reports/schedules", headers=self.headers())
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["count"], 1)
        self.assertEqual(res.json()["schedules"][0]["schedule_id"], schedule["schedule_id"])

    def test_validation_rejects_bad_payloads(self):
        for payload in [
            {"email": "not-an-email", "frequency": "Weekly", "format": "CSV"},
            {"email": "a@b.co", "frequency": "Hourly", "format": "CSV"},
            {"email": "a@b.co", "frequency": "Weekly", "format": "XLSX"},
        ]:
            res = self.client.post("/api/v1/reports/schedules", json=payload, headers=self.headers())
            self.assertEqual(res.status_code, 400, res.text)

    def test_unauthenticated_rejected(self):
        res = self.client.post(
            "/api/v1/reports/schedules",
            json={"email": "a@b.co", "frequency": "Weekly", "format": "CSV"},
        )
        self.assertEqual(res.status_code, 401)

    def test_non_admin_owner_sees_only_own_schedules(self):
        self.client.post(
            "/api/v1/reports/schedules",
            json={"email": "admin-schedule@t.demo", "frequency": "Daily", "format": "PDF"},
            headers=self.headers("super_admin"),
        )
        self.client.post(
            "/api/v1/reports/schedules",
            json={"email": "owner-schedule@t.demo", "frequency": "Monthly", "format": "CSV"},
            headers=self.headers("franchise_owner"),
        )
        res = self.client.get("/api/v1/reports/schedules", headers=self.headers("franchise_owner"))
        schedules = res.json()["schedules"]
        self.assertEqual(len(schedules), 1)
        self.assertEqual(schedules[0]["email"], "owner-schedule@t.demo")
        # Super Admin sees both.
        res = self.client.get("/api/v1/reports/schedules", headers=self.headers("super_admin"))
        self.assertEqual(res.json()["count"], 2)

    def test_branch_manager_and_staff_denied(self):
        # These roles cannot see the Reports tab, so schedule endpoints must 403.
        for role in ("branch_manager", "staff"):
            res = self.client.get("/api/v1/reports/schedules", headers=self.headers(role))
            self.assertEqual(res.status_code, 403, res.text)
            res = self.client.post(
                "/api/v1/reports/schedules",
                json={"email": "x@t.demo", "frequency": "Weekly", "format": "CSV"},
                headers=self.headers(role),
            )
            self.assertEqual(res.status_code, 403, res.text)


if __name__ == "__main__":
    unittest.main()
