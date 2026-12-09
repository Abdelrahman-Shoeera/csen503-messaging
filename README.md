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

- (Selim writes section 6.1)

### 6.2 Group chat

- (Selim writes section 6.2)

## 7. Performance

<!-- ABDELRAHMAN -->
- (Abdelrahman writes section 7: method, metrics 1 and 2)

<!-- SELIM -->
- (Selim writes section 7: metrics 3 and 4)

<p><img src="docs/charts/scaling.png" width="49%"> <img src="docs/charts/protocol_sizes.png" width="49%"><br>
<img src="docs/charts/latency.png" width="49%"> <img src="docs/charts/groups.png" width="49%"></p>

<!-- ABDELRAHMAN -->
## 8. How to run

- (Abdelrahman writes section 8)
