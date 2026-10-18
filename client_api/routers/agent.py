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
    clone_voice_id: str = Field("", description="克隆音色 ID（我的声音，有值时覆盖 voice）")
    voice_rate: float = Field(1.25, description="语速，默认 1.25")
    template: str = Field("auto", description="包装模板：auto 或 price_crash/knowledge/clean_news/beat_story/home_vlog")
    video_count: int = Field(1, ge=1, le=5, description="版本数 1~5")
    aspect: str = Field("9:16", description="画幅：9:16 竖屏 / 16:9 横屏")
    bgm: str = Field("auto", description="背景音乐：auto/none/音乐名")
    bgm_volume: float = Field(0.45, description="BGM 音量 0~1，默认 0.45")
    # 细剪
    transition: str = Field("", description="转场动画：Shuffle/FadeIn/FadeOut/SlideIn/SlideOut/ZoomIn/ZoomOut/FlashIn/FlashOut/BlurIn/BlurOut，空=模板默认")
    subtitle_color: str = Field("", description="字幕颜色，如 #FFFFFF，空=默认")
    subtitle_size: int = Field(0, description="字幕字号，0=默认")
    subtitle_pos: str = Field("", description="字幕位置：top/bottom/center，空=默认")
    font: str = Field("", description="字幕字体文件名，空=默认")
    highlight: str = Field("", description="花字样式：none/block/marker/color，空=默认")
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
  --clone-voice ID        克隆音色（我的声音），有值时覆盖 --voice
  --voice-rate 1.25       语速，默认 1.25
  --template 模板名        auto 或 price_crash/knowledge/clean_news/beat_story/home_vlog
  --count N              版本数 1~5，默认 1
  --aspect 9:16          9:16 竖屏 / 16:9 横屏
  --bgm auto             auto/none/音乐名
  --bgm-volume 0.45      BGM 音量 0~1，默认 0.45
  --transition 转场       Shuffle/FadeIn/FadeOut/SlideIn/SlideOut/ZoomIn/ZoomOut/FlashIn/FlashOut/BlurIn/BlurOut，空=模板默认
  --subtitle-color "#FFFFFF"  字幕颜色，空=默认
  --subtitle-size 60     字幕字号，0=默认
  --subtitle-pos bottom  字幕位置 top/bottom/center，空=默认
  --font 字体文件         字幕字体，空=默认
  --highlight 样式        花字 none/block/marker/color，空=默认
  --wait                 提交后等待完成（返回成片地址）
返回：task_id（任务 ID）

### 2. 等待完成（拿成片）
inzir wait <task_id> [--timeout 1800]

### 3. 查任务状态
inzir status <task_id>

### 4. 可用音色
inzir voices

### 5. 克隆音色（我的声音）
inzir clone-voices                      # 列表
inzir clone-voice <音频文件> --name "我的声音"   # 上传 10~30 秒样本克隆

### 6. 数字人形象列表
inzir avatars

### 7. 做数字人视频
inzir digital-human --avatar <形象ID> --script "口播文案" [--voice 音色ID]

### 8. 已做好的作品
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
            "clone_voices": "GET /api/agent/clone-voices — 克隆音色（我的声音）列表",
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
        "clone_voice_id": body.clone_voice_id,
        "voice_rate": body.voice_rate,
        "packaging_template": body.template,
        "video_count": body.video_count,
        "video_aspect": body.aspect,
        "bgm_type": "auto" if body.bgm == "auto" else ("none" if body.bgm == "none" else "custom"),
        "bgm_file": "" if body.bgm in ("auto", "none") else body.bgm,
        "bgm_volume": body.bgm_volume,
        # 细剪
        "video_transition_mode": body.transition or None,
        "text_fore_color": body.subtitle_color or None,
        "font_size": body.subtitle_size or None,
        "subtitle_position": body.subtitle_pos or None,
        "font_name": body.font or None,
        "subtitle_highlight_style": body.highlight or None,
    }
    # 复用 tasks 的创建逻辑（过滤空值，None/"" 都不传）
    from client_api.schemas import TaskSubmitRequest
    keep = {"video_script", "voice_name", "bgm_file"}
    req = TaskSubmitRequest(**{k: v for k, v in inner.items() if v is not None and (v != "" or k in keep)})
    result = tasks_router.create_task(req)
    return result


@router.get("/tasks/{task_id}", summary="智能体：查任务进度/拿成片")
def agent_get_task(task_id: str):
    from client_api.routers import tasks as tasks_router
    return tasks_router.get_task(task_id)


@router.get("/voices", summary="智能体：可用音色列表")
def agent_voices():
    from client_api.routers import voice as voice_router
    return voice_router.list_voices()


@router.get("/avatars", summary="智能体：数字人形象列表")
def agent_avatars():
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


@router.get("/clone-voices", summary="智能体：克隆音色（我的声音）列表")
def agent_clone_voices():
    from client_api.routers import voice as voice_router
    return voice_router.list_cloned_voices()


@router.get("/works", summary="智能体：已做好的作品列表")
def agent_works(limit: int = 20):
    from client_api.routers import works as works_router
    result = works_router.list_works()
    data = result.get("data", result) if isinstance(result, dict) else result
    if isinstance(data, list):
        return {"code": 0, "data": data[:limit]}
    return result
