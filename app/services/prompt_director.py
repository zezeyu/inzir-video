"""提示词导演（Prompt Director）：按台词逐句写镜头提示词。

全 AI 广告的画面质量层（PRD 4.2.2）：一句台词 = 一个镜头，提示词 =
主体 / 句意 + 运镜节奏 + 风格锚点（style_packs）。关键约定：

- **配音先行定句长**：句长优先由配音结果回填（``sentence_seconds``），
  没有就按字数估算（约 4.5 字/秒）；镜头时长按供应商上下限截断，
  不多生成一秒（按秒计费，错位 = 废片 + 双倍成本）；
- ``llm_fn`` 可注入真·AI 导演逐句扩写；缺省走规则式组合——离线可用、
  单测确定性、无 LLM 也能出片；
- 本模块只算提示词，不做网络与计费；解析点在任务层（同
  ``_resolve_auto_template`` 先例），WebUI / API / 脚本同等受益。
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.services.style_packs import anchor_for
from app.services.creative_modes import get_mode

# 与 Main.py 的 VIDEO_SOURCE_GROUPS["ai_video"] + ["ai_image"] 对应：
# 这些源把 video_terms 直接当生成提示词用，风格包只对它们生效（库存素材
# 搜索塞风格词反而搜不准）。
GENERATIVE_VIDEO_SOURCES = frozenset(
    {
        "metaso_minimax",
        "ofox",
        "loomloom",
        "volcengine_seedance",
        "wavespeed",
        "muapi",
        "openai_image",
    }
)

CHARS_PER_SECOND = 4.5
DEFAULT_CLIP_BOUNDS = (3, 15)
_SENTENCE_SPLIT = re.compile(r"[^。！？!?；;\n]+")

# 运镜节奏轮换：逐句交替，片子有呼吸感又不花哨（确定性，便于测试）。
_MOTION_CYCLE = (
    "slow push-in camera movement",
    "static wide establishing shot",
    "handheld tracking shot",
    "gentle orbiting camera movement",
)

# 方案（导演 JSON）的运镜菜单 → 提示词短语；方案没给或给坏值就回轮换。
_CAMERA_PHRASES = {
    "static": "static wide establishing shot",
    "push_in": "slow push-in camera movement",
    "pull_out": "slow pull-out camera movement",
    "pan": "smooth panning camera movement",
}


@dataclass(frozen=True)
class SceneShot:
    """一个镜头：台词句 + 生成提示词 + 时长（秒）。"""

    index: int
    sentence: str
    prompt: str
    seconds: int


def split_sentences(script: str) -> list[str]:
    """台词切句：按中英文句读切分，去空白与句尾标点，空脚本返回空列表。"""
    sentences = []
    for piece in _SENTENCE_SPLIT.findall(str(script or "")):
        cleaned = piece.strip().rstrip(".。!！?？;；,，、 \t")
        if cleaned:
            sentences.append(cleaned)
    return sentences


def estimate_seconds(sentence: str) -> float:
    """按字数估算句长（约 4.5 字/秒），给一个不离谱的镜头时长。"""
    text = str(sentence or "").strip()
    return max(1.0, len(text) / CHARS_PER_SECOND)


def _clip_seconds(seconds: float, bounds: tuple[int, int]) -> int:
    low, high = int(bounds[0]), int(bounds[1])
    if high < low:
        low, high = high, low
    return int(max(low, min(high, round(seconds))))


def build_scene_shots(
    script: str,
    subject: str = "",
    *,
    style_pack_id: str = "",
    creative_mode_id: str = "",
    sentence_seconds: Sequence[float] | None = None,
    clip_bounds: tuple[int, int] = DEFAULT_CLIP_BOUNDS,
    llm_fn: Callable[[str, str, str], str | None] | None = None,
    visual_guides: Sequence[tuple[str, str] | None] | None = None,
) -> list[SceneShot]:
    """逐句出镜头：提示词（句意 + 运镜 + 风格锚点）与镜头时长。

    ``sentence_seconds`` 给定时按位对应每句（配音先行的真时长）；长度不足
    的部分回落到字数估算。``llm_fn(subject, sentence, anchor)`` 返回更丰富的
    画面描述时优先用它。``visual_guides`` 按位给（画面意象, 运镜）（导演方案
    的逐句指导）：hint 参与画面描述、camera 替换运镜轮换；None 走原轮换。
    """
    sentences = split_sentences(script)
    if not sentences:
        return []
    anchor = anchor_for(style_pack_id)
    mode_prompt = get_mode(creative_mode_id).shot_prompt if creative_mode_id else ""
    subject_text = str(subject or "").strip()
    shots: list[SceneShot] = []
    for index, sentence in enumerate(sentences):
        if sentence_seconds is not None and index < len(sentence_seconds):
            try:
                seconds = float(sentence_seconds[index])
            except (TypeError, ValueError):
                seconds = estimate_seconds(sentence)
        else:
            seconds = estimate_seconds(sentence)
        guide = (
            visual_guides[index]
            if visual_guides is not None and index < len(visual_guides)
            else None
        )
        guide_hint = str((guide or ("", ""))[0] or "").strip()
        guide_camera = str((guide or ("", ""))[1] or "").strip()
        motion = _CAMERA_PHRASES.get(guide_camera) or _MOTION_CYCLE[
            index % len(_MOTION_CYCLE)
        ]
        directed = llm_fn(subject_text, sentence, anchor) if llm_fn else None
        if directed and str(directed).strip():
            prompt = str(directed).strip()
        else:
            subject_clause = f"{subject_text}: " if subject_text else ""
            hint_clause = f"{guide_hint}, " if guide_hint else ""
            mode_clause = f", {mode_prompt}" if mode_prompt else ""
            prompt = f"{subject_clause}{hint_clause}{sentence}, {motion}, {anchor}{mode_clause}"
        shots.append(
            SceneShot(
                index=index + 1,
                sentence=sentence,
                prompt=prompt,
                seconds=_clip_seconds(seconds, clip_bounds),
            )
        )
    return shots


def prompts_for_terms(shots: Sequence[SceneShot]) -> list[str]:
    """镜头提示词列表——直接替换任务层的 video_terms（生成源的提示词缝）。"""
    return [shot.prompt for shot in shots if shot.prompt.strip()]
