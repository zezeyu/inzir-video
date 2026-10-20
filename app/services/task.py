import json
import math
import os
import re
import time
from os import path
from pathlib import Path

from loguru import logger

from app.config import config
from app.models import const
from app.models.schema import VideoAspect, VideoConcatMode, VideoParams
from app.services import bgm as bgm_service
from app.services import director
from app.services import (
    prompt_director,
    elevenlabs_music,
    llm,
    loomloom,
    material,
    material_rescue,
    metaso_minimax,
    muapi,
    ofox,
    script_compliance,
    sonilo,
    subtitle,
    task_artifacts,
    twelvelabs,
    video,
    volcengine_seedance,
    voice,
)
from app.services import state as sm
from app.services import title_tags
from app.utils import file_security, utils


_LOOMLOOM_STATE_WRITE_ATTEMPTS = 3
_LOOMLOOM_STATE_RETRY_DELAY_SECONDS = 0.1


def _canvas_size(params) -> tuple[int, int] | None:
    """成片画布尺寸（宽, 高）；画幅非法时返回 None 交由调用方兜底。"""
    try:
        return VideoAspect(params.video_aspect).to_resolution()
    except Exception:  # noqa: BLE001
        logger.warning(f"unsupported video aspect: {params.video_aspect!r}")
        return None


def _report_stage_progress(
    task_id: str, base: float, span: float, done: int, total: int
) -> None:
    """把"第几个/共几个"的子进度折算进当前阶段的进度带并写入任务状态。

    进度带写法：``base`` 是阶段起始百分比，``span`` 是该阶段占据的百分比区间。
    子进度只在这个区间内推进，阶段真正结束时的整数进度仍由原有代码写入，
    因此不会和既有的进程序列冲突。

    附带把 ``stage_done`` / ``stage_total`` 写进任务快照，界面据此显示
    "正在准备画面素材 3/11"这类可理解的进度，而不是一个不动的百分号。
    """
    if total <= 0:
        return
    ratio = max(0.0, min(1.0, done / total))
    value = int(round(base + span * ratio))
    # 不要提前打到阶段终点：最后一步的归属由阶段结束时的既有写入决定。
    value = max(int(base), min(int(base + span - 1), value))
    try:
        sm.state.patch_task(
            task_id, progress=value, stage_done=int(done), stage_total=int(total)
        )
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"failed to report stage progress: {exc}")


# 视频配乐服务只需实现 ``is_enabled`` 和 ``generate_bgm``。供应商差异集中在
# 文件扩展名、领域异常和 WebUI 警告代码；任务编排、0 音量短路及失败降级
# 全部复用同一路径，避免后续新增供应商时维护多份相似流程。
_VIDEO_MUSIC_PROVIDERS = {
    "sonilo": {
        "service": sonilo,
        "error_type": sonilo.SoniloError,
        "suffix": ".m4a",
        "warning_code": "sonilo_bgm_failed",
        "display_name": "Sonilo",
    },
    "elevenlabs": {
        "service": elevenlabs_music,
        "error_type": elevenlabs_music.ElevenLabsMusicError,
        "suffix": ".mp3",
        "warning_code": "elevenlabs_bgm_failed",
        "display_name": "ElevenLabs",
    },
}


def _get_video_music_prompt(params: VideoParams) -> str:
    """
    读取当前视频配乐供应商实际使用的提示词。

    新任务统一使用供应商无关字段；旧 Sonilo CLI 参数和历史任务仍可能只有
    ``sonilo_bgm_prompt``，因此仅在 Sonilo 通用字段为空时读取旧字段。
    """
    prompt = str(params.video_music_prompt or "").strip()
    if params.bgm_type == "sonilo" and not prompt:
        prompt = str(params.sonilo_bgm_prompt or "").strip()
    return prompt


def is_task_busy(task: dict | None) -> bool:
    """判断任务是否仍在生成或发布，供所有删除入口复用。"""
    if not task:
        return False

    state = task.get("state")
    try:
        state = int(state)
    except (TypeError, ValueError):
        pass

    # 只有视频生成过程会继续读取任务目录。API 与 WebUI 复用同一规则。
    return state == const.TASK_STATE_PROCESSING


def _mark_task_failed(
    task_id: str,
    stage: str,
    error: str,
    details: dict | None = None,
) -> dict:
    """记录结构化失败信息，并保留任务失败前已经到达的进度。"""
    existing_task = None
    try:
        existing_task = sm.state.get_task(task_id)
    except Exception as exc:
        logger.warning(f"failed to read task state before failure update: {exc}")

    # 具体服务函数通常比编排层拥有更准确的错误原因。后续的空结果检查
    # 不能再用通用文案覆盖它，否则 API 调用方仍然只能看到模糊信息。
    if (
        existing_task
        and existing_task.get("state") == const.TASK_STATE_FAILED
        and existing_task.get("error")
    ):
        return existing_task

    message = str(error or "unknown task error").strip()
    progress = int((existing_task or {}).get("progress", 0) or 0)
    logger.error(f"task failed, task_id: {task_id}, stage: {stage}, error: {message}")
    failure = {
        "task_id": task_id,
        "state": const.TASK_STATE_FAILED,
        "progress": progress,
        "failed_stage": stage,
        "error": message,
    }
    # 某些外部任务已经创建了可用于恢复或排障的远端 ID。失败状态需要保留
    # 这些非敏感字段，但不能允许调用方覆盖统一的状态、进度和错误结构。
    failure_details = {
        key: value for key, value in dict(details or {}).items() if key not in failure
    }
    failure.update(failure_details)
    sm.state.update_task(
        task_id,
        state=failure["state"],
        progress=failure["progress"],
        failed_stage=failure["failed_stage"],
        error=failure["error"],
        **failure_details,
    )
    # 失败阶段与原因同步写入任务清单，进程重启后任务中心仍能展示
    # 可执行提示并提供重试入口。清单写入失败不影响任务状态。
    task_artifacts.patch_script_data(
        task_id,
        failed_stage=failure["failed_stage"],
        error=failure["error"],
    )
    return failure


# P1 文案变体的进程内暂存：generate_script 步骤选定的钩子/结构要随成片写进
# 作品参数快照（VideoParams 不承载该字段），下一条视频的历史去重才有依据。
# key 为 task_id；任务收口（_record_completed_works）时取出，异常路径靠字典
# 语义自然覆盖，不做清理也不会跨任务泄漏。
_TASK_SCRIPT_META: dict[str, dict] = {}


def _first_script_sentence(script: str, limit: int = 40) -> str:
    """取文案第一句（去停顿标记），用于历史去重的「开头句换新」。"""
    text = utils.remove_pause_tags(str(script or "").strip())
    if not text:
        return ""
    first = re.split(r"[。！？!?\n]+", text, maxsplit=1)[0].strip()
    return first[:limit]


def _collect_recent_script_history(params) -> tuple[list[str], list[str]]:
    """从本地作品库取这家店最近成片用过的钩子手法与开头句。

    best-effort：作品库不可用（如数据库损坏）时返回空，退化为 P0 行为。
    没绑定商家档案时取全店最近作品（单商家用户仍然是「自己和自己去重」）。
    """
    profile_id = str(getattr(params, "merchant_profile_id", "") or "").strip()
    try:
        from app.services import local_library

        works = local_library.LocalLibrary().list_local_works(
            merchant_profile_id=profile_id or None
        )
    except Exception as exc:
        logger.debug(f"script history unavailable, skip dedup: {exc}")
        return [], []

    used_hooks: list[str] = []
    openings: list[str] = []
    for work in works[:5]:
        meta = work.params.get("script_meta") if isinstance(work.params, dict) else None
        if isinstance(meta, dict):
            hook = str(meta.get("hook_name") or "").strip()
            if hook and hook not in used_hooks:
                used_hooks.append(hook)
        opening = _first_script_sentence(work.script)
        if opening and opening not in openings:
            openings.append(opening)
    return used_hooks, openings


def _merchant_profile_text(params) -> str:
    """拼一段「行业 + 主营 + 客群 + 主题」文本，供行业推断与结构匹配。"""
    subject = str(getattr(params, "video_subject", "") or "")
    profile_id = str(getattr(params, "merchant_profile_id", "") or "").strip()
    if not profile_id:
        return subject
    try:
        from app.services import local_library

        profile = local_library.LocalLibrary().get_merchant_profile(profile_id)
    except Exception:
        profile = None
    if profile is None:
        return subject
    return " ".join(
        filter(
            None,
            [profile.industry, profile.main_business, profile.target_customer, subject],
        )
    )


def _build_script_variation_inputs(params) -> tuple[str, str, str, dict]:
    """P1 文案变体：组装「钩子 + 爆款结构参照 + 换新要求 + 元数据」。

    - 结构库：按商家档案/主题推断行业抽一条人工拆解的结构做参照；用户
      粘贴了追爆款参照时让位（同一生成只注入一个参照，避免结构打架）。
    - 历史去重：最近成片用过的钩子手法与开头句，明确要求本次换掉。
    - 全部 best-effort，失败退化为 P0 行为（纯随机钩子）。
    """
    viral_reference = str(getattr(params, "viral_reference", "") or "").strip()
    used_hooks, openings = _collect_recent_script_history(params)

    hook_style = ""
    structure_reference = ""
    structure_meta: dict = {}

    if not viral_reference:
        try:
            from app.services import industry_inference, viral_structures

            profile_text = _merchant_profile_text(params)
            template_id = industry_inference.infer_industry_template(profile_text)
            structure = viral_structures.pick_structure(
                template_id,
                extra_text=profile_text,
                exclude_hook_names=used_hooks,
            )
            if structure is not None:
                structure_reference = viral_structures.format_structure_reference(
                    structure
                )
                # 结构自带钩子手法，与结构保持一致，避免提示词里两个
                # 「开头怎么写」的指令打架。
                hook_style = llm.script_hook_style_by_name(structure.hook_name)
                structure_meta = {"structure_id": structure.id}
        except Exception as exc:
            logger.debug(f"viral structure pick failed, fallback to default: {exc}")

    # 追爆款参照时（或没抽到结构时）钩子仍要避开最近用过的。
    if not hook_style and used_hooks:
        hook_style = llm.pick_script_hook_style(exclude_names=used_hooks)

    dedup_parts = []
    if used_hooks:
        dedup_parts.append("用过的开头钩子手法：" + "、".join(used_hooks))
    if openings:
        dedup_parts.append(
            "用过的开头句：" + "；".join(f"「{o}」" for o in openings[:5])
        )
    dedup_context = "\n".join(dedup_parts)

    hook_name = hook_style.split("：", 1)[0] if hook_style else ""
    if structure_meta or hook_name:
        structure_meta.setdefault("structure_id", "")
        structure_meta["hook_name"] = hook_name
    return hook_style, structure_reference, dedup_context, structure_meta


def collect_selected_local_materials(paths, max_count: int = 12) -> list:
    """把用户挑选的本地素材路径转成任务素材列表（上限截断）。

    四步流程第一步「选素材」的落参逻辑放在服务层：WebUI 一键提交与
    未来 API 共用，测试不依赖 Streamlit 运行时。
    """
    from app.models.schema import MaterialInfo

    clean = [str(p) for p in (paths or []) if str(p).strip()]
    return [MaterialInfo(provider="local", url=p) for p in clean[:max_count]]


def _build_materials_brief(params) -> str:
    """把用户挑选的本地素材整理成文案提示词里的「真实画面清单」。

    文件名/标签是老板自己存的业务词（如「水电改造.mp4」「贴砖工艺.jpg」），
    比任何关键词推断都可靠。只收本地素材；网络素材由文案主题另行覆盖。
    失败时返回空串——素材清单是增强信息，不能让它挡住文案生成。
    """
    try:
        materials = getattr(params, "video_materials", None) or []
        seen_names: list[str] = []
        for material in materials:
            try:
                url = str(getattr(material, "url", "") or "")
                provider = str(getattr(material, "provider", "") or "")
            except Exception:
                continue
            if provider != "local" or not url:
                continue
            stem = Path(url).stem
            # 去掉 UUID 存储名（纯十六进制长串）和常见分隔符，还原业务词。
            if re.fullmatch(r"(material-)?[0-9a-f]{16,}", stem or ""):
                continue
            name = re.sub(r"[_\-]+", " ", stem).strip()
            if name and name not in seen_names:
                seen_names.append(name)
        return "、".join(seen_names[:24])
    except Exception as exc:
        logger.debug(f"materials brief build failed: {exc}")
        return ""


def _script_subject_anchor(params) -> str:
    """主题 + 商家锚点：宽泛主题必须锁在自家生意上。

    文案生成此前只拿到主题四个字（如"知识科普"），模型会自由挑题材
    （实测写成儿童电路实验，而这家店是汽车托运）——文案与生意脱节，
    成片必然门不对题。把行业/主营/客群拼进主题锚点：
    "知识科普"×汽车托运店 = 汽车托运知识科普。
    """
    subject = str(getattr(params, "video_subject", "") or "").strip()
    profile_id = str(getattr(params, "merchant_profile_id", "") or "").strip()
    if not profile_id:
        return subject
    try:
        from app.services import local_library

        profile = local_library.LocalLibrary().get_merchant_profile(profile_id)
    except Exception:
        profile = None
    if profile is None:
        return subject
    store = "，".join(
        bit
        for bit in (profile.industry, profile.main_business, profile.target_customer)
        if bit
    )
    if not store:
        return subject
    if not subject:
        return store
    return f"{subject}（本店是{store}；文案必须围绕本店的生意讲）"


_SRT_TIMELINE = re.compile(
    r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)"
)


def _parse_srt_blocks(srt_text: str) -> list[tuple[str, float, float]]:
    """SRT → [(块文本, 开始秒, 结束秒)]，容错解析（坏块跳过）。"""
    blocks: list[tuple[str, float, float]] = []
    lines = str(srt_text or "").splitlines()
    index = 0
    while index < len(lines):
        match = _SRT_TIMELINE.search(lines[index])
        if not match:
            index += 1
            continue
        nums = [int(part) for part in match.groups()]
        start = nums[0] * 3600 + nums[1] * 60 + nums[2] + nums[3] / 1000.0
        end = nums[4] * 3600 + nums[5] * 60 + nums[6] + nums[7] / 1000.0
        index += 1
        text_parts: list[str] = []
        while index < len(lines) and lines[index].strip():
            text_parts.append(lines[index].strip())
            index += 1
        text = " ".join(text_parts)
        if text and end > start:
            blocks.append((text, start, end))
    return blocks


def _sentence_durations_from_srt(task_id: str, plan) -> list[float]:
    """字幕块时长按句归并（块=句的一段，TTS 按呼吸切；逐词模式同样适用）。

    按字符量把顺序块累加归句；句尾对不齐（块不够）返回空——对不齐就不猜。
    """
    srt_path = path.join(utils.task_dir(task_id), "subtitle.srt")
    try:
        with open(srt_path, encoding="utf-8") as handle:
            blocks = _parse_srt_blocks(handle.read())
    except OSError:
        return []
    if not blocks:
        return []
    sentences = [
        re.sub(r"[\s，。！？、；：,.!?;:]+", "", sentence.text)
        for sentence in plan.sentences
    ]
    durations: list[float] = []
    block_index = 0
    for sentence in sentences:
        need = max(1, len(sentence))
        acc_chars = 0
        acc_seconds = 0.0
        while block_index < len(blocks) and acc_chars < need:
            text, start, end = blocks[block_index]
            acc_chars += len(re.sub(r"[\s，。！？、；：,.!?;:]+", "", text))
            acc_seconds += max(0.0, end - start)
            block_index += 1
        if acc_seconds <= 0:
            return []
        durations.append(acc_seconds)
    return durations


def _term_durations_for(task_id: str, params, video_terms) -> list[float] | None:
    """逐词目标时长：方案逐句对位配音真句长；对不齐返回 None（统一时长）。

    只有方案（导演 JSON）能把词和句一一对上——词=方案 visual、句=方案
    sentence；非方案路径的搜索词与句子没有对位关系，不猜。
    """
    plan_data = getattr(params, "director_plan", None) or {}
    if not plan_data:
        return None
    plan = director.DirectorPlan.from_dict(plan_data)
    sentence_durations = _sentence_durations_from_srt(task_id, plan)
    if not sentence_durations:
        return None
    by_id = {sentence.id: index for index, sentence in enumerate(plan.sentences)}
    durations: list[float] = []
    for visual in plan.visuals:
        index = by_id.get(visual.sentence_id)
        if index is None or index >= len(sentence_durations):
            return None
        durations.append(sentence_durations[index])
    if len(durations) != len(video_terms):
        return None
    return durations


def generate_script(task_id, params):
    logger.info("\n\n## generating video script")
    video_script = params.video_script.strip()
    if not video_script:
        # 剪辑指导方案（内部合同）：确认页没改文案时，口播全文直接取方案，
        # 不再单独跑一次文案生成——方案一次调用已含文案 + 逐句剪辑指导。
        plan_data = getattr(params, "director_plan", None) or {}
        if plan_data:
            from app.services import director

            video_script = director.plan_to_script(
                director.DirectorPlan.from_dict(plan_data)
            )
            if video_script:
                logger.info("video script taken from director plan")
    if not video_script:
        # P1：自动文案带上「爆款结构参照 + 历史去重」，同一家店连着生成
        # 也不再听到同一个开头。用户手填文案不经过这里，行为不变。
        hook_style, structure_reference, dedup_context, script_meta = (
            _build_script_variation_inputs(params)
        )
        if script_meta:
            _TASK_SCRIPT_META[task_id] = script_meta
        script_prompt = params.video_script_prompt
        template_id = str(getattr(params, "packaging_template", "") or "")
        if template_id in ("logistics_route", "logistics_yellow_blue"):
            style_intro = (
                "黄蓝撞色模板：适用于任何行业，内容紧扣用户主题。"
                if template_id == "logistics_yellow_blue" else
                "物流实拍模板：内容紧扣真实运输服务。"
            )
            script_prompt = (
                f"{script_prompt}\n"
                f"{style_intro}上方已有两排固定标题，口播每小句只讲一个意思，"
                "建议每句6到10个汉字、最长16个，用逗号或句号按停顿断开；"
                "底部字幕通常一排、最多两排。只写商家档案有据可查的"
                "店名、路线、报价和电话；没有就省略。不要写点赞、关注、收藏、私信等引导。"
            ).strip()
        video_script = llm.generate_script(
            video_subject=_script_subject_anchor(params),
            language=params.video_language,
            paragraph_number=params.paragraph_number,
            video_script_prompt=script_prompt,
            custom_system_prompt=params.custom_system_prompt,
            viral_reference=getattr(params, "viral_reference", ""),
            hook_style=hook_style,
            structure_reference=structure_reference,
            dedup_context=dedup_context,
            materials_brief=_build_materials_brief(params),
        )
    else:
        logger.debug(f"video script: \n{video_script}")

    if not video_script:
        _mark_task_failed(task_id, "script", "failed to generate video script")
        return None

    return video_script


def polish_script(task_id, params, video_script):
    """精写第二遍：把生成的初稿打磨成去 AI 化的逐字口播稿。

    params.polish_script 关闭时直接返回初稿（保持原有行为）。精写失败时
    也返回初稿——精写是增强步骤，不能把一次成功的脚本生成变成失败任务。
    """
    if not params.polish_script or not video_script:
        return video_script
    logger.info("\n\n## polishing video script")
    sm.state.update_task(
        task_id,
        state=const.TASK_STATE_PROCESSING,
        progress=8,
        current_stage="polish",
    )
    polished = llm.polish_script(
        video_subject=params.video_subject,
        video_script=video_script,
        language=params.video_language,
    )
    if polished:
        return polished
    logger.warning("script polish returned empty, keeping the draft as-is")
    return video_script


def apply_script_compliance(task_id, params, video_script):
    """P3 合规 pass：自动生成的文案在成片前过一遍违禁词改写。

    只处理「自动生成的文案」（``params.video_script`` 为空时由模型产出的
    那份）：用户手填的文案已在提交层预检过（WebUI auto_rewrite），这里
    再改写会变成强制拦截，违背"最终决定权在用户"。
    改写详情写进任务快照（compliance_changes），结果区角标据此展示。
    """
    if not video_script or str(params.video_script or "").strip():
        return video_script
    new_script, changes = script_compliance.auto_rewrite(video_script)
    if not changes or new_script == video_script:
        return video_script
    logger.info(
        f"script compliance: auto-rewritten {len(changes)} phrase(s), "
        f"task_id={task_id}"
    )
    try:
        sm.state.patch_task(task_id, compliance_changes=changes)
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"failed to record compliance changes: {exc}")
    return new_script


def generate_terms(task_id, params, video_script):
    logger.info("\n\n## generating video terms")
    video_terms = params.video_terms
    plan_data = getattr(params, "director_plan", None) or {}
    plan = director.DirectorPlan.from_dict(plan_data) if plan_data else None
    if not video_terms and plan is not None:
        # 方案的逐句画面词（按叙述顺序）：库存搜索直接用，不再让 LLM 重猜
        # ——导演当时按句给的画面意象就是最准的搜索词。
        video_terms = director.plan_to_search_terms(plan)
        if video_terms:
            logger.info(
                f"video terms taken from director plan: {len(video_terms)} terms"
            )
    if not video_terms:
        # 开启素材按文案顺序匹配后，关键词本身也必须按脚本叙事顺序生成；
        # 否则后续即使顺序下载和顺序拼接，也只能复用一组全局主题词，
        # 无法改善“后面内容的画面提前出现”的问题。
        video_terms = llm.generate_terms(
            video_subject=params.video_subject,
            video_script=utils.remove_pause_tags(video_script),
            amount=8 if params.match_materials_to_script else 5,
            match_script_order=params.match_materials_to_script,
        )
    else:
        if isinstance(video_terms, str):
            video_terms = [term.strip() for term in re.split(r"[,，]", video_terms)]
        elif isinstance(video_terms, list):
            video_terms = [term.strip() for term in video_terms]
        else:
            raise ValueError("video_terms must be a string or a list of strings.")

        logger.debug(f"video terms: {utils.to_json(video_terms)}")

    if not video_terms:
        _mark_task_failed(
            task_id,
            "terms",
            "failed to generate video search terms",
        )
        return None

    # 可选的 TwelveLabs Marengo 语义重排：未启用时返回原顺序，无任何副作用。
    # 顺序匹配模式下关键词顺序本身就是脚本叙事顺序，必须保持原样，故跳过。
    if not params.match_materials_to_script:
        video_terms = twelvelabs.rerank_terms_by_subject(
            video_subject=params.video_subject,
            search_terms=video_terms,
        )

    # 全 AI 广告（PRD 4.2.2）：文生视频源 + 风格包时，用提示词导演的逐句
    # 镜头提示词（句意 + 运镜 + 风格锚点）替换搜索词——画面风格从模板转移到
    # 提示词。style_pack_id 缺省为空走旧路径（历史任务与 API 零破坏）；
    # 只对生成源生效，库存素材搜索塞风格词反而搜不准。
    style_pack_id = str(getattr(params, "style_pack_id", "") or "")
    if (
        style_pack_id
        and str(params.video_source or "") in prompt_director.GENERATIVE_VIDEO_SOURCES
    ):
        scene_shots = prompt_director.build_scene_shots(
            utils.remove_pause_tags(video_script) if video_script else params.video_subject,
            subject=params.video_subject,
            style_pack_id=style_pack_id,
            creative_mode_id=getattr(params, "creative_mode_id", "") or "",
            visual_guides=director.plan_visual_guides(plan) if plan else None,
        )
        director_terms = prompt_director.prompts_for_terms(scene_shots)
        if director_terms:
            logger.info(
                f"prompt director wrote {len(director_terms)} scene prompts "
                f"(style_pack={style_pack_id}, source={params.video_source})"
            )
            video_terms = director_terms

    return video_terms


def _paid_shot_budget_error(params, video_terms, audio_duration: float | None = None) -> str:
    """确认后的镜头数与时长不得在真正下单前扩大。"""
    limit = getattr(params, "paid_max_shots", None)
    if limit is None:
        return ""
    if len(video_terms) > limit:
        return "最终文案增加了镜头，请重新查看费用后再生成"
    if audio_duration is not None and audio_duration > limit * 15:
        return "配音时长超出已确认的画面用量，请缩短文案后重新报价"
    return ""


def save_script_data(task_id, video_script, video_terms, params):
    script_data = {
        "script": video_script,
        "search_terms": video_terms,
        "params": params,
    }
    task_artifacts.write_script_data(task_id, script_data)


def _record_completed_works(
    task_id,
    params,
    video_script,
    video_terms,
    video_versions,
    social_metadata=None,
):
    """把成功版本写入本地作品库。

    作品库属于客户端业务层，登记失败只记录警告，绝不影响已经完成的
    视频任务状态和产物返回。没有任何可入库版本时不会打开业务数据库。
    """
    try:
        from app.services import local_library

        local_library.record_generated_works(
            task_id=task_id,
            params=params,
            script=video_script,
            video_terms=video_terms,
            video_versions=video_versions,
            social_metadata=social_metadata,
            # P1 历史去重：把本次文案选定的钩子/结构随作品快照落库，下一条
            # 视频生成时据此「换掉」。取出即清理，任务重跑会写入新值。
            script_meta=_TASK_SCRIPT_META.pop(task_id, None),
        )
    except Exception as exc:
        logger.warning(
            "failed to record generated works: "
            f"task_id={task_id}, error={type(exc).__name__}, detail={exc}"
        )


def resolve_custom_audio_file(
    task_id: str,
    custom_audio_file: str | None,
    *,
    allow_server_file_input: bool = False,
) -> str:
    requested_file = (custom_audio_file or "").strip()
    if not requested_file:
        return ""

    task_dir = utils.task_dir(task_id)
    try:
        return file_security.resolve_path_within_directory(
            task_dir,
            requested_file,
        )
    except ValueError as exc:
        task_dir_error = exc

    # A missing path that otherwise stays inside the task directory is safe to
    # report precisely. Paths outside that boundary use the same generic error
    # regardless of whether they exist, so callers cannot probe the host filesystem.
    if str(task_dir_error) == "file does not exist":
        raise task_dir_error

    # HTTP requests and other untrusted callers must never turn a submitted path
    # into a server-side file read. WebUI uploads already live in the task directory;
    # only the local CLI explicitly opts into resolving files elsewhere on the host.
    if not allow_server_file_input:
        raise ValueError(
            "custom audio file must be stored within the current task directory"
        ) from task_dir_error

    server_audio_file = path.realpath(
        requested_file
        if path.isabs(requested_file)
        else path.join(utils.root_dir(), requested_file)
    )
    if not path.isabs(requested_file):
        project_root = path.realpath(utils.root_dir())
        try:
            if path.commonpath([project_root, server_audio_file]) != project_root:
                raise ValueError(
                    "relative custom audio paths must stay within the project directory"
                )
        except ValueError as exc:
            raise ValueError(
                "custom audio file must be task-local or an existing server-side file"
            ) from exc

    if not path.isfile(server_audio_file):
        raise ValueError(
            "custom audio file does not exist or is not a file"
        ) from task_dir_error

    return server_audio_file


def _resolve_reusable_voice_preview(
    task_id: str,
    params,
    video_script: str,
    voice_preview: dict | None,
) -> tuple[str, float, object] | None:
    """
    校验并解析 WebUI 提交的完整试听缓存。

    该载荷不是公开 API 参数，只能来自当前进程的 WebUI。即便如此，后台任务
    仍重新核对文案和全部配音参数，并限制音频位于当前任务目录；任何不一致都
    回退普通 TTS，不让过期试听污染正式成片。
    """
    if not voice_preview:
        return None

    expected_values = {
        "script": str(video_script or "").strip(),
        "voice_name": params.voice_name,
        "voice_rate": float(params.voice_rate),
        "voice_volume": float(params.voice_volume),
    }
    if not math.isclose(float(params.voice_volume), 1.0) or any(
        voice_preview.get(key) != value for key, value in expected_values.items()
    ):
        logger.info(
            f"skip stale voice preview cache, task_id: {task_id}, "
            "reason: voice parameters changed"
        )
        return None

    preview_file = path.realpath(str(voice_preview.get("audio_file") or ""))
    task_root = path.realpath(utils.task_dir(task_id))
    try:
        preview_is_task_local = path.commonpath([task_root, preview_file]) == task_root
    except ValueError:
        preview_is_task_local = False

    duration = voice_preview.get("duration")
    sub_maker = voice_preview.get("sub_maker")
    if (
        not preview_is_task_local
        or not path.isfile(preview_file)
        or not isinstance(duration, (int, float))
        or not math.isfinite(duration)
        or duration <= 0
        or sub_maker is None
    ):
        logger.warning(
            f"skip invalid voice preview cache, task_id: {task_id}, "
            f"audio_file: {preview_file or '<empty>'}"
        )
        return None

    logger.info(
        f"using full voice preview audio, task_id: {task_id}, duration: {duration:.2f}s"
    )
    return preview_file, math.ceil(duration), sub_maker


def generate_audio(
    task_id,
    params,
    video_script,
    voice_preview=None,
    *,
    allow_server_file_input: bool = False,
    voxcpm_reference_audio: bytes | None = None,
    voxcpm_prompt_audio: bytes | None = None,
    voxcpm_prompt_text: str = "",
):
    """
    Generate audio for the video script.
    If a custom audio file is provided, it will be used directly.
    There will be no subtitle maker object returned in this case.
    Otherwise, TTS will be used to generate the audio.
    Returns:
        - audio_file: path to the generated or provided audio file
        - audio_duration: duration of the audio in seconds
        - sub_maker: subtitle maker object if TTS is used, None otherwise
    """
    logger.info("\n\n## generating audio")
    # /audio 和 /subtitle 请求模型不包含 custom_audio_file，
    # 这里统一做兼容读取，避免直调接口时抛属性错误。
    requested_custom_audio_file = getattr(params, "custom_audio_file", None)
    try:
        custom_audio_file = resolve_custom_audio_file(
            task_id,
            requested_custom_audio_file,
            allow_server_file_input=allow_server_file_input,
        )
    except ValueError as exc:
        _mark_task_failed(
            task_id,
            "audio",
            f"invalid custom audio file: {exc}",
        )
        return None, None, None

    if not custom_audio_file:
        reusable_preview = _resolve_reusable_voice_preview(
            task_id,
            params,
            video_script,
            voice_preview,
        )
        if reusable_preview:
            return reusable_preview

        logger.info("no custom audio file provided, using TTS to generate audio.")
        audio_file = path.join(utils.task_dir(task_id), "audio.mp3")
        tts_kwargs = {
            "text": video_script,
            "voice_name": voice.parse_voice_name(params.voice_name),
            "voice_rate": params.voice_rate,
            "voice_file": audio_file,
        }
        if voxcpm_reference_audio is not None:
            tts_kwargs["voxcpm_reference_audio"] = voxcpm_reference_audio
        if voxcpm_prompt_audio is not None:
            tts_kwargs["voxcpm_prompt_audio"] = voxcpm_prompt_audio
            tts_kwargs["voxcpm_prompt_text"] = voxcpm_prompt_text
        sub_maker = voice.tts(**tts_kwargs)
        if sub_maker is None:
            _mark_task_failed(
                task_id,
                "audio",
                "配音失败，请检查所选音色和配音服务连接",
            )
            return None, None, None
        # Measure the real written audio_file, not sub_maker.cues[-1].end:
        # the latter is the last WORD BOUNDARY, and TTS leaves a fixed tail
        # past it (Edge TTS: ~0.88s at any length - 19% of a 7-word clip but
        # 1.4% of a 153-word one, so short scripts suffer most). The
        # under-count sizes paid generate_bgm() calls, is reported as
        # audio_duration to the API/WebUI, and under-sources
        # download_videos() material, scaled by video_count.
        file_duration = voice.get_audio_duration(audio_file)
        audio_duration = math.ceil(
            file_duration if file_duration > 0 else voice.get_audio_duration(sub_maker)
        )
        if audio_duration == 0:
            _mark_task_failed(task_id, "audio", "generated audio duration is zero")
            return None, None, None
        return audio_file, audio_duration, sub_maker
    else:
        logger.info(f"using custom audio file: {custom_audio_file}")
        audio_duration = voice.get_audio_duration(custom_audio_file)
        if audio_duration == 0:
            _mark_task_failed(
                task_id,
                "audio",
                "custom audio duration is zero",
            )
            return None, None, None
        return custom_audio_file, audio_duration, None


def generate_subtitle(task_id, params, video_script, sub_maker, audio_file):
    """
    Generate subtitle for the video script.
    If subtitle generation is disabled or no subtitle maker is provided, it will return an empty string.
    Otherwise, it will generate the subtitle using the specified provider.
    Returns:
        - subtitle_path: path to the generated subtitle file
    """
    logger.info("\n\n## generating subtitle")
    if not params.subtitle_enabled:
        return ""

    subtitle_path = path.join(utils.task_dir(task_id), "subtitle.srt")
    subtitle_provider = config.app.get("subtitle_provider", "edge").strip().lower()
    logger.info(f"\n\n## generating subtitle, provider: {subtitle_provider}")

    if not subtitle_provider:
        logger.info("subtitle provider is empty, skip subtitle generation")
        return ""

    if sub_maker is None and subtitle_provider != "whisper":
        # 自定义音频不会经过 TTS，因此没有 Edge/Azure 等 TTS 返回的
        # sub_maker 时间轴。只有 Whisper 可以直接从音频文件转写字幕；
        # 其他字幕提供方继续保持原有行为，避免生成错误的空时间轴。
        logger.warning(
            "subtitle maker is missing, skip subtitle generation for provider: "
            f"{subtitle_provider}"
        )
        return ""

    is_word_level = getattr(params, "subtitle_display_mode", "sentence") == "word_by_word"

    if subtitle_provider == "edge":
        voice.create_subtitle(
            text=video_script,
            sub_maker=sub_maker,
            subtitle_file=subtitle_path,
            word_level=is_word_level,
        )
        if not os.path.exists(subtitle_path):
            # Edge 字幕偶尔会因为时间轴与文案无法匹配而没有产出文件。这里不能
            # 自动切换到 Whisper，否则首次失败会在用户不知情的情况下下载数 GB
            # 的模型。只有显式配置 Whisper 时才允许加载模型，Edge 失败则保留
            # 无字幕视频并记录原因，避免意外的网络和磁盘开销。
            logger.warning(
                "edge subtitle generation did not produce a subtitle file; "
                "skip subtitles without falling back to whisper"
            )
            return ""

    if subtitle_provider == "whisper":
        subtitle.create(
            audio_file=audio_file,
            subtitle_file=subtitle_path,
            word_level=is_word_level,
        )
        if not is_word_level:
            logger.info("\n\n## correcting subtitle")
            subtitle.correct(subtitle_file=subtitle_path, video_script=video_script)

    subtitle_lines = subtitle.file_to_subtitles(subtitle_path)
    if not subtitle_lines:
        logger.warning(f"subtitle file is invalid: {subtitle_path}")
        return ""

    return subtitle_path


def get_video_materials(
    task_id,
    params,
    video_terms,
    audio_duration,
    loomloom_video_request: loomloom.LoomLoomConfirmedVideoRequest | None = None,
    on_progress=None,
):
    if params.video_source == "local":
        logger.info("\n\n## preprocess local materials")
        # 本地素材按句意内容对位（P2）：方案在且按句配画面时，按"句意 ↔
        # 文件名业务词"重排；没信号的句子按原顺序兜底，用户手排零破坏。
        plan_data = getattr(params, "director_plan", None) or {}
        local_materials = params.video_materials
        if plan_data and getattr(params, "match_materials_to_script", False):
            local_materials = director.order_local_materials(
                local_materials, director.DirectorPlan.from_dict(plan_data)
            )
        materials = video.preprocess_video(
            materials=local_materials,
            clip_duration=params.video_clip_duration,
            target_size=_canvas_size(params),
            on_progress=on_progress,
        )
        if not materials:
            _mark_task_failed(
                task_id,
                "materials",
                "no valid local video materials were found",
            )
            return None
        return [material_info.url for material_info in materials]
    elif params.video_source == "loomloom":
        if not isinstance(
            loomloom_video_request, loomloom.LoomLoomConfirmedVideoRequest
        ):
            _mark_task_failed(
                task_id,
                "materials",
                "LoomLoom video generation requires a confirmed quote",
            )
            return None

        request = loomloom_video_request
        logger.info(
            "\n\n## generating "
            f"{len(request.batch.input_rows)} video materials with LoomLoom"
        )
        run_id = ""
        try:
            request.validate()
            backend = loomloom.LoomLoomVideoBackend(request.settings)
            execution = backend.execute(
                request.batch,
                client_request_id=request.client_request_id,
                listing_version_id=request.listing_version_id,
                confirm=True,
            )
            run_id = execution.run_id
            # execute 返回即表示付费任务已经由远端接受。必须先把 run ID 写入
            # 进程日志，即使 Redis 等状态后端随后不可用，运维人员仍能凭日志
            # 在胜算云侧定位任务，不能让唯一标识只存在于局部变量中。
            logger.info(
                "LoomLoom paid video run created: "
                f"task_id={task_id}, run_id={run_id}, "
                f"listing_version_id={request.listing_version_id}"
            )
            # 付费任务一旦创建就立即记录远端 ID。即使后续轮询超时，日志和任务
            # 状态仍能帮助用户或平台支持人员定位并找回已经生成的产物。状态后端
            # 故障只能降低可观测性，不能中断已经开始计费的远端任务和产物下载。
            _record_loomloom_run_reference(
                task_id=task_id,
                run_id=run_id,
                listing_version_id=request.listing_version_id,
            )
            backend.wait_for_run(run_id)
            return list(
                backend.download_video_results(
                    run_id,
                    utils.task_dir(task_id),
                )
            )
        except (loomloom.LoomLoomError, ValueError) as exc:
            _mark_task_failed(
                task_id,
                "materials",
                str(exc),
                details={
                    "loomloom_run_id": run_id,
                    "loomloom_listing_version_id": request.listing_version_id,
                },
            )
            return None
    else:
        logger.info(f"\n\n## downloading videos from {params.video_source}")
        # 顺序匹配模式只在用户显式开启时生效。这里强制素材下载按关键词顺序
        # 轮询，避免某个早期关键词下载太多素材，把后续脚本主题挤出最终时间线。
        try:
            downloaded_videos = material.download_videos(
                task_id=task_id,
                search_terms=video_terms,
                # 逐词目标时长 = 配音真句长（方案逐句对位）：生成类不多生成
                # 一秒（按秒计费），库存类按句长筛选候选。
                term_durations=_term_durations_for(task_id, params, video_terms),
                metaso_resolution=getattr(params, "metaso_resolution", None),
                source=params.video_source,
                video_aspect=params.video_aspect,
                video_concat_mode=(
                    VideoConcatMode.sequential
                    if params.match_materials_to_script
                    else params.video_concat_mode
                ),
                audio_duration=audio_duration * params.video_count,
                max_clip_duration=params.video_clip_duration,
                match_script_order=params.match_materials_to_script,
            )
        except volcengine_seedance.VolcEngineSeedanceError as exc:
            # 未确认状态和已生成但下载失败都对应一个可在方舟控制台恢复的远端
            # 任务。统一从异常携带的 task_id 写入失败状态，避免不同异常分支
            # 各自维护恢复信息并在后续扩展时再次遗漏。
            remote_task_id = str(getattr(exc, "task_id", "") or "").strip()
            details = (
                {"volcengine_seedance_task_id": remote_task_id}
                if remote_task_id
                else None
            )
            _mark_task_failed(
                task_id,
                "materials",
                str(exc),
                details=details,
            )
            return None
        except ofox.OFoxError as exc:
            # 与方舟同一恢复语义：未确认状态和已生成但下载失败都对应一个可在
            # OFox 控制台恢复的远端任务，统一从异常携带的 task_id 写入失败状态。
            remote_task_id = str(getattr(exc, "task_id", "") or "").strip()
            details = (
                {"ofox_task_id": remote_task_id} if remote_task_id else None
            )
            _mark_task_failed(
                task_id,
                "materials",
                str(exc),
                details=details,
            )
            return None
        except metaso_minimax.MetasoMiniMaxError as exc:
            # 秘塔任务与方舟任务使用不同的恢复入口和字段名，不能合并成一个
            # 模糊的 remote_task_id。保留明确 Provider 前缀便于 API、WebUI
            # 和运维日志直接定位对应平台。
            remote_task_id = str(getattr(exc, "task_id", "") or "").strip()
            details = (
                {"metaso_minimax_task_id": remote_task_id} if remote_task_id else None
            )
            _mark_task_failed(
                task_id,
                "materials",
                str(exc),
                details=details,
            )
            return None
        except muapi.MuAPIError as exc:
            # MuAPI tasks are billable after acceptance.  Preserve the remote
            # request ID on any ambiguous or post-completion failure so the
            # user can recover it from the provider dashboard.
            remote_task_id = str(getattr(exc, "task_id", "") or "").strip()
            details = {"muapi_task_id": remote_task_id} if remote_task_id else None
            _mark_task_failed(
                task_id,
                "materials",
                str(exc),
                details=details,
            )
            return None
        # P3 素材救援：数量不足时换一批关键词再搜一轮（最多一轮），合并去重。
        # 顺序匹配模式（match_materials_to_script）跳过：救援词没有顺序保证，
        # 合并会打乱已对齐的画面-文案对应关系，宁可维持原状。
        if not params.match_materials_to_script and material_rescue.is_material_insufficient(
            downloaded_videos,
            audio_duration=audio_duration * params.video_count,
            clip_duration=params.video_clip_duration,
        ):
            retry_terms = material_rescue.build_retry_terms(
                video_terms,
                subject=params.video_subject or "",
                script=params.video_script or "",
            )
            rescued: list[str] = []
            if retry_terms:
                logger.info(
                    f"material rescue: retrying with {len(retry_terms)} new terms"
                )
                try:
                    rescued = material.download_videos(
                        task_id=task_id,
                        search_terms=retry_terms,
                        source=params.video_source,
                        video_aspect=params.video_aspect,
                        video_concat_mode=params.video_concat_mode,
                        audio_duration=audio_duration * params.video_count,
                        max_clip_duration=params.video_clip_duration,
                        match_script_order=False,
                    )
                except Exception as exc:  # noqa: BLE001
                    # 救援是尽力而为：失败不算任务失败，落回第一轮结果。
                    logger.warning(f"material rescue download failed: {exc}")
                    rescued = []
            merged = material_rescue.merge_material_lists(downloaded_videos, rescued)
            logger.info(
                "material rescue result: "
                f"orig={len(downloaded_videos or [])}, "
                f"retry_terms={retry_terms}, rescued={len(rescued or [])}, "
                f"merged={len(merged)}"
            )
            downloaded_videos = merged
        if not downloaded_videos:
            logger.error(
                "no video materials downloaded: "
                f"source={params.video_source}, terms={video_terms}"
            )
            _mark_task_failed(
                task_id,
                "materials",
                "no usable footage found for the search terms",
            )
            return None
        return downloaded_videos


def _record_loomloom_run_reference(
    *, task_id: str, run_id: str, listing_version_id: str
) -> bool | None:
    """
    尽最大努力保存已创建的付费 LoomLoom Run，不让状态故障中断远端任务。

    返回 True 表示保存成功，False 表示任务记录已经不存在，None 表示状态后端
    在有限重试后仍不可用。调用方无论得到哪种结果都应继续轮询和下载，因为
    execute 已经产生外部付费副作用，停止本地流程只会让产物更难找回。
    """
    fields = {
        "loomloom_run_id": run_id,
        "loomloom_listing_version_id": listing_version_id,
    }
    for attempt in range(1, _LOOMLOOM_STATE_WRITE_ATTEMPTS + 1):
        try:
            updated = sm.state.patch_task(task_id, **fields)
        except Exception as exc:
            if attempt >= _LOOMLOOM_STATE_WRITE_ATTEMPTS:
                logger.exception(
                    "failed to persist LoomLoom paid run after retries: "
                    f"task_id={task_id}, run_id={run_id}, attempts={attempt}, "
                    f"error={exc}"
                )
                return None
            logger.warning(
                "retry LoomLoom paid run state update: "
                f"task_id={task_id}, run_id={run_id}, attempt={attempt}, "
                f"error={exc}"
            )
            time.sleep(_LOOMLOOM_STATE_RETRY_DELAY_SECONDS)
            continue

        if updated is False:
            logger.warning(
                "could not persist LoomLoom paid run because task is missing: "
                f"task_id={task_id}, run_id={run_id}"
            )
        return updated

    return None


def _get_material_source_groups(task_id: str, video_paths: list[str]) -> dict[str, str]:
    """Recover keyword groups from the downloaded material manifest."""
    try:
        with open(path.join(utils.task_dir(task_id), "script.json"), encoding="utf-8") as file:
            payload = json.load(file)
        groups = {
            record["local_file"]: record["search_term"]
            for record in payload.get("material_sources", [])
            if isinstance(record, dict)
            and isinstance(record.get("local_file"), str)
            and isinstance(record.get("search_term"), str)
            and record["search_term"]
        }
        return {
            file: groups[path.basename(file)]
            for file in video_paths
            if path.basename(file) in groups
        }
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        logger.warning(f"Cannot read material keyword groups: task_id={task_id}, error={exc}")
        return {}


def generate_final_videos(
    task_id,
    params,
    downloaded_videos,
    audio_file,
    subtitle_path,
    audio_duration,
    on_combine_progress=None,
    version_audio_files=None,
    version_subtitle_paths=None,
    version_audio_durations=None,
):
    final_video_paths = []
    combined_video_paths = []
    warnings = []
    video_versions = [
        {
            "index": index,
            "state": "queued",
            "progress": 0,
            "video": None,
            "combined_video": None,
            "error": None,
        }
        for index in range(1, params.video_count + 1)
    ]
    allocate_batch_materials = params.video_count > 1 and params.video_source in {
        "pexels", "pixabay", "coverr", "local"
    }
    # 多版本模板轮换：V1 用用户选定的模板，V2+ 轮换其他模板（视觉差异化）。
    # 用户要求：不同版本必须用不同模板。
    _user_template = str(getattr(params, "packaging_template", "") or "")
    _version_templates = [_user_template]
    if params.video_count > 1:
        try:
            from app.services import packaging_templates as _pt
            _others = [t for t in _pt.PACKAGING_TEMPLATES.keys() if t != _user_template]
            for _vi in range(1, params.video_count):
                _version_templates.append(
                    _others[(_vi - 1) % len(_others)] if _others else _user_template
                )
        except Exception:
            _version_templates.extend([_user_template] * (params.video_count - 1))
    source_usage = {}
    material_selections = []
    source_groups = (
        _get_material_source_groups(task_id, downloaded_videos)
        if (allocate_batch_materials and params.match_materials_to_script
            and params.video_source != "local")
        else {}
    )
    video_music_provider = _VIDEO_MUSIC_PROVIDERS.get(params.bgm_type)
    video_music_requested = (
        video_music_provider is not None
        and bgm_service.should_use_bgm(params.bgm_type, params.bgm_volume)
    )
    # Matching preserves keyword order; batch allocation varies each keyword's candidates.
    if params.match_materials_to_script:
        video_concat_mode = VideoConcatMode.sequential
    elif params.video_count == 1:
        video_concat_mode = params.video_concat_mode
    else:
        video_concat_mode = VideoConcatMode.random
    video_transition_mode = params.video_transition_mode

    _progress = 50
    for i in range(params.video_count):
        index = i + 1
        version = video_versions[i]
        # 多版本：切换本版模板（V1=用户选定，V2+=轮换）+ 本版音频/字幕
        if params.video_count > 1 and i < len(_version_templates):
            params.packaging_template = _version_templates[i]
        _v_audio = (version_audio_files[i] if version_audio_files and i < len(version_audio_files)
                    else audio_file)
        _v_sub = (version_subtitle_paths[i] if version_subtitle_paths and i < len(version_subtitle_paths)
                  else subtitle_path)
        _v_dur = (version_audio_durations[i] if version_audio_durations and i < len(version_audio_durations)
                  else audio_duration)
        version.update(state="processing", progress=0)
        sm.state.patch_task(task_id, video_versions=video_versions)
        combined_video_path = path.join(
            utils.task_dir(task_id), f"combined-{index}.mp4"
        )
        logger.info(f"\n\n## combining video: {index} => {combined_video_path}")
        used_video_paths = []
        batch_options = (
            {
                "source_usage": source_usage,
                "source_groups": source_groups,
                "used_video_paths": used_video_paths,
            }
            if allocate_batch_materials else {}
        )
        try:
            # 节奏卡点：镜头按旁白分句切换（每镜跟一句），单镜源片段的读取时长
            # 必须覆盖最长分句，否则长句会在中途被切走、画面与配音错位。包装
            # 模板给的「单镜基准时长」是节奏下限，这里只向上兜底、不压缩。
            phrase_durations = video.phrase_durations_from_srt(
                path.join(utils.task_dir(task_id), "subtitle.srt")
            )
            from app.services import packaging_templates

            preset = packaging_templates.PACKAGING_TEMPLATES.get(
                str(getattr(params, "packaging_template", "") or "")
            )
            reference_durations = tuple(getattr(preset, "shot_durations", ()) or ())
            if reference_durations:
                phrase_durations = list(reference_durations)
            camera_moves = None
            plan_data = getattr(params, "director_plan", None) or {}
            if plan_data:
                plan = director.DirectorPlan.from_dict(plan_data)
                by_id = {visual.sentence_id: visual.camera for visual in plan.visuals}
                candidate_moves = [by_id.get(sentence.id, "static") for sentence in plan.sentences]
                # 素材搜索按句顺序返回时才能对位；本地素材虽可能重排，
                # 但缺少逐条确认映射，宁可交给画面运动检测决定。
                if params.video_source != "local" and len(candidate_moves) == len(downloaded_videos):
                    camera_moves = candidate_moves
            shot_ceiling = int(params.video_clip_duration or 5)
            if phrase_durations:
                shot_ceiling = max(
                    shot_ceiling,
                    min(22 if reference_durations else 9, math.ceil(max(phrase_durations))),
                )
            video.combine_videos(
                combined_video_path=combined_video_path,
                video_paths=downloaded_videos,
                audio_file=_v_audio,
                video_aspect=params.video_aspect,
                video_fit_mode=params.video_fit_mode,
                video_concat_mode=video_concat_mode,
                video_transition_mode=video_transition_mode,
                max_clip_duration=shot_ceiling,
                threads=params.n_threads,
                clip_speed=params.video_clip_speed,
                clip_durations=phrase_durations,
                camera_moves=camera_moves,
                allow_long_clips=bool(reference_durations),
                on_progress=(
                    (lambda done, total, _index=index: on_combine_progress(_index, done, total))
                    if on_combine_progress
                    else None
                ),
                **batch_options,
            )
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            logger.exception(
                f"batch video combine failed: task_id={task_id}, "
                f"video_index={index}, error={exc}"
            )
            version.update(state="failed", progress=100, error=error)
            warnings.append(
                {"code": "batch_video_failed", "video_index": index, "error": error}
            )
            _progress += 50 / params.video_count
            sm.state.update_task(task_id, progress=_progress, current_stage="video")
            sm.state.patch_task(task_id, video_versions=video_versions)
            continue
        if allocate_batch_materials:
            selected_sources = list(dict.fromkeys(used_video_paths))
            reused_sources = [file for file in selected_sources if source_usage.get(file, 0)]
            for file in selected_sources:
                source_usage[file] = source_usage.get(file, 0) + 1
            material_selections.append({
                "video_index": index,
                "local_files": [path.basename(file) for file in used_video_paths],
                "reused_files": [path.basename(file) for file in reused_sources],
            })
            task_artifacts.patch_script_data(task_id, material_selections=material_selections)
            logger.info(
                f"Batch material allocation: video_index={index}, "
                f"sources={len(selected_sources)}, reused_sources={len(reused_sources)}"
            )
            if reused_sources:
                warnings.append({
                    "code": "batch_materials_reused",
                    "video_index": index,
                    "count": len(reused_sources),
                })

        _progress += 50 / params.video_count / 2
        sm.state.update_task(task_id, progress=_progress, current_stage="video")
        version.update(progress=50, combined_video=combined_video_path)
        sm.state.patch_task(task_id, video_versions=video_versions)

        final_video_path = path.join(utils.task_dir(task_id), f"final-{index}.mp4")

        # 视频配乐模式先明确禁用默认 BGM 解析，避免旧任务残留的 bgm_file 被
        # 误用。只有音量大于 0 才生成代理并调用付费 API；0 音量统一跳过。
        bgm_file_override = "" if video_music_provider else None
        if video_music_requested:
            service = video_music_provider["service"]
            display_name = video_music_provider["display_name"]
            warning_code = video_music_provider["warning_code"]
            generated_bgm_path = path.join(
                utils.task_dir(task_id),
                (f"{params.bgm_type}-bgm-{index}{video_music_provider['suffix']}"),
            )
            try:
                service.generate_bgm(
                    video_path=combined_video_path,
                    output_path=generated_bgm_path,
                    video_duration=_v_dur,
                    prompt=_get_video_music_prompt(params),
                )
                bgm_file_override = generated_bgm_path
            except video_music_provider["error_type"] as exc:
                # 视频、旁白和字幕都已生成时，第三方配乐临时失败不应浪费整条
                # 任务。当前视频明确禁用 BGM，并把降级结果返回 WebUI 提醒用户。
                logger.warning(
                    f"{display_name} BGM generation failed: task_id={task_id}, "
                    f"video_index={index}, error={exc}"
                )
                bgm_file_override = ""
                warnings.append({"code": warning_code, "video_index": index})

        logger.info(f"\n\n## generating video: {index} => {final_video_path}")
        try:
            bgm_mix_succeeded = video.generate_video(
                video_path=combined_video_path,
                audio_path=_v_audio,
                subtitle_path=_v_sub,
                output_file=final_video_path,
                params=params,
                bgm_file_override=bgm_file_override,
            )
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            logger.exception(
                f"batch final render failed: task_id={task_id}, "
                f"video_index={index}, error={exc}"
            )
            version.update(state="failed", progress=100, error=error)
            warnings.append(
                {"code": "batch_video_failed", "video_index": index, "error": error}
            )
            _progress += 50 / params.video_count / 2
            sm.state.update_task(task_id, progress=_progress, current_stage="video")
            sm.state.patch_task(task_id, video_versions=video_versions)
            continue
        if (
            video_music_provider is not None
            and bgm_file_override
            and not bgm_mix_succeeded
        ):
            # 第三方已成功返回并通过 FFmpeg 校验，但 MoviePy 最终混音仍可能
            # 因运行环境失败。视频服务会保留无 BGM 成片；API 生成失败时
            # override 为空，因此不会重复追加警告。
            warnings.append(
                {
                    "code": video_music_provider["warning_code"],
                    "video_index": index,
                }
            )

        _progress += 50 / params.video_count / 2
        sm.state.update_task(task_id, progress=_progress, current_stage="video")

        final_video_paths.append(final_video_path)
        combined_video_paths.append(combined_video_path)
        version.update(
            state="complete",
            progress=100,
            video=final_video_path,
            combined_video=combined_video_path,
        )
        sm.state.patch_task(task_id, video_versions=video_versions)

    return final_video_paths, combined_video_paths, warnings, video_versions


def _run_pipeline(
    task_id,
    params: VideoParams,
    stop_at: str = "video",
    voice_preview: dict | None = None,
    loomloom_video_request: loomloom.LoomLoomConfirmedVideoRequest | None = None,
    allow_server_file_input: bool = False,
    voxcpm_reference_audio: bytes | None = None,
    voxcpm_prompt_audio: bytes | None = None,
    voxcpm_prompt_text: str = "",
):
    logger.info(f"start task: {task_id}, stop_at: {stop_at}")
    # ``update_task`` 是整体替换：这里必须把主题一并带上，否则提交时写入的
    # ``video_subject`` 会被第一步的进度更新抹掉，做完的视频在结果页只能
    # 拿到兜底文件名。
    sm.state.update_task(
        task_id,
        state=const.TASK_STATE_PROCESSING,
        progress=5,
        current_stage="script",
        video_subject=params.video_subject or params.video_script or task_id,
    )

    # 导演方案后置生成：前端提交时不再阻塞等方案，这里在后台线程用终稿生成
    # （用户可能手改过文案，方案必须基于最终版）
    if not getattr(params, "director_plan", None) and (params.video_script or "").strip():
        try:
            from app.services import director as director_svc

            plan = director_svc.generate_director_plan(
                params.video_subject or params.video_script,
                script_text=(params.video_script or "").strip(),
                merchant_text="",
                tone="",
                packaging_id=getattr(params, "packaging_template", "") or "",
                creative_mode_id=getattr(params, "creative_mode_id", "") or "",
                has_local_materials=False,
            )
            if plan is not None:
                # 用终稿文案替换方案里的文案
                plan_dict = plan.to_dict()
                if (params.video_script or "").strip():
                    plan_dict["script"] = params.video_script.strip()
                params.director_plan = plan_dict
                logger.info(f"task {task_id}: 导演方案后台生成完成")
        except Exception as e:
            logger.warning(f"task {task_id}: 导演方案后台生成失败，走降级: {e}")

    if (
        stop_at in {"materials", "video"}
        and params.video_source == "volcengine_seedance"
        and not volcengine_seedance.is_enabled()
    ):
        return _mark_task_failed(
            task_id,
            "preflight",
            "Volcano Engine Seedance requires an Ark API key",
        )

    if (
        stop_at in {"materials", "video"}
        and params.video_source == "ofox"
        and not ofox.is_enabled()
    ):
        return _mark_task_failed(
            task_id,
            "preflight",
            "OFox video generation requires an OFox API key",
        )

    if (
        stop_at in {"materials", "video"}
        and params.video_source == "metaso_minimax"
        and not metaso_minimax.is_enabled()
    ):
        return _mark_task_failed(
            task_id,
            "preflight",
            "Metaso MiniMax requires an API key",
        )

    if (
        stop_at in {"materials", "video"}
        and params.video_source == "muapi"
        and not muapi.is_enabled()
    ):
        return _mark_task_failed(
            task_id,
            "preflight",
            "MuAPI video generation requires a MuAPI API key",
        )

    if (
        stop_at in {"materials", "video"}
        and params.video_source == "openai_image"
        and not material.is_openai_image_enabled(
            config.snapshot_config_with_pending(config.app)
        )
    ):
        return _mark_task_failed(
            task_id,
            "preflight",
            "OpenAI image source requires openai_image_base_url and "
            "openai_image_model in config.toml (openai_image_api_keys is "
            "optional for local gateways that need no auth)",
        )

    # 只有完整成片流程需要视频配乐供应商。尽早阻止缺少 Key 的完整任务，避免
    # 先消耗 LLM、TTS 和素材服务额度；中间产物接口仍可独立使用。
    video_music_provider = _VIDEO_MUSIC_PROVIDERS.get(params.bgm_type)
    video_music_enabled = (
        stop_at == "video"
        and video_music_provider is not None
        and bgm_service.should_use_bgm(params.bgm_type, params.bgm_volume)
    )
    if video_music_enabled:
        service = video_music_provider["service"]
        display_name = video_music_provider["display_name"]
        if not service.is_enabled():
            return _mark_task_failed(
                task_id,
                "preflight",
                f"{display_name} background music requires an API key",
            )

        # WebUI 会限制输入长度，但 API、CLI 和历史任务可以绕过前端控件。
        # 在生成脚本、配音和素材之前按供应商上限再次校验，避免完整视频合成后
        # 才由第三方请求拒绝。服务层仍保留同一校验，作为直接调用时的最后防线。
        music_prompt = _get_video_music_prompt(params)
        max_prompt_length = int(getattr(service, "MAX_PROMPT_LENGTH", 0) or 0)
        if max_prompt_length and len(music_prompt) > max_prompt_length:
            return _mark_task_failed(
                task_id,
                "preflight",
                (f"{display_name} music prompt exceeds {max_prompt_length} characters"),
            )

        # 供应商可以选择提供不计费的账号前置检查。检查函数只应抛出确定性
        # 错误；网络波动或权限范围无法确认时由服务层记录警告并继续实际生成。
        validate_access = getattr(service, "validate_generation_access", None)
        if callable(validate_access):
            try:
                validate_access()
            except video_music_provider["error_type"] as exc:
                return _mark_task_failed(task_id, "preflight", str(exc))

    # 只有 script/terms 中间产物不需要 FFmpeg（它们不生成音频或视频）。API、
    # CLI 和 WebUI 都通过这个共享入口执行任务，因此在此统一探测，而不是
    # 分别在各个入口重复检查，能保证三条路径的行为一致。放在配乐 Key 校验
    # 之后，是为了不改变那些校验原有的"最先失败"顺序和错误信息。
    if stop_at not in ("script", "terms") and not utils.check_ffmpeg_ready():
        return _mark_task_failed(
            task_id,
            "preflight",
            "ffmpeg is not available; install ffmpeg or set app.ffmpeg_path "
            "in config.toml to a working ffmpeg executable",
        )

    # 1. Generate script
    video_script = generate_script(task_id, params)
    if not video_script or "Error: " in video_script:
        error = (
            video_script.removeprefix("Error: ").strip()
            if isinstance(video_script, str) and "Error: " in video_script
            else "failed to generate video script"
        )
        return _mark_task_failed(task_id, "script", error)

    video_script = polish_script(task_id, params, video_script)
    # P3 合规 pass：自动生成的文案（用户没手填过）成片前过一遍违禁词改写。
    video_script = apply_script_compliance(task_id, params, video_script)
    if script_compliance.has_blocked_call_to_action(video_script):
        return _mark_task_failed(
            task_id, "script", "文案含私信或互动引导，请删改后再生成",
        )
    if (str(getattr(params, "packaging_template", "") or "") in ("logistics_route", "logistics_yellow_blue")
            or str(getattr(params, "title_style", "") or "") in ("logistics_red_blue", "logistics_yellow_blue")):
        from app.services.logistics_template import should_reject_unverified_claims
        from app.services.packaging_templates import review_packaging_title

        # 数据纪律分流（2026-10-14）：用户手填文案=数据主人，不拦；
        # AI 生成的文案仍须逐字档案可查。
        user_authored = bool(str(getattr(params, "video_script", "") or "").strip())
        if should_reject_unverified_claims(
            video_script,
            getattr(params, "merchant_profile_id", None),
            user_authored=user_authored,
        ):
            return _mark_task_failed(
                task_id,
                "script",
                "文案中的报价或联系方式未在商家档案中找到，请核对档案后重试",
            )
        if stop_at != "script" and not review_packaging_title(
            params, video_script, user_authored=user_authored
        ):
            return _mark_task_failed(
                task_id, "script", "标题没有从已确认文案中找到合适内容，请修改主题或文案后重试",
            )

    sm.state.update_task(
        task_id,
        state=const.TASK_STATE_PROCESSING,
        progress=10,
        current_stage="terms",
    )

    if stop_at == "script":
        sm.state.update_task(
            task_id, state=const.TASK_STATE_COMPLETE, progress=100, script=video_script
        )
        return {"script": video_script}

    # 2. Generate terms
    video_terms = ""
    if params.video_source != "local":
        video_terms = generate_terms(task_id, params, video_script)
        if not video_terms:
            return _mark_task_failed(
                task_id,
                "terms",
                "failed to generate video search terms",
            )
        budget_error = _paid_shot_budget_error(params, video_terms)
        if budget_error:
            return _mark_task_failed(
                task_id, "terms", budget_error,
            )

    save_script_data(task_id, video_script, video_terms, params)

    if stop_at == "terms":
        sm.state.update_task(
            task_id, state=const.TASK_STATE_COMPLETE, progress=100, terms=video_terms
        )
        return {"script": video_script, "terms": video_terms}

    sm.state.update_task(
        task_id,
        state=const.TASK_STATE_PROCESSING,
        progress=20,
        current_stage="audio",
    )

    # 3. Generate audio
    generate_audio_kwargs = {
        "voice_preview": voice_preview,
        "allow_server_file_input": allow_server_file_input,
    }
    if voxcpm_reference_audio is not None:
        generate_audio_kwargs["voxcpm_reference_audio"] = voxcpm_reference_audio
    if voxcpm_prompt_audio is not None:
        generate_audio_kwargs["voxcpm_prompt_audio"] = voxcpm_prompt_audio
        generate_audio_kwargs["voxcpm_prompt_text"] = voxcpm_prompt_text
    audio_file, audio_duration, sub_maker = generate_audio(
        task_id,
        params,
        video_script,
        **generate_audio_kwargs,
    )
    if not audio_file:
        return _mark_task_failed(
            task_id,
            "audio",
            "failed to prepare narration audio",
        )
    budget_error = _paid_shot_budget_error(params, video_terms, audio_duration)
    if budget_error:
        return _mark_task_failed(
            task_id, "audio", budget_error,
        )

    sm.state.update_task(
        task_id,
        state=const.TASK_STATE_PROCESSING,
        progress=30,
        current_stage="subtitle",
    )

    if stop_at == "audio":
        sm.state.update_task(
            task_id,
            state=const.TASK_STATE_COMPLETE,
            progress=100,
            audio_file=audio_file,
        )
        return {"audio_file": audio_file, "audio_duration": audio_duration}

    # 4. Generate subtitle
    # 配音拉响到广播响度（爆款片 -14 LUFS 标准）
    try:
        video.loudness_normalize_audio(audio_file)
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"loudness normalize skipped: {exc}")

    subtitle_path = generate_subtitle(
        task_id, params, video_script, sub_maker, audio_file
    )

    # 多版本差异化：V1=用户文案+模板，V2+ 改写文案+轮换模板+独立音频/字幕。
    # 用户要求：不同版本文案不一样、模板不一样。
    _version_scripts = [video_script]
    _version_audio_files = [audio_file]
    _version_subtitle_paths = [subtitle_path]
    _version_audio_durations = [audio_duration]
    if params.video_count > 1:
        from app.services import llm as _llm
        for _vi in range(2, params.video_count + 1):
            _v_script = ""
            try:
                _v_script = _llm.rewrite_script_variant(
                    video_script, _vi, language=params.video_language,
                )
            except Exception as _e:
                logger.warning(f"variant {_vi} rewrite failed: {_e}")
            if not _v_script:
                _v_script = video_script  # 改写失败回退原稿（至少模板不同）
            _v_audio, _v_dur, _v_sub_maker = None, audio_duration, None
            try:
                _v_audio, _v_dur, _v_sub_maker = generate_audio(
                    task_id, params, _v_script, **generate_audio_kwargs,
                )
            except Exception as _e:
                logger.warning(f"variant {_vi} audio failed: {_e}")
            if _v_audio:
                try:
                    video.loudness_normalize_audio(_v_audio)
                except Exception:
                    pass
                _v_sub = subtitle_path
                try:
                    _v_sub = generate_subtitle(
                        task_id, params, _v_script, _v_sub_maker, _v_audio)
                except Exception as _e:
                    logger.warning(f"variant {_vi} subtitle failed: {_e}")
                _version_scripts.append(_v_script)
                _version_audio_files.append(_v_audio)
                _version_subtitle_paths.append(_v_sub)
                _version_audio_durations.append(_v_dur)
            else:
                # 音频失败：复用 V1 音频字幕（至少模板不同）
                _version_scripts.append(_v_script)
                _version_audio_files.append(audio_file)
                _version_subtitle_paths.append(subtitle_path)
                _version_audio_durations.append(audio_duration)

    if stop_at == "subtitle":
        sm.state.update_task(
            task_id,
            state=const.TASK_STATE_COMPLETE,
            progress=100,
            subtitle_path=subtitle_path,
        )
        return {"subtitle_path": subtitle_path}

    sm.state.update_task(
        task_id,
        state=const.TASK_STATE_PROCESSING,
        progress=40,
        current_stage="materials",
    )

    # 5. Get video materials
    # 素材准备（挑画面）是整条流水线最慢的两段之一：本地照片要逐张渲成片段，
    # 在线素材要逐个下载。这里上报"第几张/共几张"，让进度条在 40% 区间内
    # 持续前进，而不是一动不动地等几分钟。
    downloaded_videos = get_video_materials(
        task_id,
        params,
        video_terms,
        audio_duration,
        loomloom_video_request=loomloom_video_request,
        on_progress=lambda done, total: _report_stage_progress(
            task_id, 40, 10, done, total
        ),
    )
    if not downloaded_videos:
        return _mark_task_failed(
            task_id,
            "materials",
            "failed to prepare video materials",
        )

    if stop_at == "materials":
        sm.state.update_task(
            task_id,
            state=const.TASK_STATE_COMPLETE,
            progress=100,
            materials=downloaded_videos,
        )
        return {"materials": downloaded_videos}

    sm.state.update_task(
        task_id,
        state=const.TASK_STATE_PROCESSING,
        progress=50,
        current_stage="video",
    )

    # 仅完整视频生成流程才需要处理视频拼接模式；
    # 这样可以避免 /subtitle 和 /audio 这类请求访问不存在的字段。
    if type(params.video_concat_mode) is str:
        params.video_concat_mode = VideoConcatMode(params.video_concat_mode)

    # 6. Generate final videos
    # 剪辑合成同样要几分钟（逐个片段裁剪 + 转场渲染，再 ffmpeg 拼接），
    # 期间把 50~75 的区间按片段数摊开上报，用户能看到"正在剪辑合成 3/12"。
    _video_count = max(1, int(params.video_count or 1))
    generation_result = generate_final_videos(
        task_id,
        params,
        downloaded_videos,
        audio_file,
        subtitle_path,
        audio_duration,
        on_combine_progress=lambda index, done, total: _report_stage_progress(
            task_id,
            50 + 25 * (index - 1) / _video_count,
            25 / _video_count,
            done,
            total,
        ),
        version_audio_files=_version_audio_files,
        version_subtitle_paths=_version_subtitle_paths,
        version_audio_durations=_version_audio_durations,
    )
    # 兼容第三方扩展和旧测试替身返回的三元组；新实现的第四项是
    # 每个版本独立的状态、产物和失败原因。
    final_video_paths, combined_video_paths, generation_warnings = generation_result[:3]
    video_versions = generation_result[3] if len(generation_result) > 3 else [
        {
            "index": index,
            "state": "complete",
            "progress": 100,
            "video": video_path,
            "combined_video": (
                combined_video_paths[index - 1]
                if index <= len(combined_video_paths)
                else None
            ),
            "error": None,
        }
        for index, video_path in enumerate(final_video_paths, start=1)
    ]

    if not final_video_paths:
        return _mark_task_failed(
            task_id,
            "video",
            "failed to generate final video",
            details={
                "video_versions": video_versions,
                "warnings": generation_warnings or None,
            },
        )

    logger.success(
        f"task {task_id} finished, generated {len(final_video_paths)} videos."
    )


    kwargs = {
        "videos": final_video_paths,
        "combined_videos": combined_video_paths,
        "script": video_script,
        "terms": video_terms,
        "audio_file": audio_file,
        "audio_duration": audio_duration,
        "subtitle_path": subtitle_path,
        "materials": downloaded_videos,
        "cross_post_state": None,
        "cross_post_results": None,
        "cross_post_error": None,
        "cross_post_owner": None,
        "warnings": generation_warnings or None,
        "video_versions": video_versions,
    }
    sm.state.update_task(
        task_id, state=const.TASK_STATE_COMPLETE, progress=100, **kwargs
    )

    # P2 智能决策：成片完成后自动生成标题 + 平台文案 + 话题标签，写入
    # 任务产物与作品快照，「发出去」页直接可用。best-effort：失败只记
    # 警告并保持任务已完成状态，绝不影响已经做完的视频；结果不进
    # kwargs（API 返回形状保持不变），只落任务状态与作品参数快照。
    social_metadata = title_tags.generate_social_metadata_for_work(
        params=params, script=video_script, terms=video_terms
    )
    if social_metadata:
        # 注意用 patch_task（合并字段）：update_task 是整体替换，会把
        # 已写入的 videos/script 等产物全部抹掉。
        sm.state.patch_task(task_id, social_metadata=social_metadata)

    # 成功版本登记到本地作品库，供预览、下载和再次生成。只做幂等登记，
    # 不复制视频文件；登记异常已在封装内降级为警告。发布元数据随登记
    # 写入作品参数快照（VideoParams 不承载该字段，显式传参更稳）。
    _record_completed_works(
        task_id=task_id,
        params=params,
        video_script=video_script,
        video_terms=video_terms,
        video_versions=video_versions,
        social_metadata=social_metadata,
    )


    return kwargs


def _apply_director_plan_editing(params) -> None:
    """方案的样式覆盖（在包装模板落参之后应用）。

    优先级：用户手选模板 > 导演方案 > 自动模板默认。
    只有当 packaging_template 为 "auto"（或空）时，导演方案的字幕/转场/配音
    才允许覆盖；用户明确选了具体模板时，模板的样式决定权高于导演建议。
    方案没给的字段保持模板值。
    """
    plan_data = getattr(params, "director_plan", None) or {}
    if not plan_data:
        return
    # 用户是否手选了具体模板（非 auto）
    user_picked = str(getattr(params, "packaging_template", "") or "").strip().lower() not in ("", "auto")
    plan = director.DirectorPlan.from_dict(plan_data)
    if plan.subtitle_style_id and not user_picked:
        params.subtitle_template = plan.subtitle_style_id
    if plan.transition and not user_picked:
        params.video_transition_mode = plan.transition
    # 分段标题卡 & 贴纸分段：导演意图赢过模板默认（时序信息，模板不提供）
    if plan.title_segments:
        if str(getattr(params, "packaging_template", "") or "") not in ("logistics_route", "logistics_yellow_blue"):
            params.title_segments = plan.title_segments
    if plan.sticker_segments:
        if str(getattr(params, "packaging_template", "") or "") not in ("logistics_route", "logistics_yellow_blue"):
            params.sticker_segments = plan.sticker_segments
    # 关键词特效：AI从文案提取，优先级高于模板默认值
    if getattr(plan, "keyword_effects", None):
        if str(getattr(params, "packaging_template", "") or "") not in ("logistics_route", "logistics_yellow_blue"):
            params.keyword_effects = plan.keyword_effects
    if plan.voice_template_id and not user_picked:
        try:
            from app.services import output_templates

            voice_template = output_templates.VOICE_TEMPLATES.get(plan.voice_template_id)
            if voice_template is not None:
                params.voice_name = voice_template.voice_name
        except Exception as exc:  # noqa: BLE001 - 覆盖失败保持模板值
            logger.debug(f"director voice override skipped: {exc}")


def _resolve_packaging_template(params: VideoParams) -> str:
    """解析智能包装模板（一键/精细两条路都走这里）。

    ``packaging_template="auto"`` 时按文案内容自动匹配；命中具体模板后，
    字幕/配音/转场/节奏/配乐/标题条一次性落参。成功落参会把
    ``subtitle_template`` 写成具体值，因此后面的 ``_resolve_auto_template``
    自然变成空操作，两条链路不会互相覆盖。
    """
    requested = str(getattr(params, "packaging_template", "") or "").strip().lower()
    if not requested:
        return ""
    try:
        from app.services import packaging_templates

        # 用户已经手动定过字幕（具体样式或"自定义"）时不覆盖字幕，只补节奏、
        # 转场、配乐这些他没动过的要素。
        subtitle_template = str(getattr(params, "subtitle_template", "") or "").strip().lower()
        subtitle_locked = subtitle_template not in ("", "auto", "custom")
        resolved = packaging_templates.apply_packaging_template(
            params,
            requested,
            subtitle_locked=subtitle_locked,
            title_locked=bool(getattr(params, "cover_title_locked", False)),
        )
        logger.info(
            "packaging template applied: "
            f"requested={requested} resolved={resolved} "
            f"subtitle={params.subtitle_template} voice={params.voice_name} "
            f"transition={params.video_transition_mode} clip={params.video_clip_duration}s "
            f"speed={params.video_clip_speed} bgm={params.bgm_type}/{params.bgm_volume}"
        )
        return resolved
    except Exception as exc:  # noqa: BLE001
        # 包装失败不能让任务挂掉：保留原参数，由既有字幕模板链路兜底。
        logger.warning(f"packaging template resolve failed, keep raw params: {exc}")
        return ""


def _resolve_auto_template(params: VideoParams) -> None:
    """subtitle_template=auto 时由 AI 配模板包（花字字幕 + 配音腔 + 标题条）。"""
    if str(getattr(params, "subtitle_template", "") or "").strip().lower() != "auto":
        return
    try:
        from app.services import template_matcher

        recommendation = template_matcher.match_template(
            params.video_script or "", params.video_subject or ""
        )
        template_matcher.apply_package(params, recommendation)
        logger.info(
            f"auto template matched: category={recommendation['category']} "
            f"subtitle={params.subtitle_template} voice={params.voice_template} "
            f"title_lines={params.title_lines}"
        )
    except Exception as e:
        logger.warning(f"auto template matching failed, fallback to classic: {e}")
        from app.services.output_templates import get_subtitle_template

        classic = get_subtitle_template(None)
        for key, value in classic.params.items():
            setattr(params, key, value)
        params.subtitle_template = classic.id


def start(
    task_id,
    params: VideoParams,
    stop_at: str = "video",
    voice_preview: dict | None = None,
    loomloom_video_request: loomloom.LoomLoomConfirmedVideoRequest | None = None,
    allow_server_file_input: bool = False,
    voxcpm_reference_audio: bytes | None = None,
    voxcpm_prompt_audio: bytes | None = None,
    voxcpm_prompt_text: str = "",
):
    """
    执行任务流水线，并确保未预期异常也会转换成可查询的失败状态。

    ``allow_server_file_input`` 只供本机 CLI 使用。HTTP API 和 WebUI 必须保持
    默认值，让自定义音频始终受当前任务目录约束。
    """
    _resolve_packaging_template(params)
    _apply_director_plan_editing(params)
    _resolve_auto_template(params)

    try:
        return _run_pipeline(
            task_id,
            params,
            stop_at=stop_at,
            voice_preview=voice_preview,
            loomloom_video_request=loomloom_video_request,
            allow_server_file_input=allow_server_file_input,
            voxcpm_reference_audio=voxcpm_reference_audio,
            voxcpm_prompt_audio=voxcpm_prompt_audio,
            voxcpm_prompt_text=voxcpm_prompt_text,
        )
    except Exception as exc:
        logger.exception(
            f"unexpected task pipeline failure, task_id: {task_id}, error: {exc}"
        )
        return _mark_task_failed(
            task_id,
            "pipeline",
            f"{type(exc).__name__}: {exc}",
        )


if __name__ == "__main__":
    task_id = "task_id"
    params = VideoParams(
        video_subject="金钱的作用",
        voice_name="zh-CN-XiaoyiNeural-Female",
        voice_rate=1.0,
    )
    start(task_id, params, stop_at="video")
