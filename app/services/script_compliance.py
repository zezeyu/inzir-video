"""文案合规服务：违禁词预检 + 自动改写。

三层处置（详见 docs/P3质量闭环方案.md §1）：
- ``hard``（平台必删）：LLM 可用时整句重写；离线兜底删除含词分句。
- ``soft``（广告法极限词）：词组级安全替换，替进去保证通顺。
- ``hint``（轻度风险）：只提示，不改写。

设计约束：
- 纯离线、零新依赖；LLM 改写是增强项，不可用时功能完整。
- 改写后的文本必须再过一遍自证检查（替换不该引入新的命中）。
- 一键模式「无确认」体验：默认自动改写 + 事后告知，不弹窗拦截。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from loguru import logger

from app.services import llm
from app.services.compliance_words import HARD_WORDS, HINT_WORDS, SOFT_WORDS

LEVEL_HARD = "hard"
LEVEL_SOFT = "soft"
LEVEL_HINT = "hint"

# 分句切分：hard 词按分句删除时用。保留分隔符便于重组。
_CLAUSE_SPLIT = re.compile(r"([，。！？；\n])")
_BLOCKED_CTA = re.compile(r"私信|加微信|加[Vv]|点赞|收藏|关注我|点关注|限时抢|限量抢")


def has_blocked_call_to_action(text: str) -> bool:
    """最终出片检查：拦截不能进入成片的互动引导。"""
    return bool(_BLOCKED_CTA.search(str(text or "")))


@dataclass
class Violation:
    """一处命中：词、位置、级别与安全替换建议（hint/hard 可能为空）。"""

    word: str
    start: int
    end: int
    level: str
    suggestion: str = ""


def check(text: str) -> list[Violation]:
    """检出全部命中，按出现位置排序。同位置长词优先（「最好吃」优先于「最好的」）。"""
    text = str(text or "")
    found: list[Violation] = []
    for level, words in (
        (LEVEL_SOFT, SOFT_WORDS),
        (LEVEL_HARD, {w: "" for w in HARD_WORDS}),
        (LEVEL_HINT, {w: "" for w in HINT_WORDS}),
    ):
        for word in words:
            start = 0
            while True:
                idx = text.find(word, start)
                if idx < 0:
                    break
                found.append(
                    Violation(
                        word=word,
                        start=idx,
                        end=idx + len(word),
                        level=level,
                        suggestion=SOFT_WORDS.get(word, ""),
                    )
                )
                start = idx + len(word)
    # 同位置去重：保留更长的词（更具体的匹配），其余丢弃。
    found.sort(key=lambda v: (v.start, -len(v.word)))
    deduped: list[Violation] = []
    for item in found:
        if deduped and item.start < deduped[-1].end:
            # 与上一条区间重叠且更短（或同词重复区间）——已被更长的命中覆盖。
            if item.end <= deduped[-1].end:
                continue
        deduped.append(item)
    return deduped


def _remove_hard_clauses(text: str, violations: list[Violation]) -> tuple[str, int]:
    """离线兜底：删除含 hard 词的分句（按标点切分，删句后文案依然成文）。"""
    hard_spans = [(v.start, v.end) for v in violations if v.level == LEVEL_HARD]
    if not hard_spans:
        return text, 0

    def _clause_has_hard(clause: str) -> bool:
        return any(text[s:e] and text[s:e] in clause for s, e in hard_spans)

    pieces = _CLAUSE_SPLIT.split(text)
    kept: list[str] = []
    removed = 0
    i = 0
    while i < len(pieces):
        clause = pieces[i]
        punct = pieces[i + 1] if i + 1 < len(pieces) else ""
        if clause and _clause_has_hard(clause):
            removed += 1
            # 连带删掉紧随的标点，避免留下「，，」。
            i += 2
            continue
        kept.append(clause)
        if punct:
            kept.append(punct)
        i += 2
    new_text = "".join(kept)
    # 清理删句留下的孤立标点与多余空白。
    new_text = re.sub(r"^[，。！？；\s]+", "", new_text)
    new_text = re.sub(r"[，。！？；]{2,}", "。", new_text)
    new_text = new_text.strip().rstrip("，,；; ")
    return new_text, removed


def _replace_soft_words(text: str, violations: list[Violation]) -> tuple[str, int]:
    """词组级安全替换：从后往前替换避免位置偏移。"""
    changes = 0
    new_text = text
    for v in sorted(
        (v for v in violations if v.level == LEVEL_SOFT and v.suggestion),
        key=lambda v: v.start,
        reverse=True,
    ):
        new_text = new_text[: v.start] + v.suggestion + new_text[v.end :]
        changes += 1
    return new_text, changes


def _rewrite_with_llm(text: str, violations: list[Violation]) -> str | None:
    """LLM 整句重写（增强项）：保留口播节奏，去掉违规表述。

    返回 None 表示 LLM 不可用或结果不可信（空 / 没变干净 / 过长截断）。
    """
    words = "、".join(sorted({v.word for v in violations}))
    prompt = (
        "你是短视频口播文案编辑。下面这条口播文案里有平台不允许或广告法"
        "风险的说法（这些词："
        + words
        + "），请改写成合规版本。要求：\n"
        "1. 保留原文的卖点和口语化节奏，只改不合规的说法；\n"
        "2. 不要出现上面列出的任何词；\n"
        "3. 直接输出改写后的完整文案，不要任何解释。\n\n"
        "原文：\n"
        + text
    )
    try:
        rewritten = llm._generate_response(prompt)
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"compliance llm rewrite failed: {exc}")
        return None
    rewritten = str(rewritten or "").strip()
    if not rewritten or len(rewritten) > len(text) * 2 + 50:
        return None
    # 自证：改写结果必须不再命中 hard/soft。
    remaining = [v for v in check(rewritten) if v.level in (LEVEL_HARD, LEVEL_SOFT)]
    if remaining:
        logger.debug(f"compliance llm rewrite still dirty: {[v.word for v in remaining]}")
        return None
    return rewritten


def auto_rewrite(
    text: str, use_llm: bool = True
) -> tuple[str, list[dict]]:
    """自动改写入口：返回 (新文案, 变更记录)。

    变更记录形如 ``[{"word": "最好吃", "level": "soft", "suggestion": "好吃"}]``，
    供界面展示「已自动调整 N 处说法」与逐条还原。
    """
    text = str(text or "")
    violations = check(text)
    if not violations:
        return text, []

    changes: list[dict] = []
    new_text = text

    hard = [v for v in violations if v.level == LEVEL_HARD]
    if hard:
        llm_text = _rewrite_with_llm(new_text, violations) if use_llm else None
        if llm_text is not None:
            # LLM 版本可能顺带把 soft 也改了，直接采信（已自证干净）。
            for v in violations:
                changes.append(
                    {"word": v.word, "level": v.level, "suggestion": v.suggestion}
                )
            return llm_text, changes
        # 离线兜底：删含 hard 词的分句。
        new_text, removed = _remove_hard_clauses(new_text, violations)
        for v in hard[: max(removed, 1)]:
            changes.append(
                {"word": v.word, "level": v.level, "suggestion": "已删除该句"}
            )

    remaining = check(new_text)
    new_text, soft_changes = _replace_soft_words(new_text, remaining)
    for v in [x for x in remaining if x.level == LEVEL_SOFT][:soft_changes]:
        changes.append({"word": v.word, "level": v.level, "suggestion": v.suggestion})

    if not changes:
        # 只有 hint：不改写。
        return text, []
    return new_text, changes
