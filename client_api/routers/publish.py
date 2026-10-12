"""S6 发布账号管理：多平台账号连接/状态/发布。

产品面：设置页「发布账号」卡片 + 结果页「发出去」。
引擎：app/services/publish/sau_publisher.py（social-auto-upload）。
"""

import os
import json
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/publish", tags=["publish"])

# 登录态存储：应用数据目录
def _account_dir() -> Path:
    # 优先用环境变量，否则 ~/.config/inzir-video
    base = os.environ.get("INZIR_DATA_DIR") or os.path.expanduser("~/.config/inzir-video")
    d = Path(base) / "publish_accounts"
    d.mkdir(parents=True, exist_ok=True)
    return d

def _account_file(platform: str) -> Path:
    return _account_dir() / f"{platform}.json"

SUPPORTED = {
    "douyin": "抖音",
    "kuaishou": "快手",
    "xiaohongshu": "小红书",
    "bilibili": "哔哩哔哩",
    "tencent": "视频号",
}

class PublishRequest(BaseModel):
    platform: str
    video_path: str
    title: str
    description: str = ""
    tags: list[str] = []
    account: str = "default"
    schedule_time: Optional[str] = None  # 定时发布：ISO时间，空=立即

@router.get("/accounts")
def list_accounts():
    """列出各平台连接状态。"""
    result = []
    for pid, name in SUPPORTED.items():
        f = _account_file(pid)
        connected = f.exists()
        info = {}
        if connected:
            try:
                info = json.loads(f.read_text())
            except Exception:
                pass
        result.append({
            "platform": pid,
            "name": name,
            "connected": connected,
            "connected_at": info.get("connected_at"),
            "nickname": info.get("nickname", ""),
        })
    return {"code": 0, "message": "ok", "data": result}

@router.post("/accounts/{platform}/connect")
def mark_connected(platform: str, nickname: str = ""):
    """标记平台已连接（Electron 扫码成功后调用）。"""
    if platform not in SUPPORTED:
        raise HTTPException(400, f"不支持的平台：{platform}")
    from datetime import datetime
    _account_file(platform).write_text(json.dumps({
        "connected_at": datetime.now().isoformat(),
        "nickname": nickname,
        "platform": platform,
    }, ensure_ascii=False))
    return {"code": 0, "message": f"{SUPPORTED[platform]}已连接", "data": {"platform": platform}}

@router.delete("/accounts/{platform}")
def disconnect(platform: str):
    """断开平台连接。"""
    f = _account_file(platform)
    if f.exists():
        f.unlink()
    return {"code": 0, "message": f"{SUPPORTED.get(platform, platform)}已断开", "data": {}}

@router.post("/publish")
def publish(req: PublishRequest):
    """发布视频到指定平台（仅已连接平台可调）。"""
    if req.platform not in SUPPORTED:
        raise HTTPException(400, f"不支持的平台：{req.platform}")
    if not _account_file(req.platform).exists():
        raise HTTPException(400, f"{SUPPORTED[req.platform]}未连接，请先在设置页连接账号")

    from app.services.publish.sau_publisher import publish_video
    result = publish_video(
        platform=req.platform,
        video_path=req.video_path,
        title=req.title,
        description=req.description,
        tags=req.tags,
        account=req.account,
    )
    if not result["ok"]:
        raise HTTPException(500, f"发布失败：{result['message']}")
    return {"code": 0, "message": "发布成功", "data": result}
