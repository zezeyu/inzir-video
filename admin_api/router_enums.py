"""路由：枚举字典（DEV 第 3 章，登录外开放：渲染层首屏就要）。"""

from __future__ import annotations

from fastapi import APIRouter

from admin_api import enums_data
from admin_api.schemas import ok

router = APIRouter(tags=["enums"])


@router.get("/enums")
def get_enums() -> dict:
    return ok(enums_data.all_enums())
