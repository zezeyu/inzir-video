"""client_api 的请求/响应模型。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class TaskSubmitRequest(BaseModel):
    """四步向导第④步「一键剪辑」的提交体（字段名贴前端用语）。"""

    subject: str = ""
    script: str = ""
    video_source: str = "local"
    material_ids: list[str] = Field(default_factory=list)
    packaging_template: str = "auto"
    style_pack_id: str | None = None
    creative_mode_id: str = "smart"
    voice_name: str = ""
    voice_template: str | None = None
    video_count: int = 1
    video_aspect: str = "9:16"
    tone_preset: str = ""
    tone_custom_text: str = ""
    video_script_prompt: str = ""
    merchant_profile_id: str | None = None
    director_plan: dict | None = None
    ai_fill_missing: bool = False
    paragraph_number: int = 1
    # 背景音乐：random=智能配乐（内置随机）/ custom=用我上传的（bgm_file）/ none=无配乐
    bgm_mode: str = "random"
    bgm_file: str = ""
    bgm_volume: float = 0.15
    # 克隆音色「我的声音」：clone_voices 的 id；有值时 voice_name 被改写走 VoxCPM
    clone_voice_id: str = ""
    # 自定义音频（测试/智能体）：有值时跳过 TTS，直接用该音频
    custom_audio_file: str | None = None
    # 细剪（智能体/高级调用）：转场、字幕样式、语速，空=走默认/模板
    video_transition_mode: str | None = None
    text_fore_color: str | None = None
    font_size: int | None = None
    subtitle_position: str | None = None
    font_name: str | None = None
    subtitle_highlight_style: str | None = None
    voice_rate: float | None = None
    paid_quote_id: str = ""
    confirm_paid_generation: bool = False
    ai_resolution: str = "768P"


class TaskPatchRequest(BaseModel):
    title: str | None = None
    video_subject: str | None = None


class MaterialAddRequest(BaseModel):
    file_path: str
    name: str = ""
    merchant_profile_id: str | None = None
    tags: list[str] = Field(default_factory=list)


class WorkUpsertRequest(BaseModel):
    id: str | None = None
    title: str = ""
    cover_path: str = ""
    video_path: str = ""
    task_id: str = ""
    merchant_profile_id: str | None = None


class WorkRenameRequest(BaseModel):
    title: str


class ShopCreateRequest(BaseModel):
    name: str
    industry: str = ""
    city: str = ""
    main_business: str = ""
    target_customer: str = ""
    selling_points: list[str] = Field(default_factory=list)
    brand_tone: str = ""
    default_cta: str = ""
    contact: str = ""


class ShopUpdateRequest(BaseModel):
    name: str | None = None
    industry: str | None = None
    city: str | None = None
    main_business: str | None = None
    target_customer: str | None = None
    selling_points: list[str] | None = None
    brand_tone: str | None = None
    default_cta: str | None = None
    contact: str | None = None


class ScriptWriteRequest(BaseModel):
    subject: str
    tone_preset: str = ""
    tone_custom_text: str = ""
    merchant_profile_id: str | None = None
    paragraph_number: int = 1
    fast: bool = True


class PlanRequest(BaseModel):
    subject: str
    tone_preset: str = ""
    tone_custom_text: str = ""
    packaging_id: str = ""
    has_local_materials: bool = False
    merchant_profile_id: str | None = None
    # 终稿文案（第 4 步提交时传）：有则跳过文案生成，直接基于此生成导演方案
    script: str = ""


class ScriptPolishRequest(BaseModel):
    subject: str = ""
    script: str
    fast: bool = True


class PageData(BaseModel):
    items: list[Any]
    total: int
    page: int
    page_size: int
