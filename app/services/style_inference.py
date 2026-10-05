"""创作风格自动推断（一键全自动方案 P2：智能决策默认值）。

与行业推断（industry_inference）同一套模式：关键词即时匹配（离线、
零成本）优先，主题信息不足以判断时由大模型精判，识别不了时回退
「简洁专业」。风格 ID 与 WebUI 的 creation_style / CREATION_STYLE_PRESETS
共用一套值，调用方（页面层）负责缓存结果，避免频繁 rerun 反复调用
大模型。
"""

from __future__ import annotations

import re

from loguru import logger

FALLBACK_STYLE_ID = "professional"
STYLE_IDS = ("professional", "energetic", "warm", "cinematic")

# 顺序即优先级：促销/氛围/质感词比泛词更具体，先匹配。
STYLE_KEYWORD_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "energetic",
        (
            "促销",
            "活动",
            "开业",
            "周年庆",
            "周年",
            "秒杀",
            "抢购",
            "节日",
            "狂欢",
            "动感",
            "活力",
            "sale",
            "promo",
            "promotion",
        ),
    ),
    (
        "warm",
        (
            "故事",
            "暖心",
            "温情",
            "客户见证",
            "老客户",
            "口碑",
            "陪伴",
            "感谢",
            "感恩",
            "母亲",
            "父亲",
            "story",
        ),
    ),
    (
        "cinematic",
        (
            "大片",
            "质感",
            "震撼",
            "品牌形象",
            "高端",
            "旗舰",
            "电影感",
            "形象片",
            "宣传片",
            "cinematic",
            "brand film",
        ),
    ),
)


def infer_style_from_keywords(text: str) -> str:
    """关键词即时匹配主题文本，返回风格 ID（零成本、离线可用）。"""
    value = str(text or "").lower()
    if not value.strip():
        return FALLBACK_STYLE_ID
    for style_id, keywords in STYLE_KEYWORD_RULES:
        if any(keyword in value for keyword in keywords):
            return style_id
    return FALLBACK_STYLE_ID


def _build_style_prompt(text: str) -> str:
    return f"""
# Role: 短视频风格助手

## Goals:
根据视频主题选择最匹配的创作风格。

## Constrains:
1. 只输出一个英文单词，不得输出任何其他内容。
2. 可选值：professional（简洁专业，默认）、energetic（轻快活力，
   促销/活动/开业类）、warm（温暖叙事，故事/客户见证类）、
   cinematic（电影质感，品牌形象/高端大片类）。

## 视频主题
{text}
""".strip()


def classify_creation_style(text: str, app_config=None) -> str:
    """创作风格判断：关键词命中即返回（零成本），未命中时用大模型精判。

    调用方（页面层）负责缓存结果，避免频繁 rerun 反复调用大模型。
    """
    subject = str(text or "").strip()
    if not subject:
        return FALLBACK_STYLE_ID
    keyword_result = infer_style_from_keywords(subject)
    if keyword_result != FALLBACK_STYLE_ID:
        return keyword_result
    try:
        from app.services import llm

        if app_config is None:
            response = llm._generate_response(_build_style_prompt(subject))
        else:
            response = llm._generate_response(
                _build_style_prompt(subject), app_config=app_config
            )
        candidate = str(response or "").strip().lower()
        # 模型常在答案外带装饰（“风格：energetic。”/ “我认为是 warm”等），
        # 与行业推断同款策略：在响应里检索已知风格 ID，命中即采信。
        matched = re.search(r"\b(professional|energetic|warm|cinematic)\b", candidate)
        if matched:
            return matched.group(1)
        logger.warning(f"style classify returned unexpected value: {response}")
    except Exception as exc:
        logger.warning(f"style classify failed, falling back to default: {exc}")
    return keyword_result
