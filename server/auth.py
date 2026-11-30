"""Registration, login, password hashing and login tokens.

Owner: Selim Ramzy

Passwords are never stored. We store a salted PBKDF2-SHA256 hash:
    "pbkdf2_sha256$<iterations>$<salt hex>$<hash hex>"
"""
import hashlib
import hmac
import os
import re
import secrets

from server import db

ITERATIONS = 200_000                       # slow on purpose: makes guessing passwords expensive
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
MIN_PASSWORD = 4


class AuthError(Exception):
    """Wrong password, name taken, invalid name, ..."""


def hash_password(password: str) -> str:
    salt = os.urandom(16)                  # random per user: same password -> different hash
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_hex, hash_hex = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
    return hmac.compare_digest(digest.hex(), hash_hex)   # constant time: doesn't leak where it differs


def new_session(username: str) -> str:
    token = secrets.token_urlsafe(32)      # unguessable random string
    db.save_session(token, username)
    return token


def register(username: str, password: str) -> str:
    """Create an account and return a login token."""
    if not USERNAME_RE.match(username):
        raise AuthError("username must be 3-20 letters, digits or _")
    if len(password) < MIN_PASSWORD:
        raise AuthError(f"password must be at least {MIN_PASSWORD} characters")
    try:
        db.create_account(username, hash_password(password))
    except ValueError:
        raise AuthError("username already taken")
    return new_session(username)


def login(username: str, password: str) -> str:
    """Check the password and return a new login token."""
    user = db.get_user(username)
    if not user or not user["pw_hash"] or not verify_password(password, user["pw_hash"]):
        raise AuthError("wrong username or password")   # same message either way: don't reveal which
    return new_session(username)


def user_for_token(token: str) -> str | None:
    return db.get_session_user(token) if token else None


def logout(token: str):
    db.delete_session(token)