"""选项注册表：包装 / 字幕配音 / 标题样式 / 风格包（id 一律从引擎注册表来，禁硬编码）。"""

from __future__ import annotations

from fastapi import APIRouter

from app.services import (
    creative_modes,
    output_templates,
    packaging_templates,
    style_packs,
    text_templates,
)

from .. import engine
from ..errors import ok

router = APIRouter(prefix="/options", tags=["options"])


@router.get("/creative-modes", summary="AI 画面创作类型")
def list_creative_modes() -> dict:
    return ok([
        {"id": mode.id, "name": mode.name, "desc": mode.description}
        for mode in creative_modes.MODES.values()
    ])


# 包装模板封面兜底映射：引擎模板大多没配 cover_file，在这里补上
# （文件在仓库 resource/template_covers/，经 /media/template_covers 直读）。
_PACKAGING_COVER_OVERLAY = {
    "auto": "auto.jpg",
    "marketing": "marketing.jpg",
    "tech": "tech.jpg",
    "vlog": "vlog.jpg",
    "variety": "variety.jpg",
    "knowledge": "knowledge.jpg",
    "quote": "quote.jpg",
    "story": "story.jpg",
    "clean_news": "clean_news.jpg",
}


def _packaging_view(t) -> dict:
    cover = (t.cover_file or "").strip() or _PACKAGING_COVER_OVERLAY.get(t.id, "")
    return {
        "id": t.id,
        "name": engine.zh(t.name_key),
        "desc": engine.zh(t.desc_key),
        "cover_url": f"/media/template_covers/{cover}" if cover else None,
        "rhythm": t.rhythm_key,
    }


@router.get("/packaging", summary="包装模板（含智能推荐）")
def list_packaging() -> dict:
    items = [
        {
            "id": packaging_templates.PACKAGING_ID_AUTO,
            "name": engine.zh("Packaging Auto"),
            "desc": engine.zh("Packaging Auto Desc"),
            "cover_url": f"/media/template_covers/{_PACKAGING_COVER_OVERLAY['auto']}",
            "rhythm": "auto",
        }
    ]
    items += [_packaging_view(t) for t in packaging_templates.PACKAGING_TEMPLATES.values()]
    return ok(items)


@router.get("/subtitle", summary="字幕样式")
def list_subtitle() -> dict:
    items = [
        {"id": t.id, "name": engine.zh(t.name_key)}
        for t in output_templates.SUBTITLE_TEMPLATES.values()
    ]
    return ok(items)


@router.get("/voice-templates", summary="配音模板")
def list_voice_templates() -> dict:
    items = [
        {"id": t.id, "name": engine.zh(t.name_key)}
        for t in output_templates.VOICE_TEMPLATES.values()
    ]
    return ok(items)


@router.get("/text", summary="标题样式")
def list_text() -> dict:
    items = [
        {"id": t.id, "name": engine.zh(t.name_key)}
        for t in text_templates.TEXT_TEMPLATES.values()
    ]
    return ok(items)


@router.get("/style-packs", summary="风格包（全 AI 广告档）")
def list_style_packs() -> dict:
    items = [
        {"id": p.id, "name": engine.zh(p.name_key), "desc": engine.zh(p.desc_key)}
        for p in style_packs.STYLE_PACKS.values()
    ]
    return ok(items)


@router.get("/video-sources", summary="画面来源三档")
def list_video_sources() -> dict:
    return ok(
        [
            {
                "id": "local",
                "name": "用我的素材",
                "desc": "从素材库里挑，也可以现在往里加新画面",
                "engine_source": "local",
                "ready": True,
            },
            {
                "id": "stock",
                "name": "AI 自动配画面",
                "desc": "不用准备任何画面，AI 按文案自动挑选",
                "engine_source": engine.resolve_stock_source(),
                "ready": bool(engine.resolve_stock_source()),
            },
            {
                "id": "ai",
                "name": "AI 生成画面",
                "desc": "每一句都按文案全新生成镜头",
                "engine_source": engine.resolve_ai_video_source(),
                "ready": bool(engine.resolve_ai_video_source()),
            },
        ]
    )


@router.get("/tone-presets", summary="口气预设")
def list_tone_presets() -> dict:
    return ok(
        [
            {"id": "boss", "name": engine.zh("Wizard Tone Boss")},
            {"id": "advisor", "name": engine.zh("Wizard Tone Advisor")},
            {"id": "teacher", "name": engine.zh("Wizard Tone Teacher")},
            {"id": "neighbor", "name": engine.zh("Wizard Tone Neighbor")},
            {"id": "custom", "name": engine.zh("Wizard Tone Custom")},
        ]
    )
