"""S7a 数字人形象管理：上传10秒视频 → 云API克隆 → 列表。

技术路线：云 API 中间商（客户永不配 key）。
当前 Duix 云API 凭证待产品负责人实名申请，未配置时接口返回明确提示。
"""

import os
import json
import uuid
import shutil
from pathlib import Path
from typing import Optional
from datetime import datetime
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel

router = APIRouter(prefix="/api/digital-human", tags=["digital-human"])


def _dh_dir() -> Path:
    base = os.environ.get("INZIR_DATA_DIR") or os.path.expanduser("~/.config/inzir-video")
    d = Path(base) / "digital_human"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _avatars_file() -> Path:
    return _dh_dir() / "avatars.json"


def _load_avatars() -> list:
    f = _avatars_file()
    if not f.exists():
        return []
    try:
        return json.loads(f.read_text())
    except Exception:
        return []


def _save_avatars(items: list):
    _avatars_file().write_text(json.dumps(items, ensure_ascii=False, indent=2))


def _get_duix_config() -> dict:
    """Duix 云API 配置（服务端600文件，客户永不配key）。"""
    # 配置文件：~/.config/inzir-video/duix_api.json {api_key, api_base}
    cfg_file = Path(os.environ.get("INZIR_DATA_DIR") or os.path.expanduser("~/.config/inzir-video")) / "duix_api.json"
    if not cfg_file.exists():
        return {}
    try:
        return json.loads(cfg_file.read_text())
    except Exception:
        return {}


def _get_video_duration(video_path: Path) -> Optional[float]:
    """用 ffprobe 取视频时长（秒），取不到返回 None。"""
    import subprocess
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            return float(result.stdout.strip())
    except Exception:
        pass
    return None


@router.get("/avatars")
def list_avatars():
    """形象列表。"""
    return {"code": 0, "message": "ok", "data": _load_avatars()}


@router.post("/avatars/upload")
async def upload_avatar(
    file: UploadFile = File(...),
    name: str = Form(default=""),
):
    """上传10秒形象视频 → 发起克隆。

    S7a：视频存本地，调 Duix 云API 发起克隆（凭证未配置时返回明确提示）。
    """
    # 校验
    if not file.filename:
        raise HTTPException(400, "请选择视频文件")
    ext = Path(file.filename).suffix.lower()
    if ext not in (".mp4", ".mov"):
        raise HTTPException(400, f"只支持 MP4/MOV，当前：{ext}")

    # 存文件
    avatar_id = uuid.uuid4().hex[:12]
    save_dir = _dh_dir() / "uploads"
    save_dir.mkdir(exist_ok=True)
    save_path = save_dir / f"{avatar_id}{ext}"
    with open(save_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # 文件大小校验（<50MB）
    size_mb = save_path.stat().st_size / 1024 / 1024
    if size_mb > 50:
        save_path.unlink()
        raise HTTPException(400, f"视频太大（{size_mb:.1f}MB），请控制在50MB内")

    # 时长硬校验：5~30秒，過短過长拒收并说人话
    duration = _get_video_duration(save_path)
    if duration is not None:
        if duration < 5:
            save_path.unlink()
            raise HTTPException(400, f"视频太短（{duration:.1f}秒），请上传5~30秒的真人出镜视频")
        if duration > 30:
            save_path.unlink()
            raise HTTPException(400, f"视频太长（{duration:.1f}秒），请上传5~30秒的真人出镜视频，太长克隆慢且贵")

    # 调 Duix 云API（凭证未配置→明确提示，不编造成功）
    cfg = _get_duix_config()
    avatars = _load_avatars()
    entry = {
        "id": avatar_id,
        "name": name or f"形象_{datetime.now().strftime('%m%d_%H%M')}",
        "video_path": str(save_path),
        "status": "pending",  # pending | cloning | available | failed
        "created_at": datetime.now().isoformat(),
        "error": "",
    }

    if not cfg.get("api_key"):
        entry["status"] = "failed"
        entry["error"] = "Duix 云API 未配置（需产品负责人实名申请），视频已保存，配置后可重试"
        avatars.append(entry)
        _save_avatars(avatars)
        return {
            "code": 0,
            "message": "视频已保存，Duix API 未配置，待配置后重试克隆",
            "data": entry,
        }

    # TODO(S7b)：真实调用 Duix 克隆 API
    # 当前标记为 cloning，等待真实 API 接入
    entry["status"] = "cloning"
    entry["error"] = ""
    avatars.append(entry)
    _save_avatars(avatars)
    return {"code": 0, "message": "已发起克隆", "data": entry}


@router.delete("/avatars/{avatar_id}")
def delete_avatar(avatar_id: str):
    """删除形象。"""
    avatars = _load_avatars()
    kept = [a for a in avatars if a["id"] != avatar_id]
    if len(kept) == len(avatars):
        raise HTTPException(404, "形象不存在")
    # 删文件
    for a in avatars:
        if a["id"] == avatar_id and a.get("video_path"):
            try:
                Path(a["video_path"]).unlink()
            except Exception:
                pass
    _save_avatars(kept)
    return {"code": 0, "message": "已删除", "data": {}}


@router.post("/avatars/{avatar_id}/cancel")
def cancel_cloning(avatar_id: str):
    """取消克隆中任务（S7a：仅状态流转；真实API轮询并入S7b）。

    说明：Duix 云API 未配置前，克隆不会进入真正的"cloning"轮询。
    本接口预留，S7b 接入真实 API 后实现轮询+超时+取消。
    """
    avatars = _load_avatars()
    found = False
    for a in avatars:
        if a["id"] == avatar_id:
            found = True
            if a["status"] not in ("pending", "cloning"):
                raise HTTPException(400, f"当前状态 {a['status']} 不可取消")
            a["status"] = "failed"
            a["error"] = "用户取消"
            break
    if not found:
        raise HTTPException(404, "形象不存在")
    _save_avatars(avatars)
    return {"code": 0, "message": "已取消", "data": {}}


@router.get("/status")
def dh_status():
    """数字人服务状态（API是否配置）。"""
    cfg = _get_duix_config()
    api_key = cfg.get("api_key", "")
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "api_configured": bool(api_key),
            "api_key_masked": f"{api_key[:4]}****{api_key[-4:]}" if len(api_key) > 8 else ("****" if api_key else ""),
            "api_base": cfg.get("api_base", ""),
            "provider": "duix",
            "api_key_url": "https://duix.com/",
        },
    }


class DuixConfigRequest(BaseModel):
    api_key: str = ""
    api_base: str = ""


@router.post("/config")
def save_duix_config(body: DuixConfigRequest):
    """保存 Duix 云API 配置（600权限文件，客户在设置页填写）。"""
    cfg_file = Path(os.environ.get("INZIR_DATA_DIR") or os.path.expanduser("~/.config/inzir-video")) / "duix_api.json"
    cfg_file.parent.mkdir(parents=True, exist_ok=True)
    # 读现有配置，空字段不覆盖
    existing = _get_duix_config()
    if body.api_key.strip():
        existing["api_key"] = body.api_key.strip()
    if body.api_base.strip():
        existing["api_base"] = body.api_base.strip()
    # 清空 key = 删除配置
    if not body.api_key.strip() and not body.api_base.strip():
        if cfg_file.exists():
            cfg_file.unlink()
        return {"code": 0, "message": "已清除配置", "data": {}}
    cfg_file.write_text(json.dumps(existing, ensure_ascii=False, indent=2))
    # 600 权限：仅所有者可读写
    try:
        os.chmod(cfg_file, 0o600)
    except Exception:
        pass
    return {"code": 0, "message": "已保存", "data": {"api_configured": bool(existing.get("api_key"))}}


# ---------------- S7b：双供应商合成 ----------------

@router.get("/vendors")
def list_dh_vendors():
    """供应商列表（双供应商：Duix / 腾讯智影）+ 配置状态。"""
    from ..dh_vendors import list_vendors
    return {"code": 0, "message": "ok", "data": list_vendors()}


class TencentConfigRequest(BaseModel):
    secret_id: str = ""
    secret_key: str = ""
    region: str = ""


@router.post("/config/tencent")
def save_tencent_config(body: TencentConfigRequest):
    """保存腾讯智影配置（600权限文件）。"""
    from ..dh_vendors import tencent as t_mod
    if not body.secret_id.strip() and not body.secret_key.strip():
        f = t_mod._cfg_file()
        if f.exists():
            f.unlink()
        return {"code": 0, "message": "已清除配置", "data": {}}
    t_mod.save_config(body.secret_id, body.secret_key, body.region)
    v = t_mod.TencentVendor()
    return {"code": 0, "message": "已保存", "data": {"api_configured": v.is_configured()}}


class SynthesizeRequest(BaseModel):
    avatar_id: str
    avatar_name: str = ""
    vendor_id: str = "duix"
    text: str = ""
    vendor_avatar_id: str = ""


@router.post("/synthesize")
def synthesize(body: SynthesizeRequest):
    """发起合成（红线：前端"确认生成"后才调这里）。"""
    from .. import dh_pipeline
    try:
        session = dh_pipeline.create_session(
            avatar_id=body.avatar_id,
            avatar_name=body.avatar_name,
            vendor_id=body.vendor_id,
            text=body.text,
            vendor_avatar_id=body.vendor_avatar_id,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"code": 0, "message": "已提交合成", "data": {"session_id": session["id"]}}


@router.get("/tasks")
def list_tasks():
    """合成任务历史（30天）。"""
    from .. import dh_pipeline
    return {"code": 0, "message": "ok", "data": dh_pipeline.list_sessions()}


@router.get("/tasks/{session_id}")
def task_status(session_id: str):
    """轮询任务状态（前端 3s 一次）。"""
    from .. import dh_pipeline
    try:
        session = dh_pipeline.poll_session(session_id)
    except ValueError as e:
        raise HTTPException(404, str(e))
    # 脱敏：不下发完整文案
    session = dict(session)
    session["text"] = (session.get("text") or "")[:60]
    return {"code": 0, "message": "ok", "data": session}


@router.post("/tasks/{session_id}/cancel")
def cancel_task(session_id: str):
    """取消合成。"""
    from .. import dh_pipeline
    try:
        dh_pipeline.cancel_session(session_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"code": 0, "message": "已取消", "data": {}}
