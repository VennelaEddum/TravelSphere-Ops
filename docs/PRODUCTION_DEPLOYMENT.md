# TravelSphere Ops – Production Environment & Deployment Guide

> **Security Rule:** Never store real production credentials, API keys, SMTP passwords, or signing secrets in source code or commit `.env` to Git. Copy [.env.example](../.env.example) to `.env` on the target server or inject variables via your deployment secrets manager.

## 1. Core Security & JWT Configuration

| Variable | Required in Production | Recommended Production Value | Purpose |
| :--- | :---: | :--- | :--- |
| `ENVIRONMENT` | Yes | `production` | Enables strict production guards (disables demo token flags, enforces mandatory registration email OTP verification). |
| `JWT_SECRET_KEY` | Yes | 48+ random URL-safe bytes (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) | Signs HS256 JWT access tokens. Weak or leaked defaults are rejected on startup. |
| `JWT_EXPIRY_HOURS` | Recommended | `24` (or `8`–`12` for stricter sessions) | Lifetime of issued JWT tokens before re-authentication is required. |
| `SEED_DEMO_ACCOUNTS` | Yes | `false` | Must remain `false` in production so evaluation/demo accounts are never seeded. |
| `ALLOW_DEMO_TOKENS` | Yes | `false` | Must remain `false` (also blocked whenever `ENVIRONMENT=production`). |
| `LOGIN_MAX_ATTEMPTS` | Recommended | `5` | Maximum failed login attempts per email/IP window before lockout. |
| `LOGIN_LOCKOUT_SECONDS` | Recommended | `900` | Lockout duration in seconds (`900` = 15 minutes). |
| `TRAVELSPHERE_DB_PATH` | Optional | Persistent volume path, e.g. `/var/data/travelsphere.db` | SQLite database file location (defaults to `database/travelspere.db`). |

## 2. SMTP Email, OTP & Invitation Configuration

| Variable | Required in Production | Example / Production Value | Purpose |
| :--- | :---: | :--- | :--- |
| `SMTP_HOST` | Yes | `smtp.sendgrid.net` / `email-smtp.<region>.amazonaws.com` / corporate relay | Mail server hostname. If blank, OTP & invitation endpoints return HTTP `503` (never fakes email delivery). |
| `SMTP_PORT` | Yes | `587` (STARTTLS) or `465` (SMTPS SSL) | SMTP server port. Port `465` or `SMTP_USE_SSL=true` uses implicit TLS (`SMTP_SSL`). |
| `SMTP_USERNAME` | Yes (provider auth) | Provider SMTP username / key ID | Authenticated SMTP username (never logged or returned to clients). |
| `SMTP_PASSWORD` | Yes (provider auth) | Secret injected via `.env` / secret vault | Authenticated SMTP password / API secret. |
| `SMTP_FROM_EMAIL` | Yes | `noreply@yourdomain.com` | Verified sender address on MIME `From` header. |
| `SMTP_FROM_NAME` | Recommended | `TravelSphere Ops` | Display name for outgoing emails. |
| `SMTP_USE_TLS` | Yes | `true` | Enables STARTTLS upgrade on port `587`. |
| `OTP_EXPIRY_MINUTES` | Recommended | `5` | Validity window for 6-digit single-use OTPs (`1`–`60` minutes). |
| `OTP_MAX_ATTEMPTS` | Recommended | `5` | Wrong OTP attempts allowed before temporary verification lockout. |
| `OTP_LOCKOUT_MINUTES` | Recommended | `15` | Lockout duration after exceeding `OTP_MAX_ATTEMPTS`. |
| `OTP_RESEND_COOLDOWN_SECONDS` | Recommended | `60` | Minimum wait between OTP resend requests for the same email/purpose. |
| `OTP_RESEND_MAX_PER_HOUR` | Recommended | `5` | Maximum OTP emails issued per hour per email/purpose. |
| `INVITATION_EXPIRY_HOURS` | Recommended | `72` | Validity period for Super Admin user invitations. |
| `INVITATION_REQUIRES_FINAL_APPROVAL` | Optional | `false` (or `true` for dual-step admin activation) | When `true`, invited recipients who verify OTP & set a password still enter the Super Admin approval queue. |
| `APP_BASE_URL` | Yes | `https://ops.yourdomain.com` | Public frontend URL used to construct `/accept-invite?token=...` links in invitation emails. |

### Gmail SMTP Example (Requires Gmail App Password)

When using a Google / Gmail sender account, standard Google account passwords are rejected over SMTP whenever 2-Step Verification is enabled. Create a 16-character **Gmail App Password** under Google Account Security and configure these variables in `.env` (never commit real values):

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=<Gmail address>
SMTP_PASSWORD=<Gmail App Password>
SMTP_FROM_EMAIL=<verified sender address>
```

- **Local Development SMTP vs. Real SMTP:** Running `python scripts/dev_smtp_server.py` at `127.0.0.1:1025` captures `.eml` files locally under `logs/dev_emails/` for testing only; emails captured locally do **not** reach real inboxes. Configure an external SMTP server (such as Gmail with an App Password or an enterprise relay) for live inbox delivery.

## 3. Pre-Cutover Checklist

1. Verify `ENVIRONMENT=production`, `SEED_DEMO_ACCOUNTS=false`, `ALLOW_DEMO_TOKENS=false`, and unique `JWT_SECRET_KEY`.
2. Configure production TLS SMTP settings and test one registration OTP + one Super Admin invitation to an actual corporate inbox.
3. Run online SQLite backup (`python scripts/backup_db.py`) prior to deployment and confirm `PRAGMA integrity_check` passes.
4. Keep frontend dependencies clean (`npm audit --omit=dev` -> 0 vulnerabilities) and backend dependencies clean (`pip-audit -r requirements.txt`).
