"""数字人供应商抽象层（S7b 双供应商：Duix 云 API / 腾讯智影）。

设计参考 JY_IPAgent avatar/heygem.py：
- 统一 submit/query/cancel 接口，供应商可插拔
- 状态码归一化：pending / processing / done / failed
- 凭证走服务端 600 文件，客户永不配 key
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SynthesizeRequest:
    """合成请求（供应商无关）。"""
    avatar_id: str          # 我们侧形象 ID
    vendor_avatar_id: str = ""  # 供应商侧形象 ID（克隆成功后回填）
    text: str = ""          # 口播文案（≤150字，调用方已校验）
    # 预留：voice_id / resolution / callback_url


@dataclass
class TaskStatus:
    """任务状态（归一化）。"""
    status: str  # pending | processing | done | failed | cancelled
    progress: float = 0.0  # 0~100
    video_url: str = ""    # done 时成品地址（http 或本地路径）
    error: str = ""        # failed 时人话
    error_category: str = ""  # content | quota | timeout | api_error | cancelled


class DHVendor(ABC):
    """数字人供应商基类。"""

    vendor_id: str = ""
    label: str = ""
    # 官网申请入口（前端"去官网申请 ↗"用）
    api_key_url: str = ""

    @abstractmethod
    def is_configured(self) -> bool:
        """凭证是否配好。"""

    @abstractmethod
    def masked_key(self) -> str:
        """掩码 key（前端展示）。"""

    @abstractmethod
    def submit(self, req: SynthesizeRequest) -> str:
        """提交合成，返回供应商侧 task_id。未配置/参数非法抛 ValueError（人话）。"""

    @abstractmethod
    def query(self, vendor_task_id: str) -> TaskStatus:
        """查询任务状态（轮询用）。"""

    def cancel(self, vendor_task_id: str) -> bool:
        """取消任务（尽力）。"""
        return False

    def estimate_seconds(self, text: str) -> float:
        """按文案估算成片时长（中文约 3.3 字/秒）。"""
        n = len(text.strip())
        return round(n / 3.3, 1) if n else 0.0
