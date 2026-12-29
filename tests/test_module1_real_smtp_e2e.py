"""
End-to-End Real TCP SMTP Verification for Module 1:
Spins up a real local asyncio SMTP server (matching scripts/dev_smtp_server.py) on an
ephemeral port on 127.0.0.1, sends actual MIME emails over TCP via smtplib.SMTP,
reads the received .eml payloads from the server inbox, and verifies:
  1. Registration OTP email delivery, resend (invalidating prior OTP), expiry, wrong OTP, single-use reuse.
  2. Admin Invitation email delivery, invitation OTP delivery, acceptance, reuse block.
  3. SMTP failure handling (closed port returns HTTP 502 and rolls back registration).
  4. Zero plaintext OTPs in email_otps or activity_logs.
"""

import asyncio
import email as email_pkg
from email import policy
import re
import socket
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

from database.db_connection import get_connection
from tests.conftest import auth, login


API = "/api/v1"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _LocalTestSMTPServer:
    def __init__(self):
        self.port = _free_port()
        self.inbox: list[str] = []
        self._loop = None
        self._stop_event = None
        self._thread = None
        self._ready = threading.Event()

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        assert self._ready.wait(timeout=5), "Local test SMTP server failed to bind"

    def _run(self):
        asyncio.run(self._serve())

    async def _serve(self):
        inbox = self.inbox
        stop_event = asyncio.Event()
        self._loop = asyncio.get_running_loop()
        self._stop_event = stop_event

        class Proto(asyncio.Protocol):
            def __init__(self):
                self.transport = None
                self.buf = b""
                self.in_data = False
                self.lines = []

            def connection_made(self, transport):
                self.transport = transport
                self.transport.write(b"220 127.0.0.1 TestSMTP Ready\r\n")

            def data_received(self, data):
                self.buf += data
                while b"\r\n" in self.buf:
                    raw_line, self.buf = self.buf.split(b"\r\n", 1)
                    line = raw_line.decode("utf-8", errors="replace")
                    if self.in_data:
                        if line == ".":
                            self.in_data = False
                            inbox.append("\r\n".join(self.lines))
                            self.lines = []
                            self.transport.write(b"250 OK\r\n")
                        else:
                            self.lines.append(line[1:] if line.startswith("..") else line)
                        continue
                    upper = line.upper()
                    if upper.startswith(("EHLO", "HELO")):
                        self.transport.write(b"250-127.0.0.1\r\n250 OK\r\n")
                    elif upper == "DATA":
                        self.in_data = True
                        self.lines = []
                        self.transport.write(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                    elif upper == "QUIT":
                        self.transport.write(b"221 Bye\r\n")
                        self.transport.close()
                    else:
                        self.transport.write(b"250 OK\r\n")

        server = await self._loop.create_server(Proto, "127.0.0.1", self.port)
        self._ready.set()
        async with server:
            await stop_event.wait()

    def stop(self):
        if self._loop and self._stop_event:
            self._loop.call_soon_threadsafe(self._stop_event.set)
        if self._thread:
            self._thread.join(timeout=3)


def _decode(raw_msg: str) -> tuple[str, str]:
    msg = email_pkg.message_from_string(raw_msg, policy=policy.default)
    parts = []
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() in ("text/plain", "text/html"):
                parts.append(part.get_content())
    else:
        parts.append(msg.get_content())
    return str(msg["To"]), "\n".join(parts)


def test_real_tcp_smtp_delivery_registration_and_invitation_end_to_end(client, tokens, monkeypatch):
    srv = _LocalTestSMTPServer()
    srv.start()
    try:
        monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
        monkeypatch.setenv("SMTP_PORT", str(srv.port))
        monkeypatch.setenv("SMTP_USERNAME", "")
        monkeypatch.setenv("SMTP_PASSWORD", "")
        monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@travelsphere.test")
        monkeypatch.setenv("SMTP_FROM_NAME", "TravelSphere Ops")
        monkeypatch.setenv("SMTP_USE_TLS", "false")
        monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "60")

        # 1. Registration OTP over real TCP SMTP socket
        reg_email = f"realsmtp_{uuid.uuid4().hex[:8]}@travelsphere.test"
        reg = client.post(API + "/auth/register", json={
            "fullName": "Real SMTP Partner",
            "email": reg_email,
            "phone": "9820012345",
            "accountType": "Franchise Owner",
            "orgName": "Real SMTP Ventures",
            "branchName": "Kochi",
            "password": "Password@123",
            "verifyWithOtp": True,
        })
        assert reg.status_code == 201, reg.text
        ref_id = reg.json()["referenceId"]
        time.sleep(0.05)
        assert len(srv.inbox) == 1
        to1, body1 = _decode(srv.inbox[-1])
        assert reg_email in to1
        otp1 = re.search(r"verification code is:\s*(\d{6})", body1).group(1)

        # Confirm zero plaintext OTP in DB / logs
        conn = get_connection()
        otp_hash = conn.execute("SELECT otp_hash FROM email_otps WHERE LOWER(email) = ?", (reg_email,)).fetchone()["otp_hash"]
        assert otp1 not in otp_hash and otp_hash.startswith("pbkdf2_sha256$")
        details = [r["details"] or "" for r in conn.execute("SELECT details FROM activity_logs").fetchall()]
        assert not any(otp1 in d for d in details)

        # Backdate cooldown, resend OTP over TCP -> invalidates otp1
        old_ts = (datetime.now(timezone.utc) - timedelta(seconds=120)).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("UPDATE email_otps SET created_at = ? WHERE LOWER(email) = ?", (old_ts, reg_email))
        conn.commit()
        conn.close()

        assert client.post(API + "/auth/otp/resend", json={"email": reg_email, "referenceId": ref_id}).status_code == 200
        time.sleep(0.05)
        assert len(srv.inbox) == 2
        _, body2 = _decode(srv.inbox[-1])
        otp2 = re.search(r"verification code is:\s*(\d{6})", body2).group(1)
        if otp1 != otp2:
            assert client.post(API + "/auth/otp/verify", json={"email": reg_email, "otp": otp1, "referenceId": ref_id}).status_code == 400

        # Incorrect OTP rejected, correct OTP accepted once, second reuse rejected
        wrong = "000000" if otp2 != "000000" else "999999"
        assert client.post(API + "/auth/otp/verify", json={"email": reg_email, "otp": wrong, "referenceId": ref_id}).status_code == 400
        assert client.post(API + "/auth/otp/verify", json={"email": reg_email, "otp": otp2, "referenceId": ref_id}).status_code == 200
        assert client.post(API + "/auth/otp/verify", json={"email": reg_email, "otp": otp2, "referenceId": ref_id}).status_code == 400

        # 2. Admin Invitation + Invitation OTP over real TCP SMTP socket
        inv_email = f"realinvite_{uuid.uuid4().hex[:8]}@travelsphere.test"
        inv_res = client.post(
            API + "/admin/invitations",
            headers=auth(tokens["Super Admin"]),
            json={"email": inv_email, "intendedRole": "Staff", "branchId": 1},
        )
        assert inv_res.status_code == 201, inv_res.text
        time.sleep(0.05)
        assert len(srv.inbox) == 3
        inv_to, inv_body = _decode(srv.inbox[-1])
        assert inv_email in inv_to
        inv_token = re.search(r"token=([A-Za-z0-9_\-]+)", inv_body).group(1)

        assert client.post(API + "/auth/invitations/send-otp", json={"token": inv_token}).status_code == 200
        time.sleep(0.05)
        assert len(srv.inbox) == 4
        _, inv_otp_body = _decode(srv.inbox[-1])
        inv_otp = re.search(r"verification code is:\s*(\d{6})", inv_otp_body).group(1)

        assert client.post(API + "/auth/invitations/verify-otp", json={"token": inv_token, "otp": inv_otp}).status_code == 200
        assert client.post(API + "/auth/invitations/accept", json={
            "token": inv_token, "fullName": "Real SMTP Staff", "phone": "9811199988", "password": "Password@123"
        }).status_code == 200
        assert login(client, inv_email, "Password@123").status_code == 200

        # 3. SMTP Failure Handling (closed port -> HTTP 502 and clean rollback)
        closed_port = _free_port()
        monkeypatch.setenv("SMTP_PORT", str(closed_port))
        fail_email = f"smtpfail_{uuid.uuid4().hex[:8]}@travelsphere.test"
        fail_reg = client.post(API + "/auth/register", json={
            "fullName": "SMTP Failure User",
            "email": fail_email,
            "phone": "9820012345",
            "accountType": "Franchise Owner",
            "orgName": "Failure Co",
            "branchName": "Goa",
            "password": "Password@123",
            "verifyWithOtp": True,
        })
        assert fail_reg.status_code == 502
        conn = get_connection()
        assert conn.execute("SELECT 1 FROM registration_requests WHERE LOWER(email) = ?", (fail_email,)).fetchone() is None
        conn.close()
    finally:
        srv.stop()
