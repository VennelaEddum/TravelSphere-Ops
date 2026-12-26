import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch
import requests

os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-for-local-finance-tests")
# Keep automated API tests deterministic; live Gemini checks run separately.
os.environ["GEMINI_API_KEY"] = ""

from fastapi import FastAPI
from starlette.testclient import TestClient

from backend import routes_finance
from backend.auth_utils import create_access_token
from backend.finance_agent import (
    _format_facts_for_llm,
    _gemini_explanation,
    answer_finance_question,
    get_finance_snapshot,
    get_financial_anomalies,
    get_target_achievement,
    identify_underperforming_branches,
)
from backend.routes_data import router as data_router
from backend.routes_finance import router
from database import db_connection
from database.create_tables import create_tables


class FinanceApiTests(unittest.TestCase):
    def setUp(self):
        conn = db_connection.get_connection()
        conn.execute("DELETE FROM finance_activity_log")
        conn.execute("DELETE FROM finance_recommendations")
        conn.commit()
        conn.close()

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
                (7, "bm3@t.demo", "Branch 3 Manager", "Branch Manager", 1, 3, "Gamma"),
            ],
        )
        conn.execute("INSERT INTO branches (branch_id, branch_name, city, franchise_id) VALUES (1, 'Alpha', 'A', 1)")
        conn.execute("INSERT INTO branches (branch_id, branch_name, city, franchise_id) VALUES (2, 'Beta', 'B', 2)")
        conn.execute("""CREATE TABLE tasks (
            task_id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT,
            assigned_to INTEGER NOT NULL, assigned_by INTEGER, branch_id INTEGER,
            franchise_id INTEGER, due_date TEXT NOT NULL, priority TEXT, status TEXT
        )""")
        conn.executemany(
            """INSERT INTO performance_records
               (branch_id, record_date, revenue, target, bookings, cancellations)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (1, "2026-01-01", 1000, 1200, 10, 1),
                (1, "2026-01-02", 500, 1200, 5, 0),
                (2, "2026-01-01", 3000, 3000, 20, 2),
            ],
        )
        conn.executemany(
            """INSERT INTO finance_expenses
               (branch_id, expense_date, category, description, amount)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (1, "2026-01-01", "Rent", "Office rent", 200),
                (1, "2026-01-02", "Travel", "Local transport", 50),
                (2, "2026-01-01", "Rent", "Office rent", 600),
                (1, "2026-01-03", "Utilities", "Electricity", 75),
            ],
        )
        conn.commit()
        conn.close()

        cls.app = FastAPI()
        cls.app.include_router(router, prefix="/api/v1")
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

    def headers(self, role):
        claims = {
            "super_admin": {"sub": "admin@travelsphere.demo", "userId": 1, "role": "Super Admin"},
            "franchise_owner": {"sub": "owner@travelsphere.demo", "userId": 2, "role": "Franchise Owner", "franchiseId": 1},
            "branch_manager": {"sub": "manager@travelsphere.demo", "userId": 3, "role": "Branch Manager", "franchiseId": 1, "branchId": 1},
            "staff": {"sub": "staff@travelsphere.demo", "userId": 4, "role": "Staff", "franchiseId": 1, "branchId": 1},
        }[role]
        return {"Authorization": f"Bearer {create_access_token(claims)}"}

    def test_unsigned_demo_role_strings_are_rejected(self):
        response = self.client.get(
            "/api/v1/finance/summary",
            headers={"Authorization": "Bearer demo_jwt_token_super_admin_forged"},
        )
        self.assertEqual(response.status_code, 401)

    def test_finance_agent_snapshot_tools_and_role_scope(self):
        admin = {"userId": 1, "role": "Super Admin"}
        owner = {"userId": 2, "role": "Franchise Owner", "franchiseId": 1}
        manager = {"userId": 3, "role": "Branch Manager", "franchiseId": 1, "branchId": 1}
        snapshot = get_finance_snapshot(admin, "2026-01-01", "2026-01-02")
        self.assertEqual(snapshot["summary"]["revenue"], 4500)
        self.assertEqual(snapshot["summary"]["expenses"], 850)
        self.assertEqual(snapshot["summary"]["branch_count"], 2)
        self.assertEqual(snapshot["summary"]["average_revenue_per_branch"], 2250)
        self.assertAlmostEqual(snapshot["summary"]["target_achievement_percent"], 4500 / 5400 * 100)
        self.assertEqual([row["branch_name"] for row in get_finance_snapshot(owner)["branches"]], ["Alpha"])
        self.assertEqual([row["branch_name"] for row in get_finance_snapshot(manager)["branches"]], ["Alpha"])
        self.assertEqual([row["branch_name"] for row in identify_underperforming_branches(snapshot)], ["Alpha"])
        self.assertEqual(get_target_achievement(snapshot)["remaining_gap"], 900)
        self.assertEqual([item["type"] for item in get_financial_anomalies(snapshot)], ["below_target"])

    def test_finance_agent_fallback_and_staff_denial(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            answer = answer_finance_question(
                "Summarize this month's financial performance",
                {"userId": 1, "role": "Super Admin"},
            )
        self.assertIn("Financial Summary", answer["reply"])
        self.assertIn("Supporting Data", answer["reply"])
        self.assertEqual(answer["agent_source"], "RULE_BASED_FALLBACK")
        self.assertIn("RULE_BASED_FALLBACK", answer["reply"])
        with self.assertRaises(Exception) as raised:
            answer_finance_question("What is branch revenue?", {"userId": 4, "role": "Staff"})
        self.assertEqual(getattr(raised.exception, "status_code", None), 403)

    def test_existing_assistant_routes_finance_questions_to_agent(self):
        response = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("super_admin"),
            json={"message": "Which branch has the highest revenue?"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Financial Summary", response.json()["reply"])
        self.assertIn(response.json()["agent_source"], {"AI_GENERATED", "RULE_BASED_FALLBACK"})
        denied = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("staff"),
            json={"message": "What is the branch revenue?"},
        )
        # Staff finance questions are denied inside the chat reply (no data leaked)
        # rather than surfacing a bare HTTP error to the assistant UI.
        self.assertEqual(denied.status_code, 200, denied.text)
        self.assertIn("cannot access financial information", denied.json()["reply"])
        self.assertNotIn("Revenue", denied.json()["reply"])

    def test_finance_agent_analyze_endpoint_filters_and_enforces_scope(self):
        payload = {
            "question": "Analyze performance and target gaps",
            "branch_id": 1,
            "start_date": "2026-01-01",
            "end_date": "2026-01-02",
        }
        admin = self.client.post(
            "/api/v1/finance/agent/analyze",
            headers=self.headers("super_admin"),
            json=payload,
        )
        self.assertEqual(admin.status_code, 200, admin.text)
        self.assertEqual(admin.json()["records_accessed"], 1)
        self.assertIn("1,500.00", admin.json()["reply"])
        self.assertEqual(admin.json()["agent_source"], "RULE_BASED_FALLBACK")
        self.assertIn(admin.json()["priority"], {"HIGH", "MEDIUM", "LOW"})
        self.assertIsInstance(admin.json()["recommendations"], list)

        for role in ("franchise_owner", "branch_manager"):
            cross_branch = self.client.post(
                "/api/v1/finance/agent/analyze",
                headers=self.headers(role),
                json={**payload, "branch_id": 2},
            )
            self.assertEqual(cross_branch.status_code, 403)
        staff = self.client.post(
            "/api/v1/finance/agent/analyze",
            headers=self.headers("staff"),
            json=payload,
        )
        invalid_branch = self.client.post(
            "/api/v1/finance/agent/analyze",
            headers=self.headers("super_admin"),
            json={**payload, "branch_id": 999},
        )
        reversed_dates = self.client.post(
            "/api/v1/finance/agent/analyze",
            headers=self.headers("super_admin"),
            json={**payload, "start_date": "2026-01-03"},
        )
        self.assertEqual(staff.status_code, 403)
        self.assertEqual(invalid_branch.status_code, 404)
        self.assertEqual(reversed_dates.status_code, 422)

    def test_finance_agent_marks_gemini_output_and_uses_requested_model(self):
        fake_response = Mock()
        fake_response.status_code = 200
        fake_response.raise_for_status.return_value = None
        fake_response.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "- Review conversion quality.\n- Check booking follow-up."}]}}]
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": ""}), patch(
            "backend.finance_agent.requests.post", return_value=fake_response
        ) as post:
            explanation = _gemini_explanation({"summary": {"revenue": 100}})
            answer = answer_finance_question(
                "Summarize financial performance",
                {"userId": 1, "role": "Super Admin"},
            )
        self.assertEqual(explanation, "- Review conversion quality.\n- Check booking follow-up.")
        self.assertIn("gemini-3.5-flash-lite:generateContent", post.call_args.args[0])
        self.assertEqual(post.call_args.kwargs["json"]["generationConfig"]["maxOutputTokens"], 256)
        self.assertEqual(answer["agent_source"], "AI_GENERATED")
        self.assertIn("AI_GENERATED", answer["reply"])

        malformed = Mock()
        malformed.status_code = 200
        malformed.raise_for_status.return_value = None
        malformed.json.return_value = {"candidates": [{"content": None}]}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch(
            "backend.finance_agent.requests.post", return_value=malformed
        ):
            self.assertIsNone(_gemini_explanation({"summary": {}}))

    def test_gemini_errors_and_number_validation_use_fallback(self):
        facts = {"intent": "financial_summary", "summary": {}, "branches": []}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch(
            "backend.finance_agent.requests.post", side_effect=requests.Timeout()
        ), patch("backend.finance_agent.time.sleep") as sleep:
            self.assertIsNone(_gemini_explanation(facts))
            sleep.assert_called_once_with(0.25)
        rate_limited = Mock(status_code=429)
        successful_retry = Mock()
        successful_retry.status_code = 200
        successful_retry.raise_for_status.return_value = None
        successful_retry.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "- Review branch follow-up."}]}}]
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch(
            "backend.finance_agent.requests.post", side_effect=[rate_limited, successful_retry]
        ) as post, patch("backend.finance_agent.time.sleep") as sleep:
            self.assertEqual(_gemini_explanation(facts), "- Review branch follow-up.")
            self.assertEqual(post.call_count, 2)
            sleep.assert_called_once_with(0.25)
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch(
            "backend.finance_agent.requests.post", side_effect=[rate_limited, rate_limited]
        ), patch("backend.finance_agent.time.sleep"):
            self.assertIsNone(_gemini_explanation(facts))
        fake_response = Mock()
        fake_response.status_code = 200
        fake_response.raise_for_status.return_value = None
        fake_response.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "Revenue grew by 12 percent."}]}}]
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch(
            "backend.finance_agent.requests.post", return_value=fake_response
        ):
            self.assertEqual(_gemini_explanation(facts), "Revenue grew by 12 percent.")

    def test_format_facts_for_llm_formats_display_values(self):
        facts = {
            "summary": {
                "revenue": 940000.0,
                "target": 1400000.0,
                "expenses": None,
                "net_after_expenses": None,
                "remaining_target_gap": 460000.0,
                "average_revenue_per_branch": 940000.0,
                "cancellation_rate_percent": 16.82926829268293,
                "target_achievement_percent": 67.14285714285714,
                "bookings": 410,
                "cancellations": 69,
                "perf_records": 4,
                "expense_records": 0,
                "branch_count": 1,
            },
            "branches": [
                {
                    "branch_id": 1, "branch_name": "Alpha", "franchise_id": 1,
                    "revenue": 940000.0, "target": 1400000.0, "expenses": None,
                    "bookings": 410, "cancellations": 69,
                    "perf_records": 4, "expense_records": 0,
                }
            ],
            "requested_branches": [],
            "requested_branch_comparison": [],
            "expense_categories": [{"category": "Operations", "amount": 9500000.0}],
            "anomalies": [],
        }
        formatted = _format_facts_for_llm(facts)
        summary = formatted["summary"]
        # Indian currency grouping with 2 decimals.
        self.assertEqual(summary["revenue"], "₹9,40,000.00")
        self.assertEqual(summary["remaining_target_gap"], "₹4,60,000.00")
        self.assertEqual(formatted["expense_categories"][0]["amount"], "₹95,00,000.00")
        # Percent fields are already percentages — formatted, never re-multiplied.
        self.assertEqual(summary["cancellation_rate_percent"], "16.8%")
        self.assertEqual(summary["target_achievement_percent"], "67.1%")
        # Integer counts preserved as ints.
        self.assertEqual(summary["bookings"], 410)
        self.assertEqual(summary["perf_records"], 4)
        self.assertIsInstance(summary["bookings"], int)
        # Null/unverifiable values preserved exactly — never converted to zero.
        self.assertIsNone(summary["expenses"])
        self.assertIsNone(summary["net_after_expenses"])
        self.assertIsNone(formatted["branches"][0]["expenses"])
        # Nested branch money fields formatted.
        self.assertEqual(formatted["branches"][0]["revenue"], "₹9,40,000.00")
        self.assertEqual(formatted["branches"][0]["bookings"], 410)
        # Original facts dict is not mutated.
        self.assertEqual(facts["summary"]["revenue"], 940000.0)
        self.assertEqual(facts["summary"]["cancellation_rate_percent"], 16.82926829268293)
        self.assertEqual(facts["expense_categories"][0]["amount"], 9500000.0)

    def test_format_facts_for_llm_edge_values(self):
        formatted = _format_facts_for_llm({
            "summary": {"revenue": 500.0, "target": 0.0, "expenses": 0.0},
            "branches": [], "requested_branches": [],
            "requested_branch_comparison": [], "expense_categories": [],
        })["summary"]
        self.assertEqual(formatted["revenue"], "₹500.00")
        # Genuine recorded zero stays a formatted zero, not null.
        self.assertEqual(formatted["expenses"], "₹0.00")

    def test_recommendation_generation_dedup_review_task_and_activity(self):
        headers = self.headers("super_admin")
        first = self.client.post("/api/v1/finance/recommendations/generate", headers=headers)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["count"], 1)
        self.assertEqual(first.json()["generated"][0]["estimated_impact"], 900)
        second = self.client.post("/api/v1/finance/recommendations/generate", headers=headers)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["count"], 0)
        recommendations = self.client.get(
            "/api/v1/finance/recommendations?status=PENDING", headers=self.headers("branch_manager")
        )
        self.assertEqual(recommendations.status_code, 200)
        row = recommendations.json()["recommendations"][0]
        self.assertEqual(row["estimated_impact"], 900)
        recommendation_id = row["recommendation_id"]
        invalid_complete = self.client.post(
            f"/api/v1/finance/recommendations/{recommendation_id}/complete",
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(invalid_complete.status_code, 409)
        approved = self.client.post(
            f"/api/v1/finance/recommendations/{recommendation_id}/review",
            headers=self.headers("branch_manager"), json={"status": "APPROVED"},
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertIsNotNone(approved.json()["task_id"])
        conn = db_connection.get_connection()
        approved_row = conn.execute(
            "SELECT status, reviewed_by, reviewed_at FROM finance_recommendations WHERE recommendation_id = ?",
            (recommendation_id,),
        ).fetchone()
        conn.close()
        self.assertEqual(approved_row["status"], "APPROVED")
        self.assertEqual(approved_row["reviewed_by"], "manager@travelsphere.demo")
        self.assertTrue(approved_row["reviewed_at"])
        duplicate_review = self.client.post(
            f"/api/v1/finance/recommendations/{recommendation_id}/review",
            headers=headers, json={"status": "REJECTED", "notes": "Not applicable"},
        )
        self.assertEqual(duplicate_review.status_code, 409)
        completed = self.client.post(
            f"/api/v1/finance/recommendations/{recommendation_id}/complete",
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(completed.status_code, 200)
        conn = db_connection.get_connection()
        completed_status = conn.execute(
            "SELECT status FROM finance_recommendations WHERE recommendation_id = ?",
            (recommendation_id,),
        ).fetchone()["status"]
        conn.close()
        self.assertEqual(completed_status, "COMPLETED")
        history = self.client.get(
            f"/api/v1/finance/recommendations/{recommendation_id}/activity",
            headers=self.headers("branch_manager"),
        )
        self.assertEqual([item["action"] for item in history.json()["activities"]], ["GENERATED", "APPROVED", "COMPLETED"])
        third = self.client.post("/api/v1/finance/recommendations/generate", headers=headers)
        self.assertEqual(third.status_code, 200)
        self.assertEqual(third.json()["count"], 0)

        completed_filter = self.client.get(
            f"/api/v1/finance/recommendations?branch_id=1&status=COMPLETED",
            headers=headers,
        )
        self.assertEqual(completed_filter.status_code, 200)
        self.assertEqual([row["recommendation_id"] for row in completed_filter.json()["recommendations"]], [recommendation_id])

    def test_concurrent_and_rejected_recommendation_generation_is_deduplicated(self):
        conn = db_connection.get_connection()
        conn.execute("DELETE FROM finance_activity_log")
        conn.execute("DELETE FROM finance_recommendations")
        conn.commit()
        conn.close()

        headers = self.headers("super_admin")
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(
                lambda _: self.client.post("/api/v1/finance/recommendations/generate", headers=headers),
                range(2),
            ))
        self.assertTrue(all(response.status_code == 200 for response in responses))
        self.assertEqual(sum(response.json()["count"] for response in responses), 1)

        pending = self.client.get(
            "/api/v1/finance/recommendations?branch_id=1&status=PENDING",
            headers=headers,
        ).json()["recommendations"]
        self.assertEqual(len(pending), 1)
        recommendation_id = pending[0]["recommendation_id"]
        rejected = self.client.post(
            f"/api/v1/finance/recommendations/{recommendation_id}/review",
            headers=headers,
            json={"status": "REJECTED", "notes": "Do not regenerate this item"},
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)

        repeated = self.client.post("/api/v1/finance/recommendations/generate", headers=headers)
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["count"], 0)
        history = self.client.get(
            f"/api/v1/finance/recommendations/{recommendation_id}/activity",
            headers=headers,
        ).json()["activities"]
        self.assertEqual([item["action"] for item in history], ["GENERATED", "REJECTED"])

    def test_recommendation_scope_rejection_reason_and_invalid_status(self):
        conn = db_connection.get_connection()
        cursor = conn.execute(
            """INSERT INTO finance_recommendations
               (branch_id, recommendation_type, priority, title, description, suggested_action, generated_by)
               VALUES (2, 'TEST', 'LOW', 'Outside', 'Private', 'No action', 'system')"""
        )
        recommendation_id = cursor.lastrowid
        conn.commit()
        conn.close()
        cross_scope = self.client.get(
            f"/api/v1/finance/recommendations/{recommendation_id}/activity",
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(cross_scope.status_code, 404)
        unauthorized_review = self.client.post(
            f"/api/v1/finance/recommendations/{recommendation_id}/review",
            headers=self.headers("branch_manager"),
            json={"status": "APPROVED"},
        )
        self.assertEqual(unauthorized_review.status_code, 404)
        reject_without_reason = self.client.post(
            f"/api/v1/finance/recommendations/{recommendation_id}/review",
            headers=self.headers("super_admin"), json={"status": "REJECTED", "notes": "  "},
        )
        self.assertEqual(reject_without_reason.status_code, 422)
        rejected = self.client.post(
            f"/api/v1/finance/recommendations/{recommendation_id}/review",
            headers=self.headers("super_admin"), json={"status": "REJECTED", "notes": "Verified and closed"},
        )
        self.assertEqual(rejected.status_code, 200)
        conn = db_connection.get_connection()
        rejected_row = conn.execute(
            "SELECT status, reviewed_by, reviewed_at, review_notes FROM finance_recommendations WHERE recommendation_id = ?",
            (recommendation_id,),
        ).fetchone()
        conn.close()
        self.assertEqual(rejected_row["status"], "REJECTED")
        self.assertEqual(rejected_row["reviewed_by"], "admin@travelsphere.demo")
        self.assertTrue(rejected_row["reviewed_at"])
        self.assertEqual(rejected_row["review_notes"], "Verified and closed")
        rejected_filter = self.client.get(
            "/api/v1/finance/recommendations?branch_id=2&status=REJECTED",
            headers=self.headers("super_admin"),
        )
        self.assertEqual(rejected_filter.status_code, 200)
        self.assertEqual([row["recommendation_id"] for row in rejected_filter.json()["recommendations"]], [recommendation_id])
        wrong_branch_filter = self.client.get(
            "/api/v1/finance/recommendations?branch_id=1&status=REJECTED",
            headers=self.headers("super_admin"),
        )
        self.assertEqual(wrong_branch_filter.status_code, 200)
        self.assertEqual(wrong_branch_filter.json()["recommendations"], [])
        history = self.client.get(
            f"/api/v1/finance/recommendations/{recommendation_id}/activity",
            headers=self.headers("super_admin"),
        )
        self.assertEqual([item["action"] for item in history.json()["activities"]], ["REJECTED"])
        invalid_transition = self.client.post(
            f"/api/v1/finance/recommendations/{recommendation_id}/complete",
            headers=self.headers("super_admin"),
        )
        self.assertEqual(invalid_transition.status_code, 409)

    def test_recommendation_outcome_lifecycle_and_scope(self):
        admin_headers = self.headers("super_admin")
        manager_headers = self.headers("branch_manager")
        owner_headers = self.headers("franchise_owner")

        generated = self.client.post("/api/v1/finance/recommendations/generate", headers=admin_headers)
        self.assertEqual(generated.status_code, 200, generated.text)
        self.assertGreater(generated.json()["count"], 0)
        recommendation_id = generated.json()["generated"][0]["recommendation_id"]

        # Pending recommendation: valid response, no linked task, no outcome yet.
        pending_outcome = self.client.get(
            f"/api/v1/finance/recommendations/{recommendation_id}/outcome",
            headers=manager_headers,
        )
        self.assertEqual(pending_outcome.status_code, 200, pending_outcome.text)
        pending_body = pending_outcome.json()
        self.assertIsNone(pending_body["linked_task"])
        self.assertFalse(pending_body["outcome_recorded"])
        self.assertEqual(pending_body["status"], "PENDING")
        self.assertIn("revenue", pending_body["observed_metrics"])
        self.assertIn("causation_notice", pending_body)
        self.assertEqual([a["action"] for a in pending_body["activity_log"]], ["GENERATED"])

        # Approve -> a Workforce task is created and surfaced via activity details.
        approved = self.client.post(
            f"/api/v1/finance/recommendations/{recommendation_id}/review",
            headers=manager_headers, json={"status": "APPROVED"},
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertIsNotNone(approved.json()["task_id"])

        approved_outcome = self.client.get(
            f"/api/v1/finance/recommendations/{recommendation_id}/outcome",
            headers=manager_headers,
        )
        self.assertEqual(approved_outcome.status_code, 200, approved_outcome.text)
        approved_body = approved_outcome.json()
        self.assertIsNotNone(approved_body["linked_task"])
        self.assertEqual(approved_body["linked_task"]["task_id"], approved.json()["task_id"])
        self.assertIn("Review finance recommendation", approved_body["linked_task"]["title"])
        self.assertFalse(approved_body["outcome_recorded"])

        # Complete -> outcome is recorded.
        completed = self.client.post(
            f"/api/v1/finance/recommendations/{recommendation_id}/complete",
            headers=manager_headers,
        )
        self.assertEqual(completed.status_code, 200, completed.text)
        completed_outcome = self.client.get(
            f"/api/v1/finance/recommendations/{recommendation_id}/outcome",
            headers=manager_headers,
        )
        self.assertEqual(completed_outcome.status_code, 200, completed_outcome.text)
        self.assertTrue(completed_outcome.json()["outcome_recorded"])
        self.assertEqual(completed_outcome.json()["status"], "COMPLETED")

        # Invalid recommendation ID -> 404, not 500.
        missing = self.client.get(
            "/api/v1/finance/recommendations/999999/outcome",
            headers=admin_headers,
        )
        self.assertEqual(missing.status_code, 404)

        # Unauthenticated -> 401.
        unauthenticated = self.client.get(
            f"/api/v1/finance/recommendations/{recommendation_id}/outcome",
        )
        self.assertEqual(unauthenticated.status_code, 401)

        # Cross-franchise recommendation is invisible (404) to in-scope-but-wrong roles.
        conn = db_connection.get_connection()
        cursor = conn.execute(
            """INSERT INTO finance_recommendations
               (branch_id, recommendation_type, priority, title, description, suggested_action, generated_by)
               VALUES (2, 'TEST', 'LOW', 'Outside', 'Private', 'No action', 'system')"""
        )
        foreign_id = cursor.lastrowid
        conn.commit()
        conn.close()
        for role_headers in (manager_headers, owner_headers):
            cross_scope = self.client.get(
                f"/api/v1/finance/recommendations/{foreign_id}/outcome",
                headers=role_headers,
            )
            self.assertEqual(cross_scope.status_code, 404)
        admin_outcome = self.client.get(
            f"/api/v1/finance/recommendations/{foreign_id}/outcome",
            headers=admin_headers,
        )
        self.assertEqual(admin_outcome.status_code, 200, admin_outcome.text)
        self.assertIsNone(admin_outcome.json()["linked_task"])

    def test_outcome_expense_evidence_distinguishes_missing_from_zero(self):
        admin_headers = self.headers("super_admin")

        def cleanup():
            conn = db_connection.get_connection()
            conn.execute("DELETE FROM finance_expenses WHERE branch_id = 3")
            conn.execute("DELETE FROM finance_recommendations WHERE branch_id = 3")
            conn.execute("DELETE FROM branches WHERE branch_id = 3")
            conn.commit()
            conn.close()
        self.addCleanup(cleanup)

        conn = db_connection.get_connection()
        conn.execute(
            "INSERT INTO branches (branch_id, branch_name, city, franchise_id) VALUES (3, 'Gamma', 'C', 1)"
        )
        cursor = conn.execute(
            """INSERT INTO finance_recommendations
               (branch_id, recommendation_type, priority, title, description, suggested_action, generated_by)
               VALUES (3, 'TEST', 'LOW', 'NoExpense', 'Private', 'No action', 'system')"""
        )
        rec_id = cursor.lastrowid
        conn.commit()
        conn.close()

        # No expense rows at all -> expenses is null + UNVERIFIABLE, never ₹0.
        outcome = self.client.get(
            f"/api/v1/finance/recommendations/{rec_id}/outcome", headers=admin_headers
        )
        self.assertEqual(outcome.status_code, 200, outcome.text)
        metrics = outcome.json()["observed_metrics"]
        self.assertIsNone(metrics["expenses"])
        self.assertEqual(metrics["expense_evidence_status"], "UNVERIFIABLE")

        # A recorded expense row summing to zero -> genuine ₹0 + AVAILABLE.
        conn = db_connection.get_connection()
        conn.execute(
            """INSERT INTO finance_expenses
               (branch_id, expense_date, category, description, amount)
               VALUES (3, '2026-01-05', 'Adjustments', 'Zero-value entry', 0)"""
        )
        conn.commit()
        conn.close()
        outcome = self.client.get(
            f"/api/v1/finance/recommendations/{rec_id}/outcome", headers=admin_headers
        )
        self.assertEqual(outcome.status_code, 200, outcome.text)
        metrics = outcome.json()["observed_metrics"]
        self.assertEqual(metrics["expenses"], 0.0)
        self.assertEqual(metrics["expense_evidence_status"], "AVAILABLE")

    def test_agent_reply_marks_missing_expense_evidence_unverifiable(self):
        def cleanup():
            conn = db_connection.get_connection()
            conn.execute("DELETE FROM performance_records WHERE branch_id = 3")
            conn.execute("DELETE FROM branches WHERE branch_id = 3")
            conn.commit()
            conn.close()
        self.addCleanup(cleanup)

        conn = db_connection.get_connection()
        conn.execute(
            "INSERT INTO branches (branch_id, branch_name, city, franchise_id) VALUES (3, 'Gamma', 'C', 1)"
        )
        conn.execute(
            """INSERT INTO performance_records
               (branch_id, record_date, revenue, target, bookings, cancellations)
               VALUES (3, '2026-01-01', 5000, 6000, 10, 1)"""
        )
        conn.commit()
        conn.close()

        # Branch Manager scoped to branch 3, which has zero expense rows.
        bm_headers = {"Authorization": f"Bearer {create_access_token({'sub': 'bm3@t.demo', 'userId': 7, 'role': 'Branch Manager', 'branchId': 3, 'franchiseId': 1})}"}
        response = self.client.post(
            "/api/v1/finance/agent/analyze",
            json={"question": "Summarize revenue, expenses, and cancellations for my branch"},
            headers=bm_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        reply = response.json()["reply"]
        self.assertIn("UNVERIFIABLE", reply)
        self.assertIn("No expense records are available for this reporting period", reply)
        self.assertIn("Actual expenses and net profit therefore remain UNVERIFIABLE", reply)
        # Must never imply missing evidence is an actual zero expense.
        self.assertNotIn("expenses 0.00", reply)
        self.assertNotIn("0 expenses recorded", reply)
        # Must not fabricate a numeric net profit for the expense-less branch.
        self.assertNotIn("net after recorded expenses 5,000", reply)
        self.assertNotIn("net after recorded expenses 5000", reply)

    def test_assistant_explicit_date_range_filters_aggregation(self):
        # Natural-language range must reach the SQL layer: Alpha has 1000 on
        # 2026-01-01 and 500 on 2026-01-02, so the full January range = 1500
        # while the single day = 1000.
        res = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("super_admin"),
            json={"message": "Alpha financial performance from 1 January 2026 to 2 January 2026"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        reply = res.json()["reply"]
        self.assertIn("Revenue 1,500.00", reply)
        self.assertIn("Period: 2026-01-01 to 2026-01-02", reply)
        self.assertNotIn("beginning to present", reply)

        res = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("super_admin"),
            json={"message": "Alpha revenue and bookings on 2026-01-01"},
        )
        reply = res.json()["reply"]
        self.assertIn("Revenue 1,000.00", reply)
        self.assertIn("Period: 2026-01-01 to 2026-01-01", reply)

    def test_assistant_context_date_range_overrides_question_period(self):
        res = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("super_admin"),
            json={
                "message": "Alpha revenue and bookings",
                "context": {"branch": "Alpha", "start_date": "2026-01-02", "end_date": "2026-01-02"},
            },
        )
        self.assertEqual(res.status_code, 200, res.text)
        reply = res.json()["reply"]
        self.assertIn("Revenue 500.00", reply)
        self.assertIn("Period: 2026-01-02 to 2026-01-02", reply)

    def test_assistant_unparsed_date_expression_asks_clarification(self):
        res = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("super_admin"),
            json={"message": "Alpha revenue in November 2026"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertIn("couldn't interpret the date range", body["reply"])
        self.assertEqual(body["records_accessed"], 0)
        self.assertNotIn("Revenue ", body["reply"])

    def test_assistant_branch_specific_recommendation_names_branch(self):
        # Ops-style check lives in test_ops_api; here Beta is below target
        # (3000 revenue vs 3000 target is NOT below) — use Alpha scoped via
        # context where Alpha total 1500 < target 2400.
        res = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("super_admin"),
            json={
                "message": "Summarize revenue and cancellations",
                "context": {"branch": "Alpha"},
            },
        )
        self.assertEqual(res.status_code, 200, res.text)
        reply = res.json()["reply"]
        self.assertIn("Alpha branch is below target", reply)
        self.assertNotIn("branches below target.", reply)

    def test_assistant_exact_browser_prompt_scopes_every_section(self):
        # Exact reproduction of the reported browser query. Alpha = branch 1
        # (revenue 1500 in range), Beta = branch 2 (revenue 3000), network = 4500.
        msg = (
            "Show Alpha branch financial performance from 1 January 2026 to 2 January 2026. "
            "Include revenue, target, target achievement, bookings, cancellations, "
            "cancellation rate and expenses. "
            "Do not include any other branch or network-wide figures."
        )
        for payload in ({"message": msg}, {"message": msg, "context": {"branch": "Alpha"}}):
            res = self.client.post(
                "/api/v1/assistant/chat",
                headers=self.headers("super_admin"),
                json=payload,
            )
            self.assertEqual(res.status_code, 200, res.text)
            body = res.json()
            reply = body["reply"]
            # Every section must carry Alpha-only aggregates.
            self.assertIn("Revenue 1,500.00", reply)
            self.assertIn("Period: 2026-01-01 to 2026-01-02", reply)
            self.assertIn("Alpha", body["data_scope"])
            # No network totals, no other branch names anywhere in the reply.
            self.assertNotIn("4,500.00", reply)
            self.assertNotIn("3,000.00", reply)
            self.assertNotIn("Beta", reply)
            # Expenses ARE recorded for Alpha in this range -> real figure, not UNVERIFIABLE.
            self.assertIn("recorded expenses 250.00", reply)

    def test_assistant_all_branches_scope_still_returns_network(self):
        res = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("super_admin"),
            json={"message": "Summarize revenue, target, bookings, and cancellations for all branches from 1 January 2026 to 2 January 2026"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        reply = res.json()["reply"]
        self.assertIn("Revenue 4,500.00", reply)
        self.assertIn("Alpha", reply)
        self.assertIn("Beta", reply)

    def test_assistant_branch_manager_text_mention_cannot_escape_scope(self):
        # BM (branch 1) naming branch 2 must be denied, not widened — the
        # auto-scope resolves branch 2 then _finance_scope rejects it.
        res = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("branch_manager"),
            json={"message": "Beta revenue and bookings"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        reply = res.json()["reply"]
        self.assertIn("assigned branch", reply)
        self.assertNotIn("3,000.00", reply)

    def test_assistant_empty_period_is_unverifiable_not_zero(self):
        # No performance_records exist for March 2026 — missing data must not
        # be reported as genuine zero activity.
        res = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("super_admin"),
            json={"message": "Alpha revenue, target, bookings and cancellations from 1 March 2026 to 31 March 2026"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        reply = res.json()["reply"]
        self.assertIn("UNVERIFIABLE", reply)
        self.assertIn("no performance records match this scope", reply)
        self.assertIn("NOT_ASSESSABLE", reply)
        self.assertNotIn("Revenue 0.00", reply)
        self.assertNotIn("bookings 0;", reply)
        self.assertNotIn("Revenue 0", reply)

    def test_assistant_genuine_zero_records_still_show_zero(self):
        def cleanup():
            conn = db_connection.get_connection()
            conn.execute("DELETE FROM performance_records WHERE branch_id = 1 AND record_date = '2026-03-05'")
            conn.commit()
            conn.close()
        self.addCleanup(cleanup)
        conn = db_connection.get_connection()
        conn.execute(
            """INSERT INTO performance_records
               (branch_id, record_date, revenue, target, bookings, cancellations)
               VALUES (1, '2026-03-05', 0, 0, 0, 0)"""
        )
        conn.commit()
        conn.close()
        res = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("super_admin"),
            json={"message": "Alpha revenue on 2026-03-05"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        reply = res.json()["reply"]
        # A genuinely recorded zero IS a real figure, not UNVERIFIABLE.
        self.assertIn("Revenue 0.00", reply)
        self.assertNotIn("NOT_ASSESSABLE", reply)

    def test_assistant_partial_period_marks_missing_branch_unverifiable(self):
        # Only Alpha has a 2026-01-02 record; Beta's only record is 2026-01-01.
        res = self.client.post(
            "/api/v1/assistant/chat",
            headers=self.headers("super_admin"),
            json={"message": "Alpha and Beta revenue on 2026-01-02"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        reply = res.json()["reply"]
        self.assertIn("Revenue 500.00", reply)  # Alpha's recorded figure only
        self.assertIn("Beta: revenue, target, bookings, cancellations: UNVERIFIABLE", reply)

    def test_humanize_metrics_labels(self):
        from backend.finance_agent import _humanize_metrics
        text = _humanize_metrics(
            "cancellation_rate_percent was high; remaining_target_gap and "
            "target_achievement_percent improved; high_cancellation_rate anomaly."
        )
        self.assertIn("cancellation rate", text)
        self.assertIn("remaining target gap", text)
        self.assertIn("target achievement", text)
        self.assertIn("high cancellation rate", text)
        self.assertNotIn("cancellation_rate_percent", text)
        self.assertNotIn("remaining_target_gap", text)

    def test_summary_calculations_and_date_filter(self):
        response = self.client.get(
            "/api/v1/finance/summary?branch_id=1&start_date=2026-01-01&end_date=2026-01-02",
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(response.status_code, 200)
        summary = response.json()["summary"]
        self.assertEqual(summary["revenue"], 1500)
        self.assertEqual(summary["target"], 2400)
        self.assertEqual(summary["expenses"], 250)
        self.assertEqual(summary["net_after_expenses"], 1250)
        self.assertEqual(summary["bookings"], 15)
        self.assertEqual(summary["cancellations"], 1)
        self.assertEqual(summary["branch_count"], 1)
        self.assertEqual(summary["average_revenue_per_branch"], 1500)
        self.assertEqual(summary["cancellation_rate_percent"], 100 / 15)
        self.assertEqual(summary["remaining_target_gap"], 900)
        self.assertEqual(summary["expense_categories"], [
            {"category": "Rent", "amount": 200},
            {"category": "Travel", "amount": 50},
        ])

    def test_category_filter_and_server_calculated_branch_trends(self):
        summary_response = self.client.get(
            "/api/v1/finance/summary?branch_id=1&category=Rent",
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(summary_response.status_code, 200, summary_response.text)
        self.assertEqual(summary_response.json()["summary"]["expenses"], 200)
        self.assertEqual(summary_response.json()["summary"]["expense_categories"], [{"category": "Rent", "amount": 200}])

        branches_response = self.client.get(
            "/api/v1/finance/branches?start_date=2026-01-01&end_date=2026-01-02&category=Rent",
            headers=self.headers("super_admin"),
        )
        self.assertEqual(branches_response.status_code, 200, branches_response.text)
        alpha = next(row for row in branches_response.json()["branches"] if row["branch_id"] == 1)
        self.assertEqual(alpha["expenses"], 200)
        self.assertAlmostEqual(alpha["target_achievement_percent"], 62.5)
        self.assertEqual(alpha["remaining_target_gap"], 900)
        self.assertAlmostEqual(alpha["cancellation_rate_percent"], 100 / 15)
        self.assertEqual(alpha["net_after_expenses"], 1300)
        self.assertEqual(alpha["performance_status"], "BELOW_TARGET")

        trend_response = self.client.get(
            "/api/v1/finance/trends?branch_id=1&category=Rent",
            headers=self.headers("branch_manager"),
        )
        self.assertEqual(trend_response.status_code, 200, trend_response.text)
        jan1 = next(row for row in trend_response.json()["trends"] if row["date"] == "2026-01-01")
        self.assertEqual(jan1["expenses"], 200)
        self.assertEqual(jan1["net_after_expenses"], 800)
        self.assertEqual(trend_response.json()["revenue_change_percent"], -50)

    def test_performance_status_bands_include_watch(self):
        # Isolate each achievement band on its own record_date.
        conn = db_connection.get_connection()
        conn.executemany(
            """INSERT INTO performance_records
               (branch_id, record_date, revenue, target, bookings, cancellations)
               VALUES (1, ?, ?, 1000, 10, 1)""",
            [("2026-03-01", 950), ("2026-03-02", 850), ("2026-03-03", 1000)],
        )
        conn.commit()
        conn.close()

        def cleanup():
            conn = db_connection.get_connection()
            conn.execute("DELETE FROM performance_records WHERE branch_id = 1 AND record_date IN ('2026-03-01','2026-03-02','2026-03-03')")
            conn.commit()
            conn.close()
        self.addCleanup(cleanup)

        def status_for(day):
            res = self.client.get(
                f"/api/v1/finance/branches?start_date={day}&end_date={day}",
                headers=self.headers("super_admin"),
            )
            self.assertEqual(res.status_code, 200, res.text)
            alpha = next(b for b in res.json()["branches"] if b["branch_id"] == 1)
            beta = next(b for b in res.json()["branches"] if b["branch_id"] == 2)
            return alpha["performance_status"], beta["performance_status"]

        # 95% -> WATCH; branch with no records that day -> NO_TARGET
        self.assertEqual(status_for("2026-03-01"), ("WATCH", "NO_TARGET"))
        # 85% -> AT_RISK
        self.assertEqual(status_for("2026-03-02"), ("AT_RISK", "NO_TARGET"))
        # 100% -> TARGET_ACHIEVED
        self.assertEqual(status_for("2026-03-03"), ("TARGET_ACHIEVED", "NO_TARGET"))
        # 62.5% fixture case remains BELOW_TARGET and still feeds underperforming_branches
        res = self.client.get(
            "/api/v1/finance/branches?start_date=2026-01-01&end_date=2026-01-02&category=Rent",
            headers=self.headers("super_admin"),
        )
        alpha = next(b for b in res.json()["branches"] if b["branch_id"] == 1)
        self.assertEqual(alpha["performance_status"], "BELOW_TARGET")
        self.assertIn(
            {"branch_id": 1, "branch_name": alpha["branch_name"]},
            res.json()["underperforming_branches"],
        )

    def test_role_scopes_and_staff_denial(self):
        owner = self.client.get("/api/v1/finance/branches", headers=self.headers("franchise_owner"))
        self.assertEqual([row["branch_id"] for row in owner.json()["branches"]], [1])
        manager = self.client.get("/api/v1/finance/branches", headers=self.headers("branch_manager"))
        self.assertEqual([row["branch_id"] for row in manager.json()["branches"]], [1])
        admin = self.client.get("/api/v1/finance/branches", headers=self.headers("super_admin"))
        self.assertEqual({row["branch_id"] for row in admin.json()["branches"]}, {1, 2})
        forbidden = self.client.get("/api/v1/finance/summary", headers=self.headers("staff"))
        self.assertEqual(forbidden.status_code, 403)
        forbidden_recommendations = self.client.get(
            "/api/v1/finance/recommendations", headers=self.headers("staff")
        )
        self.assertEqual(forbidden_recommendations.status_code, 403)

    def test_cross_scope_branch_filters_are_forbidden(self):
        manager = self.client.get(
            "/api/v1/finance/summary?branch_id=2", headers=self.headers("branch_manager")
        )
        owner = self.client.get(
            "/api/v1/finance/summary?branch_id=2", headers=self.headers("franchise_owner")
        )
        self.assertEqual(manager.status_code, 403)
        self.assertEqual(owner.status_code, 403)

    def test_franchise_filter_is_role_scoped(self):
        admin = self.client.get(
            "/api/v1/finance/branches?franchise_id=1", headers=self.headers("super_admin")
        )
        self.assertEqual(admin.status_code, 200)
        self.assertEqual([item["branch_id"] for item in admin.json()["branches"]], [1])
        self.assertEqual(admin.json()["branches"][0]["franchise_name"], "One")
        owner = self.client.get(
            "/api/v1/finance/summary?franchise_id=2", headers=self.headers("franchise_owner")
        )
        manager = self.client.get(
            "/api/v1/finance/trends?franchise_id=2", headers=self.headers("branch_manager")
        )
        self.assertEqual(owner.status_code, 403)
        self.assertEqual(manager.status_code, 403)

    def test_expense_category_and_date_filters(self):
        response = self.client.get(
            "/api/v1/finance/expenses?category=Rent&start_date=2026-01-01&end_date=2026-01-01",
            headers=self.headers("super_admin"),
        )
        self.assertEqual(response.status_code, 200)
        rows = response.json()["expenses"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row["category"] == "Rent" for row in rows))

    def test_trends_include_performance_and_expense_only_dates(self):
        response = self.client.get("/api/v1/finance/trends", headers=self.headers("super_admin"))
        self.assertEqual(response.status_code, 200)
        rows = response.json()["trends"]
        self.assertEqual(
            [row["date"] for row in rows],
            ["2026-01-01", "2026-01-02", "2026-01-03"],
        )
        self.assertEqual(rows[0]["revenue"], 4000)
        self.assertEqual(rows[0]["expenses"], 800)
        self.assertEqual(rows[2]["revenue"], 0)
        self.assertEqual(rows[2]["expenses"], 75)

    def test_invalid_date_ranges_and_dates(self):
        inverted = self.client.get(
            "/api/v1/finance/summary?start_date=2026-01-02&end_date=2026-01-01",
            headers=self.headers("super_admin"),
        )
        invalid = self.client.get(
            "/api/v1/finance/trends?start_date=not-a-date",
            headers=self.headers("super_admin"),
        )
        self.assertEqual(inverted.status_code, 422)
        self.assertEqual(invalid.status_code, 422)

    def test_empty_results_and_database_errors(self):
        empty = self.client.get(
            "/api/v1/finance/expenses?category=Missing", headers=self.headers("super_admin")
        )
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json()["expenses"], [])

        original_get_connection = routes_finance.get_connection
        def fail_connection():
            raise sqlite3.OperationalError("test database failure")

        routes_finance.get_connection = fail_connection
        try:
            failed = self.client.get("/api/v1/finance/summary", headers=self.headers("super_admin"))
        finally:
            routes_finance.get_connection = original_get_connection
        self.assertEqual(failed.status_code, 500)


if __name__ == "__main__":
    unittest.main(verbosity=2)

