from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..db import get_db
from ..models import User
from ..schemas import Login, UserOut
from ..security import (clear_session_cookie, current_user, issue_token, set_session_cookie, verify_password)

router = APIRouter(prefix="/api/auth")


@router.post("/login", response_model=UserOut)
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    username = body.username.strip().lower()
    user = db.scalar(select(User).where(User.username == username))
    password_ok = verify_password(body.password, user.password_hash if user else None)
    if not password_ok or not user.is_active:
        audit.record(db, request, "auth.login_failed", user=user, username=username,
                     details={"reason": "inactive" if password_ok else "invalid_credentials"})
        db.commit()
        raise HTTPException(401, "Nama pengguna atau kata sandi salah.")
    token = issue_token(user)
    user.last_login_at = datetime.now(timezone.utc)
    audit.record(db, request, "auth.login", user=user)
    db.commit()
    set_session_cookie(response, token)
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    try:
        user = current_user(request, db)
    except HTTPException:
        user = None
    if user:
        audit.record(db, request, "auth.logout", user=user)
        db.commit()
    clear_session_cookie(response)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
