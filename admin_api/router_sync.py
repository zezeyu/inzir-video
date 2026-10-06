"""桌面端同步接口（T-10 / DEV 4.4，P1 预留 —— 本期资源化设计已就位）。

只吐 published；etag 增量留给 P1（本期返回全量 + version）。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from admin_api.db import get_db
from admin_api.models import Asset, Template
from admin_api.schemas import ok
from admin_api.serializers import template_json
from admin_api.services import storage

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get("/templates")
def sync_templates(response: Response, db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(
        select(Template)
        .where(Template.deleted_at.is_(None), Template.status == "published")
        .order_by(Template.sort_order)
    ).all()
    items = []
    for t in rows:
        data = template_json(t)
        data["card_url"] = ""  # 服务端卡片图 P1（DEV 5.3）
        items.append(data)
    versions = [t.version for t in rows]
    etag = f'W/"{max(versions) if versions else 0}-{len(items)}"'
    response.headers["ETag"] = etag
    return ok({"items": items, "total": len(items), "etag": etag})


@router.get("/assets")
def sync_assets(page: int = 1, page_size: int = 48, db: Session = Depends(get_db)) -> dict:
    page_size = min(page_size, 96)
    query = select(Asset).where(
        Asset.deleted_at.is_(None), Asset.status == "active"
    )
    from sqlalchemy import func

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(Asset.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = []
    for a in rows:
        items.append(
            {
                "id": a.id,
                "name": a.name,
                "kind": a.kind,
                "tags": list(a.tags or []),
                "thumb_url": storage.media_url(a.thumb_key),
                "cover_url": storage.media_url(a.cover_key),
                "duration": a.duration,
                "width": a.width,
                "height": a.height,
                "file_size": a.file_size,
                "format": a.format,
                "source_type": a.source_type,
                "updated_at": a.updated_at.isoformat() if a.updated_at else None,
            }
        )
    return ok({"items": items, "total": total, "page": page, "page_size": page_size})
