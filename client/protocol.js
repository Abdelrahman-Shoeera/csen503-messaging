// Client-side encode/decode for our protocols. Owner: Seif Ehab

// Fields every message type must have (same table as server/protocols/base.py)
const REQUIRED = {
  msg:       ["type", "msg_id", "to", "ts", "body"],
  sync:      ["type", "last_seqs"],
  ack:       ["type", "msg_id", "chat", "seq"],
  deliver:   ["type", "msg_id", "from", "chat", "seq", "ts", "body"],
  sync_resp: ["type", "messages"],
};

function checkFields(msg) {
  const fields = REQUIRED[msg.type];
  if (!fields) throw new Error("unknown message type: " + msg.type);
  for (const f of fields) {
    if (!(f in msg)) throw new Error("missing field: " + f);
  }
  return msg;
}

const JsonProtocol = {  
  binary: false,
  encode(msg) {
    return JSON.stringify(msg);
  },
  decode(text) {
    return checkFields(JSON.parse(text));   // JSON.parse throws if not valid JSON
  },
};
