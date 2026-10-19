"""设置：七分组配置读写（读/写 config.toml 现有键，不新增配置格式）。

口令类字段 GET 时只返回是否已填（has_xxx），不回传明文；
PUT 时空字符串表示"不改"，只有非空才写入。
"""

from __future__ import annotations

import io
import json
import os
from datetime import UTC, datetime
from functools import lru_cache

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import Response
from loguru import logger

from app import __version__
from app.config import config
from app.models.llm_provider import (
    DEFAULT_LLM_PROVIDER_ID,
    LLM_PROVIDER_REGISTRY,
    get_llm_provider,
)
from app.services import cache_manager, voice
from app.services import llm as llm_service
from app.services import state as sm
from app.utils import utils

from .. import engine
from ..errors import BAD_PARAM, BizError, ok

router = APIRouter(prefix="/settings", tags=["settings"])

_VIDEO_PROVIDER_LABELS = {
    "metaso_minimax": "秘塔 MiniMax",
    "ofox": "Ofox",
    "loomloom": "Loomloom",
    "volcengine_seedance": "火山方舟 Seedance",
    "wavespeed": "WaveSpeed",
    "muapi": "MuAPI",
}


@router.get("/video-providers", summary="AI 画面服务配置")
def get_video_providers() -> dict:
    return ok([
        {
            "id": source,
            "name": _VIDEO_PROVIDER_LABELS.get(source, source),
            "configured": _has(config.app.get(engine._AI_VIDEO_CONFIG_KEYS[source], "")),
        }
        for source in engine.AI_VIDEO_SOURCES
    ])


@router.put("/video-providers/{source}", summary="保存 AI 画面服务口令")
def put_video_provider(source: str, body: dict) -> dict:
    if source not in engine.AI_VIDEO_SOURCES:
        raise BAD_PARAM("不支持这个画面服务")
    key = str(body.get("api_key", "") or "").strip()
    if not key:
        raise BAD_PARAM("请填写服务口令")
    config.app[engine._AI_VIDEO_CONFIG_KEYS[source]] = key
    config.save_config()
    return ok({"id": source, "configured": True})


# 口令备份：覆盖的运行期配置分区（与旧界面 _RUNTIME_CONFIG_SECTIONS 一致）
_BACKUP_SECTIONS = {
    "app": lambda: config.app,
    "azure": lambda: config.azure,
    "chatterbox": lambda: config.chatterbox,
    "kokoro": lambda: config.kokoro,
    "elevenlabs": lambda: config.elevenlabs,
    "minimax_tts": lambda: config.minimax_tts,
    "siliconflow": lambda: config.siliconflow,
    "fish_audio": lambda: config.fish_audio,
    "voxcpm": lambda: config.voxcpm,
}
_BACKUP_SCHEMA = "inzir-key-backup"
_BACKUP_VERSION = 1


@lru_cache(maxsize=1)
def _zh_tips() -> dict:
    """读旧界面中文文案里的 llm_provider_tips.<id>（只读，不动引擎）。"""
    path = os.path.join(utils.root_dir(), "webui", "i18n", "zh.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _has(value) -> bool:
    return bool(str(value or "").strip())


def _tail(value) -> str:
    """口令尾 4 位（打码显示用，不回显全文）。"""
    s = str(value or "").strip()
    return s[-4:] if len(s) >= 4 else ("*" * len(s) if s else "")


def _masked(value) -> str:
    """掩码显示：前 4 + ************ + 后 4，如 sdfs************ee56。"""
    s = str(value or "").strip()
    if len(s) <= 8:
        return "*" * len(s) if s else ""
    return f"{s[:4]}{'*' * 12}{s[-4:]}"


def _llm_view() -> dict:
    provider_id = str(
        config.app.get("llm_provider", DEFAULT_LLM_PROVIDER_ID) or DEFAULT_LLM_PROVIDER_ID
    ).lower()
    if not get_llm_provider(provider_id):
        provider_id = DEFAULT_LLM_PROVIDER_ID
    providers = []
    tips_map = _zh_tips()
    for spec in LLM_PROVIDER_REGISTRY:
        tips = str(tips_map.get(f"llm_provider_tips.{spec.provider_id}", "") or "")
        # 每个服务商的口令状态独立，前端切换服务商时联动显示
        pkey = str(config.app.get(spec.config_key("api_key"), "") or "")
        providers.append(
            {
                "id": spec.provider_id,
                "label": spec.default_label,
                "requires_api_key": bool(spec.requires_api_key),
                "requires_model_name": bool(spec.requires_model_name),
                "requires_base_url": bool(spec.requires_base_url),
                "show_api_key": bool(spec.show_api_key),
                "show_base_url": bool(spec.show_base_url),
                "default_model": spec.default_model,
                "default_base_url": spec.default_base_url,
                "model_name": str(config.app.get(spec.config_key("model_name"), "") or ""),
                "base_url": str(config.app.get(spec.config_key("base_url"), "") or ""),
                "api_key_url": spec.api_key_url,
                "tips": tips,
                "has_api_key": _has(pkey),
                "api_key_masked": _masked(pkey),
            }
        )
    spec = get_llm_provider(provider_id)
    api_key_val = config.app.get(spec.config_key("api_key"), "")
    return {
        "provider": provider_id,
        "provider_order": llm_service.ordered_llm_provider_ids(),
        "providers": providers,
        "has_api_key": _has(api_key_val),
        "api_key_tail": _tail(api_key_val),
        "api_key_masked": _masked(api_key_val),
        "model_name": str(config.app.get(spec.config_key("model_name"), "") or ""),
        "base_url": str(config.app.get(spec.config_key("base_url"), "") or ""),
        "api_key_url": spec.api_key_url,
    }


def _voice_engine_view() -> dict:
    current = str(config.ui.get("tts_server", "azure-tts-v1") or "azure-tts-v1")
    valid = [e["id"] for e in voice.get_tts_engine_options()]
    if current not in valid:
        current = "azure-tts-v1"
    # 各 TTS 服务商官网（获取 Key 入口）
    _tts_urls = {
        "mimo": "https://platform.mi.mo/",
        "minimax": "https://platform.minimax.io/",
        "siliconflow": "https://cloud.siliconflow.cn/",
        "azure-tts-v2": "https://portal.azure.com/",
        "fish_audio": "https://fish.audio/",
        "elevenlabs": "https://elevenlabs.io/",
    }
    engines = []
    for opt in voice.get_tts_engine_options():
        # 标签：就绪的直接显示；未就绪的提示需配置（不是"即将开放"，都已实现）
        if opt["ready"]:
            label = opt["label"]
        elif opt["free"]:
            label = f"{opt['label']}（需配置服务地址）"
        else:
            label = f"{opt['label']}（需配置口令）"
        engines.append(
            {
                "id": opt["id"],
                "label": label,
                "free": opt["free"],
                "enabled": True,  # 注册表里的都能选，选完再配
                "ready": opt["ready"],
                "api_key_url": _tts_urls.get(opt["id"], ""),
            }
        )
    return {
        "engine": current,
        "engines": engines,
        "api_key_masked": _get_tts_api_key_masked(current),
        # 声音克隆（附录 B-3）：云端链路，起步档 VoxCPM 云 API，
        # 备份档 Fish Audio / MiniMax 预留；Mimo 全家桶可用同一 key
        "clone": {
            "provider": str(config.app.get("clone_provider", "voxcpm") or "voxcpm"),
            "providers": [
                {"id": "voxcpm", "label": "VoxCPM 云（分/毛级）", "enabled": True, "api_key_url": "https://www.modelbest.cn/"},
                {"id": "mimo", "label": "小米 MiMo（与配音同一 key）", "enabled": True, "api_key_url": "https://platform.mi.mo/"},
                {"id": "fish_audio", "label": "Fish Audio（备份档，即将开放）", "enabled": False, "api_key_url": "https://fish.audio/"},
                {"id": "minimax", "label": "MiniMax（备份档，即将开放）", "enabled": False, "api_key_url": "https://platform.minimax.io/"},
            ],
            "has_api_key": _has(config.voxcpm.get("api_key", "")),
            "api_key_tail": _tail(config.voxcpm.get("api_key", "")),
            "api_key_masked": _masked(config.voxcpm.get("api_key", "")),
            "model_id": str(config.voxcpm.get("model_id", "") or ""),
            "base_url": str(config.voxcpm.get("base_url", "") or ""),
        },
    }


def _material_view() -> dict:
    return {
        "sources": [
            {
                "id": "pexels",
                "label": "Pexels 素材",
                "has_key": _has(config.app.get("pexels_api_keys", "")),
                "api_key_masked": _masked(config.app.get("pexels_api_keys", "")),
            },
            {
                "id": "pixabay",
                "label": "Pixabay 素材",
                "has_key": _has(config.app.get("pixabay_api_keys", "")),
                "api_key_masked": _masked(config.app.get("pixabay_api_keys", "")),
            },
            {
                "id": "coverr",
                "label": "Coverr 素材",
                "has_key": _has(config.app.get("coverr_api_keys", "")),
                "api_key_masked": _masked(config.app.get("coverr_api_keys", "")),
            },
        ]
    }


def _interface_view() -> dict:
    return {
        "language": "zh",
        "hide_log": bool(config.ui.get("hide_log", False)),
    }


def _collect_backup_keys() -> dict:
    """收集已填的口令及配套项（键名含 key/token/secret/password，或 LLM 配套项）。"""
    backup: dict[str, dict[str, str]] = {}
    for section_name, getter in _BACKUP_SECTIONS.items():
        try:
            section = dict(getter())
        except Exception as exc:  # noqa: BLE001 — 某分区读失败不阻塞导出
            logger.debug(f"client_api key backup skip section: {exc}")
            continue
        entries: dict[str, str] = {}
        for key, value in section.items():
            text = str(value or "").strip()
            if not text:
                continue
            lowered = key.lower()
            if any(h in lowered for h in ("key", "token", "secret", "password")) or lowered.endswith(
                ("_model_name", "_base_url")
            ):
                entries[key] = text
        if entries:
            backup[section_name] = entries
    return backup


def _cache_stats() -> dict:
    try:
        cache_dir = cache_manager.video_cache_dir()
        stats = cache_manager.get_video_cache_stats()
    except Exception:  # noqa: BLE001 — 缓存服务不可用时给空统计
        return {"dir": "", "file_count": 0, "total_size": 0, "total_size_human": "0 B"}
    total_size = int(getattr(stats, "total_size", 0) or 0)
    return {
        "dir": cache_dir,
        "file_count": int(getattr(stats, "file_count", 0) or 0),
        "total_size": total_size,
        "total_size_human": _human_size(total_size),
    }


def _human_size(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024 or unit == "GB":
            return f"{num:.1f} {unit}" if unit != "B" else f"{int(num)} {unit}"
        num /= 1024
    return f"{num:.1f} GB"


def _task_total() -> int:
    try:
        _, total = sm.state.get_all_tasks(1, 1)
        return int(total or 0)
    except Exception:  # noqa: BLE001 — 统计失败不阻塞设置页
        return 0


@router.get("", summary="设置：七分组合并返回")
def get_settings() -> dict:
    return ok(
        {
            "llm": _llm_view(),
            "voice_engine": _voice_engine_view(),
            "material": _material_view(),
            "interface": _interface_view(),
            "key_backup": {"key_count": sum(len(v) for v in _collect_backup_keys().values())},
            "cache": _cache_stats(),
            "diagnostics": {
                "version": str(__version__),
                "tasks_total": _task_total(),
            },
        }
    )


@router.put("/llm", summary="保存 AI 服务配置")
def put_llm(body: dict) -> dict:
    provider_id = str(body.get("provider", "") or "").lower()
    spec = get_llm_provider(provider_id)
    if spec is None:
        raise BAD_PARAM("不支持这个服务商")
    previous_order = llm_service.ordered_llm_provider_ids()
    proposed_order = None
    if "provider_order" in body:
        proposed = body.get("provider_order")
        if not isinstance(proposed, list):
            raise BAD_PARAM("服务顺序格式不对")
        candidate = dict(config.app)
        candidate["llm_provider"] = provider_id
        if body.get("api_key"):
            candidate[spec.config_key("api_key")] = str(body["api_key"])
        keyed = llm_service.ordered_llm_provider_ids(candidate)
        proposed_order = [str(item).strip().lower() for item in proposed]
        if len(proposed_order) != len(set(proposed_order)) or set(proposed_order) != set(keyed):
            raise BAD_PARAM("服务顺序须包含全部已绑定服务")
    config.app["llm_provider"] = provider_id
    api_key = str(body.get("api_key", "") or "")
    if api_key:
        config.app[spec.config_key("api_key")] = api_key
    if "model_name" in body:
        # 空字符串表示恢复默认（不把默认值固化进配置文件）
        config.app[spec.config_key("model_name")] = str(body.get("model_name") or "")
    if "base_url" in body:
        config.app[spec.config_key("base_url")] = str(body.get("base_url") or "")
    if proposed_order is not None:
        config.app["llm_provider_order"] = proposed_order
    else:
        order = previous_order
        if provider_id not in order and provider_id in llm_service.ordered_llm_provider_ids():
            order.append(provider_id)
        config.app["llm_provider_order"] = order
    config.save_config()
    return ok(_llm_view())


@router.put("/suite", summary="一键全配置：全家桶 AI（LLM+TTS+克隆）")
def put_suite(body: dict) -> dict:
    """全家桶一键配置：如小米 MiMo，一个 key 配好 LLM、配音、克隆。

    body: {provider: "mimo", api_key: "sk-..."}
    """
    provider = str(body.get("provider", "") or "").lower()
    api_key = str(body.get("api_key", "") or "").strip()
    if not api_key:
        raise BAD_PARAM("请先填写服务口令")
    # 目前只支持 mimo 全家桶
    if provider != "mimo":
        raise BAD_PARAM("暂只支持小米 MiMo 全家桶一键配置")
    # 1. LLM
    config.app["llm_provider"] = "mimo"
    config.app["mimo_api_key"] = api_key
    # 2. TTS
    config.ui["tts_server"] = "mimo-tts"
    # 3. 克隆
    config.app["clone_provider"] = "mimo"
    config.save_config()
    return ok({
        "llm": _llm_view(),
        "voice_engine": _voice_engine_view(),
    })


@router.put("/voice_engine", summary="保存声音引擎配置")
def put_voice_engine(body: dict) -> dict:
    engine_id = str(body.get("engine", "") or "")
    # 允许选注册表里的任何引擎（选完再配口令）；只拦注册表外的非法 id
    valid = [e["id"] for e in voice.get_tts_engine_options()]
    if engine_id not in valid:
        raise BAD_PARAM("未知的配音引擎")
    config.ui["tts_server"] = engine_id
    # 同时保存口令（如果传了）
    api_key = str(body.get("api_key", "") or "").strip()
    if api_key:
        _save_tts_api_key(engine_id, api_key)
    config.save_config()
    return ok(_voice_engine_view())


def _save_tts_api_key(engine_id: str, api_key: str) -> None:
    """按引擎 id 把口令存到对应配置分区。"""
    if engine_id == "mimo-tts":
        config.app["mimo_api_key"] = api_key
    elif engine_id == "siliconflow":
        config.siliconflow["api_key"] = api_key
    elif engine_id == "azure-tts-v2":
        config.azure["speech_key"] = api_key
    elif engine_id == "gemini-tts":
        config.app["gemini_api_key"] = api_key
    elif engine_id == "minimax-tts":
        config.minimax_tts["api_key"] = api_key
    elif engine_id == "elevenlabs":
        config.elevenlabs["api_key"] = api_key
    elif engine_id == "fish_audio":
        config.fish_audio["api_key"] = api_key
    # chatterbox/kokoro 用 base_url 不用 key；azure-v1 免费不用 key


def _get_tts_api_key_masked(engine_id: str) -> str:
    """按引擎 id 取口令掩码（sk-******3ee3 格式）。"""
    key = ""
    if engine_id == "mimo-tts":
        key = str(config.app.get("mimo_api_key", "") or "")
    elif engine_id == "siliconflow":
        key = str(config.siliconflow.get("api_key", "") or "")
    elif engine_id == "azure-tts-v2":
        key = str(config.azure.get("speech_key", "") or "")
    elif engine_id == "gemini-tts":
        key = str(config.app.get("gemini_api_key", "") or "")
    elif engine_id == "minimax-tts":
        key = str(config.minimax_tts.get("api_key", "") or "")
    elif engine_id == "elevenlabs":
        key = str(config.elevenlabs.get("api_key", "") or "")
    elif engine_id == "fish_audio":
        key = str(config.fish_audio.get("api_key", "") or "")
    return _masked(key)


@router.put("/clone", summary="保存声音克隆服务配置")
def put_clone(body: dict) -> dict:
    provider = str(body.get("provider", "") or "")
    if provider not in ("", "voxcpm", "mimo"):
        raise BAD_PARAM("这个克隆服务即将开放，敬请期待")
    if provider:
        config.app["clone_provider"] = provider
    from .. import clone_provider

    # Mimo 用配音的同一 key，不用单独填
    if provider == "mimo":
        # 不存独立 key，复用 mimo_api_key
        pass
    else:
        clone_provider.save_clone_config(
            str(body.get("api_key", "") or ""),
            str(body.get("model_id", "") or ""),
            str(body.get("base_url", "") or ""),
        )
    config.save_config()
    return ok(_voice_engine_view()["clone"])


@router.put("/material", summary="保存素材服务口令")
def put_material(body: dict) -> dict:
    for source in ("pexels", "pixabay", "coverr"):
        key = f"{source}_api_keys"
        if key in body:
            value = str(body.get(key) or "")
            if value:
                config.app[key] = value
    config.save_config()
    return ok(_material_view())


@router.put("/interface", summary="保存界面配置")
def put_interface(body: dict) -> dict:
    if "hide_log" in body:
        config.ui["hide_log"] = bool(body.get("hide_log"))
    config.save_config()
    return ok(_interface_view())


@router.post("/test-connection", summary="测试 AI 服务连接")
def test_connection(body: dict) -> dict:
    group = str(body.get("group", "") or "")
    if group != "llm":
        raise BAD_PARAM("只支持测试 AI 服务连接")
    provider_id = str(body.get("provider", "") or "").strip().lower()
    snapshot = None
    if provider_id:
        if get_llm_provider(provider_id) is None:
            raise BAD_PARAM("不支持这个服务商")
        snapshot = dict(config.app)
        snapshot["llm_provider"] = provider_id
        snapshot["llm_provider_order"] = [provider_id]
        snapshot["llm_provider_strict"] = True
    try:
        success, _message, latency = llm_service.test_connection(app_config=snapshot)
    except Exception as exc:  # noqa: BLE001 — 测试失败转人话
        logger.exception(f"client_api test llm connection failed: {exc}")
        return ok({"success": False, "message": "口令不对或已过期，请检查后重试"})
    if success:
        return ok({"success": True, "message": f"连接正常（{latency:.1f} 秒）"})
    return ok({"success": False, "message": "口令不对或已过期，请检查后重试"})


@router.get("/key-backup/export", summary="导出口令备份")
def export_key_backup() -> Response:
    payload = {
        "schema": _BACKUP_SCHEMA,
        "version": _BACKUP_VERSION,
        "app_version": str(config.project_version),
        "exported_at": datetime.now(UTC).isoformat(),
        "keys": _collect_backup_keys(),
    }
    data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    return Response(
        content=data,
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=inzir-keys-{stamp}.json"},
    )


@router.post("/key-backup/import", summary="导入口令备份")
def import_key_backup(file: UploadFile = File(...)) -> dict:  # noqa: B008
    try:
        raw = file.file.read()
        payload = json.loads(raw.decode("utf-8-sig"))
    except Exception:  # noqa: BLE001 — 任意损坏文件都转人话
        raise BAD_PARAM("这个文件打不开，请确认是导出的口令备份")
    if not isinstance(payload, dict) or payload.get("schema") != _BACKUP_SCHEMA:
        raise BAD_PARAM("这不是引知智影的口令备份文件")
    keys = payload.get("keys")
    if not isinstance(keys, dict):
        raise BAD_PARAM("备份文件里没有口令内容")
    restored = 0
    for section_name, entries in keys.items():
        getter = _BACKUP_SECTIONS.get(section_name)
        if getter is None or not isinstance(entries, dict):
            continue
        section = getter()
        for key, value in entries.items():
            text = str(value or "").strip()
            if text:
                section[key] = text
                restored += 1
    config.save_config()
    return ok({"restored": restored})


@router.post("/cache/clean", summary="清理素材缓存")
def clean_cache(body: dict) -> dict:
    older_than_days = body.get("older_than_days")
    try:
        result = cache_manager.clean_video_cache(
            max_age_days=None if older_than_days is None else int(older_than_days)
        )
    except Exception as exc:  # noqa: BLE001 — 清理失败转人话
        logger.exception(f"client_api clean cache failed: {exc}")
        raise BizError(50001, "清理失败，请稍后重试", 500)
    return ok({"removed": int(getattr(result, "deleted_count", 0) or 0), "cache": _cache_stats()})


@router.get("/diagnostics/export", summary="导出诊断日志")
def export_diagnostics() -> Response:
    log_dir = os.path.join(os.path.dirname(config.config_file), "logs")
    candidates: list[str] = []
    if os.path.isdir(log_dir):
        for name in sorted(os.listdir(log_dir)):
            if name.endswith(".log"):
                candidates.append(os.path.join(log_dir, name))
    content = io.StringIO()
    content.write(f"inzir-video {__version__} diagnostics {datetime.now(UTC).isoformat()}\n")
    for path in candidates[-3:]:
        content.write(f"\n===== {os.path.basename(path)} =====\n")
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                content.write(f.read()[-200_000:])
        except OSError:
            content.write("(read failed)\n")
    data = content.getvalue().encode("utf-8")
    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    return Response(
        content=data,
        media_type="text/plain",
        headers={"Content-Disposition": f"attachment; filename=inzir-diagnostics-{stamp}.log"},
    )
