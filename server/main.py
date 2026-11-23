"""FastAPI app entry point: HTTP routes + WebSocket endpoints (/ws/json, /ws/bin).

Owner: Abdelrahman Shoeera
"""
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI()

@app.get("/")
def home():
    return HTMLResponse("<h1>Connected to server</h1>")