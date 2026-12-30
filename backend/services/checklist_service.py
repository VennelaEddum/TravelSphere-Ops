from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from backend.services.notification_service import NotificationService
from backend.services.task_service import insert_task_record


CHECKLIST_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "new_staff_onboarding": {
        "name": "New Staff Onboarding",
        "tasks": [
            "Review branch operations and staff escalation contacts",
            "Complete booking and customer data handling orientation",
            "Review travel documentation and itinerary workflows",
            "Complete partner and supplier coordination walkthrough",
            "Confirm shift schedule, attendance, and leave procedures",
        ],
    },
    "weekly_shift_handover": {
        "name": "Weekly Desk & Shift Handover",
        "tasks": [
            "Review unresolved bookings, payment follow-ups, and customer commitments",
            "Confirm pending supplier, transport, and accommodation bookings",
            "Handover customer arrivals, special requests, and active incidents",
            "Review open tasks, owners, due times, and escalations for the next shift",
            "Share desk coverage changes and urgent contacts with the incoming team",
        ],
    },
    "peak_season_readiness": {
        "name": "Peak Season Readiness",
        "tasks": [
            "Review peak-period staffing capacity and availability",
            "Confirm shift coverage and manager escalation schedule",
            "Check open booking and supplier coordination workload",
            "Record branch readiness risks and mitigation actions",
        ],
    },
}


def get_checklist_templates() -> List[Dict[str, Any]]:
    return [
        {
            "template_key": key,
            "template_name": template["name"],
            "task_count": len(template["tasks"]),
            "tasks": list(template["tasks"]),
        }
        for key, template in CHECKLIST_TEMPLATES.items()
    ]


def launch_checklist(
    conn,
    *,
    template_key: str,
    branch_id: int,
    franchise_id: int,
    created_by: int,
    assignee_id: Optional[int] = None,
    custom_tasks: Optional[List[str]] = None,
) -> Dict[str, Any]:
    template = CHECKLIST_TEMPLATES.get(template_key)
    if not template:
        raise HTTPException(status_code=422, detail="Unknown checklist template.")
    if assignee_id is not None:
        assignee = conn.execute(
            "SELECT id, role, branch_id, franchise_id, is_active FROM users WHERE id = ?",
            (assignee_id,),
        ).fetchone()
        if (
            not assignee
            or str(assignee["role"]).strip().lower() != "staff"
            or assignee["branch_id"] != branch_id
            or assignee["franchise_id"] != franchise_id
            or assignee["is_active"] == 0
        ):
            raise HTTPException(status_code=403, detail="Checklist assignee must be active staff in this branch.")

    active_run = conn.execute(
        """
        SELECT 1 FROM checklist_runs
        WHERE branch_id = ? AND template_key = ? AND status = 'In Progress'
        LIMIT 1
        """,
        (branch_id, template_key),
    ).fetchone()
    if active_run:
        raise HTTPException(
            status_code=409,
            detail="An active run of this checklist already exists for this branch.",
        )

    tasks = template["tasks"] if custom_tasks is None else custom_tasks
    cursor = conn.execute(
        """
        INSERT INTO checklist_runs
            (franchise_id, branch_id, template_key, template_name, created_by, status)
        VALUES (?, ?, ?, ?, ?, 'In Progress')
        """,
        (franchise_id, branch_id, template_key, template["name"], created_by),
    )
    run_id = int(cursor.lastrowid)
    due_date = (date.today() + timedelta(days=14)).isoformat()
    task_ids = []
    for index, title in enumerate(tasks, start=1):
        task_ids.append(
            insert_task_record(
                conn,
                title=title,
                description=f"{template['name']} checklist item {index}.",
                assigned_to=assignee_id,
                assigned_by=created_by,
                branch_id=branch_id,
                franchise_id=franchise_id,
                due_date=due_date,
                priority="Medium",
                checklist_run_id=run_id,
                checklist_category=template_key,
                update_timestamp=True,
            )
        )
    return {
        "run_id": run_id,
        "template_key": template_key,
        "template_name": template["name"],
        "task_ids": task_ids,
        "assignee_id": assignee_id,
        "branch_id": branch_id,
        "franchise_id": franchise_id,
    }


def notify_checklist_assignee(run: Dict[str, Any]) -> None:
    if run["assignee_id"] is None:
        return
    NotificationService.send_to_user(
        user_id=run["assignee_id"],
        title=f"Checklist assigned: {run['template_name']}",
        message=f"{len(run['task_ids'])} checklist tasks are ready in your branch task board.",
        category="Workforce",
        priority="Medium",
        action_route="/workforce",
        related_record_type="checklist_run",
        related_record_id=run["run_id"],
        idempotency_key=f"checklist_run_{run['run_id']}_assigned_{run['assignee_id']}",
    )
