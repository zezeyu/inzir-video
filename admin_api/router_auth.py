"""路由：登录 / 换发 / 注销 / 当前用户（C-01）。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from admin_api import audit, config
from admin_api.db import get_db
from admin_api.models import AdminUser
from admin_api.schemas import LoginRequest, MeOut, RefreshRequest, TokenPair, ok
from admin_api.security import (
    AuthError,
    client_ip,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    user = db.scalar(select(AdminUser).where(AdminUser.username == body.username))
    ip = client_ip(request)

    if user is not None and user.locked_until and user.locked_until > datetime.utcnow():
        remaining = int((user.locked_until - datetime.utcnow()).total_seconds() // 60) + 1
        raise AuthError(42901, f"账号已锁定，请 {remaining} 分钟后重试", http_status=423)

    if user is None or not verify_password(body.password, user.password_hash):
        if user is not None:
            user.failed_login_count = (user.failed_login_count or 0) + 1
            if user.failed_login_count >= config.LOGIN_MAX_FAILURES:
                user.locked_until = datetime.utcnow() + timedelta(
                    seconds=config.LOGIN_LOCK_SECONDS
                )
                user.failed_login_count = 0
                db.commit()
                audit.record(
                    db, user_id=user.id, action="login.locked",
                    resource_type="admin_user", resource_id=user.id, ip=ip,
                )
                raise AuthError(
                    42901,
                    f"连续输错 {config.LOGIN_MAX_FAILURES} 次，账号已锁定 10 分钟",
                    http_status=423,
                )
            db.commit()
        # 用户名不存在与密码错误返回同一句话，不枚举账号
        raise AuthError(40101, "账号或密码不正确", http_status=401)

    if user.status != "active":
        raise AuthError(40101, "账号已停用，请联系管理员", http_status=401)

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()

    audit.record(
        db, user_id=user.id, action="login", resource_type="admin_user",
        resource_id=user.id, ip=ip,
    )
    db.commit()
    return ok(
        TokenPair(
            access_token=create_access_token(user),
            refresh_token=create_refresh_token(user),
            expires_in=config.ACCESS_TOKEN_TTL_SECONDS,
            role=user.role,
            username=user.username,
        ).model_dump()
    )


@router.post("/refresh")
def refresh(body: RefreshRequest, db: Session = Depends(get_db)) -> dict:
    payload = decode_token(body.refresh_token, "refresh")
    user = db.get(AdminUser, payload.get("sub", ""))
    if user is None or user.status != "active":
        raise AuthError(40101, "登录已过期，请重新登录")
    return ok(
        TokenPair(
            access_token=create_access_token(user),
            refresh_token=create_refresh_token(user),
            expires_in=config.ACCESS_TOKEN_TTL_SECONDS,
            role=user.role,
            username=user.username,
        ).model_dump()
    )


@router.post("/logout")
def logout(request: Request, user: AdminUser = Depends(get_current_user),
           db: Session = Depends(get_db)) -> dict:
    audit.record(
        db, user_id=user.id, action="logout", resource_type="admin_user",
        resource_id=user.id, ip=client_ip(request),
    )
    db.commit()
    # JWT 无服务端会话，P0 由前端清除本地凭证；refresh 吊销留待 P1 黑名单表。
    return ok()


@router.get("/me")
def me(user: AdminUser = Depends(get_current_user)) -> dict:
    return ok(
        MeOut(
            id=user.id,
            username=user.username,
            role=user.role,
            status=user.status,
            last_login_at=user.last_login_at,
        ).model_dump()
    )
