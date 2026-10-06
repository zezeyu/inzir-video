"""Pydantic 请求/响应模型 + 统一响应封装（DEV 4.1）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

# ---------------------------------------------------------------- 响应封装


def ok(data: Any = None) -> dict:
    return {"code": 0, "message": "ok", "data": data}


class BizError(Exception):
    def __init__(self, code: int, message: str, http_status: int = 400):
        self.code = code
        self.message = message
        self.http_status = http_status
        super().__init__(message)


# ---------------------------------------------------------------- 通用


class PageData(BaseModel):
    items: list[Any]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------- 登录


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def strip_username(cls, v: str) -> str:
        return v.strip()


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    role: str
    username: str


class MeOut(BaseModel):
    id: str
    username: str
    role: str
    status: str
    last_login_at: datetime | None = None


# ---------------------------------------------------------------- 素材


class AssetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    category_id: str | None = None
    tags: list[str] | None = Field(default=None, max_length=50)
    license_note: str | None = Field(default=None, max_length=1000)

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        out: list[str] = []
        for item in v:
            text = str(item).strip()
            if text and text not in out:
                out.append(text)
        if len(out) > 50:
            raise ValueError("标签最多 50 个")
        return out


class AssetStatusRequest(BaseModel):
    action: Literal["enable", "disable"]


class AssetCoverRequest(BaseModel):
    """F-10：视频传 time（秒），图片传 crop ratio（时间轴选帧为 P1）。"""

    time: float | None = Field(default=None, ge=0)
    crop: Literal["4:3", "1:1", "16:9"] | None = None


class AssetBatchRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)
    action: Literal[
        "recategorize", "tag_add", "tag_remove", "disable", "enable", "delete"
    ]
    payload: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------- 分类 / 标签


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    parent_id: str | None = None
    kind_scope: Literal["video", "image", "all"] | None = None
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    kind_scope: Literal["video", "image", "all"] | None = None
    sort_order: int | None = None


class CategoryReorder(BaseModel):
    ordered_ids: list[str] = Field(min_length=1)


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return v.strip()


class TagUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return v.strip()


class TagMergeRequest(BaseModel):
    target_id: str = Field(min_length=1)


# ---------------------------------------------------------------- 模板


class TemplateInput(BaseModel):
    """新建/编辑模板的表单体（六要素 + 元信息）。"""

    code: str | None = Field(default=None, max_length=50)
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=200)
    icon: str = Field(default="", max_length=16)
    accent: str = Field(default="#4F46E5", max_length=7)
    cover_key: str | None = Field(default=None, max_length=512)
    subtitle_template: str = Field(min_length=1, max_length=50)
    voice_template: str = Field(min_length=1, max_length=50)
    transition: str = Field(default="", max_length=30)
    clip_duration: int = Field(ge=1, le=60)
    clip_speed: float = Field(ge=0.25, le=4.0)
    bgm_type: str = Field(max_length=30)
    bgm_volume: float = Field(ge=0.0, le=1.0)
    title_style: str = Field(default="", max_length=50)
    keywords: list[str] = Field(default_factory=list, max_length=50)


class TemplateSortRequest(BaseModel):
    ordered_ids: list[str] = Field(min_length=1)


class PublishConfirmRequest(BaseModel):
    """发布二次确认（前端展示 diff 摘要后提交）。"""

    confirmed: bool = False
