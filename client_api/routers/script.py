"""写文案 / 导演方案：调引擎真实函数（快档走 llm_fast_model_name 通道）。"""

from __future__ import annotations

from time import perf_counter

from fastapi import APIRouter
from loguru import logger

from app.config import config
from app.services import director, llm

from .. import engine
from ..errors import BAD_PARAM, BizError, ok
from ..schemas import PlanRequest, ScriptPolishRequest, ScriptWriteRequest

router = APIRouter(prefix="/script", tags=["script"])


def _fast_app_config():
    """快档配置叠加：只读公开接口，不改引擎。"""
    overlay = dict(config.app)
    # 做视频页需要快速反馈；每家服务最多等待 20 秒，用户保存的尝试顺序不变。
    overlay["llm_interactive_timeout_seconds"] = 20
    overlay["llm_interactive_single_attempt"] = True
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
    # 只要有一项已绑定服务即可写稿，实际调用按用户顺序逐个尝试。
    providers = llm.ordered_llm_provider_ids()
    if not providers:
        raise BizError(50001, "还没配置 AI 服务口令，去设置页配好再试", 400)
    provider_id = providers[0]
    anchor = engine._merchant_anchor_text(body.merchant_profile_id)
    full_subject = f"{subject}（{anchor}；文案必须围绕本店的生意讲）" if anchor else subject
    started = perf_counter()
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
    logger.info(
        f"client_api script/write complete: elapsed={perf_counter() - started:.2f}s "
        f"provider={provider_id} fast={bool(body.fast)}"
    )
    return ok({"script": script})


@router.post("/polish", summary="AI 优化文案（润色一版）")
def polish_script(body: ScriptPolishRequest) -> dict:
    """对已有文案做一遍 AI 润色：去 AI 腔、口语化，不断句意。

    直接复用引擎 llm.polish_script（任务管线里"精写"用的就是它），不改引擎。
    前端拿回 polished 后替换文案框；提交任务时 sync_plan_sentences 会把
    导演方案的句子同步成润色后的版本，画面指导尽量保留。
    """
    draft = (body.script or "").strip()
    if not draft:
        raise BAD_PARAM("先写点文案再优化吧")
    try:
        polished = llm.polish_script(
            video_subject=(body.subject or "").strip(),
            video_script=draft,
            app_config=_fast_app_config() if body.fast else None,
        )
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api polish script failed: {exc}")
        raise BizError(50002, "优化失败，请稍后重试", 500)
    if not (polished or "").strip():
        raise BizError(50002, "优化没出结果，保留原稿吧", 500)
    return ok({"script": polished})


@router.post("/plan", summary="导演方案（标题+文案+逐句剪辑指导）")
def make_plan(body: PlanRequest) -> dict:
    subject = (body.subject or "").strip()
    if not subject:
        raise BAD_PARAM("先说一句想做什么视频吧")
    if not llm.ordered_llm_provider_ids():
        raise BizError(50001, "还没配置 AI 服务口令，去设置页配好再试", 400)
    anchor = engine._merchant_anchor_text(body.merchant_profile_id)
    full_subject = f"{subject}（{anchor}；文案必须围绕本店的生意讲）" if anchor else subject
    fast_model = llm.fast_model_override()
    llm_fn = None
    if fast_model:
        def llm_fn(prompt):
            return llm._generate_response(prompt, model_override=fast_model)
    try:
        plan = director.generate_director_plan(
            full_subject,
            script_text=(body.script or "").strip(),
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
        # 如果用户传了终稿，直接用，不再生成
        if (body.script or "").strip():
            return ok({"script": body.script.strip(), "plan": None, "fallback": True})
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
    plan_dict = plan.to_dict()
    # 用户传了终稿：用终稿替换方案里的文案，剪辑指导基于终稿
    final_script = (body.script or "").strip()
    if final_script:
        plan_dict["script"] = final_script
        return ok({"script": final_script, "plan": plan_dict, "fallback": False})
    return ok(
        {
            "script": director.plan_to_script(plan),
            "plan": plan_dict,
            "fallback": False,
        }
    )
