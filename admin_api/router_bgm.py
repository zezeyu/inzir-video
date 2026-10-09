"""BGM 曲库管理（附录 C-2）。

- GET /bgm：列表（分类/状态筛选）
- POST /bgm/upload：上传音频（mp3/m4a/wav）
- PUT /bgm/{id}：改名/分类/授权凭证/排序
- POST /bgm/{id}/status：{action: publish|offline} 上架/下架
- GET /bgm/{id}/audio：试听（直接返回音频流）

文件落盘到 BGM_STORAGE_DIR（默认 ./storage/bgm，服务器上为
/www/wwwroot/inzir-video-assets/bgm），文件名服务端重写为 UUID。
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from admin_api import audit
from admin_api.db import get_db
from admin_api.models import AdminUser, BgmTrack
from admin_api.schemas import ok
from admin_api.security import AuthError, get_current_user, require_role

router = APIRouter(prefix="/bgm", tags=["bgm"])

require_operator = require_role("admin", "operator")  # 上传/编辑：运营可做
require_admin = require_role("admin")  # 下架：仅管理员（防误操作）

ALLOWED_EXTS = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".flac"}


def _storage_dir() -> Path:
    d = Path(os.getenv("BGM_STORAGE_DIR", "./storage/bgm"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _view(t: BgmTrack) -> dict:
    return {
        "id": t.id,
        "name": t.name,
        "category": t.category,
        "file_size": t.file_size,
        "duration": t.duration,
        "license_note": t.license_note,
        "status": t.status,
        "status_name": "上架中" if t.status == "active" else "已下架",
        "sort_order": t.sort_order,
        "audio_url": f"/api/bgm/{t.id}/audio",
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


class UpdateBgmRequest(BaseModel):
    name: str | None = Field(None, max_length=255)
    category: str | None = Field(None, max_length=50)
    license_note: str | None = Field(None, max_length=1000)
    sort_order: int | None = None


class StatusRequest(BaseModel):
    action: str = Field(...)  # publish | offline


@router.get("", summary="BGM 列表")
def list_bgm(
    category: str = "",
    status: str = "",
    db: Session = Depends(get_db),
    _user: AdminUser = Depends(get_current_user),
) -> dict:
    q = select(BgmTrack).order_by(BgmTrack.sort_order, BgmTrack.created_at.desc())
    if category:
        q = q.where(BgmTrack.category == category)
    if status:
        q = q.where(BgmTrack.status == status)
    items = db.scalars(q).all()
    categories = sorted({t.category for t in db.scalars(select(BgmTrack)).all() if t.category})
    return ok({"items": [_view(t) for t in items], "categories": categories})


@router.post("/upload", summary="上传 BGM")
def upload_bgm(
    file: UploadFile,
    name: str = "",
    category: str = "",
    license_note: str = "",
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_operator),
) -> dict:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise AuthError(42201, f"不支持这种格式（{ext or '无后缀'}），请传音频文件", http_status=422)
    data = file.file.read()
    if not data:
        raise AuthError(42201, "文件是空的，换个文件试试", http_status=422)
    if len(data) > 50 * 1024 * 1024:
        raise AuthError(42201, "文件太大（超过 50MB），压小一点再传", http_status=422)

    key = f"{uuid.uuid4().hex}{ext}"
    dest = _storage_dir() / key
    dest.write_bytes(data)

    track = BgmTrack(
        name=(name or Path(file.filename or "").stem or "未命名").strip()[:255],
        category=(category or "").strip()[:50],
        file_key=key,
        file_size=len(data),
        license_note=(license_note or "").strip()[:1000],
        status="active",
    )
    db.add(track)
    db.commit()
    audit.record(
        db, user_id=user.id, action="bgm.upload",
        resource_type="bgm_track", resource_id=track.id,
        detail={"name": track.name},
    )
    db.commit()
    return ok(_view(track))


@router.put("/{track_id}", summary="编辑 BGM")
def update_bgm(
    track_id: str,
    body: UpdateBgmRequest,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_operator),
) -> dict:
    track = db.get(BgmTrack, track_id)
    if track is None:
        raise AuthError(40401, "这首配乐不存在", http_status=404)
    if body.name is not None:
        track.name = body.name.strip()[:255] or track.name
    if body.category is not None:
        track.category = body.category.strip()[:50]
    if body.license_note is not None:
        track.license_note = body.license_note.strip()[:1000]
    if body.sort_order is not None:
        track.sort_order = body.sort_order
    db.commit()
    audit.record(
        db, user_id=user.id, action="bgm.update",
        resource_type="bgm_track", resource_id=track.id,
    )
    db.commit()
    return ok(_view(track))


@router.post("/{track_id}/status", summary="上架/下架")
def change_status(
    track_id: str,
    body: StatusRequest,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_admin),
) -> dict:
    if body.action not in ("publish", "offline"):
        raise AuthError(42201, "操作只能是上架或下架", http_status=422)
    track = db.get(BgmTrack, track_id)
    if track is None:
        raise AuthError(40401, "这首配乐不存在", http_status=404)
    track.status = "active" if body.action == "publish" else "offline"
    db.commit()
    audit.record(
        db, user_id=user.id, action=f"bgm.{body.action}",
        resource_type="bgm_track", resource_id=track.id,
    )
    db.commit()
    return ok(_view(track))


@router.get("/{track_id}/audio", summary="试听音频流")
def stream_audio(
    track_id: str,
    db: Session = Depends(get_db),
    _user: AdminUser = Depends(get_current_user),
):
    track = db.get(BgmTrack, track_id)
    if track is None:
        raise AuthError(40401, "这首配乐不存在", http_status=404)
    path = _storage_dir() / track.file_key
    if not path.is_file():
        raise AuthError(40401, "音频文件找不到了", http_status=404)
    ext = path.suffix.lower()
    media_type = {
        ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac",
        ".wav": "audio/wav", ".ogg": "audio/ogg", ".flac": "audio/flac",
    }.get(ext, "audio/mpeg")
    return FileResponse(path, media_type=media_type, filename=f"{track.name}{ext}")
