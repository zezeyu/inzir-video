"""client_api 入口：FastAPI 应用装配 + 异常信封 + 本地运行器。"""

from __future__ import annotations

from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

# client_api 文件日志：storage/logs/client_api.log（Electron 不存 stderr，排障用）
try:
    _log_dir = Path(__file__).resolve().parent.parent / "storage" / "logs"
    _log_dir.mkdir(parents=True, exist_ok=True)
    logger.add(
        str(_log_dir / "client_api.log"),
        rotation="5 MB",
        retention=3,
        encoding="utf-8",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {message}",
    )
except Exception:
    pass

from . import config as api_config
from .errors import BizError, envelope
from .routers import (
    bgm,
    materials,
    media,
    options,
    quote,
    script,
    settings,
    shops,
    subject,
    tasks,
    trending,
    voice,
    works,
)

API_CONTRACT_VERSION = 3


def create_app() -> FastAPI:
    app = FastAPI(title="引知智影本地接口", version="0.1.0")

    @app.exception_handler(BizError)
    async def biz_error_handler(_: Request, exc: BizError):
        return JSONResponse(
            status_code=exc.http_status, content=envelope(exc.code, exc.message)
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError):
        details = []
        for err in exc.errors():
            loc = ".".join(str(p) for p in err.get("loc", ()))
            details.append(f"{loc}: {err.get('msg', '')}")
        message = "填的内容有点问题：" + "；".join(details[:3]) if details else "填的内容有点问题"
        return JSONResponse(status_code=422, content=envelope(42201, message))

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, exc: Exception):
        logger.exception(f"client_api unhandled error: {exc}")
        return JSONResponse(status_code=500, content=envelope(50001, "服务开小差了，请稍后重试"))

    # 本地前端（Vite dev / Electron file 协议）跨域放行本地源；
    # file:// 页面发出的请求 Origin 为字符串 "null"，必须显式放行否则接口读不到
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:8765",
            "http://localhost:8765",
            "null",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", tags=["health"])
    def health() -> dict:
        return {
            "code": 0,
            "message": "ok",
            "data": {"status": "ok", "contract_version": API_CONTRACT_VERSION},
        }

    for mod in (tasks, materials, works, shops, options, script, voice, quote, bgm, settings, trending, subject):
        app.include_router(mod.router, prefix="/api")
    # S6 发布账号：router 自带 /api/publish 前缀
    from client_api.routers import publish as publish_router
    app.include_router(publish_router.router)
    # P0 兑换码系统：router 自带 /api/license 前缀
    from client_api.routers import license as license_router
    app.include_router(license_router.router)
    # S7a 数字人：router 自带 /api/digital-human 前缀
    from client_api.routers import digital_human as dh_router
    app.include_router(dh_router.router)
    # 智能体专用 API：router 自带 /api/agent 前缀
    from client_api.routers import agent as agent_router
    app.include_router(agent_router.router)
    # S6c：启动定时发布调度（进程内）
    try:
        publish_router.start_scheduler()
    except Exception:
        pass
    # /media 挂在根下（浏览器 <video>/<img> 直接引用）
    app.include_router(media.router)
    return app


app = create_app()


def main() -> None:
    logger.info(f"client_api listening on http://{api_config.HOST}:{api_config.PORT}")
    uvicorn.run(
        "client_api.main:app",
        host=api_config.HOST,
        port=api_config.PORT,
        log_level="warning",
    )


if __name__ == "__main__":
    main()
