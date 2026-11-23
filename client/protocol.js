// Client-side encode/decode for our protocols. Owner: Seif Ehab
const REQUIRED = ["type", "from", "to", "body"];

const JsonProtocol = {
  encode(msg) {
    return JSON.stringify(msg);
  },
  decode(text) {
    const msg = JSON.parse(text);           // throws if not valid JSON
    for (const field of REQUIRED) {
      if (!(field in msg)) throw new Error("missing field: " + field);
    }
    return msg;
  },
};
