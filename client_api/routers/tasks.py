"""任务：提交 / 查询 / 更新 / 列表 / SSE 进度事件。"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from loguru import logger

from app.services import state as sm

from .. import config as api_config
from .. import engine
from .quote import consume_paid_quote
from ..errors import NOT_FOUND, BizError, ok
from ..schemas import PageData, TaskPatchRequest, TaskSubmitRequest

router = APIRouter(prefix="/tasks", tags=["tasks"])

_ALLOWED_PATCH_FIELDS = {"title", "video_subject"}


@router.post("", summary="提交生成任务")
def create_task(body: TaskSubmitRequest) -> dict:
    try:
        consume_paid_quote(body)
        task_id = engine.submit_task(body)
    except BizError:
        raise
    except Exception as exc:  # noqa: BLE001 — 接口边界转统一错误信封
        logger.exception(f"client_api submit task failed: {exc}")
        raise BizError(50001, "提交失败，请稍后重试", 500)
    return ok({"task_id": task_id})


@router.get("", summary="任务列表")
def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> dict:
    tasks, total = sm.state.get_all_tasks(page, page_size)
    items = []
    for snap in tasks:
        view = engine.task_progress_view(dict(snap))
        items.append(view)
    # 最新提交的在前（内存态按插入序；取反向）
    items.reverse()
    return ok(PageData(items=items, total=total, page=page, page_size=page_size).model_dump())


@router.get("/{task_id}", summary="任务快照")
def get_task(task_id: str) -> dict:
    snap = engine.get_task_snapshot(task_id)
    if not snap:
        raise NOT_FOUND("该任务")
    return ok(engine.task_progress_view(snap))


@router.patch("/{task_id}", summary="更新任务（如改名）")
def patch_task(task_id: str, body: TaskPatchRequest) -> dict:
    updates = {
        k: v for k, v in body.model_dump().items()
        if k in _ALLOWED_PATCH_FIELDS and v is not None
    }
    if not updates:
        raise BizError(42201, "没有可更新的内容", 422)
    changed = sm.state.patch_task(task_id, **updates)
    if not changed:
        raise NOT_FOUND("该任务")
    return ok({"task_id": task_id, **updates})


@router.get("/{task_id}/events", summary="任务进度 SSE")
async def task_events(task_id: str):
    snap = engine.get_task_snapshot(task_id)
    if not snap:
        raise NOT_FOUND("该任务")

    async def event_stream():
        last_payload = ""
        idle = 0.0
        while True:
            snap_now = engine.get_task_snapshot(task_id)
            if not snap_now:
                yield f"event: gone\ndata: {json.dumps({'task_id': task_id}, ensure_ascii=False)}\n\n"
                return
            view = engine.task_progress_view(snap_now)
            payload = json.dumps(view, ensure_ascii=False, default=str)
            if payload != last_payload:
                last_payload = payload
                idle = 0.0
                yield f"data: {payload}\n\n"
                if view["status"] in ("done", "failed"):
                    return
            else:
                idle += api_config.SSE_POLL_INTERVAL
                if idle >= api_config.SSE_HEARTBEAT_INTERVAL:
                    idle = 0.0
                    yield ": ping\n\n"
            await asyncio.sleep(api_config.SSE_POLL_INTERVAL)

    return StreamingResponse(event_stream(), media_type="text/event-stream")
