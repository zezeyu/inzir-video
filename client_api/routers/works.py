"""作品：列表 / 登记 / 改名 / 移除。"""

from __future__ import annotations

from fastapi import APIRouter
from loguru import logger

from .. import engine
from ..errors import NOT_FOUND, BizError, ok
from ..schemas import WorkRenameRequest, WorkUpsertRequest

router = APIRouter(prefix="/works", tags=["works"])


def _work_view(work) -> dict:
    data = work.model_dump()
    if work.is_available and work.video_path:
        data["media_url"] = f"/media/workfile/{work.id}"
    return data


@router.get("", summary="作品列表")
def list_works() -> dict:
    works = [work for work in engine.get_library().list_local_works() if work.is_available]
    return ok([_work_view(w) for w in works])


@router.get("/{work_id}", summary="作品详情")
def get_work(work_id: str) -> dict:
    work = engine.get_library().get_local_work(work_id)
    if not work:
        raise NOT_FOUND("该作品")
    return ok(_work_view(work))


@router.post("", summary="登记/更新作品")
def upsert_work(body: WorkUpsertRequest) -> dict:
    lib = engine.get_library()
    try:
        work = lib.upsert_local_work(
            {
                "id": body.id,
                "title": body.title,
                "cover_path": body.cover_path,
                "video_path": body.video_path,
                "task_id": body.task_id,
                "merchant_profile_id": body.merchant_profile_id,
            }
        )
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api upsert work failed: {exc}")
        raise BizError(50001, "保存失败，请稍后重试", 500)
    return ok(_work_view(work))


@router.patch("/{work_id}", summary="作品改名")
def rename_work(work_id: str, body: WorkRenameRequest) -> dict:
    title = (body.title or "").strip()
    if not title:
        raise BizError(42201, "标题不能为空", 422)
    work = engine.get_library().rename_local_work(work_id, title)
    if not work:
        raise NOT_FOUND("该作品")
    return ok(_work_view(work))


@router.delete("/{work_id}", summary="移除作品")
def remove_work(work_id: str) -> dict:
    removed = engine.get_library().remove_local_work(work_id)
    if not removed:
        raise NOT_FOUND("该作品")
    return ok({"work_id": work_id})
