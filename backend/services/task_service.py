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
    values = [
        title,
        description,
        assigned_to,
        assigned_by,
        branch_id,
        franchise_id,
        due_date,
        priority,
        status,
        source_recommendation_id,
        checklist_run_id,
        checklist_category,
        created_at,
    ]
    cursor = conn.execute(
        """
        INSERT INTO tasks (
            title, description, assigned_to, assigned_by, branch_id, franchise_id,
            due_date, priority, status, source_recommendation_id, checklist_run_id,
            checklist_category, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))
        """,
        values,
    )
    if update_timestamp:
        conn.execute(
            "UPDATE tasks SET updated_at = CURRENT_TIMESTAMP WHERE task_id = ?",
            (cursor.lastrowid,),
        )
    return int(cursor.lastrowid)
