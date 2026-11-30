"""Keeps track of which users are online and their WebSocket.

Owner: Abdelrahman Shoeera
"""
from fastapi import WebSocket

from server.metrics import metrics


class ConnectionManager:
    def __init__(self):
        # username -> that user's open WebSocket
        self.active: dict[str, WebSocket] = {}

    async def connect(self, user: str, ws: WebSocket):
        """Accept the socket and remember it under the username.

        If the user is already connected (e.g. the phone reconnected before the
        server noticed the old connection died), the new socket replaces the old.
        """
        await ws.accept()
        old = self.active.get(user)
        self.active[user] = ws
        if old is not None:
            try:
                await old.close()
            except Exception:
                pass
        metrics.record_connect()
        print(f"[+] {user} connected ({len(self.active)} online)")

    def disconnect(self, user: str, ws: WebSocket):
        """Forget a user, but only if `ws` is still their current socket.

        Without this check, an old dead socket closing late would remove the
        user's NEW connection, and they'd stop receiving messages.
        """
        if self.active.get(user) is not ws:
            return
        self.active.pop(user, None)
        print(f"[-] {user} disconnected ({len(self.active)} online)")

    async def send_to(self, user: str, data: str) -> bool:
        """Send text to one user. Returns False if they are offline or the send failed."""
        ws = self.active.get(user)
        if ws is None:
            return False
        try:
            await ws.send_text(data)
            metrics.record_out(len(data.encode()))
            return True
        except Exception:
            # Their socket died without us noticing: drop only them.
            self.disconnect(user, ws)
            return False