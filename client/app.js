// Chat page logic. Owner: Aly Hassouna
//
// Reliability rules (Step 6):
//  - every message gets a unique msg_id made on the phone
//  - a message stays in `pending` until the server ACKs it; unACKed messages are resent
//  - `seen` msg_ids are never shown twice
//  - `lastSeq[chat]` = the last message number we have in that chat; on (re)connect we
//    send it to the server ("sync") and get everything we missed

const RESEND_AFTER_MS = 3000;
const MAX_BACKOFF_MS = 10000;

let ws = null;
let me = "";
let token = "";                // login token from /api/login or /api/register
let loggedOut = false;         // stops auto-reconnect after "Log out"
let protoName = "json";        // "json" (P1) or "bin" (P2), chosen on the login screen
let PROTO = JsonProtocol;      // the object that encodes/decodes for the chosen protocol
let current = null;            // chat key we're looking at, e.g. "dm:ali:seif"
let backoff = 1000;            // reconnect delay, doubles each failure
let reconnectTimer = null;

// ---------- Saved state (survives page reloads) ----------
let state = { chats: {}, lastSeq: {}, pending: {}, info: {} };
//   chats:   chat key -> list of messages
//   info:    chat key -> { title, is_group, members } from /api/chats
//   lastSeq: chat key -> last seq number received in order
//   pending: msg_id -> message waiting for an ACK

function save() {
  try { localStorage.setItem("chat:" + me, JSON.stringify(state)); } catch (e) {}
}
function load() {
  try {
    const saved = JSON.parse(localStorage.getItem("chat:" + me));
    if (saved) state = saved;
    state.info = state.info || {};
  } catch (e) {}
}

const $ = (id) => document.getElementById(id);

// ---------- Helpers ----------
function uuid() {
  // crypto.randomUUID() only works on https, so build one from random bytes
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

function dmKey(a, b) {
  // Must match db.dm_key() on the server
  const [x, y] = [a, b].sort();
  return `dm:${x}:${y}`;
}

function otherPerson(chatKey) {
  const [, a, b] = chatKey.split(":");
  return a === me ? b : a;
}

function isGroup(chatKey) { return chatKey.startsWith("group:"); }

function chatTitle(chatKey) {
  if (isGroup(chatKey)) return "👥 " + (state.info[chatKey]?.title || "Group");
  return otherPerson(chatKey);
}

// Where a message in this chat is sent: the group's key, or the other person's name
function recipient(chatKey) { return isGroup(chatKey) ? chatKey : otherPerson(chatKey); }

// ---------- HTTP API (login, chats, groups) ----------
async function api(path, body) {
  const res = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && token) { logout(); throw new Error("Session expired, log in again"); }
  if (!res.ok) throw new Error(data.detail || "Request failed");
  return data;
}

// Ask the server which chats I'm in (titles + members), e.g. a group someone added me to
async function refreshChats() {
  try {
    for (const c of await api("/api/chats")) {
      state.info[c.chat] = { title: c.title, is_group: c.is_group, members: c.members };
      if (!state.chats[c.chat]) state.chats[c.chat] = [];
    }
    save();
    renderChatList();
    if (current) renderHeader();
  } catch (e) {}
}

function setStatus(text) { $("status").textContent = text; }

// ---------- Log in / register ----------
async function doAuth(path) {
  const username = $("username").value.trim();
  const password = $("password").value;
  $("loginError").textContent = "";
  try {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed");
    me = data.username;
    token = data.token;
    protoName = $("protoSelect").value;
    try {
      sessionStorage.setItem("chat:me", me);              // per tab, survives reload
      sessionStorage.setItem("chat:token", token);
      sessionStorage.setItem("chat:proto", protoName);
    } catch (e) {}
    start();
  } catch (e) {
    $("loginError").textContent = e.message;
  }
}

$("loginBtn").onclick = () => doAuth("/api/login");
$("registerBtn").onclick = () => doAuth("/api/register");

function start() {
  PROTO = protoName === "bin" ? BinaryProtocol : JsonProtocol;
  load();
  $("login").hidden = true;
  $("app").hidden = false;
  $("me").textContent = `${me} (${protoName === "bin" ? "Binary" : "JSON"})`;
  renderChatList();
  refreshChats();
  connect();
}

function logout() {
  loggedOut = true;
  fetch("/api/logout", { method: "POST", headers: { Authorization: "Bearer " + token } }).catch(() => {});
  try { sessionStorage.clear(); } catch (e) {}
  if (ws) ws.close();
  location.reload();
}
$("logoutBtn").onclick = logout;

// Auto-login after a page reload
try {
  const savedToken = sessionStorage.getItem("chat:token");
  if (savedToken) {
    token = savedToken;
    me = sessionStorage.getItem("chat:me");
    protoName = sessionStorage.getItem("chat:proto") || "json";
    start();
  }
} catch (e) {}

// ---------- Connection + reconnect ----------
function connect() {
  clearTimeout(reconnectTimer);
  if (loggedOut) return;
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;

  setStatus("connecting...");
  ws = new WebSocket(`ws://${location.host}/ws/${protoName}?token=${encodeURIComponent(token)}`);
  ws.binaryType = "arraybuffer";   // binary frames arrive as ArrayBuffer, not Blob

  ws.onopen = () => {
    setStatus("online");
    backoff = 1000;
    // 1) catch up on everything we missed, 2) resend anything not ACKed
    send({ type: "sync", last_seqs: state.lastSeq });
    for (const m of Object.values(state.pending)) send(wireMsg(m));
  };

  ws.onclose = () => {
    if (loggedOut) return;
    setStatus("offline - reconnecting...");
    reconnectTimer = setTimeout(connect, backoff);
    backoff = Math.min(backoff * 2, MAX_BACKOFF_MS);   // 1s, 2s, 4s, 8s, 10s, 10s...
  };

  ws.onmessage = (event) => {
    let msg;
    try { msg = PROTO.decode(event.data); } catch (e) { return; }
    if (msg.type === "ack") onAck(msg);
    else if (msg.type === "deliver") onDeliver(msg);
    else if (msg.type === "sync_resp") onSyncResp(msg);
  };
}

// Phones kill sockets in background tabs: reconnect as soon as we're visible / online again
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && token) connect();
});
window.addEventListener("online", () => { if (token) connect(); });

function send(obj) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(PROTO.encode(obj));
    return true;
  }
  return false;
}

// Every few seconds, resend messages that still have no ACK
setInterval(() => {
  const now = Date.now();
  for (const m of Object.values(state.pending)) {
    if (now - m.sentAt > RESEND_AFTER_MS && send(wireMsg(m))) m.sentAt = now;
  }
}, 1000);

// ---------- Incoming ----------
function onAck(ack) {
  const m = state.pending[ack.msg_id];
  delete state.pending[ack.msg_id];
  const stored = findMsg(ack.chat, ack.msg_id);
  if (stored) stored.seq = ack.seq;
  else if (m) addToChat(ack.chat, { ...m, seq: ack.seq });
  advance(ack.chat, ack.seq);
  save();
  if (ack.chat === current) renderMessages();
}

function onDeliver(d) {
  if (!state.info[d.chat] && isGroup(d.chat)) refreshChats();   // a group I was just added to
  addToChat(d.chat, d);
  const last = state.lastSeq[d.chat] || 0;
  if (d.seq > last + 1) send({ type: "sync", last_seqs: state.lastSeq });  // a gap: ask for what's missing
  advance(d.chat, d.seq);
  save();
  renderChatList();
  if (d.chat === current) renderMessages();
}

function onSyncResp(resp) {
  if (resp.messages.some((d) => !state.info[d.chat] && isGroup(d.chat))) refreshChats();
  for (const d of resp.messages) {
    addToChat(d.chat, d);
    state.lastSeq[d.chat] = Math.max(state.lastSeq[d.chat] || 0, d.seq);  // sync is complete
  }
  save();
  renderChatList();
  renderMessages();
}

// lastSeq only moves forward one step at a time, so we never skip a missing message
function advance(chat, seq) {
  if (seq === (state.lastSeq[chat] || 0) + 1) state.lastSeq[chat] = seq;
}

function findMsg(chat, msgId) {
  return (state.chats[chat] || []).find((m) => m.msg_id === msgId);
}

function addToChat(chat, m) {
  if (!state.chats[chat]) state.chats[chat] = [];
  const existing = findMsg(chat, m.msg_id);
  if (existing) {                               // already have it: NO DUPLICATES
    if (existing.seq == null && m.seq != null) {
      existing.seq = m.seq;                     // server has it, so it counts as ACKed
      delete state.pending[m.msg_id];
    }
    return;
  }
  state.chats[chat].push(m);
}

// ---------- Outgoing ----------
function wireMsg(m) {
  // Only the fields the protocol defines go on the wire
  return { type: "msg", msg_id: m.msg_id, from: me, to: m.to, ts: m.ts, body: m.body };
}

$("sendForm").onsubmit = (e) => {
  e.preventDefault();
  const body = $("text").value.trim();
  if (!body || !current) return;
  const m = {
    msg_id: uuid(), from: me, to: recipient(current), chat: current,
    ts: Date.now(), body: body, seq: null, sentAt: Date.now(),
  };
  state.pending[m.msg_id] = m;                    // keep until ACKed: NO LOSS
  addToChat(current, m);
  send(wireMsg(m));                               // if offline, it's sent on reconnect
  save();
  $("text").value = "";
  renderMessages();
};

// ---------- Chats ----------
function showError(text) { $("appError").textContent = text; }

$("newChatBtn").onclick = async () => {
  const name = $("newChat").value.trim();
  showError("");
  if (!name || name === me) return;
  try {
    const { exists } = await api("/api/users/" + encodeURIComponent(name));
    if (!exists) return showError(`No user called "${name}"`);
  } catch (e) { return showError(e.message); }
  const key = dmKey(me, name);
  if (!state.chats[key]) state.chats[key] = [];
  $("newChat").value = "";
  save();
  openChat(key);
};

$("newGroupBtn").onclick = async () => {
  showError("");
  const title = $("groupTitle").value.trim();
  const members = $("groupMembers").value.split(",").map((m) => m.trim()).filter(Boolean);
  try {
    const g = await api("/api/groups", { title, members });
    state.info[g.chat] = { title: g.title, is_group: true, members: g.members };
    state.chats[g.chat] = state.chats[g.chat] || [];
    $("groupTitle").value = "";
    $("groupMembers").value = "";
    $("groupBox").open = false;
    save();
    openChat(g.chat);
  } catch (e) { showError(e.message); }
};

function openChat(key) {
  current = key;
  renderHeader();
  renderChatList();
  renderMessages();
}

// ---------- Drawing ----------
function renderChatList() {
  $("chatList").innerHTML = "";
  for (const key of Object.keys(state.chats)) {
    const li = document.createElement("li");
    li.textContent = chatTitle(key);
    if (key === current) li.className = "active";
    li.onclick = () => openChat(key);
    $("chatList").appendChild(li);
  }
}

function renderHeader() {
  $("chatTitle").textContent = chatTitle(current);
  const info = state.info[current];
  $("chatMembers").textContent = isGroup(current) && info ? "Members: " + info.members.join(", ") : "";
}

function renderMessages() {
  $("messages").innerHTML = "";
  if (!current) return;
  // Sort by seq; messages still waiting for an ACK (seq null) go last
  const msgs = [...(state.chats[current] || [])].sort(
    (a, b) => (a.seq ?? Infinity) - (b.seq ?? Infinity) || a.ts - b.ts
  );
  for (const m of msgs) {
    const div = document.createElement("div");
    div.className = "msg" + (m.from === me ? " mine" : "");
    if (isGroup(current) && m.from !== me) {             // in groups, show who wrote it
      const who = document.createElement("span");
      who.className = "who";
      who.textContent = m.from;
      div.appendChild(who);
    }
    div.appendChild(document.createTextNode(m.body + (m.seq == null ? "  🕓" : "")));  // clock = not ACKed yet
    $("messages").appendChild(div);
  }
  $("messages").scrollTop = $("messages").scrollHeight;
}
