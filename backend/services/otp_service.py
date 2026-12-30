"""
TRAVELSPHERE OPS - Module 1 Email OTP Service
Generates cryptographically secure 6-digit OTPs, stores only salted PBKDF2-HMAC-SHA256
hashes in SQLite, enforces single-use, expiry, prior-OTP invalidation on resend,
attempt lockout, resend cooldown, hourly resend rate limits, and audit logging.
"""

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from database.db_connection import get_connection
from backend.security import log_activity
from backend.services.email_service import render_otp_email, send_email


class OTPError(Exception):
    def __init__(self, message: str, status_code: int = 400, retry_after: Optional[int] = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.retry_after = retry_after


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt_dt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _parse_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(val[:19], fmt[:17] if "T" not in fmt else fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(val.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _get_otp_settings() -> dict:
    def _int_env(name: str, default: int, min_v: int, max_v: int) -> int:
        try:
            val = int((os.getenv(name) or str(default)).strip())
        except ValueError:
            val = default
        return max(min_v, min(val, max_v))

    return {
        "expiry_minutes": _int_env("OTP_EXPIRY_MINUTES", 5, 1, 60),
        "max_attempts": _int_env("OTP_MAX_ATTEMPTS", 5, 2, 20),
        "lockout_minutes": _int_env("OTP_LOCKOUT_MINUTES", 15, 1, 120),
        "resend_cooldown_seconds": _int_env("OTP_RESEND_COOLDOWN_SECONDS", 60, 0, 600),
        "resend_max_per_hour": _int_env("OTP_RESEND_MAX_PER_HOUR", 5, 1, 50),
    }


def _hash_otp(otp_code: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        otp_code.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    ).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def _verify_otp_hash(otp_code: str, stored_hash: str) -> bool:
    try:
        algo, salt, expected = stored_hash.split("$", 2)
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    computed = hashlib.pbkdf2_hmac(
        "sha256",
        otp_code.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    ).hex()
    return hmac.compare_digest(computed, expected)


def _generate_six_digit_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def issue_and_send_otp(
    *,
    email: str,
    purpose: str,
    recipient_name: str = "Partner",
    user_id: Optional[int] = None,
    registration_ref: Optional[str] = None,
    invitation_id: Optional[int] = None,
    ip_address: Optional[str] = None,
    is_resend: bool = False,
) -> dict:
    """
    Generate a 6-digit OTP, enforce cooldown/rate-limit/lockout, send HTML email via SMTP,
    invalidate prior unused OTPs on success, and persist only the salted hash.
    """
    clean_email = (email or "").strip().lower()
    clean_purpose = (purpose or "REGISTRATION").strip().upper()
    if clean_purpose not in ("REGISTRATION", "INVITATION"):
        raise OTPError("Invalid OTP purpose.", status_code=400)

    settings = _get_otp_settings()
    now = _utc_now()

    conn = get_connection()
    cursor = conn.cursor()
    try:
        # Check active verification attempt lockout
        cursor.execute(
            """
            SELECT locked_until FROM email_otps
            WHERE LOWER(email) = ? AND purpose = ? AND locked_until IS NOT NULL
            ORDER BY id DESC LIMIT 1
            """,
            (clean_email, clean_purpose),
        )
        lock_row = cursor.fetchone()
        if lock_row and lock_row["locked_until"]:
            locked_dt = _parse_dt(lock_row["locked_until"])
            if locked_dt and locked_dt > now:
                wait_sec = max(1, int((locked_dt - now).total_seconds()))
                raise OTPError(
                    f"Too many failed verification attempts. Try again in {wait_sec} seconds.",
                    status_code=429,
                    retry_after=wait_sec,
                )

        # Enforce resend cooldown against most recent issued OTP
        cursor.execute(
            """
            SELECT id, created_at FROM email_otps
            WHERE LOWER(email) = ? AND purpose = ?
            ORDER BY id DESC LIMIT 1
            """,
            (clean_email, clean_purpose),
        )
        latest = cursor.fetchone()
        if latest and settings["resend_cooldown_seconds"] > 0:
            created_dt = _parse_dt(latest["created_at"])
            if created_dt:
                elapsed = (now - created_dt).total_seconds()
                if elapsed < settings["resend_cooldown_seconds"]:
                    wait_sec = max(1, int(settings["resend_cooldown_seconds"] - elapsed))
                    log_activity(
                        "OTP_RESEND_THROTTLED",
                        email=clean_email,
                        resource_type=clean_purpose,
                        resource_id=registration_ref or (str(invitation_id) if invitation_id else clean_email),
                        outcome="DENIED",
                        details=f"Cooldown active ({wait_sec}s remaining)",
                        ip=ip_address,
                    )
                    raise OTPError(
                        f"Please wait {wait_sec} seconds before requesting another OTP.",
                        status_code=429,
                        retry_after=wait_sec,
                    )

        # Enforce hourly rate limit
        one_hour_ago = _fmt_dt(now - timedelta(hours=1))
        cursor.execute(
            """
            SELECT COUNT(*) as cnt FROM email_otps
            WHERE LOWER(email) = ? AND purpose = ? AND created_at >= ?
            """,
            (clean_email, clean_purpose, one_hour_ago),
        )
        hourly_cnt = cursor.fetchone()["cnt"]
        if hourly_cnt >= settings["resend_max_per_hour"]:
            log_activity(
                "OTP_RATE_LIMITED",
                email=clean_email,
                resource_type=clean_purpose,
                resource_id=registration_ref or (str(invitation_id) if invitation_id else clean_email),
                outcome="DENIED",
                details="Hourly OTP issue limit reached",
                ip=ip_address,
            )
            raise OTPError(
                "Maximum OTP requests reached for this hour. Please wait before trying again.",
                status_code=429,
                retry_after=3600,
            )

        otp_code = _generate_six_digit_otp()
        otp_hash = _hash_otp(otp_code)
        expires_dt = now + timedelta(minutes=settings["expiry_minutes"])
        purpose_label = (
            "Invitation Email Verification" if clean_purpose == "INVITATION" else "Registration Email Verification"
        )
        subject, html_body, text_body = render_otp_email(
            recipient_name=recipient_name,
            otp_code=otp_code,
            expiry_minutes=settings["expiry_minutes"],
            purpose_label=purpose_label,
            reference_id=registration_ref,
        )

        # Send email BEFORE invalidating prior valid OTPs or recording this OTP as sent
        send_email(clean_email, subject, html_body, text_body)

        now_str = _fmt_dt(now)
        exp_str = _fmt_dt(expires_dt)

        cursor.execute(
            """
            UPDATE email_otps
            SET invalidated_at = ?
            WHERE LOWER(email) = ? AND purpose = ? AND used_at IS NULL AND invalidated_at IS NULL
            """,
            (now_str, clean_email, clean_purpose),
        )

        cursor.execute(
            """
            INSERT INTO email_otps (
                email, purpose, otp_hash, user_id, registration_ref, invitation_id,
                attempts, max_attempts, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
            """,
            (
                clean_email,
                clean_purpose,
                otp_hash,
                user_id,
                registration_ref,
                invitation_id,
                settings["max_attempts"],
                now_str,
                exp_str,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    log_activity(
        "OTP_RESENT" if is_resend else "OTP_SENT",
        user_id=user_id,
        email=clean_email,
        resource_type=clean_purpose,
        resource_id=registration_ref or (str(invitation_id) if invitation_id else clean_email),
        outcome="SUCCESS",
        details=f"6-digit OTP sent to {clean_email}; expires in {settings['expiry_minutes']}m",
        ip=ip_address,
    )

    return {
        "sent": True,
        "email": clean_email,
        "expiresAt": exp_str,
        "expiryMinutes": settings["expiry_minutes"],
        "resendCooldownSeconds": settings["resend_cooldown_seconds"],
    }


def verify_otp(
    *,
    email: str,
    purpose: str,
    otp_code: str,
    registration_ref: Optional[str] = None,
    invitation_id: Optional[int] = None,
    ip_address: Optional[str] = None,
) -> dict:
    """
    Verify a 6-digit OTP against the latest non-invalidated record.
    Handles expired, already-used, wrong-code, and brute-force lockout states cleanly.
    """
    clean_email = (email or "").strip().lower()
    clean_purpose = (purpose or "REGISTRATION").strip().upper()
    clean_otp = (otp_code or "").strip()
    if len(clean_otp) != 6 or not clean_otp.isdigit():
        raise OTPError("Please enter a valid 6-digit numeric OTP.", status_code=400)

    settings = _get_otp_settings()
    now = _utc_now()
    now_str = _fmt_dt(now)

    conn = get_connection()
    cursor = conn.cursor()
    try:
        query = """
            SELECT * FROM email_otps
            WHERE LOWER(email) = ? AND purpose = ? AND invalidated_at IS NULL
        """
        params = [clean_email, clean_purpose]
        if registration_ref:
            query += " AND registration_ref = ?"
            params.append(registration_ref)
        if invitation_id is not None:
            query += " AND invitation_id = ?"
            params.append(invitation_id)
        query += " ORDER BY id DESC LIMIT 1"

        cursor.execute(query, params)
        row = cursor.fetchone()
        if not row:
            log_activity(
                "OTP_VERIFY_FAILED",
                email=clean_email,
                resource_type=clean_purpose,
                resource_id=registration_ref or (str(invitation_id) if invitation_id else clean_email),
                outcome="DENIED",
                details="No active verification code found",
                ip=ip_address,
            )
            raise OTPError("Verification code is invalid or unavailable. Please request a new OTP.", status_code=400)

        if row["locked_until"]:
            locked_dt = _parse_dt(row["locked_until"])
            if locked_dt and locked_dt > now:
                wait_sec = max(1, int((locked_dt - now).total_seconds()))
                raise OTPError(
                    f"Too many incorrect attempts. Verification temporarily blocked for {wait_sec} seconds.",
                    status_code=429,
                    retry_after=wait_sec,
                )

        if row["used_at"]:
            log_activity(
                "OTP_VERIFY_FAILED",
                user_id=row["user_id"],
                email=clean_email,
                resource_type=clean_purpose,
                resource_id=registration_ref or (str(invitation_id) if invitation_id else clean_email),
                outcome="DENIED",
                details="Attempted reuse of already-used OTP",
                ip=ip_address,
            )
            raise OTPError("This verification code has already been used. Please request a new OTP.", status_code=400)

        exp_dt = _parse_dt(row["expires_at"])
        if exp_dt and exp_dt <= now:
            log_activity(
                "OTP_VERIFY_FAILED",
                user_id=row["user_id"],
                email=clean_email,
                resource_type=clean_purpose,
                resource_id=registration_ref or (str(invitation_id) if invitation_id else clean_email),
                outcome="DENIED",
                details="OTP expired",
                ip=ip_address,
            )
            raise OTPError("This verification code has expired. Please request a new OTP.", status_code=400)

        if not _verify_otp_hash(clean_otp, row["otp_hash"]):
            attempts = int(row["attempts"] or 0) + 1
            max_attempts = int(row["max_attempts"] or settings["max_attempts"])
            locked_str = None
            if attempts >= max_attempts:
                locked_str = _fmt_dt(now + timedelta(minutes=settings["lockout_minutes"]))
                cursor.execute(
                    "UPDATE email_otps SET attempts = ?, locked_until = ? WHERE id = ?",
                    (attempts, locked_str, row["id"]),
                )
                conn.commit()
                log_activity(
                    "OTP_LOCKED",
                    user_id=row["user_id"],
                    email=clean_email,
                    resource_type=clean_purpose,
                    resource_id=registration_ref or (str(invitation_id) if invitation_id else clean_email),
                    outcome="DENIED",
                    details=f"OTP locked after {attempts} failed attempts",
                    ip=ip_address,
                )
                raise OTPError(
                    f"Too many incorrect attempts. Verification locked for {settings['lockout_minutes']} minutes.",
                    status_code=429,
                    retry_after=settings["lockout_minutes"] * 60,
                )

            cursor.execute("UPDATE email_otps SET attempts = ? WHERE id = ?", (attempts, row["id"]))
            conn.commit()
            remaining = max(0, max_attempts - attempts)
            log_activity(
                "OTP_VERIFY_FAILED",
                user_id=row["user_id"],
                email=clean_email,
                resource_type=clean_purpose,
                resource_id=registration_ref or (str(invitation_id) if invitation_id else clean_email),
                outcome="DENIED",
                details=f"Incorrect OTP ({remaining} attempts remaining)",
                ip=ip_address,
            )
            raise OTPError(
                f"Incorrect verification code. {remaining} attempt(s) remaining.",
                status_code=400,
            )

        cursor.execute("UPDATE email_otps SET used_at = ? WHERE id = ?", (now_str, row["id"]))
        conn.commit()
    finally:
        conn.close()

    log_activity(
        "EMAIL_VERIFIED",
        user_id=row["user_id"],
        email=clean_email,
        resource_type=clean_purpose,
        resource_id=registration_ref or (str(invitation_id) if invitation_id else clean_email),
        outcome="SUCCESS",
        details=f"Email verified via OTP ({clean_purpose})",
        ip=ip_address,
    )

    return {
        "verified": True,
        "email": clean_email,
        "verifiedAt": now_str,
        "otpId": row["id"],
    }
