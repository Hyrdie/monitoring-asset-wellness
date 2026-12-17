"""Confirmations of an asset's current age category (M/T/ST), with who confirmed it and when."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..db import get_db
from ..models import AgeConfirmation, User
from ..schemas import AgeConfirmationIn
from ..security import any_user, uploader

router = APIRouter(prefix="/api/age-confirmations")


def _out(row: AgeConfirmation) -> dict:
    return {
        "id": row.id, "kks": row.kks, "category": row.category, "confirmed": row.confirmed_category,
        "decision": row.decision, "note": row.note,
        "username": row.username, "fullName": row.full_name, "createdAt": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("")
def list_confirmations(db: Session = Depends(get_db), user: User = Depends(any_user)):
    rows = db.scalars(select(AgeConfirmation).order_by(AgeConfirmation.created_at.desc(), AgeConfirmation.id.desc()))
    return [_out(row) for row in rows]


@router.post("", status_code=201)
def confirm(body: AgeConfirmationIn, request: Request, db: Session = Depends(get_db), user: User = Depends(uploader)):
    recorded = body.category.strip().upper()
    row = AgeConfirmation(kks=body.kks.strip().upper(), category=recorded, confirmed_category=body.confirmed,
                          decision="sesuai" if body.confirmed == recorded else "tidak_sesuai",
                          note=body.note.strip(), user_id=user.id, username=user.username, full_name=user.full_name or "")
    db.add(row)
    audit.record(db, request, "age_category.confirm", user=user, target_type="asset", target_id=row.kks,
                 details={"category": row.category, "confirmed": row.confirmed_category, "decision": row.decision})
    db.commit()
    db.refresh(row)
    return _out(row)
