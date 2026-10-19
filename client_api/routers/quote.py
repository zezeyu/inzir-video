"""用量预估：AI 生成档出片前报价卡（镜头数 × 约秒数 ≈ 用量）。"""

from __future__ import annotations

from fastapi import APIRouter, Query
from loguru import logger

from app.config import config
from app.services import prompt_director

from .. import engine
from ..errors import BLOCKED, ok

router = APIRouter(prefix="/quote", tags=["quote"])


@router.get("/estimate", summary="AI 生成档画面用量预估")
def estimate(
    script: str = Query(""),
    source: str = Query("ai"),
) -> dict:
    engine_source = engine.resolve_video_source(source)
    if engine_source not in engine.AI_VIDEO_SOURCES:
        raise BLOCKED(engine.zh("Wizard AI Provider Missing"))
    configured_key = engine._AI_VIDEO_CONFIG_KEYS.get(engine_source)
    if not configured_key or not str(config.app.get(configured_key, "") or "").strip():
        raise BLOCKED(engine.zh("Wizard AI Provider Missing"))
    text = (script or "").strip()
    sentences = prompt_director.split_sentences(text) if text else []
    if not sentences:
        sentences = [text] if text else [""]
    shot_count = max(1, len(sentences))
    low, high = prompt_director.DEFAULT_CLIP_BOUNDS
    try:
        avg = sum(prompt_director.estimate_seconds(s) for s in sentences) / shot_count
    except Exception as exc:  # noqa: BLE001 — 估算失败时取中值兜底
        logger.warning(f"quote estimate fallback: {exc}")
        avg = 5
    per_shot = max(low, min(high, int(avg) or 5))
    total = shot_count * per_shot
    detail = engine.zh("Wizard Quote Detail").format(
        shots=shot_count, seconds=per_shot, total=total, provider=engine_source
    )
    return ok(
        {
            "title": engine.zh("Wizard Quote Title"),
            "detail": detail,
            "note": engine.zh("Wizard Quote Billing Note"),
            "shots": shot_count,
            "seconds_per_shot": per_shot,
            "total_seconds": total,
        }
    )
