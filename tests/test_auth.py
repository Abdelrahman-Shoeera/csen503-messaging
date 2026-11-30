"""Tests for accounts, passwords, login tokens and groups. Run from the repo root:
    python -m tests.test_auth

Owner: Selim Ramzy
"""
import os

from server import auth, db

db.DB_PATH = "test.db"
if os.path.exists(db.DB_PATH):
    os.remove(db.DB_PATH)
db.init_db()


def fails(fn, *args) -> bool:
    try:
        fn(*args)
        return False
    except auth.AuthError:
        return True


# Passwords are hashed, salted, and checked correctly
h1, h2 = auth.hash_password("secret"), auth.hash_password("secret")
assert h1 != h2, "same password must give different hashes (random salt)"
assert "secret" not in h1
assert auth.verify_password("secret", h1) and not auth.verify_password("Secret", h1)

# Register / login
token = auth.register("ali", "pass1")
assert auth.user_for_token(token) == "ali"
assert fails(auth.register, "ali", "other")          # name taken
assert fails(auth.register, "a:b", "pass1")          # ":" would break chat names
assert fails(auth.register, "bob", "123")            # password too short
assert fails(auth.login, "ali", "wrong")
assert fails(auth.login, "nobody", "pass1")
assert auth.user_for_token(auth.login("ali", "pass1")) == "ali"
assert auth.user_for_token("made-up-token") is None

# Logout kills the token
auth.logout(token)
assert auth.user_for_token(token) is None

# Groups
for name in ("seif", "selim"):
    auth.register(name, "pass1")
chat_id, chat = db.create_group("Team 124", ["ali", "seif", "selim"])
assert chat.startswith("group:")
assert db.get_chat_members(chat_id) == ["ali", "seif", "selim"]
assert db.get_chat(chat)["title"] == "Team 124"
assert chat in [c["name"] for c in db.get_user_chats("seif")]

os.remove(db.DB_PATH)
print("All auth tests passed")