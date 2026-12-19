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
    columns = [
        "title",
        "description",
        "assigned_to",
        "assigned_by",
        "branch_id",
        "franchise_id",
        "due_date",
        "priority",
        "status",
    ]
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
    ]
    placeholders = ["?"] * len(values)

    if source_recommendation_id is not None:
        columns.append("source_recommendation_id")
        values.append(source_recommendation_id)
        placeholders.append("?")
    if checklist_run_id is not None:
        columns.append("checklist_run_id")
        values.append(checklist_run_id)
        placeholders.append("?")
    if checklist_category is not None:
        columns.append("checklist_category")
        values.append(checklist_category)
        placeholders.append("?")

    if created_at is not None:
        columns.append("created_at")
        values.append(created_at)
        placeholders.append("?")

    if update_timestamp:
        columns.append("updated_at")
        placeholders.append("CURRENT_TIMESTAMP")

    sql = (
        f"INSERT INTO tasks ({', '.join(columns)}) "
        f"VALUES ({', '.join(placeholders)})"
    )
    cursor = conn.execute(sql, values)
    return int(cursor.lastrowid)
