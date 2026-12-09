import sqlite3
from database.db_connection import get_connection


def _existing_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {row["name"] for row in rows}


def run_migration() -> None:
    conn = get_connection()
    try:
        cur = conn.cursor()

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS staff_profiles (
                profile_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                employee_code TEXT,
                department TEXT DEFAULT 'Operations',
                shift_timing TEXT DEFAULT '09:30 AM - 06:30 PM',
                leave_balance INTEGER NOT NULL DEFAULT 15,
                productivity_score INTEGER NOT NULL DEFAULT 85,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS leave_requests (
                leave_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                franchise_id INTEGER,
                branch_id INTEGER,
                leave_type TEXT NOT NULL DEFAULT 'Casual Leave',
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                days_count INTEGER NOT NULL DEFAULT 1,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending',
                reviewed_by INTEGER,
                review_note TEXT,
                reviewed_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (reviewed_by) REFERENCES users(id)
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS attendance_logs (
                attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                franchise_id INTEGER,
                branch_id INTEGER,
                work_date TEXT NOT NULL,
                shift_timing TEXT DEFAULT '09:30 AM - 06:30 PM',
                punch_in TEXT,
                punch_out TEXT,
                status TEXT NOT NULL DEFAULT 'Not Punched',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, work_date),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
            """
        )

        if cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='tasks'").fetchone():
            cols = _existing_columns(conn, "tasks")
            if "updated_at" not in cols:
                cur.execute("ALTER TABLE tasks ADD COLUMN updated_at TEXT")
            if "completed_at" not in cols:
                cur.execute("ALTER TABLE tasks ADD COLUMN completed_at TEXT")

        users = cur.execute(
            "SELECT id, role FROM users WHERE LOWER(COALESCE(role, '')) != 'super_admin'"
        ).fetchall()
        for idx, u in enumerate(users, start=1):
            cur.execute(
                """
                INSERT OR IGNORE INTO staff_profiles
                    (user_id, employee_code, department, shift_timing, leave_balance, productivity_score)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    u["id"],
                    f"EMP-{u['id']:03d}",
                    "Branch Operations" if "manager" in (u["role"] or "").lower() else "Travel & Bookings",
                    "09:30 AM - 06:30 PM",
                    15,
                    min(96, 80 + idx * 3),
                ),
            )

        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    run_migration()
    print("Module 4 workforce migration completed.")
