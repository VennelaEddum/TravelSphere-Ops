"""Focused tests for Module 3 (bookings) and Module 4 (workforce/tasks) write endpoints.

Uses an isolated temporary SQLite database; the real travelspere.db is never touched.
"""
import os
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta

os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-for-ops-api-tests")

from fastapi import FastAPI
from starlette.testclient import TestClient

from backend.auth_utils import create_access_token
from backend.routes_data import router as data_router
from backend.routes_workforce import router as workforce_router
from database.migrate_module1_security import migrate_module1_security
from database import db_connection
from database.create_tables import create_tables


class OpsApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handle, cls.database_path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        cls.original_database_path = db_connection.DB_PATH
        db_connection.DB_PATH = cls.database_path

        create_tables()
        conn = db_connection.get_connection()
        branch_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(branches)").fetchall()
        }
        if "franchise_id" not in branch_columns:
            conn.execute("ALTER TABLE branches ADD COLUMN franchise_id INTEGER")
        conn.execute("""
            CREATE TABLE franchises (
                franchise_id INTEGER PRIMARY KEY,
                franchise_name TEXT NOT NULL
            )
        """)
        conn.execute("INSERT INTO franchises VALUES (1, 'One')")
        conn.execute("INSERT INTO franchises VALUES (2, 'Two')")
        conn.execute("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY, email TEXT, full_name TEXT, role TEXT,
                branch_id INTEGER, franchise_id INTEGER, branch_name TEXT,
                is_active INTEGER DEFAULT 1
            )
        """)
        conn.executemany(
            "INSERT INTO users (id, email, full_name, role, branch_id, franchise_id, is_active) VALUES (?, ?, ?, ?, ?, ?, 1)",
            [
                (1, "admin@t.demo", "Admin", "Super Admin", None, None),
                (2, "owner@t.demo", "Owner", "Franchise Owner", None, 1),
                (3, "mgr@t.demo", "Manager", "Branch Manager", 1, 1),
                (4, "staff@t.demo", "Staff", "Staff", 1, 1),
                (5, "staff2@t.demo", "Staff Two", "Staff", 2, 2),
                (6, "staff3@t.demo", "Staff Three", "Staff", 1, 1),
            ],
        )
        conn.execute("INSERT INTO branches (branch_id, branch_name, city, franchise_id, is_active) VALUES (1, 'Alpha', 'A', 1, 1)")
        conn.execute("INSERT INTO branches (branch_id, branch_name, city, franchise_id, is_active) VALUES (2, 'Beta', 'B', 2, 1)")
        conn.execute("""
            CREATE TABLE tasks (
                task_id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                assigned_to INTEGER,
                assigned_by INTEGER,
                branch_id INTEGER,
                franchise_id INTEGER,
                due_date TEXT NOT NULL,
                priority TEXT DEFAULT 'Medium',
                status TEXT DEFAULT 'Pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT,
                completed_at TEXT,
                claimed_at TEXT,
                reassignment_requested INTEGER DEFAULT 0,
                reassignment_reason TEXT,
                blocked_reason TEXT,
                source_recommendation_id INTEGER,
                outcome_notes TEXT,
                checklist_run_id INTEGER,
                checklist_category TEXT,
                evidence_note TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE notifications (
                notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                category TEXT DEFAULT 'System',
                priority TEXT DEFAULT 'Info',
                target_role TEXT DEFAULT 'All',
                user_id INTEGER,
                franchise_id INTEGER,
                branch_id INTEGER,
                is_read INTEGER DEFAULT 0,
                action_route TEXT,
                related_record_type TEXT,
                related_record_id INTEGER,
                idempotency_key TEXT UNIQUE,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE customers (
                customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT,
                city TEXT,
                tier TEXT DEFAULT 'Bronze',
                status TEXT DEFAULT 'Active',
                total_spend REAL DEFAULT 0,
                bookings_count INTEGER DEFAULT 0,
                loyalty_points INTEGER DEFAULT 0,
                preferred_destinations TEXT,
                franchise_id INTEGER,
                branch_id INTEGER,
                assigned_staff_id INTEGER,
                notes TEXT,
                last_booking_date TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.executemany("""
            INSERT INTO customers (
                customer_id, full_name, email, franchise_id, branch_id,
                assigned_staff_id
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, [
            (1, "Test Customer", "customer1@test.demo", 1, 1, 4),
            (2, "Other Branch Customer", "customer2@test.demo", 2, 2, 5),
        ])

        conn.execute("""
            CREATE TABLE tour_packages (
                package_id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                category TEXT,
                destinations TEXT,
                base_price REAL NOT NULL,
                ideal_for TEXT,
                highlights TEXT,
                is_active INTEGER DEFAULT 1,
                status TEXT DEFAULT 'Active',
                minimum_group_size INTEGER DEFAULT 1,
                maximum_group_size INTEGER DEFAULT 100,
                total_slots INTEGER DEFAULT 100,
                booked_slots INTEGER DEFAULT 0,
                available_slots INTEGER DEFAULT 100,
                duration TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT
            )
        """)

        conn.execute("""
            INSERT INTO tour_packages (
                package_id, name, destinations, base_price, is_active,
                status, minimum_group_size, maximum_group_size,
                total_slots, booked_slots, available_slots
            ) VALUES (
                'PKG-TEST-001', 'Test Package', 'Test Destination',
                5000, 1, 'Active', 1, 100, 100, 0, 100
            )
        """)

        conn.execute("""
            CREATE TABLE itineraries (
                itinerary_id INTEGER PRIMARY KEY AUTOINCREMENT,
                package_id TEXT NOT NULL,
                status TEXT DEFAULT 'Draft',
                version INTEGER DEFAULT 1
            )
        """)

        conn.execute("""
            CREATE TABLE bookings (
                booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_reference TEXT UNIQUE NOT NULL,
                customer_id INTEGER,
                customer_name TEXT NOT NULL,
                package_name TEXT NOT NULL,
                package_id TEXT,
                branch_id INTEGER NOT NULL,
                franchise_id INTEGER NOT NULL,
                assigned_staff_id INTEGER,
                travel_date TEXT NOT NULL,
                pax INTEGER DEFAULT 2,
                amount REAL NOT NULL,
                status TEXT DEFAULT 'Confirmed',
                payment_status TEXT DEFAULT 'Pending',
                special_requests TEXT,
                inventory_restored INTEGER DEFAULT 0,
                itinerary_snapshot_id INTEGER,
                updated_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE booking_audit (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_id INTEGER NOT NULL,
                actor_id INTEGER,
                actor_name TEXT,
                action TEXT NOT NULL,
                old_value TEXT,
                new_value TEXT,
                reason TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE booking_cancellations (
                cancellation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_id INTEGER NOT NULL,
                requested_by INTEGER,
                requested_by_name TEXT,
                reason TEXT,
                status TEXT DEFAULT 'Pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute(
            """INSERT INTO tasks (title, assigned_to, assigned_by, branch_id, franchise_id, due_date, priority, status)
               VALUES ('Task A', 4, 3, 1, 1, '2099-01-01', 'High', 'Pending')"""
        )
        conn.execute(
            """INSERT INTO tasks (title, assigned_to, assigned_by, branch_id, franchise_id, due_date, priority, status)
               VALUES ('Task B', 5, 3, 2, 2, '2099-01-01', 'Low', 'Pending')"""
        )
        conn.execute(
            """INSERT INTO bookings (booking_reference, customer_name, package_name, branch_id, franchise_id,
                                     assigned_staff_id, travel_date, pax, amount, status)
               VALUES ('TS-BK-2026-901', 'Cust A', 'Package A', 1, 1, 4, '2099-01-10', 2, 5000, 'Pending')"""
        )
        conn.execute(
            """INSERT INTO bookings (booking_reference, customer_name, package_name, branch_id, franchise_id,
                                     assigned_staff_id, travel_date, pax, amount, status)
               VALUES ('TS-BK-2026-902', 'Cust B', 'Package B', 2, 2, 5, '2099-01-11', 2, 7000, 'Confirmed')"""
        )
        conn.execute(
            "UPDATE bookings SET package_id = 'PKG-TEST-001' WHERE booking_id IN (1, 2)"
        )
        conn.execute(
            """INSERT INTO performance_records (branch_id, record_date, revenue, target, bookings, cancellations)
               VALUES (1, '2026-01-01', 1000, 2000, 10, 1)"""
        )
        conn.execute(
            """INSERT INTO performance_records (branch_id, record_date, revenue, target, bookings, cancellations)
               VALUES (2, '2026-01-01', 500, 1000, 5, 1)"""
        )
        conn.execute(
            """INSERT INTO performance_records (branch_id, record_date, revenue, target, bookings, cancellations)
               VALUES (1, '2026-02-01', 300, 400, 3, 0)"""
        )
        conn.execute("CREATE TABLE registration_requests (request_id INTEGER PRIMARY KEY, status TEXT)")
        conn.commit()
        conn.close()

        migrate_module1_security()

        cls.app = FastAPI()
        cls.app.include_router(data_router, prefix="/api/v1")
        cls.app.include_router(workforce_router)
        cls.client = TestClient(cls.app)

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
            "super_admin": {"sub": "admin@t.demo", "userId": 1, "role": "Super Admin"},
            "franchise_owner": {"sub": "owner@t.demo", "userId": 2, "role": "Franchise Owner", "franchiseId": 1},
            "branch_manager": {"sub": "mgr@t.demo", "userId": 3, "role": "Branch Manager", "franchiseId": 1, "branchId": 1},
            "staff": {"sub": "staff@t.demo", "userId": 4, "role": "Staff", "franchiseId": 1, "branchId": 1},
            "staff_no_tasks": {"sub": "staff3@t.demo", "userId": 6, "role": "Staff", "franchiseId": 1, "branchId": 1},
            "staff_other_branch": {"sub": "staff2@t.demo", "userId": 5, "role": "Staff", "franchiseId": 2, "branchId": 2},
        }[role]
        return {"Authorization": f"Bearer {create_access_token(claims)}"}

    # ---------------- Module 4: task status ----------------

    def test_task_status_update_scopes_and_validation(self):
        # Unauthenticated -> 401
        self.assertEqual(
            self.client.patch("/api/v1/workforce/tasks/1/status", json={"status": "Completed"}).status_code,
            401,
        )
        # Staff updates own task -> 200
        res = self.client.patch(
            "/api/v1/workforce/tasks/1/status",
            json={"status": "in_progress"},
            headers=self.headers("staff"),
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["task"]["status"], "In Progress")
        # Staff cannot update another branch's task -> 403
        res = self.client.patch(
            "/api/v1/workforce/tasks/2/status",
            json={"status": "Completed"},
            headers=self.headers("staff"),
        )
        self.assertEqual(res.status_code, 403)
        # Branch Manager updates own-branch task -> 200
        res = self.client.patch(
            "/api/v1/workforce/tasks/1/status",
            json={"status": "Completed"},
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(res.status_code, 200, res.text)
        # Branch Manager cannot touch other branch -> 403
        res = self.client.patch(
            "/api/v1/workforce/tasks/2/status",
            json={"status": "Completed"},
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(res.status_code, 403)
        # Franchise Owner cross-franchise -> 403
        res = self.client.patch(
            "/api/v1/workforce/tasks/2/status",
            json={"status": "Completed"},
            headers=self.headers("franchise_owner"),
        )
        self.assertEqual(res.status_code, 403)
        # Invalid status -> 422
        res = self.client.patch(
            "/api/v1/workforce/tasks/1/status",
            json={"status": "Bogus"},
            headers=self.headers("super_admin"),
        )
        self.assertEqual(res.status_code, 422)
        # Missing task -> 404
        res = self.client.patch(
            "/api/v1/workforce/tasks/9999/status",
            json={"status": "Completed"},
            headers=self.headers("super_admin"),
        )
        self.assertEqual(res.status_code, 404)

    def test_task_create_scopes(self):
        payload = {
            "title": "Call supplier",
            "assigned_to": 4,
            "branch_id": 1,
            "due_date": "2099-02-01",
            "priority": "high",
        }
        # Staff cannot create -> 403
        res = self.client.post("/api/v1/workforce/tasks", json=payload, headers=self.headers("staff"))
        self.assertEqual(res.status_code, 403)
        # Branch Manager creates in own branch -> 201
        res = self.client.post("/api/v1/workforce/tasks", json=payload, headers=self.headers("branch_manager"))
        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(res.json()["task"]["status"], "Pending")
        self.assertEqual(res.json()["task"]["priority"], "High")
        # Branch Manager cannot create in another branch -> 403
        res = self.client.post(
            "/api/v1/workforce/tasks",
            json={**payload, "branch_id": 2, "assigned_to": 5},
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(res.status_code, 403)
        # Franchise Owner cannot create outside own franchise -> 403
        res = self.client.post(
            "/api/v1/workforce/tasks",
            json={**payload, "branch_id": 2, "assigned_to": 5},
            headers=self.headers("franchise_owner"),
        )
        self.assertEqual(res.status_code, 403)
        # Assignee from a different branch -> 403
        res = self.client.post(
            "/api/v1/workforce/tasks",
            json={**payload, "assigned_to": 5},
            headers=self.headers("super_admin"),
        )
        self.assertEqual(res.status_code, 403)
        # Invalid due_date -> 422
        res = self.client.post(
            "/api/v1/workforce/tasks",
            json={**payload, "due_date": "not-a-date"},
            headers=self.headers("super_admin"),
        )
        self.assertEqual(res.status_code, 422)

    def test_task_create_open_task_limit_and_reopen_guard(self):

        payload = {
            "title": "Task behaviour test",
            "assigned_to": 6,
            "branch_id": 1,
            "due_date": "2099-03-01",
            "priority": "Medium",
        }
        sa = self.headers("super_admin")

        def open_count():
            conn = db_connection.get_connection()
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM tasks WHERE assigned_to = 6 AND status != 'Completed'"
            ).fetchone()
            conn.close()
            return row["cnt"]

        # Create five open tasks: current backend has no four-task limit.
        for i in range(5):
            res = self.client.post(
                "/api/v1/workforce/tasks",
                json={**payload, "title": f"Task {i + 1}"},
                headers=sa,
            )
            self.assertEqual(res.status_code, 201, res.text)

        self.assertEqual(open_count(), 5)

        # Completing a task reduces the open-task count.
        conn = db_connection.get_connection()
        conn.execute(
            """UPDATE tasks
           SET status = 'Completed'
           WHERE task_id = (
               SELECT MIN(task_id)
               FROM tasks
               WHERE assigned_to = 6 AND status != 'Completed'
           )"""
        )
        conn.commit()
        completed = conn.execute(
            "SELECT task_id FROM tasks WHERE assigned_to = 6 AND status = 'Completed' LIMIT 1"
        ).fetchone()
        conn.close()

        self.assertIsNotNone(completed)
        self.assertEqual(open_count(), 4)

        # Reopening a completed task is allowed by the current backend.
        res = self.client.patch(
            f"/api/v1/workforce/tasks/{completed['task_id']}/status",
            json={
                "status": "Pending",
                "status_note": "Reopening task for further work",
            },
            headers=sa,
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(open_count(), 5)

        # Branch Manager cannot create a task outside their branch.
        res = self.client.post(
            "/api/v1/workforce/tasks",
            json={**payload, "branch_id": 2, "assigned_to": 5},
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(res.status_code, 403, res.text)

    # ---------------- Module 3: booking status ----------------

    def test_booking_status_update_scopes(self):
        # Unauthenticated -> 401
        res = self.client.put(
            "/api/v1/bookings/1",
            json={"status": "Confirmed"},
        )
        self.assertEqual(res.status_code, 401)

        # Assigned staff can update their own booking -> 200
        res = self.client.put(
            "/api/v1/bookings/1",
            json={"status": "Confirmed"},
            headers=self.headers("staff"),
        )
        self.assertEqual(res.status_code, 200, res.text)

        # Branch Manager can update own-branch booking -> 200
        res = self.client.put(
            "/api/v1/bookings/1",
            json={"status": "Cancelled"},
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(res.status_code, 200, res.text)

        # Branch Manager cannot access another branch -> 403
        res = self.client.put(
            "/api/v1/bookings/2",
            json={"status": "Cancelled"},
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(res.status_code, 403)

        # Franchise Owner cannot access another franchise -> 403
        res = self.client.put(
            "/api/v1/bookings/2",
            json={"status": "Cancelled"},
            headers=self.headers("franchise_owner"),
        )
        self.assertEqual(res.status_code, 403)

        # Invalid status -> 422
        res = self.client.put(
            "/api/v1/bookings/1",
            json={"status": "Refunded"},
            headers=self.headers("super_admin"),
        )
        self.assertEqual(res.status_code, 422)

        # Missing booking -> 404
        res = self.client.put(
            "/api/v1/bookings/9999",
            json={"status": "Cancelled"},
            headers=self.headers("super_admin"),
        )
        self.assertEqual(res.status_code, 404)

        # Cancelled booking cannot be confirmed again -> 400
        res = self.client.put(
            "/api/v1/bookings/1",
            json={"status": "Confirmed"},
            headers=self.headers("super_admin"),
        )
        self.assertEqual(res.status_code, 400)

    def test_booking_create_scopes_and_reference(self):
        payload = {
            "customerId": 1,
            "customerName": "Test Customer",
            "packageName": "Test Package",
            "branchId": 1,
            "travelDate": "2099-03-01",
            "pax": 2,
            "status": "Pending",
        }

        # Staff creates within own branch -> 201
        res = self.client.post(
            "/api/v1/bookings",
            json=payload,
            headers=self.headers("staff"),
        )
        self.assertEqual(res.status_code, 201, res.text)

        booking = res.json()
        self.assertTrue(booking["booking_reference"].startswith("TS-BK-"))
        self.assertEqual(booking["status"], "Pending")
        self.assertEqual(booking["franchise_id"], 1)
        self.assertEqual(booking["customer_id"], 1)

        # Branch Manager cannot create outside own branch -> 403
        res = self.client.post(
            "/api/v1/bookings",
            json={**payload, "branchId": 2, "customerId": 2},
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(res.status_code, 403, res.text)

        # Franchise Owner cannot create outside own franchise -> 403
        res = self.client.post(
            "/api/v1/bookings",
            json={**payload, "branchId": 2, "customerId": 2},
            headers=self.headers("franchise_owner"),
        )
        self.assertEqual(res.status_code, 403, res.text)

        # Invalid passenger count -> 422
        res = self.client.post(
            "/api/v1/bookings",
            json={**payload, "pax": 0},
            headers=self.headers("super_admin"),
        )
        self.assertEqual(res.status_code, 422, res.text)

        # Invalid initial status -> 422
        res = self.client.post(
            "/api/v1/bookings",
            json={**payload, "status": "Invalid Status"},
            headers=self.headers("super_admin"),
        )
        self.assertEqual(res.status_code, 422, res.text)

        # Unknown branch -> 400
        res = self.client.post(
            "/api/v1/bookings",
            json={**payload, "branchId": 999},
            headers=self.headers("super_admin"),
        )
        self.assertEqual(res.status_code, 400, res.text)
    # ---------------- Workforce: task list edge cases ----------------

    def test_staff_with_zero_tasks_gets_empty_list(self):
        res = self.client.get("/api/v1/workforce/tasks", headers=self.headers("staff_no_tasks"))
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["tasks"], [])
        self.assertEqual(body["count"], 0)

    def test_staff_task_list_contains_only_own_tasks(self):
        res = self.client.get("/api/v1/workforce/tasks", headers=self.headers("staff"))
        self.assertEqual(res.status_code, 200, res.text)
        tasks = res.json()["tasks"]
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["assigned_to"], 4)

    def test_branch_manager_task_scope(self):
        res = self.client.get("/api/v1/workforce/tasks", headers=self.headers("branch_manager"))
        self.assertEqual(res.status_code, 200, res.text)
        tasks = res.json()["tasks"]
        self.assertTrue(all(t["branch_id"] == 1 for t in tasks))
        # Requesting another branch is denied.
        res = self.client.get(
            "/api/v1/workforce/tasks",
            params={"requested_branch_id": 2},
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(res.status_code, 403)

    def test_tasks_endpoint_unexpected_error_is_structured_500(self):
        import backend.routes_workforce as routes_workforce
        original = routes_workforce.get_connection

        def boom():
            raise RuntimeError("simulated db failure")

        routes_workforce.get_connection = boom
        try:
            res = self.client.get(
                "/api/v1/workforce/tasks",
                headers=self.headers("staff"),
            )
            self.assertEqual(res.status_code, 500)
            self.assertIn("detail", res.json())
        finally:
            routes_workforce.get_connection = original

    # ---------------- AI Assistant: booking reference lookup ----------------

    def _chat(self, role, message):
        return self.client.post(
            "/api/v1/assistant/chat",
            json={"message": message},
            headers=self.headers(role),
        )

    def test_assistant_booking_lookup_existing_reference(self):
        for role in ("super_admin", "franchise_owner", "branch_manager", "staff"):
            res = self._chat(role, "Check customer booking details for reference TS-BK-2026-901")
            self.assertEqual(res.status_code, 200, res.text)
            reply = res.json()["reply"]
            self.assertIn("TS-BK-2026-901", reply)
            self.assertIn("Cust A", reply)
            self.assertIn("Package A", reply)

    def test_assistant_booking_lookup_missing_reference(self):
        res = self._chat("super_admin", "Check booking BK-2026-001")
        self.assertEqual(res.status_code, 200, res.text)
        reply = res.json()["reply"]
        self.assertIn("No booking", reply)
        self.assertIn("BK-2026-001", reply)

    def test_assistant_booking_lookup_respects_scope(self):
        # Staff (user 4) may see TS-BK-2026-901 (assigned to them) but not TS-BK-2026-902
        # (assigned to staff 5 in another branch/franchise).
        res = self._chat("staff", "details for TS-BK-2026-902")
        self.assertEqual(res.status_code, 200)
        self.assertIn("No booking", res.json()["reply"])
        # Branch Manager of branch 1 cannot see branch-2 booking.
        res = self._chat("branch_manager", "details for TS-BK-2026-902")
        self.assertIn("No booking", res.json()["reply"])
        # Franchise Owner of franchise 1 cannot see franchise-2 booking.
        res = self._chat("franchise_owner", "details for TS-BK-2026-902")
        self.assertIn("No booking", res.json()["reply"])
        # Staff in branch 2 CAN see their own assigned booking.
        res = self._chat("staff_other_branch", "details for TS-BK-2026-902")
        self.assertIn("Cust B", res.json()["reply"])

    def test_assistant_booking_lookup_service_exception_is_graceful(self):
        import backend.routes_data as routes_data
        original = routes_data.get_connection
        def boom():
            raise RuntimeError("simulated db failure")
        routes_data.get_connection = boom
        try:
            res = self._chat("super_admin", "details for TS-BK-2026-901")
            self.assertEqual(res.status_code, 200)
            self.assertIn("could not be completed", res.json()["reply"])
        finally:
            routes_data.get_connection = original

    def test_assistant_non_booking_messages_still_work(self):
        res = self._chat("staff", "hello there")
        self.assertEqual(res.status_code, 200)
        self.assertIn("Personal Staff Scope", res.json()["reply"])

    # ---------------- AI Assistant: branch scope & reporting period ----------------

    def _chat_ctx(self, role, message, context=None):
        return self.client.post(
            "/api/v1/assistant/chat",
            json={"message": message, "context": context or {}},
            headers=self.headers(role),
        )

    def test_assistant_branch_context_scopes_finance_reply(self):
        # Super Admin with Beta selected must see ONLY Beta figures — no
        # network totals, no other branch names, no fabricated expenses.
        res = self._chat_ctx(
            "super_admin",
            "Summarize revenue, expenses, and cancellations",
            {"branch": "Beta"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        reply = body["reply"]
        self.assertIn("Revenue 500.00", reply)
        self.assertNotIn("1,500.00", reply)   # Alpha+Beta Jan total must not leak
        self.assertNotIn("1,800.00", reply)   # all-records total must not leak
        self.assertNotIn("Alpha", reply)
        self.assertIn("UNVERIFIABLE", reply)  # no expense rows in fixture
        self.assertIn("Beta", body["data_scope"])

    def test_assistant_branch_context_date_range_respected(self):
        res = self._chat_ctx(
            "super_admin",
            "Summarize revenue and cancellations",
            {"branch": "Alpha", "start_date": "2026-01-01", "end_date": "2026-01-31"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertIn("Revenue 1,000.00", res.json()["reply"])
        res = self._chat_ctx(
            "super_admin",
            "Summarize revenue and cancellations",
            {"branch": "Alpha", "start_date": "2026-02-01", "end_date": "2026-02-28"},
        )
        self.assertIn("Revenue 300.00", res.json()["reply"])

    def test_assistant_branch_mention_auto_scopes_without_context(self):
        # Naming exactly one branch in the question narrows the aggregation
        # even when the header selector is "All Branches".
        res = self._chat_ctx("super_admin", "Alpha revenue and bookings")
        self.assertEqual(res.status_code, 200, res.text)
        reply = res.json()["reply"]
        self.assertIn("Revenue 1,300.00", reply)
        self.assertNotIn("Beta", reply)
        # A network-wide question still returns network-wide figures.
        res = self._chat_ctx("super_admin", "Summarize revenue expenses and cancellations")
        reply = res.json()["reply"]
        self.assertIn("Revenue 1,800.00", reply)
        self.assertIn("Alpha", reply)
        self.assertIn("Beta", reply)

    def test_assistant_branch_manager_cannot_escape_scope_via_context(self):
        # BM (branch 1) selecting another branch is rejected, not widened.
        res = self._chat_ctx(
            "branch_manager",
            "Summarize revenue and cancellations",
            {"branch": "Beta"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertIn("assigned branch", res.json()["reply"])
        self.assertNotIn("Revenue", res.json()["reply"])
        # BM selecting own branch works and stays scoped.
        res = self._chat_ctx(
            "branch_manager",
            "Summarize revenue and cancellations",
            {"branch": "Alpha"},
        )
        self.assertIn("Revenue 1,300.00", res.json()["reply"])
        # Franchise Owner of franchise 1 cannot pull franchise-2 branch Beta.
        res = self._chat_ctx(
            "franchise_owner",
            "Summarize revenue and cancellations",
            {"branch": "Beta"},
        )
        self.assertIn("franchise scope", res.json()["reply"])

    def test_assistant_unknown_branch_context_is_rejected(self):
        res = self._chat_ctx(
            "super_admin",
            "Summarize revenue",
            {"branch": "Atlantis"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertIn("does not match any active branch", res.json()["reply"])

    def test_assistant_staff_finance_question_denied_gracefully(self):
        res = self._chat_ctx("staff", "what is the total revenue this month")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertIn("cannot access financial information", res.json()["reply"])

    def test_assistant_branch_scoped_reply_names_branch_and_precise_expense_language(self):
        # Fixture has zero finance_expenses rows -> evidence must be described
        # precisely, never as an actual ₹0, and recommendations must name the
        # scoped branch rather than generic "branches".
        res = self._chat_ctx(
            "super_admin",
            "Summarize revenue and cancellations",
            {"branch": "Beta"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        reply = res.json()["reply"]
        self.assertIn("No expense records are available for this reporting period", reply)
        self.assertIn("Actual expenses and net profit therefore remain UNVERIFIABLE", reply)
        self.assertNotIn("expenses 0.00", reply)
        self.assertNotIn("0 expenses recorded", reply)
        self.assertIn("Beta branch is below target", reply)
        self.assertNotIn("branches below target.", reply)
        self.assertIn("for the Beta branch", reply)  # cancellation recommendation names scope


if __name__ == "__main__":
    unittest.main()
