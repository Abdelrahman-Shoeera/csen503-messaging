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



# ---------- Step 6 ----------
db.DB_PATH = "test.db"
db.init_db()
assert db.dm_key("seif", "ali") == db.dm_key("ali", "seif") == "dm:ali:seif"
cid, name = db.get_or_create_dm("seif", "ali")
cid2, _ = db.get_or_create_dm("ali", "seif")
assert cid == cid2, "same two people must get the same chat"
assert db.get_or_create_user("ali") == db.get_or_create_user("ali")
db.get_or_create_dm("ali", "selim")
assert sorted(c["name"] for c in db.get_user_chats("ali")) == ["dm:ali:seif", "dm:ali:selim"]
assert [c["name"] for c in db.get_user_chats("seif")] == ["dm:ali:seif"]
os.remove(db.DB_PATH)
print("Step 6 DB tests passed")
