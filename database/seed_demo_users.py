"""
TRAVELSPHERE OPS - Repeatable, Idempotent Demo User Seeding
Ensures the four evaluation demo accounts exist in SQLite with real bcrypt hashes,
correct roles, franchise/branch assignments, and no duplicate records.
"""

import sqlite3
from typing import Optional
from database.db_connection import get_connection
from backend.auth_utils import hash_password, verify_password

DEMO_SEED_USERS = [
    {
        "email": "admin@travelsphere.demo",
        "password": "Admin@123",
        "full_name": "Rujaal Ghate",
        "phone": "+91 98200 11223",
        "role": "Super Admin",
        "title": "Head Office Administrator",
        "branch_id": None,
        "branch_name": "All Branches",
        "franchise_id": None,
        "city": "Mumbai HQ",
        "is_active": 1,
    },
    {
        "email": "owner@travelsphere.demo",
        "password": "Owner@123",
        "full_name": "Vennela Eddum",
        "phone": "+91 98200 44556",
        "role": "Franchise Owner",
        "title": "Franchise Partner & Principal",
        "branch_id": None,
        "branch_name": "West Coast Franchise (Mumbai & Pune)",
        "franchise_id": 1,
        "city": "Mumbai, Maharashtra",
        "is_active": 1,
    },
    {
        "email": "manager@travelsphere.demo",
        "password": "Manager@123",
        "full_name": "Utkarsh Sharma",
        "phone": "+91 98200 77889",
        "role": "Branch Manager",
        "title": "Branch Operations Manager",
        "branch_id": 1,
        "branch_name": "Mumbai",
        "franchise_id": 1,
        "city": "Mumbai, Maharashtra",
        "is_active": 1,
    },
    {
        "email": "staff@travelsphere.demo",
        "password": "Staff@123",
        "full_name": "Sneha Rao",
        "phone": "+91 98200 33445",
        "role": "Staff",
        "title": "Senior Travel Consultant & Booking Specialist",
        "branch_id": 1,
        "branch_name": "Mumbai",
        "franchise_id": 1,
        "city": "Mumbai, Maharashtra",
        "is_active": 1,
    },
]


def seed_demo_users(conn: Optional[sqlite3.Connection] = None) -> dict:
    """
    Idempotently seed or verify the 4 demo users in the SQLite `users` table.
    - Prevents duplicate demo users via case-insensitive email lookup.
    - Verifies existing bcrypt password hashes and only re-hashes if invalid.
    - Ensures canonical role, franchise_id, branch_id, branch_name, and is_active=1.
    - Ensures no PENDING/REJECTED registration_requests block demo logins.
    """
    owns_conn = conn is None
    connection = conn or get_connection()
    cursor = connection.cursor()

    # Ensure users table has franchise_id column if created via legacy script
    cursor.execute("PRAGMA table_info(users)")
    user_cols = [col[1] for col in cursor.fetchall()]
    if user_cols and "franchise_id" not in user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN franchise_id INTEGER REFERENCES franchises(franchise_id)")

    summary = {"inserted": [], "verified": [], "updated": []}

    for demo in DEMO_SEED_USERS:
        email_lower = demo["email"].lower()

        # Clear any accidental blocking registration request for demo emails
        cursor.execute(
            "DELETE FROM registration_requests WHERE LOWER(email) = ?",
            (email_lower,),
        )

        cursor.execute(
            """
            SELECT id, email, password_hash, full_name, phone, role, title,
                   branch_id, branch_name, franchise_id, city, is_active
            FROM users
            WHERE LOWER(email) = ?
            ORDER BY id ASC
            """,
            (email_lower,),
        )
        rows = cursor.fetchall()

        if not rows:
            pwd_hash = hash_password(demo["password"])
            cursor.execute(
                """
                INSERT INTO users (
                    email, password_hash, full_name, phone, role, title,
                    branch_id, branch_name, franchise_id, city, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    demo["email"],
                    pwd_hash,
                    demo["full_name"],
                    demo["phone"],
                    demo["role"],
                    demo["title"],
                    demo["branch_id"],
                    demo["branch_name"],
                    demo["franchise_id"],
                    demo["city"],
                    demo["is_active"],
                ),
            )
            summary["inserted"].append(demo["email"])
            continue

        # Preserve canonical lowest-id row and clean up any duplicate case-variant rows if present
        primary = rows[0]
        if len(rows) > 1:
            dup_ids = [r["id"] for r in rows[1:]]
            placeholders = ",".join("?" for _ in dup_ids)
            cursor.execute(f"DELETE FROM users WHERE id IN ({placeholders})", tuple(dup_ids))

        needs_rehash = not verify_password(demo["password"], primary["password_hash"] or "")
        metadata_mismatch = (
            primary["email"] != demo["email"]
            or primary["full_name"] != demo["full_name"]
            or primary["role"] != demo["role"]
            or primary["title"] != demo["title"]
            or primary["branch_id"] != demo["branch_id"]
            or primary["branch_name"] != demo["branch_name"]
            or primary["franchise_id"] != demo["franchise_id"]
            or primary["is_active"] != demo["is_active"]
        )

        if needs_rehash or metadata_mismatch:
            pwd_hash = hash_password(demo["password"]) if needs_rehash else primary["password_hash"]
            cursor.execute(
                """
                UPDATE users
                SET email = ?,
                    password_hash = ?,
                    full_name = ?,
                    phone = ?,
                    role = ?,
                    title = ?,
                    branch_id = ?,
                    branch_name = ?,
                    franchise_id = ?,
                    city = ?,
                    is_active = ?
                WHERE id = ?
                """,
                (
                    demo["email"],
                    pwd_hash,
                    demo["full_name"],
                    demo["phone"],
                    demo["role"],
                    demo["title"],
                    demo["branch_id"],
                    demo["branch_name"],
                    demo["franchise_id"],
                    demo["city"],
                    demo["is_active"],
                    primary["id"],
                ),
            )
            summary["updated"].append(demo["email"])
        else:
            summary["verified"].append(demo["email"])

    if owns_conn:
        connection.commit()
        connection.close()

    return summary


if __name__ == "__main__":
    result = seed_demo_users()
    print(f"Demo user seeding completed: {result}")
