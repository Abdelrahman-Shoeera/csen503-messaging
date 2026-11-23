"""ConnectionManager: tracks online users and their sockets; handles disconnects.

Owner: Abdelrahman Shoeera
"""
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
        """Accept the socket and remember it under the username."""
        await ws.accept()
        self.active[user] = ws
        metrics.record_connect()
        print(f"[+] {user} connected ({len(self.active)} online)")

    def disconnect(self, user: str):
        """Forget a user. Safe to call even if they are already gone."""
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
            self.disconnect(user)
            return False
