"""智能体专用 API（/api/agent/*）。

给外部 AI 智能体调用的简化接口：参数扁平、返回直接、文档自解释。
认证：请求头 X-Agent-Key（在设置页生成，默认关闭）。
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/agent", tags=["agent"])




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


@router.get("/skill", summary="智能体：获取接入话术（一键复制用）")
def agent_skill():
    """返回一段话术文本：用户复制粘贴给智能体，智能体照着用 CLI 调接口。"""
    skill = """# 引知智影智能体接入说明

你是视频制作智能体，可以用 `inzir` 命令行调用引知智影软件来剪视频、做数字人视频。

## 前提
- 引知智影桌面端已启动（CLI 调的是本机 http://127.0.0.1:8765）
- `inzir` 在 PATH 里，或用完整路径调用

## 命令清单

### 1. 剪视频
inzir video "视频主题" [选项]
选项：
  --script "口播文案"    空=AI 按主题写
  --voice 音色ID          空=默认
  --template 模板名        auto 或 price_crash/knowledge/clean_news/beat_story/home_vlog
  --count N              版本数 1~5，默认 1
  --aspect 9:16          9:16 竖屏 / 16:9 横屏
  --bgm auto             auto/none/音乐名
  --wait                 提交后等待完成（返回成片地址）
返回：task_id（任务 ID）

### 2. 等待完成（拿成片）
inzir wait <task_id> [--timeout 1800]

### 3. 查任务状态
inzir status <task_id>

### 4. 可用音色
inzir voices

### 5. 数字人形象列表
inzir avatars

### 6. 做数字人视频
inzir digital-human --avatar <形象ID> --script "口播文案" [--voice 音色ID]

### 7. 已做好的作品
inzir works [--limit 20]

## 典型流程
1. inzir video "三亚到武汉汽车托运多少钱" --count 3 --wait
2. 拿到 video_urls，成片地址直接可用

## 备选：HTTP 接口（CLI 不可用时）
- POST http://127.0.0.1:8765/api/agent/video
- GET  http://127.0.0.1:8765/api/agent/tasks/{task_id}
- 文档：http://127.0.0.1:8765/api/docs
"""
    return {"code": 0, "data": {"skill": skill}}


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
def agent_create_video(body: AgentVideoRequest):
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
def agent_get_task(task_id: str):
    from client_api.routers import tasks as tasks_router
    return tasks_router.get_task(task_id)


@router.get("/voices", summary="智能体：可用音色列表")
def agent_voices(_ok=Header(None)):
    from client_api.routers import voice as voice_router
    return voice_router.list_voices()


@router.get("/avatars", summary="智能体：数字人形象列表")
def agent_avatars(_ok=Header(None)):
    from client_api.routers import digital_human as dh_router
    return dh_router.list_avatars()


@router.post("/digital-human", summary="智能体：做数字人视频")
def agent_dh(body: AgentDhRequest):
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
    from client_api.routers import works as works_router
    result = works_router.list_works()
    data = result.get("data", result) if isinstance(result, dict) else result
    if isinstance(data, list):
        return {"code": 0, "data": data[:limit]}
    return result
