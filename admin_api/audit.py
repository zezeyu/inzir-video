"""操作日志：谁、何时、对什么、改了什么（C-03）。只增不改。"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from admin_api.models import AuditLog


def record(
    db: Session,
    *,
    user_id: str | None,
    action: str,
    resource_type: str = "",
    resource_id: str = "",
    detail: dict[str, Any] | None = None,
    ip: str = "",
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        detail=detail or {},
        ip=ip,
    )
    db.add(entry)
    db.flush()
    return entry
