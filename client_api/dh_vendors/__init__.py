"""数字人供应商注册表。"""
from __future__ import annotations

from .base import DHVendor, SynthesizeRequest, TaskStatus
from .duix import DuixVendor
from .tencent import TencentVendor

_VENDORS: dict[str, DHVendor] = {
    "duix": DuixVendor(),
    "tencent": TencentVendor(),
}

DEFAULT_VENDOR = "duix"


def list_vendors() -> list[dict]:
    return [
        {
            "id": v.vendor_id,
            "label": v.label,
            "api_key_url": v.api_key_url,
            "configured": v.is_configured(),
            "masked_key": v.masked_key(),
        }
        for v in _VENDORS.values()
    ]


def get_vendor(vendor_id: str) -> DHVendor:
    v = _VENDORS.get(vendor_id or DEFAULT_VENDOR)
    if v is None:
        raise ValueError(f"未知供应商: {vendor_id}")
    return v


__all__ = ["DHVendor", "SynthesizeRequest", "TaskStatus", "list_vendors", "get_vendor", "DEFAULT_VENDOR"]
