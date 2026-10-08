"""声音克隆的云端链路（附录 B-3：永不让商家电脑跑模型）。

起步档：VoxCPM 云 API（ModelBest 官方 cloud 或第三方转售，配音+克隆
成本≈分/毛级；引擎已接，直接配 api_key/model_id/base_url 即用）。
备份档（后话）：Fish Audio / MiniMax 付费云（防单点）。
降本档（后话）：自部署 VoxCPM（声纹不出自家服务器）。

切换时只换这里的实现，``provider`` 字段留在音色元数据里，用户界面无感。
"""

from __future__ import annotations

from app.config import config
from app.services import voice

# 起步档：VoxCPM 云 API
CLONE_PROVIDER = "voxcpm"


def is_clone_configured() -> bool:
    """克隆服务是否配好（VoxCPM 云：api_key + model_id）。"""
    return bool(voice.is_voxcpm_configured())


def save_clone_config(api_key: str, model_id: str, base_url: str = "") -> None:
    """保存 VoxCPM 云配置（落 config.toml 现有键，不新增格式）。"""
    if api_key.strip():
        config.voxcpm["api_key"] = api_key.strip()
    if model_id.strip():
        config.voxcpm["model_id"] = model_id.strip()
    if base_url.strip():
        config.voxcpm["base_url"] = base_url.strip()
    config.save_config()
