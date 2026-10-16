"""音色：可用配音列表（引擎 voice 注册表）+ 试听。"""

from __future__ import annotations

import hashlib
import io
import json
import re
import wave
from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import FileResponse, Response
from loguru import logger

from app.config import config
from app.services import voice
from app.utils import utils

from ..errors import BAD_PARAM, NOT_FOUND, BizError, ok

router = APIRouter(prefix="/voices", tags=["/voices"])

_PREVIEW_TEXT = "你好，我是引知智影的声音试听。"
_PREVIEW_VOICE = "zh-CN-XiaoxiaoNeural-Female"  # 试音/引擎测试用默认中文女声


def _credential_signature(value: str) -> str:
    """凭证单向摘要，只用于缓存失效判断，不进日志。"""
    s = str(value or "").strip()
    if not s:
        return ""
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def _provider_signature(tts_server: str) -> dict:
    """影响试听结果的非敏感 Provider 配置（照抄 webui/Main.py）。

    服务地址/区域/凭证变了，指纹就变，旧缓存自动作废。
    """
    if tts_server == "azure-tts-v1":
        return {
            "speech_region": config.azure.get("speech_region", ""),
            "credential": _credential_signature(config.azure.get("speech_key", "")),
        }
    if tts_server == "azure-tts-v2":
        return {
            "speech_region": config.azure.get("speech_region", ""),
            "credential": _credential_signature(config.azure.get("speech_key", "")),
        }
    return {}


def _preview_fingerprint(
    *,
    preview_type: str,
    content: str,
    tts_server: str,
    voice_name: str,
    voice_rate: float,
    voice_volume: float,
) -> str:
    """试听缓存指纹（照抄 webui/Main.py::_voice_preview_fingerprint）。

    内容/通道/音色/语速/音量/Provider 签名任一变化，旧缓存自动失效。
    """
    payload = {
        "preview_type": preview_type,
        "content": content,
        "tts_server": tts_server,
        "voice_name": voice_name,
        "voice_rate": voice_rate,
        "voice_volume": voice_volume,
        "provider_signature": _provider_signature(tts_server),
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _has_factory_sample(raw: str) -> bool:
    """是否有出厂预生成样本（双试：剥后缀名 + 完整名）。"""
    factory_dir = Path(utils.root_dir()) / "resource" / "voice_samples"
    for name in (voice.parse_voice_name(raw), raw):
        p = factory_dir / f"{name}.mp3"
        if p.is_file() and p.stat().st_size > 0:
            return True
    return False


def _voice_view(raw: str) -> dict:
    gender = ""
    if raw.endswith("-Female"):
        gender = "女声"
    elif raw.endswith("-Male"):
        gender = "男声"
    short = voice.parse_voice_name(raw)
    parts = short.split("-")
    locale = "-".join(parts[:2]) if len(parts) >= 3 else ""
    name = "-".join(parts[2:]) if len(parts) >= 3 else short
    note = "中文" if locale.startswith("zh") else locale
    if gender:
        note = f"{note}{gender}" if note else gender
    return {
        "id": raw,
        "name": name or short,
        "note": note,
        "is_v2": "V2" in raw,
        "has_sample": _has_factory_sample(raw),
        # V2 无样本又无 Azure 口令：前端提示去配置，不让用户空等网络超时
        "needs_azure_key": bool(voice.is_azure_v2_voice(short))
        and not _has_factory_sample(raw)
        and not voice.is_tts_server_ready("azure-tts-v2"),
    }


def _nickname_key(raw: str) -> str:
    """归一化昵称键（与前端 voiceNickname 同逻辑）：去 Neural/Multilingual/版本号。
    用于去重：zh-CN-XiaoxiaoNeural 与 XiaoxiaoMultilingualNeural-V2 显示都是"晓晓"。
    键里带 locale，避免 iu-Cans-CA / iu-Latn-CA 这种同名不同语种被误杀。
    """
    short = voice.parse_voice_name(raw)
    parts = short.split("-")
    locale = "-".join(parts[:2]) if len(parts) >= 3 else ""
    base = re.sub(r"Multilingual", "", short, flags=re.IGNORECASE)
    base = re.sub(r"Neural", "", base, flags=re.IGNORECASE)
    base = re.sub(r"[-_]?V\d+$", "", base, flags=re.IGNORECASE)
    return f"{locale}|{base.strip().lower()}"


@router.get("", summary="音色列表")
def list_voices() -> dict:
    # 按当前 TTS 引擎返回对应音色（Mimo 选了就返回 Mimo 音色，不再是写死的 Azure）
    from app.config import config

    tts_engine = str(config.ui.get("tts_server", "azure-tts-v1") or "azure-tts-v1")
    try:
        if tts_engine == "mimo-tts":
            raws = voice.get_mimo_voices() or []
        elif tts_engine in ("siliconflow", "minimax-tts"):
            # 硅基流动/MiniMax：用其官方音色列表（待接入，先用 Azure 兜底）
            raws = voice.get_all_azure_voices() or []
        else:
            raws = voice.get_all_azure_voices() or []
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api list voices failed: {exc}")
        raws = []
    # 只留中文音色（zh-CN/zh-HK/zh-TW）：小语种用不上，去掉免得误点等超时
    # Mimo 音色（mimo: 开头）不走这个过滤，直接保留
    if tts_engine != "mimo-tts":
        raws = [r for r in raws if r.startswith("zh-")]
    # 去重前先排序：有出厂样本的排前面，V2（需 Azure 口令）排后面。
    # 根因：Multilingual 按字母排在 Neural 前，简单 sorted 后同名去重会误留
    # 无出厂样本的 V2 晓晓（试听 404、需配口令），踢掉有出厂样本的普通晓晓。
    # 同名冲突必须保留"点一下就能试听"的版本。
    raws = sorted(
        raws,
        key=lambda r: (
            not _has_factory_sample(r),
            bool(voice.is_azure_v2_voice(voice.parse_voice_name(r))),
            r,
        ),
    )
    # 按显示昵称去重（保留第一个，即上面排序后的首选版本）
    seen: set[str] = set()
    deduped: list[str] = []
    for r in raws:
        key = _nickname_key(r)
        if key not in seen:
            seen.add(key)
            deduped.append(r)
    return ok([_voice_view(r) for r in deduped])


def _preview_path(fingerprint: str) -> Path:
    """指纹即文件名：内容/通道/音色/语速/音量/凭证任一变化，指纹就变，旧缓存自动作废。"""
    return Path(utils.storage_dir("previews", create=True)) / f"{fingerprint[:16]}.mp3"


def _tts_worker(queue, text: str, voice_name: str, voice_rate: float, voice_file: str, voice_volume: float):
    """子进程跑 TTS（multiprocessing 要求顶层函数）。"""
    try:
        from app.services import voice as _voice

        sub_maker = _voice.tts(text, voice_name, voice_rate, voice_file, voice_volume=voice_volume)
        queue.put(("ok", sub_maker is not None))
    except Exception as exc:  # noqa: BLE001
        queue.put(("err", str(exc)))


def _synthesize_preview(
    voice_id: str,
    text: str,
    *,
    preview_type: str = "sample",
    voice_rate: float = 1.0,
    voice_volume: float = 1.0,
) -> Path:
    """调引擎 TTS 生成试听音频，命中指纹缓存直接返回（照抄 webui/Main.py 逻辑）。

    硬上限 25 秒：引擎内部 3 次重试 × 30 秒超时太久，用子进程隔离跑，
    25 秒不到就 kill，保证必给答复（不碰引擎冻结区）。
    与配音流程一致：先 parse_voice_name 去性别后缀。
    """
    import multiprocessing

    tts_server = str(config.ui.get("tts_server", "azure-tts-v1") or "azure-tts-v1")
    # 与配音流程一致：voice_id 先 parse_voice_name 去性别后缀
    #（前端传 zh-CN-XiaoxiaoNeural-Female，tts 要 zh-CN-XiaoxiaoNeural）
    vid = voice.parse_voice_name(voice_id)
    # 2026-10-10 fix：Mimo 音色强制用 mimo-tts，不依赖 config 里的 tts_server
    #（用户可能在选音色页试听，但还没保存 TTS 服务器设置）
    if voice.is_mimo_voice(vid):
        tts_server = "mimo-tts"
    fingerprint = _preview_fingerprint(
        preview_type=preview_type,
        content=text,
        tts_server=tts_server,
        voice_name=vid,
        voice_rate=voice_rate,
        voice_volume=voice_volume,
    )
    path = _preview_path(fingerprint)
    if path.is_file() and path.stat().st_size > 0:
        return path

    # V2 音色走 azure_tts_v2（按音色名路由，与 tts_server 设置无关），需 Azure 口令
    # 日志实证：未配口令时引擎直接 "Azure speech key or region is not set" 返回 None
    if voice.is_azure_v2_voice(vid):
        if not voice.is_tts_server_ready("azure-tts-v2"):
            logger.warning(f"client_api voice preview v2 no azure creds: {vid}")
            raise BizError(50001, "该音色需要 Azure 口令，请在设置页配置后重试", 400)

    # 子进程跑 TTS，25 秒硬上限（spawn 模式：fork+asyncio 在 macOS 上会崩）
    # 注意：spawn 需要重新 import，worker 函数必须在模块顶层
    ctx = multiprocessing.get_context("spawn")
    queue = ctx.Queue()
    proc = ctx.Process(
        target=_tts_worker,
        args=(queue, text, vid, voice_rate, str(path), voice_volume),
        daemon=True,
    )
    proc.start()
    proc.join(timeout=25)
    if proc.is_alive():
        proc.terminate()
        proc.join(timeout=3)
        logger.warning(f"client_api voice preview timeout(25s): {vid}")
        raise BizError(50001, "试听超时（25秒），检查网络后重试", 500)
    try:
        kind, payload = queue.get_nowait()
    except Exception:  # noqa: BLE001 — 队列空，子进程异常退出
        logger.error(f"client_api voice preview worker crashed: {vid}")
        raise BizError(50001, "试听失败：合成进程异常退出", 500)
    if kind == "err":
        logger.exception(f"client_api voice preview failed: {payload}")
        raise BizError(50001, f"试听失败：{payload}", 500)
    if not payload:
        # 三态之一：引擎返回空（老项目同逻辑）。
        # 实证根因多为本机到 TTS 端点网络不通（重试 3 次均失败），给网络指向。
        logger.error(f"client_api voice preview no sub_maker: {vid} (likely network)")
        raise BizError(50002, "试听失败：引擎没有返回音频（可能是网络不通，检查后重试）", 500)
    if not path.is_file() or path.stat().st_size == 0:
        # 三态之一：无音频文件
        logger.error(f"client_api voice preview no audio file: {path}")
        raise BizError(50003, "试听失败：没有生成音频文件", 500)
    return path


@router.post("/preview-engine", summary="声音引擎试音（默认中文女声）")
def preview_engine(body: dict) -> dict:
    path = _synthesize_preview(_PREVIEW_VOICE, _PREVIEW_TEXT)
    return ok({"audio_url": f"/media/previews/{path.name}"})


@router.get("/{voice_id}/sample", summary="音色试听：预录样本（秒开）")
def voice_sample(voice_id: str):
    """出厂预生成 > 指纹缓存：先找 resource/voice_samples/ 出厂样本，
    没有再找指纹缓存；都没有则 404，前端降级走即时合成。

    出厂文件名双试：先剥 -Female/-Male/-V2 后缀试，再用完整名试。
    """
    factory_dir = Path(utils.root_dir()) / "resource" / "voice_samples"
    # 先剥后缀试（如 zh-CN-XiaoxiaoNeural），再用完整名试（如 zh-CN-XiaoxiaoNeural-Female）
    candidates = [voice.parse_voice_name(voice_id), voice_id]
    for name in candidates:
        factory = factory_dir / f"{name}.mp3"
        if factory.is_file() and factory.stat().st_size > 0:
            return FileResponse(factory, media_type="audio/mpeg", filename=f"{voice_id}-sample.mp3")
    # ② 指纹缓存层
    tts_server = str(config.ui.get("tts_server", "azure-tts-v1") or "azure-tts-v1")
    vid = voice.parse_voice_name(voice_id)
    fp = _preview_fingerprint(
        preview_type="sample",
        content=_PREVIEW_TEXT,
        tts_server=tts_server,
        voice_name=vid,
        voice_rate=1.0,
        voice_volume=1.0,
    )
    path = _preview_path(fp)
    if path.is_file() and path.stat().st_size > 0:
        return FileResponse(path, media_type="audio/mpeg", filename=f"{voice_id}-sample.mp3")
    raise NOT_FOUND("试听样本")


@router.post("/{voice_id}/preview", summary="音色试听：两档（短句/完整）")
def voice_preview(voice_id: str, body: dict) -> dict:
    """照抄老项目 _render_voice_preview 两档：
    - mode=sample：固定短句，不用用户文案（低成本）
    - mode=full：用户真实文案，带成本提示（前端展示）
    """
    body = body or {}
    mode = str(body.get("mode") or "sample").strip().lower()
    if mode == "full":
        # 完整试听：用真实文案，长度限制防刷成本
        text = str(body.get("text") or "").strip()[:500]
        if not text:
            raise BAD_PARAM("完整试听需要提供文案")
        preview_type = "full"
        cost_hint = "完整试听按实际文案长度计费"
    else:
        # 短句试听：固定本地化短句，不用用户文案
        text = _PREVIEW_TEXT
        preview_type = "sample"
        cost_hint = ""
    voice_rate = float(body.get("voice_rate") or 1.0)
    voice_volume = float(body.get("voice_volume") or 1.0)
    path = _synthesize_preview(
        voice_id,
        text,
        preview_type=preview_type,
        voice_rate=voice_rate,
        voice_volume=voice_volume,
    )
    return ok({"audio_url": f"/media/previews/{path.name}", "cost_hint": cost_hint})


# ---------------- 克隆音色「我的声音」（云端链路，附录 B-3） ----------------
# 起步档 VoxCPM 云 API：样本 10~30 秒存本地 → 任务配音时 voice_name 走
# voxcpm:<音色> + 参考音频随请求进云端合成，商家电脑不跑任何模型。
# 备份档（Fish Audio/MiniMax）、降本档（自部署 VoxCPM）后话，provider 字段预留切换。


def _clone_meta_view(m: dict) -> dict:
    return {
        "id": m.get("id"),
        "name": m.get("name"),
        "duration": m.get("duration"),
        "provider": m.get("provider") or "voxcpm",
    }


@router.get("/cloned", summary="克隆音色：我的声音列表")
def list_cloned_voices() -> dict:
    from app.services import clone_voices

    from .. import clone_provider

    items = [_clone_meta_view(m) for m in clone_voices.list_clone_voices()]
    # 返回当前选择的克隆服务商，前端显示对应文案（不硬编码 VoxCPM）
    from app.config import config as _cfg
    _provider_id = str(_cfg.app.get("clone_provider", "voxcpm") or "voxcpm")
    _provider_label = {"voxcpm": "VoxCPM 云", "mimo": "Mimo"}.get(_provider_id, _provider_id)
    return ok({
        "items": items,
        "clone_configured": clone_provider.is_clone_configured(),
        "clone_provider": _provider_id,
        "clone_provider_label": _provider_label,
    })


@router.post("/cloned", summary="克隆音色：上传 10~30 秒样本并保存")
def create_cloned_voice(
    file: UploadFile = File(...),  # noqa: B008 — FastAPI 惯用写法
    name: str = Form(""),
) -> dict:
    from app.services import clone_voices

    display_name = (name or "").strip() or "我的声音"
    filename = Path(file.filename or "").name
    suffix = Path(filename).suffix.lower()
    if suffix not in _CLONE_ALLOWED_SUFFIXES:
        raise BAD_PARAM("请上传 WAV/MP3/M4A 等常见音频")
    try:
        raw = file.file.read()
    except Exception:  # noqa: BLE001 — 读失败转人话
        raise BAD_PARAM("音频读不出来，换个文件试试")
    if not raw:
        raise BAD_PARAM("音频是空的，换个文件试试")
    try:
        wav_bytes = _to_wav_bytes(raw, suffix)
    except ValueError as exc:
        raise BAD_PARAM(f"样本不合格：{exc}")
    except Exception as exc:  # noqa: BLE001 — 转换异常转人话
        logger.exception(f"client_api clone voice convert failed: {exc}")
        raise BizError(50001, "样本处理失败，换个文件试试", 500)
    duration = _wav_duration_seconds(wav_bytes)
    if duration is not None and not (_CLONE_MIN_SECONDS <= duration <= _CLONE_MAX_SECONDS):
        raise BAD_PARAM(f"样本要 10~30 秒，你这段约 {duration:.0f} 秒")
    try:
        meta = clone_voices.save_clone_voice(display_name, wav_bytes, duration=duration)
    except Exception as exc:  # noqa: BLE001 — 保存异常转人话
        logger.exception(f"client_api clone voice save failed: {exc}")
        raise BizError(50001, "保存失败，请稍后重试", 500)
    # 元数据标上 provider（只改 JSON，不动引擎），给以后切备份档/降本档留口子。
    try:
        import json

        from app.services.clone_voices import _meta_path

        meta_path = _meta_path(meta["id"])
        saved = json.loads(meta_path.read_text(encoding="utf-8"))
        saved["provider"] = "voxcpm"
        meta_path.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 — 补写失败则回滚
        logger.exception(f"client_api clone voice meta patch failed: {exc}")
        clone_voices.delete_clone_voice(meta["id"])
        raise BizError(50001, "保存失败，请稍后重试", 500)
    return ok(_clone_meta_view({**meta, "provider": "voxcpm"}))


@router.delete("/cloned/{voice_id}", summary="克隆音色：删除")
def delete_cloned_voice(voice_id: str) -> dict:
    from app.services import clone_voices

    if not clone_voices.delete_clone_voice(voice_id):
        raise NOT_FOUND("克隆音色")
    return ok({"deleted": True})


@router.get("/cloned/{voice_id}/audio", summary="克隆音色：试听保存的样本")
def cloned_voice_audio(voice_id: str):
    from app.services import clone_voices

    data = clone_voices.load_clone_voice_audio(voice_id)
    if not data:
        raise NOT_FOUND("克隆音色")
    return Response(data, media_type="audio/wav")

_CLONE_ALLOWED_SUFFIXES = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".webm")
_CLONE_MIN_SECONDS = 10
_CLONE_MAX_SECONDS = 30


def _wav_duration_seconds(wav_bytes: bytes) -> float | None:
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as w:
            frames = w.getnframes()
            rate = w.getframerate() or 1
            return frames / float(rate)
    except Exception:  # noqa: BLE001 — 时长仅用于校验，失败走引擎兜底
        return None


def _to_wav_bytes(raw: bytes, suffix: str) -> bytes:
    """webm 等引擎白名单之外的格式，先经 ffmpeg 转成 wav 再走引擎校验。"""
    import os
    import subprocess
    import tempfile

    if suffix in (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac"):
        return voice.prepare_voxcpm_reference_audio(raw, suffix=suffix)
    with tempfile.TemporaryDirectory(prefix="clone-voice-") as tmp:
        src = os.path.join(tmp, f"input{suffix}")
        dst = os.path.join(tmp, "converted.wav")
        with open(src, "wb") as f:
            f.write(raw)
        result = subprocess.run(
            [utils.get_ffmpeg_binary(), "-nostdin", "-v", "error", "-i", src, dst],
            capture_output=True,
            timeout=60,
            check=False,
        )
        if result.returncode != 0 or not os.path.isfile(dst):
            raise ValueError("reference audio must contain a decodable audio stream")
        with open(dst, "rb") as f:
            converted = f.read()
    return voice.prepare_voxcpm_reference_audio(converted, suffix=".wav")

