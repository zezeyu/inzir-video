"""账号管理（仅管理员，C-05）。

- GET /accounts：账号列表
- POST /accounts：新建账号 {username, password, role}
- POST /accounts/{id}/password：重置密码
- POST /accounts/{id}/status：{action: enable|disable}

全部动作写审计日志。运营访问返回 403。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from admin_api import audit
from admin_api.db import get_db
from admin_api.models import AdminUser
from admin_api.schemas import ok
from admin_api.security import AuthError, client_ip, hash_password, require_role

router = APIRouter(prefix="/accounts", tags=["accounts"])

require_admin = require_role("admin")


def _view(u: AdminUser) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "role": u.role,
        "role_name": "管理员" if u.role == "admin" else "运营",
        "status": u.status,
        "status_name": "正常" if u.status == "active" else "已停用",
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


class CreateAccountRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=8, max_length=64)
    role: str = Field("operator")


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=64)


class StatusRequest(BaseModel):
    action: str = Field(...)  # enable | disable


@router.get("", summary="账号列表")
def list_accounts(
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    users = db.scalars(select(AdminUser).order_by(AdminUser.created_at)).all()
    return ok({"items": [_view(u) for u in users]})


@router.post("", summary="新建账号")
def create_account(
    body: CreateAccountRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    username = body.username.strip()
    if body.role not in ("admin", "operator"):
        raise AuthError(42201, "角色只能是管理员或运营", http_status=422)
    exists = db.scalar(select(AdminUser).where(AdminUser.username == username))
    if exists is not None:
        raise AuthError(42201, "这个用户名已经有人用了", http_status=422)
    user = AdminUser(
        username=username,
        password_hash=hash_password(body.password),
        role=body.role,
        status="active",
    )
    db.add(user)
    db.commit()
    audit.record(
        db, user_id=admin.id, action="account.create",
        resource_type="admin_user", resource_id=user.id,
        detail={"username": username, "role": body.role},
        ip=client_ip(request),
    )
    db.commit()
    return ok(_view(user))


@router.post("/{user_id}/password", summary="重置密码")
def reset_password(
    user_id: str,
    body: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    user = db.get(AdminUser, user_id)
    if user is None:
        raise AuthError(40401, "账号不存在", http_status=404)
    user.password_hash = hash_password(body.new_password)
    user.failed_login_count = 0
    user.locked_until = None
    db.commit()
    audit.record(
        db, user_id=admin.id, action="account.reset_password",
        resource_type="admin_user", resource_id=user.id,
        ip=client_ip(request),
    )
    db.commit()
    return ok({"id": user.id})


@router.post("/{user_id}/status", summary="启用/停用账号")
def change_status(
    user_id: str,
    body: StatusRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    if body.action not in ("enable", "disable"):
        raise AuthError(42201, "操作只能是启用或停用", http_status=422)
    user = db.get(AdminUser, user_id)
    if user is None:
        raise AuthError(40401, "账号不存在", http_status=404)
    if body.action == "disable":
        if user.id == admin.id:
            raise AuthError(42201, "不能停用自己的账号", http_status=422)
        if user.role == "admin":
            # 不可停用最后一个可用管理员
            others = db.scalars(
                select(AdminUser).where(
                    AdminUser.role == "admin",
                    AdminUser.status == "active",
                    AdminUser.id != user.id,
                )
            ).all()
            if not others:
                raise AuthError(42201, "不能停用最后一个管理员", http_status=422)
    user.status = "active" if body.action == "enable" else "disabled"
    if body.action == "enable":
        user.failed_login_count = 0
        user.locked_until = None
    db.commit()
    audit.record(
        db, user_id=admin.id, action=f"account.{body.action}",
        resource_type="admin_user", resource_id=user.id,
        ip=client_ip(request),
    )
    db.commit()
    return ok(_view(user))
