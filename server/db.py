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


        # ---------- Step 8: accounts and sessions ----------

def get_user(username: str) -> dict | None:
    """The user's row ({"id", "username", "pw_hash"}), or None."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return dict(row) if row else None


def is_registered(username: str) -> bool:
    """True if the user exists AND has set a password."""
    user = get_user(username)
    return bool(user and user["pw_hash"])


def create_account(username: str, pw_hash: str):
    """Store a new account. Raises ValueError if the name is already registered.

    A user row with an empty pw_hash can exist from before Step 8 (created when
    someone messaged that name): registering simply sets the password.
    """
    with get_conn() as conn:
        row = conn.execute("SELECT pw_hash FROM users WHERE username = ?", (username,)).fetchone()
        if row and row["pw_hash"]:
            raise ValueError("username already taken")
        if row:
            conn.execute("UPDATE users SET pw_hash = ? WHERE username = ?", (pw_hash, username))
        else:
            conn.execute("INSERT INTO users (username, pw_hash) VALUES (?, ?)", (username, pw_hash))


def save_session(token: str, username: str):
    with get_conn() as conn:
        conn.execute("INSERT INTO sessions (token, username, created) VALUES (?, ?, ?)",
                     (token, username, int(time.time())))


def get_session_user(token: str) -> str | None:
    """Which user a login token belongs to, or None if the token is unknown."""
    with get_conn() as conn:
        row = conn.execute("SELECT username FROM sessions WHERE token = ?", (token,)).fetchone()
        return row["username"] if row else None


def delete_session(token: str):
    with get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


        # ---------- Step 8: group chats ----------

def create_group(title: str, usernames: list[str]) -> tuple[int, str]:
    """Create a group chat with these members. Returns (chat_id, chat_name).

    The chat name is "group:<id>", so it can never clash with "dm:a:b".
    """
    ids = [get_or_create_user(u) for u in usernames]
    with get_conn() as conn:
        chat_id = conn.execute(
            "INSERT INTO chats (name, is_group, title) VALUES ('', 1, ?)", (title,)
        ).lastrowid
        name = f"group:{chat_id}"
        conn.execute("UPDATE chats SET name = ? WHERE id = ?", (name, chat_id))
        for user_id in set(ids):
            conn.execute("INSERT INTO members (chat_id, user_id) VALUES (?, ?)", (chat_id, user_id))
        return chat_id, name


def get_chat(name: str) -> dict | None:
    """A chat by its name ("dm:a:b" or "group:5"): {"id", "name", "is_group", "title"}."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM chats WHERE name = ?", (name,)).fetchone()
        return dict(row) if row else None


def get_chat_members(chat_id: int) -> list[str]:
    """Usernames of everyone in a chat, sorted."""
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT users.username FROM members
               JOIN users ON users.id = members.user_id
               WHERE members.chat_id = ? ORDER BY users.username""",
            (chat_id,),
        ).fetchall()
        return [r["username"] for r in rows]