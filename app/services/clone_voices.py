"""已保存克隆音色的本地持久化。

「克隆我自己的声音」的参考音频原本只存在于会话内存，刷新即丢。本模块把
通过校验的 WAV 样本按用户命名保存到 ``storage/clone_voices/``，跨会话
复用同一副嗓子；每个音色一个 ``<id>.wav`` + ``<id>.json`` 元数据文件，
单文件损坏不影响其它音色。只处理本地文件，不涉及任何云服务。
"""

import hashlib
import json
import re
import time
from pathlib import Path

from app.utils.utils import storage_dir

_CLONE_VOICES_DIR = "clone_voices"
_ID_PATTERN = re.compile(r"^[0-9a-f]{8,32}$")


def _clone_voices_dir() -> Path:
    return Path(storage_dir(_CLONE_VOICES_DIR, create=True))


def _meta_path(voice_id: str) -> Path:
    return _clone_voices_dir() / f"{voice_id}.json"


def _audio_path(voice_id: str) -> Path:
    return _clone_voices_dir() / f"{voice_id}.wav"


def _safe_name(name: str) -> str:
    """音色名只做展示，仍去掉控制字符并限长，避免奇怪的文件名来源。"""
    cleaned = re.sub(r"[\r\n\t/\\:\*\?\"<>|]", " ", str(name or "")).strip()
    return cleaned[:40]


def list_clone_voices() -> list[dict]:
    """按创建时间倒序列出已保存的克隆音色（不含音频内容）。"""
    entries = []
    for meta_file in _clone_voices_dir().glob("*.json"):
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            # 元数据损坏的条目直接跳过：列表页不应因单个坏文件崩掉。
            continue
        if isinstance(meta, dict) and _ID_PATTERN.match(str(meta.get("id", ""))):
            entries.append(meta)
    entries.sort(key=lambda item: item.get("created_at", 0), reverse=True)
    return entries


def save_clone_voice(
    name: str,
    wav_audio: bytes,
    *,
    duration: float | None = None,
) -> dict:
    """保存一段已通过校验的 WAV 参考音频，返回新音色的元数据。"""
    audio_bytes = bytes(wav_audio or b"")
    if not audio_bytes:
        raise ValueError("empty reference audio")

    audio_digest = hashlib.sha256(audio_bytes).hexdigest()
    # 同一副嗓子重复保存（内容完全一致）时不产生第二条记录。
    for existing in list_clone_voices():
        if existing.get("audio_digest") == audio_digest:
            existing["name"] = _safe_name(name) or existing["name"]
            _meta_path(existing["id"]).write_text(
                json.dumps(existing, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return existing

    voice_id = f"{int(time.time() * 1000):x}{audio_digest[:8]}"
    meta = {
        "id": voice_id,
        "name": _safe_name(name) or "我的声音",
        "created_at": int(time.time()),
        "duration": round(float(duration), 2) if isinstance(duration, (int, float)) else None,
        "audio_digest": audio_digest,
        "audio_size": len(audio_bytes),
    }
    _audio_path(voice_id).write_bytes(audio_bytes)
    _meta_path(voice_id).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return meta


def load_clone_voice_audio(voice_id: str) -> bytes | None:
    """读取某个已保存音色的 WAV 字节；不存在或已损坏时返回 None。"""
    if not _ID_PATTERN.match(str(voice_id or "")):
        return None
    audio_file = _audio_path(voice_id)
    if not audio_file.is_file():
        return None
    try:
        return audio_file.read_bytes()
    except OSError:
        return None


def delete_clone_voice(voice_id: str) -> bool:
    """删除一个已保存音色（元数据 + 音频），返回是否确实删除了条目。"""
    if not _ID_PATTERN.match(str(voice_id or "")):
        return False
    removed = False
    for target in (_meta_path(voice_id), _audio_path(voice_id)):
        try:
            if target.is_file():
                target.unlink()
                removed = True
        except OSError:
            # 删除失败不抛出：列表页下次仍会显示，用户可以重试。
            continue
    return removed
