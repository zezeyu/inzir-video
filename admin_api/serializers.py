"""序列化：数据库行 → API JSON。字段名与 DEV 2.x 一字不差。"""

from __future__ import annotations

from admin_api import enums_data
from admin_api.models import Asset, Category, Tag, Template
from admin_api.services import storage


def category_json(c: Category, asset_count: int = 0) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "parent_id": c.parent_id,
        "kind_scope": c.kind_scope,
        "sort_order": c.sort_order,
        "asset_count": asset_count,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def tag_json(t: Tag) -> dict:
    return {
        "id": t.id,
        "name": t.name,
        "usage_count": t.usage_count,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


def asset_card_json(a: Asset) -> dict:
    """列表卡片所需字段（DEV 5.2：不含 license_note 长文本）。"""
    return {
        "id": a.id,
        "name": a.name,
        "kind": a.kind,
        "category_id": a.category_id,
        "tags": list(a.tags or []),
        "file_size": a.file_size,
        "format": a.format,
        "thumb_url": storage.media_url(a.thumb_key),
        "duration": a.duration,
        "width": a.width,
        "height": a.height,
        "status": a.status,
        "source_type": a.source_type,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }


def asset_detail_json(a: Asset) -> dict:
    return {
        **asset_card_json(a),
        "file_key": a.file_key,
        "file_url": storage.media_url(a.file_key),
        "cover_url": storage.media_url(a.cover_key),
        "cover_time": a.cover_time,
        "merchant_profile_id": a.merchant_profile_id,
        "license_note": a.license_note,
        "created_by": a.created_by,
        "deleted_at": a.deleted_at.isoformat() if a.deleted_at else None,
    }


def template_json(t: Template) -> dict:
    """模板全量字段（含渲染样式卡片所需六要素 + 枚举已另经 /enums 下发）。"""
    transition_id = t.transition or "None"  # '' = 硬切，归一到桌面端 id 展示
    return {
        "id": t.id,
        "code": t.code,
        "name": t.name,
        "description": t.description,
        "icon": t.icon,
        "accent": t.accent,
        "cover_url": storage.media_url(t.cover_key),
        "cover_key": t.cover_key,
        "subtitle_template": t.subtitle_template,
        "voice_template": t.voice_template,
        "transition": t.transition,
        "transition_id": transition_id,
        "clip_duration": t.clip_duration,
        "clip_speed": t.clip_speed,
        "bgm_type": t.bgm_type,
        "bgm_volume": t.bgm_volume,
        "title_style": t.title_style,
        "keywords": list(t.keywords or []),
        "rhythm": enums_data.rhythm_of(t.clip_duration),
        "status": t.status,
        "version": t.version,
        "sort_order": t.sort_order,
        "created_by": t.created_by,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }
