"""
TRAVELSPHERE OPS - Module 1 central security layer.

Every protected endpoint authenticates through `authenticate()` / `get_current_user`
and authorizes through `require_roles(...)`. The checks are deliberately fail-closed:
a missing, malformed, forged, expired, revoked or deactivated credential is always
rejected, never silently downgraded or upgraded.

Provides:
  * authenticate / get_current_user   - verify the signed JWT and reload the user from the DB
  * require_roles(*roles)             - FastAPI dependency enforcing the four-role matrix
  * log_activity                      - append-only audit trail (never raises)
  * LoginRateLimiter                  - brute-force throttling for login / registration
  * revoke_token                      - logout invalidation
"""
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException, status

from backend.auth_utils import decode_access_token
from database.db_connection import get_connection

ROLE_SUPER_ADMIN = "Super Admin"
ROLE_FRANCHISE_OWNER = "Franchise Owner"
ROLE_BRANCH_MANAGER = "Branch Manager"
ROLE_STAFF = "Staff"

ROLE_ALIASES = {"Franchise Manager": ROLE_BRANCH_MANAGER}


def normalize_role(role: Optional[str]) -> Optional[str]:
    return ROLE_ALIASES.get(role, role)


# ---------------------------------------------------------------------------
# Legacy demo tokens (OFF by default)
# ---------------------------------------------------------------------------
# Earlier builds accepted any token beginning with "demo_jwt_token_" without a signature,
# which let anyone forge a Super Admin session. That path is now disabled. It can be
# re-enabled ONLY for the older module test suites by setting ALLOW_DEMO_TOKENS=1, and is
# always refused when ENVIRONMENT=production.
_LEGACY_DEMO_CLAIMS = {
    "super_admin": {"userId": 1, "role": ROLE_SUPER_ADMIN, "franchiseId": None, "branchId": None},
    "franchise_owner": {"userId": 2, "role": ROLE_FRANCHISE_OWNER, "franchiseId": 1, "branchId": None},
    "branch_manager": {"userId": 3, "role": ROLE_BRANCH_MANAGER, "franchiseId": 1, "branchId": 1},
    "franchise_manager": {"userId": 3, "role": ROLE_BRANCH_MANAGER, "franchiseId": 1, "branchId": 1},
    "staff": {"userId": 4, "role": ROLE_STAFF, "franchiseId": 1, "branchId": 1},
}


def demo_tokens_enabled() -> bool:
    flag = os.getenv("ALLOW_DEMO_TOKENS", "").strip().lower() in ("1", "true", "yes")
    production = os.getenv("ENVIRONMENT", "development").strip().lower() == "production"
    return flag and not production


def _legacy_demo_claims(token: str) -> Optional[Dict[str, Any]]:
    if not token.startswith("demo_jwt_token_"):
        return None
    suffix = token[len("demo_jwt_token_"):]
    for key, claims in _LEGACY_DEMO_CLAIMS.items():
        if suffix == key or suffix.startswith(key + "_"):
            return dict(claims, email=None, name=None, branchName=None, jti=None)
    return None


# ---------------------------------------------------------------------------
# Audit logging
# ---------------------------------------------------------------------------
def log_activity(
    action: str,
    *,
    user: Optional[Dict[str, Any]] = None,
    user_id: Optional[int] = None,
    email: Optional[str] = None,
    role: Optional[str] = None,
    resource_type: Optional[str] = None,
    resource_id: Any = None,
    outcome: str = "SUCCESS",
    details: Optional[str] = None,
    ip: Optional[str] = None,
) -> None:
    """Record a security-relevant event. Never raises and never stores secrets."""
    try:
        if user:
            user_id = user_id if user_id is not None else user.get("userId")
            email = email or user.get("email") or user.get("sub")
            role = role or user.get("role")
        conn = get_connection()
        conn.execute(
            """
            INSERT INTO activity_logs
                (created_at, user_id, user_email, role, action, resource_type,
                 resource_id, outcome, details, ip_address)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                user_id,
                email,
                role,
                action,
                resource_type,
                str(resource_id) if resource_id is not None else None,
                outcome,
                (details or "")[:500] or None,
                ip,
            ),
        )
        conn.commit()
        conn.close()
    except Exception as exc:  # pragma: no cover - logging must never break a request
        print(f"[AUDIT] Failed to record activity '{action}': {exc}")


def client_ip(request: Any) -> Optional[str]:
    try:
        return request.client.host if request is not None and request.client else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Token revocation (logout)
# ---------------------------------------------------------------------------
def revoke_token(jti: Optional[str], user_id: Optional[int], exp: Optional[int]) -> None:
    if not jti:
        return
    expires_at = None
    if exp:
        expires_at = datetime.fromtimestamp(int(exp), tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO revoked_tokens (jti, user_id, revoked_at, expires_at) VALUES (?, ?, ?, ?)",
        (jti, user_id, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), expires_at),
    )
    # Housekeeping: tokens past their natural expiry no longer need a blacklist entry.
    conn.execute(
        "DELETE FROM revoked_tokens WHERE expires_at IS NOT NULL AND expires_at < ?",
        (datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),),
    )
    conn.commit()
    conn.close()


def _is_revoked(jti: str) -> bool:
    conn = get_connection()
    try:
        row = conn.execute("SELECT 1 FROM revoked_tokens WHERE jti = ?", (jti,)).fetchone()
        return row is not None
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def authenticate(authorization: Optional[str]) -> Dict[str, Any]:
    """
    Validate the Authorization header and return the user's CURRENT claims.

    Role, franchise and branch come from the database row, not from the token, so a
    demoted, moved or deactivated user loses access immediately instead of when the
    token expires.
    """
    if not authorization:
        raise _unauthorized("Authentication token required. Please sign in.")

    parts = authorization.split(" ")
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        raise _unauthorized("Invalid authorization token format.")
    token = parts[1]

    if demo_tokens_enabled():
        legacy = _legacy_demo_claims(token)
        if legacy:
            return legacy

    payload = decode_access_token(token)
    if not payload:
        raise _unauthorized("Session expired or invalid token.")

    jti = payload.get("jti")
    if jti and _is_revoked(jti):
        raise _unauthorized("This session has been signed out. Please sign in again.")

    user_id = payload.get("userId")
    if user_id is None:
        raise _unauthorized("Session expired or invalid token.")

    conn = get_connection()
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        ev_expr = "COALESCE(email_verified, 1) AS email_verified" if "email_verified" in cols else "1 AS email_verified"
        row = conn.execute(
            f"""
            SELECT id, email, full_name, role, franchise_id, branch_id, branch_name, is_active,
                   {ev_expr}
            FROM users WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise _unauthorized("Session expired or invalid token.")
    if not row["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Please contact your administrator.",
        )
    if not row["email_verified"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your email address has not been verified yet.",
        )

    return {
        "userId": row["id"],
        "email": row["email"],
        "sub": row["email"],
        "name": row["full_name"],
        "role": normalize_role(row["role"]),
        "franchiseId": row["franchise_id"],
        "branchId": row["branch_id"],
        "branchName": row["branch_name"],
        "jti": jti,
        "exp": payload.get("exp"),
    }


def get_current_user(authorization: Optional[str] = Header(None)) -> Dict[str, Any]:
    """FastAPI dependency: the authenticated user or a 401/403."""
    return authenticate(authorization)


def require_roles(*roles: str):
    """
    FastAPI dependency factory. Usage:

        @router.get("/x")
        def handler(user = Depends(require_roles("Super Admin", "Franchise Owner"))): ...

    Denials are written to the audit log (A09 - security logging).
    """
    allowed = {normalize_role(r) for r in roles}

    def dependency(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if user.get("role") not in allowed:
            log_activity(
                "ACCESS_DENIED",
                user=user,
                outcome="DENIED",
                details=f"Role '{user.get('role')}' attempted an operation restricted to: {', '.join(sorted(allowed))}",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: your role is not authorized to perform this operation.",
            )
        return user

    return dependency


# ---------------------------------------------------------------------------
# Scope helpers (object-level authorization)
# ---------------------------------------------------------------------------
def deny(user: Dict[str, Any], detail: str, resource_type: Optional[str] = None, resource_id: Any = None):
    """Log and raise a 403 for an object-level (franchise/branch) violation."""
    log_activity(
        "ACCESS_DENIED",
        user=user,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome="DENIED",
        details=detail,
    )
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Access Denied: {detail}")


def can_access_franchise(user: Dict[str, Any], franchise_id: Optional[int]) -> bool:
    role = user.get("role")
    if role == ROLE_SUPER_ADMIN:
        return True
    if role in (ROLE_FRANCHISE_OWNER, ROLE_BRANCH_MANAGER, ROLE_STAFF):
        return franchise_id is not None and franchise_id == user.get("franchiseId")
    return False


def can_access_branch(user: Dict[str, Any], branch_id: Optional[int], branch_franchise_id: Optional[int]) -> bool:
    role = user.get("role")
    if role == ROLE_SUPER_ADMIN:
        return True
    if role == ROLE_FRANCHISE_OWNER:
        return branch_franchise_id is not None and branch_franchise_id == user.get("franchiseId")
    if role in (ROLE_BRANCH_MANAGER, ROLE_STAFF):
        return branch_id is not None and branch_id == user.get("branchId")
    return False


# ---------------------------------------------------------------------------
# Brute-force protection
# ---------------------------------------------------------------------------
class LoginRateLimiter:
    """
    Sliding-window failure counter with temporary lockout.

    In-memory by design (single-process prototype). Keys are per e-mail and per IP so a
    single account cannot be guessed at and one address cannot spray many accounts.
    """

    def __init__(self, max_attempts: int = 5, window_seconds: int = 300, lockout_seconds: int = 300,
                 now=time.monotonic):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.lockout_seconds = lockout_seconds
        self._now = now
        self._failures: Dict[str, list] = {}
        self._locked_until: Dict[str, float] = {}
        self._lock = threading.Lock()

    def retry_after(self, *keys: Optional[str]) -> int:
        """Seconds the caller must wait (0 means allowed)."""
        now = self._now()
        remaining = 0.0
        with self._lock:
            for key in keys:
                if not key:
                    continue
                until = self._locked_until.get(key)
                if until is not None:
                    if until > now:
                        remaining = max(remaining, until - now)
                    else:
                        self._locked_until.pop(key, None)
                        self._failures.pop(key, None)
        return int(remaining) + 1 if remaining > 0 else 0

    def record_failure(self, *keys: Optional[str]) -> None:
        now = self._now()
        with self._lock:
            for key in keys:
                if not key:
                    continue
                attempts = [t for t in self._failures.get(key, []) if now - t <= self.window_seconds]
                attempts.append(now)
                self._failures[key] = attempts
                limit = self.max_attempts * (4 if key.startswith("ip:") else 1)
                if len(attempts) >= limit:
                    self._locked_until[key] = now + self.lockout_seconds

    def reset(self, *keys: Optional[str]) -> None:
        with self._lock:
            for key in keys:
                if key:
                    self._failures.pop(key, None)
                    self._locked_until.pop(key, None)

    def clear_all(self) -> None:
        with self._lock:
            self._failures.clear()
            self._locked_until.clear()


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


login_limiter = LoginRateLimiter(
    max_attempts=_int_env("LOGIN_MAX_ATTEMPTS", 5),
    window_seconds=_int_env("LOGIN_LOCKOUT_SECONDS", 300),
    lockout_seconds=_int_env("LOGIN_LOCKOUT_SECONDS", 300),
)
registration_limiter = LoginRateLimiter(max_attempts=10, window_seconds=3600, lockout_seconds=3600)
