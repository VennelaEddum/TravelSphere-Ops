"""SEC-01 regression tests: demo credential seeding must be opt-in and can
never reset an existing user's password, including in production.

All tests run against a temporary SQLite database; the real
database/travelspere.db is never opened or modified.
"""

import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from database import db_connection
from database.create_tables import create_tables
from database.seed_data import seed_data
from database.create_auth_tables import create_auth_tables
from database.migrate_four_roles_hierarchy import migrate_database
from database.db_connection import demo_seed_enabled

DEMO_EMAILS = [
    "admin@travelsphere.demo",
    "owner@travelsphere.demo",
    "manager@travelsphere.demo",
    "staff@travelsphere.demo",
]


class DemoSeedGuardTests(unittest.TestCase):
    def setUp(self):
        handle, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        self._db_patch = patch.object(db_connection, "DB_PATH", self.db_path)
        self._db_patch.start()
        self._env_patch = patch.dict(
            os.environ,
            {"SEED_DEMO_ACCOUNTS": "", "ENVIRONMENT": "development"},
        )
        self._env_patch.start()
        os.environ.pop("SEED_DEMO_ACCOUNTS", None)
        create_tables()
        seed_data()
        create_auth_tables()

    def tearDown(self):
        self._env_patch.stop()
        self._db_patch.stop()
        try:
            os.remove(self.db_path)
        except PermissionError:
            pass

    def _run_migration(self):
        migrate_database()

    def _user_count(self):
        conn = db_connection.get_connection()
        try:
            return conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        finally:
            conn.close()

    def _password_hash(self, email):
        conn = db_connection.get_connection()
        try:
            row = conn.execute(
                "SELECT password_hash, is_active FROM users WHERE email = ?", (email,)
            ).fetchone()
            return (row["password_hash"], row["is_active"]) if row else None
        finally:
            conn.close()

    def _set_password_hash(self, email, new_hash):
        conn = db_connection.get_connection()
        try:
            conn.execute(
                "UPDATE users SET password_hash = ?, is_active = 0 WHERE email = ?",
                (new_hash, email),
            )
            conn.commit()
        finally:
            conn.close()

    # 1. Demo seeding disabled by default -------------------------------------
    def test_demo_seeding_disabled_by_default(self):
        os.environ.pop("SEED_DEMO_ACCOUNTS", None)
        self.assertFalse(demo_seed_enabled())
        self._run_migration()
        for email in DEMO_EMAILS:
            self.assertIsNone(self._password_hash(email), f"{email} should not exist")
        self.assertEqual(self._user_count(), 0)

    # 2. Explicit opt-in works in development ---------------------------------
    def test_demo_seeding_opt_in_development(self):
        os.environ["SEED_DEMO_ACCOUNTS"] = "1"
        self.assertTrue(demo_seed_enabled())
        self._run_migration()
        for email in DEMO_EMAILS:
            self.assertIsNotNone(self._password_hash(email), f"{email} missing")
        self.assertEqual(self._user_count(), 4)

    # 3. Production refuses demo seeding even when flag is enabled ------------
    def test_production_refuses_demo_seeding(self):
        os.environ["SEED_DEMO_ACCOUNTS"] = "1"
        os.environ["ENVIRONMENT"] = "production"
        self.assertFalse(demo_seed_enabled())
        self._run_migration()
        for email in DEMO_EMAILS:
            self.assertIsNone(self._password_hash(email), f"{email} must not exist in prod")
        self.assertEqual(self._user_count(), 0)

    def test_production_alias_prod_refuses_demo_seeding(self):
        os.environ["SEED_DEMO_ACCOUNTS"] = "true"
        os.environ["ENVIRONMENT"] = "prod"
        self.assertFalse(demo_seed_enabled())

    # 4. Existing admin password hash survives migration ----------------------
    def test_existing_admin_password_hash_unchanged_after_migration(self):
        os.environ["SEED_DEMO_ACCOUNTS"] = "1"
        self._run_migration()
        original = self._password_hash("admin@travelsphere.demo")
        self.assertIsNotNone(original)

        # Simulate an administrator changing the password and deactivating.
        self._set_password_hash("admin@travelsphere.demo", "$2b$12$changedbyadmin000000000000000000000000000000000000000000000")

        # Re-run full initialization + migration (flag still enabled).
        create_auth_tables()
        self._run_migration()
        # And once more with seeding disabled, as production startup would.
        os.environ.pop("SEED_DEMO_ACCOUNTS", None)
        create_auth_tables()
        self._run_migration()

        after = self._password_hash("admin@travelsphere.demo")
        self.assertEqual(after[0], "$2b$12$changedbyadmin000000000000000000000000000000000000000000000")
        self.assertEqual(after[1], 0, "is_active must not be re-enabled by migrations")

    # 5. Repeated initialization never resets user passwords ------------------
    def test_repeated_initialization_preserves_passwords(self):
        os.environ["SEED_DEMO_ACCOUNTS"] = "1"
        self._run_migration()
        for email in DEMO_EMAILS:
            conn = db_connection.get_connection()
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE email = ?",
                (f"custom-hash-{email}", email),
            )
            conn.commit()
            conn.close()

        for _ in range(3):
            create_auth_tables()
            self._run_migration()

        for email in DEMO_EMAILS:
            self.assertEqual(
                self._password_hash(email)[0],
                f"custom-hash-{email}",
                f"{email} password_hash was reset by re-initialization",
            )

    # 6. Disabled seeding leaves existing users untouched ---------------------
    def test_disabled_seeding_preserves_existing_users(self):
        os.environ["SEED_DEMO_ACCOUNTS"] = "1"
        self._run_migration()
        os.environ.pop("SEED_DEMO_ACCOUNTS", None)
        self._set_password_hash("staff@travelsphere.demo", "staff-custom-hash")

        self._run_migration()
        self.assertEqual(self._password_hash("staff@travelsphere.demo")[0], "staff-custom-hash")
        self.assertEqual(self._user_count(), 4)

    # 7. Demo fixtures (tasks/bookings) are also gated -------------------------
    def test_demo_fixtures_gated_by_flag(self):
        self._run_migration()
        conn = db_connection.get_connection()
        try:
            tasks = conn.execute("SELECT COUNT(*) AS c FROM tasks").fetchone()["c"]
            bookings = conn.execute("SELECT COUNT(*) AS c FROM bookings").fetchone()["c"]
        finally:
            conn.close()
        self.assertEqual(tasks, 0)
        self.assertEqual(bookings, 0)

        os.environ["SEED_DEMO_ACCOUNTS"] = "1"
        self._run_migration()
        conn = db_connection.get_connection()
        try:
            tasks = conn.execute("SELECT COUNT(*) AS c FROM tasks").fetchone()["c"]
            bookings = conn.execute("SELECT COUNT(*) AS c FROM bookings").fetchone()["c"]
        finally:
            conn.close()
        self.assertGreater(tasks, 0)
        self.assertGreater(bookings, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
