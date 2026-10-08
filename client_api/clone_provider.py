"""声音克隆的云端链路（附录 B-3：永不让商家电脑跑模型）。

起步档：Fish Audio 付费云 API（建声模型 + 云端合成）。
成本档（后话）：自部署 VoxCPM。切换时只换这里的实现，
``provider`` 字段留在音色元数据里，用户界面无感。
"""

from __future__ import annotations

import httpx
from loguru import logger

from app.config import config
from app.services import voice

FISH_AUDIO_MODEL_URL = "https://api.fish.audio/model"
_REQUEST_TIMEOUT = 120.0


def is_clone_configured() -> bool:
    """克隆服务是否配好（起步档：Fish Audio 口令）。"""
    return bool(voice.get_fish_audio_api_key())


def create_cloud_voice(name: str, wav_bytes: bytes) -> str:
    """把 10~30 秒样本建成 Fish Audio 云端声模型，返回 provider_voice_id。

    抛 ValueError（人话）或 RuntimeError（需重试/查配置）。
    """
    api_key = voice.get_fish_audio_api_key()
    if not api_key:
        raise RuntimeError("Fish Audio 还没配置，去设置 → 声音引擎里填好口令再来")
    try:
        resp = httpx.post(
            FISH_AUDIO_MODEL_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            files={"voices": ("sample.wav", wav_bytes, "audio/wav")},
            data={
                "type": "tts",
                "title": (name or "我的声音")[:80],
                "train_mode": "fast",
                "visibility": "private",
            },
            timeout=_REQUEST_TIMEOUT,
        )
    except httpx.HTTPError as exc:
        logger.warning(f"fish audio create model network failed: {exc}")
        raise RuntimeError("连不上 Fish Audio，检查网络后重试")
    if resp.status_code == 401:
        raise ValueError("Fish Audio 口令不对，去设置里检查一下")
    if resp.status_code not in (200, 201):
        logger.warning(
            f"fish audio create model failed: status={resp.status_code} body={resp.text[:300]}"
        )
        raise RuntimeError("云端建声失败，稍后重试")
    try:
        model_id = str(resp.json().get("_id") or "").strip()
    except ValueError:
        model_id = ""
    if not model_id:
        raise RuntimeError("云端建声返回异常，稍后重试")
    logger.info(f"fish audio voice model created: id={model_id}")
    return model_id


def delete_cloud_voice(provider_voice_id: str) -> None:
    """删除云端声模型（尽力而为，失败只记日志）。"""
    api_key = voice.get_fish_audio_api_key()
    if not api_key or not provider_voice_id:
        return
    try:
        resp = httpx.delete(
            f"{FISH_AUDIO_MODEL_URL}/{provider_voice_id}",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=30.0,
        )
        if resp.status_code not in (200, 204, 404):
            logger.warning(f"fish audio delete model failed: status={resp.status_code}")
    except httpx.HTTPError as exc:
        logger.warning(f"fish audio delete model network failed: {exc}")


def save_clone_api_key(api_key: str) -> None:
    """保存 Fish Audio 口令（落 config.toml 现有键，不新增格式）。"""
    config.fish_audio["api_key"] = api_key.strip()
    config.save_config()
