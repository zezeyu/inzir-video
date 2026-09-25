from datetime import datetime, timezone
import re
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class MerchantProfile(BaseModel):
    """实体商家的可复用内容档案，不包含平台登录凭证。"""

    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str = Field(min_length=1, max_length=100)
    industry: str = Field(default="", max_length=100)
    city: str = Field(default="", max_length=100)
    main_business: str = Field(default="", max_length=1000)
    target_customer: str = Field(default="", max_length=1000)
    selling_points: list[str] = Field(default_factory=list, max_length=20)
    brand_tone: str = Field(default="", max_length=500)
    default_cta: str = Field(default="", max_length=500)
    contact: str = Field(default="", max_length=300)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_required_text(cls, value):
        return str(value or "").strip()

    @field_validator(
        "industry",
        "city",
        "main_business",
        "target_customer",
        "brand_tone",
        "default_cta",
        "contact",
        mode="before",
    )
    @classmethod
    def normalize_optional_text(cls, value):
        return str(value or "").strip()

    @field_validator("selling_points", mode="before")
    @classmethod
    def normalize_selling_points(cls, value):
        if value is None:
            return []
        if isinstance(value, str):
            value = re.split(r"[,，\n]+", value)
        normalized = []
        for item in value:
            text = str(item or "").strip()
            if text and text not in normalized:
                normalized.append(text)
        return normalized


class MerchantProfileDraft(BaseModel):
    """创建或编辑档案时接收的字段。"""

    name: str = Field(min_length=1, max_length=100)
    industry: str = Field(default="", max_length=100)
    city: str = Field(default="", max_length=100)
    main_business: str = Field(default="", max_length=1000)
    target_customer: str = Field(default="", max_length=1000)
    selling_points: list[str] = Field(default_factory=list, max_length=20)
    brand_tone: str = Field(default="", max_length=500)
    default_cta: str = Field(default="", max_length=500)
    contact: str = Field(default="", max_length=300)

    _normalize_required_text = field_validator("name", mode="before")(
        MerchantProfile.normalize_required_text.__func__
    )
    _normalize_optional_text = field_validator(
        "industry",
        "city",
        "main_business",
        "target_customer",
        "brand_tone",
        "default_cta",
        "contact",
        mode="before",
    )(MerchantProfile.normalize_optional_text.__func__)
    _normalize_selling_points = field_validator("selling_points", mode="before")(
        MerchantProfile.normalize_selling_points.__func__
    )


class LocalAsset(BaseModel):
    """素材中心中的本地文件索引，不拥有或自动删除原文件。"""

    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str = Field(min_length=1, max_length=255)
    kind: str = Field(pattern=r"^(video|image|audio)$")
    file_path: str = Field(min_length=1, max_length=4096)
    merchant_profile_id: str | None = None
    tags: list[str] = Field(default_factory=list, max_length=50)
    source_type: str = Field(
        default="local", pattern=r"^(local|uploaded|online|ai_generated)$"
    )
    source_url: str = Field(default="", max_length=2000)
    license_note: str = Field(default="", max_length=1000)
    size_bytes: int = Field(default=0, ge=0)
    modified_at_ns: int = Field(default=0, ge=0)
    is_available: bool = True
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)

    @field_validator("name", "file_path", mode="before")
    @classmethod
    def normalize_required_text(cls, value):
        return str(value or "").strip()

    @field_validator("source_url", "license_note", mode="before")
    @classmethod
    def normalize_optional_text(cls, value):
        return str(value or "").strip()

    @field_validator("tags", mode="before")
    @classmethod
    def normalize_tags(cls, value):
        if value is None:
            return []
        if isinstance(value, str):
            value = re.split(r"[,，\n]+", value)
        normalized = []
        for item in value:
            text = str(item or "").strip()
            if text and text not in normalized:
                normalized.append(text)
        return normalized


class LocalAssetDraft(BaseModel):
    name: str = Field(default="", max_length=255)
    file_path: str = Field(min_length=1, max_length=4096)
    merchant_profile_id: str | None = None
    tags: list[str] = Field(default_factory=list, max_length=50)
    source_type: str = Field(
        default="local", pattern=r"^(local|uploaded|online|ai_generated)$"
    )
    source_url: str = Field(default="", max_length=2000)
    license_note: str = Field(default="", max_length=1000)

    @field_validator("name", "file_path", "source_url", "license_note", mode="before")
    @classmethod
    def normalize_text(cls, value):
        return str(value or "").strip()

    _normalize_tags = field_validator("tags", mode="before")(
        LocalAsset.normalize_tags.__func__
    )


class LocalWork(BaseModel):
    """作品库中的可复用成片记录，视频文件仍由本地任务目录持有。"""

    id: str = Field(default_factory=lambda: str(uuid4()))
    task_id: str = Field(min_length=1, max_length=255)
    version_index: int = Field(ge=1, le=100)
    title: str = Field(min_length=1, max_length=255)
    video_path: str = Field(min_length=1, max_length=4096)
    merchant_profile_id: str | None = None
    script: str = Field(default="", max_length=100000)
    params: dict = Field(default_factory=dict)
    is_available: bool = True
    size_bytes: int = Field(default=0, ge=0)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)

    @field_validator("task_id", "title", "video_path", "script", mode="before")
    @classmethod
    def normalize_text(cls, value):
        return str(value or "").strip()


class LocalWorkDraft(BaseModel):
    task_id: str = Field(min_length=1, max_length=255)
    version_index: int = Field(ge=1, le=100)
    title: str = Field(default="", max_length=255)
    video_path: str = Field(min_length=1, max_length=4096)
    merchant_profile_id: str | None = None
    script: str = Field(default="", max_length=100000)
    params: dict = Field(default_factory=dict)

    @field_validator("task_id", "title", "video_path", "script", mode="before")
    @classmethod
    def normalize_text(cls, value):
        return str(value or "").strip()
