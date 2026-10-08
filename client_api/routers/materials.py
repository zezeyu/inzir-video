"""素材：列表 / 登记 / 上传 / 移除（只动索引，不动原文件）。"""

from __future__ import annotations

import shutil
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, Query, UploadFile
from loguru import logger

from app.utils import utils

from .. import engine
from ..errors import NOT_FOUND, BizError, ok
from ..schemas import MaterialAddRequest

router = APIRouter(prefix="/materials", tags=["materials"])

_ALLOWED_UPLOAD_EXTS = {
    ".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm",
    ".jpg", ".jpeg", ".png", ".webp", ".bmp",
    ".mp3", ".wav", ".m4a", ".aac",
}


def _asset_view(asset) -> dict:
    data = asset.model_dump()
    data["media_url"] = f"/media/asset/{asset.id}"
    return data


@router.get("", summary="素材列表")
def list_materials(
    kind: str | None = Query(None),
    merchant_profile_id: str | None = Query(None),
) -> dict:
    if kind and kind not in ("video", "image", "audio"):
        raise BizError(42201, "素材类型不对", 422)
    lib = engine.get_library()
    assets = lib.list_local_assets(kind=kind, merchant_profile_id=merchant_profile_id)
    return ok([_asset_view(a) for a in assets])


@router.get("/{asset_id}", summary="素材详情")
def get_material(asset_id: str) -> dict:
    asset = engine.get_library().get_local_asset(asset_id)
    if not asset:
        raise NOT_FOUND("该素材")
    return ok(_asset_view(asset))


@router.post("", summary="登记素材（文件已在电脑上，只做索引）")
def add_material(body: MaterialAddRequest) -> dict:
    lib = engine.get_library()
    draft = {
        "name": body.name or Path(body.file_path).name,
        "file_path": body.file_path,
        "merchant_profile_id": body.merchant_profile_id,
        "tags": body.tags or [],
        "source_type": "local",
    }
    try:
        asset = lib.add_local_asset(draft)
    except ValueError as exc:
        raise BizError(42201, f"登记失败：{exc}", 422)
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api add material failed: {exc}")
        raise BizError(50001, "登记失败，请稍后重试", 500)
    return ok(_asset_view(asset))


@router.post("/upload", summary="从电脑上传素材")
def upload_material(
    file: UploadFile = File(...),  # noqa: B008 — FastAPI 惯用写法
    merchant_profile_id: str | None = Form(None),
) -> dict:
    filename = Path(file.filename or "").name
    ext = Path(filename).suffix.lower()
    if ext not in _ALLOWED_UPLOAD_EXTS:
        raise BizError(42201, f"不支持这种文件（{ext or '无后缀'}），请传视频、图片或音频", 422)
    dest_dir = Path(utils.storage_dir("local_videos", create=True))
    dest = dest_dir / f"{uuid4().hex}{ext}"
    try:
        with dest.open("wb") as out:
            shutil.copyfileobj(file.file, out)
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api upload failed: {exc}")
        raise BizError(50001, "上传失败，请稍后重试", 500)
    lib = engine.get_library()
    try:
        asset = lib.add_local_asset(
            {
                "name": filename,
                "file_path": str(dest),
                "merchant_profile_id": merchant_profile_id,
                "source_type": "uploaded",
            }
        )
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        dest.unlink(missing_ok=True)
        logger.exception(f"client_api upload index failed: {exc}")
        raise BizError(50001, "上传失败，请稍后重试", 500)
    return ok(_asset_view(asset))


@router.delete("/{asset_id}", summary="移除素材（只从列表移除，不动原文件）")
def remove_material(asset_id: str) -> dict:
    removed = engine.get_library().remove_local_asset(asset_id)
    if not removed:
        raise NOT_FOUND("该素材")
    return ok({"asset_id": asset_id})
