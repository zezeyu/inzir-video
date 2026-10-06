"""操作日志查询（C-03，管理员可查；筛选 P1 先做基础版）。"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from admin_api.db import get_db
from admin_api.models import AdminUser, AuditLog
from admin_api.schemas import PageData, ok
from admin_api.security import require_role

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("")
def list_audit_logs(
    action: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=96),
    db: Session = Depends(get_db),
    user=Depends(require_role("admin")),
) -> dict:
    query = select(AuditLog)
    if action:
        query = query.where(AuditLog.action.like(f"{action}%"))
    if user_id:
        query = query.where(AuditLog.user_id == user_id)
    if start:
        query = query.where(AuditLog.created_at >= start)
    if end:
        query = query.where(AuditLog.created_at <= end)

    from sqlalchemy import func

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    usernames = {
        u.id: u.username
        for u in db.scalars(
            select(AdminUser).where(AdminUser.id.in_({r.user_id for r in rows if r.user_id}))
        ).all()
    }
    items = [
        {
            "id": r.id,
            "user_id": r.user_id,
            "username": usernames.get(r.user_id or "", "系统"),
            "action": r.action,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "detail": r.detail,
            "ip": r.ip,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    return ok(PageData(items=items, total=total, page=page, page_size=page_size).model_dump())
