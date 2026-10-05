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
# label_key 是「动作按钮」文案（去 XX 发布），name_key 是平台名（选平台、
# 提示该平台限制时用），两者分开避免出现"去抖音发布限制：…"这种别扭话术。
PUBLISH_PLATFORMS = {
    "douyin": {
        "label_key": "Publish Platform Douyin",
        "name_key": "Publish Platform Name Douyin",
        "url": "https://creator.douyin.com/creator-micro/content/upload",
        "social": "douyin",
    },
    "channels": {
        "label_key": "Publish Platform Channels",
        "name_key": "Publish Platform Name Channels",
        "url": "https://channels.weixin.qq.com/platform/post/create",
        "social": "wechat_channels",
    },
    "xiaohongshu": {
        "label_key": "Publish Platform Xiaohongshu",
        "name_key": "Publish Platform Name Xiaohongshu",
        "url": "https://creator.xiaohongshu.com/publish/publish",
        "social": "xiaohongshu",
    },
    "kuaishou": {
        "label_key": "Publish Platform Kuaishou",
        "name_key": "Publish Platform Name Kuaishou",
        "url": "https://cp.kuaishou.com/article/publish/video",
        "social": "kuaishou",
    },
}


# 主题里提到发布平台/横竖屏时的关键词（P2 智能决策：画幅按平台建议）。
# 平台关键词只认这四家官方创作平台；它们的主流量形态都是竖屏。
PLATFORM_KEYWORDS = {
    "douyin": ("抖音", "douyin", "tiktok"),
    "channels": ("视频号", "微信视频号", "wechat channels"),
    "xiaohongshu": ("小红书", "红书", "xiaohongshu", "rednote"),
    "kuaishou": ("快手", "kuaishou"),
}
# 横屏形态的强信号：平台名或方向词。命中即建议 16:9，否则保持竖屏默认。
LANDSCAPE_HINTS = (
    "横屏",
    "横版",
    "b站",
    "哔哩哔哩",
    "bilibili",
    "西瓜视频",
    "youtube",
    "油管",
    "16:9",
    "宽屏",
)


def detect_platform_hint(text: str) -> str:
    """从一句话主题里识别发布平台，返回平台 ID（未识别返回空串）。"""
    value = str(text or "").lower()
    if not value.strip():
        return ""
    for platform_id, keywords in PLATFORM_KEYWORDS.items():
        if any(keyword in value for keyword in keywords):
            return platform_id
    return ""


def detect_aspect_hint(text: str) -> str:
    """从一句话主题里识别画幅建议，返回 "landscape" / "portrait" / ""。

    空串表示没有明确信号，调用方保持各自默认值（快速通道默认竖屏）。
    """
    value = str(text or "").lower()
    if not value.strip():
        return ""
    if any(keyword in value for keyword in LANDSCAPE_HINTS):
        return "landscape"
    if detect_platform_hint(value):
        return "portrait"
    return ""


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


def _clip(text: str, limit: int) -> str:
    """按平台上限裁剪文本；limit 为 0 表示该平台不限制。"""
    value = str(text or "").strip()
    if limit and len(value) > limit:
        return value[:limit].rstrip()
    return value


def platform_spec(platform_id: str) -> dict:
    """返回该平台的文案限额（标题/正文/话题数）。

    限额只在 `app.services.llm.SOCIAL_PLATFORMS` 维护一份，这里做 id 映射，
    避免界面再抄一套数字、长期和各平台规则跑偏。
    """
    from app.services import llm

    platform = PUBLISH_PLATFORMS.get(platform_id, PUBLISH_PLATFORMS["douyin"])
    spec = llm.SOCIAL_PLATFORMS.get(platform["social"], {})
    return {
        "title_max": int(spec.get("title_max", 0) or 0),
        "caption_max": int(spec.get("caption_max", 0) or 0),
        "hashtag_count": int(spec.get("hashtag_count", 0) or 0),
    }


def build_platform_publish_text(
    title: str,
    script: str,
    video_terms=None,
    platform_id: str = "douyin",
) -> str:
    """按平台限额组装默认文案（AI 未生成时的兜底，不调用大模型）。"""
    spec = platform_spec(platform_id)
    return build_publish_text(
        _clip(title, spec["title_max"]),
        _clip(script, spec["caption_max"]),
        video_terms,
        max_hashtags=spec["hashtag_count"] or 8,
    )


def build_platform_publish_text_from_metadata(
    metadata: dict,
    platform_id: str = "douyin",
) -> str:
    """用任务产物里的发布元数据（title_tags 生成）组装该平台文案。

    与 ``build_platform_publish_text`` 的差别：标题/正文/话题全部来自
    生成结果，只在平台上限内裁剪，不再回落到检索词拼标签。
    """
    if not isinstance(metadata, dict):
        return ""
    spec = platform_spec(platform_id)
    return build_publish_text(
        _clip(str(metadata.get("title") or ""), spec["title_max"]),
        _clip(str(metadata.get("caption") or ""), spec["caption_max"]),
        metadata.get("hashtags") or [],
        max_hashtags=spec["hashtag_count"] or 8,
    )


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
    # 模型可能不守规矩：再按平台上限裁一次，保证复制出去就能直接发。
    spec = platform_spec(platform_id)
    return build_publish_text(
        _clip(metadata.get("title", ""), spec["title_max"]),
        _clip(metadata.get("caption", ""), spec["caption_max"]),
        metadata.get("hashtags", []),
        max_hashtags=spec["hashtag_count"] or 8,
    )
