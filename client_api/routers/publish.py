"""S6 发布账号管理：多平台账号连接/状态/发布。

产品面：设置页「发布账号」卡片 + 结果页「发出去」。
引擎：app/services/publish/sau_publisher.py（social-auto-upload）。
S6c：定时发布（进程内调度）。
"""

import os
import json
import uuid
import threading
import time
from pathlib import Path
from typing import Optional
from datetime import datetime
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

def _scheduled_file() -> Path:
    return _account_dir() / "scheduled.json"

def _load_scheduled() -> list:
    f = _scheduled_file()
    if not f.exists():
        return []
    try:
        return json.loads(f.read_text())
    except Exception:
        return []

def _save_scheduled(items: list):
    _scheduled_file().write_text(json.dumps(items, ensure_ascii=False, indent=2))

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
    bgm_mode: str = "none"  # none | smart | manual（抖音 BGM）
    bgm_name: str = ""  # manual 时用户输入的音乐名
    bgm_volume: float = 0.45  # BGM 音量 0~1

def _resolve_bgm(req: PublishRequest) -> str:
    """解析 BGM 参数：none=不带，smart=热门搜索词，manual=用户输入。"""
    mode = (req.bgm_mode or "none").strip().lower()
    if mode == "manual":
        return (req.bgm_name or "").strip()
    if mode == "smart":
        # 智能匹配：用热门搜索词让抖音返回 trending 音乐
        return "热门BGM"
    return ""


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
    S6c：schedule_time 非空→存入定时队列，不立即发布。
    """
    if req.platform not in SUPPORTED:
        raise HTTPException(400, f"不支持的平台：{req.platform}")
    if not _account_file(req.platform).exists():
        raise HTTPException(400, f"{SUPPORTED[req.platform]}未连接，请先在设置页连接账号")

    # S6c：定时发布→入队（用户点"定时发布"即为确认）
    if req.schedule_time:
        try:
            dt = datetime.fromisoformat(req.schedule_time)
        except Exception:
            raise HTTPException(400, f"定时时间格式错误：{req.schedule_time}")
        if dt <= datetime.now():
            raise HTTPException(400, "定时时间必须在未来")
        items = _load_scheduled()
        task = {
            "id": uuid.uuid4().hex[:12],
            "platform": req.platform,
            "video_path": req.video_path,
            "title": req.title,
            "description": req.description,
            "tags": req.tags,
            "account": req.account,
            "schedule_time": dt.isoformat(),
            "status": "waiting",  # waiting | publishing | done | failed
            "created_at": datetime.now().isoformat(),
            "result": "",
            "work_url": "",
        }
        items.append(task)
        _save_scheduled(items)
        return {"code": 0, "message": f"已定时：{dt.strftime('%m-%d %H:%M')} 发布到{SUPPORTED[req.platform]}", "data": task}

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
        bgm=_resolve_bgm(req),
    )
    if not result["ok"]:
        msg = result.get("message", "")
        category, human_msg = _classify_error(msg)
        # 登录过期→400引导重扫码；其余→500带分类
        status_code = 400 if category == "login_expired" else 500
        raise HTTPException(status_code, detail={
            "message": human_msg,
            "category": category,
            "raw": msg[:300],
        })

    # 尽力从输出提取作品链接（sau 不保证返回）
    work_url = _extract_work_url(result.get("message", ""), req.platform)
    return {"code": 0, "message": "发布成功", "data": {**result, "work_url": work_url}}


@router.get("/scheduled")
def list_scheduled():
    """列出定时发布队列。"""
    return {"code": 0, "message": "ok", "data": _load_scheduled()}


@router.delete("/scheduled/{task_id}")
def cancel_scheduled(task_id: str):
    """取消定时发布（仅 waiting 可取消）。"""
    items = _load_scheduled()
    kept = []
    found = False
    for t in items:
        if t["id"] == task_id:
            found = True
            if t["status"] != "waiting":
                raise HTTPException(400, "该任务已开始/完成，不可取消")
            continue
        kept.append(t)
    if not found:
        raise HTTPException(404, "任务不存在")
    _save_scheduled(kept)
    return {"code": 0, "message": "已取消定时发布", "data": {}}


# ============ S6c：进程内定时调度 ============
_scheduler_started = False

def _do_scheduled_publish(task: dict):
    """执行一条到期的定时发布（后台线程）。"""
    from app.services.publish.sau_publisher import publish_video, check_login
    task["status"] = "publishing"
    _save_scheduled(_load_scheduled())  # 占位，实际下面重写整表
    try:
        login = check_login(task["platform"], task.get("account", "default"))
        if not login.get("ok"):
            task["status"] = "failed"
            task["result"] = f"{SUPPORTED.get(task['platform'], task['platform'])}登录已过期，请重扫码"
        else:
            result = publish_video(
                platform=task["platform"],
                video_path=task["video_path"],
                title=task["title"],
                description=task.get("description", ""),
                tags=task.get("tags", []),
                account=task.get("account", "default"),
            )
            if result.get("ok"):
                task["status"] = "done"
                task["result"] = "发布成功"
                task["work_url"] = _extract_work_url(result.get("message", ""), task["platform"])
            else:
                task["status"] = "failed"
                task["result"] = f"发布失败：{result.get('message', '')[:200]}"
    except Exception as e:
        task["status"] = "failed"
        task["result"] = f"异常：{e}"
    # 写回
    items = [t if t["id"] != task["id"] else task for t in _load_scheduled()]
    _save_scheduled(items)


def _scheduler_loop():
    """每 30 秒扫一次，到期就发。"""
    while True:
        try:
            now = datetime.now()
            items = _load_scheduled()
            changed = False
            for t in items:
                if t["status"] != "waiting":
                    continue
                try:
                    dt = datetime.fromisoformat(t["schedule_time"])
                except Exception:
                    continue
                if dt <= now:
                    # 起独立线程执行，不阻塞调度循环
                    threading.Thread(target=_do_scheduled_publish, args=(t,), daemon=True).start()
                    changed = True
            # _do_scheduled_publish 内部会写回，这里不需要
        except Exception:
            pass
        time.sleep(30)


def start_scheduler():
    """启动定时调度（进程内单例）。"""
    global _scheduler_started
    if _scheduler_started:
        return
    _scheduler_started = True
    threading.Thread(target=_scheduler_loop, daemon=True).start()


def _classify_error(msg: str) -> tuple[str, str]:
    """失败分类说人话。返回 (category, human_message)。
    category: login_expired | platform_rejected | network | unknown
    """
    lowered = msg.lower()
    # 登录过期
    if any(k in lowered for k in ["cookie", "sessionid", "登录过期", "login expired",
                                   "not logged in", "未登录", "invalid session"]):
        return ("login_expired", "登录已过期，请去设置页重新扫码连接后再试。")
    # 网络问题
    if any(k in lowered for k in ["timeout", "超时", "network", "网络",
                                   "connection", "econnrefused", "etimedout"]):
        return ("network", f"网络问题：{msg[:150]}，可点重试。")
    # 平台拒审/内容问题
    if any(k in lowered for k in ["审核", "reject", "audit", "违规", "violation",
                                   "sensitive", "敏感", "blocked", "forbidden"]):
        return ("platform_rejected", f"平台拒审：{msg[:200]}")
    return ("unknown", f"发布失败：{msg[:200]}")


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
