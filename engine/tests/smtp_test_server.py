"""Minimal SMTP server that stores received messages, for email delivery tests."""

import socketserver
import sys
import threading
from email import message_from_bytes, policy
from email.message import Message


class _Handler(socketserver.StreamRequestHandler):
    server: "SmtpTestServer"

    def _reply(self, line: str) -> None:
        self.wfile.write(f"{line}\r\n".encode("ascii"))

    def handle(self) -> None:
        self._reply("220 ctc-test ESMTP")

        while line := self.rfile.readline(4096):
            command = line.decode("ascii", "replace").strip()
            verb = command.split(" ", 1)[0].upper()

            if verb in {"EHLO", "HELO"}:
                self._reply("250 ctc-test")
            elif verb in {"MAIL", "RCPT", "RSET", "NOOP"}:
                self._reply("250 OK")
            elif verb == "DATA":
                self._reply("354 End data with <CR><LF>.<CR><LF>")
                self.server.store(self._read_data())
                self._reply("250 OK")
            elif verb == "QUIT":
                self._reply("221 Bye")
                return
            else:
                self._reply("502 Command not implemented")

    def _read_data(self) -> bytes:
        lines: list[bytes] = []

        while (line := self.rfile.readline(65536)) not in {b".\r\n", b""}:
            lines.append(line[1:] if line.startswith(b"..") else line)

        return b"".join(lines)


class SmtpTestServer(socketserver.ThreadingTCPServer):
    """Accept SMTP sessions on a local port and keep every delivered message."""

    daemon_threads = True
    allow_reuse_address = True
    print_messages = False

    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        super().__init__((host, port), _Handler)
        self.messages: list[Message] = []
        self.received = threading.Condition()

    def store(self, data: bytes) -> None:
        with self.received:
            self.messages.append(message_from_bytes(data, policy=policy.default))
            self.received.notify_all()

            if self.print_messages:
                sys.stdout.write(data.decode("utf-8", "replace") + "\n")
                sys.stdout.flush()

    def wait_for_messages(self, count: int, timeout: float) -> bool:
        with self.received:
            return self.received.wait_for(lambda: len(self.messages) >= count, timeout)

    @property
    def port(self) -> int:
        port: int = self.server_address[1]
        return port

    def start(self) -> None:
        threading.Thread(target=self.serve_forever, daemon=True).start()


if __name__ == "__main__":
    server = SmtpTestServer("0.0.0.0", 1025)
    server.print_messages = True
    server.serve_forever()
