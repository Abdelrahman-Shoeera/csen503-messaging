# CSEN 503 Real-Time Messaging System

Team: Abdelrahman Shoeera · Seif Ehab · Aly Hassouna · Selim Ramzy

<!-- ============ ABDELRAHMAN ============ -->
## 1. Architecture

-- Client–server. One laptop runs the server (Python, FastAPI + Uvicorn, SQLite); each phone is a client that opens a mobile web page served by the same laptop.
- Layers: phone hotspot Wi-Fi (link) → IP → TCP → WebSocket → our protocols **P1 (JSON)** or **P2 (binary)** → chat logic.
- Code: `server/` (main, connections, handlers, protocols, db, auth, api, metrics), `client/` (index.html, app.js, protocol.js), `bench/`, `tests/`.

## 2. Network and transport layers

- - **Network:** all devices join one phone hotspot (`172.20.10.0/28`); campus Wi-Fi can block devices from reaching each other. The server binds `0.0.0.0:8000` so other devices can connect; port 8000 is allowed in the firewall.
- **Transport:** one WebSocket (over TCP) per phone. It stays open both ways, so the server can push messages instantly; TCP keeps bytes ordered and complete while the connection is alive.
- **Many clients:** an asyncio event loop runs one receive loop per phone; `ConnectionManager` maps each username to its socket and protocol.
- **Graceful close:** cleanup runs in `finally`. A user is only removed if the closing socket is still their current one, so a phone that reconnected is not kicked out by its old dead socket. A failed send drops only that user.
- **HTTP API:** `/api/register`, `/login`, `/logout`, `/users/{name}`, `/chats`, `/groups`, with `Authorization: Bearer <token>`. WebSockets open with `?token=`; an unknown token is refused before the handshake.
- **Live metrics:** `/metrics` returns active connections, totals and msgs/s + bytes/s over a 10 s sliding window; `metrics.html` refreshes it every second.

<!-- ============ SEIF ============ -->
## 3. Application layer: two protocols

- Both protocols carry the same messages; only the bytes on the wire differ. Endpoints `/ws/json` (P1) and `/ws/bin` (P2); the user picks one at login.

| Type | Direction | Fields |
|---|---|---|
| `msg` | phone → server | msg_id, to, ts, body |
| `ack` | server → sender | msg_id, chat, seq |
| `deliver` | server → receiver | msg_id, from, chat, seq, ts, body |
| `sync` | phone → server | last_seqs (last seq per chat) |
| `sync_resp` | server → phone | messages (list of deliver) |

- **P1 JSON** (text frames): `{"type":"msg","msg_id":"3f2a…","to":"seif","ts":1764500000123,"body":"hi"}`. Readable and easy to debug, but repeats every field name.
- **P2 binary** (binary frames, big-endian, UTF-8 text): a 30-byte header, then length-prefixed fields.

| Bytes | 1 | 1 | 16 | 4 | 8 | 2 + n | 2 + n | 4 + n |
|---|---|---|---|---|---|---|---|---|
| Field | version | type | msg_id (raw UUID) | seq | ts (ms) | from | to / chat | body |

- P2 body by type: text for msg/deliver; `sync` = count + (name, seq) pairs; `sync_resp` = count + full deliver frames, each with its length in front.
- **Validation (both):** known type, required fields, field types and ranges, msg_id must be a UUID. Invalid frames are ignored; the connection stays open.
- **Mixing:** the server decodes to one internal format and encodes for each receiver, so JSON and binary phones chat with each other, also in groups.
  
## 4. Reliability: no loss, no duplicates, sync

- **No loss:** the phone gives each message a UUID `msg_id` and keeps it as pending (🕓) until the `ack`; it resends after 3 s and after reconnecting. The server saves to the database *before* acking.
- **No duplicates:** `msg_id` is the primary key, so a resend is not stored twice and gets the same `seq`; phones ignore any `msg_id` they already have.
- **Ordering + sync:** the server numbers messages per chat (`seq`). Phones store the last seq per chat and, on every (re)connect, send `sync`; the server returns everything newer. A gap in seq also triggers a sync.

<!-- ============ ALY ============ -->
## 5. Client (phone web page)

- Plain HTML/CSS/JavaScript, mobile-first (16px inputs so iPhones don't zoom); no framework or app install.
- Screens: login/register with protocol picker; chat list with a separate log per person and per group (👥); group messages show the sender's name; 🕓 until acked.
- **Reconnect without refresh:** backoff 1, 2, 4, 8, 10 s; also reconnects the moment the tab becomes visible or Wi-Fi returns (mobile browsers kill background sockets), then syncs and resends.
- **State:** chats, last seq and pending messages saved per user in `localStorage` (survive reload); the login token in `sessionStorage` (per tab).
- **Safety:** messages are inserted with `textContent`, never as HTML; UUIDs come from `crypto.getRandomValues` because `randomUUID` needs https.

<!-- ============ SELIM ============ -->
## 6. Extra features

### 6.1 Registration and persistent storage

- **Accounts:** username 3–20 letters/digits/_ (no `:` so chat names stay valid), password ≥ 4 characters.
- **Passwords:** never stored. PBKDF2-SHA256, 200,000 rounds, random 16-byte salt per user; constant-time comparison; the same error for unknown user and wrong password.
- **Tokens:** `secrets.token_urlsafe(32)`, stored in the `sessions` table, so phones stay logged in after a server restart; logout deletes the token.
- **SQLite tables:** users, chats, members, messages (`msg_id` primary key, unique `(chat_id, seq)`), sessions. Logging in on any device returns all chats and the full history.

### 6.2 Group chat

- A group is a chat with `is_group = 1`, a title, the name `group:<id>` and 3+ registered members.
- Sending to `group:<id>`: the server checks membership, stores once, acks once, then delivers one copy to every other online member, each in that member's protocol. Offline members catch up with the normal sync. No protocol changes were needed.

## 7. Performance

<!-- ABDELRAHMAN -->
- **Method:** scripts in `bench/` log in and use real WebSockets. Sender and receiver run in one process, so one clock times both ends. Measured on a Windows laptop over localhost; p95 = 95% of messages were faster.
- **Metric 1, latency:** one message at a time takes ~18 ms for both JSON and binary. Almost all of it is SQLite: each message triggers several database commits that wait for the disk.
- **Metric 2, scalability:** 10 → 200 phones, each sending a message every ~5 s: 1,750 messages, **0 lost, 0 duplicated**; mean latency rose from 106 ms to 343 ms.
- **Bottleneck:** the laptop handles ~45 msg/s. Beyond that messages queue (50 phones at 2 msg/s: ~1 s) but are still never lost: late ones are recovered by sync after reconnecting. SQLite WAL mode was slower (~40 ms) because the cost is opening connections, not syncing; the fix would be one long-lived connection.

<!-- SELIM -->
- **Metric 3, P1 vs P2:** binary is 33–64% smaller (no field names; the UUID takes 16 bytes instead of 36 characters). Encode + decode takes ~22–24 µs in both, so binary saves bandwidth, not CPU, in Python.
- **Metric 4, groups (extra feature):** with 20 members, the last member gets the message only ~3 ms after the first; the time is dominated by the database write, not the fan-out.

<p><img src="docs/charts/scaling.png" width="49%"> <img src="docs/charts/protocol_sizes.png" width="49%"><br>
<img src="docs/charts/latency.png" width="49%"> <img src="docs/charts/groups.png" width="49%"></p>

<!-- ABDELRAHMAN -->
## 8. How to run

- ```
python -m venv .venv && .venv\Scripts\activate && pip install -r requirements.txt
uvicorn server.main:app --host 0.0.0.0 --port 8000
```
Phones on the same hotspot open `http://<laptop-IP>:8000`; the live dashboard is at `/metrics.html`. Tests: `python -m tests.test_db`, `test_auth`, `test_protocols`. Benchmarks: see `bench/README.md`.
