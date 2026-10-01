"""AI 模板匹配：读文案判断类型，自动配"花字字幕 + 配音腔 + 标题条"模板包。

产品语义：客户选"AI 自动匹配"后零选择出片即对味。大模型判定为主，
密钥缺失/网络失败时用关键词启发式兜底，保证任何情况下都有推荐。
"""
import json
import re

from app.services import llm
from app.services.output_templates import TEMPLATE_PACKAGES

_PROMPT = """你是短视频模板师。读下面的文案，判断类型并设计顶部标题条。
类型只能四选一：
- quote：价格报价/运费价目/费用清单
- seeding：种草带货/好物推荐
- knowledge：干货教程/方法技巧/科普
- story：故事口播/经历分享
再写 1-2 行顶部标题条：每行不超过 8 个字，第一行=对象/地点，第二行=看点/利益。
只返回 JSON，不要其他文字：{"category":"...","title_line_1":"...","title_line_2":"..."}

文案：
"""

_CATEGORY_KEYWORDS = {
    "quote": ("报价", "价格", "多少钱", "运费", "费用", "价目", "元", "块"),
    "seeding": ("推荐", "种草", "好物", "必买", "入手", "安利", "神器", "闭眼入"),
    "knowledge": ("教程", "方法", "技巧", "如何", "怎么", "注意", "学会", "干货", "科普"),
}


def _heuristic_category(text: str) -> str:
    scores = {
        name: sum(1 for kw in kws if kw in text)
        for name, kws in _CATEGORY_KEYWORDS.items()
    }
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "story"


def _heuristic_titles(text: str, subject: str) -> list[str]:
    subject = subject.strip() or text.strip().split("\n")[0][:12]
    subject = re.sub(r"[，。！？、,.!?\\s]", "", subject)
    if len(subject) <= 8:
        return [subject, ""] if subject else []
    # 语义切分：优先在"到"后切（东北到三亚 | 托运汽车价格），避免拦腰断词
    cut = subject.find("\u5230")
    if 1 <= cut <= 6:
        cut = cut + 3
    else:
        cut = 6
    cut = max(2, min(cut, len(subject) - 2))
    return [subject[:cut], subject[cut:]]


def _extract_json(raw: str) -> dict:
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        raise ValueError("no json in llm response")
    return json.loads(match.group(0))


def match_template(script: str, subject: str = "") -> dict:
    """返回模板包推荐：{category, subtitle_template, voice_template, title_style, title_lines}。"""
    text = f"{subject}\n{script}".strip()
    category = _heuristic_category(text)
    title_lines = _heuristic_titles(text, subject)

    try:
        response = llm._generate_response(_PROMPT + text[:1500])
        data = _extract_json(str(response))
        if str(data.get("category", "")) in TEMPLATE_PACKAGES:
            category = str(data["category"])
        llm_titles = [
            str(data.get("title_line_1", "")).strip(),
            str(data.get("title_line_2", "")).strip(),
        ]
        llm_titles = [t for t in llm_titles if t]
        if llm_titles:
            title_lines = llm_titles[:2]
    except Exception:
        pass  # 启发式结果已经可用

    package = TEMPLATE_PACKAGES[category]
    return {
        "category": category,
        "subtitle_template": package["subtitle"],
        "voice_template": package["voice"],
        "title_style": package["title_style"],
        "title_lines": title_lines[:2],
    }


def apply_package(params, recommendation: dict) -> None:
    """把模板包真正落到参数上（字幕样式字段 + 配音 + 标题条）。"""
    from app.services.output_templates import get_subtitle_template, get_voice_template

    subtitle_tpl = get_subtitle_template(recommendation.get("subtitle_template"))
    for key, value in subtitle_tpl.params.items():
        setattr(params, key, value)
    params.subtitle_template = subtitle_tpl.id

    voice_tpl = get_voice_template(recommendation.get("voice_template"))
    params.voice_name = voice_tpl.voice_name
    params.voice_rate = voice_tpl.voice_rate
    params.voice_volume = voice_tpl.voice_volume
    params.voice_template = voice_tpl.id

    # 用户在第三步显式选过封面标题样式（含“不加标题”）时，智能匹配不得覆盖。
    if recommendation.get("title_style") and not getattr(
        params, "cover_title_locked", False
    ):
        from app.services.text_templates import CATEGORY_TEXT_TEMPLATE

        params.title_style = CATEGORY_TEXT_TEMPLATE.get(
            recommendation.get("category", ""), "hot_red"
        )
        params.title_lines = list(recommendation.get("title_lines") or [])

    # 报价类：把文案里的数字（价格）圈进关键词，字幕自动金色高亮
    if recommendation.get("category") == "quote":
        numbers = re.findall(r"\d{3,5}", str(getattr(params, "video_script", "") or ""))
        terms = params.video_terms or []
        if isinstance(terms, str):
            terms = [t for t in re.split(r"[,，\s]+", terms) if t]
        merged = list(dict.fromkeys(list(terms) + numbers))
        if merged:
            params.video_terms = merged
