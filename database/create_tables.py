from database.db_connection import get_connection

def create_tables():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS branches (
            branch_id INTEGER PRIMARY KEY AUTOINCREMENT,
            branch_name TEXT UNIQUE NOT NULL,
            city TEXT,
            is_active INTEGER DEFAULT 1
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS performance_records (
            record_id INTEGER PRIMARY KEY AUTOINCREMENT,
            branch_id INTEGER NOT NULL,
            record_date TEXT NOT NULL,
            revenue REAL DEFAULT 0,
            target REAL DEFAULT 0,
            bookings INTEGER DEFAULT 0,
            cancellations INTEGER DEFAULT 0,
            FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        )
    """)
    cursor.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS unique_branch_date
    ON performance_records (branch_id, record_date)
""")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS finance_expenses (
            expense_id INTEGER PRIMARY KEY AUTOINCREMENT,
            branch_id INTEGER NOT NULL,
            expense_date TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            amount REAL NOT NULL CHECK (amount >= 0),
            payment_method TEXT,
            created_by INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (branch_id) REFERENCES branches(branch_id),
            FOREIGN KEY (created_by) REFERENCES users(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS finance_recommendations (
            recommendation_id INTEGER PRIMARY KEY AUTOINCREMENT,
            branch_id INTEGER,
            recommendation_type TEXT NOT NULL,
            priority TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            suggested_action TEXT NOT NULL,
            estimated_impact REAL,
            status TEXT NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'COMPLETED')),
            generated_by TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            reviewed_by TEXT,
            reviewed_at TEXT,
            review_notes TEXT,
            FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS finance_activity_log (
            activity_id INTEGER PRIMARY KEY AUTOINCREMENT,
            recommendation_id INTEGER,
            branch_id INTEGER NOT NULL,
            user_id INTEGER,
            action TEXT NOT NULL,
            details TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (recommendation_id)
                REFERENCES finance_recommendations(recommendation_id),
            FOREIGN KEY (branch_id) REFERENCES branches(branch_id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_finance_expenses_branch_date
        ON finance_expenses (branch_id, expense_date)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_finance_expenses_category
        ON finance_expenses (category)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_finance_recommendations_branch_status
        ON finance_recommendations (branch_id, status)
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS report_schedules (
            schedule_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            email TEXT NOT NULL,
            frequency TEXT NOT NULL
                CHECK (frequency IN ('Daily', 'Weekly', 'Monthly')),
            format TEXT NOT NULL
                CHECK (format IN ('CSV', 'PDF')),
            report_scope TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_finance_activity_branch_created
        ON finance_activity_log (branch_id, created_at)
    """)

    connection.commit()
    connection.close()

    print("Database tables created successfully!")


if __name__ == "__main__":
    create_tables()
