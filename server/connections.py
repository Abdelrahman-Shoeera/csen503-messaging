"""Keeps track of which users are online, their WebSocket and their protocol.

Owner: Abdelrahman Shoeera (protocol support added by Seif Ehab)
"""
from fastapi import WebSocket

from server.metrics import metrics
from server.protocols.base import Protocol


class ConnectionManager:
    def __init__(self):
        # username -> (that user's open WebSocket, the protocol that phone speaks)
        self.active: dict[str, tuple[WebSocket, Protocol]] = {}

    async def connect(self, user: str, ws: WebSocket, proto: Protocol):
        """Accept the socket and remember it (and its protocol) under the username.

        If the user is already connected (e.g. the phone reconnected before the
        server noticed the old connection died), the new socket replaces the old.
        """
        await ws.accept()
        old = self.active.get(user)
        self.active[user] = (ws, proto)
        if old is not None:
            try:
                await old[0].close()
            except Exception:
                pass
        metrics.record_connect()
        print(f"[+] {user} connected via {type(proto).__name__} ({len(self.active)} online)")

    def disconnect(self, user: str, ws: WebSocket):
        """Forget a user, but only if `ws` is still their current socket.

        Without this check, an old dead socket closing late would remove the
        user's NEW connection, and they'd stop receiving messages.
        """
        entry = self.active.get(user)
        if entry is None or entry[0] is not ws:
            return
        self.active.pop(user, None)
        print(f"[-] {user} disconnected ({len(self.active)} online)")

    async def send_to(self, user: str, msg: dict) -> bool:
        """Encode msg in the protocol THIS user speaks and send it.

        Returns False if they are offline or the send failed.
        """
        entry = self.active.get(user)
        if entry is None:
            return False
        ws, proto = entry
        try:
            frame = proto.encode(msg)
        except Exception as e:
            print(f"[!] could not encode {msg.get('type')} for {user}: {e}")
            return False
        try:
            if proto.binary:
                await ws.send_bytes(frame)
                metrics.record_out(len(frame))
            else:
                await ws.send_text(frame)
                metrics.record_out(len(frame.encode()))
            return True
        except Exception:
            # Their socket died without us noticing: drop only them.
            self.disconnect(user, ws)
            return False
