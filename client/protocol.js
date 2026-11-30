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
// ---------------------------------------------------------------------------
// P2: binary protocol. Same byte layout as server/protocols/binary_proto.py.
// Owner: Aly Hassouna
//
//   version(1) type(1) msg_id(16) seq(4) ts(8)
//   from_len(2) from | to_len(2) to | body_len(4) body       (big-endian)
// ---------------------------------------------------------------------------
const BIN_VERSION = 1;
const TYPE_CODES = { msg: 1, sync: 2, ack: 3, deliver: 4, sync_resp: 5 };
const TYPE_NAMES = { 1: "msg", 2: "sync", 3: "ack", 4: "deliver", 5: "sync_resp" };
const utf8enc = new TextEncoder();
const utf8dec = new TextDecoder("utf-8", { fatal: true });

function uuidToBytes(id) {
  const hex = id.replace(/-/g, "");
  if (!/^[0-9a-fA-F]{32}$/.test(hex)) throw new Error("msg_id must be a UUID");
  const out = new Uint8Array(16);
  for (let i = 0; i < 16; i++) out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  return out;
}

function bytesToUuid(b) {
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

// Collects pieces of bytes, then joins them into one Uint8Array
class Writer {
  constructor() { this.parts = []; }
  u8(n)  { this.parts.push(Uint8Array.of(n)); }
  u16(n) { const b = new Uint8Array(2); new DataView(b.buffer).setUint16(0, n); this.parts.push(b); }
  u32(n) { const b = new Uint8Array(4); new DataView(b.buffer).setUint32(0, n); this.parts.push(b); }
  u64(n) { const b = new Uint8Array(8); new DataView(b.buffer).setBigUint64(0, BigInt(n)); this.parts.push(b); }
  raw(b) { this.parts.push(b); }
  str16(s) { const b = utf8enc.encode(s); this.u16(b.length); this.raw(b); }
  bytes32(b) { this.u32(b.length); this.raw(b); }
  done() {
    const out = new Uint8Array(this.parts.reduce((n, p) => n + p.length, 0));
    let i = 0;
    for (const p of this.parts) { out.set(p, i); i += p.length; }
    return out;
  }
}

// Reads values one after another from a Uint8Array
class Reader {
  constructor(bytes) { this.b = bytes; this.dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength); this.pos = 0; }
  need(n) { if (this.pos + n > this.b.length) throw new Error("frame is too short"); }
  u8()  { this.need(1); return this.dv.getUint8(this.pos++); }
  u16() { this.need(2); const v = this.dv.getUint16(this.pos); this.pos += 2; return v; }
  u32() { this.need(4); const v = this.dv.getUint32(this.pos); this.pos += 4; return v; }
  u64() { this.need(8); const v = Number(this.dv.getBigUint64(this.pos)); this.pos += 8; return v; }
  take(n) { this.need(n); const v = this.b.subarray(this.pos, this.pos + n); this.pos += n; return v; }
  str16() { return utf8dec.decode(this.take(this.u16())); }
}

const BinaryProtocol = {
  binary: true,

  encode(msg) {
    const w = new Writer();
    w.u8(BIN_VERSION);
    w.u8(TYPE_CODES[msg.type]);
    w.raw(msg.msg_id ? uuidToBytes(msg.msg_id) : new Uint8Array(16));
    w.u32(msg.seq || 0);
    w.u64(msg.ts || 0);
    w.str16(msg.from || "");
    w.str16(msg.to ?? msg.chat ?? "");

    let body;
    if (msg.type === "sync") {
      const bw = new Writer();
      const entries = Object.entries(msg.last_seqs);
      bw.u16(entries.length);
      for (const [chat, seq] of entries) { bw.str16(chat); bw.u32(seq); }
      body = bw.done();
    } else if (msg.type === "sync_resp") {
      const bw = new Writer();
      bw.u16(msg.messages.length);
      for (const m of msg.messages) bw.bytes32(this.encode(m));
      body = bw.done();
    } else {
      body = utf8enc.encode(msg.body || "");
    }
    w.bytes32(body);
    return w.done();
  },

  decode(data) {
    const r = new Reader(data instanceof Uint8Array ? data : new Uint8Array(data));
    if (r.u8() !== BIN_VERSION) throw new Error("unsupported version");
    const type = TYPE_NAMES[r.u8()];
    if (!type) throw new Error("unknown type code");
    const msg_id = bytesToUuid(r.take(16));
    const seq = r.u32();
    const ts = r.u64();
    const from = r.str16();
    const target = r.str16();
    const body = r.take(r.u32());
    if (r.pos !== r.b.length) throw new Error("extra bytes after frame");

    let msg;
    if (type === "msg") {
      msg = { type, msg_id, to: target, ts, body: utf8dec.decode(body) };
      if (from) msg.from = from;
    }
    else if (type === "ack") msg = { type, msg_id, chat: target, seq };
    else if (type === "deliver") msg = { type, msg_id, from, chat: target, seq, ts, body: utf8dec.decode(body) };
    else if (type === "sync") {
      const b = new Reader(body), last_seqs = {};
      for (let n = b.u16(); n > 0; n--) { const name = b.str16(); last_seqs[name] = b.u32(); }
      msg = { type, last_seqs };
    } else {
      const b = new Reader(body), messages = [];
      for (let n = b.u16(); n > 0; n--) messages.push(this.decode(b.take(b.u32())));
      msg = { type, messages };
    }
    return checkFields(msg);
  },
};
