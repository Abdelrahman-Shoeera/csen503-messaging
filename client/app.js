// Chat page logic. Owner: Aly Hassouna
let ws = null;
let me = "";
let current = null;
const chats = Object.create(null);

const $ = (id) => document.getElementById(id);

// Join
$("joinBtn").onclick = () => {
  me = $("username").value.trim();
  if (!me) return;

  $("login").hidden = true;
  $("app").hidden = false;
  $("me").textContent = me;
  connect();
};

function connect() {
  ws = new WebSocket(`ws://${location.host}/ws/json?user=${encodeURIComponent(me)}`);
  ws.onopen = () => setStatus("online");
  ws.onclose = () => setStatus("offline");
  ws.onmessage = (event) => {
    const msg = JsonProtocol.decode(event.data);
    addMessage(msg.from, msg);
  };
}

function setStatus(text) {
  $("status").textContent = text;
}

// Chats
$("newChatBtn").onclick = () => {
  const name = $("newChat").value.trim();
  if (!name || name === me) return;

  if (!chats[name]) chats[name] = [];
  $("newChat").value = "";
  openChat(name);
};

function openChat(name) {
  current = name;
  $("chatTitle").textContent = name;
  renderChatList();
  renderMessages();
}

function addMessage(chatName, msg) {
  if (!chats[chatName]) chats[chatName] = [];
  chats[chatName].push(msg);
  renderChatList();
  if (chatName === current) renderMessages();
}

// Send
$("sendForm").onsubmit = (event) => {
  event.preventDefault();
  const body = $("text").value.trim();
  if (!body || !current || !ws || ws.readyState !== WebSocket.OPEN) return;

  const msg = { type: "msg", from: me, to: current, body: body };
  ws.send(JsonProtocol.encode(msg));
  addMessage(current, msg);
  $("text").value = "";
};

// Draw the chat list and the active conversation
function renderChatList() {
  $("chatList").innerHTML = "";
  for (const name of Object.keys(chats)) {
    const li = document.createElement("li");
    li.textContent = name;
    if (name === current) li.className = "active";
    li.onclick = () => openChat(name);
    $("chatList").appendChild(li);
  }
}

function renderMessages() {
  const messages = $("messages");
  messages.innerHTML = "";
  for (const msg of chats[current] || []) {
    const div = document.createElement("div");
    div.className = "msg" + (msg.from === me ? " mine" : "");
    div.textContent = msg.body;
    messages.appendChild(div);
  }
  messages.scrollTop = messages.scrollHeight;
}
