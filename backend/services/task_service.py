import sqlite3
from typing import Optional


def insert_task_record(
    conn: sqlite3.Connection,
    *,
    title: str,
    description: Optional[str],
    assigned_to: Optional[int],
    assigned_by: Optional[int],
    branch_id: Optional[int],
    franchise_id: Optional[int],
    due_date: str,
    priority: str,
    status: str = "Pending",
    created_at: Optional[str] = None,
    update_timestamp: bool = False,
    source_recommendation_id: Optional[int] = None,
    checklist_run_id: Optional[int] = None,
    checklist_category: Optional[str] = None,
) -> int:
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()}
    has_m4 = {"source_recommendation_id", "checklist_run_id", "checklist_category"}.issubset(existing_cols)
    has_created = "created_at" in existing_cols
    has_updated = "updated_at" in existing_cols

    base_values = [
        title,
        description,
        assigned_to,
        assigned_by,
        branch_id,
        franchise_id,
        due_date,
        priority,
        status,
    ]

    if has_m4 and has_created and update_timestamp and has_updated:
        cursor = conn.execute(
            """
            INSERT INTO tasks (
                title, description, assigned_to, assigned_by, branch_id, franchise_id,
                due_date, priority, status, source_recommendation_id, checklist_run_id,
                checklist_category, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP), COALESCE(?, CURRENT_TIMESTAMP))
            """,
            [*base_values, source_recommendation_id, checklist_run_id, checklist_category, created_at, created_at],
        )
    elif has_m4 and has_created:
        cursor = conn.execute(
            """
            INSERT INTO tasks (
                title, description, assigned_to, assigned_by, branch_id, franchise_id,
                due_date, priority, status, source_recommendation_id, checklist_run_id,
                checklist_category, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))
            """,
            [*base_values, source_recommendation_id, checklist_run_id, checklist_category, created_at],
        )
    elif has_m4:
        cursor = conn.execute(
            """
            INSERT INTO tasks (
                title, description, assigned_to, assigned_by, branch_id, franchise_id,
                due_date, priority, status, source_recommendation_id, checklist_run_id,
                checklist_category
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [*base_values, source_recommendation_id, checklist_run_id, checklist_category],
        )
    elif has_created and update_timestamp and has_updated:
        cursor = conn.execute(
            """
            INSERT INTO tasks (
                title, description, assigned_to, assigned_by, branch_id, franchise_id,
                due_date, priority, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP), COALESCE(?, CURRENT_TIMESTAMP))
            """,
            [*base_values, created_at, created_at],
        )
    elif has_created:
        cursor = conn.execute(
            """
            INSERT INTO tasks (
                title, description, assigned_to, assigned_by, branch_id, franchise_id,
                due_date, priority, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))
            """,
            [*base_values, created_at],
        )
    else:
        cursor = conn.execute(
            """
            INSERT INTO tasks (
                title, description, assigned_to, assigned_by, branch_id, franchise_id,
                due_date, priority, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            base_values,
        )

    return int(cursor.lastrowid)
