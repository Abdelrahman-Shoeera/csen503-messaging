# CSEN 503 Real-Time Messaging System

Team: Abdelrahman Shoeera · Seif Ehab · Aly Hassouna · Selim Ramzy

<!-- ============ ABDELRAHMAN ============ -->
## 1. Architecture

- (Abdelrahman writes section 1)

## 2. Network and transport layers

- (Abdelrahman writes section 2)

<!-- ============ SEIF ============ -->
## 3. Application layer: two protocols

- (Seif writes section 3)

## 4. Reliability: no loss, no duplicates, sync

- (Seif writes section 4)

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
- (Abdelrahman writes section 7: method, metrics 1 and 2)

<!-- SELIM -->
- **Metric 3, P1 vs P2:** binary is 33–64% smaller (no field names; the UUID takes 16 bytes instead of 36 characters). Encode + decode takes ~22–24 µs in both, so binary saves bandwidth, not CPU, in Python.
- **Metric 4, groups (extra feature):** with 20 members, the last member gets the message only ~3 ms after the first; the time is dominated by the database write, not the fan-out.

<p><img src="docs/charts/scaling.png" width="49%"> <img src="docs/charts/protocol_sizes.png" width="49%"><br>
<img src="docs/charts/latency.png" width="49%"> <img src="docs/charts/groups.png" width="49%"></p>

<!-- ABDELRAHMAN -->
## 8. How to run

- (Abdelrahman writes section 8)
