"""The interface every application-layer protocol must follow.

Owner: Seif Ehab
"""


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


class Protocol:
    def encode(self, msg: dict):
        """dict -> what goes on the wire (str for JSON, bytes for binary)."""
        raise NotImplementedError

    def decode(self, frame) -> dict:
        """What came off the wire -> dict. Raises ProtocolError if invalid."""
        raise NotImplementedError

    def check(self, msg: dict) -> dict:
        """Make sure the type is known and every required field is present."""
        fields = REQUIRED.get(msg.get("type"))
        if fields is None:
            raise ProtocolError(f"unknown message type: {msg.get('type')!r}")
        missing = [f for f in fields if f not in msg]
        if missing:
            raise ProtocolError(f"missing fields: {missing}")
        return msg
