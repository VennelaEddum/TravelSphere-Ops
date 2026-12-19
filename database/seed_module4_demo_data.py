import json
import os
import sys
from datetime import date, datetime, time, timedelta

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.db_connection import get_connection
from backend.services.checklist_service import launch_checklist


STAFF_SPECS = [
    {
        "name": "Rohan Deshmukh",
        "email": "rohan.deshmukh@travelsphere.demo",
        "phone": "9000000101",
        "title": "Visa & VFS Specialist",
        "city": "Pune",
        "department": "Visa & Immigration",
        "leave_balance": 14,
    },
    {
        "name": "Priya Nair",
        "email": "priya.nair@travelsphere.demo",
        "phone": "9000000102",
        "title": "Senior Tour Coordinator",
        "city": "Mumbai",
        "department": "Tours & Packages",
        "leave_balance": 16,
    },
    {
        "name": "Vikram Kulkarni",
        "email": "vikram.kulkarni@travelsphere.demo",
        "phone": "9000000103",
        "title": "Airline Ticketing Executive",
        "city": "Hyderabad",
        "department": "Airline Ticketing",
        "leave_balance": 12,
    },
    {
        "name": "Ananya Joshi",
        "email": "ananya.joshi@travelsphere.demo",
        "phone": "9000000104",
        "title": "Corporate Travel Desk",
        "city": "Pune",
        "department": "Corporate Travel",
        "leave_balance": 15,
    },
    {
        "name": "Siddharth Verma",
        "email": "siddharth.verma@travelsphere.demo",
        "phone": "9000000105",
        "title": "Holiday Packages Advisor",
        "city": "Nagpur",
        "department": "Holiday Packages",
        "leave_balance": 13,
    },
    {
        "name": "Meera Iyer",
        "email": "meera.iyer@travelsphere.demo",
        "phone": "9000000106",
        "title": "Customer Relations Executive",
        "city": "Bengaluru",
        "department": "Customer Relations",
        "leave_balance": 17,
    },
    {
        "name": "Aarav Kulkarni",
        "email": "aarav.kulkarni@travelsphere.demo",
        "phone": "9000000111",
        "title": "Senior Travel Consultant",
        "city": "Mumbai",
        "department": "Tours & Packages",
        "leave_balance": 15,
    },
    {
        "name": "Sneha Rao",
        "email": "sneha.rao@travelsphere.demo",
        "phone": "9000000112",
        "title": "Travel Consultant",
        "city": "Mumbai",
        "department": "Visa & Immigration",
        "leave_balance": 15,
    },
    {
        "name": "Kabir Shah",
        "email": "kabir.shah@travelsphere.demo",
        "phone": "9000000113",
        "title": "Tour Operations Executive",
        "city": "Mumbai",
        "department": "Tours & Packages",
        "leave_balance": 15,
    },
    {
        "name": "Isha Menon",
        "email": "isha.menon@travelsphere.demo",
        "phone": "9000000114",
        "title": "Travel Consultant",
        "city": "Mumbai",
        "department": "Customer Relations",
        "leave_balance": 15,
        "work_capabilities": {"claim_unassigned_pool": True, "handle_urgent_vip_escalations": True},
    },
    {
        "name": "Neel Patil",
        "email": "neel.patil@travelsphere.demo",
        "phone": "9000000115",
        "title": "Holiday Packages Advisor",
        "city": "Mumbai",
        "department": "Holiday Packages",
        "leave_balance": 15,
        "work_capabilities": {"claim_unassigned_pool": True, "handle_urgent_vip_escalations": True},
    },
]


def _find_branch(branches, city):
    branch = branches.get(city.strip().lower())
    if not branch or not int(branch["is_active"] or 0):
        raise RuntimeError(f"An active {city} branch is required for the Module 4 demo seed.")
    return branch


def _get_or_create_staff(conn, branches, demo_staff_hash):
    user_ids = {}
    created = 0
    for spec in STAFF_SPECS:
        branch = _find_branch(branches, spec["city"])
        existing = conn.execute(
            "SELECT id, role, branch_id, franchise_id FROM users WHERE lower(email) = lower(?)",
            (spec["email"],),
        ).fetchone()
        if existing:
            if (
                str(existing["role"]).strip().lower() != "staff"
                or int(existing["branch_id"] or 0) != int(branch["branch_id"])
                or int(existing["franchise_id"] or 0) != int(branch["franchise_id"] or 0)
            ):
                raise RuntimeError(
                    f"Existing account {spec['email']} does not match the intended active Staff scope."
                )
            user_id = existing["id"]
        else:
            conn.execute(
                """
                INSERT INTO users
                    (email, password_hash, full_name, phone, role, title, branch_id,
                     branch_name, franchise_id, city, is_active)
                VALUES (?, ?, ?, ?, 'Staff', ?, ?, ?, ?, ?, 1)
                """,
                (
                    spec["email"],
                    demo_staff_hash,
                    spec["name"],
                    spec["phone"],
                    spec["title"],
                    branch["branch_id"],
                    branch["branch_name"],
                    branch["franchise_id"],
                    spec["city"],
                ),
            )
            user_id = conn.execute(
                "SELECT id FROM users WHERE lower(email) = lower(?)",
                (spec["email"],),
            ).fetchone()["id"]
            created += 1

        conn.execute(
            """
            INSERT OR IGNORE INTO staff_profiles
                (user_id, employee_code, franchise_id, department, shift_timing, leave_balance, productivity_score)
            VALUES (?, ?, ?, ?, '09:30 AM - 06:30 PM', ?, 85)
            """,
            (
                user_id,
                f"EMP-{int(user_id):03d}",
                branch["franchise_id"],
                spec["department"],
                spec["leave_balance"],
            ),
        )
        conn.execute(
            "UPDATE staff_profiles SET work_capabilities = ? WHERE user_id = ?",
            (
                json.dumps(
                    spec.get(
                        "work_capabilities",
                        {
                            "claim_unassigned_pool": True,
                            "handle_urgent_vip_escalations": False,
                            "execute_branch_audit_checklists": False,
                        },
                    ),
                    separators=(",", ":"),
                    sort_keys=True,
                ),
                user_id,
            ),
        )
        user_ids[spec["email"]] = user_id

    return user_ids, created


def _manager_for_branch(conn, branch):
    manager = conn.execute(
        """
        SELECT id FROM users
        WHERE branch_id = ?
          AND lower(replace(coalesce(role, ''), '_', ' ')) = 'branch manager'
          AND (is_active IS NULL OR is_active = 1)
        ORDER BY id LIMIT 1
        """,
        (branch["branch_id"],),
    ).fetchone()
    if manager:
        return manager["id"]

    owner = conn.execute(
        """
        SELECT id FROM users
        WHERE franchise_id = ?
          AND lower(replace(coalesce(role, ''), '_', ' ')) = 'franchise owner'
          AND (is_active IS NULL OR is_active = 1)
        ORDER BY id LIMIT 1
        """,
        (branch["franchise_id"],),
    ).fetchone()
    if owner:
        return owner["id"]

    admin = conn.execute(
        """
        SELECT id FROM users
        WHERE lower(replace(coalesce(role, ''), '_', ' ')) = 'super admin'
        ORDER BY id LIMIT 1
        """
    ).fetchone()
    if not admin:
        raise RuntimeError("A Super Admin account is required to attribute demo tasks.")
    return admin["id"]


def _task_rows(today, branches, user_ids):
    fixed_rows = [
        {
            "city": "Mumbai",
            "title": "Verify Schengen visa documents for Sharma family",
            "description": "Review passport validity, travel insurance, bank statements, and VFS appointment checklist.",
            "assignee": "staff@travelsphere.demo",
            "created_offset": -2,
            "due_offset": 1,
            "priority": "Urgent",
            "status": "Blocked",
            "blocked_reason": "Waiting on client's updated passport scan from Pune",
        },
        {
            "city": "Mumbai",
            "title": "Confirm Goa resort allotment with Taj Holiday Village",
            "description": "Reconfirm rooming list, meal plan, and airport transfers for the December family group.",
            "assignee": "priya.nair@travelsphere.demo",
            "created_offset": -3,
            "due_offset": 1,
            "priority": "High",
            "status": "In Progress",
        },
        {
            "city": "Pune",
            "title": "Reconcile IndiGo group booking PNR invoices",
            "description": "Match airline invoices against passenger manifests and the approved group fare.",
            "assignee": "rohan.deshmukh@travelsphere.demo",
            "created_offset": -9,
            "due_offset": -3,
            "priority": "Medium",
            "status": "Completed",
        },
        {
            "city": "Hyderabad",
            "title": "Follow up Dubai tour package balance payment",
            "description": "Confirm the balance transfer and release the final hotel and desert safari vouchers.",
            "assignee": "vikram.kulkarni@travelsphere.demo",
            "created_offset": -1,
            "due_offset": 2,
            "priority": "High",
            "status": "Pending",
        },
        {
            "city": "Nagpur",
            "title": "Arrange Leh-Ladakh Inner Line Permits and Tempo Traveller",
            "description": "Collect passenger details for permits and confirm the local transport dispatch.",
            "assignee": "siddharth.verma@travelsphere.demo",
            "created_offset": -4,
            "due_offset": 3,
            "priority": "Urgent",
            "status": "In Progress",
        },
        {
            "city": "Bengaluru",
            "title": "Process Kerala backwaters houseboat voucher",
            "description": "Prepare the Alleppey houseboat voucher and reconfirm meal and boarding details.",
            "assignee": "meera.iyer@travelsphere.demo",
            "created_offset": -5,
            "due_offset": 1,
            "priority": "High",
            "status": "Blocked",
            "blocked_reason": "Pending hotel rate confirmation from Goa vendor",
        },
        {
            "city": "Pune",
            "title": "Finalize Manali honeymoon itinerary and cab dispatch",
            "description": "Finalize the couple's itinerary, snow-point inclusions, and private cab pickup.",
            "assignee": "ananya.joshi@travelsphere.demo",
            "created_offset": -15,
            "due_offset": 4,
            "priority": "Medium",
            "status": "Completed",
        },
        {
            "city": "Mumbai",
            "title": "Coordinate urgent VFS embassy submission queue",
            "description": "Coordinate document handoff and submission timing for the priority visa file.",
            "assignee": "priya.nair@travelsphere.demo",
            "created_offset": -1,
            "due_offset": 1,
            "priority": "Urgent",
            "status": "In Progress",
            "reassignment_reason": "Assigned to urgent VFS embassy submission queue today; need teammate coverage",
        },
        {
            "city": "Hyderabad",
            "title": "Rebook Chennai connection after schedule change",
            "description": "Find an approved alternate connection and notify the corporate traveller.",
            "assignee": "vikram.kulkarni@travelsphere.demo",
            "created_offset": -2,
            "due_offset": 2,
            "priority": "High",
            "status": "In Progress",
            "reassignment_reason": "Managing overlapping group departures; need teammate coverage for the rebooking",
        },
    ]

    for item in fixed_rows:
        branch = _find_branch(branches, item["city"])
        created_date = today + timedelta(days=item["created_offset"])
        due_date = today + timedelta(days=item["due_offset"])
        completed_at = None
        if item["status"] == "Completed":
            completed_date = min(today, created_date + timedelta(days=1))
            completed_at = datetime.combine(completed_date, time(16, 20)).isoformat(sep=" ")
        yield {
            "title": item["title"],
            "description": item["description"],
            "assigned_to": user_ids[item["assignee"]],
            "branch": branch,
            "due_date": due_date.isoformat(),
            "priority": item["priority"],
            "status": item["status"],
            "created_at": datetime.combine(
                created_date, time(10, 15)
            ).isoformat(sep=" "),
            "completed_at": completed_at,
            "blocked_reason": item.get("blocked_reason"),
            "reassignment_requested": int("reassignment_reason" in item),
            "reassignment_reason": item.get("reassignment_reason"),
        }

    mumbai_workloads = {
        "aarav.kulkarni@travelsphere.demo": [
            ("Urgent Schengen visa application review", -2, "Pending", "Urgent", None),
            ("Resolve London family visa document discrepancy", -2, "Blocked", "High", "Awaiting the updated passport scan from the traveller before the VFS appointment."),
            ("Reissue Singapore group e-tickets after name correction", -1, "In Progress", "High", None),
            ("Confirm Dubai hotel allotment and airport transfer", 0, "Blocked", "Urgent", "Hotel has not confirmed connecting rooms for the family booking."),
            ("Reconcile Thailand package supplier invoice", 1, "In Progress", "Medium", None),
            ("Prepare Switzerland winter itinerary options", 4, "Pending", "Medium", None),
        ],
        "sneha.rao@travelsphere.demo": [
            ("Submit Japan visa file before VFS cutoff", -2, "Pending", "Urgent", None),
            ("Correct passenger details on Dubai booking", -1, "Blocked", "High", "Airline ticketing portal is holding the correction pending supervisor approval."),
            ("Confirm Goa group departure rooming list", 0, "In Progress", "High", None),
            ("Prepare Bali honeymoon package vouchers", 3, "Pending", "Medium", None),
            ("Follow up on Singapore travel insurance certificates", 5, "Pending", "Low", None),
        ],
        "kabir.shah@travelsphere.demo": [
            ("Confirm Kerala tour operator vehicle roster", 2, "In Progress", "Medium", None),
            ("Send Jaipur weekend itinerary to client", 4, "Pending", "Medium", None),
            ("Verify Andaman ferry timings for group tour", 5, "Pending", "Low", None),
        ],
        "isha.menon@travelsphere.demo": [
            ("Handle urgent Maldives resort availability check", 3, "Pending", "Urgent", None),
        ],
        "neel.patil@travelsphere.demo": [],
    }
    for email, tasks in mumbai_workloads.items():
        for index, (title, due_offset, status, priority, blocked_reason) in enumerate(tasks):
            created_date = today - timedelta(days=max(1, -due_offset + 1))
            yield {
                "title": title,
                "description": "Coordinate the traveller, supplier, and booking documents; record the operational outcome.",
                "assigned_to": user_ids[email],
                "branch": _find_branch(branches, "Mumbai"),
                "due_date": (today + timedelta(days=due_offset)).isoformat(),
                "priority": priority,
                "status": status,
                "created_at": datetime.combine(
                    created_date, time(9, 15 + index)
                ).isoformat(sep=" "),
                "completed_at": None,
                "blocked_reason": blocked_reason,
                "reassignment_requested": 0,
                "reassignment_reason": None,
            }

    pune_tasks = [
        ("rohan.deshmukh@travelsphere.demo", "Review Pune corporate traveller visa checklist", -1, "In Progress", "High"),
        ("rohan.deshmukh@travelsphere.demo", "Confirm Pune group fare ticketing deadline", 1, "Pending", "Medium"),
        ("ananya.joshi@travelsphere.demo", "Update Pune weekend package supplier rates", 2, "In Progress", "Medium"),
        ("ananya.joshi@travelsphere.demo", "Prepare Pune family tour proposal options", 4, "Pending", "Low"),
    ]
    for index, (email, title, due_offset, status, priority) in enumerate(pune_tasks):
        created_date = today - timedelta(days=2)
        yield {
            "title": title,
            "description": "Check current supplier availability and share a complete, dated travel option with the customer.",
            "assigned_to": user_ids[email],
            "branch": _find_branch(branches, "Pune"),
            "due_date": (today + timedelta(days=due_offset)).isoformat(),
            "priority": priority,
            "status": status,
            "created_at": datetime.combine(created_date, time(10, 0 + index)).isoformat(sep=" "),
            "completed_at": None,
            "blocked_reason": None,
            "reassignment_requested": 0,
            "reassignment_reason": None,
        }

    pool_tasks = [
        ("Prepare {city} weekend getaway quotations for family enquiry", "Compile options with hotel, transport, and sightseeing inclusions."),
        ("Confirm {city} airport transfer vendor availability", "Check vehicle availability, pickup windows, and supplier rates."),
        ("Update {city} seasonal package inclusions and net rates", "Refresh package inclusions and supplier net rates for the sales desk."),
    ]
    for branch in branches.values():
        if not int(branch["is_active"] or 0):
            continue
        city = branch["city"] or branch["branch_name"]
        for index, (title_template, description) in enumerate(pool_tasks):
            yield {
                "title": title_template.format(city=city),
                "description": description,
                "assigned_to": None,
                "branch": branch,
                "due_date": (today + timedelta(days=2 + index * 3)).isoformat(),
                "priority": ("Medium", "High", "Low")[index],
                "status": "Pending",
                "created_at": datetime.combine(
                    today - timedelta(days=index), time(11, 0 + index)
                ).isoformat(sep=" "),
                "completed_at": None,
                "blocked_reason": None,
                "reassignment_requested": 0,
                "reassignment_reason": None,
            }


def _seed_tasks(conn, today, branches, user_ids):
    inserted = 0
    for item in _task_rows(today, branches, user_ids):
        existing = conn.execute(
            "SELECT task_id FROM tasks WHERE lower(title) = lower(?) LIMIT 1",
            (item["title"],),
        ).fetchone()
        branch = item["branch"]
        if existing:
            conn.execute(
                """
                UPDATE tasks
                SET description = ?, assigned_to = ?, assigned_by = ?, branch_id = ?,
                    franchise_id = ?, due_date = ?, priority = ?, status = ?,
                    created_at = ?, updated_at = CURRENT_TIMESTAMP, completed_at = ?,
                    reassignment_requested = ?, reassignment_reason = ?, blocked_reason = ?
                WHERE task_id = ?
                """,
                (
                    item["description"],
                    item["assigned_to"],
                    _manager_for_branch(conn, branch),
                    branch["branch_id"],
                    branch["franchise_id"],
                    item["due_date"],
                    item["priority"],
                    item["status"],
                    item["created_at"],
                    item["completed_at"],
                    item["reassignment_requested"],
                    item["reassignment_reason"],
                    item["blocked_reason"],
                    existing["task_id"],
                ),
            )
            continue

        conn.execute(
            """
            INSERT INTO tasks
                (title, description, assigned_to, assigned_by, branch_id, franchise_id,
                 due_date, priority, status, created_at, updated_at, completed_at,
                 reassignment_requested, reassignment_reason, blocked_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?, ?, ?)
            """,
            (
                item["title"],
                item["description"],
                item["assigned_to"],
                _manager_for_branch(conn, branch),
                branch["branch_id"],
                branch["franchise_id"],
                item["due_date"],
                item["priority"],
                item["status"],
                item["created_at"],
                item["completed_at"],
                item["reassignment_requested"],
                item["reassignment_reason"],
                item["blocked_reason"],
            ),
        )
        inserted += 1
    return inserted


def _seed_attendance(conn, today):
    workdays = []
    candidate = today
    while len(workdays) < 14:
        workdays.append(candidate)
        candidate -= timedelta(days=1)
    workdays.reverse()

    workers = conn.execute(
        """
        SELECT u.id, u.branch_id, u.franchise_id, p.shift_timing
        FROM users u
        LEFT JOIN staff_profiles p ON p.user_id = u.id
        WHERE u.is_active = 1
          AND u.branch_id IS NOT NULL
          AND lower(replace(coalesce(u.role, ''), '_', ' ')) IN ('staff', 'branch manager')
        ORDER BY u.branch_id, u.id
        """
    ).fetchall()
    inserted = 0
    for worker in workers:
        for day_index, workday in enumerate(workdays):
            work_date = workday.isoformat()
            status = ("Present", "Late", "Half Day", "Absent", "On Leave")[day_index % 5]
            approved_leave = conn.execute(
                """
                SELECT 1 FROM leave_requests
                WHERE user_id = ? AND status = 'Approved'
                  AND start_date <= ? AND end_date >= ?
                LIMIT 1
                """,
                (worker["id"], work_date, work_date),
            ).fetchone()
            if approved_leave:
                status = "On Leave"
            punch_in = None
            punch_out = None
            if status == "Present":
                punch_in = time(9, 25).strftime("%H:%M:%S")
                punch_out = time(17, 45).strftime("%H:%M:%S")
            elif status == "Late":
                punch_in = time(10, 5).strftime("%H:%M:%S")
                punch_out = time(18, 5).strftime("%H:%M:%S")
            elif status == "Half Day":
                punch_in = time(9, 30).strftime("%H:%M:%S")
                punch_out = time(12, 45).strftime("%H:%M:%S")
            punch_in_sql = punch_in or "09:30:00"
            existing = conn.execute(
                "SELECT attendance_id FROM attendance_logs WHERE user_id = ? AND work_date = ?",
                (worker["id"], work_date),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE attendance_logs
                    SET franchise_id = ?, branch_id = ?, shift_timing = ?,
                        punch_in = ?, punch_out = ?, status = ?
                    WHERE attendance_id = ?
                    """,
                    (
                        worker["franchise_id"],
                        worker["branch_id"],
                        worker["shift_timing"] or "09:30 AM - 06:30 PM",
                        punch_in,
                        punch_out,
                        status,
                        existing["attendance_id"],
                    ),
                )
                inserted += 1
                continue
            conn.execute(
                """
                INSERT INTO attendance_logs
                    (user_id, franchise_id, branch_id, work_date, shift_timing,
                     punch_in, punch_out, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    worker["id"],
                    worker["franchise_id"],
                    worker["branch_id"],
                    work_date,
                    worker["shift_timing"] or "09:30 AM - 06:30 PM",
                    punch_in,
                    punch_out,
                    status,
                    f"{work_date} {punch_in_sql}",
                ),
            )
            inserted += 1
    return inserted


def _seed_finance_targets(conn, today, branch_rows):
    inserted_performance = 0
    for offset in range(29, -1, -1):
        work_date = (today - timedelta(days=offset)).isoformat()
        for branch in branch_rows:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO performance_records
                    (branch_id, record_date, revenue, target, bookings, cancellations)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (
                    branch["branch_id"],
                    work_date,
                    85000 + (int(branch["branch_id"]) * 2500) + ((29 - offset) * 375),
                    100000 + (int(branch["branch_id"]) * 1000),
                    8 + ((int(branch["branch_id"]) + offset) % 9),
                ),
            )
            inserted_performance += cursor.rowcount

    daily_target_exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'daily_targets'"
    ).fetchone()
    if not daily_target_exists:
        return inserted_performance, 0

    columns = conn.execute("PRAGMA table_info(daily_targets)").fetchall()
    column_names = {row["name"] for row in columns}
    date_column = next(
        (name for name in ("target_date", "record_date", "work_date", "date") if name in column_names),
        None,
    )
    if "branch_id" not in column_names or date_column is None:
        return inserted_performance, 0

    aliases = {
        "target": 100000,
        "target_amount": 100000,
        "target_revenue": 100000,
        "revenue_target": 100000,
        "daily_target": 100000,
        "target_bookings": 12,
        "bookings_target": 12,
        "booking_target": 12,
    }
    values_by_column = {"branch_id": None, date_column: None}
    for column in columns:
        name = column["name"]
        if name in aliases:
            values_by_column[name] = aliases[name]
        elif name == "created_at":
            values_by_column[name] = datetime.now().isoformat()
    insertable_columns = list(values_by_column)
    if any(
        column["notnull"]
        and column["dflt_value"] is None
        and column["name"] not in insertable_columns
        and not column["pk"]
        for column in columns
    ):
        return inserted_performance, 0

    quoted_columns = ", ".join(f'"{column}"' for column in insertable_columns)
    placeholders = ", ".join("?" for _ in insertable_columns)
    inserted_daily = 0
    for offset in range(29, -1, -1):
        work_date = (today - timedelta(days=offset)).isoformat()
        for branch in branch_rows:
            exists = conn.execute(
                f'SELECT 1 FROM daily_targets WHERE branch_id = ? AND "{date_column}" = ? LIMIT 1',
                (branch["branch_id"], work_date),
            ).fetchone()
            if exists:
                continue
            values = []
            for column in insertable_columns:
                if column == "branch_id":
                    values.append(branch["branch_id"])
                elif column == date_column:
                    values.append(work_date)
                elif column == "created_at":
                    values.append(datetime.now().isoformat())
                else:
                    values.append(values_by_column[column])
            cursor = conn.execute(
                f"INSERT OR IGNORE INTO daily_targets ({quoted_columns}) VALUES ({placeholders})",
                values,
            )
            inserted_daily += cursor.rowcount
    return inserted_performance, inserted_daily


def _seed_leaves(conn, today, branches, user_ids):
    specifications = [
        {
            "email": "priya.nair@travelsphere.demo",
            "start_offset": 8,
            "end_offset": 9,
            "leave_type": "Casual Leave",
            "reason": "Family wedding in Nashik",
            "status": "Pending",
        },
        {
            "email": "rohan.deshmukh@travelsphere.demo",
            "start_offset": -4,
            "end_offset": -3,
            "leave_type": "Sick Leave",
            "reason": "Viral fever - doctor advised 2 days rest",
            "status": "Approved",
            "review_note": "Approved. Please share the handover notes with the Pune team.",
        },
        {
            "email": "priya.nair@travelsphere.demo",
            "start_offset": -1,
            "end_offset": 1,
            "leave_type": "Casual Leave",
            "reason": "Approved family commitment; handover completed with the Mumbai team.",
            "status": "Approved",
            "review_note": "Approved with Mumbai branch coverage confirmed.",
        },
        {
            "email": "meera.iyer@travelsphere.demo",
            "start_offset": 4,
            "end_offset": 6,
            "leave_type": "Personal Leave",
            "reason": "Personal travel to Bengaluru",
            "status": "Rejected",
            "review_note": "Unable to approve during the scheduled group departure; please propose alternate dates.",
        },
        {
            "email": "vikram.kulkarni@travelsphere.demo",
            "start_offset": 12,
            "end_offset": 12,
            "leave_type": "Casual Leave",
            "reason": "Family function in Hyderabad",
            "status": "Pending",
        },
        {
            "email": "aarav.kulkarni@travelsphere.demo",
            "start_offset": 3,
            "end_offset": 4,
            "leave_type": "Casual Leave",
            "reason": "Planned family commitment; handover details are ready.",
            "status": "Pending",
        },
        {
            "email": "sneha.rao@travelsphere.demo",
            "start_offset": 3,
            "end_offset": 4,
            "leave_type": "Casual Leave",
            "reason": "Personal appointment; requesting two days away.",
            "status": "Pending",
        },
        {
            "email": "kabir.shah@travelsphere.demo",
            "start_offset": 3,
            "end_offset": 4,
            "leave_type": "Earned Leave",
            "reason": "Planned personal leave; can complete urgent handovers first.",
            "status": "Pending",
        },
        {
            "email": "isha.menon@travelsphere.demo",
            "start_offset": 3,
            "end_offset": 4,
            "leave_type": "Casual Leave",
            "reason": "Requesting two days for a family commitment.",
            "status": "Pending",
        },
        {
            "email": "neel.patil@travelsphere.demo",
            "start_offset": 3,
            "end_offset": 4,
            "leave_type": "Casual Leave",
            "reason": "Requesting planned leave for a family event.",
            "status": "Pending",
        },
    ]
    inserted = 0
    reviewed_at = datetime.now().isoformat(timespec="seconds")
    for spec in specifications:
        user_id = user_ids[spec["email"]]
        start_date = (today + timedelta(days=spec["start_offset"])).isoformat()
        end_date = (today + timedelta(days=spec["end_offset"])).isoformat()
        existing = conn.execute(
            """
            SELECT leave_id FROM leave_requests
            WHERE user_id = ? AND reason = ?
            ORDER BY leave_id LIMIT 1
            """,
            (user_id, spec["reason"]),
        ).fetchone()

        user_row = conn.execute(
            "SELECT branch_id, franchise_id FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        branch = next(
            branch for branch in branches.values()
            if int(branch["branch_id"]) == int(user_row["branch_id"])
        )
        reviewed = spec["status"] != "Pending"
        values = (
            user_row["franchise_id"],
            user_row["branch_id"],
            spec["leave_type"],
            start_date,
            end_date,
            (today + timedelta(days=spec["end_offset"])
             - (today + timedelta(days=spec["start_offset"]))).days + 1,
            spec["status"],
            _manager_for_branch(conn, branch) if reviewed else None,
            spec.get("review_note"),
            reviewed_at if reviewed else None,
        )
        if existing:
            conn.execute(
                """
                UPDATE leave_requests
                SET franchise_id = ?, branch_id = ?, leave_type = ?, start_date = ?,
                    end_date = ?, days_count = ?, status = ?, reviewed_by = ?,
                    review_note = ?, reviewed_at = ?
                WHERE leave_id = ?
                """,
                (*values, existing["leave_id"]),
            )
            continue

        conn.execute(
            """
            INSERT INTO leave_requests
                (user_id, franchise_id, branch_id, leave_type, start_date, end_date,
                 days_count, reason, status, reviewed_by, review_note, reviewed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                user_row["franchise_id"],
                user_row["branch_id"],
                spec["leave_type"],
                start_date,
                end_date,
                (today + timedelta(days=spec["end_offset"])
                 - (today + timedelta(days=spec["start_offset"]))).days + 1,
                spec["reason"],
                spec["status"],
                _manager_for_branch(conn, branch) if reviewed else None,
                spec.get("review_note"),
                reviewed_at if reviewed else None,
            ),
        )
        inserted += 1
    return inserted


def _seed_checklist_runs(conn, branches, user_ids):
    branch = _find_branch(branches, "Mumbai")
    manager_id = _manager_for_branch(conn, branch)
    checklist_specs = (
        ("monthly_branch_audit", user_ids["aarav.kulkarni@travelsphere.demo"]),
        ("new_staff_onboarding", user_ids["isha.menon@travelsphere.demo"]),
    )
    launched = 0
    for template_key, assignee_id in checklist_specs:
        latest = conn.execute(
            """
            SELECT status FROM checklist_runs
            WHERE branch_id = ? AND template_key = ?
            ORDER BY created_at DESC, id DESC LIMIT 1
            """,
            (branch["branch_id"], template_key),
        ).fetchone()
        if latest and str(latest["status"] or "").strip().lower().replace("_", " ") == "in progress":
            continue
        launch_checklist(
            conn,
            template_key=template_key,
            branch_id=branch["branch_id"],
            franchise_id=branch["franchise_id"],
            created_by=manager_id,
            assignee_id=assignee_id,
        )
        launched += 1
    return launched


def run_seed():
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        required_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
        }
        missing_columns = {"blocked_reason", "reassignment_requested", "reassignment_reason"} - required_columns
        if missing_columns:
            raise RuntimeError(
                "Run database/migrate_module4_workforce.py first; missing task columns: "
                + ", ".join(sorted(missing_columns))
            )

        branch_rows = conn.execute(
            "SELECT branch_id, branch_name, city, franchise_id, is_active FROM branches"
        ).fetchall()
        branches = {
            str(row["branch_name"]).strip().lower(): row for row in branch_rows
        }
        branches.update({
            str(row["city"]).strip().lower(): row for row in branch_rows if row["city"]
        })

        demo_staff = conn.execute(
            "SELECT id, password_hash FROM users WHERE lower(email) = lower(?)",
            ("staff@travelsphere.demo",),
        ).fetchone()
        if not demo_staff:
            raise RuntimeError("The existing staff@travelsphere.demo account is required.")

        user_ids, new_staff = _get_or_create_staff(
            conn, branches, demo_staff["password_hash"]
        )
        user_ids["staff@travelsphere.demo"] = demo_staff["id"]
        today = date.today()
        task_count = _seed_tasks(conn, today, branches, user_ids)
        leave_count = _seed_leaves(conn, today, branches, user_ids)
        attendance_count = _seed_attendance(conn, today)
        checklist_run_count = _seed_checklist_runs(conn, branches, user_ids)
        performance_count, daily_target_count = _seed_finance_targets(conn, today, branch_rows)
        conn.commit()
        return {
            "new_staff": new_staff,
            "tasks_added": task_count,
            "attendance_added": attendance_count,
            "leaves_added": leave_count,
            "checklist_runs_added": checklist_run_count,
            "performance_records_added": performance_count,
            "daily_targets_added": daily_target_count,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    result = run_seed()
    print("Module 4 Indian demo data seeding completed.")
    for key, value in result.items():
        print(f"{key}: {value}")
