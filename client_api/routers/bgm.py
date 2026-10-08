"""背景音乐：列表 / 上传（引擎 bgm 服务的薄封装，不改引擎）。"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, File, UploadFile
from loguru import logger

from app.services import bgm as bgm_service

from ..errors import BAD_PARAM, BizError, ok

router = APIRouter(prefix="/bgm", tags=["bgm"])

_ALLOWED_EXTS = {".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus"}


def _bgm_view(path: str, builtin_names: set[str]) -> dict:
    name = os.path.basename(path)
    builtin = name in builtin_names
    label: str
    sub = ""
    if builtin:
        label = "内置配乐"
    else:
        try:
            mtime = datetime.fromtimestamp(
                Path(path).stat().st_mtime, tz=UTC
            ).astimezone()
            label = f"我的配乐 · {mtime.strftime('%m-%d %H:%M')}"
        except OSError:
            label = "我的配乐"
        sub = name[:8]
    return {"name": name, "label": label, "sub": sub, "builtin": builtin}


@router.get("", summary="背景音乐列表（内置 + 我上传的）")
def list_bgm() -> dict:
    try:
        builtin_names = {
            os.path.basename(p) for p in bgm_service.list_builtin_bgm_files()
        }
        items = [
            _bgm_view(p, builtin_names) for p in bgm_service.list_bgm_files()
        ]
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api list bgm failed: {exc}")
        raise BizError(50001, "配乐列表没读出来，请稍后重试", 500)
    # 内置在前，我上传的按新到旧
    items.sort(key=lambda i: (1 if i["builtin"] else 0, i["name"]))
    return ok(items)


@router.post("/upload", summary="上传自己的背景音乐")
def upload_bgm(file: UploadFile = File(...)) -> dict:  # noqa: B008 — FastAPI 惯用写法
    filename = Path(file.filename or "").name
    ext = Path(filename).suffix.lower()
    if ext not in _ALLOWED_EXTS:
        raise BAD_PARAM(f"不支持这种音频（{ext or '无后缀'}），请传 MP3/WAV 等")
    try:
        stored = bgm_service.save_bgm_upload(filename, file.file)
    except ValueError as exc:
        raise BAD_PARAM(f"上传失败：{exc}")
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api upload bgm failed: {exc}")
        raise BizError(50001, "上传失败，请稍后重试", 500)
    return ok({"name": stored, "label": f"我的配乐 · {filename}"})
