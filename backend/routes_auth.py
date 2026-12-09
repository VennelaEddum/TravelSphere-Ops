import re
import random
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, status, Depends, Request
from database.db_connection import get_connection
from backend.auth_utils import hash_password, verify_password, create_access_token
from backend.security import (
    get_current_user, revoke_token, log_activity, client_ip,
    login_limiter, registration_limiter
)
from backend.schemas import RegisterRequest, LoginRequest, LoginResponse, RegistrationResponse, UserResponse
from backend.services.notification_service import NotificationService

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
    submitted_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
        INSERT INTO registration_requests (
            reference_id, full_name, email, phone, account_type,
            org_name, branch_name, location, license_type, auth_code,
            password_hash, status, submitted_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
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
        submitted_time
    ))
    new_reg_id = cursor.lastrowid
    conn.commit()
    conn.close()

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
        status="Pending Approval",
        referenceId=ref_id,
        submittedAt=submitted_time,
        message="Your registration request has been submitted successfully and is awaiting Head Office review and approval."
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
    cursor.execute("""
        SELECT u.id, u.email, u.password_hash, u.full_name, u.role, u.title,
               u.branch_id, u.branch_name, u.franchise_id, u.city, u.is_active,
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
                franchiseId=user_record["franchise_id"],
                franchiseName=user_record["franchise_name"],
                branchId=user_record["branch_id"],
                branchName=user_record["branch_name"] or "All Branches",
                city=user_record["city"] or "India",
                assignedModules=assigned_mods
            ),
            isDemo=email_clean.endswith("@travelsphere.demo")
        )

    # 2. Not an approved user. If the applicant proves they own a pending/rejected
    #    registration (correct password), tell them its status. Anyone else gets the
    #    same generic error, so e-mail addresses cannot be probed.
    cursor.execute("""
        SELECT reference_id, status, password_hash
        FROM registration_requests
        WHERE LOWER(email) = ?
        ORDER BY id DESC LIMIT 1
    """, (email_clean,))
    reg_record = cursor.fetchone()
    conn.close()

    if reg_record and not user_record and verify_password(request.password, reg_record["password_hash"]):
        if reg_record["status"] == "PENDING":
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
    """Return the authenticated user's current profile and scope."""
    return {
        "id": current_user["userId"],
        "email": current_user.get("email"),
        "name": current_user.get("name"),
        "role": current_user["role"],
        "franchiseId": current_user.get("franchiseId"),
        "branchId": current_user.get("branchId"),
        "branchName": current_user.get("branchName"),
        "assignedModules": ROLE_MODULES.get(current_user["role"], ROLE_MODULES["Staff"])
    }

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
