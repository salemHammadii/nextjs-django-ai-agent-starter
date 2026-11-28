"""A tiny IMAP server for tests: just enough protocol for `imaplib` to work against.

It speaks real IMAP over a real socket (LOGIN, SELECT, UID SEARCH UNSEEN, UID FETCH
BODY.PEEK[], UID STORE +FLAGS, LOGOUT), so the transport is tested for real without
needing Dovecot or GreenMail.
"""
from __future__ import annotations

import socketserver
import threading


class _Handler(socketserver.StreamRequestHandler):
    def reply(self, text: str) -> None:
        self.wfile.write(text.encode() + b"\r\n")

    def handle(self) -> None:
        box: FakeImapServer = self.server  # type: ignore[assignment]
        self.reply("* OK fake IMAP ready")
        for raw in self.rfile:
            line = raw.decode().strip()
            if not line:
                continue
            tag, _, rest = line.partition(" ")
            command = rest.upper()
            if command.startswith("CAPABILITY"):
                self.reply("* CAPABILITY IMAP4rev1")
                self.reply(f"{tag} OK CAPABILITY completed")
            elif command.startswith("LOGIN"):
                ok = box.password is None or rest.split()[-1].strip('"') == box.password
                self.reply(f"{tag} OK LOGIN completed" if ok else f"{tag} NO invalid credentials")
            elif command.startswith("SELECT"):
                self.reply(f"* {len(box.messages)} EXISTS")
                self.reply(f"{tag} OK [READ-WRITE] SELECT completed")
            elif command.startswith("UID SEARCH"):
                unseen = [str(uid) for uid, (_raw, seen) in sorted(box.messages.items()) if not seen]
                self.reply("* SEARCH " + " ".join(unseen))
                self.reply(f"{tag} OK SEARCH completed")
            elif command.startswith("UID FETCH"):
                uid = int(rest.split()[2])
                body = box.messages[uid][0]
                self.wfile.write(f"* {uid} FETCH (UID {uid} BODY[] {{{len(body)}}}\r\n".encode() + body + b")\r\n")
                self.reply(f"{tag} OK FETCH completed")
            elif command.startswith("UID STORE"):
                uid = int(rest.split()[2])
                body, _seen = box.messages[uid]
                box.messages[uid] = (body, True)
                self.reply(f"* {uid} FETCH (FLAGS (\\Seen))")
                self.reply(f"{tag} OK STORE completed")
            elif command.startswith("LOGOUT"):
                self.reply("* BYE bye")
                self.reply(f"{tag} OK LOGOUT completed")
                return
            else:
                self.reply(f"{tag} OK")


class FakeImapServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, password: str | None = None):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.password = password
        self.messages: dict[int, tuple[bytes, bool]] = {}  # uid -> (raw, seen)
        self._next_uid = 1
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def port(self) -> int:
        return self.server_address[1]

    def add(self, raw: bytes, seen: bool = False) -> int:
        uid = self._next_uid
        self._next_uid += 1
        self.messages[uid] = (raw, seen)
        return uid

    def unseen(self) -> list[int]:
        return [uid for uid, (_raw, seen) in self.messages.items() if not seen]

    def close(self) -> None:
        self.shutdown()
        self.server_close()


def rfc822(
    *,
    sender: str = "admin@example.com",
    subject: str = "Question",
    body: str = "What can you do?",
    message_id: str = "<m1@example.com>",
    extra: dict[str, str] | None = None,
) -> bytes:
    headers = {"From": sender, "To": "assistant@example.com", "Subject": subject, "Message-ID": message_id, **(extra or {})}
    head = "".join(f"{name}: {value}\r\n" for name, value in headers.items())
    return (head + "Content-Type: text/plain; charset=utf-8\r\n\r\n" + body + "\r\n").encode()
