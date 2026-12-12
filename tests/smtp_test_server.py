"""A minimal real SMTP server for tests (stdlib only).

Listens on localhost, speaks enough SMTP (EHLO / MAIL FROM / RCPT TO /
DATA / QUIT) to prove, over a real socket, that Nova actually sends a
reset email to the registered address — and to capture the message so
the test can read the code out of the delivered email, the way the
user would.

It deliberately does NOT offer STARTTLS (no certificate in tests), so
callers must pass smtp={"tls": False}. Production Gmail uses STARTTLS
(the default); the no-TLS path exists only for local test servers.
"""

from __future__ import annotations

import socketserver
import threading


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 localhost test SMTP\r\n")
        mail_from = None
        rcpt_to: list[str] = []
        while True:
            line = self.rfile.readline()
            if not line:
                return
            cmd = line.decode("utf-8", "replace").strip()
            upper = cmd.upper()
            if upper.startswith("EHLO") or upper.startswith("HELO"):
                self.wfile.write(b"250-localhost\r\n"
                                 b"250 AUTH LOGIN PLAIN\r\n")
            elif upper.startswith("AUTH LOGIN"):
                self.wfile.write(b"334 VXNlcm5hbWU6\r\n")
                self.rfile.readline()
                self.wfile.write(b"334 UGFzc3dvcmQ6\r\n")
                self.rfile.readline()
                self.wfile.write(b"235 2.7.0 Authentication successful\r\n")
            elif upper.startswith("AUTH PLAIN"):
                self.wfile.write(b"235 2.7.0 Authentication successful\r\n")
            elif upper.startswith("MAIL FROM:"):
                mail_from = cmd[len("MAIL FROM:"):].strip().strip("<>")
                self.wfile.write(b"250 OK\r\n")
            elif upper.startswith("RCPT TO:"):
                rcpt_to.append(cmd[len("RCPT TO:"):].strip().strip("<>"))
                self.wfile.write(b"250 OK\r\n")
            elif upper == "DATA":
                self.wfile.write(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                chunks: list[bytes] = []
                while True:
                    data_line = self.rfile.readline()
                    if not data_line:
                        return
                    if data_line == b".\r\n":
                        break
                    chunks.append(data_line)
                self.server.messages.append({
                    "from": mail_from, "to": list(rcpt_to),
                    "data": b"".join(chunks).decode("utf-8", "replace"),
                })
                mail_from = None
                rcpt_to = []
                self.wfile.write(b"250 OK: message queued\r\n")
            elif upper == "QUIT":
                self.wfile.write(b"221 Bye\r\n")
                return
            elif upper in ("RSET", "NOOP"):
                self.wfile.write(b"250 OK\r\n")
            else:
                self.wfile.write(b"502 Command not implemented\r\n")


class TestSMTPServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.messages: list[dict] = []

    @property
    def port(self) -> int:
        return self.server_address[1]

    def __enter__(self):
        self._thread = threading.Thread(target=self.serve_forever,
                                        kwargs={"poll_interval": 0.05},
                                        daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self.shutdown()
        self.server_close()
        return False
