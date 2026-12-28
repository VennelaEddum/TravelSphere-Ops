from database.db_connection import get_connection, demo_data_enabled

def seed_data():
    connection = get_connection()
    cursor = connection.cursor()

    branches = [
        ("Mumbai", "Mumbai"),
        ("Pune", "Pune"),
        ("Hyderabad", "Hyderabad"),
        ("Nagpur", "Nagpur"),
        ("Bengaluru", "Bengaluru")
    ]

    performance = [
        # Mumbai
        ("Mumbai", "2026-11-15", 380000, 400000, 175, 10),
        ("Mumbai", "2026-11-16", 410000, 400000, 190, 11),
        ("Mumbai", "2026-11-17", 430000, 400000, 200, 10),
        ("Mumbai", "2026-11-18", 450000, 400000, 210, 12),

        # Pune
        ("Pune", "2026-11-15", 320000, 400000, 150, 8),
        ("Pune", "2026-11-16", 340000, 400000, 160, 9),
        ("Pune", "2026-11-17", 360000, 400000, 170, 8),
        ("Pune", "2026-11-18", 380000, 400000, 175, 9),

        # Hyderabad
        ("Hyderabad", "2026-11-15", 350000, 400000, 160, 12),
        ("Hyderabad", "2026-11-16", 380000, 400000, 175, 13),
        ("Hyderabad", "2026-11-17", 400000, 400000, 185, 14),
        ("Hyderabad", "2026-11-18", 420000, 400000, 190, 15),

        # Nagpur
        ("Nagpur", "2026-11-15", 220000, 350000, 95, 16),
        ("Nagpur", "2026-11-16", 230000, 350000, 100, 17),
        ("Nagpur", "2026-11-17", 240000, 350000, 105, 18),
        ("Nagpur", "2026-11-18", 250000, 350000, 110, 18),

        # Bengaluru
        ("Bengaluru", "2026-11-15", 420000, 420000, 140, 6),
        ("Bengaluru", "2026-11-16", 450000, 420000, 150, 7),
        ("Bengaluru", "2026-11-17", 480000, 420000, 155, 6),
        ("Bengaluru", "2026-11-18", 500000, 420000, 160, 7),
    ]
    # Insert branches if they do not already exist
    for branch_name, city in branches:
        cursor.execute(
            "INSERT OR IGNORE INTO branches (branch_name, city) VALUES (?, ?)",
            (branch_name, city)
        )

    # Insert performance records if they do not already exist.
    # These are synthetic demo metrics: only seeded when SEED_DEMO_DATA is
    # explicitly enabled outside production. Branch rows above are org
    # reference data (FK parents) and are always upserted idempotently.
    if demo_data_enabled():
        for record in performance:
            branch_name, record_date, revenue, target, bookings, cancellations = record

            cursor.execute(
                "SELECT branch_id FROM branches WHERE branch_name = ?",
                (branch_name,)
            )
            branch = cursor.fetchone()

            if branch:
                cursor.execute(
                    """
                    SELECT record_id FROM performance_records
                    WHERE branch_id = ? AND record_date = ?
                    """,
                    (branch["branch_id"], record_date)
                )

                existing_record = cursor.fetchone()

                if not existing_record:
                    cursor.execute(
                        """
                        INSERT INTO performance_records
                        (branch_id, record_date, revenue, target, bookings, cancellations)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            branch["branch_id"],
                            record_date,
                            revenue,
                            target,
                            bookings,
                            cancellations
                        )
                    )

        _seed_december_demo(connection)

    connection.commit()
    connection.close()

    print("Sample branch data inserted successfully!")


# ---------------------------------------------------------------------------
# December 2026 synthetic demo period (2026-12-01 .. 2026-12-19)
#
# All rows are deterministic and idempotent: performance records are skipped
# when (branch_id, record_date) already exists, and expense rows are skipped
# when an identical (branch_id, expense_date, category, description) row
# exists. Expense rows carry provenance labels in `description`/`payment_method`
# because the schema has no dedicated provenance column.
#
# Bengaluru intentionally receives NO December expense rows so the
# UNVERIFIABLE evidence guardrail can be demonstrated.
# ---------------------------------------------------------------------------

_DECEMBER_DAYS = range(1, 20)  # 2026-12-01 .. 2026-12-19

# (base, span, step, offset): value = base + (day * step + offset) % span
_DECEMBER_PERFORMANCE_SPECS = {
    "Mumbai":    {"target": 400000, "revenue": (415000, 46000, 7919, 3),  "bookings": (180, 36, 7, 1),  "cancellations": (8, 6, 5, 2)},
    "Pune":      {"target": 400000, "revenue": (345000, 50000, 10429, 11), "bookings": (150, 28, 5, 3),  "cancellations": (11, 7, 4, 5)},
    "Hyderabad": {"target": 400000, "revenue": (390000, 42000, 12917, 7),  "bookings": (160, 30, 6, 2),  "cancellations": (20, 7, 3, 1)},
    "Nagpur":    {"target": 350000, "revenue": (195000, 60000, 9973, 13), "bookings": (90, 25, 4, 4),   "cancellations": (14, 7, 4, 2)},
    "Bengaluru": {"target": 420000, "revenue": (435000, 75000, 14321, 5), "bookings": (135, 30, 5, 1),  "cancellations": (5, 4, 3, 3)},
}

# Core expense days per branch; Nagpur runs hotter on purpose so its recorded
# expenses exceed recorded revenue and trigger EXPENSES_EXCEED_REVENUE.
_DECEMBER_EXPENSE_SPECS = {
    "Mumbai":    {"days": [1, 4, 7, 10, 13, 16, 19], "hotel": 165000, "salaries": 105000,
                  "extra_days": {1, 4, 7}, "airline": 55000, "marketing": 30000, "it": 22000},
    "Pune":      {"days": [1, 4, 7, 10, 13, 16, 19], "hotel": 150000, "salaries": 95000,
                  "extra_days": {1, 4, 7}, "airline": 50000, "marketing": 28000, "it": 20000},
    "Hyderabad": {"days": [1, 4, 7, 10, 13, 16, 19], "hotel": 175000, "salaries": 110000,
                  "extra_days": {1, 4, 7}, "airline": 58000, "marketing": 32000, "it": 24000},
    "Nagpur":    {"days": [1, 3, 5, 7, 9, 11, 13, 15, 17, 19], "hotel": 240000, "salaries": 160000,
                  "extra_days": {1, 7, 13, 19}, "airline": 85000, "marketing": 45000, "it": 30000},
    # Bengaluru: intentionally absent -> expense evidence stays UNVERIFIABLE.
}


def _v(spec, day):
    base, span, step, offset = spec
    return base + (day * step + offset) % span


def _seed_december_demo(connection):
    cursor = connection.cursor()

    branch_ids = {}
    for branch_name in _DECEMBER_PERFORMANCE_SPECS:
        row = cursor.execute(
            "SELECT branch_id FROM branches WHERE branch_name = ?",
            (branch_name,),
        ).fetchone()
        if row:
            branch_ids[branch_name] = row["branch_id"]

    for day in _DECEMBER_DAYS:
        record_date = f"2026-12-{day:02d}"
        for branch_name, spec in _DECEMBER_PERFORMANCE_SPECS.items():
            branch_id = branch_ids.get(branch_name)
            if branch_id is None:
                continue
            cursor.execute(
                """
                INSERT INTO performance_records
                (branch_id, record_date, revenue, target, bookings, cancellations)
                SELECT ?, ?, ?, ?, ?, ?
                WHERE NOT EXISTS (
                    SELECT 1 FROM performance_records
                    WHERE branch_id = ? AND record_date = ?
                )
                """,
                (
                    branch_id, record_date,
                    _v(spec["revenue"], day), spec["target"],
                    _v(spec["bookings"], day), _v(spec["cancellations"], day),
                    branch_id, record_date,
                ),
            )

    for branch_name, spec in _DECEMBER_EXPENSE_SPECS.items():
        branch_id = branch_ids.get(branch_name)
        if branch_id is None:
            continue
        for idx, day in enumerate(spec["days"]):
            expense_date = f"2026-12-{day:02d}"
            entries = [
                ("Hotel & Resort Settlements",
                 spec["hotel"] + (day * 7000 + idx * 1301) % 15000),
                ("Staff Salaries & Field Guides",
                 spec["salaries"] + (day * 6000 + idx * 1703) % 12000),
            ]
            if day in spec["extra_days"]:
                entries += [
                    ("Airline & Transport Partners", spec["airline"]),
                    ("Marketing & Digital Ads", spec["marketing"]),
                    ("IT Infrastructure & SaaS", spec["it"]),
                ]
            for category, amount in entries:
                description = f"[DEMO] {category} settlement"
                cursor.execute(
                    """
                    INSERT INTO finance_expenses
                    (branch_id, expense_date, category, description, amount,
                     payment_method)
                    SELECT ?, ?, ?, ?, ?, 'DEMO'
                    WHERE NOT EXISTS (
                        SELECT 1 FROM finance_expenses
                        WHERE branch_id = ? AND expense_date = ?
                          AND category = ? AND description = ?
                    )
                    """,
                    (branch_id, expense_date, category, description, amount,
                     branch_id, expense_date, category, description),
                )


if __name__ == "__main__":
    seed_data()
