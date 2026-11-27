"""
TRAVELSPHERE OPS - Centralized Notification Service
Enterprise Reusable In-App Notification Dispatcher & Scoped Query Engine.
Supports:
- Deterministic idempotency key deduplication
- Four-role hierarchical tenant isolation (Super Admin, Franchise Owner, Branch Manager, Staff)
- Entity relationship tracking (related_record_type, related_record_id)
- Multi-role, branch, franchise, user, and Super Admin dispatch helpers
"""

import sqlite3
from typing import Optional, List, Dict, Any
from fastapi import HTTPException, status
from database.db_connection import get_connection

class NotificationService:
    """
    Centralized, enterprise-grade notification service for TravelSphere Ops.
    Used by Customer & Marketing, Booking Management, and Workforce & Tasks.
    """

    @staticmethod
    def create_notification(
        title: str,
        message: str,
        category: str = "General",
        priority: str = "Medium",
        target_role: Optional[str] = "All",
        user_id: Optional[int] = None,
        franchise_id: Optional[int] = None,
        branch_id: Optional[int] = None,
        action_route: Optional[str] = None,
        related_record_type: Optional[str] = None,
        related_record_id: Optional[int] = None,
        idempotency_key: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Creates an in-app notification with strict idempotency and tenant awareness.
        If idempotency_key is provided and already exists, returns the existing record without duplicating.
        """
        conn = get_connection()
        cursor = conn.cursor()

        # Check idempotency key first
        if idempotency_key:
            cursor.execute(
                "SELECT * FROM notifications WHERE idempotency_key = ?",
                (idempotency_key,)
            )
            existing = cursor.fetchone()
            if existing:
                conn.close()
                existing_dict = dict(existing)
                existing_dict["is_duplicate"] = True
                return existing_dict

        # Auto-resolve franchise_id from branch_id if missing
        if branch_id and not franchise_id:
            cursor.execute("SELECT franchise_id FROM branches WHERE branch_id = ?", (branch_id,))
            branch_row = cursor.fetchone()
            if branch_row:
                franchise_id = branch_row["franchise_id"]

        # Insert notification
        try:
            cursor.execute("""
                INSERT INTO notifications (
                    title, message, category, priority, target_role,
                    user_id, franchise_id, branch_id, action_route,
                    related_record_type, related_record_id, idempotency_key, is_read
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """, (
                title.strip(),
                message.strip(),
                category.strip() if category else "General",
                priority.strip() if priority else "Medium",
                target_role.strip() if target_role else "All",
                user_id,
                franchise_id,
                branch_id,
                action_route,
                related_record_type,
                related_record_id,
                idempotency_key
            ))
            new_id = cursor.lastrowid
            conn.commit()

            cursor.execute("SELECT * FROM notifications WHERE notification_id = ?", (new_id,))
            created_row = cursor.fetchone()
            conn.close()

            result = dict(created_row) if created_row else {"notification_id": new_id}
            result["is_duplicate"] = False
            return result
        except sqlite3.IntegrityError:
            # Caught unique constraint on idempotency_key in race condition
            conn.rollback()
            cursor.execute("SELECT * FROM notifications WHERE idempotency_key = ?", (idempotency_key,))
            existing = cursor.fetchone()
            conn.close()
            if existing:
                existing_dict = dict(existing)
                existing_dict["is_duplicate"] = True
                return existing_dict
            raise

    @staticmethod
    def send_to_user(
        user_id: int,
        title: str,
        message: str,
        category: str = "General",
        priority: str = "Medium",
        action_route: Optional[str] = None,
        related_record_type: Optional[str] = None,
        related_record_id: Optional[int] = None,
        idempotency_key: Optional[str] = None
    ) -> Dict[str, Any]:
        """Dispatches an in-app notification targeting a specific user."""
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, role, branch_id, franchise_id FROM users WHERE id = ?", (user_id,))
        user_row = cursor.fetchone()
        conn.close()

        target_role = user_row["role"] if user_row else "Staff"
        branch_id = user_row["branch_id"] if user_row else None
        franchise_id = user_row["franchise_id"] if user_row else None

        return NotificationService.create_notification(
            title=title,
            message=message,
            category=category,
            priority=priority,
            target_role=target_role,
            user_id=user_id,
            franchise_id=franchise_id,
            branch_id=branch_id,
            action_route=action_route,
            related_record_type=related_record_type,
            related_record_id=related_record_id,
            idempotency_key=idempotency_key
        )

    @staticmethod
    def send_to_role(
        target_role: str,
        title: str,
        message: str,
        franchise_id: Optional[int] = None,
        branch_id: Optional[int] = None,
        category: str = "General",
        priority: str = "Medium",
        action_route: Optional[str] = None,
        related_record_type: Optional[str] = None,
        related_record_id: Optional[int] = None,
        idempotency_key: Optional[str] = None
    ) -> Dict[str, Any]:
        """Dispatches a notification to all users holding a specific role within a tenant scope."""
        return NotificationService.create_notification(
            title=title,
            message=message,
            category=category,
            priority=priority,
            target_role=target_role,
            user_id=None,
            franchise_id=franchise_id,
            branch_id=branch_id,
            action_route=action_route,
            related_record_type=related_record_type,
            related_record_id=related_record_id,
            idempotency_key=idempotency_key
        )

    @staticmethod
    def send_to_branch(
        branch_id: int,
        title: str,
        message: str,
        target_role: Optional[str] = "All",
        category: str = "General",
        priority: str = "Medium",
        action_route: Optional[str] = None,
        related_record_type: Optional[str] = None,
        related_record_id: Optional[int] = None,
        idempotency_key: Optional[str] = None
    ) -> Dict[str, Any]:
        """Dispatches a notification scoped strictly to a branch."""
        return NotificationService.create_notification(
            title=title,
            message=message,
            category=category,
            priority=priority,
            target_role=target_role,
            branch_id=branch_id,
            action_route=action_route,
            related_record_type=related_record_type,
            related_record_id=related_record_id,
            idempotency_key=idempotency_key
        )

    @staticmethod
    def send_to_franchise(
        franchise_id: int,
        title: str,
        message: str,
        target_role: Optional[str] = "All",
        category: str = "General",
        priority: str = "Medium",
        action_route: Optional[str] = None,
        related_record_type: Optional[str] = None,
        related_record_id: Optional[int] = None,
        idempotency_key: Optional[str] = None
    ) -> Dict[str, Any]:
        """Dispatches a notification scoped strictly to a franchise."""
        return NotificationService.create_notification(
            title=title,
            message=message,
            category=category,
            priority=priority,
            target_role=target_role,
            franchise_id=franchise_id,
            action_route=action_route,
            related_record_type=related_record_type,
            related_record_id=related_record_id,
            idempotency_key=idempotency_key
        )

    @staticmethod
    def send_to_super_admin(
        title: str,
        message: str,
        category: str = "System",
        priority: str = "High",
        action_route: Optional[str] = None,
        related_record_type: Optional[str] = None,
        related_record_id: Optional[int] = None,
        idempotency_key: Optional[str] = None
    ) -> Dict[str, Any]:
        """Dispatches an executive notification targeted exclusively at Super Admin users."""
        return NotificationService.create_notification(
            title=title,
            message=message,
            category=category,
            priority=priority,
            target_role="Super Admin",
            user_id=None,
            franchise_id=None,
            branch_id=None,
            action_route=action_route,
            related_record_type=related_record_type,
            related_record_id=related_record_id,
            idempotency_key=idempotency_key
        )

    @staticmethod
    def list_notifications(
        user_claims: Dict[str, Any],
        category: Optional[str] = None,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Retrieves notifications with four-tier role and tenant scoping.
        - Super Admin: global visibility
        - Franchise Owner: strictly notifications for their franchise
        - Branch Manager: strictly notifications for their assigned branch
        - Staff: strictly notifications targeted to their user_id or their branch
        """
        role = user_claims.get("role")
        user_id = user_claims.get("userId")
        branch_id = user_claims.get("branchId")
        franchise_id = user_claims.get("franchiseId")

        conn = get_connection()
        cursor = conn.cursor()

        conditions = []
        params = []

        # Role-based tenant isolation
        if role == "Super Admin":
            # Unrestricted network-wide access
            pass
        elif role == "Franchise Owner":
            conditions.append("""
                (
                    n.franchise_id = ? 
                    OR (n.franchise_id IS NULL AND n.target_role IN ('All', 'Franchise Owner', 'Customer'))
                )
            """)
            params.append(franchise_id)
        elif role == "Branch Manager":
            conditions.append("""
                (
                    n.branch_id = ?
                    OR (n.branch_id IS NULL AND n.franchise_id = ? AND n.target_role IN ('All', 'Branch Manager', 'Customer'))
                    OR (n.branch_id IS NULL AND n.franchise_id IS NULL AND n.target_role IN ('All', 'Branch Manager', 'Customer'))
                )
            """)
            params.extend([branch_id, franchise_id])
        elif role == "Staff":
            conditions.append("""
                (
                    n.user_id = ? 
                    OR (n.branch_id = ? AND n.target_role IN ('All', 'Staff', 'Customer'))
                )
            """)
            params.extend([user_id, branch_id])
        else:
            conn.close()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role.")

        if category and category.lower() != "all":
            conditions.append("LOWER(n.category) = ?")
            params.append(category.lower().strip())

        if unread_only:
            conditions.append("n.is_read = 0")

        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        # Fetch notifications
        query = f"""
            SELECT n.*, b.branch_name, f.franchise_name
            FROM notifications n
            LEFT JOIN branches b ON n.branch_id = b.branch_id
            LEFT JOIN franchises f ON n.franchise_id = f.franchise_id
            {where_clause}
            ORDER BY n.is_read ASC, n.notification_id DESC
            LIMIT ? OFFSET ?
        """
        cursor.execute(query, tuple(params + [limit, offset]))
        rows = [dict(r) for r in cursor.fetchall()]

        # Compute unread count for current scope
        count_conditions = list(conditions)
        count_params = list(params)
        if not unread_only:
            count_conditions.append("n.is_read = 0")
        count_where = ("WHERE " + " AND ".join(count_conditions)) if count_conditions else ""
        cursor.execute(f"SELECT COUNT(*) as unread_count FROM notifications n {count_where}", tuple(count_params))
        unread_count = cursor.fetchone()["unread_count"]

        # Total count
        total_conditions = [c for c in conditions if c != "n.is_read = 0"] if unread_only else conditions
        total_params = [p for i, p in enumerate(params) if not (unread_only and i == len(params)-1)] if unread_only else params
        total_where = ("WHERE " + " AND ".join(total_conditions)) if total_conditions else ""
        cursor.execute(f"SELECT COUNT(*) as total FROM notifications n {total_where}", tuple(total_params))
        total_count = cursor.fetchone()["total"]

        conn.close()

        return {
            "notifications": rows,
            "total": total_count,
            "unread_count": unread_count,
            "authorized_role": role,
            "count": len(rows)
        }

    @staticmethod
    def get_unread_count(user_claims: Dict[str, Any], category: Optional[str] = None) -> int:
        """Computes unread notifications count for a user within their data scope."""
        res = NotificationService.list_notifications(user_claims, category=category, unread_only=True, limit=1)
        return res["unread_count"]

    @staticmethod
    def mark_as_read(notification_id: int, user_claims: Dict[str, Any]) -> bool:
        """
        Marks a specific notification as read after validating user authorization scope.
        """
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM notifications WHERE notification_id = ?", (notification_id,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")

        notif = dict(row)
        role = user_claims.get("role")
        user_id = user_claims.get("userId")
        branch_id = user_claims.get("branchId")
        franchise_id = user_claims.get("franchiseId")

        # Authorization check
        if role == "Super Admin":
            pass
        elif role == "Franchise Owner":
            if notif.get("franchise_id") and notif["franchise_id"] != franchise_id:
                conn.close()
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to other franchise notifications.")
        elif role == "Branch Manager":
            if notif.get("branch_id") and notif["branch_id"] != branch_id:
                conn.close()
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to other branch notifications.")
        elif role == "Staff":
            if notif.get("user_id") and notif["user_id"] != user_id:
                conn.close()
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to other user's notification.")
            if notif.get("branch_id") and notif["branch_id"] != branch_id:
                conn.close()
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to other branch notifications.")

        cursor.execute("UPDATE notifications SET is_read = 1 WHERE notification_id = ?", (notification_id,))
        conn.commit()
        conn.close()
        return True

    @staticmethod
    def mark_all_as_read(user_claims: Dict[str, Any]) -> int:
        """
        Marks all notifications within user's permitted scope as read.
        Returns count of rows updated.
        """
        role = user_claims.get("role")
        user_id = user_claims.get("userId")
        branch_id = user_claims.get("branchId")
        franchise_id = user_claims.get("franchiseId")

        conn = get_connection()
        cursor = conn.cursor()

        if role == "Super Admin":
            cursor.execute("UPDATE notifications SET is_read = 1 WHERE is_read = 0")
        elif role == "Franchise Owner":
            cursor.execute("""
                UPDATE notifications 
                SET is_read = 1 
                WHERE is_read = 0 AND (franchise_id = ? OR target_role = 'Franchise Owner')
            """, (franchise_id,))
        elif role == "Branch Manager":
            cursor.execute("""
                UPDATE notifications 
                SET is_read = 1 
                WHERE is_read = 0 AND (branch_id = ? OR target_role = 'Branch Manager')
            """, (branch_id,))
        elif role == "Staff":
            cursor.execute("""
                UPDATE notifications 
                SET is_read = 1 
                WHERE is_read = 0 AND (user_id = ? OR (branch_id = ? AND target_role = 'Staff'))
            """, (user_id, branch_id))

        affected = cursor.rowcount
        conn.commit()
        conn.close()
        return affected
