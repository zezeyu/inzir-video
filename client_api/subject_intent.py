"""用户主题框语义理解（包装层）：不污染引擎一行。

职责
----
Wiz 的主题框对用户是「我想说啥就说啥」的全开放输入；对系统是引擎的
`VideoParams.video_subject`。中间这道翻译（提炼标题 / 时长约束 / 语言风格 /
关键词）放在这里做。

为什么不在引擎里做
------------------
AGENTS.md 把 `app/services/`、`app/models/` 列为禁区（一行不改）。这条翻译
又**不得不有**——用户写「讲解控制在30秒以内（北美黑胡桃木）」时，引擎只看
到一段原文，主路径不做提炼会把「控制在30秒以内」当标题污染品。这就是为什么
它的归属是「包装层翻译」而不是「引擎新功能」。

主路径 vs 兜底
--------------
主路径：调 LLM（`fast_model_override` 快档）理解主题原文 → 输出
`{title_lines, target_duration_seconds, language_register, key_phrases}`。
失败兜底：从主题原文 **正则提取** 时长约束 + 标题取首句前 8 字，**保留约束不
消失**——区别是主路径还会定语言风格和关键词。LLM 解析失败时 `ai_ok=False`，
前端拿到这个标志后明确告诉用户「AI 没看清，请重写」，而不是悄无声息地把约束
吞掉。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from loguru import logger

from app.services import llm as llm_service

# 主路径 prompt：让 LLM 一次返回标题+时长约束+语言风格+关键词（中文 JSON）。
# 关键约束写进 prompt：标题每行不超过 8 字、target_duration_seconds 必须是正整数或 null、
# 严禁把"控制在 X 秒以内"这类指令原文当标题（这是上一版踩过的坑）。
_PROMPT = """你是短视频文案助手。用户给你一个主题框原文（可能夹命令、括号、时长约束），请你把它翻译成结构化数据。

返回 JSON（只返回 JSON，不要其他文字）：
{
  "title_lines": ["第一行不超过 8 字", "第二行不超过 8 字"],
  "target_duration_seconds": 30,
  "language_register": "知识口播" | "热情带货" | "实在报价" | "故事口播" | "专业干货" | "其他",
  "key_phrases": ["关键词1", "关键词2"]
}

约束：
- 用户原文里**所有时长/字数指令**（"控制在 X 秒以内"/"不要超过 X 字"）必须体现到 `target_duration_seconds`（秒），没约束就 null
- `title_lines` 长度 1-2 行，每行 <= 8 个汉字，**严禁把"控制在30秒以内"等指令原文当标题**
- `language_register` 是字符串，从上面六个候选选一个
- `key_phrases` 是从主题里提炼的 2-4 个关键词，供包装层匹配模板用

用户主题原文：
"""

# ============ 兜底 regex（包装层自己写，不依赖引擎 strip helper） ============

# 时长约束：「控制在 30 秒以内」「不要超过 20 秒」「在 40 字以内」之类
_RE_SECONDS = re.compile(r"(?:控制在|不要超过|不超过|不超过|在)?\s*(\d{1,3})\s*(秒|分|分钟|字)(?:以内|以下|左右|上下)?")
_RE_MINUTES = re.compile(r"(\d{1,2})\s*(?:分|分钟)")

# 指令短语（防止兜底时把"控制在30秒以内"原样塞进标题）
_TAIL_COMMAND_PATTERNS: tuple[str, ...] = (
    r"不要超过\s*\d+\s*(?:秒|分|分钟|字|秒内|分钟内|字内|秒左右|秒上下|字左右|秒以下|字以下)?",
    r"(?:控制在|请控制在)\s*\d+\s*(?:秒|分|分钟|字|以内|以下|左右)?",
    r"\d+\s*(?:秒|分|分钟|字)\s*(?:以内|以下|左右|上下)?",
    r"简短一些|简短一点|短一点|简洁点|简短些|简短点|精简一些|紧凑一些",
)
_HEAD_COMMAND_PATTERNS: tuple[str, ...] = (
    r"^(?:请|麻烦|帮我|给我)\s*(?:帮我|请你)?\s*(?:做|剪|生成|写|出一段|出一份|弄)?\s*(?:一个|一份|一段|一下)?",
)
_STRIP_TAIL = re.compile("|".join(_TAIL_COMMAND_PATTERNS))
_STRIP_HEAD = re.compile("|".join(_HEAD_COMMAND_PATTERNS))

# 关键词：连续 ≥2 个汉字（去掉常见停用词）
_STOP = {"的", "了", "在", "和", "是", "我", "你", "他", "她", "它", "啊", "吗", "吧", "呢", "把", "给", "让", "对", "到", "与", "或", "也", "都", "就", "都", "而", "但", "再", "怎么", "什么", "帮我", "请"}
_CN_TOKEN = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]{2,}")


@dataclass
class SubjectIntent:
    """包装层翻译产物：标题栏 + 时长约束 + 语言风格 + 关键词 + 是否 AI 主路径成功。"""

    title_lines: list[str] = field(default_factory=list)
    target_duration_seconds: int = 0
    language_register: str = ""
    key_phrases: list[str] = field(default_factory=list)
    raw_constraints: list[str] = field(default_factory=list)
    ai_ok: bool = False
    hint: str = ""  # 给前端展示的提示（AI 失败时为"AI 没看清，请重写主题框"）


def _clean_title_one_line(line: str) -> str:
    line = re.sub(r"[，。！？、,.!?\s]+", "", str(line or ""))
    return line[:8]


def _strip_command_phrases(text: str) -> str:
    """包装层自己的指令剥离：不丢约束（约束本身已记到 raw_constraints），
    只把标题候选原文变干净。"""
    s = str(text or "")
    for _ in range(3):
        before = s
        s = _STRIP_TAIL.sub("", s)
        s = _STRIP_HEAD.sub("", s)
        s = s.strip(" ,，；;。.!?！？:：")
        if s == before:
            break
    # 二次清尾：把脱落后留作"游离尾巴"的单/双字指令词剥掉
    for _ in range(2):
        before = s
        s = re.sub(r"(以内|以下|左右|上下|秒钟|分钟|字以内|字以下|字左右)$", "", s)
        s = re.sub(r"^(然后|继续|接着)", "", s)
        s = s.strip(" ,，；;。.!?！？:：")
        if s == before:
            break
    return s.strip()


def _naive_title_lines(subject: str) -> list[str]:
    """兜底用：从原文里切首句做标题，单条不超过 8 字。LLM 失败时用，安全网。"""
    clean = _strip_command_phrases(subject)
    if not clean:
        return []
    first = re.split(r"[\n\r。！？!?；;]", clean)[0]
    line = _clean_title_one_line(first)
    return [line] if line else []


def _extract_seconds(subject: str) -> int:
    """从原文正则抽时长约束；找不到返回 0（=无约束）。"""
    text = str(subject or "")
    m = _RE_SECONDS.search(text)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        return n * 60 if unit in ("分", "分钟") else n
    m = _RE_MINUTES.search(text)
    if m:
        return int(m.group(1)) * 60
    return 0


def _extract_keywords(subject: str) -> list[str]:
    """从原文抽关键词（去掉停用词 + 去重保序 + 上限 4）。"""
    seen: set[str] = set()
    out: list[str] = []
    for tok in _CN_TOKEN.findall(str(subject or "")):
        if tok in _STOP or tok in seen:
            continue
        seen.add(tok)
        out.append(tok)
        if len(out) >= 4:
            break
    return out


def _safe_int(value) -> int:
    try:
        n = int(value)
        return max(0, min(600, n))
    except (TypeError, ValueError):
        return 0


def _json_extract(raw: str) -> dict:
    """粗解析：从 LLM 回复里抠 JSON 块；失败抛空 dict。"""
    match = re.search(r"\{.*\}", str(raw or ""), re.S)
    if not match:
        return {}
    try:
        data = json.loads(match.group(0))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _llm_understand(subject: str, script: str) -> SubjectIntent | None:
    """调 LLM 翻译主题；失败返回 None 让调用者走兜底。"""
    try:
        prompt = _PROMPT + f"{subject.strip()[:500]}\n用户上下文（可选）：{str(script or '')[:300]}\n"
        raw = llm_service._generate_response(  # noqa: SLF001 — 包装层官方接口
            prompt, model_override=llm_service.fast_model_override()
        )
    except Exception as exc:  # noqa: BLE001 — 网络/配额/解析失败一律走兜底
        logger.warning("subject_intent LLM 失败，触发兜底: {}", exc)
        return None
    data = _json_extract(raw)
    if not data:
        return None
    title_lines_raw = data.get("title_lines") or []
    title_lines = []
    for line in title_lines_raw[:2]:
        clean = _clean_title_one_line(line)
        if clean:
            title_lines.append(clean)
    return SubjectIntent(
        title_lines=title_lines,
        target_duration_seconds=_safe_int(data.get("target_duration_seconds")),
        language_register=str(data.get("language_register") or "").strip(),
        key_phrases=[str(x).strip() for x in (data.get("key_phrases") or [])][:4],
        raw_constraints=[_strip_command_phrases(subject)] if _strip_command_phrases(subject) else [],
        ai_ok=True,
    )


def understand_subject(subject: str, script: str = "") -> SubjectIntent:
    """包装层翻译入口：先走 LLM 主路径，失败用 regex 兜底。两条路径都**保留约束**。"""
    text = str(subject or "").strip()
    if not text:
        return SubjectIntent(hint="主题框不能为空")
    intent = _llm_understand(text, script)
    if intent and intent.ai_ok and (intent.title_lines or intent.target_duration_seconds or intent.key_phrases):
        return intent
    # 兜底
    fallback = SubjectIntent(
        title_lines=_naive_title_lines(text),
        target_duration_seconds=_extract_seconds(text),
        language_register="知识口播",
        key_phrases=_extract_keywords(text),
        raw_constraints=[_strip_command_phrases(text)] if _strip_command_phrases(text) else [],
        ai_ok=False,
        hint="AI 没看清你的主题，下次试着简单点讲",
    )
    return fallback
