"""
TRAVELSPHERE OPS - Local Development SMTP Capture Server
Standalone stdlib SMTP server for local development testing of OTP & invitation emails.
Listens on 127.0.0.1:1025, prints received messages, and saves raw .eml payloads to
logs/dev_emails/ for manual inspection during local testing. Never run in production.
"""

import asyncio
import email
from email import policy
import os
from datetime import datetime, timezone
from pathlib import Path


DEV_EMAIL_DIR = Path(__file__).resolve().parent.parent / "logs" / "dev_emails"


class _SMTPProtocol(asyncio.Protocol):
    def __init__(self):
        self.transport = None
        self.buffer = b""
        self.in_data = False
        self.data_lines = []
        self.mail_from = ""
        self.rcpt_tos = []

    def connection_made(self, transport):
        self.transport = transport
        self.transport.write(b"220 localhost TravelSphere Dev SMTP Ready\r\n")

    def data_received(self, data):
        self.buffer += data
        while b"\r\n" in self.buffer:
            line_bytes, self.buffer = self.buffer.split(b"\r\n", 1)
            line = line_bytes.decode("utf-8", errors="replace")
            if self.in_data:
                if line == ".":
                    self.in_data = False
                    raw_msg = "\r\n".join(self.data_lines)
                    self._handle_message(raw_msg)
                    self.data_lines = []
                    self.transport.write(b"250 OK\r\n")
                else:
                    self.data_lines.append(line[1:] if line.startswith("..") else line)
                continue

            upper = line.upper()
            if upper.startswith("EHLO") or upper.startswith("HELO"):
                self.transport.write(b"250-localhost\r\n250 OK\r\n")
            elif upper.startswith("MAIL FROM:"):
                self.mail_from = line[10:].strip()
                self.transport.write(b"250 OK\r\n")
            elif upper.startswith("RCPT TO:"):
                self.rcpt_tos.append(line[8:].strip())
                self.transport.write(b"250 OK\r\n")
            elif upper == "DATA":
                self.in_data = True
                self.data_lines = []
                self.transport.write(b"354 End data with <CR><LF>.<CR><LF>\r\n")
            elif upper == "QUIT":
                self.transport.write(b"221 Bye\r\n")
                self.transport.close()
            elif upper == "NOOP":
                self.transport.write(b"250 OK\r\n")
            elif upper == "RSET":
                self.mail_from = ""
                self.rcpt_tos = []
                self.transport.write(b"250 OK\r\n")
            else:
                self.transport.write(b"250 OK\r\n")

    def _handle_message(self, raw_msg: str):
        DEV_EMAIL_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        out_file = DEV_EMAIL_DIR / f"{ts}.eml"
        out_file.write_text(raw_msg, encoding="utf-8")
        parsed = email.message_from_string(raw_msg, policy=policy.default)
        print(f"\n[DEV SMTP] Received email -> To: {parsed['To']} | Subject: {parsed['Subject']}")
        print(f"[DEV SMTP] Saved EML: {out_file}")


async def serve(host: str = "127.0.0.1", port: int = 1025):
    loop = asyncio.get_running_loop()
    server = await loop.create_server(_SMTPProtocol, host, port)
    print(f"TravelSphere Dev SMTP server listening on {host}:{port}")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    h = os.getenv("DEV_SMTP_HOST", "127.0.0.1")
    p = int(os.getenv("DEV_SMTP_PORT", "1025"))
    try:
        asyncio.run(serve(h, p))
    except KeyboardInterrupt:
        print("\nStopped dev SMTP server.")
