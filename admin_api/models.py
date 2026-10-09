"""数据模型：字段名与 docs/ADMIN_DEV.md 第 2 章一字不差。

对齐桌面端 LocalAsset / PackagingTemplate，保证未来云端下发零转换。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CHAR as Char,
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from admin_api.db import Base


# 中文不转义由 engine 级 json_serializer 保证（见 db.py）
# MySQL 5.6 不支持 JSON 类型，用 TEXT + 自动序列化兼容。
import json as _json

from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator


class _JSONText(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return _json.dumps(value, ensure_ascii=False)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, (dict, list)):
            return value
        return _json.loads(value)


def JSONType():
    return _JSONText()


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AdminUser(Base):
    __tablename__ = "admin_user"

    id: Mapped[str] = mapped_column(Char(36), primary_key=True, default=new_id)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False, default="operator")
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="active")
    # 登录锁定策略（C-01，DEV 2.4 未列但锁定功能必须的状态位）
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Category(Base):
    __tablename__ = "category"

    id: Mapped[str] = mapped_column(Char(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    parent_id: Mapped[str | None] = mapped_column(
        Char(36), ForeignKey("category.id"), nullable=True
    )
    kind_scope: Mapped[str | None] = mapped_column(String(10), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    children: Mapped[list[Category]] = relationship(
        "Category", backref="parent", remote_side=[id]
    )


class Tag(Base):
    __tablename__ = "tag"

    id: Mapped[str] = mapped_column(Char(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    usage_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Asset(Base):
    __tablename__ = "asset"

    id: Mapped[str] = mapped_column(Char(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # video | image
    category_id: Mapped[str | None] = mapped_column(
        Char(36), ForeignKey("category.id"), nullable=True
    )
    tags: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    file_key: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    format: Mapped[str] = mapped_column(String(10), nullable=False)
    cover_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    thumb_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    cover_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    merchant_profile_id: Mapped[str | None] = mapped_column(Char(36), nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="uploaded"
    )
    license_note: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="processing")
    created_by: Mapped[str | None] = mapped_column(
        Char(36), ForeignKey("admin_user.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_asset_kind_status_updated", "kind", "status", "updated_at"),
        Index("ix_asset_category", "category_id"),
    )


class Template(Base):
    __tablename__ = "template"

    id: Mapped[str] = mapped_column(Char(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    icon: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    accent: Mapped[str] = mapped_column(Char(7), default="#4F46E5", nullable=False)
    cover_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 六要素：列名与桌面端 PackagingTemplate 字段一字不差
    subtitle_template: Mapped[str] = mapped_column(String(50), nullable=False)
    voice_template: Mapped[str] = mapped_column(String(50), nullable=False)
    transition: Mapped[str] = mapped_column(String(30), default="", nullable=False)
    clip_duration: Mapped[int] = mapped_column(Integer, nullable=False)
    clip_speed: Mapped[float] = mapped_column(Float, nullable=False)
    bgm_type: Mapped[str] = mapped_column(String(30), nullable=False)
    bgm_volume: Mapped[float] = mapped_column(Float, nullable=False)
    title_style: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    keywords: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    # T-03 草稿机制：已上架模板的编辑先写 draft_data，发布时合并（DEV 5.4）。
    # 2.x 字段清单之外的后台内部实现列，不参与云端下发。
    draft_data: Mapped[dict | None] = mapped_column(JSONType(), nullable=True)
    # rhythm 由应用层从 clip_duration 推导（DEV 2.3），不落库
    status: Mapped[str] = mapped_column(
        String(10), nullable=False, default="draft"
    )  # draft | published | offline
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        Char(36), ForeignKey("admin_user.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (Index("ix_template_status_sort", "status", "sort_order"),)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(
        Char(36), ForeignKey("admin_user.id"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    resource_id: Mapped[str] = mapped_column(String(36), default="", nullable=False)
    detail: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    ip: Mapped[str] = mapped_column(String(45), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


# 审计日志只增不改：DB 层用触发器太重，P0 在服务层保证（无 update/delete 入口）。


class BgmTrack(Base):
    """BGM 曲库（附录 C-2）：服务端托管，客户端选中才下载到本地缓存。"""

    __tablename__ = "bgm_track"

    id: Mapped[str] = mapped_column(Char(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="")  # 分类：轻快/舒缓/燃/国风…
    file_key: Mapped[str] = mapped_column(String(512), nullable=False)  # bgm/{uuid}.mp3
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)  # 秒
    license_note: Mapped[str] = mapped_column(String(1000), default="", nullable=False)  # 授权凭证
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="active")  # active|offline
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by: Mapped[str | None] = mapped_column(
        Char(36), ForeignKey("admin_user.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (Index("ix_bgm_status_sort", "status", "sort_order"),)
