from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import Role, User

COOKIE_NAME = "aw_session"
_DUMMY_HASH = "$2b$12$OxoR8izmPqdryO8nM4pG2.6eKS4dnxHpESfRgWaHsmlNFP0/qL67y"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    # Always run bcrypt so unknown usernames take as long as wrong passwords.
    valid = bcrypt.checkpw(password.encode()[:72], (password_hash or _DUMMY_HASH).encode())
    return valid and password_hash is not None


def _secret() -> str:
    if len(settings.jwt_secret) < 32:
        raise HTTPException(503, "JWT_SECRET belum dikonfigurasi (minimal 32 karakter).")
    return settings.jwt_secret


def issue_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    claims = {"sub": str(user.id), "ver": user.token_version, "iat": now, "exp": now + timedelta(hours=settings.session_hours)}
    return jwt.encode(claims, _secret(), algorithm="HS256")


def set_session_cookie(response, token: str):
    response.set_cookie(COOKIE_NAME, token, max_age=settings.session_hours * 3600, httponly=True,
                        secure=settings.cookie_secure, samesite="strict", path="/")


def clear_session_cookie(response):
    response.delete_cookie(COOKIE_NAME, httponly=True, secure=settings.cookie_secure, samesite="strict", path="/")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(401, "Silakan masuk.")
    claims = {}
    try:
        claims = jwt.decode(token, _secret(), algorithms=["HS256"])
        user = db.get(User, int(claims["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        user = None
    if user is None or not user.is_active or user.token_version != claims.get("ver"):
        raise HTTPException(401, "Sesi berakhir. Silakan masuk kembali.")
    request.state.user = user
    return user


def require(*roles: Role):
    def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Anda tidak memiliki akses untuk tindakan ini.")
        return user
    return check


any_user = require(Role.admin, Role.uploader, Role.viewer)
uploader = require(Role.admin, Role.uploader)
admin = require(Role.admin)
