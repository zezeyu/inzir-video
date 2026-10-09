"""一键追爆款 API：抓爆款→选卡片→AI 改写→交接给做视频页。

复用引擎 app/services/trending.py（fetch_trending_posts / rewrite_trending_posts），
不改引擎。前端做成独立页面（产品拍板：不进做视频页）。
"""

from __future__ import annotations

from fastapi import APIRouter
from loguru import logger
from pydantic import BaseModel, Field

from app.config import config
from app.services import trending as trending_service

from ..errors import BAD_PARAM, BizError, ok

router = APIRouter(prefix="/trending", tags=["trending"])


class FetchRequest(BaseModel):
    keyword: str = Field("", max_length=50)
    count: int = Field(6, ge=3, le=10)


class RewriteRequest(BaseModel):
    keyword: str = Field("", max_length=50)
    posts: list[dict] = Field(default_factory=list)


@router.post("/fetch", summary="抓取同行爆款")
def fetch_posts(body: FetchRequest) -> dict:
    """输入关键词，AI 找同行爆款参照卡片。"""
    keyword = (body.keyword or "").strip()
    if not keyword:
        raise BAD_PARAM("先输入一个关键词，比如你卖什么")
    # 预检：没配 LLM 口令直接拦
    from app.models.llm_provider import get_llm_provider

    provider_id = str(config.app.get("llm_provider", "") or "moonshot").strip()
    try:
        provider = get_llm_provider(provider_id)
        api_key = str(config.app.get(provider.config_key("api_key"), "") or "").strip()
        if provider.requires_api_key and not api_key:
            raise BizError(50001, "还没配置 AI 服务口令，去设置页配好再试", 400)
    except BizError:
        raise
    except Exception:
        pass
    try:
        posts = trending_service.fetch_trending_posts(
            keyword=keyword,
            count=body.count,
        )
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api trending fetch failed: {exc}")
        raise BizError(50003, "爆款没抓到，检查网络后重试", 500)
    if not posts:
        raise BizError(50003, "这次没抓到爆款，换个关键词试试", 500)
    return ok({"posts": posts})


@router.post("/rewrite", summary="AI 改写选中爆款")
def rewrite_posts(body: RewriteRequest) -> dict:
    """把挑中的爆款卡片改写成自己店的文案。"""
    keyword = (body.keyword or "").strip()
    posts = [p for p in (body.posts or []) if isinstance(p, dict)]
    if not keyword:
        raise BAD_PARAM("先输入一个关键词")
    if not posts:
        raise BAD_PARAM("先挑至少一条爆款再改写")
    # 预检：没配 LLM 口令直接拦
    from app.models.llm_provider import get_llm_provider

    provider_id = str(config.app.get("llm_provider", "") or "moonshot").strip()
    try:
        provider = get_llm_provider(provider_id)
        api_key = str(config.app.get(provider.config_key("api_key"), "") or "").strip()
        if provider.requires_api_key and not api_key:
            raise BizError(50001, "还没配置 AI 服务口令，去设置页配好再试", 400)
    except BizError:
        raise
    except Exception:
        pass
    try:
        script = trending_service.rewrite_trending_posts(
            posts=posts,
            keyword=keyword,
        )
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api trending rewrite failed: {exc}")
        raise BizError(50003, "改写失败，稍后重试", 500)
    if not (script or "").strip():
        raise BizError(50003, "改写没出结果，换几条爆款试试", 500)
    return ok({"script": script})
