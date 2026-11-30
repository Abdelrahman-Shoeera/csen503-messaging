"""Live server statistics for monitoring and debugging.

Owner: Abdelrahman Shoeera
"""
import time
from collections import deque

WINDOW = 10  # seconds used to calculate the "per second" rates


class Metrics:
    def __init__(self):
        self.started = time.time()
        self.total_connections = 0   # every connect since the server started
        self.msgs_in = 0             # messages received from phones
        self.msgs_out = 0            # messages sent to phones
        self.bytes_in = 0
        self.bytes_out = 0
        # Recent events as (time, "in"/"out", size), for the per-second rates
        self.recent = deque()

    def record_connect(self):
        self.total_connections += 1

    def record_in(self, nbytes: int):
        self.msgs_in += 1
        self.bytes_in += nbytes
        self.recent.append((time.time(), "in", nbytes))

    def record_out(self, nbytes: int):
        self.msgs_out += 1
        self.bytes_out += nbytes
        self.recent.append((time.time(), "out", nbytes))

    def _drop_old(self):
        """Forget events older than WINDOW seconds."""
        cutoff = time.time() - WINDOW
        while self.recent and self.recent[0][0] < cutoff:
            self.recent.popleft()

    def snapshot(self, online_users: list[str]) -> dict:
        """Everything the dashboard shows, as one dict."""
        self._drop_old()
        in_msgs = sum(1 for _, d, _ in self.recent if d == "in")
        out_msgs = sum(1 for _, d, _ in self.recent if d == "out")
        in_bytes = sum(n for _, d, n in self.recent if d == "in")
        out_bytes = sum(n for _, d, n in self.recent if d == "out")
        return {
            "uptime_s": round(time.time() - self.started),
            "active_connections": len(online_users),
            "online_users": online_users,
            "total_connections": self.total_connections,
            "msgs_in": self.msgs_in,
            "msgs_out": self.msgs_out,
            "bytes_in": self.bytes_in,
            "bytes_out": self.bytes_out,
            "msgs_in_per_s": round(in_msgs / WINDOW, 2),
            "msgs_out_per_s": round(out_msgs / WINDOW, 2),
            "bytes_in_per_s": round(in_bytes / WINDOW, 1),
            "bytes_out_per_s": round(out_bytes / WINDOW, 1),
        }


# One shared Metrics object for the whole server
metrics = Metrics()