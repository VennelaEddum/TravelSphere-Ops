import os
import re
import sqlite3
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.db_connection import get_connection


def _existing_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {row["name"] for row in rows}


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _make_task_assignee_nullable(conn: sqlite3.Connection) -> None:
    table_exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'tasks'"
    ).fetchone()
    if not table_exists:
        return

    columns = conn.execute("PRAGMA table_info(tasks)").fetchall()
    assignee_column = next((column for column in columns if column["name"] == "assigned_to"), None)
    if assignee_column is None:
        raise RuntimeError("The tasks table does not contain assigned_to.")

    has_claimed_at = any(column["name"] == "claimed_at" for column in columns)
    if not assignee_column["notnull"]:
        if not has_claimed_at:
            conn.execute("ALTER TABLE tasks ADD COLUMN claimed_at TEXT")
        return

    original_schema = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'tasks'"
    ).fetchone()["sql"]
    table_pattern = re.compile(
        r'(?is)^(\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?)(?:"tasks"|`tasks`|\[tasks\]|tasks)(?=\s*\()'
    )
    nullable_schema, renamed_count = table_pattern.subn(
        r'\1"tasks__module4_rebuild"',
        original_schema,
        count=1,
    )
    if not renamed_count:
        raise RuntimeError("Could not safely prepare the tasks table for rebuilding.")

    assignee_pattern = re.compile(
        r'(?i)(?P<column>(?:"assigned_to"|`assigned_to`|\[assigned_to\]|assigned_to)\s+[A-Za-z0-9_]+)\s+NOT\s+NULL\b'
    )
    nullable_schema, relaxed_count = assignee_pattern.subn(
        r'\g<column>',
        nullable_schema,
        count=1,
    )
    if not relaxed_count:
        raise RuntimeError("Could not safely make tasks.assigned_to nullable.")

    rebuild_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'tasks__module4_rebuild'"
    ).fetchone()
    if rebuild_table:
        raise RuntimeError("A previous tasks table rebuild appears incomplete.")

    indexes = [
        row["sql"]
        for row in conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = 'tasks' AND sql IS NOT NULL"
        ).fetchall()
    ]
    triggers = [
        row["sql"]
        for row in conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'tasks' AND sql IS NOT NULL"
        ).fetchall()
    ]
    old_column_names = [column["name"] for column in columns]
    quoted_columns = ", ".join(_quote_identifier(name) for name in old_column_names)
    old_count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]

    sequence_row = None
    has_sequence_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sqlite_sequence'"
    ).fetchone()
    if has_sequence_table:
        sequence_row = conn.execute(
            "SELECT seq FROM sqlite_sequence WHERE name = 'tasks'"
        ).fetchone()

    conn.execute(nullable_schema)
    if not has_claimed_at:
        conn.execute('ALTER TABLE "tasks__module4_rebuild" ADD COLUMN claimed_at TEXT')
    conn.execute(
        f'INSERT INTO "tasks__module4_rebuild" ({quoted_columns}) '
        f'SELECT {quoted_columns} FROM "tasks"'
    )

    new_count = conn.execute('SELECT COUNT(*) FROM "tasks__module4_rebuild"').fetchone()[0]
    if new_count != old_count:
        raise sqlite3.IntegrityError("Task rows were not fully copied during the schema migration.")

    conn.execute('DROP TABLE "tasks"')
    conn.execute('ALTER TABLE "tasks__module4_rebuild" RENAME TO "tasks"')
    for index_sql in indexes:
        conn.execute(index_sql)
    for trigger_sql in triggers:
        conn.execute(trigger_sql)

    if sequence_row:
        current_sequence = conn.execute(
            "SELECT seq FROM sqlite_sequence WHERE name = 'tasks'"
        ).fetchone()
        if current_sequence:
            conn.execute(
                "UPDATE sqlite_sequence SET seq = MAX(seq, ?) WHERE name = 'tasks'",
                (sequence_row["seq"],),
            )
        else:
            conn.execute(
                "INSERT INTO sqlite_sequence (name, seq) VALUES ('tasks', ?)",
                (sequence_row["seq"],),
            )

    if conn.execute("PRAGMA foreign_key_check(tasks)").fetchone():
        raise sqlite3.IntegrityError("Foreign key validation failed after rebuilding the tasks table.")


def run_migration() -> None:
    conn = get_connection()
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN IMMEDIATE")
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
            _make_task_assignee_nullable(conn)
            task_columns = _existing_columns(conn, "tasks")
            if "reassignment_requested" not in task_columns:
                cur.execute("ALTER TABLE tasks ADD COLUMN reassignment_requested INTEGER DEFAULT 0")
            if "reassignment_reason" not in task_columns:
                cur.execute("ALTER TABLE tasks ADD COLUMN reassignment_reason TEXT")
            if "blocked_reason" not in task_columns:
                cur.execute("ALTER TABLE tasks ADD COLUMN blocked_reason TEXT")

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
        conn.execute("PRAGMA foreign_keys = ON")
    except Exception:
        conn.rollback()
        conn.execute("PRAGMA foreign_keys = ON")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    run_migration()
    print("Module 4 workforce migration completed.")
