"""Tests for both application-layer protocols. Run from the repo root:
    python -m tests.test_protocols

Owner: Selim Ramzy
"""
import uuid

from server.protocols.base import ProtocolError
from server.protocols.binary_proto import BinaryProtocol
from server.protocols.json_proto import JsonProtocol

J, B = JsonProtocol(), BinaryProtocol()
MID = str(uuid.uuid4())
DELIVER = {"type": "deliver", "msg_id": MID, "from": "ali", "chat": "dm:ali:seif",
           "seq": 7, "ts": 1764500000123, "body": "hi مرحبا 👋"}
EXAMPLES = [
    {"type": "msg", "msg_id": MID, "to": "seif", "ts": 1764500000123, "body": "hi مرحبا 👋"},
    {"type": "ack", "msg_id": MID, "chat": "dm:ali:seif", "seq": 7},
    DELIVER,
    {"type": "sync", "last_seqs": {"dm:ali:seif": 3, "dm:ali:selim": 0}},
    {"type": "sync_resp", "messages": [DELIVER, DELIVER]},
    {"type": "sync_resp", "messages": []},
]


def rejects(proto, frame) -> bool:
    try:
        proto.decode(frame)
        return False
    except ProtocolError:
        return True


# 1) encode -> decode gives back exactly the same message, in both protocols
for msg in EXAMPLES:
    assert J.decode(J.encode(msg)) == msg, f"JSON round trip failed for {msg['type']}"
    assert B.decode(B.encode(msg)) == msg, f"binary round trip failed for {msg['type']}"

# 2) binary is smaller than JSON for chat messages
for msg in EXAMPLES[:3]:
    j_size, b_size = len(J.encode(msg).encode()), len(B.encode(msg))
    print(f"{msg['type']:<9} JSON {j_size:>4} bytes   binary {b_size:>4} bytes")
    assert b_size < j_size

# 3) bad input is rejected, never crashes
good = B.encode(EXAMPLES[0])
assert rejects(B, b"")                      # empty
assert rejects(B, good[:-1])                # cut short
assert rejects(B, good + b"x")              # extra byte
assert rejects(B, b"\x02" + good[1:])       # wrong version
assert rejects(B, good[:1] + b"\x09" + good[2:])  # unknown type code
assert rejects(J, "not json")
assert rejects(J, "[1, 2]")                                   # not an object
assert rejects(J, '{"type": "hack"}')                         # unknown type
assert rejects(J, '{"type": "msg", "to": "a"}')               # missing fields
assert rejects(J, '{"type":"msg","msg_id":"test-1","to":"a","ts":1,"body":"x"}')  # not a UUID
assert rejects(J, '{"type":"msg","msg_id":"%s","to":"a","ts":"now","body":"x"}' % MID)  # ts not int

# My own test: the body length field lies (says 5 bytes more than the real body).
# The decoder must notice the frame ends too early and reject it.
n = len(EXAMPLES[0]["body"].encode())                          # real body size in bytes
bad = good[:-n - 4] + (n + 5).to_bytes(4, "big") + good[-n:]   # swap in a fake length
assert rejects(B, bad)

print("All protocol tests passed")