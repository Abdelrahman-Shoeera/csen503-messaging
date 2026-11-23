"""FastAPI app: WebSocket endpoint + serves the client web page.

Owner: Abdelrahman Shoeera
"""
import json

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from server.connections import ConnectionManager
from server.metrics import metrics

app = FastAPI()
manager = ConnectionManager()


@app.websocket("/ws/json")
async def ws_json(ws: WebSocket, user: str):
    """One of these runs for every connected phone."""
    await manager.connect(user, ws)
    try:
        while True:
            text = await ws.receive_text()        # wait for the next message
            metrics.record_in(len(text.encode()))
            try:
                msg = json.loads(text)
                to = msg["to"]
            except (ValueError, KeyError, TypeError):
                continue                          # bad JSON or no "to": ignore it, keep the connection
            msg["from"] = user                    # trust the socket, not the client
            await manager.send_to(to, json.dumps(msg))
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