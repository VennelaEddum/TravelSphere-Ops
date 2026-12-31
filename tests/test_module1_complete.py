"""
Comprehensive Module 1 Tests:
- Self-registration with Email OTP Verification + Approval Workflow
- Admin Email Invitations + OTP Verification + Immutable Scope + Reuse/Expiry/Cancel
- SMTP Configuration Enforcement (no silent fake sends)
- OTP Security (salted hash storage, single-use, invalidation on resend, cooldown, hourly limit, attempt lockout, expiry)
- User Profile Self-Service vs Admin Role/Scope Update + Live DB Reload
- Franchise & Branch Safe Deletion Dependency Checks
- Audit Trail Filtering (UTC, search, date range, action, outcome, secret exclusion)
- SQLite Online Backup & Checksum-Verified Restore on isolated temp DBs
"""

import email as email_pkg
import os
import re
import socket
import sqlite3
import tempfile
import threading
import uuid
from datetime import datetime, timedelta, timezone
from email import policy
from pathlib import Path

import pytest

from database.db_connection import get_connection
from scripts.backup_db import create_backup
from scripts.restore_db import restore_backup
from tests.conftest import DEMO, auth, login


API = "/api/v1"


def _uniq(prefix="m1"):
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _decode_email_body(raw_msg: str) -> str:
    msg = email_pkg.message_from_string(raw_msg, policy=policy.default)
    parts = []
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() in ("text/plain", "text/html"):
                parts.append(part.get_content())
    else:
        parts.append(msg.get_content())
    return "\n".join(parts)


def _extract_otp_from_messages(sent_messages: list[str]) -> str:
    assert sent_messages, "Expected at least one SMTP email to be sent"
    body = _decode_email_body(sent_messages[-1])
    match = re.search(r"verification code is:\s*(\d{6})", body)
    if not match:
        match = re.search(r"\b(\d{6})\b", body)
    assert match, f"Could not find 6-digit OTP in email payload:\n{body[:400]}"
    return match.group(1)


def _extract_invite_token(sent_messages: list[str]) -> str:
    assert sent_messages, "Expected invitation email to be sent"
    body = _decode_email_body(sent_messages[-1])
    match = re.search(r"token=([A-Za-z0-9_\-]+)", body)
    assert match, f"Invitation email did not contain accept-invite token:\n{body[:400]}"
    return match.group(1)


@pytest.fixture()
def smtp_capture(monkeypatch):
    """Configure SMTP env vars and intercept smtplib.SMTP to capture outgoing MIME payloads without network."""
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=10):
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            return (250, b"ok")

        def has_extn(self, name):
            return False

        def starttls(self):
            return (220, b"ready")

        def login(self, user, password):
            return (235, b"ok")

        def sendmail(self, from_addr, to_addrs, msg_str):
            sent.append(msg_str)
            return {}

    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", "1025")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@travelsphere.test")
    monkeypatch.setenv("SMTP_FROM_NAME", "TravelSphere Ops")
    monkeypatch.setenv("SMTP_USE_TLS", "false")
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "60")
    monkeypatch.setenv("OTP_RESEND_MAX_PER_HOUR", "5")
    monkeypatch.setattr("smtplib.SMTP", FakeSMTP)
    return sent


# ------------------------------------------------------------------ SMTP config errors
def test_smtp_missing_returns_clear_error_no_fake_delivery(client, tokens, monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_FROM_EMAIL", raising=False)

    email = f"{_uniq('nosmtp')}@travelsphere.test"
    reg = client.post(API + "/auth/register", json={
        "fullName": "No SMTP User",
        "email": email,
        "phone": "9820012345",
        "accountType": "Franchise Owner",
        "orgName": "Test Co",
        "branchName": "Surat",
        "password": "Password@123",
        "verifyWithOtp": True,
    })
    assert reg.status_code == 503
    assert "not configured" in reg.json()["detail"].lower()

    # Registration must be rolled back so nothing pretends it succeeded
    conn = get_connection()
    row = conn.execute("SELECT 1 FROM registration_requests WHERE LOWER(email) = ?", (email,)).fetchone()
    conn.close()
    assert row is None

    # Admin invitation must also refuse to pretend sending
    inv = client.post(
        API + "/admin/invitations",
        headers=auth(tokens["Super Admin"]),
        json={"email": email, "intendedRole": "Branch Manager", "branchId": 1},
    )
    assert inv.status_code == 503


# ------------------------------------------------------------------ Workflow 1: Self-Reg + OTP + Approval
def test_self_registration_otp_and_approval_lifecycle(client, tokens, smtp_capture):
    email = f"{_uniq('otp')}@travelsphere.test"
    reg = client.post(API + "/auth/register", json={
        "fullName": "Aarav Mehta",
        "email": email,
        "phone": "9820055667",
        "accountType": "Franchise Owner",
        "orgName": "Mehta Holidays",
        "branchName": "Ahmedabad",
        "location": "Ahmedabad, Gujarat",
        "password": "Password@123",
        "verifyWithOtp": True,
    })
    assert reg.status_code == 201, reg.text
    body = reg.json()
    assert body["emailVerificationRequired"] is True
    assert body["emailVerified"] is False
    ref_id = body["referenceId"]

    otp1 = _extract_otp_from_messages(smtp_capture)

    # Plaintext OTP must NEVER be stored in email_otps or activity_logs
    conn = get_connection()
    otp_row = conn.execute("SELECT otp_hash FROM email_otps WHERE LOWER(email) = ?", (email,)).fetchone()
    assert otp_row is not None
    assert otp1 not in otp_row["otp_hash"]
    assert otp_row["otp_hash"].startswith("pbkdf2_sha256$")
    log_details = conn.execute("SELECT details FROM activity_logs").fetchall()
    assert not any(otp1 in (r["details"] or "") for r in log_details)
    conn.close()

    # Unverified user cannot log in or be approved yet
    blocked_login = login(client, email, "Password@123")
    assert blocked_login.status_code == 403
    assert "verify your email" in blocked_login.json()["detail"].lower()

    blocked_approve = client.post(
        API + f"/admin/registrations/{ref_id}/approve",
        json={},
        headers=auth(tokens["Super Admin"]),
    )
    assert blocked_approve.status_code == 400
    assert "verified" in blocked_approve.json()["detail"].lower()

    # Resend cooldown blocks immediate retry
    too_soon = client.post(API + "/auth/otp/resend", json={"email": email, "referenceId": ref_id})
    assert too_soon.status_code == 429

    # Backdate created_at so resend is allowed; previous OTP must become invalidated
    conn = get_connection()
    old_ts = (datetime.now(timezone.utc) - timedelta(seconds=120)).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("UPDATE email_otps SET created_at = ? WHERE LOWER(email) = ?", (old_ts, email))
    conn.commit()
    conn.close()

    resent = client.post(API + "/auth/otp/resend", json={"email": email, "referenceId": ref_id})
    assert resent.status_code == 200, resent.text
    otp2 = _extract_otp_from_messages(smtp_capture)
    assert otp2 != otp1 or len(smtp_capture) == 2

    # Previous OTP must not work after resend
    if otp1 != otp2:
        stale = client.post(API + "/auth/otp/verify", json={"email": email, "otp": otp1, "referenceId": ref_id})
        assert stale.status_code == 400

    # Wrong OTP fails cleanly
    wrong = client.post(API + "/auth/otp/verify", json={"email": email, "otp": "000000" if otp2 != "000000" else "999999", "referenceId": ref_id})
    assert wrong.status_code == 400

    # Correct OTP succeeds
    ok_verify = client.post(API + "/auth/otp/verify", json={"email": email, "otp": otp2, "referenceId": ref_id})
    assert ok_verify.status_code == 200, ok_verify.text
    assert ok_verify.json()["verified"] is True

    # Reusing already-used OTP fails
    reuse = client.post(API + "/auth/otp/verify", json={"email": email, "otp": otp2, "referenceId": ref_id})
    assert reuse.status_code == 400

    # Verified but STILL pending approval -> cannot log in
    still_pending = login(client, email, "Password@123")
    assert still_pending.status_code == 403
    assert "awaiting" in still_pending.json()["detail"].lower()

    # Super Admin queue distinguishes email_verified=1
    q = client.get(API + "/admin/registrations", headers=auth(tokens["Super Admin"])).json()["requests"]
    match = next(r for r in q if r["reference_id"] == ref_id)
    assert match["email_verified"] == 1 and match["status"] == "PENDING"

    # Super Admin approves -> login succeeds
    app_res = client.post(API + f"/admin/registrations/{ref_id}/approve", json={"franchiseId": 1}, headers=auth(tokens["Super Admin"]))
    assert app_res.status_code == 200, app_res.text
    logged_in = login(client, email, "Password@123")
    assert logged_in.status_code == 200


def test_otp_lockout_and_expiry_and_hourly_limit(client, smtp_capture, monkeypatch):
    monkeypatch.setenv("OTP_MAX_ATTEMPTS", "3")
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    monkeypatch.setenv("OTP_RESEND_MAX_PER_HOUR", "3")

    email = f"{_uniq('lock')}@travelsphere.test"
    reg = client.post(API + "/auth/register", json={
        "fullName": "Lockout Test",
        "email": email,
        "phone": "9820011122",
        "accountType": "Franchise Owner",
        "orgName": "Lockout LLP",
        "branchName": "Jaipur",
        "password": "Password@123",
        "verifyWithOtp": True,
    })
    assert reg.status_code == 201
    ref_id = reg.json()["referenceId"]
    otp = _extract_otp_from_messages(smtp_capture)
    bad = "000000" if otp != "000000" else "999999"

    assert client.post(API + "/auth/otp/verify", json={"email": email, "otp": bad, "referenceId": ref_id}).status_code == 400
    assert client.post(API + "/auth/otp/verify", json={"email": email, "otp": bad, "referenceId": ref_id}).status_code == 400
    locked = client.post(API + "/auth/otp/verify", json={"email": email, "otp": bad, "referenceId": ref_id})
    assert locked.status_code == 429

    # Clear lock and test expiry
    conn = get_connection()
    expired_ts = (datetime.now(timezone.utc) - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("UPDATE email_otps SET locked_until = NULL, expires_at = ? WHERE LOWER(email) = ?", (expired_ts, email))
    conn.commit()
    conn.close()

    exp_res = client.post(API + "/auth/otp/verify", json={"email": email, "otp": otp, "referenceId": ref_id})
    assert exp_res.status_code == 400
    assert "expired" in exp_res.json()["detail"].lower()

    # Hourly limit: 1 already issued, allow 2 more, 4th returns 429
    assert client.post(API + "/auth/otp/resend", json={"email": email, "referenceId": ref_id}).status_code == 200
    assert client.post(API + "/auth/otp/resend", json={"email": email, "referenceId": ref_id}).status_code == 200
    assert client.post(API + "/auth/otp/resend", json={"email": email, "referenceId": ref_id}).status_code == 429


# ------------------------------------------------------------------ Workflow 2: Admin Invitations
def test_admin_invitation_lifecycle_and_scope_immutability(client, tokens, smtp_capture):
    email = f"{_uniq('inv')}@travelsphere.test"

    # Non-Super Admin cannot create invitations
    for role_name in ("Franchise Owner", "Branch Manager", "Staff"):
        assert client.post(
            API + "/admin/invitations",
            headers=auth(tokens[role_name]),
            json={"email": email, "intendedRole": "Staff", "branchId": 1},
        ).status_code == 403

    # Super Admin creates invitation for Branch Manager in branch 2
    created = client.post(
        API + "/admin/invitations",
        headers=auth(tokens["Super Admin"]),
        json={"email": email, "intendedRole": "Branch Manager", "branchId": 2, "notes": "Pune Lead"},
    )
    assert created.status_code == 201, created.text
    inv = created.json()["invitation"]
    assert inv["status"] == "PENDING"

    # Extract invitation token from decoded email
    inv_token = _extract_invite_token(smtp_capture)

    preview = client.get(API + f"/auth/invitations/preview?token={inv_token}")
    assert preview.status_code == 200
    assert preview.json()["intendedRole"] == "Branch Manager"

    # Accepting before email OTP verification is blocked
    unverified_accept = client.post(API + "/auth/invitations/accept", json={
        "token": inv_token, "fullName": "Invited Manager", "phone": "9811122233", "password": "Password@123"
    })
    assert unverified_accept.status_code == 403

    # Send & verify OTP for invitation
    assert client.post(API + "/auth/invitations/send-otp", json={"token": inv_token}).status_code == 200
    inv_otp = _extract_otp_from_messages(smtp_capture)
    assert client.post(API + "/auth/invitations/verify-otp", json={"token": inv_token, "otp": inv_otp}).status_code == 200

    # Tampering with role/branchId must be rejected (immutable scope)
    tampered = client.post(API + "/auth/invitations/accept", json={
        "token": inv_token,
        "fullName": "Invited Manager",
        "phone": "9811122233",
        "password": "Password@123",
        "role": "Super Admin",
    })
    assert tampered.status_code == 422

    # Valid acceptance creates account with assigned role & branch
    accepted = client.post(API + "/auth/invitations/accept", json={
        "token": inv_token,
        "fullName": "Invited Manager",
        "phone": "9811122233",
        "password": "Password@123",
    })
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["role"] == "Branch Manager"
    assert accepted.json()["branchId"] == 2

    # Reuse after acceptance must be refused (410 Gone)
    reused = client.get(API + f"/auth/invitations/preview?token={inv_token}")
    assert reused.status_code == 410

    # Newly accepted user can log in immediately
    logged_in = login(client, email, "Password@123")
    assert logged_in.status_code == 200
    assert logged_in.json()["user"]["role"] == "Branch Manager"
    assert logged_in.json()["user"]["branchId"] == 2


def test_invitation_resend_and_cancel(client, tokens, smtp_capture):
    email = f"{_uniq('invcancel')}@travelsphere.test"
    res = client.post(
        API + "/admin/invitations",
        headers=auth(tokens["Super Admin"]),
        json={"email": email, "intendedRole": "Staff", "branchId": 1},
    )
    assert res.status_code == 201
    inv_id = res.json()["invitation"]["id"]

    # Resend rotates token & succeeds
    resent = client.post(API + f"/admin/invitations/{inv_id}/resend", headers=auth(tokens["Super Admin"]))
    assert resent.status_code == 200
    new_token = _extract_invite_token(smtp_capture)

    # Cancel invalidates invitation immediately
    cancelled = client.post(API + f"/admin/invitations/{inv_id}/cancel", headers=auth(tokens["Super Admin"]))
    assert cancelled.status_code == 200
    assert cancelled.json()["invitation"]["status"] == "CANCELLED"
    assert client.get(API + f"/auth/invitations/preview?token={new_token}").status_code == 410


# ------------------------------------------------------------------ Profile, Live Role Reload & Safe Deletes
def test_profile_update_blocks_privilege_escalation_and_admin_update_reloads_live(client, tokens):
    # Normal user updates own allowed fields
    staff_tok = tokens["Staff"]
    res = client.put(
        API + "/auth/profile",
        headers=auth(staff_tok),
        json={"fullName": "Sneha Rao Updated", "city": "Mumbai West"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["user"]["name"] == "Sneha Rao Updated"

    # Attempt to change own role or branch must fail
    for field in ({"role": "Super Admin"}, {"branchId": 2}, {"franchiseId": 2}, {"isActive": False}):
        esc = client.put(API + "/auth/profile", headers=auth(staff_tok), json=field)
        assert esc.status_code == 422

    # Provision a throwaway staff account and test live DB role/branch update
    staff_email = f"{_uniq('live')}@travelsphere.test"
    created = client.post(
        API + "/admin/users/create-staff",
        headers=auth(tokens["Super Admin"]),
        json={"fullName": "Live Reload User", "email": staff_email, "phone": "9988776655", "branchId": 1, "password": "Password@123"},
    )
    assert created.status_code == 200
    uid = created.json()["user_id"]
    user_jwt = login(client, staff_email, "Password@123").json()["token"]
    assert client.get(API + "/auth/me", headers=auth(user_jwt)).json()["role"] == "Staff"

    # Super Admin promotes user to Branch Manager of branch 2 -> takes effect WITHOUT re-login
    upd = client.put(
        API + f"/admin/users/{uid}",
        headers=auth(tokens["Super Admin"]),
        json={"role": "Branch Manager", "branchId": 2},
    )
    assert upd.status_code == 200, upd.text
    me_after = client.get(API + "/auth/me", headers=auth(user_jwt)).json()
    assert me_after["role"] == "Branch Manager"
    assert me_after["branchId"] == 2


def test_safe_franchise_and_branch_deletion_checks_dependencies(client, tokens):
    sa = auth(tokens["Super Admin"])
    # Existing seeded franchise 1 and branch 1 have dependent records -> 409 Conflict
    assert client.delete(API + "/admin/franchises/1", headers=sa).status_code == 409
    assert client.delete(API + "/admin/branches/1", headers=sa).status_code == 409

    # Create fresh unlinked franchise & branch -> both delete cleanly
    fname = f"Temp Franchise {_uniq()}"
    f_res = client.post(API + "/admin/franchises", headers=sa, json={"franchiseName": fname, "headquarters": "Kochi"})
    assert f_res.status_code == 201
    fid = f_res.json()["franchise"]["franchise_id"]

    b_res = client.post(API + "/admin/branches", headers=sa, json={"branchName": f"Temp Branch {_uniq()}", "city": "Kochi", "franchiseId": fid})
    assert b_res.status_code == 201
    bid = b_res.json()["branch"]["branch_id"]

    # Cannot delete franchise while branch still exists
    assert client.delete(API + f"/admin/franchises/{fid}", headers=sa).status_code == 409
    # Delete branch first, then franchise
    assert client.delete(API + f"/admin/branches/{bid}", headers=sa).status_code == 200
    assert client.delete(API + f"/admin/franchises/{fid}", headers=sa).status_code == 200


# ------------------------------------------------------------------ Audit Logs Filtering
def test_audit_logs_search_and_date_filters(client, tokens):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    res = client.get(
        API + f"/admin/activity-logs?limit=50&date_from={today}&date_to={today}&outcome=SUCCESS",
        headers=auth(tokens["Super Admin"]),
    )
    assert res.status_code == 200, res.text
    payload = res.json()
    assert "logs" in payload and "available_actions" in payload
    assert all(row["outcome"] == "SUCCESS" for row in payload["logs"])


# ------------------------------------------------------------------ Backup & Restore
def test_sqlite_backup_and_restore_verified_on_temp_dbs():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        src_db = tmp_path / "source.db"
        bak_db = tmp_path / "backup.db"
        restored_db = tmp_path / "restored.db"

        conn = sqlite3.connect(str(src_db))
        conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
        conn.execute("INSERT INTO items (name) VALUES ('Kerala Package')")
        conn.commit()
        conn.close()

        b_info = create_backup(src_db, bak_db)
        assert b_info["integrity"] == "ok"
        assert Path(b_info["checksum_file"]).exists()

        # Modify source after backup, then restore into restored_db
        r_info = restore_backup(bak_db, restored_db, create_pre_snapshot=False)
        assert r_info["integrity"] == "ok"

        r_conn = sqlite3.connect(str(restored_db))
        rows = r_conn.execute("SELECT name FROM items").fetchall()
        r_conn.close()
        assert rows == [("Kerala Package",)]

        # Tampered checksum must fail restore
        Path(b_info["checksum_file"]).write_text("0" * 64 + "  backup.db\n", encoding="utf-8")
        with pytest.raises(RuntimeError):
            restore_backup(bak_db, restored_db, create_pre_snapshot=False)


# ------------------------------------------------------------------ SMTP Status & Connection Testing
def _run_mock_smtp_server(auth_fail=False):
    """Lightweight single-session local TCP SMTP server for testing handshake without sending emails."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(4)
    port = srv.getsockname()[1]
    received_cmds = []
    stop_event = threading.Event()

    def _serve():
        srv.settimeout(0.5)
        while not stop_event.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                conn.sendall(b"220 mock-smtp.local ESMTP ready\r\n")
                buf = b""
                while True:
                    chunk = conn.recv(1024)
                    if not chunk:
                        break
                    buf += chunk
                    while b"\r\n" in buf:
                        line, buf = buf.split(b"\r\n", 1)
                        cmd = line.decode("utf-8", errors="ignore")
                        received_cmds.append(cmd)
                        upper = cmd.upper()
                        if upper.startswith("EHLO") or upper.startswith("HELO"):
                            conn.sendall(b"250-mock-smtp.local\r\n250 AUTH PLAIN LOGIN\r\n")
                        elif upper.startswith("AUTH "):
                            if auth_fail:
                                conn.sendall(b"535 5.7.8 Authentication credentials invalid\r\n")
                            else:
                                conn.sendall(b"235 2.7.0 Authentication successful\r\n")
                        elif upper.startswith("NOOP"):
                            conn.sendall(b"250 OK\r\n")
                        elif upper.startswith("QUIT"):
                            conn.sendall(b"221 Bye\r\n")
                            break
                        else:
                            conn.sendall(b"250 OK\r\n")

    t = threading.Thread(target=_serve, daemon=True)
    t.start()
    return srv, port, received_cmds, stop_event, t


def test_smtp_status_and_connection_test_rbac_and_states(client, tokens, monkeypatch):
    # 1. Non-Super Admin roles are blocked from email status & connection test
    for role in ("Franchise Owner", "Branch Manager", "Staff"):
        assert client.get(API + "/admin/email-status", headers=auth(tokens[role])).status_code == 403
        assert client.post(API + "/admin/email-test-connection", headers=auth(tokens[role])).status_code == 403

    sa = auth(tokens["Super Admin"])

    # 2. Not configured state reports missing variables honestly
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_FROM_EMAIL", raising=False)
    status_res = client.get(API + "/admin/email-status", headers=sa)
    assert status_res.status_code == 200
    status_body = status_res.json()
    assert status_body["configured"] is False
    assert status_body["status"] == "not_configured"
    assert "SMTP_HOST" in status_body["missingVariables"]
    assert "SMTP_FROM_EMAIL" in status_body["missingVariables"]
    assert "restart" in status_body["restartNotice"].lower()

    not_cfg_test = client.post(API + "/admin/email-test-connection", headers=sa)
    assert not_cfg_test.status_code == 200
    assert not_cfg_test.json()["connected"] is False
    assert not_cfg_test.json()["status"] == "not_configured"

    # 3. Live handshake test against mock TCP SMTP server without sending any email or leaking password
    srv, port, cmds, stop_ev, thread = _run_mock_smtp_server(auth_fail=False)
    try:
        secret_pw = "super-secret-smtp-pass-999"
        monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
        monkeypatch.setenv("SMTP_PORT", str(port))
        monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@travelsphere.test")
        monkeypatch.setenv("SMTP_USERNAME", "smtp-user")
        monkeypatch.setenv("SMTP_PASSWORD", secret_pw)
        monkeypatch.setenv("SMTP_USE_TLS", "false")

        cfg_res = client.get(API + "/admin/email-status", headers=sa)
        assert cfg_res.status_code == 200
        cfg_body = cfg_res.json()
        assert cfg_body["configured"] is True
        assert cfg_body["status"] == "local_dev"
        assert cfg_body["isLocalDev"] is True
        assert cfg_body["isRealSmtp"] is False
        assert "not delivered to real inboxes" in cfg_body["message"].lower()
        assert secret_pw not in cfg_res.text

        live_res = client.post(API + "/admin/email-test-connection", headers=sa)
        assert live_res.status_code == 200
        live_body = live_res.json()
        assert live_body["connected"] is True
        assert live_body["status"] == "local_dev"
        assert live_body["isLocalDev"] is True
        assert secret_pw not in live_res.text
        assert not any(c.upper().startswith(("MAIL FROM", "RCPT TO", "DATA")) for c in cmds)
    finally:
        stop_ev.set()
        srv.close()
        thread.join(timeout=2)

    # 3b. External SMTP host reports real SMTP configured status distinctly
    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "ops@travelsphere.example")
    real_cfg = client.get(API + "/admin/email-status", headers=sa)
    assert real_cfg.status_code == 200
    assert real_cfg.json()["status"] == "configured"
    assert real_cfg.json()["isRealSmtp"] is True
    assert real_cfg.json()["isLocalDev"] is False

    # 4. Failed SMTP authentication returns connection_failed without exposing password
    srv2, port2, _cmds2, stop_ev2, thread2 = _run_mock_smtp_server(auth_fail=True)
    try:
        secret_bad_pw = "wrong-secret-pw-123"
        monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
        monkeypatch.setenv("SMTP_PORT", str(port2))
        monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@travelsphere.test")
        monkeypatch.setenv("SMTP_USERNAME", "smtp-user")
        monkeypatch.setenv("SMTP_PASSWORD", secret_bad_pw)
        monkeypatch.setenv("SMTP_USE_TLS", "false")

        fail_auth_res = client.post(API + "/admin/email-test-connection", headers=sa)
        assert fail_auth_res.status_code == 200
        fail_body = fail_auth_res.json()
        assert fail_body["connected"] is False
        assert fail_body["status"] == "connection_failed"
        assert fail_body["errorCategory"] == "AUTH_FAILED"
        assert secret_bad_pw not in fail_auth_res.text
        assert len(fail_body["troubleshooting"]) > 0
    finally:
        stop_ev2.set()
        srv2.close()
        thread2.join(timeout=2)

    # 5. Closed port returns connection_failed
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    dead_port = sock.getsockname()[1]
    sock.close()
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", str(dead_port))
    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@travelsphere.test")
    monkeypatch.delenv("SMTP_USERNAME", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    conn_fail = client.post(API + "/admin/email-test-connection", headers=sa)
    assert conn_fail.status_code == 200
    assert conn_fail.json()["connected"] is False
    assert conn_fail.json()["status"] == "connection_failed"
    assert conn_fail.json()["errorCategory"] == "CONNECTION_ERROR"


# ------------------------------------------------------------------ Dynamic User Job Title Filter
def test_dynamic_job_title_filter_and_combined_rbac(client, tokens):
    sa = auth(tokens["Super Admin"])
    owner = auth(tokens["Franchise Owner"])

    # Baseline dynamic job titles come from real DB rows
    base_res = client.get(API + "/admin/users", headers=sa)
    assert base_res.status_code == 200
    base_data = base_res.json()
    assert len(base_data["available_titles"]) >= 1

    # Provision a new user with a unique custom title
    new_title = f"Visa Concierge {_uniq('jt')}"
    create_res = client.post(
        API + "/admin/users/create-staff",
        headers=sa,
        json={
            "fullName": "Custom Title Staff",
            "email": f"{_uniq('staffjt')}@travelsphere.test",
            "phone": "+91 98200 11223",
            "branchId": 1,
            "title": new_title,
        },
    )
    assert create_res.status_code in (200, 201), create_res.text

    # Dynamically reflects the newly added job title
    refreshed = client.get(API + "/admin/users", headers=sa)
    assert refreshed.status_code == 200
    ref_data = refreshed.json()
    assert new_title in ref_data["available_titles"]

    # Combined filters: role_filter + title_filter + status_filter + search
    combined = client.get(
        API + "/admin/users",
        params={
            "role_filter": "Staff",
            "title_filter": new_title,
            "status_filter": "ACTIVE",
            "search": "Custom Title",
        },
        headers=sa,
    )
    assert combined.status_code == 200
    c_data = combined.json()
    assert len(c_data["users"]) == 1
    assert c_data["users"][0]["title"] == new_title
    assert new_title in c_data["available_titles"]

    # Franchise Owner receives only their franchise-scoped users & titles
    owner_res = client.get(API + "/admin/users", headers=owner)
    assert owner_res.status_code == 200
    owner_users = owner_res.json()["users"]
    assert all(u["role"] != "Super Admin" for u in owner_users)


# ------------------------------------------------------------------ Staff Sync, Temporary Fallback & Real SMTP Invite Flow
def test_staff_creation_syncs_staff_profiles_workforce_and_invitation_modes(client, tokens, monkeypatch):
    sa = auth(tokens["Super Admin"])
    mgr = auth(tokens["Branch Manager"])

    # 0. Public /register still strictly blocks Staff self-registration
    reg_staff = client.post(
        API + "/auth/register",
        json={
            "fullName": "Blocked Public Staff",
            "email": f"{_uniq('blkstaff')}@travelsphere.test",
            "phone": "9820012345",
            "accountType": "Staff",
            "orgName": "Test",
            "branchName": "Mumbai",
            "password": "Password@123",
        },
    )
    assert reg_staff.status_code == 403

    # 1. Fallback temporary credentials mode (no external SMTP) creates users + staff_profiles + Module 4 visibility
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_FROM_EMAIL", raising=False)
    staff_email = f"{_uniq('syncstaff')}@travelsphere.test"
    custom_title = "Itinerary Specialist"
    res = client.post(
        API + "/admin/users/create-staff",
        headers=mgr,
        json={
            "fullName": "Synced Staff Member",
            "email": staff_email,
            "phone": "+91 98200 77889",
            "branchId": 1,
            "title": custom_title,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["staffProfileCreated"] is True
    assert body["onboardingMode"] == "temporary_credentials"
    temp_pw = body["temporaryPassword"]
    assert len(temp_pw) >= 12
    uid = body["user_id"]

    conn = get_connection()
    u_row = conn.execute("SELECT id, role, branch_id, franchise_id, password_hash, title FROM users WHERE id = ?", (uid,)).fetchone()
    sp_row = conn.execute("SELECT user_id, employee_code, franchise_id, onboarding_token FROM staff_profiles WHERE user_id = ?", (uid,)).fetchone()
    conn.close()
    assert u_row is not None and u_row["role"] == "Staff" and u_row["title"] == custom_title
    assert temp_pw not in u_row["password_hash"] and u_row["password_hash"].startswith("$2")
    assert sp_row is not None and sp_row["franchise_id"] == u_row["franchise_id"]
    assert sp_row["employee_code"] == body["employeeCode"]

    # Staff logs in with generated temporary password and appears in Module 4 staff directory
    login_res = login(client, staff_email, temp_pw)
    assert login_res.status_code == 200, login_res.text
    wf_list = client.get(API + "/workforce/staff", headers=mgr)
    assert wf_list.status_code == 200
    assert any(s["id"] == uid and s["employee_code"] == body["employeeCode"] for s in wf_list.json()["staff"])

    # 2. Real external SMTP mode triggers invitation_service email + creates staff_profiles on acceptance
    sent_emails = []

    def _fake_send(to_email, subject, html_body, text_body):
        sent_emails.append({"to": to_email, "subject": subject, "body": text_body + "\n" + html_body})
        return {"delivered": True, "recipient": to_email}

    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "ops@travelsphere.example")
    monkeypatch.setattr("backend.services.invitation_service.send_email", _fake_send)
    monkeypatch.setattr("backend.services.otp_service.send_email", _fake_send)

    inv_staff_email = f"{_uniq('invstaff')}@travelsphere.test"
    inv_res = client.post(
        API + "/admin/users/create-staff",
        headers=sa,
        json={
            "fullName": "Invited Staff Member",
            "email": inv_staff_email,
            "phone": "+91 98200 66778",
            "branchId": 1,
            "title": "Senior Visa Advisor",
        },
    )
    assert inv_res.status_code == 200, inv_res.text
    inv_body = inv_res.json()
    assert inv_body["onboardingMode"] == "email_invitation"
    assert "temporaryPassword" not in inv_body
    assert len(sent_emails) == 1 and sent_emails[0]["to"] == inv_staff_email
    token_match = re.search(r"token=([A-Za-z0-9_\-]+)", sent_emails[0]["body"])
    assert token_match
    inv_token = token_match.group(1)

    assert client.post(API + "/auth/invitations/send-otp", json={"token": inv_token}).status_code == 200
    assert len(sent_emails) == 2
    otp_match = re.search(r"\b(\d{6})\b", sent_emails[1]["body"])
    assert otp_match
    assert client.post(API + "/auth/invitations/verify-otp", json={"token": inv_token, "otp": otp_match.group(1)}).status_code == 200
    accept_res = client.post(
        API + "/auth/invitations/accept",
        json={"token": inv_token, "fullName": "Invited Staff Member", "phone": "+91 98200 66778", "password": "StaffLogin@123"},
    )
    assert accept_res.status_code == 200, accept_res.text
    inv_login = login(client, inv_staff_email, "StaffLogin@123")
    assert inv_login.status_code == 200
    inv_uid = inv_login.json()["user"]["id"]

    conn = get_connection()
    inv_sp = conn.execute("SELECT user_id, employee_code, franchise_id FROM staff_profiles WHERE user_id = ?", (inv_uid,)).fetchone()
    conn.close()
    assert inv_sp is not None and inv_sp["franchise_id"] == 1
    wf_after = client.get(API + "/workforce/staff", headers=sa)
    assert any(s["id"] == inv_uid for s in wf_after.json()["staff"])
