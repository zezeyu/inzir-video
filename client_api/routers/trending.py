"""创作参考 API：生成多角度参考→选卡片→AI 改写→交接给做视频页。

复用引擎 app/services/trending.py（fetch_trending_posts / rewrite_trending_posts），
不改引擎。前端做成独立页面（产品拍板：不进做视频页）。
"""

from __future__ import annotations

from time import perf_counter

from fastapi import APIRouter
from loguru import logger
from pydantic import BaseModel, Field

from app.services import llm
from app.services import trending as trending_service
from app.config import config

from ..errors import BAD_PARAM, BizError, ok

router = APIRouter(prefix="/trending", tags=["trending"])


class FetchRequest(BaseModel):
    keyword: str = Field("", max_length=50)
    count: int = Field(6, ge=3, le=10)
    exclude_titles: list[str] = Field(default_factory=list, max_length=20)


def _interactive_config() -> dict:
    overlay = dict(config.app)
    overlay["llm_interactive_timeout_seconds"] = 20
    return overlay


class RewriteRequest(BaseModel):
    keyword: str = Field("", max_length=50)
    posts: list[dict] = Field(default_factory=list)


@router.post("/fetch", summary="生成创意参考")
def fetch_posts(body: FetchRequest) -> dict:
    """输入关键词，AI 归纳不同角度的创意卡片。"""
    keyword = (body.keyword or "").strip()
    if not keyword:
        raise BAD_PARAM("先输入一个关键词，比如你卖什么")
    if not llm.ordered_llm_provider_ids():
        raise BizError(50001, "还没配置 AI 服务口令，去设置页配好再试", 400)
    started = perf_counter()
    try:
        posts = trending_service.fetch_trending_posts(
            keyword=keyword,
            count=body.count,
            exclude_titles=body.exclude_titles,
            app_config=_interactive_config(),
        )
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api trending fetch failed: {exc}")
        raise BizError(50003, "创意参考没写出来，检查网络后重试", 500)
    if not posts:
        raise BizError(50003, "这次没写出合适的参考，换个关键词试试", 500)
    logger.info(f"client_api trending/fetch complete: elapsed={perf_counter() - started:.2f}s")
    return ok({"posts": posts})


@router.post("/rewrite", summary="AI 改写选中创意参考")
def rewrite_posts(body: RewriteRequest) -> dict:
    """把挑中的创意卡片改写成自己店的文案。"""
    keyword = (body.keyword or "").strip()
    posts = [p for p in (body.posts or []) if isinstance(p, dict)]
    if not keyword:
        raise BAD_PARAM("先输入一个关键词")
    if not posts:
        raise BAD_PARAM("先挑至少一条参考再改写")
    if not llm.ordered_llm_provider_ids():
        raise BizError(50001, "还没配置 AI 服务口令，去设置页配好再试", 400)
    started = perf_counter()
    try:
        script = trending_service.rewrite_trending_posts(
            posts=posts,
            keyword=keyword,
            app_config=_interactive_config(),
        )
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api trending rewrite failed: {exc}")
        raise BizError(50003, "改写失败，稍后重试", 500)
    if not (script or "").strip():
        raise BizError(50003, "改写没出结果，换几条参考试试", 500)
    logger.info(f"client_api trending/rewrite complete: elapsed={perf_counter() - started:.2f}s")
    return ok({"script": script})
