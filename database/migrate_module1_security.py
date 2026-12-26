"""
Module 1 - Platform Foundation security migration (idempotent).

Adds:
  * activity_logs   - audit trail for logins, approvals, permission denials and admin changes
  * revoked_tokens  - JWT ids invalidated by logout
and the indexes that support them.
"""
from database.db_connection import get_connection


def migrate_module1_security():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS activity_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            user_id INTEGER,
            user_email TEXT,
            role TEXT,
            action TEXT NOT NULL,
            resource_type TEXT,
            resource_id TEXT,
            outcome TEXT NOT NULL DEFAULT 'SUCCESS',
            details TEXT,
            ip_address TEXT
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_activity_created ON activity_logs(created_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_activity_user ON activity_logs(user_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_activity_action ON activity_logs(action)")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS revoked_tokens (
            jti TEXT PRIMARY KEY,
            user_id INTEGER,
            revoked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            expires_at TEXT
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_revoked_expires ON revoked_tokens(expires_at)")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_franchise ON users(franchise_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_branch ON users(branch_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_branches_franchise ON branches(franchise_id)")

    conn.commit()
    conn.close()
    print("Module 1 security tables (activity_logs, revoked_tokens) verified.")


if __name__ == "__main__":
    migrate_module1_security()
