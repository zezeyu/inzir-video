"""写文案 / 导演方案：调引擎真实函数（快档走 llm_fast_model_name 通道）。"""

from __future__ import annotations

from fastapi import APIRouter
from loguru import logger

from app.config import config
from app.services import director, llm

from .. import engine
from ..errors import BAD_PARAM, BizError, ok
from ..schemas import PlanRequest, ScriptWriteRequest

router = APIRouter(prefix="/script", tags=["script"])


def _fast_app_config():
    """快档配置叠加：只读公开接口，不改引擎。"""
    overlay = dict(config.app)
    fast_model = llm.fast_model_override()
    if fast_model:
        try:
            provider_id = str(
                config.app.get("llm_provider", llm.DEFAULT_LLM_PROVIDER_ID)
            ).lower()
            provider = llm.get_llm_provider(provider_id)
            if provider is not None:
                overlay[provider.config_key("model_name")] = fast_model
        except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
            logger.warning(f"client_api fast model overlay skipped: {exc}")
    return overlay


def _tone_text(preset: str, custom_text: str) -> str:
    return engine.tone_fragment(preset, custom_text)


@router.post("/write", summary="AI 写文案")
def write_script(body: ScriptWriteRequest) -> dict:
    subject = (body.subject or "").strip()
    if not subject:
        raise BAD_PARAM("先说一句想做什么视频吧")
    anchor = engine._merchant_anchor_text(body.merchant_profile_id)
    full_subject = f"{subject}（{anchor}；文案必须围绕本店的生意讲）" if anchor else subject
    try:
        script = llm.generate_script(
            video_subject=full_subject,
            paragraph_number=max(1, int(body.paragraph_number or 1)),
            video_script_prompt=_tone_text(body.tone_preset, body.tone_custom_text),
            app_config=_fast_app_config() if body.fast else None,
        )
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api write script failed: {exc}")
        raise BizError(50002, "文案没写出来，请检查网络后重试", 500)
    if not (script or "").strip():
        raise BizError(50002, "文案没写出来，请换个说法重试", 500)
    return ok({"script": script})


@router.post("/plan", summary="导演方案（标题+文案+逐句剪辑指导）")
def make_plan(body: PlanRequest) -> dict:
    subject = (body.subject or "").strip()
    if not subject:
        raise BAD_PARAM("先说一句想做什么视频吧")
    anchor = engine._merchant_anchor_text(body.merchant_profile_id)
    full_subject = f"{subject}（{anchor}；文案必须围绕本店的生意讲）" if anchor else subject
    fast_model = llm.fast_model_override()
    llm_fn = None
    if fast_model:
        llm_fn = lambda prompt: llm._generate_response(
            prompt, model_override=fast_model
        )
    try:
        plan = director.generate_director_plan(
            full_subject,
            merchant_text=anchor,
            tone=_tone_text(body.tone_preset, body.tone_custom_text),
            packaging_id=(body.packaging_id or "").strip(),
            has_local_materials=bool(body.has_local_materials),
            llm_fn=llm_fn,
        )
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api director plan failed: {exc}")
        plan = None
    if plan is None:
        # 降级：只出文案（照抄 webui _quick_generate_plan_draft 的降级语义）
        try:
            script = llm.generate_script(
                video_subject=full_subject,
                video_script_prompt=_tone_text(body.tone_preset, body.tone_custom_text),
                app_config=_fast_app_config(),
            )
        except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
            logger.exception(f"client_api plan fallback failed: {exc}")
            raise BizError(50002, "文案没写出来，请检查网络后重试", 500)
        return ok({"script": script, "plan": None, "fallback": True})
    return ok(
        {
            "script": director.plan_to_script(plan),
            "plan": plan.to_dict(),
            "fallback": False,
        }
    )
