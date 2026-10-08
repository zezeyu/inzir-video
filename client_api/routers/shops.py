"""店铺档案：列表 / 新建 / 修改 / 删除。"""

from __future__ import annotations

from fastapi import APIRouter
from loguru import logger

from .. import engine
from ..errors import NOT_FOUND, BizError, ok
from ..schemas import ShopCreateRequest, ShopUpdateRequest

router = APIRouter(prefix="/shops", tags=["shops"])


@router.get("", summary="店铺列表")
def list_shops() -> dict:
    profiles = engine.get_library().list_merchant_profiles()
    return ok([p.model_dump() for p in profiles])


@router.get("/{profile_id}", summary="店铺详情")
def get_shop(profile_id: str) -> dict:
    profile = engine.get_library().get_merchant_profile(profile_id)
    if not profile:
        raise NOT_FOUND("该店铺")
    return ok(profile.model_dump())


@router.post("", summary="新建店铺")
def create_shop(body: ShopCreateRequest) -> dict:
    name = (body.name or "").strip()
    if not name:
        raise BizError(42201, "店铺名字不能为空", 422)
    lib = engine.get_library()
    try:
        profile = lib.create_merchant_profile(body.model_dump())
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api create shop failed: {exc}")
        raise BizError(50001, "保存失败，请稍后重试", 500)
    return ok(profile.model_dump())


@router.put("/{profile_id}", summary="修改店铺")
def update_shop(profile_id: str, body: ShopUpdateRequest) -> dict:
    lib = engine.get_library()
    current = lib.get_merchant_profile(profile_id)
    if not current:
        raise NOT_FOUND("该店铺")
    # 引擎是全量替换语义：用当前值补齐未传字段，避免清空
    merged = current.model_dump()
    for k, v in body.model_dump().items():
        if v is not None:
            merged[k] = v
    try:
        profile = lib.update_merchant_profile(profile_id, merged)
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api update shop failed: {exc}")
        raise BizError(50001, "保存失败，请稍后重试", 500)
    if not profile:
        raise NOT_FOUND("该店铺")
    return ok(profile.model_dump())


@router.delete("/{profile_id}", summary="删除店铺")
def delete_shop(profile_id: str) -> dict:
    deleted = engine.get_library().delete_merchant_profile(profile_id)
    if not deleted:
        raise NOT_FOUND("该店铺")
    return ok({"profile_id": profile_id})
