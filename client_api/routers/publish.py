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
    """发布视频到指定平台（仅已连接平台可调）。

    S6b：先验登录态（过期→人话引导重扫码），再走 sau 发布，
    尽力从输出提取作品链接。
    """
    if req.platform not in SUPPORTED:
        raise HTTPException(400, f"不支持的平台：{req.platform}")
    if not _account_file(req.platform).exists():
        raise HTTPException(400, f"{SUPPORTED[req.platform]}未连接，请先在设置页连接账号")

    from app.services.publish.sau_publisher import publish_video, check_login

    # 先验登录：失败直接人话返回，不浪费时间起浏览器
    login = check_login(req.platform, req.account)
    if not login.get("ok"):
        raise HTTPException(400, f"{SUPPORTED[req.platform]}登录已过期，请去设置页重新扫码连接（{login.get('message', '')}）")

    result = publish_video(
        platform=req.platform,
        video_path=req.video_path,
        title=req.title,
        description=req.description,
        tags=req.tags,
        account=req.account,
    )
    if not result["ok"]:
        msg = result.get("message", "")
        # 登录过期类错误→引导重扫码
        lowered = msg.lower()
        if any(k in lowered for k in ["cookie", "login", "登录", "过期", "expired", "invalid"]):
            raise HTTPException(400, f"{SUPPORTED[req.platform]}登录已过期，发布失败。请去设置页重新扫码连接后再试。")
        raise HTTPException(500, f"发布失败：{msg}")

    # 尽力从输出提取作品链接（sau 不保证返回）
    work_url = _extract_work_url(result.get("message", ""), req.platform)
    return {"code": 0, "message": "发布成功", "data": {**result, "work_url": work_url}}


def _extract_work_url(output: str, platform: str) -> str:
    """从 sau 输出里抠作品链接，抠不到返回空。"""
    import re
    if not output:
        return ""
    # 通用 URL 提取
    urls = re.findall(r"https?://[^\s\"']+", output)
    # 按平台过滤创作者/作品域
    domains = {
        "douyin": ["douyin.com"],
        "kuaishou": ["kuaishou.com"],
        "xiaohongshu": ["xiaohongshu.com"],
        "bilibili": ["bilibili.com"],
        "tencent": ["channels.weixin.qq.com"],
    }
    want = domains.get(platform, [])
    for u in urls:
        if any(d in u for d in want):
            return u
    return urls[0] if urls else ""
