"""枚举字典：/api/v1/enums 的唯一数据来源（DEV 第 3 章）。

只读消费主仓 ``app.services`` 的权威定义 + ``webui/i18n/zh.json`` 中文名，
后台不自造 id。主仓模板能力升级时同步更新本模块的渲染辅助字段即可。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.models.schema import VideoTransitionMode
from app.services.output_templates import SUBTITLE_TEMPLATES, VOICE_TEMPLATES
from app.services.packaging_templates import PACKAGING_TEMPLATES, PackagingTemplate
from app.services.text_templates import TEXT_TEMPLATES

from admin_api import fonts

REPO_ROOT = Path(__file__).resolve().parent.parent
_ZH_JSON = REPO_ROOT / "webui" / "i18n" / "zh.json"


@lru_cache(maxsize=1)
def _zh() -> dict[str, str]:
    try:
        data = json.loads(_ZH_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    table = data.get("Translation", data)
    return table if isinstance(table, dict) else {}


def zh_name(key: str, fallback: str = "") -> str:
    value = _zh().get(key)
    return str(value) if value else (fallback or key)


# 配乐类型：与桌面端 get_bgm_file 支持的取值一致（''=不加配乐）
BGM_TYPES = [
    {"id": "random", "name": "随机适配", "desc": "从内置曲库自动选一首"},
    {"id": "", "name": "不加配乐", "desc": ""},
]

RHYTHM_ZH = {"fast": "快节奏", "medium": "中节奏", "slow": "慢节奏"}


def rhythm_of(clip_duration: int) -> str:
    """节奏档位（PackagingTemplate.rhythm_key 同源逻辑，应用层计算）。"""
    if clip_duration <= 3:
        return "fast"
    if clip_duration >= 6:
        return "slow"
    return "medium"


def subtitle_templates_payload() -> list[dict]:
    """字幕样式：卡片渲染所需全量字段 + 网页字体族。"""
    items = []
    for tid, tpl in SUBTITLE_TEMPLATES.items():
        params = dict(tpl.params)
        font_file = str(params.get("font_name") or "")
        items.append(
            {
                "id": tid,
                "name": zh_name(tpl.name_key, tid),
                "font_family": fonts.web_font_family(font_file),
                "params": params,
            }
        )
    return items


def voice_templates_payload() -> list[dict]:
    return [
        {
            "id": tid,
            "name": zh_name(tpl.name_key, tid),
            "voice_name": tpl.voice_name,
            "voice_rate": tpl.voice_rate,
            "voice_volume": tpl.voice_volume,
            "tts_server": tpl.tts_server,
        }
        for tid, tpl in VOICE_TEMPLATES.items()
    ]


def transitions_payload() -> list[dict]:
    # id 只用桌面端 VideoTransitionMode 的值（'' 是模板存储层的硬切约定，
    # 序列化时归一到 'None' 展示，不作为新 id 下发）
    items = []
    icon_map = {
        "Shuffle": "shuffle",
        "FadeIn": "fade-in",
        "FadeOut": "fade-out",
        "SlideIn": "slide-in",
        "SlideOut": "slide-out",
        "ZoomIn": "zoom-in",
        "ZoomOut": "zoom-out",
    }
    for mode in VideoTransitionMode:
        if not mode.value:
            continue
        items.append(
            {
                "id": mode.value,
                "name": zh_name(mode.value, str(mode.value)),
                "icon": icon_map.get(str(mode.value), "cut"),
            }
        )
    return items


def title_styles_payload() -> list[dict]:
    items = []
    for tid, tpl in TEXT_TEMPLATES.items():
        items.append(
            {
                "id": tid,
                "name": zh_name(tpl.name_key, tid),
                "font_family": fonts.web_font_family(tpl.font),
                "banner": tpl.banner,
                "bg_start": tpl.bg_start,
                "bg_end": tpl.bg_end,
                "text_color": tpl.text_color,
                "stroke_color": tpl.stroke_color,
                "stroke_width": tpl.stroke_width,
                "accent": tpl.accent,
                "decorations": list(tpl.decorations),
                "animation": tpl.animation,
                "relative_size": tpl.relative_size,
                "y_ratio": tpl.y_ratio,
                "display_seconds": tpl.display_seconds,
            }
        )
    return items


def packaging_seed_rows() -> list[dict]:
    """七套+官方模板初始数据（上线导入脚本用，含 zh 名称）。"""
    rows = []
    for code, tpl in PACKAGING_TEMPLATES.items():
        rows.append(packaging_to_row(code, tpl))
    return rows


def packaging_to_row(code: str, tpl: PackagingTemplate) -> dict:
    return {
        "code": code,
        "name": zh_name(tpl.name_key, code),
        "description": zh_name(tpl.desc_key, ""),
        "icon": tpl.icon,
        "accent": tpl.accent,
        "subtitle_template": tpl.subtitle_template,
        "voice_template": tpl.voice_template,
        "transition": tpl.transition or "",
        "clip_duration": tpl.clip_duration,
        "clip_speed": tpl.clip_speed,
        "bgm_type": tpl.bgm_type,
        "bgm_volume": tpl.bgm_volume,
        "title_style": tpl.title_style or "",
    }


@lru_cache(maxsize=1)
def all_enums() -> dict:
    return {
        "subtitle_templates": subtitle_templates_payload(),
        "voice_templates": voice_templates_payload(),
        "transitions": transitions_payload(),
        "title_styles": title_styles_payload(),
        "bgm_types": BGM_TYPES,
        "rhythms": [{"id": k, "name": v} for k, v in RHYTHM_ZH.items()],
        "fonts": fonts.web_fonts_payload(),
    }
