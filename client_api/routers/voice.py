"""音色：可用配音列表（引擎 voice 注册表）。"""

from __future__ import annotations

from fastapi import APIRouter
from loguru import logger

from app.services import voice

from ..errors import ok

router = APIRouter(prefix="/voices", tags=["voices"])


def _voice_view(raw: str) -> dict:
    gender = ""
    if raw.endswith("-Female"):
        gender = "女声"
    elif raw.endswith("-Male"):
        gender = "男声"
    short = voice.parse_voice_name(raw)
    parts = short.split("-")
    locale = "-".join(parts[:2]) if len(parts) >= 3 else ""
    name = "-".join(parts[2:]) if len(parts) >= 3 else short
    note = "中文" if locale.startswith("zh") else locale
    if gender:
        note = f"{note}{gender}" if note else gender
    return {"id": raw, "name": name or short, "note": note, "is_v2": "V2" in raw}


@router.get("", summary="音色列表")
def list_voices() -> dict:
    try:
        raws = voice.get_all_azure_voices() or []
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api list voices failed: {exc}")
        raws = []
    # 中文优先，其余按原顺序
    raws = sorted(raws, key=lambda r: (0 if r.startswith("zh-") else 1, r))
    return ok([_voice_view(r) for r in raws])
