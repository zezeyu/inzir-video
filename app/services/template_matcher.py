"""AI 模板匹配：读文案判断类型，自动配"花字字幕 + 配音腔 + 标题条"模板包。

产品语义：客户选"AI 自动匹配"后零选择出片即对味。大模型判定为主，
密钥缺失/网络失败时用关键词启发式兜底，保证任何情况下都有推荐。

本模块还承载「标题文本精炼」的共享实现：

* :func:`strip_command_phrases` —— 剥离主题里的"不要超过20秒/帮我做"这类指令尾巴/前缀，
  保证后续 LLM 提炼与启发式裁切都不再把它们当标题放上画面。
* :func:`refine_title_lines_with_llm` —— 试一次 LLM 提炼（短而克制的 prompt），
  失败返回 ``None``，让调用方回落启发式。

两侧链路（_resolve_packaging_template 和 _resolve_auto_template）共用同一份代码，
确保"AI 是否降智"不再被链路分叉吞掉。
"""
import json
import re

from app.services import llm
from app.services.output_templates import TEMPLATE_PACKAGES

# 指令短语：尾巴型（跟在主题后，约束时长/字数的指令）。
# 例如 "北美黑胡桃木的讲解不要超过20秒"、"讲解控制在30秒以内"、"文案简短一点"。
_TAIL_COMMAND_PATTERNS: tuple[str, ...] = (
    # 不要超过 / 别超过 + 数字 + 单位（可空，如"讲解不要超过20"）
    r"不要超过\s*\d+\s*(?:秒|分|分钟|字)?",
    r"别超过\s*\d+\s*(?:秒|分|分钟|字)?",
    # 控制在 / 请控制在 + 数字 + 单位(+范围词)
    # 单位是必选；范围词（以内/以下/左右/上下）必须跟在后面，否则
    # "控制在30秒以内" 会漏掉 "以内"。
    r"(?:控制在|请控制在)\s*\d+\s*(?:秒|分|分钟|字)(?:\s*(?:以内|以下|左右|上下))?",
    # 裸数字 + 单位 (+ 范围词)：应对"30秒以内"独立出现
    r"\d+\s*(?:秒|分|分钟|字)\s*(?:以内|以下|左右|上下)?",
    # "请控制在40字以内" / "做40秒以内" ——数字+单位+范围词，无"控制在"
    r"(?:控制在|请)?\s*\d+\s*(?:秒|字)(?:\s*(?:以内|以下|左右|上下))?",
    # 短一点 / 简洁
    r"简短一些|简短一点|短一点|简洁点|简短些|简短点|精简一些|紧凑一些",
)

# 指令短语：前缀型（"帮我做/请帮我"等开场）。
_HEAD_COMMAND_PATTERNS: tuple[str, ...] = (
    r"^(?:请|麻烦|帮我|给我)\s*(?:帮我|请你)?\s*(?:做|剪|生成|写|出一段|出一份|弄)?\s*(?:一个|一份|一段|一下)?",
    r"^请[请帮]?",
)

# 合并后的剥离正则（先尾巴再前缀，重复剥直到稳定）。
_STRIP_COMMAND_RE = re.compile(
    "|".join(f"(?:{p})" for p in _TAIL_COMMAND_PATTERNS),
    re.IGNORECASE,
)
_STRIP_HEAD_RE = re.compile(
    "|".join(f"(?:{p})" for p in _HEAD_COMMAND_PATTERNS)
)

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

# 标题精炼专用 prompt：更克制、显式禁止照搬原文指令。
_TITLE_REFINEMENT_PROMPT = """你是短视频文案编辑。读"主题"，写 1-2 行顶部标题条。

硬性要求：
1. 每行 ≤8 个汉字（标点不计入字）。
2. 只保留"对象/地点 + 看点/利益"——禁止输出"不要超过X秒/X秒以内/请帮我"这类给系统的约束。
3. 主题里如果是商家写给 AI 的指令（如"讲解不要超过20秒"），提炼核心对象与卖点，不照抄原话。
4. 字数太少写不出第二行就只写一行。

只返回 JSON：{"title_lines":["第一行","第二行"]}。若有第二行省略。

主题：
"""


def strip_command_phrases(text: str) -> str:
    """剥离主题文本里"指令性"短语（不要超过X秒/帮我做/请帮我...）。

    一键模式里用户经常把"讲解不要超过20秒"这类约束粘进主题框，
    抽取首句后做启发式裁切会被当标题写上画面。这里把尾巴/前缀的指令
    短语先移除，剩下来的"对象 + 看点"才是真的主题。

    测试用例：
    - "北美黑胡桃木的讲解不要超过20秒" → "北美黑胡桃木的讲解"
    - "帮我做一个讲解全屋定制的视频" → "全屋定制"
    - "请帮我写一段关于猫的视频脚本简短一点" → "猫"
    """
    cleaned = str(text or "").strip()
    if not cleaned:
        return ""
    # 反复剥直到稳定（防止 "不要超过30秒以内" 双重指令互不删除）。
    for _ in range(3):
        before = cleaned
        cleaned = _STRIP_COMMAND_RE.sub("", cleaned).strip()
        cleaned = _STRIP_HEAD_RE.sub("", cleaned).strip()
        if cleaned == before:
            break
    return cleaned.strip(" ,，；;。.!?！？:：")


def refine_title_lines_with_llm(
    subject: str,
    script: str = "",
    *,
    timeout: float | None = None,
) -> list[str] | None:
    """用 LLM 把主题精炼成 1-2 行标题（每行 ≤8 字）。

    返回：
    - ``list[str]``：LLM 提炼成功，包含 1~2 行（每行已 strip + 长度截断 ≤8）。
    - ``None``：调用失败 / 没密钥 / 解析失败 / 内容空——调用方回落启发式。

    注：异常一律吞掉。这是 best-effort 增强，不应阻塞主流程。
    """
    try:
        ctx = strip_command_phrases(subject)
        if not ctx:
            return None
        prompt = (
            _TITLE_REFINEMENT_PROMPT
            + ctx
            + (
                "\n参考文案（仅作语境补足）：\n" + script[:600]
                if str(script or "").strip()
                else ""
            )
        )
        response = llm._generate_response(prompt)
        data = _extract_json(str(response))
        raw_lines = data.get("title_lines") or data.get("titles") or []
        if isinstance(raw_lines, str):
            raw_lines = [raw_lines]
        out: list[str] = []
        for item in raw_lines:
            line = re.sub(r"\s+", "", str(item)).strip()
            if not line:
                continue
            if len(line) > 8:
                line = line[:8]
            out.append(line)
            if len(out) >= 2:
                break
        return out or None
    except Exception:
        return None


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
    """启发式标题提炼：先去指令再按 8 字裁刀切。

    与 ``_heuristic_title_lines``（包装模板链路）同源但独立，保留两套以
    兼容历史测试与 schema 形状。
    """
    cleaned = strip_command_phrases(subject) or strip_command_phrases(text)
    if not cleaned:
        return []
    first_clause = re.split(r"[\n\r。！？!?；;]", cleaned, maxsplit=1)[0]
    text_clean = re.sub(r"[，。！？、,.!?\s]+", "", first_clause)
    if not text_clean:
        return []
    if len(text_clean) <= 8:
        return [text_clean]
    # 语义切分：优先在"到"后切（东北到三亚 | 托运汽车价格），避免拦腰断词
    cut = text_clean.find("到")
    if 1 <= cut <= 6:
        cut = cut + 3
    else:
        cut = 6
    cut = max(2, min(cut, len(text_clean) - 2))
    second = text_clean[cut:][:8]
    if not second:
        return [text_clean[:cut]]
    return [text_clean[:cut], second]


def _extract_json(raw: str) -> dict:
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        raise ValueError("no json in llm response")
    return json.loads(match.group(0))


def match_template(script: str, subject: str = "") -> dict:
    """返回模板包推荐：{category, subtitle_template, voice_template, title_style, title_lines}。

    LLM 失败时（密钥缺失/网络错误/解析异常）一律回落启发式，永不空手。
    提给 LLM 的文案已经过 :func:`strip_command_phrases`，避免模型照抄
    "不要超过20秒" 这类用户指令当标题。
    """
    text = f"{subject}\n{script}".strip()
    cleaned_subject = strip_command_phrases(subject)
    category = _heuristic_category(text)
    title_lines = _heuristic_titles(text, subject)

    try:
        # 注意：发送前先 strip——避免 LLM 把"不要超过20秒"当文案照搬到 title。
        text_for_llm = (
            f"{cleaned_subject}\n{script}".strip() if cleaned_subject else text
        )[:1500]
        response = llm._generate_response(_PROMPT + text_for_llm)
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
