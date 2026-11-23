"""SQLite storage for users, chats, members and messages.

Owner: Selim Ramzy
"""
import sqlite3
from contextlib import contextmanager

DB_PATH = "chat.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id       INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    pw_hash  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chats (
    id       INTEGER PRIMARY KEY,
    name     TEXT,
    is_group INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS members (
    chat_id INTEGER REFERENCES chats(id),
    user_id INTEGER REFERENCES users(id),
    PRIMARY KEY (chat_id, user_id)
);
CREATE TABLE IF NOT EXISTS messages (
    msg_id  TEXT PRIMARY KEY,
    chat_id INTEGER NOT NULL REFERENCES chats(id),
    sender  TEXT NOT NULL,
    seq     INTEGER NOT NULL,
    ts      INTEGER NOT NULL,
    body    TEXT NOT NULL,
    UNIQUE (chat_id, seq)
);
"""


@contextmanager
def get_conn():
    """Open the database, commit if all went well, always close."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row            # rows behave like dicts
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite ignores REFERENCES without this
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Create the tables if they don't exist yet."""
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def create_chat(name: str, is_group: bool = False) -> int:
    """Create a chat and return its id."""
    with get_conn() as conn:
        cur = conn.execute("INSERT INTO chats (name, is_group) VALUES (?, ?)", (name, int(is_group)))
        return cur.lastrowid


def save_message(msg_id: str, chat_id: int, sender: str, body: str, ts: int) -> int:
    """Store a message and return its seq number in the chat.

    If msg_id was already saved (a resend), nothing is stored again and the
    original seq is returned. This is what prevents duplicates.
    """
    with get_conn() as conn:
        row = conn.execute("SELECT seq FROM messages WHERE msg_id = ?", (msg_id,)).fetchone()
        if row:
            return row["seq"]
        next_seq = conn.execute(
            "SELECT COALESCE(MAX(seq), 0) + 1 FROM messages WHERE chat_id = ?", (chat_id,)
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO messages (msg_id, chat_id, sender, seq, ts, body) VALUES (?, ?, ?, ?, ?, ?)",
            (msg_id, chat_id, sender, next_seq, ts, body),
        )
        return next_seq


def get_messages_since(chat_id: int, last_seq: int) -> list[dict]:
    """All messages in a chat with seq > last_seq, oldest first."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE chat_id = ? AND seq > ? ORDER BY seq", (chat_id, last_seq)
        ).fetchall()
        return [dict(r) for r in rows]
