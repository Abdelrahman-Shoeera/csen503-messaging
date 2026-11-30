"""FastAPI app: WebSocket endpoint + serves the client web page.

Owner: Abdelrahman Shoeera
"""
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from server import db
from server.connections import ConnectionManager
from server.handlers import handle_msg, handle_sync
from server.metrics import metrics
from server.protocols.base import ProtocolError
from server.protocols.json_proto import JsonProtocol

app = FastAPI()
manager = ConnectionManager()
proto = JsonProtocol()
db.init_db()  # create the tables on startup if they don't exist


@app.websocket("/ws/json")
async def ws_json(ws: WebSocket, user: str):
    """One of these runs for every connected phone."""
    await manager.connect(user, ws)
    try:
        while True:
            text = await ws.receive_text()        # wait for the next message
            metrics.record_in(len(text.encode()))
            try:
                msg = proto.decode(text)
            except ProtocolError:
                continue                          # ignore bad messages, keep the connection
            if msg["type"] == "msg":
                await handle_msg(user, msg, manager, proto)
            elif msg["type"] == "sync":
                await handle_sync(user, msg, manager, proto)
    except WebSocketDisconnect:
        pass                                      # phone left normally
    finally:
        manager.disconnect(user, ws)              # always runs, even after an unexpected error


@app.get("/metrics")
def get_metrics():
    """Live stats as JSON. The dashboard page polls this every second."""
    return metrics.snapshot(list(manager.active.keys()))


# Serve client/index.html at http://<laptop-ip>:8000/
# Must come AFTER the WebSocket route.
app.mount("/", StaticFiles(directory="client", html=True), name="client")
