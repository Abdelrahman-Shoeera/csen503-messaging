"""Shared helpers for the benchmark scripts: accounts, bench clients, statistics.

Owner: Abdelrahman Shoeera

Run every benchmark from the repo root while the server is running, e.g.
    python -m bench.latency
Set BENCH_HOST to test over Wi-Fi from another laptop: BENCH_HOST=172.20.10.2:8000
"""
import asyncio
import csv
import json
import os
import statistics
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor

import websockets

from server.protocols.binary_proto import BinaryProtocol
from server.protocols.json_proto import JsonProtocol

HOST = os.environ.get("BENCH_HOST", "127.0.0.1:8000")
PASSWORD = "benchpass"
PROTOCOLS = {"json": JsonProtocol(), "bin": BinaryProtocol()}
RESULTS_DIR = os.path.join(os.path.dirname(__file__), "results")


# ---------- HTTP: accounts and groups ----------

def _post(path: str, body: dict, token: str = "") -> tuple[int, dict]:
    req = urllib.request.Request(
        f"http://{HOST}{path}", data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    try:
        with urllib.request.urlopen(req) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def get_token(username: str) -> str:
    """Register the bench user, or log in if it already exists from an earlier run."""
    status, data = _post("/api/register", {"username": username, "password": PASSWORD})
    if status != 200:
        status, data = _post("/api/login", {"username": username, "password": PASSWORD})
    if status != 200:
        raise RuntimeError(f"could not log in {username}: {data}")
    return data["token"]


def get_tokens(usernames: list[str]) -> list[str]:
    """Log in many users in parallel (each password check takes ~0.1 s on purpose)."""
    with ThreadPoolExecutor(max_workers=16) as pool:
        return list(pool.map(get_token, usernames))


def create_group(token: str, title: str, members: list[str]) -> str:
    status, data = _post("/api/groups", {"title": title, "members": members}, token)
    if status != 200:
        raise RuntimeError(f"could not create group: {data}")
    return data["chat"]


# ---------- A scripted phone ----------

class BenchClient:
    """Connects like a phone, sends messages, and timestamps every ack and deliver."""

    def __init__(self, username: str, token: str, proto: str = "json"):
        self.username = username
        self.token = token
        self.proto_name = proto
        self.proto = PROTOCOLS[proto]
        self.ws = None
        self.reader_task = None
        self.ack_waiters: dict[str, asyncio.Future] = {}
        self.sync_waiter: asyncio.Future | None = None
        self.on_deliver = None          # callback(msg, receive_time)

    async def connect(self):
        url = f"ws://{HOST}/ws/{self.proto_name}?token={self.token}"
        self.ws = await websockets.connect(url, max_size=None)
        self.reader_task = asyncio.create_task(self._reader())

    async def _reader(self):
        try:
            async for frame in self.ws:
                now = time.perf_counter()
                msg = self.proto.decode(frame)
                if msg["type"] == "ack":
                    waiter = self.ack_waiters.pop(msg["msg_id"], None)
                    if waiter and not waiter.done():
                        waiter.set_result(now)
                elif msg["type"] == "deliver" and self.on_deliver:
                    self.on_deliver(msg, now)
                elif msg["type"] == "sync_resp" and self.sync_waiter and not self.sync_waiter.done():
                    self.sync_waiter.set_result(msg["messages"])
        except websockets.ConnectionClosed:
            pass

        
    async def send(self, to: str, body: str) -> tuple[str, float, asyncio.Future]:
        """Send one chat message. Returns (msg_id, send_time, future resolving at ack time)."""
        msg_id = str(uuid.uuid4())
        waiter = asyncio.get_running_loop().create_future()
        self.ack_waiters[msg_id] = waiter
        frame = self.proto.encode({"type": "msg", "msg_id": msg_id, "to": to,
                                   "ts": int(time.time() * 1000), "body": body})
        sent_at = time.perf_counter()
        await self.ws.send(frame)
        return msg_id, sent_at, waiter

    async def sync(self) -> list[dict]:
        """Ask for the full history, like a phone that just reconnected."""
        self.sync_waiter = asyncio.get_running_loop().create_future()
        await self.ws.send(self.proto.encode({"type": "sync", "last_seqs": {}}))
        return await asyncio.wait_for(self.sync_waiter, 30)

    
    async def close(self):
        if self.ws:
            await self.ws.close()
        if self.reader_task:
            await asyncio.wait([self.reader_task], timeout=2)


# ---------- Statistics and CSV ----------

def percentile(values: list[float], p: float) -> float:
    """p-th percentile (0-100) with linear interpolation."""
    s = sorted(values)
    if not s:
        return float("nan")
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def summarize(values_ms: list[float]) -> dict:
    return {
        "count": len(values_ms),
        "mean_ms": round(statistics.fmean(values_ms), 3) if values_ms else float("nan"),
        "p50_ms": round(percentile(values_ms, 50), 3),
        "p95_ms": round(percentile(values_ms, 95), 3),
        "p99_ms": round(percentile(values_ms, 99), 3),
        "max_ms": round(max(values_ms), 3) if values_ms else float("nan"),
    }


def write_csv(name: str, rows: list[dict]):
    os.makedirs(RESULTS_DIR, exist_ok=True)
    path = os.path.join(RESULTS_DIR, name)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"saved {path}")