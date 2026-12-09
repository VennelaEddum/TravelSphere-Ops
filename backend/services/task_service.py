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
