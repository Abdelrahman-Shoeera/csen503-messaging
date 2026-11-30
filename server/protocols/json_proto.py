"""P1: messages as JSON text over WebSocket text frames.

Owner: Seif Ehab
"""
import json

from server.protocols.base import Protocol, ProtocolError


class JsonProtocol(Protocol):
    binary = False

    def encode(self, msg: dict) -> str:
        return json.dumps(msg)

    def decode(self, frame: str) -> dict:
        try:
            msg = json.loads(frame)
        except json.JSONDecodeError as e:
            raise ProtocolError(f"not valid JSON: {e}")
        if not isinstance(msg, dict):
            raise ProtocolError("message must be a JSON object")
        return self.check(msg)
