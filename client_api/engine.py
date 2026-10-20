"""引擎调用封装：参数装配照抄 webui/Main.py::_submit_quick_generation。

本模块只 import 引擎（app/services、app/models），不改引擎任何一行。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from loguru import logger

from app.config import config
from app.models import const
from app.models.schema import MaterialInfo, VideoParams
from app.services import creative_modes, director, local_library, script_compliance, voice
from app.services import state as sm
from app.services import task as tm
from app.services.output_templates import DEFAULT_SUBTITLE_TEMPLATE_ID, DEFAULT_VOICE_TEMPLATE_ID
from app.services.packaging_templates import PACKAGING_ID_AUTO

from .errors import BAD_PARAM, BLOCKED
from .recommend_packaging import recommend_packaging_for_subject
from .schemas import TaskSubmitRequest

# 口气预设 → 提示词片段（照抄 webui/Main.py::QUICK_TONE_PRESETS）
TONE_PRESETS: dict[str, str] = {
    "boss": "语气要求：像实在老板，直说已核实的事实，不绕弯、不夸口。",
    "advisor": "语气要求：像贴心顾问，帮业主做功课、讲利弊、给建议。",
    "teacher": "语气要求：像专业老师，把门道讲清楚、有条理、有依据。",
    "neighbor": "语气要求：像热心邻居，口语化、亲切、像朋友聊天。",
}

VALID_VIDEO_SOURCES = (
    "pexels",
    "pixabay",
    "coverr",
    "wavespeed",
    "volcengine_seedance",
    "ofox",
    "metaso_minimax",
    "muapi",
    "loomloom",
    "openai_image",
    "local",
)

# 三档 → 引擎源组（照抄 webui VIDEO_SOURCE_GROUPS）
STOCK_SOURCES = ("pexels", "pixabay", "coverr")
AI_VIDEO_SOURCES = (
    "metaso_minimax",
    "ofox",
    "loomloom",
    "volcengine_seedance",
    "wavespeed",
    "muapi",
)
_STOCK_CONFIG_KEYS = {
    "pexels": "pexels_api_keys",
    "pixabay": "pixabay_api_keys",
    "coverr": "coverr_api_keys",
}
_AI_VIDEO_CONFIG_KEYS = {
    "metaso_minimax": "metaso_minimax_api_key",
    "ofox": "ofox_api_key",
    "loomloom": "loomloom_api_token",
    "volcengine_seedance": "volcengine_seedance_api_key",
    "wavespeed": "wavespeed_api_key",
    "muapi": "muapi_api_key",
}


def resolve_stock_source() -> str:
    """已配置 Key 的免费库存源（业务顺序取第一个）；都没配返回空串。"""
    for source in STOCK_SOURCES:
        if str(config.app.get(_STOCK_CONFIG_KEYS[source], "") or "").strip():
            return source
    return ""


def resolve_ai_video_source() -> str:
    """已配置密钥的文生视频源（业务顺序取第一个）；都没配返回空串。"""
    for source in AI_VIDEO_SOURCES:
        key = _AI_VIDEO_CONFIG_KEYS.get(source)
        if key and str(config.app.get(key, "") or "").strip():
            return source
    return ""


def resolve_video_source(tier_or_source: str) -> str:
    """向导三档（local/stock/ai）→ 具体引擎源；直接传引擎源 id 也兼容。"""
    tier = (tier_or_source or "").strip()
    if tier == "local":
        return "local"
    if tier == "stock":
        return resolve_stock_source() or "pexels"
    if tier == "ai":
        return resolve_ai_video_source() or "wavespeed"
    return tier

MAX_LOCAL_MATERIALS = 12

# 六阶段（前端全屏进度页用）：引擎 current_stage → 展示阶段
STAGE_ORDER = ["script", "polish", "audio", "subtitle", "materials", "video"]
STAGE_NAMES = {
    "script": "写文案",
    "polish": "精修",
    "audio": "配音",
    "subtitle": "对字幕",
    "materials": "挑画面",
    "video": "剪辑合成",
}


@lru_cache(maxsize=1)
def _zh_table() -> dict:
    try:
        path = Path(__file__).resolve().parent.parent / "webui" / "i18n" / "zh.json"
        return json.loads(path.read_text(encoding="utf-8")).get("Translation", {})
    except Exception:  # noqa: BLE001 — i18n 缺失时降级用原文
        return {}


def zh(key: str) -> str:
    """i18n 键 → 中文文案；缺键时去掉 markdown 符号后原样返回。"""
    # 新模板的显示文案放在现行接口，避免修改冻结的旧客户端目录。
    current_labels = {
        "Packaging Logistics Route": "物流实拍",
        "Packaging Logistics Route Desc": "红蓝双层标题、清晰大字字幕和稳节奏实拍，适合运输服务展示。",
        "Subtitle Template Logistics Route Caption": "物流实拍字幕",
        "Packaging Logistics Yellow Blue": "黄蓝撞色",
        "Packaging Logistics Yellow Blue Desc": "黄蓝错层大字标题、红描边短句字幕，适合突出主题与重点。",
        "Subtitle Template Logistics Yellow Caption": "撞色描边字幕",
        "Text Template Logistics Yellow Blue": "黄蓝双层标题",
        "Text Template Logistics Red Blue": "物流红蓝标题",
    }
    text = current_labels.get(key, _zh_table().get(key, key))
    return str(text).replace("**", "")


_library: local_library.LocalLibrary | None = None


def get_library() -> local_library.LocalLibrary:
    global _library
    if _library is None:
        _library = local_library.LocalLibrary()
    return _library


def tone_fragment(preset: str, custom_text: str = "") -> str:
    preset = (preset or "").strip()
    if preset == "custom":
        custom_text = (custom_text or "").strip()
        return f"语气要求：{custom_text}" if custom_text else ""
    return TONE_PRESETS.get(preset, "")


def _merchant_anchor_text(profile_id: str | None) -> str:
    """商家锚点（主题 + 商家生意），写文案/出方案时防"门不对题"。"""
    if not profile_id:
        return ""
    profile = get_library().get_merchant_profile(profile_id)
    if not profile:
        return ""
    bits = [
        str(getattr(profile, "industry", "") or ""),
        str(getattr(profile, "main_business", "") or ""),
        str(getattr(profile, "target_customer", "") or ""),
    ]
    return "、".join(b for b in bits if b)


def _degrade_local_source(params: VideoParams, local_materials: list) -> str:
    """本地素材提交瞬间为空 → 降级到已配置 Key 的免费库存源（照抄 webui）。"""
    if params.video_source != "local" or local_materials:
        return ""
    for source, config_key in (
        ("pexels", "pexels_api_keys"),
        ("pixabay", "pixabay_api_keys"),
        ("coverr", "coverr_api_keys"),
    ):
        if config.app.get(config_key, ""):
            params.video_source = source
            params.video_materials = []
            return source
    return ""


def collect_blockers(params: VideoParams, has_local_materials: bool) -> list[str]:
    """纯函数校验（照抄 webui/_collect_generation_blockers 的检查项）。"""
    blockers: list[str] = []
    subject = str(params.video_subject or "").strip()
    script = str(params.video_script or "").strip()
    if not subject and not script:
        blockers.append(zh("Quick Create Empty"))
    source = params.video_source or ""
    if source not in VALID_VIDEO_SOURCES:
        blockers.append(zh("Please Select a Valid Video Source"))
    if source == "pexels" and not config.app.get("pexels_api_keys", ""):
        blockers.append(zh("Please Enter the Pexels API Key"))
    if source == "pixabay" and not config.app.get("pixabay_api_keys", ""):
        blockers.append(zh("Please Enter the Pixabay API Key"))
    if source == "coverr" and not config.app.get("coverr_api_keys", ""):
        blockers.append(zh("Please Enter the Coverr API Key"))
    if source == "local" and not has_local_materials:
        blockers.append(zh("Please Upload Local Materials First"))
    if source in AI_VIDEO_SOURCES:
        key = _AI_VIDEO_CONFIG_KEYS.get(source)
        if key and not str(config.app.get(key, "") or "").strip():
            blockers.append("AI 画面服务还没配置，去设置里配好再来")
    if voice.is_voxcpm_voice(params.voice_name or "") and not voice.is_voxcpm_configured():
        blockers.append(zh("VoxCPM Not Configured Blocker"))
    return blockers


def assemble_video_params(req: TaskSubmitRequest) -> VideoParams:
    """把向导提交体装配成 VideoParams（装配语义照抄 _submit_quick_generation）。"""
    params = VideoParams(video_subject=req.subject or "")
    script = req.script or ""
    params.polish_script = not script.strip()
    if script.strip():
        # 违禁词预检（引擎 script_compliance，用户编辑过的文案才走这里）
        script, _ = script_compliance.auto_rewrite(script)
    params.video_script = script
    params.video_language = ""
    params.video_count = max(1, int(req.video_count or 1))
    params.video_aspect = req.video_aspect or "9:16"
    params.voice_name = req.voice_name or ""
    # 克隆音色「我的声音」（云端链路，附录 B-3）：起步档 VoxCPM 云 API。
    # voice_name 走 voxcpm:<音色>，样本音频随请求进云端合成（webui_task 参数）。
    # collect_blockers 已按 voxcpm: 前缀校验云服务是否配好。
    clone_voice_id = (req.clone_voice_id or "").strip()
    if clone_voice_id:
        from app.services import clone_voices

        if not clone_voices.load_clone_voice_audio(clone_voice_id):
            raise BAD_PARAM("克隆音色找不到了，请重新录一段声音")
        voxcpm_voice_id = (
            str(config.voxcpm.get("voice_id", "") or "").strip() or "default"
        )
        params.voice_name = f"voxcpm:{voxcpm_voice_id}"
    params.subtitle_enabled = True
    # 背景音乐：用户在第③步选了才覆盖默认；包装模板只在"没动过"时才写
    # 入自己的配乐（引擎 packaging_templates 的默认组合判断），不冲突。
    bgm_mode = (req.bgm_mode or "random").strip().lower()
    try:
        bgm_volume = max(0.0, min(1.0, float(req.bgm_volume)))
    except (TypeError, ValueError):
        bgm_volume = 0.15
    if bgm_mode == "none":
        params.bgm_type = ""
        params.bgm_file = ""
        params.bgm_volume = 0.0
    elif bgm_mode == "custom" and (req.bgm_file or "").strip():
        params.bgm_type = "custom"
        params.bgm_file = req.bgm_file.strip()
        params.bgm_volume = bgm_volume
    else:
        params.bgm_type = "random"
        params.bgm_file = ""
        params.bgm_volume = bgm_volume
    params.match_materials_to_script = True
    params.video_source = resolve_video_source(req.video_source or "local")
    params.paragraph_number = max(1, int(req.paragraph_number or 1))
    prompt_parts = [p for p in (req.video_script_prompt, tone_fragment(req.tone_preset, req.tone_custom_text)) if p]
    params.video_script_prompt = " ".join(prompt_parts).strip()
    params.viral_reference = ""

    # 剪辑指导方案（内部合同）：随任务落盘由引擎执行
    plan_data = req.director_plan or {}
    if plan_data:
        plan = director.DirectorPlan.from_dict(dict(plan_data))
        if script.strip():
            plan = director.sync_plan_sentences(plan, script)
        params.director_plan = plan.to_dict()
        rebuilt = director.plan_to_script(plan).strip()
        if rebuilt:
            params.video_script = rebuilt
        if plan.title_text:
            params.title_lines = [plan.title_text]
            window = max(1.0, float(plan.title_end_sec) - float(plan.title_start_sec))
            params.title_display_seconds = window
            params.title_start_sec = float(plan.title_start_sec or 0.0)
        if plan.title_style_id:
            params.title_style = plan.title_style_id

    params.style_pack_id = (req.style_pack_id or "").strip() or None
    params.ai_fill_missing = bool(req.ai_fill_missing)
    params.merchant_profile_id = req.merchant_profile_id or None
    params.industry_template = "general"
    params.creation_style = "professional"
    params.subtitle_template = "auto"
    params.voice_template = (req.voice_template or "").strip() or DEFAULT_VOICE_TEMPLATE_ID
    params.packaging_template = (req.packaging_template or "").strip() or PACKAGING_ID_AUTO
    if params.video_source in AI_VIDEO_SOURCES:
        # 画面风格进入镜头提示词，不叠加包装标题条；字幕和默认配音保留。
        if req.creative_mode_id not in creative_modes.MODES:
            raise BAD_PARAM("请选择有效的创作类型")
        params.creative_mode_id = req.creative_mode_id
        params.style_pack_id = params.style_pack_id or creative_modes.get_mode(
            req.creative_mode_id
        ).style_pack_id
        params.packaging_template = ""
        params.subtitle_template = DEFAULT_SUBTITLE_TEMPLATE_ID
        # 报价按确认稿逐句计，导演或终审若增加镜头，Worker 必须在付费前拦截。
        from app.services import prompt_director
        params.paid_max_shots = len(prompt_director.split_sentences(req.script))
        if params.video_source == "metaso_minimax":
            if req.ai_resolution not in {"768P", "2K"}:
                raise BAD_PARAM("请选择 768P 或 2K 清晰度")
            params.metaso_resolution = req.ai_resolution
    else:
        params.packaging_template = recommend_packaging_for_subject(
            req.subject, params.packaging_template
        )
    params.cover_title_locked = False
    # 细剪直通（智能体/API 调用）：有值才覆盖，无值走默认/模板逻辑
    if req.video_transition_mode:
        params.video_transition_mode = req.video_transition_mode
    if req.text_fore_color:
        params.text_fore_color = req.text_fore_color
    if req.font_size:
        params.font_size = int(req.font_size)
    if req.subtitle_position:
        params.subtitle_position = req.subtitle_position
    if req.font_name:
        params.font_name = req.font_name
    if req.subtitle_highlight_style:
        params.subtitle_highlight_style = req.subtitle_highlight_style
    if req.voice_rate:
        params.voice_rate = float(req.voice_rate)
    # 自定义音频：有值时跳过 TTS
    if req.custom_audio_file:
        params.custom_audio_file = req.custom_audio_file

    local_materials: list[MaterialInfo] = []
    if params.video_source == "local":
        paths: list[str] = []
        for mid in req.material_ids or []:
            asset = get_library().get_local_asset(mid)
            if asset and asset.file_path:
                paths.append(asset.file_path)
        local_materials = tm.collect_selected_local_materials(paths, MAX_LOCAL_MATERIALS)
        params.video_materials = local_materials

    degraded = _degrade_local_source(params, local_materials)
    if degraded:
        logger.info(f"client_api degraded local source to {degraded}")

    blockers = collect_blockers(params, has_local_materials=bool(local_materials))
    if blockers:
        raise BLOCKED("；".join(blockers))
    return params


def submit_task(req: TaskSubmitRequest) -> str:
    """装配参数并提交生成任务，返回 task_id（立即返回，不等待）。"""
    params = assemble_video_params(req)
    task_id = str(uuid4())
    from app.services import webui_task

    # 克隆音色（VoxCPM 云）：样本音频随本次请求进后台线程（不进 VideoParams/历史/日志）。
    ref_audio: bytes | None = None
    clone_voice_id = (req.clone_voice_id or "").strip()
    if clone_voice_id:
        from app.services import clone_voices

        ref_audio = clone_voices.load_clone_voice_audio(clone_voice_id)

    webui_task.submit_generation(
        task_id=task_id,
        params=params,
        capture_logs=True,
        voxcpm_reference_audio=ref_audio,
    )
    return task_id


def get_task_snapshot(task_id: str) -> dict | None:
    snap = sm.state.get_task(task_id)
    return dict(snap) if snap else None


def _media_url_for_task_file(task_id: str, abs_path: str) -> str | None:
    """任务目录下的绝对路径 → /media 直读地址（防穿越）。"""
    from pathlib import Path

    from app.utils import utils

    try:
        root = Path(utils.task_dir(task_id)).resolve()
        target = Path(abs_path).resolve()
        rel = target.relative_to(root)
    except Exception:  # noqa: BLE001 — 路径非法时返回空地址
        return None
    return f"/media/task/{task_id}/{rel.as_posix()}"


def task_progress_view(snap: dict) -> dict:
    """任务快照 → 前端进度视图（含六阶段映射）。"""
    state = snap.get("state")
    if state == const.TASK_STATE_COMPLETE:
        status = "done"
    elif state == const.TASK_STATE_FAILED:
        status = "failed"
    else:
        status = "working"
    current = str(snap.get("current_stage") or "")
    # terms（搜索词）并入"写文案"阶段展示
    stage_key = "script" if current == "terms" else current
    stage_index = STAGE_ORDER.index(stage_key) if stage_key in STAGE_ORDER else 0
    stages = [
        {
            "key": key,
            "name": STAGE_NAMES[key],
            "state": "done" if i < stage_index or status == "done"
            else "doing" if i == stage_index and status == "working"
            else "todo",
        }
        for i, key in enumerate(STAGE_ORDER)
    ]
    task_id = snap.get("task_id") or ""
    # 引擎快照的键名是 videos / combined_videos（复数）；
    # 旧的单数键名（video_files/combined_video）已无写入方，这里做兼容兜底。
    videos = snap.get("videos") or snap.get("video_files") or []
    combined_videos = snap.get("combined_videos") or []
    if not combined_videos and snap.get("combined_video"):
        combined_videos = [snap.get("combined_video")]
    # 结果页主播放地址：优先成品 videos[0]，兜底 combined_videos[0]
    primary = videos[0] if videos else (combined_videos[0] if combined_videos else None)
    return {
        "task_id": task_id,
        "status": status,
        "progress": int(snap.get("progress") or 0),
        "stage": stage_key or None,
        "stages": stages,
        "subject": snap.get("video_subject") or "",
        "title": snap.get("title") or "",
        "script": snap.get("script") or "",
        "error": snap.get("error") if status == "failed" else None,
        "failed_stage": snap.get("failed_stage"),
        "video_files": videos,
        "combined_video": combined_videos[0] if combined_videos else None,
        "video_url": _media_url_for_task_file(task_id, primary) if primary else None,
        "video_urls": [
            u for u in
            (_media_url_for_task_file(task_id, p) for p in videos)
            if u
        ],
        "updated_at": snap.get("updated_at"),
    }
