import os
import re
import random
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, status, Depends, Request, Query
from database.db_connection import get_connection
from backend.auth_utils import hash_password, verify_password, create_access_token
from backend.security import (
    get_current_user, revoke_token, log_activity, client_ip,
    login_limiter, registration_limiter
)
from backend.schemas import (
    RegisterRequest, LoginRequest, LoginResponse, RegistrationResponse, UserResponse,
    OTPVerifyRequest, OTPResendRequest, ProfileUpdateRequest,
    InvitationTokenRequest, InvitationVerifyOtpRequest, InvitationAcceptRequest
)
from backend.services.notification_service import NotificationService
from backend.services.email_service import EmailConfigurationError, EmailDeliveryError
from backend.services.otp_service import OTPError, issue_and_send_otp, verify_otp
from backend.services.invitation_service import (
    InvitationError, preview_invitation_by_token, send_invitation_otp,
    verify_invitation_otp, accept_invitation
)

router = APIRouter(prefix="/auth", tags=["Authentication & Registration"])

# Assigned navigation modules based on the four roles
ROLE_MODULES = {
    "Super Admin": [
        "dashboard", "franchise-management", "finance-performance",
        "booking-resources", "workforce", "customer-marketing",
        "franchise-intelligence", "ai-assistant", "notifications"
    ],
    "Franchise Owner": [
        "dashboard", "franchise-management", "finance-performance",
        "booking-resources", "workforce", "customer-marketing",
        "franchise-intelligence", "ai-assistant", "notifications"
    ],
    "Branch Manager": [
        "dashboard", "booking-resources", "workforce",
        "customer-marketing", "ai-assistant", "notifications"
    ],
    "Staff": [
        "dashboard", "booking-resources", "workforce",
        "customer-marketing", "ai-assistant", "notifications"
    ]
}

# NOTE: the former in-memory DEMO_ACCOUNTS fallback (plaintext passwords + unsigned tokens)
# was removed. The four demo accounts are real rows in the `users` table (bcrypt hashed) and
# sign in through the normal path, receiving a properly signed JWT.

_DUMMY_HASH = None

def _burn_password_check(password: str) -> None:
    """Spend the same time as a real bcrypt check so unknown e-mails are not detectable by timing."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("travelsphere-timing-equaliser")
    verify_password(password, _DUMMY_HASH)

@router.post("/register", response_model=RegistrationResponse, status_code=status.HTTP_201_CREATED)
def register(request: RegisterRequest, http_request: Request = None):
    ip = client_ip(http_request)
    ip_key = f"ip:{ip}" if ip else None
    wait = registration_limiter.retry_after(ip_key)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many registration attempts. Please try again later.",
            headers={"Retry-After": str(wait)}
        )
    registration_limiter.record_failure(ip_key)

    # 1. Reject Super Admin or Staff registration attempt from public form
    normalized_account_type = request.accountType.strip()
    if normalized_account_type.lower() in ["super admin", "superadmin", "head office", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin accounts cannot be created via public registration. Contact Head Office administration."
        )

    if normalized_account_type.lower() == "staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff accounts cannot be self-registered publicly. Staff accounts must be created or invited by an authorized Super Admin, Franchise Owner, or Branch Manager."
        )

    # Normalize role name
    if normalized_account_type in ["Franchise Manager", "Branch Manager"]:
        normalized_account_type = "Branch Manager"
    elif normalized_account_type != "Franchise Owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid account type. Only 'Franchise Owner' and 'Branch Manager' public registrations are permitted."
        )

    # 2. Password complexity validation (min 8 chars, 1 uppercase, 1 lowercase, 1 digit)
    pwd = request.password
    if len(pwd) < 8 or not re.search(r"[a-z]", pwd) or not re.search(r"[A-Z]", pwd) or not re.search(r"\d", pwd):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters long and contain at least one uppercase letter, one lowercase letter, and one number."
        )

    conn = get_connection()
    cursor = conn.cursor()

    email_clean = request.email.lower().strip()

    # 3. Check if email already registered and active in `users`
    cursor.execute("SELECT id, role FROM users WHERE LOWER(email) = ?", (email_clean,))
    existing_user = cursor.fetchone()
    if existing_user:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists. Please sign in or use another email."
        )

    # 4. Check if email already has a PENDING registration request
    cursor.execute("SELECT id, reference_id, status FROM registration_requests WHERE LOWER(email) = ?", (email_clean,))
    existing_req = cursor.fetchone()
    if existing_req:
        if existing_req["status"] == "PENDING":
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A registration request for this email is already awaiting Head Office approval (Reference: {existing_req['reference_id']})."
            )
        elif existing_req["status"] == "APPROVED":
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Your registration request was previously approved. Please sign in with your credentials."
            )

    # 5. Role-specific validation
    if normalized_account_type == "Branch Manager":
        if not request.branchName or not request.branchName.strip():
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Associated Franchise Branch is required for Branch Manager registration."
            )
        if not request.authCode or not request.authCode.strip():
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Branch Manager Invitation or Authorization Reference Code is required."
            )
        
        # Verify invitation code
        code_input = request.authCode.strip().upper()
        cursor.execute("SELECT * FROM invitation_codes WHERE UPPER(code) = ? AND is_active = 1", (code_input,))
        invitation = cursor.fetchone()
        if not invitation:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid or expired invitation reference code '{request.authCode.strip()}'. Contact your Franchise Owner or Head Office."
            )
        inv_branch = (invitation["branch_name"] or "").strip().lower()
        if inv_branch not in ("all", "hq") and inv_branch not in request.branchName.strip().lower():
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This invitation code was not issued for the selected branch."
            )
    elif normalized_account_type == "Franchise Owner":
        if not request.orgName or not request.orgName.strip():
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Business or Organization Name is required for Franchise Owner registration."
            )
        if not request.branchName or not request.branchName.strip():
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Proposed Franchise / Branch Name is required for Franchise Owner registration."
            )

    # 6. Generate unique reference ID
    current_year = datetime.now(timezone.utc).year
    while True:
        ref_id = f"REG-{current_year}-{random.randint(1000, 9999)}"
        cursor.execute("SELECT id FROM registration_requests WHERE reference_id = ?", (ref_id,))
        if not cursor.fetchone():
            break

    # 7. Hash password securely
    hashed_pwd = hash_password(request.password)

    # 8. Insert registration request with status PENDING
    require_otp = (
        bool(request.verifyWithOtp)
        or os.getenv("ENVIRONMENT", "development").strip().lower() == "production"
        or os.getenv("REQUIRE_EMAIL_OTP", "").strip().lower() in ("1", "true", "yes")
    )
    submitted_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
        INSERT INTO registration_requests (
            reference_id, full_name, email, phone, account_type,
            org_name, branch_name, location, license_type, auth_code,
            password_hash, status, submitted_at, email_verified, otp_required
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?, 0, ?)
    """, (
        ref_id,
        request.fullName.strip(),
        email_clean,
        request.phone.strip(),
        normalized_account_type,
        request.orgName.strip() if request.orgName else None,
        request.branchName.strip() if request.branchName else "Primary Branch",
        request.location.strip() if request.location else "India",
        request.licenseType.strip() if request.licenseType else "Standard Unit Franchise",
        request.authCode.strip() if request.authCode else None,
        hashed_pwd,
        submitted_time,
        1 if require_otp else 0
    ))
    new_reg_id = cursor.lastrowid
    conn.commit()
    conn.close()

    otp_info = None
    if require_otp:
        try:
            otp_info = issue_and_send_otp(
                email=email_clean,
                purpose="REGISTRATION",
                recipient_name=request.fullName.strip(),
                registration_ref=ref_id,
                ip_address=ip,
            )
        except (EmailConfigurationError, EmailDeliveryError, OTPError) as exc:
            # Roll back un-emailed registration so we never pretend verification email succeeded
            cleanup = get_connection()
            cleanup.execute("DELETE FROM registration_requests WHERE reference_id = ?", (ref_id,))
            cleanup.commit()
            cleanup.close()
            if isinstance(exc, EmailConfigurationError):
                raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
            if isinstance(exc, EmailDeliveryError):
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
            raise HTTPException(
                status_code=exc.status_code,
                detail=exc.message,
                headers={"Retry-After": str(exc.retry_after)} if exc.retry_after else None,
            )

    log_activity(
        "REGISTRATION_SUBMITTED", email=email_clean, role=normalized_account_type,
        resource_type="REGISTRATION", resource_id=ref_id, ip=ip
    )

    # Module 2 Partner Registration Event: notify Super Admin
    try:
        NotificationService.send_to_super_admin(
            title=f"New Partner Application: {ref_id} ({request.fullName.strip()})",
            message=f"A new partner registration application ({ref_id}) was submitted for role '{normalized_account_type}' by {request.fullName.strip()} ({email_clean}). Awaiting review and approval.",
            category="Administrative",
            priority="High",
            action_route="/franchise-management",
            related_record_type="REGISTRATION",
            related_record_id=new_reg_id,
            idempotency_key=f"reg_submitted_{ref_id}"
        )
    except Exception as e:
        print(f"[AUTH] Failed to dispatch registration notification to Super Admin: {e}")

    return RegistrationResponse(
        success=True,
        status="Email Verification Required" if require_otp else "Pending Approval",
        referenceId=ref_id,
        submittedAt=submitted_time,
        email=email_clean,
        emailVerificationRequired=require_otp,
        emailVerified=False,
        otpExpiresAt=otp_info.get("expiresAt") if otp_info else None,
        resendCooldownSeconds=otp_info.get("resendCooldownSeconds") if otp_info else None,
        message=(
            "Registration created. Please enter the 6-digit verification code sent to your email to verify your address."
            if require_otp
            else "Your registration request has been submitted successfully and is awaiting Head Office review and approval."
        )
    )

@router.post("/login", response_model=LoginResponse)
def login(request: LoginRequest, http_request: Request = None):
    email_clean = request.email.lower().strip()
    ip = client_ip(http_request)
    limiter_keys = (f"email:{email_clean}", f"ip:{ip}" if ip else None)

    # 0. Brute-force protection (OWASP A07)
    wait = login_limiter.retry_after(*limiter_keys)
    if wait:
        log_activity("LOGIN_THROTTLED", email=email_clean, outcome="DENIED",
                     details=f"Locked out for {wait}s after repeated failures", ip=ip)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed sign-in attempts. Please try again in {wait} seconds.",
            headers={"Retry-After": str(wait)}
        )

    conn = get_connection()
    cursor = conn.cursor()

    # 1. Approved account in `users`
    user_cols = {r[1] for r in cursor.execute("PRAGMA table_info(users)").fetchall()}
    ev_user_expr = "COALESCE(u.email_verified, 1) AS email_verified" if "email_verified" in user_cols else "1 AS email_verified"
    cursor.execute(f"""
        SELECT u.id, u.email, u.password_hash, u.full_name, u.phone, u.role, u.title,
               u.branch_id, u.branch_name, u.franchise_id, u.city, u.is_active,
               {ev_user_expr},
               f.franchise_name
        FROM users u
        LEFT JOIN franchises f ON u.franchise_id = f.franchise_id
        WHERE LOWER(u.email) = ?
    """, (email_clean,))
    user_record = cursor.fetchone()

    if user_record:
        password_ok = verify_password(request.password, user_record["password_hash"])
    else:
        _burn_password_check(request.password)
        password_ok = False

    if user_record and password_ok:
        conn.close()
        # Credentials are correct, so it is safe to explain account state.
        if not user_record["email_verified"]:
            log_activity("LOGIN_FAILED", user_id=user_record["id"], email=email_clean, role=user_record["role"],
                         outcome="DENIED", details="Email not verified", ip=ip)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your email address has not been verified yet. Please complete OTP verification first."
            )
        if not user_record["is_active"]:
            log_activity("LOGIN_FAILED", user_id=user_record["id"], email=email_clean, role=user_record["role"],
                         outcome="DENIED", details="Account deactivated", ip=ip)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account has been deactivated. Please contact your administrator."
            )

        role = user_record["role"]
        if role == "Franchise Manager":
            role = "Branch Manager"

        token_payload = {
            "sub": user_record["email"],
            "userId": user_record["id"],
            "role": role,
            "franchiseId": user_record["franchise_id"],
            "branchId": user_record["branch_id"],
            "branchName": user_record["branch_name"]
        }
        token = create_access_token(token_payload)
        assigned_mods = ROLE_MODULES.get(role, ROLE_MODULES["Staff"])

        login_limiter.reset(*limiter_keys)
        log_activity("LOGIN_SUCCESS", user_id=user_record["id"], email=user_record["email"], role=role, ip=ip)

        return LoginResponse(
            success=True,
            token=token,
            user=UserResponse(
                id=user_record["id"],
                email=user_record["email"],
                name=user_record["full_name"],
                role=role,
                title=user_record["title"] or f"{role} - {user_record['branch_name'] or 'HQ'}",
                phone=user_record["phone"],
                franchiseId=user_record["franchise_id"],
                franchiseName=user_record["franchise_name"],
                branchId=user_record["branch_id"],
                branchName=user_record["branch_name"] or "All Branches",
                city=user_record["city"] or "India",
                emailVerified=bool(user_record["email_verified"]),
                assignedModules=assigned_mods
            ),
            isDemo=email_clean.endswith("@travelsphere.demo")
        )

    # 2. Not an approved user. If the applicant proves they own a pending/rejected
    #    registration (correct password), tell them its status. Anyone else gets the
    #    same generic error, so e-mail addresses cannot be probed.
    reg_cols = {r[1] for r in cursor.execute("PRAGMA table_info(registration_requests)").fetchall()}
    ev_reg_expr = "COALESCE(email_verified, 0) AS email_verified" if "email_verified" in reg_cols else "0 AS email_verified"
    otp_reg_expr = "COALESCE(otp_required, 0) AS otp_required" if "otp_required" in reg_cols else "0 AS otp_required"
    cursor.execute(f"""
        SELECT reference_id, status, password_hash,
               {ev_reg_expr},
               {otp_reg_expr}
        FROM registration_requests
        WHERE LOWER(email) = ?
        ORDER BY id DESC LIMIT 1
    """, (email_clean,))
    reg_record = cursor.fetchone()
    conn.close()

    if reg_record and not user_record and verify_password(request.password, reg_record["password_hash"]):
        if reg_record["status"] == "PENDING":
            if reg_record["otp_required"] and not reg_record["email_verified"]:
                log_activity("LOGIN_BLOCKED_UNVERIFIED", email=email_clean, outcome="DENIED",
                             resource_type="REGISTRATION", resource_id=reg_record["reference_id"], ip=ip)
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Please verify your email address with the 6-digit OTP sent to you before signing in (Reference: {reg_record['reference_id']})."
                )
            log_activity("LOGIN_BLOCKED_PENDING", email=email_clean, outcome="DENIED",
                         resource_type="REGISTRATION", resource_id=reg_record["reference_id"], ip=ip)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your registration request ({reg_record['reference_id']}) is currently awaiting Super Admin review. You will be able to log in once your account is authorized."
            )
        if reg_record["status"] == "REJECTED":
            log_activity("LOGIN_BLOCKED_REJECTED", email=email_clean, outcome="DENIED",
                         resource_type="REGISTRATION", resource_id=reg_record["reference_id"], ip=ip)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your registration application ({reg_record['reference_id']}) was rejected by Head Office administration. Please contact support."
            )

    login_limiter.record_failure(*limiter_keys)
    log_activity("LOGIN_FAILED", email=email_clean, outcome="DENIED", details="Invalid credentials", ip=ip)
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid email or password. Please verify your credentials."
    )

@router.post("/logout")
def logout(http_request: Request = None, current_user: dict = Depends(get_current_user)):
    """Invalidate the caller's token server-side so it cannot be replayed after sign-out."""
    revoke_token(current_user.get("jti"), current_user.get("userId"), current_user.get("exp"))
    log_activity("LOGOUT", user=current_user, ip=client_ip(http_request))
    return {"success": True, "message": "You have been signed out."}

@router.get("/me")
def get_me(current_user: dict = Depends(get_current_user)):
    """Return the authenticated user's current profile and scope reloaded from database."""
    conn = get_connection()
    row = conn.execute("""
        SELECT u.id, u.email, u.full_name, u.phone, u.role, u.title,
               u.franchise_id, f.franchise_name, u.branch_id, u.branch_name,
               u.city, COALESCE(u.email_verified, 1) AS email_verified, u.created_at
        FROM users u
        LEFT JOIN franchises f ON u.franchise_id = f.franchise_id
        WHERE u.id = ?
    """, (current_user["userId"],)).fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    role = current_user["role"]
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["full_name"],
        "phone": row["phone"],
        "role": role,
        "title": row["title"] or f"{role} - {row['branch_name'] or 'HQ'}",
        "franchiseId": row["franchise_id"],
        "franchiseName": row["franchise_name"],
        "branchId": row["branch_id"],
        "branchName": row["branch_name"] or "All Branches",
        "city": row["city"] or "India",
        "emailVerified": bool(row["email_verified"]),
        "createdAt": row["created_at"],
        "assignedModules": ROLE_MODULES.get(role, ROLE_MODULES["Staff"])
    }


@router.put("/profile")
def update_my_profile(
    req: ProfileUpdateRequest,
    http_request: Request = None,
    current_user: dict = Depends(get_current_user)
):
    """
    Allow an authenticated user to update permitted personal details only.
    Role, franchise, branch, and approval/activation status cannot be modified here.
    """
    fields = req.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=400, detail="No profile fields supplied to update.")

    col_map = {"fullName": "full_name", "phone": "phone", "title": "title", "city": "city"}
    sets, params = [], []
    for key, col in col_map.items():
        if key in fields and fields[key] is not None:
            sets.append(f"{col} = ?")
            params.append(fields[key].strip())

    if not sets:
        raise HTTPException(status_code=400, detail="No valid profile fields supplied.")

    conn = get_connection()
    try:
        params.append(current_user["userId"])
        conn.execute(f"UPDATE users SET {', '.join(sets)} WHERE id = ?", tuple(params))
        conn.commit()
    finally:
        conn.close()

    log_activity(
        "PROFILE_UPDATED",
        user=current_user,
        resource_type="USER",
        resource_id=current_user["userId"],
        details=",".join(sorted(fields)),
        ip=client_ip(http_request),
    )

    updated = get_me(current_user)
    return {"success": True, "message": "Profile updated successfully.", "user": updated}


@router.post("/otp/verify")
@router.post("/verify-otp")
def verify_registration_otp(req: OTPVerifyRequest, http_request: Request = None):
    """Verify email OTP for a pending registration request."""
    ip = client_ip(http_request)
    conn = get_connection()
    cursor = conn.cursor()
    query = "SELECT id, reference_id, email, status, COALESCE(email_verified, 0) AS email_verified FROM registration_requests WHERE LOWER(email) = ?"
    params = [req.email]
    if req.referenceId:
        query += " AND reference_id = ?"
        params.append(req.referenceId)
    query += " ORDER BY id DESC LIMIT 1"
    reg = cursor.execute(query, tuple(params)).fetchone()
    conn.close()

    if not reg:
        raise HTTPException(status_code=400, detail="Verification request is invalid or expired.")
    if reg["status"] == "REJECTED":
        raise HTTPException(status_code=403, detail="This registration application has already been rejected.")

    try:
        result = verify_otp(
            email=req.email,
            purpose="REGISTRATION",
            otp_code=req.otp,
            registration_ref=reg["reference_id"],
            ip_address=ip,
        )
    except OTPError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
            headers={"Retry-After": str(exc.retry_after)} if exc.retry_after else None,
        )

    conn = get_connection()
    conn.execute(
        "UPDATE registration_requests SET email_verified = 1, email_verified_at = ? WHERE id = ?",
        (result["verifiedAt"], reg["id"]),
    )
    conn.execute(
        "UPDATE users SET email_verified = 1, email_verified_at = ? WHERE LOWER(email) = ?",
        (result["verifiedAt"], req.email),
    )
    conn.commit()
    conn.close()

    return {
        "success": True,
        "verified": True,
        "email": req.email,
        "referenceId": reg["reference_id"],
        "verifiedAt": result["verifiedAt"],
        "status": "Pending Approval" if reg["status"] == "PENDING" else reg["status"],
        "message": "Email verified successfully. Your account is now pending Super Admin approval."
    }


@router.post("/otp/resend")
@router.post("/resend-otp")
def resend_registration_otp(req: OTPResendRequest, http_request: Request = None):
    """Invalidate previous OTPs and issue a fresh 6-digit OTP subject to cooldown and hourly limits."""
    ip = client_ip(http_request)
    conn = get_connection()
    query = "SELECT reference_id, full_name, status, COALESCE(email_verified, 0) AS email_verified FROM registration_requests WHERE LOWER(email) = ?"
    params = [req.email]
    if req.referenceId:
        query += " AND reference_id = ?"
        params.append(req.referenceId)
    query += " ORDER BY id DESC LIMIT 1"
    reg = conn.execute(query, tuple(params)).fetchone()
    conn.close()

    if not reg:
        raise HTTPException(status_code=404, detail="No pending verification found for this email.")
    if reg["status"] == "REJECTED":
        raise HTTPException(status_code=403, detail="Rejected registrations cannot request verification codes.")
    if reg["email_verified"]:
        raise HTTPException(status_code=400, detail="This email address is already verified.")

    try:
        info = issue_and_send_otp(
            email=req.email,
            purpose="REGISTRATION",
            recipient_name=reg["full_name"],
            registration_ref=reg["reference_id"],
            ip_address=ip,
            is_resend=True,
        )
    except EmailConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except EmailDeliveryError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except OTPError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
            headers={"Retry-After": str(exc.retry_after)} if exc.retry_after else None,
        )

    return {
        "success": True,
        "message": f"A new 6-digit verification code has been sent to {req.email}.",
        "referenceId": reg["reference_id"],
        "expiresAt": info["expiresAt"],
        "expiryMinutes": info["expiryMinutes"],
        "resendCooldownSeconds": info["resendCooldownSeconds"],
    }


@router.get("/registration-status")
def get_registration_status(
    referenceId: str = Query(..., min_length=4),
    email: str = Query(..., min_length=5),
):
    """Status lookup requiring both referenceId and email to avoid enumeration."""
    conn = get_connection()
    row = conn.execute(
        """
        SELECT reference_id, full_name, email, account_type, branch_name, status,
               COALESCE(email_verified, 0) AS email_verified, submitted_at, reviewed_at
        FROM registration_requests
        WHERE reference_id = ? AND LOWER(email) = ?
        """,
        (referenceId.strip(), email.strip().lower()),
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Matching registration record was not found.")
    return {
        "referenceId": row["reference_id"],
        "fullName": row["full_name"],
        "email": row["email"],
        "accountType": row["account_type"],
        "branchName": row["branch_name"],
        "status": row["status"],
        "emailVerified": bool(row["email_verified"]),
        "submittedAt": row["submitted_at"],
        "reviewedAt": row["reviewed_at"],
    }


@router.get("/invitations/preview")
def preview_invitation(token: str = Query(..., min_length=10)):
    """Public invitation metadata preview without mutating state or exposing admin notes."""
    try:
        return preview_invitation_by_token(token)
    except InvitationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.post("/invitations/send-otp")
def request_invite_otp(req: InvitationTokenRequest, http_request: Request = None):
    try:
        info = send_invitation_otp(req.token, ip_address=client_ip(http_request), is_resend=False)
        return {"success": True, **info}
    except InvitationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    except EmailConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except EmailDeliveryError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except OTPError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
            headers={"Retry-After": str(exc.retry_after)} if exc.retry_after else None,
        )


@router.post("/invitations/resend-otp")
def resend_invite_otp(req: InvitationTokenRequest, http_request: Request = None):
    try:
        info = send_invitation_otp(req.token, ip_address=client_ip(http_request), is_resend=True)
        return {"success": True, **info}
    except InvitationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    except EmailConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except EmailDeliveryError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except OTPError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
            headers={"Retry-After": str(exc.retry_after)} if exc.retry_after else None,
        )


@router.post("/invitations/verify-otp")
def verify_invite_otp(req: InvitationVerifyOtpRequest, http_request: Request = None):
    try:
        info = verify_invitation_otp(req.token, req.otp, ip_address=client_ip(http_request))
        return {"success": True, **info}
    except InvitationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    except OTPError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
            headers={"Retry-After": str(exc.retry_after)} if exc.retry_after else None,
        )


@router.post("/invitations/accept")
def accept_invite(req: InvitationAcceptRequest, http_request: Request = None):
    try:
        return accept_invitation(
            token=req.token,
            full_name=req.fullName,
            phone=req.phone,
            password=req.password,
            ip_address=client_ip(http_request),
        )
    except InvitationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

@router.get("/branches")
def get_available_branches():
    """
    Public list of active branches and franchises for the registration form.

    Invitation codes are deliberately NOT returned: they are the authorization secret for
    Branch Manager sign-up and must be issued out-of-band by the Franchise Owner / Head Office.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT b.branch_id, b.branch_name, b.city, b.is_active, b.franchise_id, f.franchise_name
        FROM branches b
        LEFT JOIN franchises f ON b.franchise_id = f.franchise_id
        WHERE b.is_active = 1
    """)
    branches = [dict(row) for row in cursor.fetchall()]

    cursor.execute("SELECT franchise_id, franchise_name, headquarters, status FROM franchises WHERE status = 'Active'")
    franchises = [dict(row) for row in cursor.fetchall()]
    conn.close()

    return {
        "branches": branches,
        "franchises": franchises
    }
