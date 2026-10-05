"""自动标题与话题标签（一键全自动方案 P2：补齐与对标产品的差距）。

成片完成后，由任务管线把脚本交给本服务，生成「标题 + 平台文案 +
话题标签」，写入任务产物与作品参数快照，供「发出去」页直接使用。
一键与精细两个模式同时受益。所有失败都静默降级：这项能力是锦上添花，
绝不允许影响已经完成的视频任务。
"""

from __future__ import annotations

import concurrent.futures

from loguru import logger

# 发布元数据只是增强能力：哪怕 LLM 配置了但网络不通，也最多等这么久，
# 绝不让作品入库为一个锦上添花的功能挂起（openai 客户端默认超时很长，
# 必须在调用方兜底）。
_METADATA_TIMEOUT_SECONDS = 20


def _llm_ready() -> bool:
    """LLM 是否已配置：未配置时直接跳过，不做五轮注定失败的请求。

    离线 / 无 Key 环境下任务照常完成，只是「发出去」页回落到通用文案
    组装（quick_publish.build_platform_publish_text），体验不受损。
    """
    try:
        from app.config import config
        from app.models.llm_provider import (
            DEFAULT_LLM_PROVIDER_ID,
            get_llm_provider,
        )

        provider_id = str(
            config.app.get("llm_provider", DEFAULT_LLM_PROVIDER_ID)
            or DEFAULT_LLM_PROVIDER_ID
        ).lower()
        if provider_id == "ollama":
            # 本地服务，无需 Key；连不上时由超时兜底。
            return True
        provider = get_llm_provider(provider_id)
        if provider is None:
            return False
        return bool(
            str(config.app.get(provider.config_key("api_key"), "") or "").strip()
        )
    except Exception:
        return False


def generate_social_metadata_for_work(params, script: str, terms=None) -> dict | None:
    """为一个已完成的作品生成发布元数据（best-effort）。

    输入 ``VideoParams``（或带 ``video_subject`` / ``video_language``
    属性的对象）与成片脚本，返回 ``{"title", "caption", "hashtags"}``；
    主题与脚本都为空、LLM 未配置、超时或生成过程出现任何异常时返回
    ``None``，由调用方保持现状（「发出去」页会继续走原有的通用文案
    兜底）。
    """
    subject = str(getattr(params, "video_subject", "") or "").strip()
    video_script = str(script or "").strip()
    if not subject and not video_script:
        return None
    if not _llm_ready():
        logger.info("skip social metadata generation: llm not configured")
        return None
    language = str(getattr(params, "video_language", "") or "").strip() or "auto"
    try:
        from app.services import llm

        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        try:
            future = executor.submit(
                llm.generate_social_metadata,
                video_subject=subject,
                video_script=video_script,
                language=language,
            )
            metadata = future.result(timeout=_METADATA_TIMEOUT_SECONDS)
        finally:
            # 不等待可能挂起的 worker 线程：超时后立即放行任务收尾。
            executor.shutdown(wait=False, cancel_futures=True)
    except concurrent.futures.TimeoutError:
        logger.warning(
            "social metadata generation timed out after "
            f"{_METADATA_TIMEOUT_SECONDS}s, skipping"
        )
        return None
    except Exception as exc:
        logger.warning(
            f"failed to generate social metadata for work: "
            f"error={type(exc).__name__}, detail={exc}"
        )
        return None
    if not isinstance(metadata, dict):
        return None
    normalized = {
        "title": str(metadata.get("title") or "").strip(),
        "caption": str(metadata.get("caption") or "").strip(),
        "hashtags": [
            str(tag or "").strip().lstrip("#").strip()
            for tag in (metadata.get("hashtags") or [])
            if str(tag or "").strip().lstrip("#").strip()
        ],
    }
    if not normalized["title"] and not normalized["caption"]:
        return None
    logger.info(
        "social metadata generated for work: "
        f"hashtags={len(normalized['hashtags'])}"
    )
    return normalized
