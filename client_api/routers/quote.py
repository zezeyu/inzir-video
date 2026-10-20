"""AI 画面报价：各服务商独立计价，未知价格不下单。"""

from __future__ import annotations

import math
import threading
import time
from decimal import Decimal, ROUND_CEILING
from uuid import uuid4

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.config import config
from app.services import creative_modes, prompt_director

from .. import engine
from ..errors import BAD_PARAM, BLOCKED, ok
from ..schemas import TaskSubmitRequest

router = APIRouter(prefix="/quote", tags=["quote"])
_RATES = {"768P": Decimal("10.2"), "2K": Decimal("17.0")}
_quotes: dict[str, tuple[float, tuple]] = {}
_lock = threading.Lock()


class AiQuoteRequest(BaseModel):
    subject: str = ""
    script: str = ""
    source: str = "ai"
    style_pack_id: str = ""
    creative_mode_id: str = creative_modes.DEFAULT_MODE_ID
    video_count: int = 1
    resolution: str = "768P"


def _signature(subject: str, script: str, source: str, style: str, count: int, resolution: str,
               creative_mode_id: str = creative_modes.DEFAULT_MODE_ID) -> tuple:
    return (subject.strip(), script.strip(), source.strip(), style.strip(), count, resolution,
            creative_mode_id)


def _quote(body: AiQuoteRequest, issue: bool) -> dict:
    source = engine.resolve_video_source(body.source)
    if source not in engine.AI_VIDEO_SOURCES:
        raise BLOCKED("请先选好 AI 画面服务")
    key = engine._AI_VIDEO_CONFIG_KEYS.get(source)
    if not key or not str(config.app.get(key, "") or "").strip():
        raise BLOCKED("画面服务还没配置，请先完成配置")
    if body.video_count != 1:
        raise BAD_PARAM("AI 画面暂时只支持生成一个版本，以免重复扣费")
    if body.creative_mode_id not in creative_modes.MODES:
        raise BAD_PARAM("请选择有效的创作类型")
    sentences = prompt_director.split_sentences(body.script)
    if not sentences or len(sentences) > 6:
        raise BAD_PARAM("请把文案整理成 1 到 6 句，再查看费用")
    estimated_seconds = sum(
        max(4, min(15, math.ceil(prompt_director.estimate_seconds(s))))
        for s in sentences
    )
    max_seconds = len(sentences) * 15
    data = {
        "provider": source,
        "shots": len(sentences),
        "estimated_seconds": estimated_seconds,
        "max_seconds": max_seconds,
        "charge_available": False,
        "quote_id": "",
        "note": "该服务的可靠计价尚未接入，暂不能发起付费生成。",
    }
    if source != "metaso_minimax":
        return data
    resolution = body.resolution.strip().upper()
    rate = _RATES.get(resolution)
    if rate is None:
        raise BAD_PARAM("MiniMax 清晰度配置不受支持")
    data.update({
        "charge_available": True,
        "resolution": resolution,
        "currency": "秘塔积分",
        "estimated_credits": int((rate * estimated_seconds).to_integral_value(rounding=ROUND_CEILING)),
        "max_credits": int((rate * max_seconds).to_integral_value(rounding=ROUND_CEILING)),
        "unit_credits": str(rate),
        "price_source": "https://metaso.cn/minimax-h3",
        "note": "按秘塔公开单价预估；实际秒数可能变化，最终以服务商账单为准。",
    })
    if issue:
        quote_id = str(uuid4())
        signature = _signature(
            body.subject, body.script, source, body.style_pack_id, body.video_count,
            resolution, body.creative_mode_id,
        )
        with _lock:
            now = time.monotonic()
            for old_id, (expiry, _) in list(_quotes.items()):
                if expiry <= now:
                    _quotes.pop(old_id, None)
            _quotes[quote_id] = (now + 600, signature)
        data["quote_id"] = quote_id
    return data


@router.post("/ai", summary="AI 画面付费前报价")
def quote_ai(body: AiQuoteRequest) -> dict:
    return ok(_quote(body, issue=True))


def consume_paid_quote(body: TaskSubmitRequest) -> None:
    """一次性核对确认、报价快照和当前配置。"""
    source = engine.resolve_video_source(body.video_source)
    if source not in engine.AI_VIDEO_SOURCES:
        return
    if body.confirm_paid_generation is not True or not body.paid_quote_id:
        raise BLOCKED("请先查看费用并确认，才会开始生成画面")
    signature = _signature(
        body.subject, body.script, source, body.style_pack_id or "", body.video_count,
        body.ai_resolution.strip().upper() if source == "metaso_minimax" else "",
        body.creative_mode_id,
    )
    with _lock:
        stored = _quotes.pop(body.paid_quote_id, None)
    if not stored or stored[0] <= time.monotonic() or stored[1] != signature:
        raise BLOCKED("报价已过期或内容已变，请重新查看费用")
    current = _quote(AiQuoteRequest(
        subject=body.subject, script=body.script, source=source,
        style_pack_id=body.style_pack_id or "", video_count=body.video_count,
        resolution=body.ai_resolution, creative_mode_id=body.creative_mode_id,
    ), issue=False)
    if not current["charge_available"]:
        raise BLOCKED("该服务尚无可核对报价，不能开始付费生成")


@router.get("/estimate", summary="旧版 AI 画面用量预估")
def estimate(script: str = Query(""), source: str = Query("ai")) -> dict:
    engine_source = engine.resolve_video_source(source)
    if engine_source not in engine.AI_VIDEO_SOURCES:
        raise BLOCKED(engine.zh("Wizard AI Provider Missing"))
    key = engine._AI_VIDEO_CONFIG_KEYS.get(engine_source)
    if not key or not str(config.app.get(key, "") or "").strip():
        raise BLOCKED(engine.zh("Wizard AI Provider Missing"))
    sentences = prompt_director.split_sentences(script)
    shots = max(1, len(sentences))
    per_shot = max(3, min(15, int(sum(
        prompt_director.estimate_seconds(s) for s in sentences
    ) / shots) or 5))
    return ok({
        "title": engine.zh("Wizard Quote Title"),
        "detail": engine.zh("Wizard Quote Detail").format(
            shots=shots, seconds=per_shot, total=shots * per_shot,
            provider=engine_source,
        ),
        "note": engine.zh("Wizard Quote Billing Note"),
        "shots": shots,
        "seconds_per_shot": per_shot,
        "total_seconds": shots * per_shot,
    })
