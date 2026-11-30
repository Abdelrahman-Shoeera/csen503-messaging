"""What the server does with each message type (msg, sync), for direct and group chats.

This is where "no loss", "no duplication" and "sync after reconnect" happen.
Handlers build plain dicts; manager.send_to encodes them in whichever
protocol (JSON or binary) the receiving phone uses.
Owner: Seif Ehab
"""
from server import db


def deliver_frame(row: dict, chat: str) -> dict:
    """Turn a stored message (a DB row) into a 'deliver' message for a phone."""
    return {
        "type": "deliver",
        "msg_id": row["msg_id"],
        "from": row["sender"],
        "chat": chat,
        "seq": row["seq"],
        "ts": row["ts"],
        "body": row["body"],
    }


async def handle_msg(user: str, msg: dict, manager):
    """A phone sent a chat message, to a person ("seif") or a group ("group:5").

    1. Store it (the DB ignores a msg_id it has already seen -> no duplicates).
    2. ACK the sender with the seq number -> sender stops resending.
    3. Push it to every other member who is online. Offline members get it on sync.
    """
    to = msg["to"]
    if not to or to == user or not msg["body"].strip():
        return

    if to.startswith("group:"):
        chat = db.get_chat(to)
        if chat is None or not chat["is_group"]:
            return
        members = db.get_chat_members(chat["id"])
        if user not in members:
            return                                   # only members may post
        chat_id, chat_name = chat["id"], chat["name"]
        recipients = [m for m in members if m != user]
    else:
        if not db.is_registered(to):
            return                                   # no such account
        chat_id, chat_name = db.get_or_create_dm(user, to)
        recipients = [to]

    seq = db.save_message(msg["msg_id"], chat_id, user, msg["body"], msg["ts"])
    await manager.send_to(user, {"type": "ack", "msg_id": msg["msg_id"], "chat": chat_name, "seq": seq})

    row = {"msg_id": msg["msg_id"], "sender": user, "seq": seq, "ts": msg["ts"], "body": msg["body"]}
    frame = deliver_frame(row, chat_name)
    for member in recipients:                        # group fan-out: one copy per online member
        await manager.send_to(member, frame)


async def handle_sync(user: str, msg: dict, manager):
    """A phone (re)connected and says the last seq it has in each chat.

    We send back every message after that, in every chat the user is in.
    A chat the phone doesn't know yet counts as last seq 0 -> full history.
    """
    missed = []
    for chat in db.get_user_chats(user):
        since = msg["last_seqs"].get(chat["name"], 0)
        if not isinstance(since, int) or isinstance(since, bool):
            since = 0
        for row in db.get_messages_since(chat["id"], since):
            missed.append(deliver_frame(row, chat["name"]))
    await manager.send_to(user, {"type": "sync_resp", "messages": missed})
