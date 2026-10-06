"""模板路由（T-01 ~ T-09）。

发布状态机（DEV 5.4）：编辑已上架模板不直接生效 —— 改动写入
``draft_data``（草稿），发布时校验 + 合并 + version+1 + 审计；下架只改状态位。
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from admin_api import audit, config, enums_data
from admin_api.db import get_db
from admin_api.models import Template, utcnow
from admin_api.schemas import (
    BizError,
    PublishConfirmRequest,
    TemplateInput,
    TemplateSortRequest,
    ok,
)
from admin_api.security import client_ip, require_role
from admin_api.serializers import template_json
from admin_api.services import storage
from app.services.output_templates import SUBTITLE_TEMPLATES, VOICE_TEMPLATES
from app.services.text_templates import TEXT_TEMPLATES

logger = logging.getLogger("admin_api.templates")
router = APIRouter(prefix="/templates", tags=["templates"])

_DRAFT_FIELDS = [
    "name", "description", "icon", "accent", "cover_key",
    "subtitle_template", "voice_template", "transition", "clip_duration",
    "clip_speed", "bgm_type", "bgm_volume", "title_style", "keywords",
]


def _validate_six_elements(body: TemplateInput, db: Session, exclude_id: str | None = None) -> None:
    if body.subtitle_template not in SUBTITLE_TEMPLATES:
        raise BizError(42201, "字幕样式不存在，请重新选择", 422)
    if body.voice_template not in VOICE_TEMPLATES:
        raise BizError(42201, "配音腔调不存在，请重新选择", 422)
    valid_transitions = {t["id"] for t in enums_data.transitions_payload()} | {""}
    if body.transition not in valid_transitions:
        raise BizError(42201, "转场选择不存在，请重新选择", 422)
    valid_titles = set(TEXT_TEMPLATES) | {""}
    if body.title_style not in valid_titles:
        raise BizError(42201, "标题条样式不存在，请重新选择", 422)
    if body.bgm_type not in {b["id"] for b in enums_data.BGM_TYPES}:
        raise BizError(42201, "配乐类型不存在，请重新选择", 422)


def _publish_view(t: Template) -> dict:
    """合并 draft_data 后的「编辑视图」：前端看到的是待发布的完整内容。"""
    data = template_json(t)
    draft = t.draft_data or {}
    if draft:
        merged = {**data, **draft}
        merged["transition_id"] = draft.get("transition") or "None"
        merged["rhythm"] = enums_data.rhythm_of(draft.get("clip_duration", t.clip_duration))
        merged["has_draft"] = True
        data = merged
    else:
        data["has_draft"] = False
    return data


def _diff_summary(t: Template, draft: dict) -> dict:
    """发布确认对话框的前后差异摘要（PRD 5.5）。"""
    current = template_json(t)
    changes = {}
    for field in _DRAFT_FIELDS:
        old = current.get(field)
        new = draft.get(field, old)
        if new != old:
            changes[field] = {"from": old, "to": new}
    return changes


@router.get("")
def list_templates(
    status: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    query = select(Template).where(Template.deleted_at.is_(None))
    if status and status != "all":
        query = query.where(Template.status == status)
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.where(
            (Template.name.like(pattern)) | (Template.code.like(pattern))
        )
    rows = db.scalars(
        query.order_by(Template.sort_order, Template.updated_at.desc())
    ).all()
    return ok({"items": [_publish_view(t) for t in rows], "total": len(rows)})


@router.get("/{template_id}")
def template_detail(
    template_id: str,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    t = db.get(Template, template_id)
    if t is None or t.deleted_at is not None:
        raise BizError(40401, "模板不存在", 404)
    data = _publish_view(t)
    data["changes"] = _diff_summary(t, t.draft_data or {}) if t.draft_data else {}
    return ok(data)


@router.post("")
def create_template(
    body: TemplateInput,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    _validate_six_elements(body, db)
    code = (body.code or "").strip() or f"tpl_{uuid.uuid4().hex[:8]}"
    if db.scalar(select(Template).where(Template.code == code)):
        raise BizError(40901, "模板标识已存在", 409)
    dup = db.scalar(
        select(Template).where(
            Template.deleted_at.is_(None),
            Template.name == body.name,
            Template.status == "published",
        )
    )
    if dup is not None:
        raise BizError(40901, "已有同名的上架模板", 409)

    t = Template(
        code=code,
        name=body.name,
        description=body.description,
        icon=body.icon,
        accent=body.accent,
        cover_key=body.cover_key,
        subtitle_template=body.subtitle_template,
        voice_template=body.voice_template,
        transition=body.transition,
        clip_duration=body.clip_duration,
        clip_speed=body.clip_speed,
        bgm_type=body.bgm_type,
        bgm_volume=body.bgm_volume,
        title_style=body.title_style,
        keywords=body.keywords,
        status="draft",
        created_by=user.id,
    )
    db.add(t)
    db.flush()
    audit.record(
        db, user_id=user.id, action="template.create", resource_type="template",
        resource_id=t.id, detail={"name": t.name, "code": code},
        ip=client_ip(request),
    )
    db.commit()
    return ok(_publish_view(t))


@router.put("/{template_id}")
def update_template(
    template_id: str,
    body: TemplateInput,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """草稿直接改；已上架/已下架模板的改动进 draft_data（T-03）。"""
    t = db.get(Template, template_id)
    if t is None or t.deleted_at is not None:
        raise BizError(40401, "模板不存在", 404)
    _validate_six_elements(body, db, exclude_id=t.id)

    incoming = {field: getattr(body, field) for field in _DRAFT_FIELDS}
    if incoming.get("cover_key") is None:
        # 表单不管理封面字段（封面走 /cover 上传口），None = 未提供，保留原值
        incoming.pop("cover_key")
    if t.status == "published":
        t.draft_data = incoming
        action = "template.edit_draft"
    else:
        for field, value in incoming.items():
            setattr(t, field, value)
        action = "template.update"

    changes = _diff_summary(t, t.draft_data or {} if t.status == "published" else incoming)
    audit.record(
        db, user_id=user.id, action=action, resource_type="template",
        resource_id=t.id, detail=changes, ip=client_ip(request),
    )
    db.commit()
    return ok(_publish_view(t))


@router.post("/{template_id}/publish")
def publish_template(
    template_id: str,
    body: PublishConfirmRequest | None = None,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """发布校验（T-05）：封面已配置 ✓ 六要素完整 ✓ 名称唯一 ✓。"""
    t = db.get(Template, template_id)
    if t is None or t.deleted_at is not None:
        raise BizError(40401, "模板不存在", 404)
    if body is not None and not body.confirmed:
        raise BizError(42201, "请确认发布变更", 422)

    draft = t.draft_data or {}
    merged = {field: draft.get(field, getattr(t, field)) for field in _DRAFT_FIELDS}

    problems: list[str] = []
    if not merged.get("cover_key"):
        problems.append("封面图还没有配置")
    if not merged.get("subtitle_template") or not merged.get("voice_template"):
        problems.append("字幕样式和配音腔调必须完整")
    if merged.get("clip_duration") is None or not merged.get("bgm_type"):
        problems.append("镜头节奏和配乐还没有配齐")
    dup = db.scalar(
        select(Template).where(
            Template.deleted_at.is_(None),
            Template.status == "published",
            Template.name == merged.get("name"),
            Template.id != t.id,
        )
    )
    if dup is not None:
        problems.append(f"已有同名上架模板「{merged['name']}」")
    if problems:
        raise BizError(42201, "；".join(problems), 422)

    changes = _diff_summary(t, draft) if draft else {}
    for field, value in merged.items():
        setattr(t, field, value)
    t.draft_data = None
    t.status = "published"
    t.version = t.version + 1
    audit.record(
        db, user_id=user.id, action="template.publish", resource_type="template",
        resource_id=t.id,
        detail={"version": t.version, "changes": changes},
        ip="",
    )
    db.commit()
    return ok(_publish_view(t))


@router.post("/{template_id}/offline")
def offline_template(
    template_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """下架是状态位，不删数据；桌面端下次同步后不再展示（T-05）。"""
    t = db.get(Template, template_id)
    if t is None or t.deleted_at is not None:
        raise BizError(40401, "模板不存在", 404)
    if t.status != "published":
        raise BizError(42201, "只有已上架模板可以下架", 422)
    t.status = "offline"
    audit.record(
        db, user_id=user.id, action="template.offline", resource_type="template",
        resource_id=t.id, detail={"version": t.version}, ip=client_ip(request),
    )
    db.commit()
    return ok(_publish_view(t))


@router.post("/{template_id}/duplicate")
def duplicate_template(
    template_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """另存副本：code 自动加后缀，status=draft（T-03）。"""
    t = db.get(Template, template_id)
    if t is None or t.deleted_at is not None:
        raise BizError(40401, "模板不存在", 404)
    base_code = t.code
    code = f"{base_code}_copy"
    index = 1
    while db.scalar(select(Template).where(Template.code == code)):
        index += 1
        code = f"{base_code}_copy{index}"
    copy = Template(
        code=code,
        name=f"{t.name} 副本",
        description=t.description,
        icon=t.icon,
        accent=t.accent,
        cover_key=t.cover_key,
        subtitle_template=t.subtitle_template,
        voice_template=t.voice_template,
        transition=t.transition,
        clip_duration=t.clip_duration,
        clip_speed=t.clip_speed,
        bgm_type=t.bgm_type,
        bgm_volume=t.bgm_volume,
        title_style=t.title_style,
        keywords=list(t.keywords or []),
        status="draft",
        created_by=user.id,
    )
    db.add(copy)
    db.flush()
    audit.record(
        db, user_id=user.id, action="template.duplicate", resource_type="template",
        resource_id=copy.id, detail={"from": t.id, "code": code},
        ip=client_ip(request),
    )
    db.commit()
    return ok(_publish_view(copy))


@router.post("/{template_id}/cover")
async def upload_template_cover(
    template_id: str,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """封面图上传（T-02，PRD 5.5 发布校验的前置项）。"""
    t = db.get(Template, template_id)
    if t is None or t.deleted_at is not None:
        raise BizError(40401, "模板不存在", 404)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in config.IMAGE_EXTENSIONS:
        raise BizError(42201, "封面仅支持 jpg/png/webp 图片", 422)
    config.ensure_dirs()
    dest = config.COVERS_DIR / f"template_{t.id}{ext}"
    content = await file.read()
    if len(content) > config.MAX_IMAGE_BYTES:
        raise BizError(42201, "封面超过 20MB 上限", 422)
    dest.write_bytes(content)
    try:
        from admin_api.services.covers import detect_image_format

        real = detect_image_format(dest)
        if real:
            ext = f".{real}"
            final = config.COVERS_DIR / f"template_{t.id}{ext}"
            if final != dest:
                dest.replace(final)
                dest = final
    except Exception:  # noqa: BLE001 — 格式探测失败不阻塞上传
        logger.warning("template cover format detect failed", exc_info=True)
    storage.validate_magic(dest, ext)
    key = f"covers/{dest.name}"
    if t.status == "published":
        t.draft_data = {**(t.draft_data or {}), "cover_key": key}
    else:
        t.cover_key = key
    audit.record(
        db, user_id=user.id, action="template.cover", resource_type="template",
        resource_id=t.id, detail={"cover_key": key}, ip=client_ip(request),
    )
    db.commit()
    return ok({"cover_key": key, "cover_url": storage.media_url(key)})


@router.put("/sort")
def sort_templates(
    body: TemplateSortRequest,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin", "operator")),
) -> dict:
    """画廊拖拽排序（T-09，P1 —— 接口资源化预留，已可调用）。"""
    for index, tid in enumerate(body.ordered_ids):
        t = db.get(Template, tid)
        if t is not None and t.deleted_at is None:
            t.sort_order = index
    db.commit()
    return ok()


@router.delete("/{template_id}")
def delete_template(
    template_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_role("admin")),
) -> dict:
    """仅管理员可删（T-04）；前端要求输入模板名称确认。"""
    t = db.get(Template, template_id)
    if t is None or t.deleted_at is not None:
        raise BizError(40401, "模板不存在", 404)
    t.deleted_at = utcnow()
    audit.record(
        db, user_id=user.id, action="template.delete", resource_type="template",
        resource_id=t.id, detail={"name": t.name, "code": t.code},
        ip=client_ip(request),
    )
    db.commit()
    return ok()
