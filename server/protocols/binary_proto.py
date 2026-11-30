"""P2: our own binary format over WebSocket binary frames.

Owner: Seif Ehab

Every frame (all integers big-endian, strings UTF-8):

  offset  size  field
  0       1     version      (always 1)
  1       1     type code    (msg=1 sync=2 ack=3 deliver=4 sync_resp=5)
  2       16    msg_id       (raw UUID bytes, all zeros if the type has none)
  18      4     seq          (uint32, 0 = none)
  22      8     ts           (uint64, milliseconds, 0 = none)
  30      2     from length  then the "from" bytes
  ..      2     to length    then the "to" bytes (holds "chat" for ack/deliver)
  ..      4     body length  then the body bytes

Body depends on the type:
  msg, deliver : the message text
  sync         : 2-byte count, then per chat: 2-byte name length, name, 4-byte seq
  sync_resp    : 2-byte count, then per message: 4-byte length + a complete deliver frame
  ack          : empty
"""
import struct
import uuid

from server.protocols.base import Protocol, ProtocolError

VERSION = 1
TYPE_CODES = {"msg": 1, "sync": 2, "ack": 3, "deliver": 4, "sync_resp": 5}
TYPE_NAMES = {code: name for name, code in TYPE_CODES.items()}

HEADER = struct.Struct(">BB16sIQ")   # version, type, msg_id, seq, ts = 30 bytes


class Reader:
    """Reads values from a bytes object one after another."""

    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def take(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise ProtocolError("frame is too short")
        chunk = self.data[self.pos:self.pos + n]
        self.pos += n
        return chunk

    def uint(self, fmt: str) -> int:
        size = struct.calcsize(fmt)
        return struct.unpack(fmt, self.take(size))[0]

    def string(self, len_fmt: str) -> str:
        return self.take(self.uint(len_fmt)).decode("utf-8")


def pack_str(s: str, len_fmt: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack(len_fmt, len(b)) + b


class BinaryProtocol(Protocol):
    binary = True

    # ---------- encode ----------
    def encode(self, msg: dict) -> bytes:
        kind = msg["type"]
        msg_id = uuid.UUID(msg["msg_id"]).bytes if "msg_id" in msg else bytes(16)
        header = HEADER.pack(VERSION, TYPE_CODES[kind], msg_id, msg.get("seq", 0), msg.get("ts", 0))

        if kind == "sync":
            body = struct.pack(">H", len(msg["last_seqs"]))
            for chat, seq in msg["last_seqs"].items():
                body += pack_str(chat, ">H") + struct.pack(">I", seq)
        elif kind == "sync_resp":
            body = struct.pack(">H", len(msg["messages"]))
            for m in msg["messages"]:
                frame = self.encode(m)
                body += struct.pack(">I", len(frame)) + frame
        else:
            body = msg.get("body", "").encode("utf-8")

        target = msg.get("to", msg.get("chat", ""))
        return (header
                + pack_str(msg.get("from", ""), ">H")
                + pack_str(target, ">H")
                + struct.pack(">I", len(body)) + body)

    # ---------- decode ----------
    def decode(self, frame: bytes) -> dict:
        if not isinstance(frame, (bytes, bytearray)):
            raise ProtocolError("binary protocol expects bytes")
        try:
            msg = self._decode(bytes(frame))
        except (struct.error, UnicodeDecodeError, ValueError, KeyError) as e:
            raise ProtocolError(f"bad binary frame: {e}")
        return self.check(msg)

    def _decode(self, frame: bytes) -> dict:
        r = Reader(frame)
        version, code, raw_id, seq, ts = HEADER.unpack(r.take(HEADER.size))
        if version != VERSION:
            raise ProtocolError(f"unsupported version {version}")
        kind = TYPE_NAMES.get(code)
        if kind is None:
            raise ProtocolError(f"unknown type code {code}")
        sender = r.string(">H")
        target = r.string(">H")
        body = r.take(r.uint(">I"))
        if r.pos != len(frame):
            raise ProtocolError("extra bytes after frame")

        msg_id = str(uuid.UUID(bytes=raw_id))
        if kind == "msg":
            msg = {"type": kind, "msg_id": msg_id, "to": target, "ts": ts, "body": body.decode("utf-8")}
            if sender:
                msg["from"] = sender
            return msg
        if kind == "ack":
            return {"type": kind, "msg_id": msg_id, "chat": target, "seq": seq}
        if kind == "deliver":
            return {"type": kind, "msg_id": msg_id, "from": sender, "chat": target,
                    "seq": seq, "ts": ts, "body": body.decode("utf-8")}
        if kind == "sync":
            b = Reader(body)
            last_seqs = {}
            for _ in range(b.uint(">H")):
                name = b.string(">H")
                last_seqs[name] = b.uint(">I")
            return {"type": kind, "last_seqs": last_seqs}
        # sync_resp
        b = Reader(body)
        messages = [self.decode(b.take(b.uint(">I"))) for _ in range(b.uint(">H"))]
        return {"type": kind, "messages": messages}
