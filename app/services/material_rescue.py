"""素材不足换词重搜：检索数量不足时的第二轮救援搜索。

背景（docs/P3质量闭环方案.md §2）：``task.get_video_materials`` 在素材检索
返回空时直接失败；数量不足时循环复用素材导致同一画面反复出现。本模块提供
「评估是否不足 → 换一批关键词 → 再搜一轮 → 合并去重」的纯函数，由 task.py
在素材下载后调用（最多救援一轮，不无限重试）。

设计约束：
- 纯离线策略优先（关键词简化 + 通用素材词兜底）；LLM 重产关键词是增强项。
- ``build_retry_terms`` 输出英文搜索词（与 ``llm.generate_terms`` +
  ``translate_terms`` 的既有链路一致，素材站以英文检索为主）。
"""

from __future__ import annotations

import math
import re

from loguru import logger

from app.services import llm

# 素材不足的判定下限：哪怕只差一点也至少要求 2 条，避免极短视频误判。
_MIN_INSUFFICIENT_COUNT = 2

# 通用素材搜索词：与主题词组合后显著扩大召回（素材站高频标签）。
_GENERIC_SUFFIXES = ("footage", "b-roll", "cinematic")

# 修饰词黑名单：离线简化关键词时剥掉这些高频中文修饰，保留核心名词。
_DECORATION_PATTERN = re.compile(
    r"(超级|非常|特别|超|很|太|最|真的|特别地|极其|相当)"
)


def is_material_insufficient(
    downloaded: list[str] | None,
    audio_duration: float,
    clip_duration: int | float,
) -> bool:
    """评估素材数量是否不足：少于「需要条数的一半」（下限 2 条）即不足。

    ``needed = ceil(audio_duration / max(clip_duration, 1))``。
    """
    count = len(downloaded or [])
    if count == 0:
        return True
    if audio_duration <= 0:
        return False
    needed = math.ceil(audio_duration / max(clip_duration, 1))
    if needed <= _MIN_INSUFFICIENT_COUNT:
        return False
    return count < max(_MIN_INSUFFICIENT_COUNT, needed // 2)


def _simplify_term(term: str) -> str | None:
    """离线简化单个搜索词：剥修饰、合并空白，空词返回 None。"""
    simplified = _DECORATION_PATTERN.sub("", str(term or ""))
    simplified = re.sub(r"\s+", " ", simplified).strip()
    return simplified or None


def _offline_retry_terms(original_terms: list[str], subject: str = "") -> list[str]:
    """离线换词：简化原词 + 主题词配通用素材词兜底。"""
    retry: list[str] = []
    for term in original_terms or []:
        simplified = _simplify_term(term)
        if simplified and simplified.lower() != str(term or "").strip().lower():
            retry.append(simplified)
    # 主题词（若有）+ 通用素材词：即使原词全部简化失败也有新词可搜。
    base = _simplify_term(subject) or "stock video"
    for suffix in _GENERIC_SUFFIXES:
        candidate = f"{base} {suffix}".strip()
        if candidate.lower() not in {t.lower() for t in (original_terms or [])}:
            retry.append(candidate)
    return retry


def build_retry_terms(
    original_terms: list[str],
    subject: str = "",
    script: str = "",
    use_llm: bool = True,
) -> list[str]:
    """构造第二轮搜索词：LLM 按文案重产优先，离线简化兜底。

    返回去重后的新词列表（与原词不重复）；为空表示没有可用的重试词。
    """
    original_set = {str(t or "").strip().lower() for t in (original_terms or [])}

    def _dedup(terms: list[str]) -> list[str]:
        seen: set[str] = set()
        unique: list[str] = []
        for term in terms:
            key = str(term or "").strip().lower()
            if key and key not in seen and key not in original_set:
                seen.add(key)
                unique.append(str(term).strip())
        return unique

    if use_llm:
        try:
            regenerated = llm.generate_terms(
                video_subject=subject or " ".join(original_terms or []),
                video_script=script or subject,
                amount=max(5, len(original_terms or []) or 5),
            )
            terms = _dedup(list(regenerated or []))
            if terms:
                return terms
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"material rescue llm terms failed: {exc}")

    return _dedup(_offline_retry_terms(original_terms, subject))


def merge_material_lists(
    primary: list[str] | None, retry: list[str] | None
) -> list[str]:
    """两轮素材合并去重（按文件名），第一轮优先。"""
    merged: list[str] = []
    seen: set[str] = set()
    for path in list(primary or []) + list(retry or []):
        key = str(path or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        merged.append(key)
    return merged
