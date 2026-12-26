"""Regression tests for the Finance & Branch Performance dashboard endpoints.

Covers the HTTP 500 investigation: every valid filter combination must return
200 with a well-formed payload, invalid input must return 4xx (never 500), and
missing expense evidence must stay UNVERIFIABLE.
"""
import os
import tempfile
import unittest

os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-for-local-finance-tests")
os.environ["GEMINI_API_KEY"] = ""

from fastapi import FastAPI
from starlette.testclient import TestClient

from backend.auth_utils import create_access_token
from backend.routes_data import router as data_router
from backend.routes_finance import router
from database import db_connection
from database.create_tables import create_tables


class FinanceDashboardRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handle, cls.database_path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        cls.original_database_path = db_connection.DB_PATH
        db_connection.DB_PATH = cls.database_path

        create_tables()
        conn = db_connection.get_connection()
        conn.execute("""
            CREATE TABLE users (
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
        conn.execute("ALTER TABLE branches ADD COLUMN franchise_id INTEGER")
        conn.execute("""
            CREATE TABLE franchises (
                franchise_id INTEGER PRIMARY KEY,
                franchise_name TEXT NOT NULL
            )
        """)
        conn.execute("INSERT INTO franchises VALUES (1, 'One')")
        conn.execute("INSERT INTO franchises VALUES (2, 'Two')")
        conn.executemany(
            """INSERT INTO users (id, email, full_name, role, franchise_id, branch_id, branch_name, is_active)
               VALUES (?, ?, ?, ?, ?, ?, ?, 1)""",
            [
                (1, "admin@travelsphere.demo", "Super Admin", "Super Admin", None, None, None),
                (2, "owner@travelsphere.demo", "Franchise Owner", "Franchise Owner", 1, None, None),
                (3, "manager@travelsphere.demo", "Branch Manager", "Branch Manager", 1, 1, "Alpha"),
                (4, "staff@travelsphere.demo", "Staff User", "Staff", 1, 1, "Alpha"),
            ],
        )
        conn.execute("INSERT INTO branches (branch_id, branch_name, city, franchise_id) VALUES (1, 'Alpha', 'A', 1)")
        conn.execute("INSERT INTO branches (branch_id, branch_name, city, franchise_id) VALUES (2, 'Beta', 'B', 2)")
        # Records inside the reported failing window plus an earlier period.
        conn.executemany(
            """INSERT INTO performance_records
               (branch_id, record_date, revenue, target, bookings, cancellations)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (1, "2026-12-01", 10000, 12000, 40, 2),
                (1, "2026-12-15", 11000, 12000, 45, 1),
                (2, "2026-12-10", 20000, 20000, 60, 0),
                (1, "2026-11-15", 9000, 10000, 30, 1),
            ],
        )
        # Branch 1 has expense evidence; branch 2 deliberately has none.
        conn.execute(
            """INSERT INTO finance_expenses
               (branch_id, expense_date, category, description, amount)
               VALUES (1, '2026-12-05', 'Rent', 'Office rent', 1500)"""
        )
        conn.commit()
        conn.close()

        cls.app = FastAPI()
        cls.app.include_router(router, prefix="/api/v1")
        cls.app.include_router(data_router, prefix="/api/v1")
        cls.client = TestClient(cls.app, raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        db_connection.DB_PATH = cls.original_database_path
        try:
            os.remove(cls.database_path)
        except PermissionError:
            pass

    def headers(self, role):
        claims = {
            "super_admin": {"sub": "admin@travelsphere.demo", "userId": 1, "role": "Super Admin"},
            "franchise_owner": {"sub": "owner@travelsphere.demo", "userId": 2, "role": "Franchise Owner", "franchiseId": 1},
            "branch_manager": {"sub": "manager@travelsphere.demo", "userId": 3, "role": "Branch Manager", "franchiseId": 1, "branchId": 1},
            "staff": {"sub": "staff@travelsphere.demo", "userId": 4, "role": "Staff", "franchiseId": 1, "branchId": 1},
        }[role]
        return {"Authorization": f"Bearer {create_access_token(claims)}"}

    # 1-2. Super Admin, all franchises/branches, reported date window.
    def test_super_admin_all_branches_reported_window(self):
        params = {"start_date": "2026-12-01", "end_date": "2026-12-23"}
        for endpoint in ("summary", "branches", "trends", "expenses"):
            response = self.client.get(
                f"/api/v1/finance/{endpoint}", params=params,
                headers=self.headers("super_admin"),
            )
            self.assertEqual(response.status_code, 200, f"{endpoint}: {response.text[:300]}")
        summary = self.client.get(
            "/api/v1/finance/summary", params=params, headers=self.headers("super_admin")
        ).json()["summary"]
        self.assertEqual(summary["revenue"], 41000)
        self.assertEqual(summary["target"], 44000)
        self.assertEqual(summary["bookings"], 145)

    # 3. Individual franchise filter.
    def test_franchise_filter_scopes_results(self):
        params = {"start_date": "2026-12-01", "end_date": "2026-12-23", "franchise_id": 1}
        response = self.client.get("/api/v1/finance/branches", params=params, headers=self.headers("super_admin"))
        self.assertEqual(response.status_code, 200)
        branches = response.json()["branches"]
        self.assertEqual([b["branch_id"] for b in branches], [1])

    # 4. Individual branch filter.
    def test_branch_filter_scopes_results(self):
        params = {"start_date": "2026-12-01", "end_date": "2026-12-23", "branch_id": 2}
        response = self.client.get("/api/v1/finance/summary", params=params, headers=self.headers("super_admin"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["summary"]["revenue"], 20000)

    # 5. Valid range with no records returns a valid empty response.
    def test_empty_date_range_returns_empty_payload(self):
        params = {"start_date": "2030-01-01", "end_date": "2030-01-31"}
        for endpoint in ("summary", "branches", "trends", "expenses"):
            response = self.client.get(
                f"/api/v1/finance/{endpoint}", params=params,
                headers=self.headers("super_admin"),
            )
            self.assertEqual(response.status_code, 200, f"{endpoint}: {response.text[:300]}")
        trends = self.client.get(
            "/api/v1/finance/trends", params=params, headers=self.headers("super_admin")
        ).json()
        self.assertEqual(trends["trends"], [])
        self.assertEqual(trends["count"], 0)

    # 6. Missing financial data stays UNVERIFIABLE, never fake profit.
    def test_missing_expense_evidence_is_unverifiable(self):
        params = {"start_date": "2026-12-01", "end_date": "2026-12-23"}
        branches = self.client.get(
            "/api/v1/finance/branches", params=params, headers=self.headers("super_admin")
        ).json()["branches"]
        by_id = {b["branch_id"]: b for b in branches}
        self.assertEqual(by_id[1]["expense_evidence_status"], "AVAILABLE")
        self.assertIsNotNone(by_id[1]["net_after_expenses"])
        self.assertEqual(by_id[2]["expense_evidence_status"], "UNVERIFIABLE")
        self.assertIsNone(by_id[2]["net_after_expenses"])
        summary = self.client.get(
            "/api/v1/finance/summary", params=params, headers=self.headers("super_admin")
        ).json()["summary"]
        # Mixed scope: branch 2 has no expenses, so net cannot be verified overall
        # only if NO branch has evidence; here branch 1 does, so check per-branch.
        self.assertEqual(summary["expense_evidence_status"], "AVAILABLE")

    # 7-8. Invalid input returns 4xx, never 500.
    def test_invalid_and_inverted_dates_return_4xx(self):
        headers = self.headers("super_admin")
        bad_format = self.client.get(
            "/api/v1/finance/summary",
            params={"start_date": "not-a-date", "end_date": "2026-12-23"},
            headers=headers,
        )
        self.assertEqual(bad_format.status_code, 422)
        inverted = self.client.get(
            "/api/v1/finance/summary",
            params={"start_date": "2026-12-23", "end_date": "2026-12-01"},
            headers=headers,
        )
        self.assertEqual(inverted.status_code, 422)
        for endpoint in ("branches", "trends", "expenses"):
            response = self.client.get(
                f"/api/v1/finance/{endpoint}",
                params={"start_date": "2026-12-23", "end_date": "2026-12-01"},
                headers=headers,
            )
            self.assertLess(response.status_code, 500, f"{endpoint} returned {response.status_code}")

    # 9. Branch Manager is restricted to the assigned branch.
    def test_branch_manager_scope_is_enforced(self):
        params = {"start_date": "2026-12-01", "end_date": "2026-12-23"}
        headers = self.headers("branch_manager")
        summary = self.client.get("/api/v1/finance/summary", params=params, headers=headers)
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json()["summary"]["revenue"], 21000)
        branches = self.client.get("/api/v1/finance/branches", params=params, headers=headers).json()["branches"]
        self.assertEqual([b["branch_id"] for b in branches], [1])
        # Cannot widen scope by requesting another branch/franchise.
        denied = self.client.get(
            "/api/v1/finance/summary",
            params={**params, "branch_id": 2}, headers=headers,
        )
        self.assertEqual(denied.status_code, 403)
        denied_franchise = self.client.get(
            "/api/v1/finance/summary",
            params={**params, "franchise_id": 2}, headers=headers,
        )
        self.assertEqual(denied_franchise.status_code, 403)

    # Staff must never see finance data.
    def test_staff_is_denied(self):
        response = self.client.get(
            "/api/v1/finance/summary",
            params={"start_date": "2026-12-01", "end_date": "2026-12-23"},
            headers=self.headers("staff"),
        )
        self.assertEqual(response.status_code, 403)

    # Unauthenticated requests are rejected.
    def test_unauthenticated_is_rejected(self):
        response = self.client.get(
            "/api/v1/finance/branches",
            params={"start_date": "2026-12-01", "end_date": "2026-12-23"},
        )
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
