"""任务失败原因与安全重试策略的稳定业务规则。

界面不直接展示异常堆栈：这里把 ``failed_stage`` 映射为“发生了什么、用户
现在怎么做”的文案 key，供 WebUI 与后续桌面客户端共用同一套语义。文案
本身由调用方通过 i18n 翻译。

一键重试只允许不会产生额外费用的来源（免费素材库、本地素材）。付费 AI
视频源经过报价确认流程，直接重试可能绕过确认产生费用，必须回到创建页
走完整提交流程。
"""

from __future__ import annotations

from dataclasses import dataclass

# 与 WebUI 的 VIDEO_SOURCE_GROUPS 保持一致：这几类来源不产生单次生成费用。
STOCK_VIDEO_SOURCES = frozenset({"pexels", "pixabay", "coverr"})
LOCAL_VIDEO_SOURCES = frozenset({"local"})
DIRECT_RETRY_SOURCES = STOCK_VIDEO_SOURCES | LOCAL_VIDEO_SOURCES

# failed_stage → i18n key。缺省使用 Unknown，保证任意新阶段都有可执行提示。
_FAILURE_GUIDANCE_KEYS = {
    "script": "Failure Guidance Script",
    "terms": "Failure Guidance Terms",
    "audio": "Failure Guidance Audio",
    "materials": "Failure Guidance Materials",
    "video": "Failure Guidance Video",
    "pipeline": "Failure Guidance Pipeline",
    "webui_worker": "Failure Guidance Worker",
    "scheduling": "Failure Guidance Scheduling",
}
_FALLBACK_GUIDANCE_KEY = "Failure Guidance Unknown"


@dataclass(frozen=True)
class RetryAssessment:
    """一键重试的评估结果。``block_key`` 为 None 表示允许直接重试。"""

    can_retry: bool
    block_key: str | None = None


def failure_guidance_key(failed_stage: str | None) -> str:
    """返回失败阶段对应的提示文案 key。"""
    stage = str(failed_stage or "").strip().lower()
    return _FAILURE_GUIDANCE_KEYS.get(stage, _FALLBACK_GUIDANCE_KEY)


def assess_direct_retry(
    video_source: str | None,
    *,
    has_custom_audio: bool = False,
    custom_audio_available: bool = False,
) -> RetryAssessment:
    """判断任务能否一键重试而不产生费用或静默改变结果。

    - 付费 AI 视频源（报价制）必须回到创建页重新确认报价；
    - 自定义配音文件缺失时重试会静默换成 TTS，必须阻止并让用户重新上传。
    """
    source = str(video_source or "").strip().lower() or "pexels"
    if source not in DIRECT_RETRY_SOURCES:
        return RetryAssessment(
            can_retry=False, block_key="Retry Blocked Paid Source"
        )
    if has_custom_audio and not custom_audio_available:
        return RetryAssessment(
            can_retry=False, block_key="Retry Blocked Custom Audio"
        )
    return RetryAssessment(can_retry=True)
