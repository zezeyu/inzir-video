"""S5 多平台发布器：social-auto-upload 封装。

平台：douyin（抖音）/ kuaishou（快手）/ xiaohongshu（小红书）/
      bilibili（B站）/ tencent（视频号）

用法：
    from app.services.publish.sau_publisher import publish_video
    publish_video(
        platform="douyin",
        video_path="/path/to/video.mp4",
        title="标题",
        description="简介",
        tags=["tag1", "tag2"],
        account="default",  # social-auto-upload 的账号名
    )
"""

import os
import sys
import subprocess
from pathlib import Path

# vendor/social-auto-upload 注入 sys.path
_SAU_DIR = Path(__file__).resolve().parent.parent.parent.parent / "vendor" / "social-auto-upload"
if _SAU_DIR.is_dir() and str(_SAU_DIR) not in sys.path:
    sys.path.insert(0, str(_SAU_DIR))

# 平台映射：inzir-video 平台名 -> sau CLI 平台名
PLATFORM_MAP = {
    "douyin": "douyin",        # 抖音
    "kuaishou": "kuaishou",    # 快手
    "xiaohongshu": "xiaohongshu",  # 小红书
    "bilibili": "bilibili",    # B站
    "shipinhao": "tencent",    # 视频号
    "tencent": "tencent",
}

SUPPORTED_PLATFORMS = list(PLATFORM_MAP.keys())


def publish_video(
    platform: str,
    video_path: str,
    title: str,
    description: str = "",
    tags: list = None,
    account: str = "default",
    timeout: int = 600,
    bgm: str = "",
) -> dict:
    """发布视频到指定平台。

    Returns:
        {"ok": bool, "platform": str, "message": str}
    """
    platform = platform.strip().lower()
    sau_platform = PLATFORM_MAP.get(platform)
    if not sau_platform:
        return {
            "ok": False,
            "platform": platform,
            "message": f"不支持的平台: {platform}，支持: {SUPPORTED_PLATFORMS}",
        }

    if not os.path.isfile(video_path):
        return {"ok": False, "platform": platform, "message": f"视频不存在: {video_path}"}

    tags = tags or []
    tags_str = ",".join(tags)

    # 调用 sau CLI
    cmd = [
        sys.executable, "-m", "sau_cli",
        sau_platform, "upload-video",
        "--account", account,
        "--file", video_path,
        "--title", title,
    ]
    if description:
        cmd += ["--desc", description]
    if tags_str:
        cmd += ["--tags", tags_str]
    if bgm:
        cmd += ["--bgm", bgm]

    try:
        result = subprocess.run(
            cmd,
            cwd=str(_SAU_DIR),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        ok = result.returncode == 0
        msg = result.stdout[-500:] if ok else result.stderr[-500:]
        return {"ok": ok, "platform": platform, "message": msg}
    except subprocess.TimeoutExpired:
        return {"ok": False, "platform": platform, "message": f"发布超时（{timeout}s）"}
    except Exception as e:
        return {"ok": False, "platform": platform, "message": f"发布异常: {e}"}


def check_login(platform: str, account: str = "default") -> dict:
    """检查平台登录状态。"""
    platform = platform.strip().lower()
    sau_platform = PLATFORM_MAP.get(platform)
    if not sau_platform:
        return {"ok": False, "message": f"不支持的平台: {platform}，支持: {SUPPORTED_PLATFORMS}"}

    cmd = [sys.executable, "-m", "sau_cli", sau_platform, "check", "--account", account]
    try:
        result = subprocess.run(
            cmd, cwd=str(_SAU_DIR), capture_output=True, text=True, timeout=60
        )
        if result.returncode == 0:
            return {"ok": True, "message": result.stdout[-300:] or "登录有效"}
        # 失败要带原因，不许吞
        err = result.stderr[-300:] or result.stdout[-300:] or f"退出码 {result.returncode}"
        return {"ok": False, "message": f"{platform} 登录检查失败：{err}"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "message": f"{platform} 登录检查超时（60秒），可能是网络问题"}
    except FileNotFoundError:
        return {"ok": False, "message": f"找不到 sau_cli，请先安装 social-auto-upload（pip install -e vendor/social-auto-upload）"}
    except Exception as e:
        return {"ok": False, "message": f"{platform} 登录检查异常：{type(e).__name__}：{e}"}
