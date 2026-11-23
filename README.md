# CSEN 503 Real-Time Messaging System

Client-server chat app. One laptop runs the server and our phones connect as clients over the same Wi-Fi.

## Team
- Abdelrahman Shoeera: server core
- Seif Ehab: protocols
- Aly Hassouna: client
- Selim Ramzy: database, auth, groups, benchmarks

## Run
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn server.main:app --host 0.0.0.0 --port 8000
```
