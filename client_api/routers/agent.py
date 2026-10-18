"""智能体专用 API（/api/agent/*）。

给外部 AI 智能体调用的简化接口：参数扁平、返回直接、文档自解释。
认证：请求头 X-Agent-Key（在设置页生成，默认关闭）。
"""
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from typing import Optional

router = APIRouter(prefix="/api/agent", tags=["agent"])


def _check_key(x_agent_key: Optional[str] = Header(None, alias="X-Agent-Key")):
    """校验智能体 API Key。未配置则拒绝。"""
    from app.config import config
    expected = str(config.ui.get("agent_api_key", "") or "").strip()
    if not expected:
        raise HTTPException(403, "智能体 API 未启用，请在设置页生成 API Key")
    if x_agent_key != expected:
        raise HTTPException(401, "API Key 无效")
    return True


class AgentVideoRequest(BaseModel):
    """智能体剪视频：一句话讲清要什么。"""
    subject: str = Field(..., description="视频主题，如：海口到北京汽车托运报价")
    script: str = Field("", description="口播文案（空=AI 按主题写）")
    voice: str = Field("", description="音色 ID（空=默认）")
    template: str = Field("auto", description="包装模板：auto 或 price_crash/knowledge/clean_news/beat_story/home_vlog")
    video_count: int = Field(1, ge=1, le=5, description="版本数 1~5")
    aspect: str = Field("9:16", description="画幅：9:16 竖屏 / 16:9 横屏")
    bgm: str = Field("auto", description="背景音乐：auto/none/音乐名")
    callback_url: str = Field("", description="完成回调 URL（空=轮询查询）")


class AgentDhRequest(BaseModel):
    """智能体做数字人视频。"""
    avatar_id: str = Field(..., description="数字人形象 ID（GET /api/agent/avatars 查）")
    script: str = Field(..., description="口播文案")
    voice: str = Field("", description="音色 ID（空=形象默认）")


@router.get("/key", summary="智能体：查询 Key 状态")
def key_status():
    from app.config import config
    k = str(config.ui.get("agent_api_key", "") or "")
    if not k:
        return {"code": 0, "data": {"has_key": False, "masked": ""}}
    return {"code": 0, "data": {"has_key": True, "masked": k[:4] + "****" + k[-4:] if len(k) > 8 else "****"}}


@router.post("/key/generate", summary="智能体：生成新的 API Key")
def key_generate():
    import secrets
    from app.config import config
    k = "izak_" + secrets.token_urlsafe(24)
    config.ui["agent_api_key"] = k
    config.save_config()
    return {"code": 0, "data": {"key": k}}


@router.post("/key/revoke", summary="智能体：停用 API Key")
def key_revoke():
    from app.config import config
    config.ui["agent_api_key"] = ""
    config.save_config()
    return {"code": 0, "message": "已停用"}


@router.get("/capabilities", summary="智能体能力清单（先调这个了解能干什么）")
def capabilities():
    return {
        "code": 0,
        "data": {
            "video": {
                "generate": "POST /api/agent/video — 按主题/文案剪视频",
                "status": "GET /api/agent/tasks/{task_id} — 查进度拿成片",
            },
            "digital_human": {
                "avatars": "GET /api/agent/avatars — 数字人形象列表",
                "generate": "POST /api/agent/digital-human — 生成数字人视频",
            },
            "voices": "GET /api/agent/voices — 可用音色列表",
            "works": "GET /api/agent/works — 已做好的作品",
        },
    }


@router.post("/video", summary="智能体：剪视频")
def agent_create_video(body: AgentVideoRequest, _ok=Header(None)):
    _check_key(_ok)
    from client_api.routers import tasks as tasks_router
    # 转调内部任务接口（参数映射）
    inner = {
        "subject": body.subject,
        "video_script": body.script,
        "video_script_prompt": "",
        "voice_name": body.voice,
        "packaging_template": body.template,
        "video_count": body.video_count,
        "video_aspect": body.aspect,
        "bgm_type": "auto" if body.bgm == "auto" else ("none" if body.bgm == "none" else "custom"),
        "bgm_file": "" if body.bgm in ("auto", "none") else body.bgm,
    }
    # 复用 tasks 的创建逻辑
    from client_api.schemas import TaskSubmitRequest
    req = TaskSubmitRequest(**{k: v for k, v in inner.items() if v != "" or k in ("video_script", "voice_name", "bgm_file")})
    result = tasks_router.create_task(req)
    return result


@router.get("/tasks/{task_id}", summary="智能体：查任务进度/拿成片")
def agent_get_task(task_id: str, _ok=Header(None)):
    _check_key(_ok)
    from client_api.routers import tasks as tasks_router
    return tasks_router.get_task(task_id)


@router.get("/voices", summary="智能体：可用音色列表")
def agent_voices(_ok=Header(None)):
    _check_key(_ok)
    from client_api.routers import voice as voice_router
    return voice_router.list_voices()


@router.get("/avatars", summary="智能体：数字人形象列表")
def agent_avatars(_ok=Header(None)):
    _check_key(_ok)
    from client_api.routers import digital_human as dh_router
    return dh_router.list_avatars()


@router.post("/digital-human", summary="智能体：做数字人视频")
def agent_dh(body: AgentDhRequest, _ok=Header(None)):
    _check_key(_ok)
    # 复用数字人合成任务（S7b 接口）
    from client_api.routers import digital_human as dh_router
    if hasattr(dh_router, "create_synthesis_task"):
        return dh_router.create_synthesis_task({
            "avatar_id": body.avatar_id,
            "script": body.script,
            "voice": body.voice,
        })
    raise HTTPException(501, "数字人合成功能未就绪（S7b 未交付）")


@router.get("/works", summary="智能体：已做好的作品列表")
def agent_works(_ok=Header(None), limit: int = 20):
    _check_key(_ok)
    from client_api.routers import works as works_router
    result = works_router.list_works()
    data = result.get("data", result) if isinstance(result, dict) else result
    if isinstance(data, list):
        return {"code": 0, "data": data[:limit]}
    return result
