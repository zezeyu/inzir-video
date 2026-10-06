"""鉴权与权限：JWT（access 2h + refresh 7d）、登录锁定、RBAC。

对应需求 C-01 / C-02，错误码遵循 DEV 4.1（40101 未登录 / 40301 无权限 /
42901 锁定限流）。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from admin_api import config
from admin_api.db import get_db
from admin_api.models import AdminUser

ALGORITHM = "HS256"
_bearer = HTTPBearer(auto_error=False)


class AuthError(Exception):
    def __init__(self, code: int, message: str, http_status: int = 401):
        self.code = code
        self.message = message
        self.http_status = http_status
        super().__init__(message)


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def _create_token(sub: str, role: str, kind: str, ttl: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "role": role,
        "kind": kind,
        "iat": now,
        "exp": now + timedelta(seconds=ttl),
    }
    return jwt.encode(payload, config.SECRET_KEY, algorithm=ALGORITHM)


def create_access_token(user: AdminUser) -> str:
    return _create_token(user.id, user.role, "access", config.ACCESS_TOKEN_TTL_SECONDS)


def create_refresh_token(user: AdminUser) -> str:
    return _create_token(user.id, user.role, "refresh", config.REFRESH_TOKEN_TTL_SECONDS)


def decode_token(token: str, expected_kind: str = "access") -> dict:
    try:
        payload = jwt.decode(token, config.SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise AuthError(40101, "登录已过期，请重新登录")
    except jwt.InvalidTokenError:
        raise AuthError(40101, "登录凭证无效，请重新登录")
    if payload.get("kind") != expected_kind:
        raise AuthError(40101, "登录凭证无效，请重新登录")
    return payload


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> AdminUser:
    if credentials is None:
        raise AuthError(40101, "请先登录")
    payload = decode_token(credentials.credentials, "access")
    user = db.get(AdminUser, payload.get("sub", ""))
    if user is None or user.status != "active":
        raise AuthError(40101, "账号不可用，请联系管理员")
    return user


def require_role(*roles: str):
    """路由依赖：服务端同规则校验（C-02），不散落在 handler。"""

    def checker(user: AdminUser = Depends(get_current_user)) -> AdminUser:
        if user.role not in roles:
            raise AuthError(40301, "当前账号没有此操作权限", http_status=403)
        return user

    return checker


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""
