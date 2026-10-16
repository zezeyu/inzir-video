"""腾讯智影供应商（备选 · 自助控制台开通）。

凭证：~/.config/inzir-video/tencent_zhiying.json {secret_id, secret_key, region}（600 权限）。
腾讯云自助开通：cloud.tencent.com → 智影 → API 密钥管理，无需商务邮件。

当前为接口骨架：真实调用待自助开 key 后按腾讯云 API 字段补全；
未配置时抛人话 ValueError，不编造成功。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .base import DHVendor, SynthesizeRequest, TaskStatus


def _cfg_file() -> Path:
    base = os.environ.get("INZIR_DATA_DIR") or os.path.expanduser("~/.config/inzir-video")
    return Path(base) / "tencent_zhiying.json"


def load_config() -> dict:
    f = _cfg_file()
    if not f.exists():
        return {}
    try:
        return json.loads(f.read_text())
    except Exception:
        return {}


def save_config(secret_id: str, secret_key: str, region: str = "") -> None:
    f = _cfg_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    if secret_id.strip():
        cfg["secret_id"] = secret_id.strip()
    if secret_key.strip():
        cfg["secret_key"] = secret_key.strip()
    if region.strip():
        cfg["region"] = region.strip()
    f.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    try:
        os.chmod(f, 0o600)
    except Exception:
        pass


class TencentVendor(DHVendor):
    vendor_id = "tencent"
    label = "腾讯智影（自助开通 · 照片可生成）"
    # 官网产品页链接待用户在控制台确认后补；当前走控制台搜索"智影"
    api_key_url = ""

    def is_configured(self) -> bool:
        cfg = load_config()
        return bool(cfg.get("secret_id") and cfg.get("secret_key"))

    def masked_key(self) -> str:
        k = load_config().get("secret_id", "")
        if len(k) > 8:
            return f"{k[:4]}****{k[-4:]}"
        return "****" if k else ""

    def submit(self, req: SynthesizeRequest) -> str:
        cfg = load_config()
        if not (cfg.get("secret_id") and cfg.get("secret_key")):
            raise ValueError("腾讯智影未配置（需在腾讯云控制台开通并填 SecretId/SecretKey）")
        if not req.text.strip():
            raise ValueError("口播文案不能为空")
        if len(req.text) > 150:
            raise ValueError(f"文案 {len(req.text)} 字超限（≤150字），请精简后重试")
        # TODO(key 到位后)：按腾讯云智影 API 实现真实提交
        raise ValueError(
            "腾讯智影接口字段待自助开 key 后联调，当前仅保存配置，不发起真实合成"
        )

    def query(self, vendor_task_id: str) -> TaskStatus:
        return TaskStatus(status="processing", progress=0.0,
                          error="腾讯智影接口待联调", error_category="api_error")
