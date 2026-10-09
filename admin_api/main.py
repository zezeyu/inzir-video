"""FastAPI 应用入口。

启动：``uvicorn admin_api.main:app --port 8000``
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from admin_api import config, fonts
from admin_api.db import SessionLocal, init_db
from admin_api.models import AdminUser
from admin_api.schemas import BizError, ok
from admin_api.security import AuthError
from admin_api.services import storage

logger = logging.getLogger("admin_api")

API_PREFIX = "/api/v1"


def _seed_admin() -> None:
    """首个管理员兜底（仅在用户表为空时创建）。"""
    db = SessionLocal()
    try:
        exists = db.scalar(select(AdminUser).limit(1))
        if exists is None:
            from admin_api.security import hash_password

            password = "Admin@123456"
            user = AdminUser(
                username="admin",
                password_hash=hash_password(password),
                role="admin",
                status="active",
            )
            db.add(user)
            db.commit()
            logger.warning(
                "已创建初始管理员 admin（密码见 docs/PENDING_CONFIRMATIONS.md，"
                "首次登录后请立即修改）"
            )
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.ensure_dirs()
    init_db()
    fonts.ensure_web_fonts()
    _seed_admin()
    yield


app = FastAPI(title="引知智影 · 运营后台 API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    # P0 开发期放行本机 vite；上线由 nginx 同源托管，白名单收紧。
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- 统一响应


def _envelope(code: int, message: str) -> dict:
    return {"code": code, "message": message, "data": None}


@app.exception_handler(AuthError)
async def auth_error_handler(request: Request, exc: AuthError) -> JSONResponse:
    return JSONResponse(status_code=exc.http_status, content=_envelope(exc.code, exc.message))


@app.exception_handler(BizError)
async def biz_error_handler(request: Request, exc: BizError) -> JSONResponse:
    return JSONResponse(status_code=exc.http_status, content=_envelope(exc.code, exc.message))


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # 参数错误统一 42201，首条信息面向运营人员（不裸露英文 pydantic 原文）
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(p) for p in first.get("loc", [])[1:]) or "输入"
    message = str(first.get("msg") or "输入有误")
    # pydantic 的英文提示换成中文短句
    replacements = {
        "Field required": "此项为必填",
        "Input should be a valid string": "请输入文字",
        "String should have at least 1 item": "请至少选择一项",
        "Input should be less than or equal to 96": "每页最多 96 条",
    }
    message = replacements.get(message, message)
    return JSONResponse(
        status_code=422, content=_envelope(42201, f"{field}: {message}")
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error: %s", exc)
    return JSONResponse(status_code=500, content=_envelope(50001, "服务开小差了，请稍后重试"))


@app.get("/api/v1/health")
def health() -> dict:
    return ok({"status": "up"})


# ---------------------------------------------------------------- 媒体与字体


_MEDIA_TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".mp4": "video/mp4", ".webm": "video/webm",
    ".mov": "video/quicktime",
}


def _range_stream(path: Path, start: int, end: int, chunk: int = 1 << 16):
    with path.open("rb") as fh:
        fh.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            data = fh.read(min(chunk, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data


@app.get("/media/{key:path}")
def serve_media(key: str, request: Request, exp: int = Query(...), sig: str = Query(...)) -> Response:
    """签名媒体 URL（<img>/<video> 无法带 Authorization 头）。

    支持 Range：500MB 视频在浏览器里拖进度条必须能分段读取。
    """
    if not storage.verify_media_sig(key, exp, sig):
        return JSONResponse(status_code=403, content=_envelope(40301, "链接已过期"))
    try:
        path = storage.media_file_path(key)
    except FileNotFoundError:
        return JSONResponse(status_code=404, content=_envelope(40401, "文件不存在"))
    if not path.is_file():
        return JSONResponse(status_code=404, content=_envelope(40401, "文件不存在"))
    media_type = _MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")
    size = path.stat().st_size

    range_header = request.headers.get("range")
    if range_header and range_header.startswith("bytes="):
        try:
            spec = range_header[len("bytes="):].split(",")[0]
            start_s, _, end_s = spec.partition("-")
            start = int(start_s) if start_s else max(0, size - int(end_s))
            end = int(end_s) if end_s else size - 1
            end = min(end, size - 1)
            if start > end or start >= size:
                raise ValueError
        except ValueError:
            return JSONResponse(
                status_code=416,
                content=_envelope(42201, "请求的数据范围无效"),
                headers={"Content-Range": f"bytes */{size}"},
            )
        return StreamingResponse(
            _range_stream(path, start, end),
            status_code=206,
            media_type=media_type,
            headers={
                "Content-Range": f"bytes {start}-{end}/{size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(end - start + 1),
            },
        )
    # 全量也走流式：500MB 原始文件不能整块读进内存
    return StreamingResponse(
        _range_stream(path, 0, size - 1),
        status_code=200,
        media_type=media_type,
        headers={"Accept-Ranges": "bytes", "Content-Length": str(size)},
    )


config.ensure_dirs()  # StaticFiles 挂载要求目录存在（含测试环境）
app.mount("/fonts", StaticFiles(directory=config.FONTS_SERVE_DIR), name="fonts")


# ---------------------------------------------------------------- 路由


from admin_api import (  # noqa: E402 — 依赖 app 上下文之后注册
    router_accounts,
    router_assets,
    router_audit,
    router_auth,
    router_bgm,
    router_enums,
    router_sync,
    router_taxonomy,
    router_templates,
)

for router_module in (
    router_auth, router_accounts, router_bgm, router_enums, router_assets, router_taxonomy,
    router_templates, router_audit, router_sync,
):
    app.include_router(router_module.router, prefix=API_PREFIX)


@app.get("/api/v1/openapi.json", include_in_schema=False)
def openapi_json():
    return app.openapi()
