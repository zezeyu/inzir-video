"""S7b 数字人合成 pipeline（双供应商）。

流程参考 JY_IPAgent：
- 会话工作区：digital_human/sessions/<session_id>/ + session.json
- 文案版本快照 + 多 take 保留（每次合成一个 take，可回选下载）
- 状态机：pending → processing → done / failed / cancelled
- 轮询：前端 3s 一次调 task 状态；超时 10 分钟

计费/扣费、失败全分类 → S7b2。本文件只管合成链路。
"""
from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from .dh_vendors import get_vendor, SynthesizeRequest
from .dh_vendors.base import TaskStatus

# 合成超时：10 分钟
SYNTH_TIMEOUT_SEC = 600
# 文案上限：150 字（界面联动约 45 秒）
MAX_TEXT_LEN = 150


def _sessions_dir() -> Path:
    base = os.environ.get("INZIR_DATA_DIR") or os.path.expanduser("~/.config/inzir-video")
    d = Path(base) / "digital_human" / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _session_file(session_id: str) -> Path:
    return _sessions_dir() / session_id / "session.json"


def _load_session(session_id: str) -> dict:
    f = _session_file(session_id)
    if not f.exists():
        raise ValueError("合成任务不存在")
    return json.loads(f.read_text())


def _save_session(session_id: str, data: dict) -> None:
    f = _session_file(session_id)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=2))


def create_session(avatar_id: str, avatar_name: str, vendor_id: str,
                   text: str, vendor_avatar_id: str = "") -> dict:
    """创建合成会话（一点"确认生成"就进这里；红线：确认前不调供应商）。"""
    text = (text or "").strip()
    if not text:
        raise ValueError("口播文案不能为空")
    if len(text) > MAX_TEXT_LEN:
        raise ValueError(f"文案 {len(text)} 字超限（≤{MAX_TEXT_LEN}字），请精简后重试")
    vendor = get_vendor(vendor_id)
    if not vendor.is_configured():
        raise ValueError(f"{vendor.label} 未配置，请先在数字人页配置 API")

    session_id = uuid.uuid4().hex[:12]
    now = datetime.now().isoformat(timespec="seconds")
    session = {
        "id": session_id,
        "avatar_id": avatar_id,
        "avatar_name": avatar_name,
        "vendor": vendor.vendor_id,
        "vendor_label": vendor.label,
        "text": text,  # 文案快照（JY 式版本保留）
        "est_seconds": vendor.estimate_seconds(text),
        "status": "pending",
        "progress": 0.0,
        "created_at": now,
        "updated_at": now,
        "takes": [],  # 每次合成一个 take：{take_id, vendor_task_id, status, video_path, ...}
        "error": "",
        "error_category": "",
    }

    # 调供应商提交（红线之后的第一步）
    req = SynthesizeRequest(avatar_id=avatar_id, vendor_avatar_id=vendor_avatar_id, text=text)
    try:
        vendor_task_id = vendor.submit(req)
    except ValueError as e:
        session["status"] = "failed"
        session["error"] = str(e)
        session["error_category"] = _classify_error(str(e))
        _save_session(session_id, session)
        raise

    take = {
        "take_id": uuid.uuid4().hex[:8],
        "vendor_task_id": vendor_task_id,
        "status": "processing",
        "progress": 0.0,
        "video_path": "",
        "created_at": now,
        "error": "",
    }
    session["takes"].append(take)
    session["status"] = "processing"
    session["started_at"] = now
    _save_session(session_id, session)
    return session


def poll_session(session_id: str) -> dict:
    """轮询：查供应商状态，更新 session + take（前端 3s 调一次）。"""
    session = _load_session(session_id)
    if session["status"] not in ("pending", "processing"):
        return session
    # 超时检查
    started = session.get("started_at", session["created_at"])
    try:
        elapsed = (datetime.now() - datetime.fromisoformat(started)).total_seconds()
    except Exception:
        elapsed = 0
    if elapsed > SYNTH_TIMEOUT_SEC:
        return _mark_failed(session, session_id, "合成超时（10分钟），可能是排队拥堵，点重试", "timeout")

    vendor = get_vendor(session["vendor"])
    take = session["takes"][-1]
    try:
        st: TaskStatus = vendor.query(take["vendor_task_id"])
    except Exception as e:
        return _mark_failed(session, session_id, f"查询失败：{e}", "api_error")

    take["progress"] = st.progress
    session["progress"] = st.progress
    session["updated_at"] = datetime.now().isoformat(timespec="seconds")
    if st.status == "done":
        take["status"] = "done"
        take["video_path"] = st.video_url
        session["status"] = "done"
        session["progress"] = 100.0
    elif st.status in ("failed", "cancelled"):
        take["status"] = st.status
        take["error"] = st.error
        session["status"] = "failed" if st.status == "failed" else "cancelled"
        session["error"] = st.error or "合成失败"
        session["error_category"] = st.error_category or "api_error"
    _save_session(session_id, session)
    return session


def cancel_session(session_id: str) -> dict:
    """取消合成（尽力调供应商取消，本地状态置 cancelled）。"""
    session = _load_session(session_id)
    if session["status"] not in ("pending", "processing"):
        raise ValueError(f"当前状态 {session['status']} 不可取消")
    vendor = get_vendor(session["vendor"])
    take = session["takes"][-1]
    try:
        vendor.cancel(take["vendor_task_id"])
    except Exception:
        pass
    take["status"] = "cancelled"
    session["status"] = "cancelled"
    session["updated_at"] = datetime.now().isoformat(timespec="seconds")
    _save_session(session_id, session)
    return session


def list_sessions(limit: int = 30) -> list[dict]:
    """任务历史（30 天内，JY 式多 take 保留）。"""
    out = []
    for d in sorted(_sessions_dir().iterdir(), reverse=True):
        f = d / "session.json"
        if not f.exists():
            continue
        try:
            s = json.loads(f.read_text())
        except Exception:
            continue
        # 30 天清理
        try:
            age = (datetime.now() - datetime.fromisoformat(s["created_at"])).days
            if age > 30:
                continue
        except Exception:
            pass
        out.append({
            "id": s["id"],
            "avatar_name": s.get("avatar_name", ""),
            "vendor_label": s.get("vendor_label", ""),
            "text_preview": (s.get("text") or "")[:20],
            "est_seconds": s.get("est_seconds", 0),
            "status": s["status"],
            "created_at": s["created_at"],
            "takes": len(s.get("takes", [])),
            "video_path": s["takes"][-1].get("video_path", "") if s.get("takes") else "",
        })
        if len(out) >= limit:
            break
    return out


def _mark_failed(session: dict, session_id: str, msg: str, category: str) -> dict:
    session["takes"][-1]["status"] = "failed"
    session["takes"][-1]["error"] = msg
    session["status"] = "failed"
    session["error"] = msg
    session["error_category"] = category
    session["updated_at"] = datetime.now().isoformat(timespec="seconds")
    _save_session(session_id, session)
    return session


def _classify_error(msg: str) -> str:
    m = msg or ""
    if "未配置" in m:
        return "login_expired"
    if "超限" in m or "字" in m:
        return "content"
    if "超时" in m:
        return "timeout"
    if "余额" in m or "欠费" in m:
        return "quota"
    return "api_error"
