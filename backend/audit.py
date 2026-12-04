import ipaddress

from fastapi import Request
from sqlalchemy.orm import Session

from .models import AuditLog, User


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    candidate = forwarded or request.headers.get("x-real-ip") or (request.client.host if request.client else "")
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def record(db: Session, request: Request, action: str, *, user: User | None = None, username: str | None = None,
           target_type: str | None = None, target_id=None, details: dict | None = None):
    """Add an audit entry to the session; the caller commits it with the rest of the action."""
    user = user or getattr(request.state, "user", None)
    db.add(AuditLog(
        user_id=user.id if user else None,
        username=(user.username if user else username) or "",
        action=action,
        target_type=target_type,
        target_id=None if target_id is None else str(target_id),
        details=details,
        ip_address=client_ip(request),
        user_agent=(request.headers.get("user-agent") or "")[:500] or None,
    ))
