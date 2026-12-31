import re
import secrets
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, HTTPException, status, Query, Depends, Request
from database.db_connection import get_connection
from backend.schemas import (
    ApproveRequest, RejectRequest, CreateStaffRequest, AdminUserUpdateRequest,
    InvitationCreateRequest,
    FranchiseCreate, FranchiseUpdate, BranchCreate, BranchUpdate, AssignManagerRequest
)
from backend.auth_utils import hash_password
from backend.security import (
    ROLE_SUPER_ADMIN, ROLE_FRANCHISE_OWNER, ROLE_BRANCH_MANAGER, ROLE_STAFF,
    get_current_user, require_roles, log_activity, client_ip, deny,
    can_access_branch, can_access_franchise, normalize_role
)
from backend.services.notification_service import NotificationService
from backend.services.email_service import (
    EmailConfigurationError, EmailDeliveryError, get_smtp_public_status,
    is_real_smtp_configured, test_smtp_connection
)
from backend.services.invitation_service import (
    InvitationError, create_invitation, ensure_staff_profile,
    list_invitations, resend_invitation, cancel_invitation
)

router = APIRouter(prefix="/admin", tags=["Super Admin & User Management"])

# Role guards. Every route below declares one of these as a dependency, so an anonymous or
# unauthorized call is rejected (401/403) BEFORE any handler code or database query runs.
admin_only = require_roles(ROLE_SUPER_ADMIN)
admin_or_owner = require_roles(ROLE_SUPER_ADMIN, ROLE_FRANCHISE_OWNER)
user_provisioners = require_roles(ROLE_SUPER_ADMIN, ROLE_FRANCHISE_OWNER, ROLE_BRANCH_MANAGER)


def _actor_label(user: dict) -> str:
    return f"{user.get('name') or user.get('email') or 'Super Admin'} ({user.get('role')})"


# ==============================================================================
# REGISTRATION REVIEW (Super Admin only)
# ==============================================================================

@router.get("/registrations")
def get_all_registrations(
    status_filter: Optional[str] = Query("ALL", alias="status"),
    current_user: dict = Depends(admin_only)
):
    """Retrieve registration requests for Super Admin review."""
    conn = get_connection()
    cursor = conn.cursor()

    if status_filter and status_filter.upper() != "ALL":
        cursor.execute("""
            SELECT id, reference_id, full_name, email, phone, account_type,
                   org_name, branch_name, location, license_type, auth_code,
                   status, rejection_reason, submitted_at, reviewed_at, reviewed_by,
                   COALESCE(email_verified, 0) AS email_verified,
                   email_verified_at,
                   COALESCE(otp_required, 0) AS otp_required,
                   invitation_id
            FROM registration_requests
            WHERE UPPER(status) = ?
            ORDER BY id DESC
        """, (status_filter.upper(),))
    else:
        cursor.execute("""
            SELECT id, reference_id, full_name, email, phone, account_type,
                   org_name, branch_name, location, license_type, auth_code,
                   status, rejection_reason, submitted_at, reviewed_at, reviewed_by,
                   COALESCE(email_verified, 0) AS email_verified,
                   email_verified_at,
                   COALESCE(otp_required, 0) AS otp_required,
                   invitation_id
            FROM registration_requests
            ORDER BY id DESC
        """)

    rows = [dict(row) for row in cursor.fetchall()]

    # Also compute summary statistics
    cursor.execute("SELECT status, COUNT(*) as cnt FROM registration_requests GROUP BY status")
    stats_counts = {row["status"]: row["cnt"] for row in cursor.fetchall()}
    cursor.execute("SELECT COALESCE(email_verified, 0) AS ev, COUNT(*) as cnt FROM registration_requests GROUP BY ev")
    ev_counts = {row["ev"]: row["cnt"] for row in cursor.fetchall()}
    total = sum(stats_counts.values())

    conn.close()

    return {
        "requests": rows,
        "summary": {
            "total": total,
            "pending": stats_counts.get("PENDING", 0),
            "approved": stats_counts.get("APPROVED", 0),
            "rejected": stats_counts.get("REJECTED", 0),
            "emailVerified": ev_counts.get(1, 0),
            "emailUnverified": ev_counts.get(0, 0),
        }
    }


@router.post("/registrations/{ref_id}/approve")
def approve_registration(
    ref_id: str,
    payload: Optional[ApproveRequest] = None,
    http_request: Request = None,
    current_user: dict = Depends(admin_only)
):
    """
    Super Admin approves a registration request and activates the user account.

    The approving administrator may explicitly assign the franchise and branch
    (payload.franchiseId / payload.branchId). Without an explicit assignment the
    legacy behaviour (derive from the requested branch name) is used.
    """
    reviewer = _actor_label(current_user)
    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("SELECT * FROM registration_requests WHERE reference_id = ?", (ref_id,))
        req = cursor.fetchone()

        if not req:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Registration request with reference '{ref_id}' not found."
            )

        if req["status"] == "APPROVED":
            return {
                "success": True,
                "message": f"Registration request {ref_id} is already approved and active.",
                "reference_id": ref_id,
                "status": "APPROVED"
            }

        if ("otp_required" in req.keys() and req["otp_required"]) and not req["email_verified"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Applicant email address has not been verified via OTP yet."
            )

        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        # Map role
        assigned_role = req["account_type"]
        if assigned_role in ["Franchise Manager", "Branch Manager"]:
            assigned_role = ROLE_BRANCH_MANAGER

        explicit_branch = payload.branchId if payload else None
        explicit_franchise = payload.franchiseId if payload else None

        # 1. Resolve franchise & branch assignment
        branch_name = req["branch_name"] or req["org_name"] or "Mumbai"

        if explicit_branch:
            cursor.execute(
                "SELECT branch_id, branch_name, franchise_id, is_active FROM branches WHERE branch_id = ?",
                (explicit_branch,)
            )
            chosen = cursor.fetchone()
            if not chosen or not chosen["is_active"]:
                raise HTTPException(status_code=400, detail="The selected branch does not exist or is inactive.")
            if explicit_franchise and explicit_franchise != chosen["franchise_id"]:
                raise HTTPException(status_code=400, detail="The selected branch does not belong to the selected franchise.")
            branch_id = chosen["branch_id"]
            branch_name = chosen["branch_name"]
            franchise_id = chosen["franchise_id"]
        elif explicit_franchise:
            if assigned_role == ROLE_BRANCH_MANAGER:
                raise HTTPException(status_code=400, detail="Branch Manager approvals require a specific branch assignment.")
            cursor.execute("SELECT franchise_id, status FROM franchises WHERE franchise_id = ?", (explicit_franchise,))
            chosen_franchise = cursor.fetchone()
            if not chosen_franchise:
                raise HTTPException(status_code=400, detail="The selected franchise does not exist.")
            franchise_id = chosen_franchise["franchise_id"]
            branch_id = None
        else:
            # Legacy behaviour: derive from the requested branch name
            cursor.execute("SELECT branch_id, franchise_id FROM branches WHERE branch_name = ?", (branch_name,))
            branch_row = cursor.fetchone()
            if not branch_row:
                fid = 1 if "mumbai" in branch_name.lower() or "pune" in branch_name.lower() else 2
                cursor.execute(
                    "INSERT INTO branches (branch_name, city, is_active, franchise_id) VALUES (?, ?, 1, ?)",
                    (branch_name, req["location"] or "India", fid)
                )
                branch_id = cursor.lastrowid
                franchise_id = fid
            else:
                branch_id = branch_row["branch_id"]
                franchise_id = branch_row["franchise_id"]

        # A Franchise Owner is scoped to a franchise, not to a single branch
        if assigned_role == ROLE_FRANCHISE_OWNER:
            branch_id = None

        # 2. Activate or Create user in `users` table
        email_clean = req["email"].lower().strip()
        cursor.execute("SELECT id FROM users WHERE LOWER(email) = ?", (email_clean,))
        existing_user = cursor.fetchone()

        default_title = (
            "Franchise Partner & Principal"
            if assigned_role == ROLE_FRANCHISE_OWNER
            else "Branch Operations Manager"
        )

        if existing_user:
            cursor.execute("""
                UPDATE users
                SET role = ?, title = ?, branch_id = ?, branch_name = ?, franchise_id = ?,
                    city = ?, password_hash = ?, is_active = 1, registration_ref = ?,
                    email_verified = 1, email_verified_at = COALESCE(email_verified_at, ?)
                WHERE id = ?
            """, (
                assigned_role, default_title, branch_id, branch_name, franchise_id,
                req["location"], req["password_hash"], ref_id, now_str, existing_user["id"]
            ))
            user_id = existing_user["id"]
        else:
            cursor.execute("""
                INSERT INTO users (
                    email, password_hash, full_name, phone, role,
                    title, branch_id, branch_name, franchise_id, city, is_active,
                    registration_ref, email_verified, email_verified_at, invitation_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, 1, ?, ?)
            """, (
                email_clean, req["password_hash"], req["full_name"], req["phone"], assigned_role,
                default_title, branch_id, branch_name, franchise_id, req["location"], ref_id,
                req["email_verified_at"] if "email_verified_at" in req.keys() and req["email_verified_at"] else now_str,
                req["invitation_id"] if "invitation_id" in req.keys() else None,
            ))
            user_id = cursor.lastrowid

        # A newly approved Franchise Owner becomes the principal of an un-owned franchise
        if assigned_role == ROLE_FRANCHISE_OWNER and franchise_id:
            cursor.execute(
                "UPDATE franchises SET owner_id = ? WHERE franchise_id = ? AND owner_id IS NULL",
                (user_id, franchise_id)
            )

        # 3. Update request status to APPROVED
        cursor.execute("""
            UPDATE registration_requests
            SET status = 'APPROVED', rejection_reason = NULL, reviewed_at = ?, reviewed_by = ?
            WHERE reference_id = ?
        """, (now_str, reviewer, ref_id))

        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        print(f"[ADMIN] Approval failed for {ref_id}: {exc}")
        raise HTTPException(status_code=500, detail="Could not complete the approval. No changes were saved.")
    finally:
        conn.close()

    log_activity(
        "REGISTRATION_APPROVED", user=current_user, resource_type="REGISTRATION", resource_id=ref_id,
        details=f"Role={assigned_role}, franchise={franchise_id}, branch={branch_id}", ip=client_ip(http_request)
    )

    # Partner Approval Notification to the newly activated user account
    try:
        NotificationService.create_notification(
            title=f"Registration Application Approved ({ref_id})",
            message=f"Welcome {req['full_name']}! Your registration application ({ref_id}) for role '{assigned_role}' has been approved by {reviewer}. Your account is now active.",
            category="Administrative",
            priority="High",
            target_role=assigned_role,
            user_id=user_id,
            franchise_id=franchise_id,
            branch_id=branch_id,
            action_route="/dashboard",
            related_record_type="REGISTRATION",
            related_record_id=req["id"],
            idempotency_key=f"reg_approved_{ref_id}"
        )
    except Exception as e:
        print(f"[ADMIN] Failed to dispatch registration approval notification: {e}")

    return {
        "success": True,
        "message": f"Registration {ref_id} approved successfully. User account has been activated for {req['full_name']} ({email_clean}).",
        "reference_id": ref_id,
        "status": "APPROVED",
        "user_id": user_id,
        "role": assigned_role,
        "branch": branch_name,
        "franchise_id": franchise_id,
        "branch_id": branch_id
    }


@router.post("/registrations/{ref_id}/reject")
def reject_registration(
    ref_id: str,
    payload: Optional[RejectRequest] = None,
    http_request: Request = None,
    current_user: dict = Depends(admin_only)
):
    """Super Admin rejects a registration request with an optional reason."""
    reviewer = _actor_label(current_user)
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM registration_requests WHERE reference_id = ?", (ref_id,))
    req = cursor.fetchone()

    if not req:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Registration request with reference '{ref_id}' not found."
        )

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    reason = (payload.reason if payload and payload.reason else "Application does not meet franchise qualification criteria")

    cursor.execute("""
        UPDATE registration_requests
        SET status = 'REJECTED', rejection_reason = ?, reviewed_at = ?, reviewed_by = ?
        WHERE reference_id = ?
    """, (reason, now_str, reviewer, ref_id))

    # Also deactivate user in `users` if an account was linked
    cursor.execute("UPDATE users SET is_active = 0 WHERE registration_ref = ?", (ref_id,))

    # Check if a linked user exists in `users` table to receive status notification
    cursor.execute(
        "SELECT id, role, branch_id, franchise_id FROM users WHERE registration_ref = ? OR LOWER(email) = ?",
        (ref_id, req["email"].lower())
    )
    linked_user = cursor.fetchone()

    conn.commit()
    conn.close()

    log_activity(
        "REGISTRATION_REJECTED", user=current_user, resource_type="REGISTRATION", resource_id=ref_id,
        details=reason, ip=client_ip(http_request)
    )

    # Rejection notification (dispatched ONLY if a valid user record exists)
    if linked_user:
        try:
            NotificationService.create_notification(
                title=f"Registration Status Update: {ref_id}",
                message=f"Your registration application ({ref_id}) has been reviewed and was not approved at this time.",
                category="Administrative",
                priority="Medium",
                target_role=linked_user["role"],
                user_id=linked_user["id"],
                franchise_id=linked_user["franchise_id"],
                branch_id=linked_user["branch_id"],
                action_route="/login",
                related_record_type="REGISTRATION",
                related_record_id=req["id"],
                idempotency_key=f"reg_rejected_{ref_id}"
            )
        except Exception as e:
            print(f"[ADMIN] Failed to dispatch rejection notification: {e}")

    return {
        "success": True,
        "message": f"Registration request {ref_id} has been marked as REJECTED.",
        "reference_id": ref_id,
        "status": "REJECTED",
        "reason": reason
    }


# ==============================================================================
# USER MANAGEMENT
# ==============================================================================

@router.get("/users")
def get_all_users(
    role_filter: Optional[str] = None,
    title_filter: Optional[str] = None,
    search: Optional[str] = None,
    status_filter: Optional[str] = None,
    current_user: dict = Depends(admin_or_owner)
):
    """
    List users for the User Management table.
    Super Admin sees the whole network; a Franchise Owner sees only their own franchise's users.
    """
    conn = get_connection()
    cursor = conn.cursor()
    query = """
        SELECT u.id, u.email, u.full_name, u.phone, u.role, u.title,
               u.branch_id, u.branch_name, u.franchise_id, u.city, u.is_active,
               COALESCE(u.email_verified, 1) AS email_verified,
               u.email_verified_at, u.invitation_id, u.registration_ref,
               u.created_at, f.franchise_name
        FROM users u
        LEFT JOIN franchises f ON u.franchise_id = f.franchise_id
    """
    where, params = [], []
    if role_filter and role_filter != "ALL":
        where.append("u.role = ?")
        params.append(normalize_role(role_filter))
    if title_filter and title_filter != "ALL":
        if title_filter == "__EMPTY__":
            where.append("TRIM(COALESCE(u.title, '')) = ''")
        else:
            where.append("TRIM(COALESCE(u.title, '')) = ?")
            params.append(title_filter.strip())
    if status_filter and status_filter.upper() == "ACTIVE":
        where.append("u.is_active = 1")
    elif status_filter and status_filter.upper() == "INACTIVE":
        where.append("u.is_active = 0")
    if search and search.strip():
        q = f"%{search.strip().lower()}%"
        where.append(
            "(LOWER(u.full_name) LIKE ? OR LOWER(u.email) LIKE ? OR LOWER(COALESCE(u.branch_name, '')) LIKE ? "
            "OR LOWER(COALESCE(u.role, '')) LIKE ? OR LOWER(COALESCE(u.title, '')) LIKE ?)"
        )
        params.extend([q, q, q, q, q])
    if current_user["role"] == ROLE_FRANCHISE_OWNER:
        where.append("u.franchise_id = ?")
        params.append(current_user.get("franchiseId"))
    if where:
        query += " WHERE " + " AND ".join(where)
    query += " ORDER BY u.id ASC"

    cursor.execute(query, tuple(params))
    users = [dict(row) for row in cursor.fetchall()]

    # Compute dynamic distinct job titles strictly within caller's RBAC scope
    scope_sql = " WHERE franchise_id = ?" if current_user["role"] == ROLE_FRANCHISE_OWNER else ""
    scope_params = (current_user.get("franchiseId"),) if current_user["role"] == ROLE_FRANCHISE_OWNER else ()
    title_rows = cursor.execute(
        f"SELECT DISTINCT TRIM(title) AS title FROM users{scope_sql}",
        scope_params,
    ).fetchall()
    available_titles = sorted({r["title"] for r in title_rows if r["title"]})
    has_empty_title = any(not r["title"] for r in title_rows)

    conn.close()
    return {
        "users": users,
        "total": len(users),
        "available_titles": available_titles,
        "has_empty_title": has_empty_title,
    }


@router.put("/users/{user_id}")
def admin_update_user(
    user_id: int,
    req: AdminUserUpdateRequest,
    http_request: Request = None,
    current_user: dict = Depends(admin_only)
):
    """
    Super Admin updates a user's permitted profile fields, role, or franchise/branch assignment.
    Takes effect on subsequent API requests via live database reload in security.py.
    """
    fields = req.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=400, detail="No fields supplied to update.")

    conn = get_connection()
    cursor = conn.cursor()
    try:
        target = cursor.execute(
            "SELECT id, email, full_name, role, franchise_id, branch_id, branch_name FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")

        new_role = normalize_role(fields["role"]) if fields.get("role") else normalize_role(target["role"])
        allowed_roles = {ROLE_SUPER_ADMIN, ROLE_FRANCHISE_OWNER, ROLE_BRANCH_MANAGER, ROLE_STAFF}
        if new_role not in allowed_roles:
            raise HTTPException(status_code=400, detail="Invalid role specified.")

        if user_id == current_user.get("userId") and new_role != normalize_role(target["role"]):
            raise HTTPException(status_code=400, detail="You cannot change your own role.")

        new_fid = fields["franchiseId"] if "franchiseId" in fields else target["franchise_id"]
        new_bid = fields["branchId"] if "branchId" in fields else target["branch_id"]
        new_branch_name = target["branch_name"]

        if new_role == ROLE_SUPER_ADMIN:
            new_fid = None
            new_bid = None
            new_branch_name = "All Branches"
        elif new_role == ROLE_FRANCHISE_OWNER:
            if not new_fid:
                raise HTTPException(status_code=400, detail="Franchise Owner must be assigned to a franchise.")
            f_row = cursor.execute(
                "SELECT franchise_id, franchise_name FROM franchises WHERE franchise_id = ?", (new_fid,)
            ).fetchone()
            if not f_row:
                raise HTTPException(status_code=404, detail="Selected franchise does not exist.")
            new_bid = None
            new_branch_name = f"{f_row['franchise_name']} (All Branches)"
        else:
            if not new_bid:
                raise HTTPException(status_code=400, detail=f"{new_role} must be assigned to a branch.")
            b_row = cursor.execute(
                "SELECT branch_id, branch_name, franchise_id FROM branches WHERE branch_id = ?", (new_bid,)
            ).fetchone()
            if not b_row:
                raise HTTPException(status_code=404, detail="Selected branch does not exist.")
            if "franchiseId" in fields and fields["franchiseId"] is not None and b_row["franchise_id"] != fields["franchiseId"]:
                raise HTTPException(status_code=400, detail="Selected branch does not belong to the selected franchise.")
            new_fid = b_row["franchise_id"]
            new_branch_name = b_row["branch_name"]

        sets, params = [
            "role = ?", "franchise_id = ?", "branch_id = ?", "branch_name = ?"
        ], [new_role, new_fid, new_bid, new_branch_name]

        for req_key, col in (("fullName", "full_name"), ("phone", "phone"), ("title", "title"), ("city", "city")):
            if req_key in fields and fields[req_key] is not None:
                sets.append(f"{col} = ?")
                params.append(fields[req_key].strip())

        params.append(user_id)
        cursor.execute(f"UPDATE users SET {', '.join(sets)} WHERE id = ?", tuple(params))
        conn.commit()
        updated = dict(cursor.execute("""
            SELECT u.id, u.email, u.full_name, u.phone, u.role, u.title,
                   u.branch_id, u.branch_name, u.franchise_id, u.city, u.is_active,
                   COALESCE(u.email_verified, 1) AS email_verified,
                   u.created_at, f.franchise_name
            FROM users u
            LEFT JOIN franchises f ON u.franchise_id = f.franchise_id
            WHERE u.id = ?
        """, (user_id,)).fetchone())
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()

    role_changed = new_role != normalize_role(target["role"])
    scope_changed = (new_fid != target["franchise_id"]) or (new_bid != target["branch_id"])
    action_name = "USER_ROLE_CHANGED" if role_changed else ("USER_SCOPE_CHANGED" if scope_changed else "USER_UPDATED")
    log_activity(
        action_name,
        user=current_user,
        resource_type="USER",
        resource_id=user_id,
        details=f"role={new_role}, franchise={new_fid}, branch={new_bid}",
        ip=client_ip(http_request),
    )
    return {"success": True, "user": updated, "message": f"Updated user {updated['full_name']}."}


@router.post("/users/{user_id}/toggle-status")
def toggle_user_status(
    user_id: int,
    http_request: Request = None,
    current_user: dict = Depends(user_provisioners)
):
    """
    Activate or deactivate a user account.

      Super Admin     -> any non-Super-Admin user
      Franchise Owner -> Branch Managers and Staff of their own franchise
      Branch Manager  -> Staff of their own branch
    Nobody can deactivate their own account. Deactivation takes effect immediately.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, full_name, role, is_active, franchise_id, branch_id FROM users WHERE id = ?", (user_id,)
    )
    target = cursor.fetchone()
    if not target:
        conn.close()
        raise HTTPException(status_code=404, detail="User not found")

    actor_role = current_user["role"]
    target_role = normalize_role(target["role"])

    if target["id"] == current_user.get("userId"):
        conn.close()
        raise HTTPException(status_code=400, detail="You cannot change the status of your own account.")

    permitted = False
    if actor_role == ROLE_SUPER_ADMIN:
        permitted = target_role != ROLE_SUPER_ADMIN
    elif actor_role == ROLE_FRANCHISE_OWNER:
        permitted = (target_role in (ROLE_BRANCH_MANAGER, ROLE_STAFF)
                     and can_access_franchise(current_user, target["franchise_id"]))
    elif actor_role == ROLE_BRANCH_MANAGER:
        permitted = (target_role == ROLE_STAFF
                     and target["branch_id"] is not None
                     and target["branch_id"] == current_user.get("branchId"))
    if not permitted:
        conn.close()
        deny(current_user, "you are not authorized to change this user's status.", "USER", user_id)

    new_status = 0 if target["is_active"] else 1
    cursor.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_status, user_id))
    conn.commit()
    conn.close()

    log_activity(
        "USER_ACTIVATED" if new_status else "USER_DEACTIVATED", user=current_user,
        resource_type="USER", resource_id=user_id, ip=client_ip(http_request)
    )
    return {
        "success": True,
        "user_id": user_id,
        "is_active": new_status,
        "message": f"User {target['full_name']} account {'activated' if new_status else 'deactivated'} successfully."
    }


@router.post("/users/create-staff")
def create_staff_user(
    req: CreateStaffRequest,
    http_request: Request = None,
    current_user: dict = Depends(user_provisioners)
):
    """
    Provision a Staff account & Module 4 workforce profile.

      Super Admin     -> any branch
      Franchise Owner -> branches of their own franchise
      Branch Manager  -> their own branch only
    Only the Staff role can be created here, whatever the request says.

    When real external SMTP is configured and no explicit password is provided,
    reuses invitation_service to email a role-locked OTP invitation.
    Otherwise creates both `users` and `staff_profiles` atomically and returns a
    one-time temporary password (only when auto-generated) without logging secrets.
    """
    if (req.role or "Staff").strip().title() != ROLE_STAFF:
        raise HTTPException(status_code=400, detail="Only Staff accounts can be provisioned through this endpoint.")

    conn = get_connection()
    cursor = conn.cursor()
    email_clean = req.email.lower().strip()
    try:
        cursor.execute("SELECT id FROM users WHERE LOWER(email) = ?", (email_clean,))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail="An account with this email address already exists.")

        cursor.execute(
            "SELECT branch_id, branch_name, franchise_id, city, is_active FROM branches WHERE branch_id = ?",
            (req.branchId,)
        )
        branch = cursor.fetchone()
        if not branch or not branch["is_active"]:
            raise HTTPException(status_code=400, detail="Invalid branch ID.")

        if not can_access_branch(current_user, branch["branch_id"], branch["franchise_id"]):
            deny(current_user, "you can only provision staff for branches within your own scope.", "BRANCH", req.branchId)
    finally:
        conn.close()

    smtp_status = get_smtp_public_status()
    should_invite = (
        not req.password
        and req.deliveryMode != "temporary_password"
        and is_real_smtp_configured()
    )

    if should_invite:
        try:
            title_note = f"Job Title: {(req.title or 'Travel Consultant').strip()}"
            invitation = create_invitation(
                email=email_clean,
                intended_role=ROLE_STAFF,
                franchise_id=branch["franchise_id"],
                branch_id=branch["branch_id"],
                actor=current_user,
                notes=title_note,
                ip_address=client_ip(http_request),
            )
            log_activity(
                "STAFF_INVITED",
                user=current_user,
                resource_type="INVITATION",
                resource_id=str(invitation["id"]),
                details=f"Branch #{branch['branch_id']} | mode=email_invitation",
                ip=client_ip(http_request),
            )
            return {
                "success": True,
                "onboardingMode": "email_invitation",
                "smtpMode": smtp_status.get("mode", "real_smtp"),
                "invitationId": invitation["id"],
                "invitationStatus": invitation["status"],
                "email": email_clean,
                "expiresAt": invitation["expires_at"],
                "message": (
                    f"Staff invitation sent via external SMTP to {email_clean}. "
                    "The staff member can verify via OTP, set their password, and log in."
                ),
            }
        except InvitationError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message)
        except EmailConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc))
        except EmailDeliveryError as exc:
            raise HTTPException(status_code=502, detail=str(exc))

    generated = None
    onboarding_token = None
    password = req.password
    onboarding_mode = "direct_password"
    if not password:
        generated = secrets.token_urlsafe(9) + "Aa1"
        password = generated
        onboarding_token = secrets.token_urlsafe(32)
        onboarding_mode = "temporary_credentials"

    pwd_hash = hash_password(password)
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE LOWER(email) = ?", (email_clean,))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail="An account with this email address already exists.")

        cursor.execute(
            """
            INSERT INTO users (email, password_hash, full_name, phone, role, title, branch_id, branch_name, franchise_id, city, is_active)
            VALUES (?, ?, ?, ?, 'Staff', ?, ?, ?, ?, ?, 1)
            """,
            (
                email_clean,
                pwd_hash,
                req.fullName.strip(),
                req.phone.strip(),
                (req.title or "Travel Consultant").strip(),
                branch["branch_id"],
                branch["branch_name"],
                branch["franchise_id"],
                branch["city"],
            ),
        )
        user_id = cursor.lastrowid
        employee_code = ensure_staff_profile(
            cursor,
            user_id,
            branch["franchise_id"],
            onboarding_token=onboarding_token,
        )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    log_activity(
        "STAFF_CREATED",
        user=current_user,
        resource_type="USER",
        resource_id=user_id,
        details=f"Branch #{branch['branch_id']} | employee_code={employee_code} | mode={onboarding_mode}",
        ip=client_ip(http_request),
    )

    response = {
        "success": True,
        "user_id": user_id,
        "email": email_clean,
        "fullName": req.fullName.strip(),
        "branchName": branch["branch_name"],
        "employeeCode": employee_code,
        "staffProfileCreated": True,
        "onboardingMode": onboarding_mode,
        "smtpMode": smtp_status.get("mode", "not_configured"),
        "message": f"Staff account and workforce profile ({employee_code}) created for {req.fullName.strip()}.",
    }
    if generated:
        response["temporaryPassword"] = generated
        response["inviteUrl"] = f"/login?invite={onboarding_token}"
        response["message"] += (
            " One-time temporary credentials were generated because real external SMTP is not active. "
            "Copy and share them securely; this temporary password will not be displayed again."
        )
    return response


# ==============================================================================
# FRANCHISE MANAGEMENT
# ==============================================================================

def _fetch_franchise(cursor, franchise_id: int):
    cursor.execute("""
        SELECT f.franchise_id, f.franchise_name, f.code, f.headquarters, f.status, f.created_at, f.owner_id,
               u.full_name AS owner_name, u.email AS owner_email
        FROM franchises f
        LEFT JOIN users u ON f.owner_id = u.id
        WHERE f.franchise_id = ?
    """, (franchise_id,))
    return cursor.fetchone()


def _attach_owner(cursor, owner_id: int, franchise_id: int):
    """Validate that `owner_id` is an active Franchise Owner free to own `franchise_id`, then link them."""
    cursor.execute("SELECT id, role, is_active, franchise_id FROM users WHERE id = ?", (owner_id,))
    owner = cursor.fetchone()
    if not owner or normalize_role(owner["role"]) != ROLE_FRANCHISE_OWNER or not owner["is_active"]:
        raise HTTPException(status_code=400, detail="ownerId must reference an active Franchise Owner account.")
    if owner["franchise_id"] not in (None, franchise_id):
        raise HTTPException(status_code=409, detail="That Franchise Owner is already assigned to another franchise.")
    cursor.execute("UPDATE users SET franchise_id = ? WHERE id = ?", (franchise_id, owner_id))


def _generate_franchise_code(cursor, name: str) -> str:
    letters = re.sub(r"[^A-Za-z]", "", name).upper()[:3] or "FRN"
    seq = cursor.execute("SELECT COUNT(*) FROM franchises").fetchone()[0] + 1
    while True:
        code = f"FRAN-{letters}-{seq:02d}"
        if not cursor.execute("SELECT 1 FROM franchises WHERE code = ?", (code,)).fetchone():
            return code
        seq += 1


@router.get("/franchises")
def get_franchise_directory(current_user: dict = Depends(admin_or_owner)):
    """
    Franchise directory and outlet hierarchies.
    Super Admin: every franchise. Franchise Owner: only their own franchise.
    """
    conn = get_connection()
    cursor = conn.cursor()
    query = """
        SELECT f.franchise_id, f.franchise_name, f.code, f.headquarters, f.status, f.created_at, f.owner_id,
               u.full_name as owner_name, u.email as owner_email
        FROM franchises f
        LEFT JOIN users u ON f.owner_id = u.id
    """
    params = ()
    if current_user["role"] == ROLE_FRANCHISE_OWNER:
        query += " WHERE f.franchise_id = ?"
        params = (current_user.get("franchiseId"),)
    query += " ORDER BY f.franchise_id ASC"
    cursor.execute(query, params)
    franchises = [dict(row) for row in cursor.fetchall()]

    for f in franchises:
        cursor.execute("""
            SELECT branch_id, branch_name, city, is_active
            FROM branches
            WHERE franchise_id = ?
        """, (f["franchise_id"],))
        f["branches"] = [dict(b) for b in cursor.fetchall()]

    conn.close()
    return {"franchises": franchises}


@router.post("/franchises", status_code=status.HTTP_201_CREATED)
def create_franchise(
    req: FranchiseCreate,
    http_request: Request = None,
    current_user: dict = Depends(admin_only)
):
    """Super Admin adds a new franchise."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        name = req.franchiseName.strip()
        if cursor.execute("SELECT 1 FROM franchises WHERE LOWER(franchise_name) = ?", (name.lower(),)).fetchone():
            raise HTTPException(status_code=409, detail="A franchise with this name already exists.")
        code = req.code or _generate_franchise_code(cursor, name)
        if cursor.execute("SELECT 1 FROM franchises WHERE code = ?", (code,)).fetchone():
            raise HTTPException(status_code=409, detail="A franchise with this code already exists.")

        cursor.execute(
            "INSERT INTO franchises (franchise_name, code, owner_id, headquarters, status) VALUES (?, ?, ?, ?, ?)",
            (name, code, None, (req.headquarters or "").strip() or None, req.status)
        )
        franchise_id = cursor.lastrowid
        if req.ownerId:
            _attach_owner(cursor, req.ownerId, franchise_id)
            cursor.execute("UPDATE franchises SET owner_id = ? WHERE franchise_id = ?", (req.ownerId, franchise_id))
        conn.commit()
        created = dict(_fetch_franchise(cursor, franchise_id))
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()

    log_activity("FRANCHISE_CREATED", user=current_user, resource_type="FRANCHISE",
                 resource_id=franchise_id, details=name, ip=client_ip(http_request))
    return {"success": True, "franchise": created}


@router.put("/franchises/{franchise_id}")
def update_franchise(
    franchise_id: int,
    req: FranchiseUpdate,
    http_request: Request = None,
    current_user: dict = Depends(admin_or_owner)
):
    """
    Update a franchise.
    Super Admin: any field. Franchise Owner: only the headquarters of their own franchise.
    """
    fields = req.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=400, detail="No fields supplied to update.")

    if current_user["role"] == ROLE_FRANCHISE_OWNER:
        if not can_access_franchise(current_user, franchise_id):
            deny(current_user, "you can only update your own franchise.", "FRANCHISE", franchise_id)
        if set(fields) - {"headquarters"}:
            deny(current_user, "Franchise Owners may only update their franchise headquarters.", "FRANCHISE", franchise_id)

    conn = get_connection()
    cursor = conn.cursor()
    try:
        if not _fetch_franchise(cursor, franchise_id):
            raise HTTPException(status_code=404, detail="Franchise not found.")

        if "franchiseName" in fields and fields["franchiseName"] is not None:
            dup = cursor.execute(
                "SELECT 1 FROM franchises WHERE LOWER(franchise_name) = ? AND franchise_id != ?",
                (fields["franchiseName"].strip().lower(), franchise_id)
            ).fetchone()
            if dup:
                raise HTTPException(status_code=409, detail="A franchise with this name already exists.")
        if "code" in fields and fields["code"] is not None:
            dup = cursor.execute(
                "SELECT 1 FROM franchises WHERE code = ? AND franchise_id != ?", (fields["code"], franchise_id)
            ).fetchone()
            if dup:
                raise HTTPException(status_code=409, detail="A franchise with this code already exists.")

        column_map = {"franchiseName": "franchise_name", "code": "code",
                      "headquarters": "headquarters", "status": "status"}
        sets, params = [], []
        for key, column in column_map.items():
            if key in fields and fields[key] is not None:
                value = fields[key].strip() if isinstance(fields[key], str) else fields[key]
                sets.append(f"{column} = ?")
                params.append(value)
        if fields.get("ownerId"):
            _attach_owner(cursor, fields["ownerId"], franchise_id)
            sets.append("owner_id = ?")
            params.append(fields["ownerId"])
        if sets:
            params.append(franchise_id)
            cursor.execute(f"UPDATE franchises SET {', '.join(sets)} WHERE franchise_id = ?", tuple(params))
        conn.commit()
        updated = dict(_fetch_franchise(cursor, franchise_id))
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()

    log_activity("FRANCHISE_UPDATED", user=current_user, resource_type="FRANCHISE",
                 resource_id=franchise_id, details=",".join(sorted(fields)), ip=client_ip(http_request))
    return {"success": True, "franchise": updated}


def _safe_count(cursor, sql: str, params: tuple) -> int:
    try:
        row = cursor.execute(sql, params).fetchone()
        return int(row[0]) if row else 0
    except Exception:
        return 0


@router.delete("/franchises/{franchise_id}")
def delete_franchise(
    franchise_id: int,
    http_request: Request = None,
    current_user: dict = Depends(admin_only)
):
    """
    Safely delete a franchise ONLY if no dependent branches, users, bookings,
    customers, or tasks reference it. Otherwise returns HTTP 409 recommending deactivation.
    """
    conn = get_connection()
    cursor = conn.cursor()
    try:
        row = _fetch_franchise(cursor, franchise_id)
        if not row:
            raise HTTPException(status_code=404, detail="Franchise not found.")

        deps = {
            "branches": _safe_count(cursor, "SELECT COUNT(*) FROM branches WHERE franchise_id = ?", (franchise_id,)),
            "users": _safe_count(cursor, "SELECT COUNT(*) FROM users WHERE franchise_id = ?", (franchise_id,)),
            "bookings": _safe_count(
                cursor,
                "SELECT COUNT(*) FROM bookings WHERE branch_id IN (SELECT branch_id FROM branches WHERE franchise_id = ?)",
                (franchise_id,),
            ),
            "customers": _safe_count(
                cursor,
                "SELECT COUNT(*) FROM customers WHERE branch_id IN (SELECT branch_id FROM branches WHERE franchise_id = ?)",
                (franchise_id,),
            ),
            "tasks": _safe_count(
                cursor,
                "SELECT COUNT(*) FROM tasks WHERE franchise_id = ? OR branch_id IN (SELECT branch_id FROM branches WHERE franchise_id = ?)",
                (franchise_id, franchise_id),
            ),
        }
        blocking = {k: v for k, v in deps.items() if v > 0}
        if blocking:
            summary = ", ".join(f"{v} {k}" for k, v in blocking.items())
            raise HTTPException(
                status_code=409,
                detail=f"Cannot delete franchise '{row['franchise_name']}': dependent records exist ({summary}). Deactivate it instead."
            )

        cursor.execute("DELETE FROM franchises WHERE franchise_id = ?", (franchise_id,))
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()

    log_activity(
        "FRANCHISE_DELETED", user=current_user, resource_type="FRANCHISE",
        resource_id=franchise_id, details=row["franchise_name"], ip=client_ip(http_request)
    )
    return {"success": True, "message": f"Franchise '{row['franchise_name']}' deleted."}


# ==============================================================================
# BRANCH MANAGEMENT
# ==============================================================================

class _Denied(Exception):
    """Internal marker so object-level denials can be logged after the DB handle is released."""
    def __init__(self, detail, resource_type=None, resource_id=None):
        super().__init__(detail)
        self.detail = detail
        self.resource_type = resource_type
        self.resource_id = resource_id


_BRANCH_SELECT = """
    SELECT b.branch_id, b.branch_name, b.city, b.is_active, b.franchise_id, f.franchise_name,
           (SELECT GROUP_CONCAT(u.full_name, ', ') FROM users u
             WHERE u.branch_id = b.branch_id AND u.role = 'Branch Manager' AND u.is_active = 1) AS manager_names,
           (SELECT COUNT(*) FROM users u WHERE u.branch_id = b.branch_id AND u.is_active = 1) AS active_users
    FROM branches b
    LEFT JOIN franchises f ON b.franchise_id = f.franchise_id
"""


def _fetch_branch(cursor, branch_id: int):
    cursor.execute(_BRANCH_SELECT + " WHERE b.branch_id = ?", (branch_id,))
    return cursor.fetchone()


@router.get("/branches")
def list_branches(
    franchise_id: Optional[int] = None,
    current_user: dict = Depends(get_current_user)
):
    """
    List branches within the caller's scope.
      Super Admin: all (optionally filtered by franchise)
      Franchise Owner: branches of their own franchise
      Branch Manager / Staff: only their own assigned branch
    """
    role = current_user["role"]
    conn = get_connection()
    cursor = conn.cursor()
    if role == ROLE_SUPER_ADMIN:
        if franchise_id:
            cursor.execute(_BRANCH_SELECT + " WHERE b.franchise_id = ? ORDER BY b.branch_id", (franchise_id,))
        else:
            cursor.execute(_BRANCH_SELECT + " ORDER BY b.branch_id")
    elif role == ROLE_FRANCHISE_OWNER:
        if franchise_id and franchise_id != current_user.get("franchiseId"):
            conn.close()
            deny(current_user, "you can only list branches of your own franchise.", "FRANCHISE", franchise_id)
        cursor.execute(_BRANCH_SELECT + " WHERE b.franchise_id = ? ORDER BY b.branch_id",
                       (current_user.get("franchiseId"),))
    elif role in (ROLE_BRANCH_MANAGER, ROLE_STAFF):
        cursor.execute(_BRANCH_SELECT + " WHERE b.branch_id = ?", (current_user.get("branchId"),))
    else:
        conn.close()
        deny(current_user, "unrecognised role.")
    branches = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return {"branches": branches, "total": len(branches)}


@router.post("/branches", status_code=status.HTTP_201_CREATED)
def create_branch(
    req: BranchCreate,
    http_request: Request = None,
    current_user: dict = Depends(admin_or_owner)
):
    """Add a branch. Super Admin: any franchise. Franchise Owner: only their own franchise."""
    if not can_access_franchise(current_user, req.franchiseId):
        deny(current_user, "you can only add branches to your own franchise.", "FRANCHISE", req.franchiseId)

    conn = get_connection()
    cursor = conn.cursor()
    try:
        franchise = cursor.execute(
            "SELECT franchise_id, status FROM franchises WHERE franchise_id = ?", (req.franchiseId,)
        ).fetchone()
        if not franchise:
            raise HTTPException(status_code=404, detail="Franchise not found.")
        if franchise["status"] != "Active":
            raise HTTPException(status_code=400, detail="Branches can only be added to an Active franchise.")

        name = req.branchName.strip()
        if cursor.execute("SELECT 1 FROM branches WHERE LOWER(branch_name) = ?", (name.lower(),)).fetchone():
            raise HTTPException(status_code=409, detail="A branch with this name already exists.")

        cursor.execute(
            "INSERT INTO branches (branch_name, city, is_active, franchise_id) VALUES (?, ?, 1, ?)",
            (name, (req.city or "").strip() or None, req.franchiseId)
        )
        branch_id = cursor.lastrowid
        conn.commit()
        created = dict(_fetch_branch(cursor, branch_id))
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()

    log_activity("BRANCH_CREATED", user=current_user, resource_type="BRANCH", resource_id=branch_id,
                 details=name, ip=client_ip(http_request))
    return {"success": True, "branch": created}


@router.put("/branches/{branch_id}")
def update_branch(
    branch_id: int,
    req: BranchUpdate,
    http_request: Request = None,
    current_user: dict = Depends(admin_or_owner)
):
    """Update a branch's name, city or active flag within the caller's scope."""
    fields = req.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=400, detail="No fields supplied to update.")

    conn = get_connection()
    cursor = conn.cursor()
    try:
        branch = _fetch_branch(cursor, branch_id)
        if not branch:
            raise HTTPException(status_code=404, detail="Branch not found.")
        if not can_access_branch(current_user, branch["branch_id"], branch["franchise_id"]):
            raise _Denied("this branch belongs to another franchise.", "BRANCH", branch_id)

        sets, params = [], []
        if fields.get("branchName") is not None:
            new_name = fields["branchName"].strip()
            dup = cursor.execute(
                "SELECT 1 FROM branches WHERE LOWER(branch_name) = ? AND branch_id != ?", (new_name.lower(), branch_id)
            ).fetchone()
            if dup:
                raise HTTPException(status_code=409, detail="A branch with this name already exists.")
            sets.append("branch_name = ?")
            params.append(new_name)
        if fields.get("city") is not None:
            sets.append("city = ?")
            params.append(fields["city"].strip() or None)
        if fields.get("isActive") is not None:
            sets.append("is_active = ?")
            params.append(1 if fields["isActive"] else 0)
        if sets:
            params.append(branch_id)
            cursor.execute(f"UPDATE branches SET {', '.join(sets)} WHERE branch_id = ?", tuple(params))
            # Keep the denormalised branch name on assigned users consistent
            if fields.get("branchName") is not None:
                cursor.execute("UPDATE users SET branch_name = ? WHERE branch_id = ?",
                               (fields["branchName"].strip(), branch_id))
        conn.commit()
        updated = dict(_fetch_branch(cursor, branch_id))
    except _Denied as d:
        conn.rollback()
        conn.close()
        deny(current_user, d.detail, d.resource_type, d.resource_id)
    except HTTPException:
        conn.rollback()
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass

    log_activity("BRANCH_UPDATED", user=current_user, resource_type="BRANCH",
                 resource_id=branch_id, details=",".join(sorted(fields)), ip=client_ip(http_request))
    return {"success": True, "branch": updated}


@router.post("/branches/{branch_id}/assign-manager")
def assign_branch_manager(
    branch_id: int,
    req: AssignManagerRequest,
    http_request: Request = None,
    current_user: dict = Depends(admin_or_owner)
):
    """
    Assign an existing Branch Manager account to a branch.
    The manager must belong to (or be unassigned from) the branch's franchise.
    """
    conn = get_connection()
    cursor = conn.cursor()
    try:
        branch = _fetch_branch(cursor, branch_id)
        if not branch:
            raise HTTPException(status_code=404, detail="Branch not found.")
        if not can_access_branch(current_user, branch["branch_id"], branch["franchise_id"]):
            raise _Denied("this branch belongs to another franchise.", "BRANCH", branch_id)
        if not branch["is_active"]:
            raise HTTPException(status_code=400, detail="Cannot assign a manager to an inactive branch.")

        manager = cursor.execute(
            "SELECT id, full_name, role, is_active, franchise_id FROM users WHERE id = ?", (req.userId,)
        ).fetchone()
        if not manager or normalize_role(manager["role"]) != ROLE_BRANCH_MANAGER or not manager["is_active"]:
            raise HTTPException(status_code=400, detail="userId must reference an active Branch Manager account.")
        if manager["franchise_id"] not in (None, branch["franchise_id"]):
            raise HTTPException(status_code=409, detail="That manager belongs to a different franchise.")

        cursor.execute(
            "UPDATE users SET branch_id = ?, branch_name = ?, franchise_id = ? WHERE id = ?",
            (branch["branch_id"], branch["branch_name"], branch["franchise_id"], req.userId)
        )
        conn.commit()
        updated = dict(_fetch_branch(cursor, branch_id))
        manager_name = manager["full_name"]
        branch_name = branch["branch_name"]
    except _Denied as d:
        conn.rollback()
        conn.close()
        deny(current_user, d.detail, d.resource_type, d.resource_id)
    except HTTPException:
        conn.rollback()
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass

    log_activity("BRANCH_MANAGER_ASSIGNED", user=current_user, resource_type="BRANCH", resource_id=branch_id,
                 details=f"manager userId={req.userId}", ip=client_ip(http_request))
    return {
        "success": True,
        "message": f"{manager_name} is now assigned to {branch_name}.",
        "branch": updated
    }


@router.delete("/branches/{branch_id}")
def delete_branch(
    branch_id: int,
    http_request: Request = None,
    current_user: dict = Depends(admin_or_owner)
):
    """
    Safely delete a branch within the caller's franchise scope ONLY if no dependent
    users, bookings, customers, tasks, or financial records reference it.
    """
    conn = get_connection()
    cursor = conn.cursor()
    try:
        branch = _fetch_branch(cursor, branch_id)
        if not branch:
            raise HTTPException(status_code=404, detail="Branch not found.")
        if not can_access_branch(current_user, branch["branch_id"], branch["franchise_id"]):
            raise _Denied("this branch belongs to another franchise.", "BRANCH", branch_id)

        deps = {
            "users": _safe_count(cursor, "SELECT COUNT(*) FROM users WHERE branch_id = ?", (branch_id,)),
            "bookings": _safe_count(cursor, "SELECT COUNT(*) FROM bookings WHERE branch_id = ?", (branch_id,)),
            "customers": _safe_count(cursor, "SELECT COUNT(*) FROM customers WHERE branch_id = ?", (branch_id,)),
            "tasks": _safe_count(cursor, "SELECT COUNT(*) FROM tasks WHERE branch_id = ?", (branch_id,)),
            "expenses": _safe_count(cursor, "SELECT COUNT(*) FROM finance_expenses WHERE branch_id = ?", (branch_id,)),
        }
        blocking = {k: v for k, v in deps.items() if v > 0}
        if blocking:
            summary = ", ".join(f"{v} {k}" for k, v in blocking.items())
            raise HTTPException(
                status_code=409,
                detail=f"Cannot delete branch '{branch['branch_name']}': dependent records exist ({summary}). Deactivate the branch instead."
            )

        cursor.execute("DELETE FROM branches WHERE branch_id = ?", (branch_id,))
        conn.commit()
    except _Denied as d:
        conn.rollback()
        conn.close()
        deny(current_user, d.detail, d.resource_type, d.resource_id)
    except HTTPException:
        conn.rollback()
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass

    log_activity("BRANCH_DELETED", user=current_user, resource_type="BRANCH",
                 resource_id=branch_id, details=branch["branch_name"], ip=client_ip(http_request))
    return {"success": True, "message": f"Branch '{branch['branch_name']}' deleted."}


# ==============================================================================
# EMAIL INVITATIONS & SMTP STATUS (Super Admin only)
# ==============================================================================

@router.get("/email-status")
def get_email_status(current_user: dict = Depends(admin_only)):
    """Safe SMTP configuration check (never exposes credentials)."""
    return get_smtp_public_status()


@router.post("/email-test-connection")
def run_email_connection_test(
    http_request: Request = None,
    current_user: dict = Depends(admin_only)
):
    """Super Admin-only live SMTP connectivity check (does not send any email or expose secrets)."""
    result = test_smtp_connection()
    log_activity(
        "SMTP_CONNECTION_TEST",
        user=current_user,
        resource_type="EMAIL_SMTP",
        resource_id=result.get("host") or "unconfigured",
        outcome="SUCCESS" if result.get("connected") else "DENIED",
        details=f"status={result.get('status')}",
        ip=client_ip(http_request),
    )
    return result


@router.get("/invitations")
def get_invitations(
    status_filter: Optional[str] = Query("ALL", alias="status"),
    search: Optional[str] = None,
    current_user: dict = Depends(admin_only)
):
    return list_invitations(status_filter=status_filter, search=search)


@router.post("/invitations", status_code=status.HTTP_201_CREATED)
def send_user_invitation(
    req: InvitationCreateRequest,
    http_request: Request = None,
    current_user: dict = Depends(admin_only)
):
    try:
        invitation = create_invitation(
            email=req.email,
            intended_role=req.intendedRole,
            franchise_id=req.franchiseId,
            branch_id=req.branchId,
            actor=current_user,
            notes=req.notes,
            expires_in_hours=req.expiresInHours,
            ip_address=client_ip(http_request),
        )
        smtp_status = get_smtp_public_status()
        is_local = bool(smtp_status.get("isLocalDev"))
        msg = (
            f"Invitation captured locally for {req.email} by Local Development SMTP (not delivered to a real inbox)."
            if is_local
            else f"Invitation accepted by external SMTP server for {req.email}."
        )
        return {
            "success": True,
            "invitation": invitation,
            "smtpMode": smtp_status.get("mode", "real_smtp"),
            "isLocalDev": is_local,
            "message": msg,
        }
    except InvitationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    except EmailConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except EmailDeliveryError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/invitations/{invitation_id}/resend")
def resend_user_invitation(
    invitation_id: int,
    http_request: Request = None,
    current_user: dict = Depends(admin_only)
):
    try:
        invitation = resend_invitation(invitation_id, current_user, ip_address=client_ip(http_request))
        smtp_status = get_smtp_public_status()
        is_local = bool(smtp_status.get("isLocalDev"))
        msg = (
            "Invitation resent to Local Development SMTP capture (not delivered to a real inbox)."
            if is_local
            else "Invitation re-accepted by external SMTP server."
        )
        return {
            "success": True,
            "invitation": invitation,
            "smtpMode": smtp_status.get("mode", "real_smtp"),
            "isLocalDev": is_local,
            "message": msg,
        }
    except InvitationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    except EmailConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except EmailDeliveryError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/invitations/{invitation_id}/cancel")
@router.delete("/invitations/{invitation_id}")
def cancel_user_invitation(
    invitation_id: int,
    http_request: Request = None,
    current_user: dict = Depends(admin_only)
):
    try:
        invitation = cancel_invitation(invitation_id, current_user, ip_address=client_ip(http_request))
        return {"success": True, "invitation": invitation, "message": "Invitation cancelled."}
    except InvitationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


# ==============================================================================
# AUDIT TRAIL (Super Admin only)
# ==============================================================================

@router.get("/activity-logs")
def get_activity_logs(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    action: Optional[str] = None,
    outcome: Optional[str] = None,
    user_id: Optional[int] = Query(None, ge=1),
    search: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    current_user: dict = Depends(admin_only)
):
    """Searchable, filterable UTC audit trail from `activity_logs`."""
    conn = get_connection()
    cursor = conn.cursor()
    where, params = [], []
    if action and action.upper() != "ALL":
        where.append("action = ?")
        params.append(action.strip().upper())
    if outcome and outcome.upper() != "ALL":
        where.append("outcome = ?")
        params.append(outcome.strip().upper())
    if user_id is not None:
        where.append("user_id = ?")
        params.append(user_id)
    if search and search.strip():
        q = f"%{search.strip().lower()}%"
        where.append(
            "(LOWER(COALESCE(user_email, '')) LIKE ? OR LOWER(COALESCE(action, '')) LIKE ? "
            "OR LOWER(COALESCE(details, '')) LIKE ? OR LOWER(COALESCE(resource_id, '')) LIKE ?)"
        )
        params.extend([q, q, q, q])
    if date_from and re.match(r"^\d{4}-\d{2}-\d{2}$", date_from.strip()):
        where.append("created_at >= ?")
        params.append(f"{date_from.strip()} 00:00:00")
    if date_to and re.match(r"^\d{4}-\d{2}-\d{2}$", date_to.strip()):
        where.append("created_at <= ?")
        params.append(f"{date_to.strip()} 23:59:59")

    where_clause = (" WHERE " + " AND ".join(where)) if where else ""
    total_matching = cursor.execute(
        f"SELECT COUNT(*) FROM activity_logs{where_clause}", tuple(params)
    ).fetchone()[0]

    query = (
        "SELECT log_id, created_at, user_id, user_email, role, action, resource_type, resource_id, "
        f"outcome, details, ip_address FROM activity_logs{where_clause} "
        "ORDER BY log_id DESC LIMIT ? OFFSET ?"
    )
    cursor.execute(query, tuple(params) + (limit, offset))
    logs = [dict(r) for r in cursor.fetchall()]

    action_rows = cursor.execute("SELECT DISTINCT action FROM activity_logs ORDER BY action ASC").fetchall()
    available_actions = [r[0] for r in action_rows if r[0]]
    conn.close()
    return {
        "logs": logs,
        "total": len(logs),
        "total_matching": total_matching,
        "available_actions": available_actions,
    }
