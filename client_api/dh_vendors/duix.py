"""Duix 云 API 供应商（极速克隆API服务 · 口播视频批量出片）。

凭证：~/.config/inzir-video/duix_api.json {api_key, api_base}（600 权限）。
当前为接口骨架：submit/query 的真实 HTTP 调用待拿到试用凭证后按
docs.duix.com 的实际字段补全；未配置时所有调用抛人话 ValueError，
不编造成功（数据纪律）。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from .base import DHVendor, SynthesizeRequest, TaskStatus


def _cfg_file() -> Path:
    base = os.environ.get("INZIR_DATA_DIR") or os.path.expanduser("~/.config/inzir-video")
    return Path(base) / "duix_api.json"


def load_config() -> dict:
    f = _cfg_file()
    if not f.exists():
        return {}
    try:
        return json.loads(f.read_text())
    except Exception:
        return {}


def save_config(api_key: str, api_base: str = "") -> None:
    f = _cfg_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    if api_key.strip():
        cfg["api_key"] = api_key.strip()
    if api_base.strip():
        cfg["api_base"] = api_base.strip()
    f.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    try:
        os.chmod(f, 0o600)
    except Exception:
        pass


class DuixVendor(DHVendor):
    vendor_id = "duix"
    label = "Duix 云（口播克隆 · 批量出片）"
    api_key_url = "https://duix.com/"

    def is_configured(self) -> bool:
        return bool(load_config().get("api_key"))

    def masked_key(self) -> str:
        k = load_config().get("api_key", "")
        if len(k) > 8:
            return f"{k[:4]}****{k[-4:]}"
        return "****" if k else ""

    def _api_base(self) -> str:
        return (load_config().get("api_base") or "https://api.duix.com").rstrip("/")

    def submit(self, req: SynthesizeRequest) -> str:
        cfg = load_config()
        if not cfg.get("api_key"):
            raise ValueError("Duix 云API 未配置（需实名申请），请先在数字人页配置")
        if not req.text.strip():
            raise ValueError("口播文案不能为空")
        if len(req.text) > 150:
            raise ValueError(f"文案 {len(req.text)} 字超限（≤150字），请精简后重试")
        # TODO(凭证到位后)：按 docs.duix.com 实现真实 HTTP 提交，
        # 返回供应商 task_id。当前抛明确异常，不编造 task_id。
        raise ValueError(
            "Duix 云API 接口字段待试用凭证到位后联调（docs.duix.com），"
            "当前仅保存配置，不发起真实合成"
        )

    def query(self, vendor_task_id: str) -> TaskStatus:
        # TODO(凭证到位后)：实现真实轮询
        return TaskStatus(status="processing", progress=0.0,
                          error="Duix 接口待联调", error_category="api_error")
