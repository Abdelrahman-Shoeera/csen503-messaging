"""FastAPI app: WebSocket endpoints for both protocols, HTTP API, serves the client page.

Owner: Abdelrahman Shoeera (two-protocol endpoints added by Seif Ehab)
"""
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from server import auth, db
from server.api import router as api_router
from server.connections import ConnectionManager
from server.handlers import handle_msg, handle_sync
from server.metrics import metrics
from server.protocols.base import Protocol, ProtocolError
from server.protocols.binary_proto import BinaryProtocol
from server.protocols.json_proto import JsonProtocol

app = FastAPI()
app.include_router(api_router)   # /api/register, /api/login, /api/chats, /api/groups ...
manager = ConnectionManager()
db.init_db()  # create the tables on startup if they don't exist


async def run_session(ws: WebSocket, user: str, proto: Protocol):
    """The loop for one connected phone. Same logic for both protocols."""
    await manager.connect(user, ws, proto)
    try:
        while True:
            # Binary phones send bytes frames, JSON phones send text frames
            if proto.binary:
                frame = await ws.receive_bytes()
                metrics.record_in(len(frame))
            else:
                frame = await ws.receive_text()
                metrics.record_in(len(frame.encode()))
            try:
                msg = proto.decode(frame)
            except ProtocolError:
                continue                          # ignore bad messages, keep the connection
            if msg["type"] == "msg":
                await handle_msg(user, msg, manager)
            elif msg["type"] == "sync":
                await handle_sync(user, msg, manager)
    except WebSocketDisconnect:
        pass                                      # phone left normally
    except KeyError:
        pass                                      # wrong frame kind (text on /ws/bin or bytes on /ws/json)
    finally:
        manager.disconnect(user, ws)              # always runs, even after an unexpected error


async def authenticate(ws: WebSocket, token: str) -> str | None:
    """The username for this login token. Unknown token -> refuse the connection."""
    user = auth.user_for_token(token)
    if user is None:
        await ws.close(code=4401)    # refused before the handshake completes
    return user


@app.websocket("/ws/json")
async def ws_json(ws: WebSocket, token: str = ""):
    """P1: JSON text frames."""
    user = await authenticate(ws, token)
    if user:
        await run_session(ws, user, JsonProtocol())


@app.websocket("/ws/bin")
async def ws_bin(ws: WebSocket, token: str = ""):
    """P2: our binary format."""
    user = await authenticate(ws, token)
    if user:
        await run_session(ws, user, BinaryProtocol())


@app.get("/metrics")
def get_metrics():
    """Live stats as JSON. The dashboard page polls this every second."""
    return metrics.snapshot(list(manager.active.keys()))


# Serve client/index.html at http://<laptop-ip>:8000/
# Must come AFTER the WebSocket routes.
app.mount("/", StaticFiles(directory="client", html=True), name="client")