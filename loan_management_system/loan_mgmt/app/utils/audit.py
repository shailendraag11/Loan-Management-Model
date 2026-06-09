import json
import datetime
from fastapi import Request
from sqlalchemy.orm import Session
from app.models import AuditLog, AuditAction


def log_audit(
    db: Session,
    action: AuditAction,
    entity_type: str,
    entity_id: int = None,
    old_values: dict = None,
    new_values: dict = None,
    user_id: int = None,
    request: Request = None,
    description: str = None,
):
    ip = None
    ua = None
    if request:
        ip = request.client.host if request.client else None
        ua = request.headers.get("user-agent", "")[:256]

    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        old_values=json.dumps(old_values, default=str) if old_values else None,
        new_values=json.dumps(new_values, default=str) if new_values else None,
        ip_address=ip,
        user_agent=ua,
        description=description,
        created_at=datetime.datetime.utcnow(),
    )
    db.add(entry)
    db.commit()
