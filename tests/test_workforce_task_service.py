import sqlite3

from backend.routes_finance import _create_recommendation_task


def test_finance_recommendation_task_uses_caller_transaction():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE branches (branch_id INTEGER PRIMARY KEY, franchise_id INTEGER);
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            branch_id INTEGER,
            role TEXT,
            is_active INTEGER
        );
        CREATE TABLE tasks (
            task_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            assigned_to INTEGER NOT NULL,
            assigned_by INTEGER,
            branch_id INTEGER,
            franchise_id INTEGER,
            due_date TEXT NOT NULL,
            priority TEXT,
            status TEXT
        );
        INSERT INTO branches VALUES (1, 7);
        INSERT INTO users VALUES (12, 1, 'Branch Manager', 1);
        """
    )

    task_id = _create_recommendation_task(
        conn,
        {
            "branch_id": 1,
            "title": "Review cashflow",
            "suggested_action": "Review expenses",
            "priority": "high",
        },
        {"userId": 4},
    )

    row = conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
    assert row["assigned_to"] == 12
    assert row["assigned_by"] == 4
    assert row["branch_id"] == 1
    assert row["franchise_id"] == 7
    assert row["priority"] == "High"
    assert row["status"] == "Pending"
    assert conn.in_transaction

    conn.rollback()
    assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
    conn.close()
