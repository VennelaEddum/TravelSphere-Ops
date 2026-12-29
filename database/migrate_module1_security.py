import sqlite3
from database.db_connection import get_connection


def _get_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"PRAGMA table_info({table_name})")
    return {row[1] for row in cursor.fetchall()}


def migrate_module1_security():
    """Create and upgrade Module 1 security, audit, OTP, and invitation tables (idempotent)."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS activity_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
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
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_activity_action ON activity_logs(action)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_activity_created ON activity_logs(created_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_activity_user ON activity_logs(user_id)")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS revoked_tokens (
            jti TEXT PRIMARY KEY,
            user_id INTEGER,
            expires_at INTEGER NOT NULL,
            revoked_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_revoked_exp ON revoked_tokens(expires_at)")

    # Upgrade users table with email verification & invitation linkage
    user_cols = _get_columns(cursor, "users")
    if user_cols:
        if "email_verified" not in user_cols:
            # Existing active/seeded accounts remain verified; new unverified flows insert 0 explicitly.
            cursor.execute("ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1")
        if "email_verified_at" not in user_cols:
            cursor.execute("ALTER TABLE users ADD COLUMN email_verified_at TEXT")
        if "invitation_id" not in user_cols:
            cursor.execute("ALTER TABLE users ADD COLUMN invitation_id INTEGER")

    # Upgrade registration_requests table with email verification tracking
    reg_cols = _get_columns(cursor, "registration_requests")
    if reg_cols:
        newly_added_ev = False
        if "email_verified" not in reg_cols:
            cursor.execute("ALTER TABLE registration_requests ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0")
            newly_added_ev = True
        if "email_verified_at" not in reg_cols:
            cursor.execute("ALTER TABLE registration_requests ADD COLUMN email_verified_at TEXT")
        if "otp_required" not in reg_cols:
            cursor.execute("ALTER TABLE registration_requests ADD COLUMN otp_required INTEGER NOT NULL DEFAULT 0")
        if "invitation_id" not in reg_cols:
            cursor.execute("ALTER TABLE registration_requests ADD COLUMN invitation_id INTEGER")
        if newly_added_ev:
            cursor.execute("UPDATE registration_requests SET email_verified = 1 WHERE status = 'APPROVED'")

    # Admin-initiated email invitations
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_invitations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invitation_token TEXT UNIQUE NOT NULL,
            email TEXT NOT NULL,
            intended_role TEXT NOT NULL,
            franchise_id INTEGER REFERENCES franchises(franchise_id),
            branch_id INTEGER REFERENCES branches(branch_id),
            status TEXT NOT NULL DEFAULT 'PENDING',
            invited_by INTEGER REFERENCES users(id),
            invited_by_email TEXT,
            email_verified INTEGER NOT NULL DEFAULT 0,
            email_verified_at TEXT,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            accepted_at TEXT,
            cancelled_at TEXT,
            cancelled_by INTEGER,
            user_id INTEGER REFERENCES users(id),
            notes TEXT
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_invitations_email ON user_invitations(email)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_invitations_token ON user_invitations(invitation_token)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_invitations_status ON user_invitations(status)")

    # Salted-hash OTP records (plaintext OTPs are never stored)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS email_otps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            purpose TEXT NOT NULL,
            otp_hash TEXT NOT NULL,
            user_id INTEGER,
            registration_ref TEXT,
            invitation_id INTEGER,
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 5,
            locked_until TEXT,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT,
            invalidated_at TEXT
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_otps_email_purpose ON email_otps(email, purpose)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_otps_reg_ref ON email_otps(registration_ref)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_otps_invitation ON email_otps(invitation_id)")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    migrate_module1_security()
    print("Module 1 security migration complete.")
