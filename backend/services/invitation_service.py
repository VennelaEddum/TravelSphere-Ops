"""
TRAVELSPHERE OPS - Module 1 Admin Email Invitation Service
Allows authorized Super Admins to create, inspect, resend, and cancel user invitations
with pre-assigned role, franchise, and branch scopes. Recipients must verify their
email via OTP and set a password before acceptance. Assigned permissions remain immutable.
"""

import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from database.db_connection import get_connection
from backend.auth_utils import hash_password
from backend.security import (
    ROLE_BRANCH_MANAGER,
    ROLE_FRANCHISE_OWNER,
    ROLE_STAFF,
    ROLE_SUPER_ADMIN,
    log_activity,
    normalize_role,
)
from backend.services.email_service import render_invitation_email, send_email
from backend.services.notification_service import NotificationService
from backend.services.otp_service import issue_and_send_otp, verify_otp


class InvitationError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


ALLOWED_INVITE_ROLES = {
    ROLE_SUPER_ADMIN,
    ROLE_FRANCHISE_OWNER,
    ROLE_BRANCH_MANAGER,
    ROLE_STAFF,
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt_dt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _parse_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        parsed = datetime.fromisoformat(val.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(val[:19], fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
        return None


def _default_expiry_hours() -> int:
    try:
        val = int((os.getenv("INVITATION_EXPIRY_HOURS") or "72").strip())
    except ValueError:
        val = 72
    return max(1, min(val, 720))


def _app_base_url() -> str:
    return (os.getenv("APP_BASE_URL") or os.getenv("FRONTEND_BASE_URL") or "http://localhost:5173").rstrip("/")


def _sync_expired_invitations(cursor) -> None:
    now_str = _fmt_dt(_utc_now())
    cursor.execute(
        """
        UPDATE user_invitations
        SET status = 'EXPIRED'
        WHERE status IN ('PENDING', 'EMAIL_VERIFIED') AND expires_at <= ?
        """,
        (now_str,),
    )


def ensure_staff_profile(
    cursor,
    user_id: int,
    franchise_id: Optional[int],
    *,
    department: str = "Operations",
    shift_timing: str = "09:30 AM - 06:30 PM",
    work_capabilities: str = "{}",
    onboarding_token: Optional[str] = None,
) -> str:
    """Create the Module 4 `staff_profiles` row for a Staff user if missing."""
    existing = cursor.execute(
        "SELECT employee_code FROM staff_profiles WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if existing:
        return existing["employee_code"] or f"EMP-{user_id:03d}"

    candidate = f"EMP-{user_id:03d}"
    conflict = cursor.execute(
        """
        SELECT 1 FROM staff_profiles
        WHERE franchise_id IS ? AND UPPER(employee_code) = ?
        """,
        (franchise_id, candidate.upper()),
    ).fetchone()
    if conflict:
        candidate = f"EMP-{user_id:03d}-{secrets.token_hex(2).upper()}"

    cursor.execute(
        """
        INSERT INTO staff_profiles (
            user_id, employee_code, franchise_id, department, shift_timing,
            work_capabilities, onboarding_token, leave_balance, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, 15, CURRENT_TIMESTAMP)
        """,
        (
            user_id,
            candidate,
            franchise_id,
            department,
            shift_timing,
            work_capabilities,
            onboarding_token,
        ),
    )
    return candidate


def _resolve_scope(cursor, role: str, franchise_id: Optional[int], branch_id: Optional[int]):
    canonical_role = normalize_role(role)
    if canonical_role not in ALLOWED_INVITE_ROLES:
        raise InvitationError("Invalid intended role for invitation.", 400)

    franchise_name = None
    branch_name = None

    if canonical_role == ROLE_SUPER_ADMIN:
        franchise_id = None
        branch_id = None
        franchise_name = "Global Network"
        branch_name = "All Branches"
    elif canonical_role == ROLE_FRANCHISE_OWNER:
        if not franchise_id:
            raise InvitationError("Franchise Owner invitations must specify a franchise.", 400)
        cursor.execute(
            "SELECT franchise_id, franchise_name, status FROM franchises WHERE franchise_id = ?",
            (franchise_id,),
        )
        f_row = cursor.fetchone()
        if not f_row:
            raise InvitationError("Selected franchise does not exist.", 404)
        franchise_name = f_row["franchise_name"]
        branch_id = None
        branch_name = f"{franchise_name} (All Branches)"
    else:
        # Branch Manager or Staff
        if not branch_id:
            raise InvitationError(f"{canonical_role} invitations must specify an assigned branch.", 400)
        cursor.execute(
            """
            SELECT b.branch_id, b.branch_name, b.franchise_id, f.franchise_name
            FROM branches b
            LEFT JOIN franchises f ON f.franchise_id = b.franchise_id
            WHERE b.branch_id = ?
            """,
            (branch_id,),
        )
        b_row = cursor.fetchone()
        if not b_row:
            raise InvitationError("Selected branch does not exist.", 404)
        if franchise_id and b_row["franchise_id"] and int(franchise_id) != int(b_row["franchise_id"]):
            raise InvitationError("Selected branch does not belong to the selected franchise.", 400)
        franchise_id = b_row["franchise_id"]
        franchise_name = b_row["franchise_name"] or "Assigned Franchise"
        branch_name = b_row["branch_name"]

    return canonical_role, franchise_id, franchise_name, branch_id, branch_name


def create_invitation(
    *,
    email: str,
    intended_role: str,
    franchise_id: Optional[int],
    branch_id: Optional[int],
    actor: dict,
    notes: Optional[str] = None,
    expires_in_hours: Optional[int] = None,
    ip_address: Optional[str] = None,
) -> dict:
    clean_email = (email or "").strip().lower()
    hours = max(1, min(expires_in_hours or _default_expiry_hours(), 720))
    now = _utc_now()
    created_str = _fmt_dt(now)
    expires_str = _fmt_dt(now + timedelta(hours=hours))
    token = secrets.token_urlsafe(32)

    conn = get_connection()
    cursor = conn.cursor()
    try:
        _sync_expired_invitations(cursor)

        cursor.execute("SELECT id FROM users WHERE LOWER(email) = ?", (clean_email,))
        if cursor.fetchone():
            raise InvitationError("An account with this email already exists.", 409)

        cursor.execute(
            """
            SELECT id FROM user_invitations
            WHERE LOWER(email) = ? AND status IN ('PENDING', 'EMAIL_VERIFIED')
            """,
            (clean_email,),
        )
        if cursor.fetchone():
            raise InvitationError(
                "An active invitation already exists for this email. Resend or cancel it instead.",
                409,
            )

        canonical_role, resolved_fid, franchise_name, resolved_bid, branch_name = _resolve_scope(
            cursor, intended_role, franchise_id, branch_id
        )

        accept_url = f"{_app_base_url()}/accept-invite?token={token}"
        subject, html_body, text_body = render_invitation_email(
            recipient_email=clean_email,
            intended_role=canonical_role,
            franchise_name=franchise_name,
            branch_name=branch_name,
            accept_url=accept_url,
            expires_at=expires_str,
            invited_by_name=actor.get("name") or actor.get("email") or "Super Admin",
        )

        # Fail fast if SMTP is unconfigured or unreachable before persisting invitation as sent
        send_email(clean_email, subject, html_body, text_body)

        cursor.execute(
            """
            INSERT INTO user_invitations (
                invitation_token, email, intended_role, franchise_id, branch_id,
                status, invited_by, invited_by_email, email_verified,
                created_at, expires_at, notes
            ) VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?, 0, ?, ?, ?)
            """,
            (
                token,
                clean_email,
                canonical_role,
                resolved_fid,
                resolved_bid,
                actor.get("userId"),
                actor.get("email"),
                created_str,
                expires_str,
                (notes or "").strip() or None,
            ),
        )
        inv_id = cursor.lastrowid
        conn.commit()
    finally:
        conn.close()

    log_activity(
        "INVITATION_CREATED",
        user=actor,
        resource_type="INVITATION",
        resource_id=str(inv_id),
        outcome="SUCCESS",
        details=f"Invited {clean_email} as {canonical_role} (franchise={resolved_fid}, branch={resolved_bid})",
        ip=ip_address,
    )

    return get_invitation_by_id(inv_id)


def get_invitation_by_id(invitation_id: int) -> Optional[dict]:
    conn = get_connection()
    cursor = conn.cursor()
    try:
        _sync_expired_invitations(cursor)
        conn.commit()
        cursor.execute(
            """
            SELECT i.*, f.franchise_name, b.branch_name, u.full_name AS invited_by_name
            FROM user_invitations i
            LEFT JOIN franchises f ON f.franchise_id = i.franchise_id
            LEFT JOIN branches b ON b.branch_id = i.branch_id
            LEFT JOIN users u ON u.id = i.invited_by
            WHERE i.id = ?
            """,
            (invitation_id,),
        )
        row = cursor.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_invitations(status_filter: Optional[str] = None, search: Optional[str] = None) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    try:
        _sync_expired_invitations(cursor)
        conn.commit()

        query = """
            SELECT i.id, i.email, i.intended_role, i.franchise_id, i.branch_id,
                   i.status, i.invited_by, i.invited_by_email,
                   i.email_verified, i.email_verified_at,
                   i.created_at, i.expires_at, i.accepted_at, i.cancelled_at,
                   i.user_id, i.notes,
                   f.franchise_name, b.branch_name, u.full_name AS invited_by_name
            FROM user_invitations i
            LEFT JOIN franchises f ON f.franchise_id = i.franchise_id
            LEFT JOIN branches b ON b.branch_id = i.branch_id
            LEFT JOIN users u ON u.id = i.invited_by
            WHERE 1=1
        """
        params = []
        if status_filter and status_filter.upper() != "ALL":
            query += " AND UPPER(i.status) = ?"
            params.append(status_filter.strip().upper())
        if search and search.strip():
            q = f"%{search.strip().lower()}%"
            query += " AND (LOWER(i.email) LIKE ? OR LOWER(i.intended_role) LIKE ?)"
            params.extend([q, q])
        query += " ORDER BY i.id DESC"
        cursor.execute(query, params)
        rows = [dict(r) for r in cursor.fetchall()]

        cursor.execute("SELECT status, COUNT(*) as cnt FROM user_invitations GROUP BY status")
        counts = {r["status"]: r["cnt"] for r in cursor.fetchall()}
        return {
            "invitations": rows,
            "summary": {
                "total": sum(counts.values()),
                "pending": counts.get("PENDING", 0) + counts.get("EMAIL_VERIFIED", 0),
                "accepted": counts.get("ACCEPTED", 0),
                "expired": counts.get("EXPIRED", 0),
                "cancelled": counts.get("CANCELLED", 0),
            },
        }
    finally:
        conn.close()


def resend_invitation(invitation_id: int, actor: dict, ip_address: Optional[str] = None) -> dict:
    now = _utc_now()
    hours = _default_expiry_hours()
    new_expires_str = _fmt_dt(now + timedelta(hours=hours))

    conn = get_connection()
    cursor = conn.cursor()
    try:
        _sync_expired_invitations(cursor)
        cursor.execute(
            """
            SELECT i.*, f.franchise_name, b.branch_name
            FROM user_invitations i
            LEFT JOIN franchises f ON f.franchise_id = i.franchise_id
            LEFT JOIN branches b ON b.branch_id = i.branch_id
            WHERE i.id = ?
            """,
            (invitation_id,),
        )
        inv = cursor.fetchone()
        if not inv:
            raise InvitationError("Invitation not found.", 404)
        if inv["status"] == "ACCEPTED":
            raise InvitationError("Accepted invitations cannot be resent.", 400)
        if inv["status"] == "CANCELLED":
            raise InvitationError("Cancelled invitations cannot be resent.", 400)

        new_token = secrets.token_urlsafe(32)
        new_status = "PENDING" if inv["status"] == "EXPIRED" else inv["status"]
        accept_url = f"{_app_base_url()}/accept-invite?token={new_token}"
        subject, html_body, text_body = render_invitation_email(
            recipient_email=inv["email"],
            intended_role=inv["intended_role"],
            franchise_name=inv["franchise_name"],
            branch_name=inv["branch_name"],
            accept_url=accept_url,
            expires_at=new_expires_str,
            invited_by_name=actor.get("name") or actor.get("email") or "Super Admin",
        )
        send_email(inv["email"], subject, html_body, text_body)

        cursor.execute(
            """
            UPDATE user_invitations
            SET invitation_token = ?, expires_at = ?, status = ?
            WHERE id = ?
            """,
            (new_token, new_expires_str, new_status, invitation_id),
        )
        conn.commit()
    finally:
        conn.close()

    log_activity(
        "INVITATION_RESENT",
        user=actor,
        resource_type="INVITATION",
        resource_id=str(invitation_id),
        outcome="SUCCESS",
        details=f"Resent invitation to {inv['email']}",
        ip=ip_address,
    )
    return get_invitation_by_id(invitation_id)


def cancel_invitation(invitation_id: int, actor: dict, ip_address: Optional[str] = None) -> dict:
    now_str = _fmt_dt(_utc_now())
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM user_invitations WHERE id = ?", (invitation_id,))
        inv = cursor.fetchone()
        if not inv:
            raise InvitationError("Invitation not found.", 404)
        if inv["status"] == "ACCEPTED":
            raise InvitationError("Accepted invitations cannot be cancelled.", 400)
        if inv["status"] == "CANCELLED":
            raise InvitationError("Invitation is already cancelled.", 400)

        cursor.execute(
            """
            UPDATE user_invitations
            SET status = 'CANCELLED', cancelled_at = ?, cancelled_by = ?
            WHERE id = ?
            """,
            (now_str, actor.get("userId"), invitation_id),
        )
        cursor.execute(
            """
            UPDATE email_otps
            SET invalidated_at = ?
            WHERE invitation_id = ? AND used_at IS NULL AND invalidated_at IS NULL
            """,
            (now_str, invitation_id),
        )
        conn.commit()
    finally:
        conn.close()

    log_activity(
        "INVITATION_CANCELLED",
        user=actor,
        resource_type="INVITATION",
        resource_id=str(invitation_id),
        outcome="SUCCESS",
        details=f"Cancelled invitation for {inv['email']}",
        ip=ip_address,
    )
    return get_invitation_by_id(invitation_id)


def _load_valid_invitation_by_token(cursor, token: str) -> dict:
    clean_token = (token or "").strip()
    if not clean_token:
        raise InvitationError("Invitation token is required.", 400)
    _sync_expired_invitations(cursor)
    cursor.execute(
        """
        SELECT i.*, f.franchise_name, b.branch_name, u.full_name AS invited_by_name
        FROM user_invitations i
        LEFT JOIN franchises f ON f.franchise_id = i.franchise_id
        LEFT JOIN branches b ON b.branch_id = i.branch_id
        LEFT JOIN users u ON u.id = i.invited_by
        WHERE i.invitation_token = ?
        """,
        (clean_token,),
    )
    inv = cursor.fetchone()
    if not inv:
        raise InvitationError("Invitation link is invalid or no longer exists.", 404)
    if inv["status"] == "ACCEPTED":
        raise InvitationError("This invitation has already been accepted.", 410)
    if inv["status"] == "CANCELLED":
        raise InvitationError("This invitation has been cancelled by an administrator.", 410)
    exp_dt = _parse_dt(inv["expires_at"])
    if inv["status"] == "EXPIRED" or (exp_dt and exp_dt <= _utc_now()):
        cursor.execute("UPDATE user_invitations SET status = 'EXPIRED' WHERE id = ?", (inv["id"],))
        raise InvitationError("This invitation has expired. Please request a new invitation from Head Office.", 410)
    return dict(inv)


def preview_invitation_by_token(token: str) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    try:
        inv = _load_valid_invitation_by_token(cursor, token)
        conn.commit()
    finally:
        conn.close()

    return {
        "valid": True,
        "email": inv["email"],
        "intendedRole": inv["intended_role"],
        "franchiseName": inv.get("franchise_name") or ("Global Network" if inv["intended_role"] == ROLE_SUPER_ADMIN else None),
        "branchName": inv.get("branch_name") or ("All Branches" if not inv.get("branch_id") else None),
        "status": inv["status"],
        "emailVerified": bool(inv["email_verified"]),
        "expiresAt": inv["expires_at"],
        "invitedByName": inv.get("invited_by_name") or "Head Office Administrator",
    }


def send_invitation_otp(token: str, ip_address: Optional[str] = None, is_resend: bool = False) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    try:
        inv = _load_valid_invitation_by_token(cursor, token)
        conn.commit()
    finally:
        conn.close()

    if inv["email_verified"]:
        return {
            "alreadyVerified": True,
            "email": inv["email"],
            "message": "Your email is already verified. Complete your account password setup below.",
        }

    return issue_and_send_otp(
        email=inv["email"],
        purpose="INVITATION",
        recipient_name=inv["email"].split("@")[0],
        invitation_id=inv["id"],
        ip_address=ip_address,
        is_resend=is_resend,
    )


def verify_invitation_otp(token: str, otp_code: str, ip_address: Optional[str] = None) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    try:
        inv = _load_valid_invitation_by_token(cursor, token)
        conn.commit()
    finally:
        conn.close()

    result = verify_otp(
        email=inv["email"],
        purpose="INVITATION",
        otp_code=otp_code,
        invitation_id=inv["id"],
        ip_address=ip_address,
    )

    now_str = _fmt_dt(_utc_now())
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE user_invitations
            SET email_verified = 1, email_verified_at = ?, status = 'EMAIL_VERIFIED'
            WHERE id = ? AND status = 'PENDING'
            """,
            (now_str, inv["id"]),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "verified": True,
        "email": inv["email"],
        "verifiedAt": result["verifiedAt"],
        "message": "Email verified. You can now set your password and activate your invited account.",
    }


def accept_invitation(
    *,
    token: str,
    full_name: str,
    phone: str,
    password: str,
    ip_address: Optional[str] = None,
) -> dict:
    requires_final_approval = (os.getenv("INVITATION_REQUIRES_FINAL_APPROVAL") or "false").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    now_str = _fmt_dt(_utc_now())
    pwd_hash = hash_password(password)
    clean_name = full_name.strip()
    clean_phone = phone.strip()

    conn = get_connection()
    cursor = conn.cursor()
    try:
        inv = _load_valid_invitation_by_token(cursor, token)
        if not inv["email_verified"]:
            raise InvitationError("Please verify your email address with the 6-digit OTP first.", 403)

        cursor.execute("SELECT id FROM users WHERE LOWER(email) = ?", (inv["email"].lower(),))
        if cursor.fetchone():
            raise InvitationError("An account with this email already exists.", 409)

        # Immutable pre-assigned role and scope from invitation
        assigned_role = normalize_role(inv["intended_role"])
        assigned_fid = inv["franchise_id"]
        assigned_bid = inv["branch_id"]
        branch_name = inv.get("branch_name") or ("All Branches" if not assigned_bid else "Assigned Branch")
        city = None
        if assigned_bid:
            cursor.execute("SELECT city, branch_name FROM branches WHERE branch_id = ?", (assigned_bid,))
            b_row = cursor.fetchone()
            if b_row:
                city = b_row["city"]
                branch_name = b_row["branch_name"]

        if requires_final_approval:
            # Optional stricter workflow: create pending registration request linked to invitation
            ref_id = f"INV-{_utc_now().year}-{inv['id']:04d}"
            cursor.execute(
                """
                INSERT INTO registration_requests (
                    reference_id, full_name, email, phone, account_type,
                    org_name, branch_name, location, license_type, auth_code,
                    password_hash, status, submitted_at, email_verified, email_verified_at,
                    otp_required, invitation_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Invited Partner', ?, ?, 'PENDING', ?, 1, ?, 1, ?)
                """,
                (
                    ref_id,
                    clean_name,
                    inv["email"],
                    clean_phone,
                    assigned_role,
                    inv.get("franchise_name") or "",
                    branch_name,
                    city or branch_name,
                    f"INVITE-{inv['id']}",
                    pwd_hash,
                    now_str,
                    inv.get("email_verified_at") or now_str,
                    inv["id"],
                ),
            )
            cursor.execute(
                "UPDATE user_invitations SET status = 'ACCEPTED', accepted_at = ? WHERE id = ?",
                (now_str, inv["id"]),
            )
            conn.commit()
            user_id = None
            account_active = False
        else:
            title_map = {
                ROLE_SUPER_ADMIN: "Head Office Administrator",
                ROLE_FRANCHISE_OWNER: "Franchise Partner & Principal",
                ROLE_BRANCH_MANAGER: "Branch Operations Manager",
                ROLE_STAFF: "Travel Consultant",
            }
            resolved_title = title_map.get(assigned_role, assigned_role)
            inv_notes = (inv.get("notes") or "").strip()
            if assigned_role == ROLE_STAFF and inv_notes.startswith("Job Title:"):
                custom_title = inv_notes.split(":", 1)[1].strip()
                if custom_title:
                    resolved_title = custom_title[:100]

            cursor.execute(
                """
                INSERT INTO users (
                    email, password_hash, full_name, phone, role, title,
                    branch_id, branch_name, franchise_id, city, is_active,
                    created_at, email_verified, email_verified_at, invitation_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, 1, ?, ?)
                """,
                (
                    inv["email"],
                    pwd_hash,
                    clean_name,
                    clean_phone,
                    assigned_role,
                    resolved_title,
                    assigned_bid,
                    branch_name,
                    assigned_fid,
                    city or branch_name,
                    now_str,
                    inv.get("email_verified_at") or now_str,
                    inv["id"],
                ),
            )
            user_id = cursor.lastrowid
            if assigned_role == ROLE_STAFF:
                ensure_staff_profile(cursor, user_id, assigned_fid)
            cursor.execute(
                """
                UPDATE user_invitations
                SET status = 'ACCEPTED', accepted_at = ?, user_id = ?
                WHERE id = ?
                """,
                (now_str, user_id, inv["id"]),
            )
            conn.commit()
            account_active = True
    finally:
        conn.close()

    log_activity(
        "INVITATION_ACCEPTED",
        user_id=user_id,
        email=inv["email"],
        role=assigned_role,
        resource_type="INVITATION",
        resource_id=str(inv["id"]),
        outcome="SUCCESS",
        details=f"Invitation accepted; active={account_active}, role={assigned_role}",
        ip=ip_address,
    )

    try:
        NotificationService.send_to_super_admin(
            title="Invitation Accepted",
            message=f"{clean_name} ({inv['email']}) accepted their {assigned_role} invitation.",
            category="Administrative",
            priority="Normal",
            related_record_type="INVITATION",
            related_record_id=inv["id"],
            action_route="/franchise-management",
            idempotency_key=f"invite_accepted_{inv['id']}",
        )
    except Exception:
        pass

    return {
        "success": True,
        "accepted": True,
        "accountActive": account_active,
        "role": assigned_role,
        "franchiseId": assigned_fid,
        "branchId": assigned_bid,
        "message": (
            "Your invitation is accepted and your account is now active. You may sign in."
            if account_active
            else "Your invitation is accepted and awaiting final administrator activation."
        ),
    }
