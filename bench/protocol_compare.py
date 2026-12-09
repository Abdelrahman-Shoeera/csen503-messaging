"""Metric 3: P1 (JSON) vs P2 (binary).

Owner: Selim Ramzy

  1. Size: bytes on the wire for typical messages, in each protocol
  2. Speed: time to encode + decode one deliver message (CPU only, no network)
Latency over the network for both protocols comes from bench.latency.

    python -m bench.protocol_compare
"""
import timeit
import uuid

from bench.common import PROTOCOLS, write_csv

MID = str(uuid.uuid4())
TS = 1764500000123


def deliver(body: str) -> dict:
    return {"type": "deliver", "msg_id": MID, "from": "seif", "chat": "dm:ali:seif",
            "seq": 42, "ts": TS, "body": body}


EXAMPLES = {
    "msg (short)": {"type": "msg", "msg_id": MID, "to": "seif", "ts": TS, "body": "hi"},
    "msg (100 chars)": {"type": "msg", "msg_id": MID, "to": "seif", "ts": TS, "body": "x" * 100},
    "ack": {"type": "ack", "msg_id": MID, "chat": "dm:ali:seif", "seq": 42},
    "deliver (short)": deliver("hi"),
    "sync_resp (20 msgs)": {"type": "sync_resp", "messages": [deliver(f"message {i}") for i in range(20)]},
}


def size(proto, msg) -> int:
    frame = proto.encode(msg)
    return len(frame.encode()) if isinstance(frame, str) else len(frame)


def main():
    size_rows = []
    for name, msg in EXAMPLES.items():
        j, b = size(PROTOCOLS["json"], msg), size(PROTOCOLS["bin"], msg)
        size_rows.append({"message": name, "json_bytes": j, "binary_bytes": b,
                          "binary_saving_pct": round(100 * (1 - b / j), 1)})
        print(f"{name:<20} JSON {j:>5} B   binary {b:>5} B   ({size_rows[-1]['binary_saving_pct']}% smaller)")
    write_csv("protocol_sizes.csv", size_rows)

    speed_rows = []
    msg = deliver("hello, this is a normal chat message")
    for name, proto in PROTOCOLS.items():
        runs = 20000
        seconds = timeit.timeit(lambda: proto.decode(proto.encode(msg)), number=runs)
        us = seconds / runs * 1e6
        speed_rows.append({"protocol": name, "encode_decode_us": round(us, 2)})
        print(f"{name:<5} encode+decode: {us:6.2f} µs per message")
    write_csv("protocol_speed.csv", speed_rows)


if __name__ == "__main__":
    main()   