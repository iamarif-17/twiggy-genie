"""Passwords and bearer tokens. Only a hash of each token is stored."""
import hashlib, hmac, secrets
from datetime import timedelta
from fastapi import Depends, Header, HTTPException
from app.db import ApiToken, Session, User, now

TOKEN_DAYS = 30

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return salt.hex() + "$" + key.hex()

def verify_password(password: str, stored: str) -> bool:
    if "$" not in stored:
        return False  # eval users have no password and cannot log in
    salt_hex, key_hex = stored.split("$", 1)
    key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
    return hmac.compare_digest(key.hex(), key_hex)

def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def issue_token(s, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    s.add(ApiToken(token_hash=_digest(token), user_id=user_id,
                   expires_at=now() + timedelta(days=TOKEN_DAYS)))
    return token

def user_from_token(s, raw: str):
    """Shared by REST and the MCP server."""
    t = s.get(ApiToken, _digest(raw))
    if not t or t.expires_at <= now():
        return None
    return s.get(User, t.user_id)

def get_db():
    with Session.begin() as s:
        yield s

def current_user(authorization: str | None = Header(None), s=Depends(get_db)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token")
    user = user_from_token(s, authorization[7:].strip())
    if not user:
        raise HTTPException(401, "Invalid or expired token")
    return user
