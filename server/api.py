"""HTTP endpoints: register, login, logout, user lookup, chat list, create group.

Owner: Abdelrahman Shoeera

Every endpoint except register/login needs the header
    Authorization: Bearer <token>
"""
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from server import auth, db

router = APIRouter(prefix="/api")


class Credentials(BaseModel):
    username: str
    password: str


class NewGroup(BaseModel):
    title: str
    members: list[str]


def current_user(authorization: str = Header(default="")) -> str:
    """Dependency: turns the Authorization header into a username, or 401."""
    token = authorization.removeprefix("Bearer ").strip()
    user = auth.user_for_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="not logged in")
    return user


@router.post("/register")
def register(body: Credentials):
    try:
        token = auth.register(body.username.strip(), body.password)
    except auth.AuthError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"token": token, "username": body.username.strip()}


@router.post("/login")
def login(body: Credentials):
    try:
        token = auth.login(body.username.strip(), body.password)
    except auth.AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))
    return {"token": token, "username": body.username.strip()}


@router.post("/logout")
def logout(authorization: str = Header(default="")):
    auth.logout(authorization.removeprefix("Bearer ").strip())
    return {"ok": True}


@router.get("/me")
def me(user: str = Depends(current_user)):
    return {"username": user}


@router.get("/users/{name}")
def user_exists(name: str, user: str = Depends(current_user)):
    """Used before starting a direct chat: does this person have an account?"""
    return {"exists": db.is_registered(name)}


@router.get("/chats")
def my_chats(user: str = Depends(current_user)):
    """Every chat I'm in, with group titles and members, so a new device knows them."""
    return [
        {"chat": c["name"], "is_group": bool(c["is_group"]), "title": c["title"],
         "members": db.get_chat_members(c["id"])}
        for c in db.get_user_chats(user)
    ]


@router.post("/groups")
def create_group(body: NewGroup, user: str = Depends(current_user)):
    title = body.title.strip()
    members = sorted({m.strip() for m in body.members if m.strip()} | {user})
    if not 1 <= len(title) <= 40:
        raise HTTPException(status_code=400, detail="title must be 1-40 characters")
    if len(members) < 3:
        raise HTTPException(status_code=400, detail="a group needs at least 2 other members")
    unknown = [m for m in members if not db.is_registered(m)]
    if unknown:
        raise HTTPException(status_code=400, detail=f"no such user: {', '.join(unknown)}")
    _, chat = db.create_group(title, members)
    return {"chat": chat, "is_group": True, "title": title, "members": members}