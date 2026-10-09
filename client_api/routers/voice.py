"""音色：可用配音列表（引擎 voice 注册表）+ 试听。"""

from __future__ import annotations

import hashlib
import io
import re
import wave
from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import FileResponse, Response
from loguru import logger

from app.services import voice
from app.utils import utils

from ..errors import BAD_PARAM, NOT_FOUND, BizError, ok

router = APIRouter(prefix="/voices", tags=["voices"])

_PREVIEW_TEXT = "你好，我是引知智影的声音试听。"
_PREVIEW_VOICE = "zh-CN-XiaoxiaoNeural-Female"  # 试音/引擎测试用默认中文女声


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
    return {"id": raw, "name": name or short, "note": note, "is_v2": "V2" in raw}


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
    try:
        raws = voice.get_all_azure_voices() or []
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api list voices failed: {exc}")
        raws = []
    # 中文优先，其余按原顺序
    raws = sorted(raws, key=lambda r: (0 if r.startswith("zh-") else 1, r))
    # 按显示昵称去重（保留第一个，即中文优先排序后的首选版本）
    seen: set[str] = set()
    deduped: list[str] = []
    for r in raws:
        key = _nickname_key(r)
        if key not in seen:
            seen.add(key)
            deduped.append(r)
    return ok([_voice_view(r) for r in deduped])


def _preview_path(voice_id: str, text: str) -> Path:
    key = hashlib.sha1(f"{voice_id}\n{text}".encode()).hexdigest()[:16]
    return Path(utils.storage_dir("previews", create=True)) / f"{key}.mp3"


def _synthesize_preview(voice_id: str, text: str) -> Path:
    """调引擎 TTS 生成试听音频（3~5 秒短句），命中缓存直接返回。

    TTS 是同步阻塞网络调用，用 daemon 线程 + 20 秒超时防 hang（之前无超时，
    网络不通时前端一直转圈）。
    """
    import queue
    import threading

    path = _preview_path(voice_id, text)
    if path.is_file() and path.stat().st_size > 0:
        return path

    result: queue.Queue = queue.Queue(maxsize=1)

    def _run():
        try:
            # 与配音流程一致：voice_id 先 parse_voice_name 去性别后缀
            #（前端传 zh-CN-XiaoxiaoNeural-Female，tts 要 zh-CN-XiaoxiaoNeural）
            vid = voice.parse_voice_name(voice_id)
            result.put(("ok", voice.tts(text, vid, 1.0, str(path))))
        except Exception as exc:  # noqa: BLE001
            result.put(("err", exc))

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    try:
        kind, payload = result.get(timeout=20)
    except queue.Empty:
        logger.warning(f"client_api voice preview timeout: {voice_id}")
        raise BizError(50001, "试听超时，检查网络后重试", 500)
    if kind == "err":
        logger.exception(f"client_api voice preview failed: {payload}")
        raise BizError(50001, "试听失败，换个声音或稍后重试", 500)
    sub_maker = payload
    if sub_maker is None or not path.is_file():
        raise BizError(50001, "试听失败，换个声音或稍后重试", 500)
    return path


@router.post("/preview-engine", summary="声音引擎试音（默认中文女声）")
def preview_engine(body: dict) -> dict:
    path = _synthesize_preview(_PREVIEW_VOICE, _PREVIEW_TEXT)
    return ok({"audio_url": f"/media/previews/{path.name}"})


@router.get("/{voice_id}/sample", summary="音色试听：预录样本（秒开）")
def voice_sample(voice_id: str):
    """缓存里有即时合成过的样本就直接给音频；没有则 404，前端降级走即时合成。"""
    path = _preview_path(voice_id, _PREVIEW_TEXT)
    if path.is_file() and path.stat().st_size > 0:
        return FileResponse(path, media_type="audio/mpeg", filename=f"{voice_id}-sample.mp3")
    raise NOT_FOUND("试听样本")


@router.post("/{voice_id}/preview", summary="音色试听：即时合成")
def voice_preview(voice_id: str, body: dict) -> dict:
    text = str((body or {}).get("text") or _PREVIEW_TEXT).strip()[:80] or _PREVIEW_TEXT
    path = _synthesize_preview(voice_id, text)
    return ok({"audio_url": f"/media/previews/{path.name}"})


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
    return ok({"items": items, "clone_configured": clone_provider.is_clone_configured()})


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

