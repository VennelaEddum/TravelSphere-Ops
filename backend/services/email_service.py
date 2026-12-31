"""
TRAVELSPHERE OPS - Module 1 Email Delivery Service
Sends transactional HTML emails (OTP verification & admin invitations) over SMTP
configured exclusively via environment variables. Never fakes email delivery when
SMTP is unconfigured or unreachable.
"""

import html
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional


class EmailConfigurationError(RuntimeError):
    """Raised when required SMTP configuration is missing or invalid."""


class EmailDeliveryError(RuntimeError):
    """Raised when the configured SMTP server fails to accept the message."""


def get_smtp_config() -> dict:
    host = (os.getenv("SMTP_HOST") or "").strip()
    port_raw = (os.getenv("SMTP_PORT") or "587").strip()
    username = (os.getenv("SMTP_USERNAME") or "").strip()
    password = os.getenv("SMTP_PASSWORD") or ""
    from_email = (os.getenv("SMTP_FROM_EMAIL") or "").strip() or (username if "@" in username else "")
    from_name = (os.getenv("SMTP_FROM_NAME") or "TravelSphere Ops").strip()
    use_tls = (os.getenv("SMTP_USE_TLS") or "true").strip().lower() in ("1", "true", "yes", "on")
    use_ssl = (os.getenv("SMTP_USE_SSL") or "").strip().lower() in ("1", "true", "yes", "on")
    try:
        port = int(port_raw)
    except ValueError:
        port = 587
    try:
        timeout = int((os.getenv("SMTP_TIMEOUT_SECONDS") or "10").strip())
    except ValueError:
        timeout = 10
    return {
        "host": host,
        "port": port,
        "username": username,
        "password": password,
        "from_email": from_email,
        "from_name": from_name,
        "use_tls": use_tls,
        "use_ssl": use_ssl or port == 465,
        "timeout": max(2, min(timeout, 60)),
    }


def is_local_dev_smtp(cfg: Optional[dict] = None) -> bool:
    """Return True when SMTP points to a local development capture host (not real inbox delivery)."""
    cfg = cfg or get_smtp_config()
    host = (cfg.get("host") or "").strip().lower()
    if not host:
        return False
    return host in {"127.0.0.1", "localhost", "::1"} or host.endswith(".local")


def is_smtp_configured() -> bool:
    cfg = get_smtp_config()
    return bool(cfg["host"] and cfg["from_email"])


def is_real_smtp_configured() -> bool:
    """Return True only when an external (non-localhost) SMTP server is configured."""
    cfg = get_smtp_config()
    return bool(cfg["host"] and cfg["from_email"] and not is_local_dev_smtp(cfg))


def get_smtp_public_status() -> dict:
    """Safe, non-secret summary of email delivery configuration."""
    cfg = get_smtp_config()
    raw_port = (os.getenv("SMTP_PORT") or "").strip()
    missing_required = []
    if not cfg["host"]:
        missing_required.append("SMTP_HOST")
    if not raw_port and not cfg["host"]:
        missing_required.append("SMTP_PORT")
    if not cfg["from_email"]:
        missing_required.append("SMTP_FROM_EMAIL")

    missing_auth = []
    if not cfg["username"]:
        missing_auth.append("SMTP_USERNAME")
    if not cfg["password"]:
        missing_auth.append("SMTP_PASSWORD")

    configured = bool(cfg["host"] and cfg["from_email"])
    local_dev = configured and is_local_dev_smtp(cfg)
    real_smtp = configured and not local_dev
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    env_file_present = os.path.isfile(os.path.join(base_dir, ".env"))

    if not configured:
        status = "not_configured"
        mode = "not_configured"
        message = (
            "SMTP Not Configured: Email invitations cannot be sent to external inboxes until "
            "SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, and SMTP_FROM_EMAIL are configured."
        )
    elif local_dev:
        status = "local_dev"
        mode = "local_dev"
        message = (
            f"Local Development SMTP ({cfg['host']}:{cfg['port']}): Emails are captured locally for "
            "testing (e.g. dev_smtp_server.py in logs/dev_emails/) and are NOT delivered to real inboxes."
        )
    else:
        status = "configured"
        mode = "real_smtp"
        message = (
            f"Real SMTP Configured ({cfg['host']}:{cfg['port']}): External SMTP settings are configured. "
            "Do not assume inbox delivery until transmission is confirmed or tested."
        )

    return {
        "configured": configured,
        "isLocalDev": local_dev,
        "isRealSmtp": real_smtp,
        "mode": mode,
        "status": status,
        "host": cfg["host"] or None,
        "port": cfg["port"] if configured else None,
        "fromEmail": cfg["from_email"] or None,
        "fromName": cfg["from_name"],
        "tlsEnabled": cfg["use_tls"],
        "sslEnabled": cfg["use_ssl"],
        "authConfigured": bool(cfg["username"] and cfg["password"]),
        "missingVariables": missing_required,
        "optionalAuthVariables": missing_auth,
        "envFilePresent": env_file_present,
        "message": message,
        "restartNotice": "Restart the FastAPI backend after updating .env or environment variables.",
    }


def test_smtp_connection() -> dict:
    """
    Verify live connectivity (and authentication if credentials are set) against the
    configured SMTP server WITHOUT sending any email. Never exposes secrets.
    """
    cfg = get_smtp_config()
    public = get_smtp_public_status()
    if not public["configured"]:
        return {
            **public,
            "connected": False,
            "status": "not_configured",
            "troubleshooting": [
                "Create or update the .env file in the project root using .env.example as a template.",
                f"Set required variables: {', '.join(public['missingVariables'] or ['SMTP_HOST', 'SMTP_PORT', 'SMTP_FROM_EMAIL'])}.",
                "For external providers (port 587/465), also set SMTP_USERNAME and SMTP_PASSWORD.",
                public["restartNotice"],
            ],
        }

    try:
        if cfg["use_ssl"]:
            with smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=cfg["timeout"]) as server:
                server.ehlo()
                if cfg["username"] and cfg["password"]:
                    server.login(cfg["username"], cfg["password"])
                code, _ = server.noop()
        else:
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=cfg["timeout"]) as server:
                server.ehlo()
                if cfg["use_tls"] and server.has_extn("STARTTLS"):
                    server.starttls()
                    server.ehlo()
                if cfg["username"] and cfg["password"]:
                    server.login(cfg["username"], cfg["password"])
                code, _ = server.noop()
        if int(code) >= 400:
            raise EmailDeliveryError("SMTP server rejected health check.")
    except smtplib.SMTPAuthenticationError:
        return {
            **public,
            "connected": False,
            "status": "connection_failed",
            "errorCategory": "AUTH_FAILED",
            "message": "SMTP connection reached the server, but authentication failed. Verify SMTP_USERNAME and SMTP_PASSWORD.",
            "troubleshooting": [
                "Verify SMTP_USERNAME and SMTP_PASSWORD (or provider app password / API key).",
                "Ensure the sender account permits SMTP AUTH and matches SMTP_FROM_EMAIL.",
                public["restartNotice"],
            ],
        }
    except (smtplib.SMTPException, OSError, TimeoutError):
        return {
            **public,
            "connected": False,
            "status": "connection_failed",
            "errorCategory": "CONNECTION_ERROR",
            "message": f"Failed to establish an SMTP connection to {cfg['host']}:{cfg['port']}.",
            "troubleshooting": [
                "Confirm SMTP_HOST and SMTP_PORT are reachable from this server (e.g. 587 STARTTLS, 465 SSL, or 1025 local dev).",
                "Check firewall / outbound port rules and verify SMTP_USE_TLS matches the server port.",
                "If testing locally, ensure python scripts/dev_smtp_server.py is running.",
                public["restartNotice"],
            ],
        }

    local_dev = bool(public.get("isLocalDev"))
    return {
        **public,
        "connected": True,
        "status": "local_dev" if local_dev else "configured",
        "message": (
            f"Local Development SMTP reachable at {cfg['host']}:{cfg['port']} (local capture only — emails are NOT delivered to real inboxes)."
            if local_dev
            else f"External SMTP connection verified with {cfg['host']}:{cfg['port']} (handshake only — no test email was sent)."
        ),
        "troubleshooting": [],
    }


def send_email(to_email: str, subject: str, html_body: str, text_body: str) -> dict:
    """
    Send a transactional email via SMTP.
    Raises EmailConfigurationError if SMTP env vars are missing, or
    EmailDeliveryError if SMTP fails.
    """
    cfg = get_smtp_config()
    if not cfg["host"] or not cfg["from_email"]:
        raise EmailConfigurationError(
            "Email delivery service is not configured. Configure SMTP_HOST, SMTP_PORT, "
            "SMTP_USERNAME, SMTP_PASSWORD, and SMTP_FROM_EMAIL environment variables."
        )

    clean_to = (to_email or "").strip()
    if not clean_to or "@" not in clean_to:
        raise EmailDeliveryError("Invalid recipient email address.")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{cfg['from_name']} <{cfg['from_email']}>"
    msg["To"] = clean_to
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        if cfg["use_ssl"]:
            with smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=cfg["timeout"]) as server:
                if cfg["username"] and cfg["password"]:
                    server.login(cfg["username"], cfg["password"])
                server.sendmail(cfg["from_email"], [clean_to], msg.as_string())
        else:
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=cfg["timeout"]) as server:
                server.ehlo()
                if cfg["use_tls"] and server.has_extn("STARTTLS"):
                    server.starttls()
                    server.ehlo()
                if cfg["username"] and cfg["password"]:
                    server.login(cfg["username"], cfg["password"])
                server.sendmail(cfg["from_email"], [clean_to], msg.as_string())
    except EmailConfigurationError:
        raise
    except (smtplib.SMTPException, OSError, TimeoutError) as exc:
        raise EmailDeliveryError(
            "Failed to deliver email through the configured SMTP server. Please check mail settings."
        ) from exc

    return {"delivered": True, "recipient": clean_to}


def render_otp_email(
    *,
    recipient_name: str,
    otp_code: str,
    expiry_minutes: int,
    purpose_label: str = "Email Verification",
    reference_id: Optional[str] = None,
) -> tuple[str, str, str]:
    safe_name = html.escape(recipient_name or "Partner")
    safe_otp = html.escape(otp_code)
    safe_purpose = html.escape(purpose_label)
    safe_ref = html.escape(reference_id) if reference_id else ""

    subject = f"TravelSphere Ops – Your {purpose_label} Code ({otp_code})"
    ref_line_html = (
        f'<p style="margin:0 0 12px;color:#64748B;font-size:13px;">Reference ID: <strong style="color:#142B4A;">{safe_ref}</strong></p>'
        if safe_ref
        else ""
    )
    html_body = f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:24px;background:#F5F7FA;font-family:Inter,Segoe UI,Arial,sans-serif;color:#142B4A;">
  <div style="max-width:560px;margin:0 auto;background:#FFFFFF;border:1px solid #E2E8F0;border-radius:16px;overflow:hidden;">
    <div style="background:#142B4A;padding:20px 28px;color:#FFFFFF;">
      <div style="font-size:11px;letter-spacing:1.5px;text-transform:uppercase;color:#2DD4BF;font-weight:700;">TravelSphere Ops</div>
      <h1 style="margin:6px 0 0;font-size:20px;font-weight:700;color:#FFFFFF;">{safe_purpose}</h1>
    </div>
    <div style="padding:28px;">
      <p style="margin:0 0 14px;font-size:15px;">Hello <strong>{safe_name}</strong>,</p>
      {ref_line_html}
      <p style="margin:0 0 18px;font-size:14px;line-height:1.6;color:#334155;">
        Use the single-use 6-digit verification code below to verify your email address in TravelSphere Ops.
      </p>
      <div style="margin:20px 0;padding:18px;background:#EAF4FA;border:1px solid #0F9D9A;border-radius:12px;text-align:center;">
        <div style="font-size:32px;font-weight:800;letter-spacing:8px;color:#142B4A;font-family:monospace;">{safe_otp}</div>
        <div style="margin-top:8px;font-size:12px;color:#64748B;">Expires in <strong>{expiry_minutes} minutes</strong> &bull; Single-use only</div>
      </div>
      <p style="margin:0;font-size:12px;line-height:1.5;color:#64748B;">
        If you did not request this verification code, please ignore this email and do not share this code with anyone.
      </p>
    </div>
  </div>
</body>
</html>"""

    ref_text = f"Reference ID: {reference_id}\n" if reference_id else ""
    text_body = (
        f"TravelSphere Ops - {purpose_label}\n\n"
        f"Hello {recipient_name or 'Partner'},\n"
        f"{ref_text}"
        f"Your 6-digit verification code is: {otp_code}\n"
        f"This code expires in {expiry_minutes} minutes and can only be used once.\n"
    )
    return subject, html_body, text_body


def render_invitation_email(
    *,
    recipient_email: str,
    intended_role: str,
    franchise_name: Optional[str],
    branch_name: Optional[str],
    accept_url: str,
    expires_at: str,
    invited_by_name: str,
) -> tuple[str, str, str]:
    safe_role = html.escape(intended_role)
    safe_franchise = html.escape(franchise_name or "Assigned Network Scope")
    safe_branch = html.escape(branch_name or "Assigned Branch Scope")
    safe_url = html.escape(accept_url)
    safe_exp = html.escape(expires_at)
    safe_inviter = html.escape(invited_by_name or "Head Office Administrator")

    subject = f"TravelSphere Ops – Invitation to Join as {intended_role}"
    html_body = f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:24px;background:#F5F7FA;font-family:Inter,Segoe UI,Arial,sans-serif;color:#142B4A;">
  <div style="max-width:580px;margin:0 auto;background:#FFFFFF;border:1px solid #E2E8F0;border-radius:16px;overflow:hidden;">
    <div style="background:#142B4A;padding:22px 28px;color:#FFFFFF;">
      <div style="font-size:11px;letter-spacing:1.5px;text-transform:uppercase;color:#2DD4BF;font-weight:700;">TravelSphere Ops</div>
      <h1 style="margin:6px 0 0;font-size:20px;font-weight:700;color:#FFFFFF;">Platform Invitation</h1>
    </div>
    <div style="padding:28px;">
      <p style="margin:0 0 14px;font-size:15px;">You have been invited by <strong>{safe_inviter}</strong> to join <strong>TravelSphere Ops</strong>.</p>
      <div style="background:#F5F7FA;border:1px solid #E2E8F0;border-radius:12px;padding:16px;margin:16px 0;font-size:13px;">
        <div style="margin-bottom:6px;"><strong>Email:</strong> {html.escape(recipient_email)}</div>
        <div style="margin-bottom:6px;"><strong>Assigned Role:</strong> {safe_role}</div>
        <div style="margin-bottom:6px;"><strong>Franchise:</strong> {safe_franchise}</div>
        <div style="margin-bottom:6px;"><strong>Branch:</strong> {safe_branch}</div>
        <div><strong>Expires At (UTC):</strong> {safe_exp}</div>
      </div>
      <p style="margin:0 0 20px;font-size:14px;line-height:1.6;color:#334155;">
        Click below to verify your email address with a one-time password (OTP) and set up your account credentials.
      </p>
      <div style="text-align:center;margin:22px 0;">
        <a href="{safe_url}" style="display:inline-block;padding:12px 26px;background:#0F9D9A;color:#FFFFFF;text-decoration:none;font-weight:700;border-radius:10px;font-size:14px;">
          Accept Invitation &amp; Verify Email
        </a>
      </div>
      <p style="margin:0;font-size:12px;color:#64748B;word-break:break-all;">
        If the button does not work, copy this link into your browser:<br/>{safe_url}
      </p>
    </div>
  </div>
</body>
</html>"""

    text_body = (
        f"TravelSphere Ops Platform Invitation\n\n"
        f"Invited by: {invited_by_name}\n"
        f"Email: {recipient_email}\n"
        f"Assigned Role: {intended_role}\n"
        f"Franchise: {franchise_name or 'N/A'}\n"
        f"Branch: {branch_name or 'N/A'}\n"
        f"Expires At (UTC): {expires_at}\n\n"
        f"Verify your email via OTP and complete account setup here:\n{accept_url}\n"
    )
    return subject, html_body, text_body
