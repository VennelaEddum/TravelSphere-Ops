"""Focused tests for environment-gated demo seeding in seed_data.py."""

import os
import sqlite3
import tempfile
import unittest

from database import db_connection
from database.create_auth_tables import create_auth_tables
from database.create_tables import create_tables
from database.seed_data import seed_data


class DemoSeedGateTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "demo_seed_test.db")
        self._saved_env = {
            key: os.environ.get(key)
            for key in ("TRAVELSPHERE_DB_PATH", "SEED_DEMO_DATA", "ENVIRONMENT")
        }
        os.environ["TRAVELSPHERE_DB_PATH"] = self.db_path
        os.environ.pop("SEED_DEMO_DATA", None)
        os.environ.pop("ENVIRONMENT", None)
        create_tables()
        create_auth_tables()  # finance_expenses.created_by FK references users(id)

    def tearDown(self):
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmpdir.cleanup()

    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _metric_counts(self):
        conn = self._conn()
        try:
            perf = conn.execute("SELECT COUNT(*) c FROM performance_records").fetchone()["c"]
            exp = conn.execute("SELECT COUNT(*) c FROM finance_expenses").fetchone()["c"]
            branches = conn.execute("SELECT COUNT(*) c FROM branches").fetchone()["c"]
            return perf, exp, branches
        finally:
            conn.close()

    def test_env_var_absent_seeds_no_demo_metrics(self):
        seed_data()
        perf, exp, branches = self._metric_counts()
        self.assertEqual((perf, exp), (0, 0))
        self.assertEqual(branches, 5)  # branch reference rows still upserted

    def test_explicit_false_and_zero_seed_no_demo_metrics(self):
        for value in ("false", "0", "off"):
            os.environ["SEED_DEMO_DATA"] = value
            seed_data()
        perf, exp, _ = self._metric_counts()
        self.assertEqual((perf, exp), (0, 0))

    def test_production_environment_blocks_seeding(self):
        for env_value in ("production", " Production ", "PRODUCTION", "Prod"):
            os.environ["SEED_DEMO_DATA"] = "true"
            os.environ["ENVIRONMENT"] = env_value
            seed_data()
            perf, exp, _ = self._metric_counts()
            self.assertEqual((perf, exp), (0, 0), f"ENVIRONMENT={env_value!r} must block demo seeding")

    def test_existing_data_unchanged_when_disabled(self):
        # Pre-existing record must survive a disabled seed run untouched.
        seed_data()  # disabled: creates branch reference rows only
        conn = self._conn()
        conn.execute(
            "INSERT INTO performance_records (branch_id, record_date, revenue, target, bookings, cancellations) "
            "VALUES (1, '2026-01-01', 999, 1000, 5, 1)"
        )
        conn.commit()
        conn.close()
        seed_data()
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT revenue FROM performance_records WHERE record_date = '2026-01-01'"
            ).fetchone()
            self.assertEqual(row["revenue"], 999)
            self.assertEqual(conn.execute("SELECT COUNT(*) c FROM performance_records").fetchone()["c"], 1)
        finally:
            conn.close()

    def test_enabled_seed_is_idempotent_and_realistic(self):
        os.environ["SEED_DEMO_DATA"] = "1"
        seed_data()
        seed_data()  # second run must not duplicate anything

        conn = self._conn()
        try:
            dec_perf = conn.execute(
                """SELECT p.*, b.branch_name FROM performance_records p
                   JOIN branches b ON b.branch_id = p.branch_id
                   WHERE p.record_date BETWEEN '2026-12-01' AND '2026-12-19'"""
            ).fetchall()
            self.assertEqual(len(dec_perf), 95)  # 5 branches x 19 days
            for row in dec_perf:
                self.assertGreater(row["cancellations"], 0)
                self.assertLessEqual(row["cancellations"], row["bookings"])
                self.assertGreater(row["bookings"], 0)

            expenses = conn.execute(
                """SELECT e.*, b.branch_name FROM finance_expenses e
                   JOIN branches b ON b.branch_id = e.branch_id
                   WHERE e.expense_date BETWEEN '2026-12-01' AND '2026-12-19'"""
            ).fetchall()
            # Mumbai 7d x 2 + 3 extras x 3 = 23; Pune 23; Hyderabad 23;
            # Nagpur 10d x 2 + 4 extras x 3 = 32; Bengaluru 0.
            self.assertEqual(len(expenses), 101)
            self.assertTrue(all(e["payment_method"] == "DEMO" for e in expenses))
            self.assertTrue(all(e["description"].startswith("[DEMO]") for e in expenses))

            bengaluru_exp = conn.execute(
                """SELECT COUNT(*) c FROM finance_expenses e
                   JOIN branches b ON b.branch_id = e.branch_id
                   WHERE b.branch_name = 'Bengaluru'
                     AND e.expense_date BETWEEN '2026-12-01' AND '2026-12-19'"""
            ).fetchone()["c"]
            self.assertEqual(bengaluru_exp, 0)

            totals = conn.execute(
                """SELECT b.branch_name,
                          COALESCE(SUM(p.revenue), 0) AS revenue,
                          COALESCE(SUM(p.cancellations), 0) AS cancellations,
                          COALESCE(SUM(p.bookings), 0) AS bookings,
                          COALESCE((SELECT SUM(e.amount) FROM finance_expenses e
                                    WHERE e.branch_id = b.branch_id
                                      AND e.expense_date BETWEEN '2026-12-01' AND '2026-12-19'), 0) AS expenses
                   FROM branches b
                   LEFT JOIN performance_records p
                     ON p.branch_id = b.branch_id
                    AND p.record_date BETWEEN '2026-12-01' AND '2026-12-19'
                   GROUP BY b.branch_id"""
            ).fetchall()
            by_name = {r["branch_name"]: r for r in totals}

            # Nagpur: below-target achievement, >10% cancellations, expenses > revenue.
            nagpur = by_name["Nagpur"]
            self.assertLess(nagpur["revenue"] / 19 / 350000, 0.80)
            self.assertGreater(nagpur["cancellations"] / nagpur["bookings"], 0.10)
            self.assertGreater(nagpur["expenses"], nagpur["revenue"])

            # Hyderabad: >10% cancellation rate with healthy revenue.
            hyderabad = by_name["Hyderabad"]
            self.assertGreater(hyderabad["cancellations"] / hyderabad["bookings"], 0.10)
            self.assertLess(hyderabad["expenses"], hyderabad["revenue"])

            # November figures untouched by the December seed.
            nov = conn.execute(
                "SELECT COUNT(*) c, COALESCE(SUM(revenue), 0) rev FROM performance_records "
                "WHERE record_date BETWEEN '2026-11-15' AND '2026-11-18'"
            ).fetchone()
            self.assertEqual(nov["c"], 20)
            self.assertEqual(nov["rev"], 7410000)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
