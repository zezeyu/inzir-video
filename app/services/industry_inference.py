"""行业方向自动推断（产品决策 2026-09-26：取消手动选择行业模板）。

行业方向不再让用户手选：由商家档案自动生成——关键词即时匹配（离线、
零成本）优先，商家信息充分时由大模型精细判断，识别不了时回退通用创作。
行业模板 ID 是内部实现细节，只用于生成文案方向推荐值。
"""

from __future__ import annotations

import re

from loguru import logger

FALLBACK_TEMPLATE_ID = "general"
LLM_TEMPLATE_IDS = ("general", "renovation", "enterprise", "knowledge")

# 顺序即优先级：装修/知识类关键词比泛企业词更具体，先匹配。
KEYWORD_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "renovation",
        (
            "装修",
            "装饰",
            "家装",
            "旧房",
            "翻新",
            "改造",
            "家居",
            "建材",
            "renovation",
            "interior",
        ),
    ),
    (
        "knowledge",
        (
            "教育",
            "培训",
            "知识",
            "咨询",
            "科普",
            "课程",
            "老师",
            "律师",
            "会计",
            "医生",
            "education",
        ),
    ),
    (
        "enterprise",
        (
            "公司",
            "企业",
            "集团",
            "工厂",
            "制造",
            "物流",
            "托运",
            "运输",
            "供应链",
            "门店",
            "批发",
            "贸易",
            "汽车",
            "logistics",
            "vehicle",
            "transport",
            "delivery",
            "auto",
        ),
    ),
)


def infer_industry_template(profile_text: str) -> str:
    """关键词即时匹配商家信息，返回行业模板 ID（零成本、离线可用）。"""
    text = str(profile_text or "").lower()
    if not text.strip():
        return FALLBACK_TEMPLATE_ID
    for template_id, keywords in KEYWORD_RULES:
        if any(keyword in text for keyword in keywords):
            return template_id
    return FALLBACK_TEMPLATE_ID


def _build_classify_prompt(profile_text: str) -> str:
    return f"""
# Role: 行业分类助手

## Goals:
根据商家信息选择最匹配的行业方向。

## Constrains:
1. 只输出一个英文单词，不得输出任何其他内容。
2. 可选值：general（服务业/零售/其他）、renovation（装修/家居/建筑）、
   enterprise（企业宣传/制造/物流/贸易）、knowledge（教育/知识/咨询）。

## 商家信息
{profile_text}
""".strip()


def classify_industry(profile_text: str, app_config=None) -> str:
    """行业方向判断：关键词命中即返回（零成本），未命中时用大模型精细判断。

    调用方（页面层）负责缓存结果，避免频繁 rerun 反复调用大模型。
    """
    text = str(profile_text or "").strip()
    if not text:
        return FALLBACK_TEMPLATE_ID
    keyword_result = infer_industry_template(text)
    if keyword_result != FALLBACK_TEMPLATE_ID:
        return keyword_result
    try:
        from app.services import llm

        if app_config is None:
            response = llm._generate_response(_build_classify_prompt(text))
        else:
            response = llm._generate_response(
                _build_classify_prompt(text), app_config=app_config
            )
        candidate = str(response or "").strip().lower()
        # 模型常在答案外带装饰（“行业：enterprise。”/ “我认为是 renovation”等），
        # 整词精确匹配命中率低；在响应里检索已知模板 ID，命中即采信。
        matched = re.search(r"\b(general|renovation|enterprise|knowledge)\b", candidate)
        if matched:
            return matched.group(1)
        logger.warning(f"industry classify returned unexpected value: {response}")
    except Exception as exc:
        logger.warning(f"industry classify failed, falling back to keywords: {exc}")
    return keyword_result
