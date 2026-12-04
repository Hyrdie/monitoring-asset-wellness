from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..db import get_db
from ..models import User
from ..schemas import UserCreate, UserOut, UserUpdate
from ..security import admin, hash_password, issue_token, set_session_cookie

router = APIRouter(prefix="/api/users")


@router.get("", response_model=list[UserOut])
def list_users(request: Request, db: Session = Depends(get_db), actor: User = Depends(admin)):
    users = db.scalars(select(User).order_by(User.username)).all()
    audit.record(db, request, "user.list")
    db.commit()
    return users


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin)):
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise HTTPException(409, "Nama pengguna sudah dipakai.")
    user = User(username=body.username, full_name=body.full_name.strip(), role=body.role,
                password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    audit.record(db, request, "user.create", target_type="user", target_id=user.id,
                 details={"username": user.username, "role": user.role.value})
    db.commit()
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, request: Request, response: Response,
                db: Session = Depends(get_db), actor: User = Depends(admin)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Pengguna tidak ditemukan.")
    if user.id == actor.id and ((body.role and body.role != user.role) or body.is_active is False):
        raise HTTPException(400, "Anda tidak dapat mengubah peran atau menonaktifkan akun sendiri.")
    changes = {}
    if body.full_name is not None and body.full_name.strip() != user.full_name:
        changes["fullName"] = [user.full_name, body.full_name.strip()]
        user.full_name = body.full_name.strip()
    if body.role is not None and body.role != user.role:
        changes["role"] = [user.role.value, body.role.value]
        user.role = body.role
    if body.is_active is not None and body.is_active != user.is_active:
        changes["isActive"] = [user.is_active, body.is_active]
        user.is_active = body.is_active
    if body.password is not None:
        changes["password"] = "reset"
        user.password_hash = hash_password(body.password)
    if not changes:
        return user
    if changes.keys() - {"fullName"}:
        user.token_version += 1
    audit.record(db, request, "user.update", target_type="user", target_id=user.id,
                 details={"username": user.username, "changes": changes})
    db.commit()
    if user.id == actor.id:
        set_session_cookie(response, issue_token(user))
    return user
