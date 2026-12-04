from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..db import get_db
from ..models import AuditLog, User
from ..security import admin

router = APIRouter(prefix="/api/audit-logs")


@router.get("")
def list_audit_logs(request: Request, username: str = "", action: str = "", date_from: date | None = None,
                    date_to: date | None = None, limit: int = 50, offset: int = 0,
                    db: Session = Depends(get_db), user: User = Depends(admin)):
    conditions = []
    if username:
        conditions.append(AuditLog.username == username.strip().lower())
    if action:
        conditions.append(AuditLog.action == action)
    if date_from:
        conditions.append(AuditLog.created_at >= datetime.combine(date_from, time.min, timezone.utc))
    if date_to:
        conditions.append(AuditLog.created_at < datetime.combine(date_to + timedelta(days=1), time.min, timezone.utc))
    limit = max(1, min(limit, 200))
    rows = db.scalars(select(AuditLog).where(*conditions).order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
    total = db.scalar(select(func.count(AuditLog.id)).where(*conditions))
    actions = db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)).all()
    items = [{
        "id": r.id, "createdAt": r.created_at.isoformat(), "username": r.username, "action": r.action,
        "targetType": r.target_type, "targetId": r.target_id, "details": r.details,
        "ipAddress": str(r.ip_address) if r.ip_address else None, "userAgent": r.user_agent,
    } for r in rows]
    audit.record(db, request, "audit.view", details={"username": username, "action": action,
                 "dateFrom": date_from and date_from.isoformat(), "dateTo": date_to and date_to.isoformat()})
    db.commit()
    return {"items": items, "total": total, "actions": actions}
