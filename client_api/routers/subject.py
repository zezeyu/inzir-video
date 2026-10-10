"""主题框翻译端点（Electron wizard step2 实时校验用）。"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .. import engine
from ..errors import ok
from ..subject_intent import SubjectIntent, understand_subject

router = APIRouter(prefix="/subject", tags=["subject"])


class PreviewRequest(BaseModel):
    subject: str = Field("", description="用户主题框原文")
    script: str = Field("", description="可选：AI 已写文案片段（帮助 LLM 理解上下文）")


def _intent_to_payload(intent: SubjectIntent) -> dict:
    return {
        "title_lines": intent.title_lines,
        "target_duration_seconds": intent.target_duration_seconds,
        "language_register": intent.language_register,
        "key_phrases": intent.key_phrases,
        "raw_constraints": intent.raw_constraints,
        "ai_ok": intent.ai_ok,
        "hint": intent.hint or (
            engine.zh("Subject Intent Ok")
            if intent.ai_ok
            else engine.zh("Subject Intent Retry")
        ),
    }


@router.post("/preview", summary="主题框实时翻译（包装层；不动引擎一行）")
def preview_subject(req: PreviewRequest) -> dict:
    intent = understand_subject(req.subject, req.script)
    return ok({"intent": _intent_to_payload(intent)})
