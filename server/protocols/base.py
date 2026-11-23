"""The interface every application-layer protocol must follow.

Owner: Seif Ehab
"""


class ProtocolError(Exception):
    """Raised when a frame can't be decoded or is missing fields."""


class Protocol:
    REQUIRED = ("type", "from", "to", "body")

    def encode(self, msg: dict):
        """dict -> what goes on the wire (str for JSON, bytes for binary)."""
        raise NotImplementedError

    def decode(self, frame) -> dict:
        """What came off the wire -> dict. Raises ProtocolError if invalid."""
        raise NotImplementedError

    def check(self, msg: dict) -> dict:
        """Make sure every required field is present."""
        missing = [f for f in self.REQUIRED if f not in msg]
        if missing:
            raise ProtocolError(f"missing fields: {missing}")
        return msg
