"""The interface every application-layer protocol must follow.

Owner: Seif Ehab
"""
import uuid


class ProtocolError(Exception):
    """Raised when a frame can't be decoded or is missing fields."""


# Fields every message type must have. A message with an unknown type is rejected.
REQUIRED = {
    # client -> server
    "msg":       ("type", "msg_id", "to", "ts", "body"),
    "sync":      ("type", "last_seqs"),
    # server -> client
    "ack":       ("type", "msg_id", "chat", "seq"),
    "deliver":   ("type", "msg_id", "from", "chat", "seq", "ts", "body"),
    "sync_resp": ("type", "messages"),
}

# What type each field must be. Both protocols enforce the same rules, so a
# message that is valid in JSON can always be re-encoded in binary.
FIELD_TYPES = {
    "msg_id": str, "to": str, "chat": str, "from": str, "body": str,
    "ts": int, "seq": int, "last_seqs": dict, "messages": list,
}


class Protocol:
    binary = False   # True -> frames are bytes (WebSocket binary frames)

    def encode(self, msg: dict):
        """dict -> what goes on the wire (str for JSON, bytes for binary)."""
        raise NotImplementedError

    def decode(self, frame) -> dict:
        """What came off the wire -> dict. Raises ProtocolError if invalid."""
        raise NotImplementedError

    def check(self, msg: dict) -> dict:
        """Type is known, required fields are present and have the right types."""
        fields = REQUIRED.get(msg.get("type"))
        if fields is None:
            raise ProtocolError(f"unknown message type: {msg.get('type')!r}")
        missing = [f for f in fields if f not in msg]
        if missing:
            raise ProtocolError(f"missing fields: {missing}")
        for f in fields[1:]:
            want = FIELD_TYPES[f]
            value = msg[f]
            if not isinstance(value, want) or (want is int and isinstance(value, bool)):
                raise ProtocolError(f"field {f!r} must be {want.__name__}")
            if want is int and not 0 <= value < 2**32 * (2**32 if f == "ts" else 1):
                raise ProtocolError(f"field {f!r} is out of range")
        if "msg_id" in fields:
            try:
                msg["msg_id"] = str(uuid.UUID(msg["msg_id"]))   # normalise
            except ValueError:
                raise ProtocolError("msg_id must be a UUID")
        return msg
