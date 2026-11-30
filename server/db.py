"""SQLite storage for users, chats, members and messages.

Owner: Selim Ramzy
"""
import sqlite3
import time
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
    is_group INTEGER NOT NULL DEFAULT 0,
    title    TEXT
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
CREATE TABLE IF NOT EXISTS sessions (
    token    TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    created  INTEGER NOT NULL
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
        # An older chat.db (before Step 8) has no "title" column: add it
        columns = [row["name"] for row in conn.execute("PRAGMA table_info(chats)")]
        if "title" not in columns:
            conn.execute("ALTER TABLE chats ADD COLUMN title TEXT")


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



        # ---------- Step 6: users and chats ----------

def get_or_create_user(username: str) -> int:
    """Return the user's id, creating the user if new.

    pw_hash is left empty for now; registration (Step 8) fills it in.
    """
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if row:
            return row["id"]
        cur = conn.execute("INSERT INTO users (username, pw_hash) VALUES (?, '')", (username,))
        return cur.lastrowid


def dm_key(user_a: str, user_b: str) -> str:
    """Name of the direct chat between two users. Sorted, so a-b and b-a match."""
    first, second = sorted([user_a, user_b])
    return f"dm:{first}:{second}"


def get_or_create_dm(user_a: str, user_b: str) -> tuple[int, str]:
    """Return (chat_id, chat_name) of the direct chat between two users."""
    name = dm_key(user_a, user_b)
    a_id = get_or_create_user(user_a)
    b_id = get_or_create_user(user_b)
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM chats WHERE name = ?", (name,)).fetchone()
        if row:
            return row["id"], name
        chat_id = conn.execute("INSERT INTO chats (name, is_group) VALUES (?, 0)", (name,)).lastrowid
        conn.execute("INSERT INTO members (chat_id, user_id) VALUES (?, ?)", (chat_id, a_id))
        conn.execute("INSERT INTO members (chat_id, user_id) VALUES (?, ?)", (chat_id, b_id))
        return chat_id, name


def get_user_chats(username: str) -> list[dict]:
    """All chats the user is a member of: [{"id", "name", "title", "is_group"}]."""
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT chats.id, chats.name, chats.title, chats.is_group FROM chats
               JOIN members ON members.chat_id = chats.id
               JOIN users ON users.id = members.user_id
               WHERE users.username = ?""",
            (username,),
        ).fetchall()
        return [dict(r) for r in rows]