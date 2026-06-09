from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import AuditLog, User
from app.utils.auth import get_current_user

from app.templates_config import templates

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/", response_class=HTMLResponse)
async def audit_log(
    request: Request,
    page: int = 1,
    entity_type: str = "",
    action: str = "",
    search: str = "",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    per_page = 50
    q = db.query(AuditLog)
    if entity_type:
        q = q.filter(AuditLog.entity_type == entity_type)
    if action:
        q = q.filter(AuditLog.action == action)
    if search:
        q = q.filter(AuditLog.description.ilike(f"%{search}%"))

    total = q.count()
    logs = q.order_by(AuditLog.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()

    entity_types = [r[0] for r in db.query(AuditLog.entity_type).distinct().all()]
    actions = [r[0] for r in db.query(AuditLog.action).distinct().all()]

    return templates.TemplateResponse("audit/list.html", {
        "request": request,
        "logs": logs,
        "page": page,
        "total": total,
        "per_page": per_page,
        "entity_type": entity_type,
        "action": action,
        "search": search,
        "entity_types": entity_types,
        "actions": actions,
        "current_user": current_user,
    })
