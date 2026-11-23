"""Quick check for server/db.py. Run from the repo root: python -m tests.test_db

Owner: Selim Ramzy
"""
import os
import time
import uuid

from server import db

db.DB_PATH = "test.db"          # use a throwaway file, not the real database
if os.path.exists(db.DB_PATH):
    os.remove(db.DB_PATH)

db.init_db()
chat = db.create_chat("ali-seif")

ids = [str(uuid.uuid4()) for _ in range(5)]
for i, mid in enumerate(ids):
    seq = db.save_message(mid, chat, "ali", f"message {i}", int(time.time() * 1000))
    assert seq == i + 1, f"expected seq {i + 1}, got {seq}"

# Saving the same msg_id again must NOT create a duplicate
assert db.save_message(ids[0], chat, "ali", "message 0", 0) == 1
assert len(db.get_messages_since(chat, 0)) == 5

# Only messages after seq 3
later = db.get_messages_since(chat, 3)
assert [m["seq"] for m in later] == [4, 5]

os.remove(db.DB_PATH)
print("All DB tests passed")
