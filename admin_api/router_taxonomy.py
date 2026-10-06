"""分类 / 标签路由（F-05 / F-06）。

分类最多两级（服务端校验深度），删除需无子分类且提示素材数；标签支持
联想、重命名、合并、删除（提示影响素材数）。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import String, func, select
from sqlalchemy.orm import Session

from admin_api import audit
from admin_api.db import get_db
from admin_api.models import Asset, Category, Tag
from admin_api.schemas import (
    BizError,
    CategoryCreate,
    CategoryReorder,
    CategoryUpdate,
    TagCreate,
    TagMergeRequest,
    TagUpdate,
    ok,
)
from admin_api.security import client_ip, require_role
from admin_api.serializers import category_json, tag_json

router = APIRouter(tags=["taxonomy"])


def _asset_count(db: Session, category_id: str) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Asset)
            .where(Asset.deleted_at.is_(None), Asset.category_id == category_id)
        )
        or 0
    )


# ---------------------------------------------------------------- 分类


@router.get("/categories")
def list_categories(
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    rows = (
        db.scalars(
            select(Category)
            .where(Category.deleted_at.is_(None))
            .order_by(Category.sort_order, Category.created_at)
        ).all()
    )
    roots = [c for c in rows if not c.parent_id]
    tree = [
        {
            **category_json(c, _asset_count(db, c.id)),
            "children": [
                category_json(ch, _asset_count(db, ch.id))
                for ch in rows
                if ch.parent_id == c.id
            ],
        }
        for c in roots
    ]
    return ok({"items": tree, "total": len(rows)})


@router.post("/categories")
def create_category(
    body: CategoryCreate,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    depth = 1
    if body.parent_id:
        parent = db.get(Category, body.parent_id)
        if parent is None or parent.deleted_at is not None:
            raise BizError(40401, "上级分类不存在", 404)
        if parent.parent_id:
            raise BizError(42201, "分类最多两级", 422)
        depth = 2
    exists = db.scalar(
        select(Category).where(
            Category.deleted_at.is_(None),
            Category.name == body.name,
            Category.parent_id == (body.parent_id or None),
        )
    )
    if exists:
        raise BizError(40901, "同级下已有同名分类", 409)
    cat = Category(
        name=body.name,
        parent_id=body.parent_id or None,
        kind_scope=body.kind_scope,
        sort_order=body.sort_order,
    )
    db.add(cat)
    audit.record(
        db, user_id=user.id, action="category.create", resource_type="category",
        resource_id="", detail={"name": cat.name, "depth": depth},
        ip=client_ip(request),
    )
    db.commit()
    return ok(category_json(cat))


@router.put("/categories/{category_id}")
def update_category(
    category_id: str,
    body: CategoryUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    cat = db.get(Category, category_id)
    if cat is None or cat.deleted_at is not None:
        raise BizError(40401, "分类不存在", 404)
    changes: dict = {}
    if body.name is not None and body.name != cat.name:
        changes["name"] = {"from": cat.name, "to": body.name}
        cat.name = body.name
    if body.kind_scope is not None:
        cat.kind_scope = body.kind_scope
    if body.sort_order is not None:
        cat.sort_order = body.sort_order
    audit.record(
        db, user_id=user.id, action="category.update", resource_type="category",
        resource_id=cat.id, detail=changes, ip=client_ip(request),
    )
    db.commit()
    return ok(category_json(cat, _asset_count(db, cat.id)))


@router.put("/categories/reorder")
def reorder_categories(
    body: CategoryReorder,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    for index, cid in enumerate(body.ordered_ids):
        cat = db.get(Category, cid)
        if cat is not None and cat.deleted_at is None:
            cat.sort_order = index
    db.commit()
    return ok()


@router.delete("/categories/{category_id}")
def delete_category(
    category_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """删除需无子分类；素材移入未分类（F-05），提示受影响素材数。"""
    cat = db.get(Category, category_id)
    if cat is None or cat.deleted_at is not None:
        raise BizError(40401, "分类不存在", 404)
    child = db.scalar(
        select(Category).where(
            Category.deleted_at.is_(None), Category.parent_id == category_id
        )
    )
    if child is not None:
        raise BizError(40901, "请先删除该分类下的子分类", 409)
    count = _asset_count(db, category_id)
    # 受影响素材数（count>0）交由前端在二次确认对话框里提示（F-05）
    from admin_api.models import utcnow

    cat.deleted_at = utcnow()
    if count:
        db.execute(
            Asset.__table__.update()
            .where(Asset.category_id == category_id)
            .values(category_id=None)
        )
    audit.record(
        db, user_id=user.id, action="category.delete", resource_type="category",
        resource_id=category_id, detail={"name": cat.name, "asset_count": count},
        ip=client_ip(request),
    )
    db.commit()
    return ok({"asset_count": count})


# ---------------------------------------------------------------- 标签


@router.get("/tags")
def list_tags(
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    query = select(Tag)
    if q:
        query = query.where(Tag.name.like(f"%{q.strip()}%"))
    rows = db.scalars(query.order_by(Tag.usage_count.desc(), Tag.name)).all()
    return ok({"items": [tag_json(t) for t in rows], "total": len(rows)})


@router.post("/tags")
def create_tag(
    body: TagCreate,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    exists = db.scalar(select(Tag).where(Tag.name == body.name))
    if exists is not None:
        raise BizError(40901, "标签已存在", 409)
    tag = Tag(name=body.name)
    db.add(tag)
    db.commit()
    return ok(tag_json(tag))


@router.put("/tags/{tag_id}")
def rename_tag(
    tag_id: str,
    body: TagUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    tag = db.get(Tag, tag_id)
    if tag is None:
        raise BizError(40401, "标签不存在", 404)
    dup = db.scalar(select(Tag).where(Tag.name == body.name, Tag.id != tag_id))
    if dup is not None:
        raise BizError(40901, "已存在同名标签", 409)
    old = tag.name
    tag.name = body.name
    # 同步所有引用该标签的素材
    affected = db.scalars(
        select(Asset).where(
            Asset.deleted_at.is_(None),
            func.cast(Asset.tags, String).like(f'%"{old}"%'),
        )
    ).all()
    for asset in affected:
        asset.tags = [body.name if t == old else t for t in (asset.tags or [])]
    audit.record(
        db, user_id=user.id, action="tag.rename", resource_type="tag",
        resource_id=tag.id, detail={"from": old, "to": body.name,
                                    "asset_count": len(affected)},
        ip=client_ip(request),
    )
    db.commit()
    tag.usage_count = len(affected)
    db.commit()
    return ok(tag_json(tag))


@router.post("/tags/{tag_id}/merge")
def merge_tag(
    tag_id: str,
    body: TagMergeRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """把当前标签合并到目标标签（F-06）。"""
    source = db.get(Tag, tag_id)
    target = db.get(Tag, body.target_id)
    if source is None or target is None:
        raise BizError(40401, "标签不存在", 404)
    if source.id == target.id:
        raise BizError(42201, "不能合并到自身", 422)
    affected = db.scalars(
        select(Asset).where(
            Asset.deleted_at.is_(None),
            func.cast(Asset.tags, String).like(f'%"{source.name}"%'),
        )
    ).all()
    for asset in affected:
        current = [target.name if t == source.name else t for t in (asset.tags or [])]
        deduped: list[str] = []
        for t in current:
            if t not in deduped:
                deduped.append(t)
        asset.tags = deduped
    audit.record(
        db, user_id=user.id, action="tag.merge", resource_type="tag",
        resource_id=source.id,
        detail={"from": source.name, "to": target.name,
                "asset_count": len(affected)},
        ip=client_ip(request),
    )

    db.delete(source)
    db.commit()
    target.usage_count = (
        db.scalar(
            select(func.count()).select_from(Asset).where(
                Asset.deleted_at.is_(None),
                func.cast(Asset.tags, String).like(f'%"{target.name}"%'),
            )
        )
        or 0
    )
    db.commit()
    return ok({"moved_assets": len(affected)})


@router.delete("/tags/{tag_id}")
def delete_tag(
    tag_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """删除标签（素材上的该标签一并移除，前端提示影响素材数）。"""
    tag = db.get(Tag, tag_id)
    if tag is None:
        raise BizError(40401, "标签不存在", 404)
    affected = db.scalars(
        select(Asset).where(
            Asset.deleted_at.is_(None),
            func.cast(Asset.tags, String).like(f'%"{tag.name}"%'),
        )
    ).all()
    for asset in affected:
        asset.tags = [t for t in (asset.tags or []) if t != tag.name]
    audit.record(
        db, user_id=user.id, action="tag.delete", resource_type="tag",
        resource_id=tag.id, detail={"name": tag.name, "asset_count": len(affected)},
        ip=client_ip(request),
    )
    db.delete(tag)
    db.commit()
    return ok({"affected_assets": len(affected)})
