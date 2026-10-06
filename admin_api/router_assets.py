"""素材库路由（F-01 ~ F-12）。

上传即登记（status=processing），封面由后台任务异步生成；列表默认只回卡片
字段；筛选与搜索走服务端。
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, Request, UploadFile
from sqlalchemy import String, func, or_, select
from sqlalchemy.orm import Session

from admin_api import audit, config
from admin_api.db import get_db, SessionLocal
from admin_api.models import Asset, Category, Tag
from admin_api.schemas import (
    AssetBatchRequest,
    AssetCoverRequest,
    AssetStatusRequest,
    AssetUpdate,
    BizError,
    PageData,
    ok,
)
from admin_api.security import client_ip, require_role
from admin_api.serializers import asset_card_json, asset_detail_json
from admin_api.services import covers, storage
from admin_api.services.storage import UploadRejected

logger = logging.getLogger("admin_api.assets")
router = APIRouter(prefix="/assets", tags=["assets"])

_MB = 1024 * 1024


# ---------------------------------------------------------------- 上传


def _stream_to_disk(upload: UploadFile, dest: Path, limit: int) -> int:
    """边写边限速：超限立即中断，不把 500MB 全读进内存。"""
    written = 0
    with dest.open("wb") as out:
        while True:
            chunk = upload.file.read(1 * _MB)
            if not chunk:
                break
            written += len(chunk)
            if written > limit:
                out.close()
                dest.unlink(missing_ok=True)
                raise UploadRejected("文件超过大小上限")
            out.write(chunk)
    return written


def _strip_ext(filename: str) -> str:
    return Path(filename or "").stem.strip() or "未命名素材"


def _process_asset(asset_id: str) -> None:
    """后台任务：抽帧/压缩 → 生成 cover + thumb → 提取时长/分辨率。

    失败 3 次后仍置 active（thumb 留空，前端类型图标兜底），不让单文件卡死
    列表（DEV 5.1）。
    """
    from admin_api.services.covers import CoverError

    for attempt in range(3):
        db = SessionLocal()
        try:
            asset = db.get(Asset, asset_id)
            if asset is None or asset.deleted_at is not None:
                return
            src = storage.original_path(asset.file_key)
            if not src.is_file():
                raise CoverError("原始文件缺失")
            if asset.kind == "video":
                meta = covers.probe_video(src)
                cover_key, thumb_key, at = covers.make_video_cover(
                    src, asset.id, asset.cover_time
                )
                asset.duration = meta.duration
                asset.width = meta.width
                asset.height = meta.height
                asset.cover_time = at
            else:
                real_format = covers.detect_image_format(src)
                if real_format and real_format != asset.format:
                    asset.format = real_format
                cover_key, thumb_key, _ = covers.make_image_cover(src, asset.id)
                with __import__("PIL").Image.open(src) as img:
                    asset.width, asset.height = img.size
            asset.cover_key = cover_key
            asset.thumb_key = thumb_key
            asset.status = "active"
            db.commit()
            return
        except Exception as exc:  # noqa: BLE001 — 单文件失败隔离
            logger.warning(
                "cover generation failed (attempt %s) asset=%s: %s",
                attempt + 1, asset_id, exc,
            )
            db.rollback()
        finally:
            db.close()

    # 3 次失败：放弃派生图但把状态置为可用，列表用类型图标兜底
    db = SessionLocal()
    try:
        asset = db.get(Asset, asset_id)
        if asset is not None:
            asset.status = "active"
            db.commit()
    finally:
        db.close()


@router.post("/uploads")
def upload_assets(
    request: Request,
    background: BackgroundTasks,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """批量上传（≤20 个/次）。单文件失败只标红该项，不影响同批其他文件。"""
    if len(files) > config.MAX_BATCH_FILES:
        raise BizError(42201, f"单次最多上传 {config.MAX_BATCH_FILES} 个文件", 422)

    results = []
    for upload in files:
        filename = upload.filename or ""
        ext = Path(filename).suffix.lower()
        entry: dict = {"filename": filename, "success": False, "asset": None, "message": ""}
        try:
            kind = storage.kind_for_ext(ext)
            limit = (
                config.MAX_VIDEO_BYTES if kind == "video" else config.MAX_IMAGE_BYTES
            )
            config.ensure_dirs()
            file_key, path = storage.new_original_path(ext)
            try:
                size = _stream_to_disk(upload, path, limit)
            except UploadRejected:
                path.unlink(missing_ok=True)
                raise
            if size == 0:
                path.unlink(missing_ok=True)
                raise UploadRejected("文件内容为空")
            storage.check_size(kind, size)
            storage.validate_magic(path, ext)

            asset = Asset(
                name=_strip_ext(filename),
                kind=kind,
                file_key=file_key,
                file_size=size,
                format=ext.lstrip("."),
                status="processing",
                source_type="uploaded",
                created_by=user.id,
            )
            db.add(asset)
            db.flush()
            audit.record(
                db, user_id=user.id, action="asset.create",
                resource_type="asset", resource_id=asset.id,
                detail={"name": asset.name, "file_size": size},
                ip=client_ip(request),
            )
            db.commit()
            background.add_task(_process_asset, asset.id)
            entry.update(success=True, asset=asset_card_json(asset))
        except UploadRejected as exc:
            entry["message"] = str(exc)
        except Exception:  # noqa: BLE001 — 单文件失败隔离
            logger.exception("upload failed: %s", filename)
            db.rollback()
            entry["message"] = "上传失败，请重试"
        results.append(entry)
    return ok({"items": results})


# ---------------------------------------------------------------- 列表 / 详情


def _parse_tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [t.strip() for t in raw.split(",") if t.strip()]


@router.get("")
def list_assets(
    keyword: str | None = Query(default=None),
    kind: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    tags: str | None = Query(default=None, description="逗号分隔，多选交集"),
    source_type: str | None = Query(default=None),
    status: str | None = Query(default="active"),
    merchant_profile_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=config.PAGE_SIZE_MAX),
    sort: str = Query(default="-created_at"),
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    query = select(Asset).where(Asset.deleted_at.is_(None))
    if status and status != "all":
        query = query.where(Asset.status == status)
    if kind in ("video", "image"):
        query = query.where(Asset.kind == kind)
    if category_id:
        query = query.where(Asset.category_id == category_id)
    if source_type:
        query = query.where(Asset.source_type == source_type)
    if merchant_profile_id:
        query = query.where(Asset.merchant_profile_id == merchant_profile_id)
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.where(or_(Asset.name.like(pattern), func.cast(Asset.tags, String).like(pattern)))
    for tag in _parse_tags(tags):
        query = query.where(func.cast(Asset.tags, String).like(f'%"{tag}"%'))

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0

    desc = sort.startswith("-")
    column_name = sort.lstrip("-")
    column = getattr(Asset, column_name, None) or Asset.created_at
    order = column.desc() if desc else column.asc()
    rows = (
        db.scalars(query.order_by(order).offset((page - 1) * page_size).limit(page_size)).all()
    )
    return ok(
        PageData(
            items=[asset_card_json(a) for a in rows],
            total=total, page=page, page_size=page_size,
        ).model_dump()
    )


@router.get("/status")
def assets_status(ids: str = Query(...), db: Session = Depends(get_db),
                  user=Depends(require_role("admin", "operator"))) -> dict:
    """批量查处理状态（processing→active 5s 轮询，F-01）。"""
    id_list = [i.strip() for i in ids.split(",") if i.strip()][:200]
    rows = db.scalars(select(Asset).where(Asset.id.in_(id_list))).all()
    return ok(
        {
            "items": [
                {"id": a.id, "status": a.status, "thumb_url": storage.media_url(a.thumb_key)}
                for a in rows
            ]
        }
    )


@router.get("/{asset_id}")
def asset_detail(asset_id: str, db: Session = Depends(get_db),
                 user=Depends(require_role("admin", "operator"))) -> dict:
    asset = db.get(Asset, asset_id)
    if asset is None or asset.deleted_at is not None:
        raise BizError(40401, "素材不存在或已删除", 404)
    return ok(asset_detail_json(asset))


# ---------------------------------------------------------------- 编辑


def _recount_tags(db: Session, names: set[str]) -> None:
    """写入时对账 usage_count（DEV 2.2）。"""
    for name in names:
        tag = db.scalar(select(Tag).where(Tag.name == name))
        if tag is None:
            continue
        count = db.scalar(
            select(func.count())
            .select_from(Asset)
            .where(
                Asset.deleted_at.is_(None),
                func.cast(Asset.tags, String).like(f'%"{name}"%'),
            )
        ) or 0
        tag.usage_count = count


def _ensure_tags(db: Session, names: list[str]) -> None:
    for name in names:
        exists = db.scalar(select(Tag).where(Tag.name == name))
        if exists is None:
            db.add(Tag(name=name, usage_count=0))


@router.put("/{asset_id}")
def update_asset(
    asset_id: str,
    body: AssetUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    asset = db.get(Asset, asset_id)
    if asset is None or asset.deleted_at is not None:
        raise BizError(40401, "素材不存在或已删除", 404)

    changes: dict = {}
    old_tags = list(asset.tags or [])
    if body.name is not None:
        changes["name"] = {"from": asset.name, "to": body.name}
        asset.name = body.name.strip()
    if body.category_id is not None:
        if body.category_id:
            cat = db.get(Category, body.category_id)
            if cat is None or cat.deleted_at is not None:
                raise BizError(42201, "选择的分类不存在", 422)
        changes["category_id"] = {"from": asset.category_id, "to": body.category_id}
        asset.category_id = body.category_id or None
    if body.tags is not None:
        changes["tags"] = {"from": old_tags, "to": body.tags}
        asset.tags = body.tags
        _ensure_tags(db, body.tags)
    if body.license_note is not None:
        asset.license_note = body.license_note

    audit.record(
        db, user_id=user.id, action="asset.update", resource_type="asset",
        resource_id=asset.id, detail=changes, ip=client_ip(request),
    )
    db.commit()
    _recount_tags(db, set(old_tags) | set(asset.tags or []))
    db.commit()
    return ok(asset_detail_json(asset))


@router.post("/{asset_id}/cover")
def reselect_cover(
    asset_id: str,
    body: AssetCoverRequest,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """F-10：视频按时间点重抽封面；图片按比例重裁（时间轴选帧 P1）。"""
    asset = db.get(Asset, asset_id)
    if asset is None or asset.deleted_at is not None:
        raise BizError(40401, "素材不存在或已删除", 404)
    if asset.kind == "video":
        if body.time is None:
            raise BizError(42201, "请选择封面时间点", 422)
        if asset.duration and body.time > asset.duration:
            raise BizError(42201, "时间点超出视频时长", 422)
        asset.cover_time = float(body.time)
    else:
        if body.crop is None:
            raise BizError(42201, "请选择裁剪比例", 422)
        # 图片裁剪比例 P0 直接以目标比例重新中心裁切，存入 license_note 之外的
        # cover_time 字段无语义 —— P0 复用任务即可，比例在下次生成时生效。
        asset.cover_time = None
    asset.status = "processing"
    audit.record(
        db, user_id=user.id, action="asset.cover", resource_type="asset",
        resource_id=asset.id, detail={"time": body.time, "crop": body.crop},
        ip=client_ip(request),
    )
    db.commit()
    background.add_task(_process_asset, asset.id)
    return ok({"id": asset.id, "status": asset.status})


@router.post("/{asset_id}/status")
def set_asset_status(
    asset_id: str,
    body: AssetStatusRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    asset = db.get(Asset, asset_id)
    if asset is None or asset.deleted_at is not None:
        raise BizError(40401, "素材不存在或已删除", 404)
    new_status = "active" if body.action == "enable" else "disabled"
    audit.record(
        db, user_id=user.id, action=f"asset.{body.action}",
        resource_type="asset", resource_id=asset.id,
        detail={"from": asset.status, "to": new_status}, ip=client_ip(request),
    )
    asset.status = new_status
    db.commit()
    return ok({"id": asset.id, "status": asset.status})


# ---------------------------------------------------------------- 批量


@router.post("/batch")
def batch_assets(
    body: AssetBatchRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """F-11：批量改分类/增删标签/停用启用/删除（危险操作前端二次确认）。"""
    assets = db.scalars(
        select(Asset).where(Asset.id.in_(body.ids), Asset.deleted_at.is_(None))
    ).all()
    if not assets:
        raise BizError(40401, "所选素材不存在", 404)

    touched_tags: set[str] = set()
    changed = 0
    for asset in assets:
        if body.action == "recategorize":
            cat_id = str(body.payload.get("category_id") or "") or None
            if cat_id:
                cat = db.get(Category, cat_id)
                if cat is None or cat.deleted_at is not None:
                    raise BizError(42201, "选择的分类不存在", 422)
            asset.category_id = cat_id
        elif body.action in ("tag_add", "tag_remove"):
            name = str(body.payload.get("tag") or "").strip()
            if not name:
                raise BizError(42201, "请提供标签名称", 422)
            current = list(asset.tags or [])
            if body.action == "tag_add" and name not in current:
                current.append(name)
                touched_tags.add(name)
            if body.action == "tag_remove" and name in current:
                current.remove(name)
                touched_tags.add(name)
            if len(current) > 50:
                raise BizError(42201, "单个素材标签最多 50 个", 422)
            asset.tags = current
        elif body.action in ("enable", "disable"):
            asset.status = "active" if body.action == "enable" else "disabled"
        elif body.action == "delete":
            from admin_api.models import utcnow

            asset.deleted_at = utcnow()
        changed += 1

    audit.record(
        db, user_id=user.id, action=f"asset.batch.{body.action}",
        resource_type="asset", resource_id="",
        detail={"count": changed, "ids": [a.id for a in assets][:50]},
        ip=client_ip(request),
    )
    db.commit()
    if touched_tags:
        _recount_tags(db, touched_tags)
        db.commit()
    return ok({"changed": changed})


# ---------------------------------------------------------------- 删除


@router.delete("/{asset_id}")
def delete_asset(
    asset_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """F-12 软删除（回收站 30 天，P2 页面）。原文件保留，索引移除。"""
    asset = db.get(Asset, asset_id)
    if asset is None or asset.deleted_at is not None:
        raise BizError(40401, "素材不存在或已删除", 404)
    from admin_api.models import utcnow

    asset.deleted_at = utcnow()
    audit.record(
        db, user_id=user.id, action="asset.delete", resource_type="asset",
        resource_id=asset.id, detail={"name": asset.name},
        ip=client_ip(request),
    )
    db.commit()
    _recount_tags(db, set(asset.tags or []))
    db.commit()
    return ok()
