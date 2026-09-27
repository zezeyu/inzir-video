"""快捷发布：平台文案组装与官方发布入口。

边界（产品需求 3.3）：首发只提供“导出视频、复制平台文案、打开发布入口”。
平台发布页由用户自行确认提交；不使用 Cookie 复用、账号托管或非公开协议
做无人值守发布。
"""

from __future__ import annotations

import re
import subprocess
import sys

# 官方创作平台的投稿/发布页。只打开官方页面，由用户确认发布。
PUBLISH_PLATFORMS = {
    "douyin": {
        "label_key": "Publish Platform Douyin",
        "url": "https://creator.douyin.com/creator-micro/content/upload",
        "social": "douyin",
    },
    "channels": {
        "label_key": "Publish Platform Channels",
        "url": "https://channels.weixin.qq.com/platform/post/create",
        "social": "wechat_channels",
    },
    "xiaohongshu": {
        "label_key": "Publish Platform Xiaohongshu",
        "url": "https://creator.xiaohongshu.com/publish/publish",
        "social": "xiaohongshu",
    },
    "kuaishou": {
        "label_key": "Publish Platform Kuaishou",
        "url": "https://cp.kuaishou.com/article/publish/video",
        "social": "kuaishou",
    },
}


def copy_text_to_clipboard(text: str) -> bool:
    """把发布文案复制到系统剪贴板。

    三大桌面平台各用系统自带工具（macOS pbcopy / Windows clip /
    Linux xclip 或 wl-copy），不引入第三方依赖。任何失败都返回 False，
    调用方退回“手动复制”提示，不影响跳转发布页。
    """
    text = str(text or "")
    if not text:
        return False
    try:
        if sys.platform == "darwin":
            command = ["pbcopy"]
        elif sys.platform in ("win32", "cygwin"):
            command = ["clip"]
        else:
            command = ["wl-copy"] if _has_command("wl-copy") else ["xclip", "-selection", "clipboard"]
        subprocess.run(
            command,
            input=text.encode("utf-8"),
            check=True,
            capture_output=True,
            timeout=5,
        )
        return True
    except Exception:
        return False


def _has_command(name: str) -> bool:
    try:
        subprocess.run(
            [name, "--version"], capture_output=True, timeout=5, check=False
        )
        return True
    except Exception:
        return False


def _normalize_terms(video_terms) -> list[str]:
    if isinstance(video_terms, (list, tuple)):
        raw_terms = list(video_terms)
    else:
        raw_terms = re.split(r"[,，\n]", str(video_terms or ""))
    terms = []
    for term in raw_terms:
        text = str(term or "").strip().lstrip("#").strip()
        if text and text not in terms:
            terms.append(text)
    return terms


def build_publish_text(
    title: str,
    script: str,
    video_terms=None,
    max_hashtags: int = 8,
) -> str:
    """组装可直接粘贴的平台文案：标题、正文与话题标签。

    话题标签由生成素材时的检索词转换，去重并限制数量，避免整段文案被
    标签淹没。返回纯文本，用户可在界面中修改后再复制。
    """
    title = str(title or "").strip()
    script = str(script or "").strip()
    hashtags = " ".join(
        f"#{term}" for term in _normalize_terms(video_terms)[: max(0, max_hashtags)]
    )
    parts = [part for part in (title, script, hashtags) if part]
    return "\n\n".join(parts)


def generate_publish_text(
    title: str,
    script: str,
    *,
    platform_id: str = "douyin",
    language: str = "auto",
) -> str:
    """调用大模型生成平台化发布文案（标题 + 正文 + 话题）。

    LLM 不可用时 `llm.generate_social_metadata` 会降级为通用文案，保证
    调用方总能拿到可编辑的结果。标题与文案都为空时返回空字符串。
    """
    if not str(title or "").strip() and not str(script or "").strip():
        return ""

    from app.services import llm

    platform = PUBLISH_PLATFORMS.get(platform_id, PUBLISH_PLATFORMS["douyin"])
    metadata = llm.generate_social_metadata(
        video_subject=str(title or ""),
        video_script=str(script or ""),
        language=language,
        platform=platform["social"],
    )
    return build_publish_text(
        metadata.get("title", ""),
        metadata.get("caption", ""),
        metadata.get("hashtags", []),
    )
