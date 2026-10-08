import base64
import hashlib
import html
import io
import json
import math
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import webbrowser
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

import requests
import streamlit as st
from loguru import logger
from streamlit_tour import Tour

# WebUI 作为独立入口运行时，需要让项目根目录优先于第三方依赖，
# 避免依赖中的同名 app 包遮蔽 MoneyPrinterTurbo 自己的 app 包。
root_dir = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if root_dir in sys.path:
    sys.path.remove(root_dir)
sys.path.insert(0, root_dir)

from app.config import config
from app.models import const
from app.models.llm_provider import (
    DEFAULT_LLM_PROVIDER_ID,
    LLM_PROVIDER_REGISTRY,
    get_llm_provider,
    normalize_provider_override,
)
from app.models.local_library import (
    LocalAssetDraft,
    LocalWork,
    MerchantProfile,
    MerchantProfileDraft,
)
from app.models.schema import (
    MaterialInfo,
    VideoAspect,
    VideoConcatMode,
    VideoFitMode,
    VideoParams,
    VideoTransitionMode,
)
from app.services import bgm as bgm_service
from app.services import clone_voices
from app.services.local_library import (
    LocalLibrary,
    build_work_restore_params,
    combine_script_requirements,
    import_local_folder,
    record_generated_works,
)
from app.services import quick_publish
try:
    from app.services import thumbnail
except Exception:  # noqa: BLE001 — 封面只是展示增强：模块缺失/损坏时降级纯色封面，绝不让整页崩溃（打包事故实测）
    thumbnail = None
from app.services import diagnostics as diagnostics_service
from app.services import demo_content
from app.services import director
from app.services import output_templates
from app.services import packaging_templates
from app.services import script_compliance
from app.services import text_templates
from app.services import industry_inference
from app.services import style_inference
from app.services import (
    cache_manager,
    llm,
    loomloom,
    material,
    metaso_minimax,
    muapi,
    ofox,
    subtitle,
    trending,
    video,
    volcengine_seedance,
    voice,
    webui_task,
)
from app.services import elevenlabs_music as elevenlabs_music_service
from app.services import sonilo as sonilo_service
from app.services import state as sm
from app.services import task as tm
from app.services import task_failure
from app.services import version_checker
from app.services import voice_display
from app.utils.logging_utils import configure_file_logger, configure_terminal_logger
from app.utils import utils

st.set_page_config(
    page_title=config.project_name,
    page_icon=config.page_icon,
    layout="wide",
    initial_sidebar_state="auto",
    menu_items={
        "Get help": config.support_url,
        "Report a bug": config.support_url,
        "About": (
            f"# {config.project_name}\n{config.project_description}\n\n"
            "基于 MoneyPrinterTurbo 开源引擎构建，第三方许可信息见产品说明。"
        ),
    },
)


# Streamlit 1.59 会在页面右上角默认展示 Deploy、skills nudge 等平台入口。
# MoneyPrinterTurbo 是面向终端用户的本地工具，这些入口会造成顶部大块空白，
# 也会让新用户误以为需要安装额外组件。这里统一隐藏 Streamlit 平台工具栏，
# 并压缩主容器顶部留白，只保留项目自己的标题、语言选择和业务设置区域。
style_file = Path(__file__).with_name("styles.css")
streamlit_style = f"<style>{style_file.read_text(encoding='utf-8')}</style>"
st.markdown(streamlit_style, unsafe_allow_html=True)
# 定义资源目录
font_dir = os.path.join(root_dir, "resource", "fonts")
song_dir = os.path.join(root_dir, "resource", "songs")
i18n_dir = os.path.join(root_dir, "webui", "i18n")
config_file = os.path.join(root_dir, "webui", ".streamlit", "webui.toml")
# 语言列表必须在会话状态初始化前可用，首次访问时才能把浏览器 locale 映射到
# 项目真正支持的语言；自动识别结果只进入当前会话，不修改全局配置。
locales = utils.load_locales(i18n_dir)
DEFAULT_CHATTERBOX_BASE_URL = "http://127.0.0.1:4123/v1"
DEFAULT_CHATTERBOX_MODEL = "chatterbox"
DEFAULT_CHATTERBOX_VOICES = ["default-Female"]
DEFAULT_KOKORO_BASE_URL = "http://127.0.0.1:8880/v1"
DEFAULT_KOKORO_MODEL = "kokoro"
# empty = ask the server for its voice list (GET {base_url}/audio/voices)
DEFAULT_KOKORO_VOICES: list[str] = []
DEFAULT_VOXCPM_BASE_URL = voice.VOXCPM_DEFAULT_BASE_URL
DEFAULT_VOXCPM_VOICE = voice.VOXCPM_DEFAULT_VOICE
VOXCPM_REFERENCE_AUDIO_SESSION_KEY = "voxcpm_reference_audio"
VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY = "voxcpm_reference_audio_error"
VOXCPM_PROMPT_AUDIO_SESSION_KEY = "voxcpm_prompt_audio"
VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY = "voxcpm_prompt_audio_error"
VOXCPM_PROMPT_TEXT_SESSION_KEY = "voxcpm_prompt_text_input"
VOXCPM_HIGH_FIDELITY_SESSION_KEY = "voxcpm_high_fidelity_enabled"
VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY = "voxcpm_separate_prompt_audio_enabled"
VOXCPM_PROMPT_EXAMPLE_MODE_SESSION_KEY = "voxcpm_prompt_example_mode"
ONBOARDING_TOUR_KEY = "mpt-onboarding-v1"
CUSTOM_LLM_ENDPOINT_ID = "custom"
VOICE_MODE_TTS = "tts"
VOICE_MODE_UPLOAD = "upload"
VOICE_MODE_NONE = "none"
NO_MERCHANT_PROFILE_ID = "__none__"
LOOMLOOM_MAX_POLL_FAILURES = 5
# WebUI 按素材能力分组展示视频来源，但底层仍保存原有 video_source 值。
# AI 视频组与设置页共用同一业务顺序：合作服务商优先，并按秘塔、OFox、
# 胜算云、火山引擎排列；其余服务随后展示。这样两个入口的顺序一致，同时
# 不改变 config.toml、历史任务和 API 请求中的字段语义，旧用户无需迁移配置。
VIDEO_SOURCE_GROUPS = {
    "stock_video": ("pexels", "pixabay", "coverr"),
    "ai_video": (
        "metaso_minimax",
        "ofox",
        "loomloom",
        "volcengine_seedance",
        "wavespeed",
        "muapi",
    ),
    "ai_image": ("openai_image",),
    "local": ("local",),
}
# 素材设置与视频来源说明共用同一个官网入口，避免两个位置的链接不一致。
OFOX_API_KEY_URL = "https://ofox.ai/"
# “默认”是 WebUI 专用哨兵，不会写入 config.toml，也不会传给 FFmpeg。
# 后端在 video_codec 未配置时继续采用稳定的 libx264；单独保留该哨兵可以区分
# “跟随项目默认策略”和“用户明确固定 libx264”，便于未来安全调整默认策略。
DEFAULT_VIDEO_CODEC_OPTION = "__default__"
# LoomLoom 的能力接口只返回模型 ID 和展示名，不提供价格。这里仅维护用户确认过
# 的参考价，用于帮助选择模型；最终费用按实际模型调用结算。别名同时覆盖
# 当前展示名和常见模型 ID，未收录的新模型会自然返回空价格，不影响选择或报价。
LOOMLOOM_VIDEO_MODEL_PRICES = (
    (("veo31fast", "googleveo31fastpreview"), "￥0.700/秒", "￥0.700/秒"),
    (
        (
            "通义万相22图生视频fastlora",
            "通义万相22文生视频fastlora",
            "tongyiwanxiang22i2vfastlora",
            "tongyiwanxiang22t2vfastlora",
            "wanx22i2vfastlora",
            "wanx22t2vfastlora",
        ),
        "￥0.350–0.770/条",
        "￥0.350/条（480P）；￥0.770/条（720P）",
    ),
    (("即梦30文生视频720p", "jimeng30t2v720p"), "￥0.230/秒", "￥0.230/秒"),
    (("即梦30pro视频", "jimeng30pro视频", "jimeng30provideo"), "￥1.000/秒", "￥1.000/秒"),
    (("veo3", "googleveo3"), "￥1.400/秒", "￥1.400/秒"),
    (("veo31", "googleveo31"), "￥1.400/秒", "￥1.400/秒"),
    (
        ("klingv2", "可灵v2"),
        "￥10.00–20.00/条",
        "￥10.00/条（5 秒）；￥20.00/条（10 秒）",
    ),
    (
        ("klingv21master", "可灵v21master"),
        "￥10.00–20.00/条",
        "￥10.00/条（5 秒）；￥20.00/条（10 秒）",
    ),
    (
        ("viduq3pro",),
        "￥0.440–1.000/秒",
        "￥0.440/秒（540P）；￥0.940/秒（720P）；￥1.000/秒（1080P）",
    ),
)
DEFAULT_SUBTITLE_SETTINGS = {
    "subtitle_enabled": True,
    "font_name": "MicrosoftYaHeiNormal.ttc",
    "subtitle_position": "bottom",
    "subtitle_display_mode": "sentence",
    "subtitle_animation": "none",
    "custom_position": 70.0,
    "text_fore_color": "#FFFFFF",
    "font_size": 42,
    "stroke_color": "#000000",
    "stroke_width": 1.0,
    "subtitle_background_enabled": False,
    "subtitle_background_color": "#000000",
    "rounded_subtitle_background": False,
}
LOCAL_MATERIAL_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".avi",
    ".flv",
    ".mkv",
    ".jpg",
    ".jpeg",
    ".png",
}
CUSTOM_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
_FINAL_VIDEO_PATTERN = re.compile(
    r"^final-(?P<index>\d+)\.(?P<extension>mp4|mov|mkv|webm)$",
    re.IGNORECASE,
)
_DOWNLOAD_FILENAME_INVALID_PATTERN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED_FILENAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {
        f"{prefix}{number}"
        for prefix in ("COM", "LPT")
        for number in range(1, 10)
    }
    # Win32 还会把 Latin-1 上标数字 ¹、²、³ 识别为设备编号。虽然这类主题
    # 很少见，但仍会导致 Windows 下载失败，因此与普通数字保留名统一处理。
    | {
        f"{prefix}{number}"
        for prefix in ("COM", "LPT")
        for number in ("¹", "²", "³")
    }
)
_RUNTIME_CONFIG_SECTIONS = {
    "app": config.app,
    "azure": config.azure,
    "chatterbox": config.chatterbox,
    "kokoro": config.kokoro,
    "elevenlabs": config.elevenlabs,
    "minimax_tts": config.minimax_tts,
    "siliconflow": config.siliconflow,
    "fish_audio": config.fish_audio,
    "voxcpm": config.voxcpm,
    "ui": config.ui,
}
# 自动配音服务选项的唯一来源：做视频 Step B 的 Provider 下拉和音色选择页
# 共用同一份列表，新增服务时不会再出现两处配置漂移。
TTS_SERVER_OPTIONS = (
    ("azure-tts-v1", "Azure TTS V1 (Edge TTS)"),
    ("azure-tts-v2", "Azure TTS V2"),
    ("siliconflow", "SiliconFlow TTS"),
    ("gemini-tts", "Google Gemini TTS"),
    ("mimo-tts", "Xiaomi MiMo TTS"),
    ("minimax-tts", "MiniMax TTS"),
    ("elevenlabs", "ElevenLabs TTS"),
    ("chatterbox", "Chatterbox TTS"),
    ("kokoro", "Kokoro TTS"),
    ("fish_audio", "Fish Audio TTS"),
    ("voxcpm", "VoxCPM TTS"),
)
TTS_SERVER_LABELS = dict(TTS_SERVER_OPTIONS)
# 免费配音通道（Edge TTS）：无任何凭证即可用，作为凭证缺失时的默认与降级目标。
FREE_TTS_SERVER = "azure-tts-v1"
# 免费降级兜底音色：按界面语言匹配 Azure 预置音色，找不到时使用的中文女声。
FREE_TTS_FALLBACK_VOICE = "zh-CN-XiaoxiaoNeural-Female"
# 设置预设与密钥备份使用各自的文件标识。导入时先校验 schema 和版本，
# 避免把任务记录、config.toml 或其它 JSON 误当成本功能的导出文件。
SETTINGS_PRESET_SCHEMA = "moneyprinterturbo.settings-preset"
SETTINGS_PRESET_VERSION = 1
SETTINGS_PRESET_FILE_NAME = "moneyprinterturbo-settings.json"
KEY_BACKUP_SCHEMA = "moneyprinterturbo.key-backup"
KEY_BACKUP_VERSION = 1
KEY_BACKUP_FILE_NAME = "moneyprinterturbo-keys.json"
# 预设只描述生成参数。素材、配音和配乐都是本机文件路径，预设通常要在另一台
# 机器或另一个容器里导入，带上这些路径只会指向不存在的文件。
PRESET_EXCLUDED_PARAM_KEYS = frozenset(
    {
        "video_materials",
        "custom_audio_file",
        "bgm_file",
    }
)
# 密钥按配置项名称后缀识别。新增 Provider 只要沿用现有命名，就会自动进入
# 备份，不需要再维护第二份密钥清单。
CREDENTIAL_KEY_SUFFIXES = (
    "api_key",
    "api_keys",
    "api_token",
    "access_key",
    "secret_key",
    "speech_key",
)
# 只恢复密钥而不恢复配套配置项时，凭据仍然不可用。这些配套项与密钥一起备份。
CREDENTIAL_COMPANION_KEYS = {
    # Azure 语音必须同时知道区域。
    "azure": ("speech_region",),
    # Provider 的额外字段由 Registry 声明，例如 Cloudflare AI Gateway 的
    # Account ID 和 Gateway ID。只恢复 API Key 而丢掉这些字段时，换到另一台
    # 机器后该 Provider 仍然无法调用。从 Registry 读取可以让以后新增的
    # Provider 自动进入备份，不需要在这里维护第二份字段清单。
    "app": tuple(
        provider.config_key(field.config_suffix)
        for provider in LLM_PROVIDER_REGISTRY
        for field in provider.extra_fields
    ),
}

NON_LLM_COMPANION_KEYS = {
    "app": ("upload_post_username",)
}
# 同一个密钥在不同面板可能使用各自的控件 key：音频面板直接编辑 Gemini 和
# MiMo 的 LLM 密钥。恢复备份时必须清除每一个别名，否则遗留的旧值
# 会在下一次 rerun 覆盖刚刚恢复的密钥。
CREDENTIAL_WIDGET_STATE_ALIASES = {
    ("app", "gemini_api_key"): ("gemini_tts_api_key_input",),
    ("app", "mimo_api_key"): ("mimo_tts_api_key_input",),
}
# ui 分区只保存界面偏好，不含任何凭据，备份时整体跳过。
KEY_BACKUP_EXCLUDED_SECTIONS = frozenset({"ui"})


# -----------------------------------------------------------------------------
# 启动配置、会话状态与本地化
# -----------------------------------------------------------------------------


def _set_runtime_config(section_name, key, value):
    """
    更新 WebUI 配置，但不等待正在生成视频的后台任务。

    后台任务结束前，配置层只保留同一配置项的最新值；任务释放配置锁时会自动
    应用并保存。页面控件值仍由 Streamlit session_state 维护，因此暂存期间的
    rerun 不会把用户刚输入的内容重置为旧配置。
    """
    config_section = _RUNTIME_CONFIG_SECTIONS[section_name]
    updated = config.update_config_nonblocking(config_section, key, value)
    if not updated:
        logger.debug(f"deferred WebUI config update: section={section_name}, key={key}")
    return updated


def _delete_runtime_config(section_name, key):
    """删除 WebUI 配置项；后台任务占用配置时延后执行。"""
    config_section = _RUNTIME_CONFIG_SECTIONS[section_name]
    deleted = config.delete_config_nonblocking(config_section, key)
    if not deleted:
        logger.debug(f"deferred WebUI config delete: section={section_name}, key={key}")
    return deleted


def _save_runtime_config():
    """请求保存 WebUI 配置；后台任务占用配置时立即返回。"""
    saved = config.try_save_config()
    if not saved:
        logger.debug("deferred WebUI config save until active task completes")
    return saved


def _saved_ui_choice(key, options, default):
    """读取一个持久化选择，并把旧配置或手工编辑的非法值降级为默认值。"""
    options = list(options)
    saved = config.ui.get(key, default)
    numeric_default = isinstance(default, (int, float)) and not isinstance(
        default, bool
    )
    # bool 是 int 的子类，``True == 1``。手工把数值选项写成 TOML
    # 布尔值时必须拒绝，不能让它伪装成第一个数值 option。
    if numeric_default and isinstance(saved, bool):
        return default
    for option in options:
        if saved == option:
            # 返回 options 中的真实值，顺便把 TOML 1.0 等价归一化为
            # 整数选项 1，避免下游参数类型随配置写法漂移。
            return option

    # TOML 中的数值通常保留原类型；仍兼容用户手工写成字符串的情况。
    if numeric_default and isinstance(saved, str):
        try:
            converted = type(default)(saved)
        except (TypeError, ValueError):
            converted = None
        for option in options:
            if converted == option:
                return option
    return default


def _saved_ui_number(key, default, minimum, maximum, number_type=float):
    """读取并限幅持久化数值，避免非法配置破坏 Streamlit slider。"""
    try:
        saved = config.ui.get(key, default)
        if isinstance(saved, bool):
            raise ValueError("boolean is not a numeric setting")
        value = number_type(saved)
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("non-finite value")
    except (TypeError, ValueError, OverflowError):
        value = default
    return min(maximum, max(minimum, value))


def _saved_ui_bool(key, default):
    """兼容 TOML 布尔值和常见手工字符串，拒绝含义不明的旧值。"""
    value = config.ui.get(key, default)
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    return default


def _saved_ui_color(key, default):
    """只把标准六位十六进制颜色传给 Streamlit color picker。"""
    value = str(config.ui.get(key, default) or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return value
    return default


def _saved_ui_text(key, default="", max_length=None):
    """读取持久化文本并遵守对应 WebUI 控件的长度上限。"""
    value = str(config.ui.get(key, default) or default)
    if max_length is not None:
        value = value[:max_length]
    return value


def _run_llm_read_operation(operation_name, operation):
    """
    使用稳定的当前 LLM 配置执行只读请求，并避免等待视频生成任务。

    能立即取得配置锁时继续沿用原来的互斥保护；锁已被后台视频任务持有时，
    全局配置在任务结束前不会发生变化，因此可以安全复制当前配置，并叠加页面
    尚未落盘的 Provider、模型和密钥。这样新文案使用界面中的最新选择，同时
    不会改变正在生成的视频任务。
    """
    with config.try_runtime_config_lock() as lock_acquired:
        # 配置层在复制全局值和叠加待更新值期间持有队列锁，因此快照只能看到
        # 更新前或更新后的完整状态，不会混用两组 Provider 参数。
        app_config_snapshot = config.snapshot_config_with_pending(config.app)
        if lock_acquired:
            return operation(app_config_snapshot)

    logger.info(
        f"run read-only LLM operation with active task configuration: "
        f"operation={operation_name}"
    )
    return operation(app_config_snapshot)


def _render_script_generation_result():
    """文案生成后就地回显成功状态。

    R2 步骤合并后，文案编辑框就在生成按钮下方（同一 Step A），生成结果
    直接落入编辑框，不再需要"去第四步确认"的跳转按钮。
    """
    if not st.session_state.get("script_generation_succeeded"):
        return
    script = str(st.session_state.get("video_script") or "").strip()
    if not script:
        return
    st.success(tr("Script Generated Notice"))


def _mark_script_generation_succeeded():
    """标记“本会话已成功生成文案”，供 Step A 回显结果提示。"""
    st.session_state["script_generation_succeeded"] = True


def _parse_chatterbox_voices(voices):
    # Chatterbox 是自托管服务，音色列表由用户在 WebUI 中手动输入。
    # 这里统一兼容 TOML 数组和输入框里的逗号分隔字符串，避免下拉框、
    # 试听按钮和后续生成流程使用不同格式导致状态不一致。
    if isinstance(voices, str):
        return [v.strip() for v in voices.split(",") if v.strip()]
    return [str(v).strip() for v in voices or [] if str(v).strip()]


def _sync_chatterbox_config_from_session_state():
    # Streamlit 的按钮会触发整页 rerun，而 Chatterbox 配置输入框位于
    # “试听语音合成”按钮之后。如果试听时只读取 config.chatterbox，可能拿不到
    # 用户刚在输入框里填入的 base_url/model/voices。先从 session_state 同步一次，
    # 可以保证按钮逻辑和输入框显示逻辑使用同一份最新配置。
    _set_runtime_config(
        "chatterbox",
        "base_url",
        (
            st.session_state.get(
                "chatterbox_base_url_input",
                config.chatterbox.get("base_url") or DEFAULT_CHATTERBOX_BASE_URL,
            )
            or ""
        ).strip(),
    )
    _set_runtime_config(
        "chatterbox",
        "api_key",
        st.session_state.get(
            "chatterbox_api_key_input", config.chatterbox.get("api_key", "")
        ),
    )
    _set_runtime_config(
        "chatterbox",
        "model_id",
        (
            st.session_state.get(
                "chatterbox_model_input",
                config.chatterbox.get("model_id") or DEFAULT_CHATTERBOX_MODEL,
            )
            or DEFAULT_CHATTERBOX_MODEL
        ).strip(),
    )
    _set_runtime_config(
        "chatterbox",
        "voices",
        _parse_chatterbox_voices(
            st.session_state.get(
                "chatterbox_voices_input",
                config.chatterbox.get("voices") or DEFAULT_CHATTERBOX_VOICES,
            )
        ),
    )


def _sync_kokoro_config_from_session_state():
    # 音色目录先于设置输入框渲染，先同步浏览器状态，确保本次 rerun 就使用
    # 新端点和手工音色配置，不必再操作一次控件。
    _set_runtime_config(
        "kokoro",
        "base_url",
        (
            st.session_state.get(
                "kokoro_base_url_input",
                config.kokoro.get("base_url") or DEFAULT_KOKORO_BASE_URL,
            )
            or ""
        ).strip(),
    )
    _set_runtime_config(
        "kokoro",
        "api_key",
        st.session_state.get(
            "kokoro_api_key_input", config.kokoro.get("api_key", "")
        ),
    )
    _set_runtime_config(
        "kokoro",
        "model_id",
        (
            st.session_state.get(
                "kokoro_model_input",
                config.kokoro.get("model_id") or DEFAULT_KOKORO_MODEL,
            )
            or DEFAULT_KOKORO_MODEL
        ).strip(),
    )
    _set_runtime_config(
        "kokoro",
        "voices",
        _parse_chatterbox_voices(
            st.session_state.get(
                "kokoro_voices_input",
                config.kokoro.get("voices") or DEFAULT_KOKORO_VOICES,
            )
        ),
    )


def _get_kokoro_voice_options(saved_voice_name: str) -> list[str]:
    """会话内短缓存远端目录，断线时保留上次选择，不把故障当成用户改音色。"""
    if config.kokoro.get("voices"):
        return voice.get_kokoro_voices()

    # 仅保留当前服务的一条缓存。更换端点/凭据立即重查，缓存不保存明文 Key；
    # 30 秒内的其他 UI 操作不重复阻塞 5 秒等待一个已知离线的服务。
    signature = (
        (config.kokoro.get("base_url") or "").strip().rstrip("/"),
        _credential_signature(config.kokoro.get("api_key", "")),
    )
    catalog = st.session_state.get("kokoro_voice_catalog", {})
    if catalog.get("signature") != signature:
        catalog = {"signature": signature, "voices": [], "checked_at": None}
    now = time.monotonic()
    if catalog["checked_at"] is None or now - catalog["checked_at"] >= 30:
        fetched = voice.get_kokoro_voices(fallback=False)
        catalog.update(checked_at=now, available=bool(fetched))
        if fetched:
            catalog["voices"] = fetched
        st.session_state["kokoro_voice_catalog"] = catalog

    options = list(catalog["voices"])
    if not catalog["available"]:
        st.warning(tr("Kokoro Voices Unavailable"))
        # 首次打开时可能没有缓存，仍保留配置文件中的真实选择；恢复连接后
        # 只有成功返回的新目录才能判定某个旧音色确实已被服务器删除。
        if voice.is_kokoro_voice(saved_voice_name) and saved_voice_name not in options:
            options.insert(0, saved_voice_name)
    return options or [f"kokoro:{voice.KOKORO_DEFAULT_VOICE}"]


def _detect_audio_mime(audio_file: str, audio_bytes: bytes) -> str:
    # 有些 OpenAI-compatible TTS 服务，例如 travisvn/chatterbox-tts-api，
    # 即使请求 response_format=mp3，也会返回 WAV 内容。WebUI 试听如果固定
    # 使用 audio/mp3，浏览器可能无法播放，因此这里按文件头识别真实格式。
    header = audio_bytes[:12]
    if header.startswith(b"RIFF") and header[8:12] == b"WAVE":
        return "audio/wav"
    if header.startswith(b"ID3") or header[:2] in (
        b"\xff\xfb",
        b"\xff\xf3",
        b"\xff\xf2",
    ):
        return "audio/mp3"
    if header.startswith(b"OggS"):
        return "audio/ogg"
    ext = os.path.splitext(audio_file)[1].lower()
    return {
        ".wav": "audio/wav",
        ".m4a": "audio/mp4",
        ".aac": "audio/aac",
        ".ogg": "audio/ogg",
        ".flac": "audio/flac",
    }.get(ext, "audio/mp3")


def _build_uploaded_file_path(uploaded_file, target_dir, allowed_extensions, prefix):
    """为浏览器上传文件生成受控的服务端保存路径。"""
    original_name = os.path.basename(str(uploaded_file.name or ""))
    extension = os.path.splitext(original_name)[1].lower()
    if extension not in allowed_extensions:
        logger.warning(
            f"reject unsupported uploaded file extension: {original_name or '<empty>'}"
        )
        raise ValueError("unsupported uploaded file type")

    normalized_target_dir = os.path.realpath(target_dir)
    os.makedirs(normalized_target_dir, exist_ok=True)
    # 不复用浏览器传入的文件名，避免路径分隔符、控制字符或同名覆盖。UUID 只用于
    # 服务端落盘，不改变用户在上传控件中看到的原始名称。
    file_path = os.path.realpath(
        os.path.join(normalized_target_dir, f"{prefix}-{uuid4().hex}{extension}")
    )
    if os.path.commonpath([normalized_target_dir, file_path]) != normalized_target_dir:
        logger.warning(f"invalid uploaded file path: {file_path}")
        raise ValueError("invalid uploaded file path")
    return file_path


# 创作风格预设：style_id → 画幅/转场/节奏联动值。定义必须早于
# _initialize_session_state（模块顶层即调用），否则初值读取会 NameError。
CREATION_STYLE_PRESETS = {
    "professional": {
        "transition": VideoTransitionMode.fade_in.value,
        "aspect": VideoAspect.portrait.value,
        "clip_duration": 4,
    },
    "energetic": {
        "transition": VideoTransitionMode.shuffle.value,
        "aspect": VideoAspect.portrait.value,
        "clip_duration": 2,
    },
    "warm": {
        "transition": VideoTransitionMode.fade_in.value,
        "aspect": VideoAspect.portrait.value,
        "clip_duration": 5,
    },
    "cinematic": {
        "transition": VideoTransitionMode.zoom_in.value,
        "aspect": VideoAspect.landscape.value,
        "clip_duration": 5,
    },
}


def _initialize_session_state():
    """集中初始化跨 rerun 保留的页面状态。"""
    saved_ui_language = config.ui.get("language", "")
    browser_locale = st.context.locale
    initial_ui_language = utils.resolve_ui_language(
        saved_language=saved_ui_language,
        browser_locale=browser_locale,
        supported_languages=locales.keys(),
    )

    defaults = {
        "video_subject": "",
        "video_script": "",
        "video_terms": "",
        "industry_template": "general",
        # R3 默认值贯通：风格初值读上次保存值；没有历史选择时由
        # _seed_fine_mode_defaults 按主题自动推断（见 Step A 渲染）。
        "creation_style": _saved_ui_choice(
            "creation_style", list(CREATION_STYLE_PRESETS), "professional"
        ),
        "create_step": 1,
        "selected_merchant_profile_id": NO_MERCHANT_PROFILE_ID,
        "merchant_profile_selection_pending": "",
        "merchant_profile_create_new_pending": None,
        "work_rename_dialog_open": False,
        "work_rename_target_id": "",
        "work_preview_dialog_open": False,
        "work_preview_target_id": "",
        "paragraph_number_input": _saved_ui_number(
            "paragraph_number",
            1,
            llm.MIN_SCRIPT_PARAGRAPH_NUMBER,
            llm.MAX_SCRIPT_PARAGRAPH_NUMBER,
            int,
        ),
        "video_script_prompt": _saved_ui_text(
            "video_script_prompt",
            max_length=llm.MAX_SCRIPT_PROMPT_LENGTH,
        ),
        "custom_system_prompt": _saved_ui_text(
            "custom_system_prompt",
            llm.DEFAULT_SCRIPT_SYSTEM_PROMPT,
            llm.MAX_SCRIPT_SYSTEM_PROMPT_LENGTH,
        ),
        "match_materials_to_script": bool(
            config.app.get("match_materials_to_script", False)
        ),
        "custom_bgm_file_input": _saved_ui_text("custom_bgm_file"),
        "sonilo_bgm_prompt_input": _saved_ui_text(
            "sonilo_bgm_prompt",
            max_length=sonilo_service.MAX_PROMPT_LENGTH,
        ),
        "elevenlabs_music_prompt_input": _saved_ui_text(
            "elevenlabs_music_prompt",
            max_length=elevenlabs_music_service.MAX_PROMPT_LENGTH,
        ),
        "subtitle_enabled_checkbox": _saved_ui_bool("subtitle_enabled", True),
        "stroke_color_picker": _saved_ui_color("stroke_color", "#000000"),
        "stroke_width_slider": _saved_ui_number(
            "stroke_width", 1.0, 0.0, 10.0
        ),
        "loomloom_candidate_count": _saved_ui_number(
            "loomloom_candidate_count",
            3,
            1,
            loomloom.MAX_SCRIPT_CANDIDATES,
            int,
        ),
        "loomloom_script_duration_seconds": _saved_ui_number(
            "loomloom_script_duration_seconds", 60, 10, 600, int
        ),
        "ui_language": initial_ui_language,
        # 已落盘的本地素材允许用户只修改文案后继续复用。
        "local_video_materials": [],
        "selected_local_asset_ids": [],
        # 选材弹窗：开窗 flag + 本次挑选草稿（确定才落为正式选择）。
        "material_picker_open": False,
        "material_picker_draft_ids": [],
        # 生成按钮回调先登记任务，使顶部入口能立即显示运行中数量。
        "active_generation_tasks": {},
        # 最近一次从当前页面提交的任务。生成改为后台执行后，页面 Fragment
        # 通过这个 ID 查询状态；刷新时不再依赖正在执行的旧页面脚本。
        "current_generation_task_id": "",
        # LoomLoom 询价与执行必须跨 Streamlit rerun 保留完全相同的输入和
        # clientRequestId，避免网络重试产生重复付费任务。
        "loomloom_script_batch": None,
        "loomloom_script_quote": None,
        "loomloom_script_input_signature": "",
        "loomloom_client_request_id": "",
        "loomloom_run_id": "",
        "loomloom_run_status": "",
        "loomloom_run_error": "",
        "loomloom_poll_failure_count": 0,
        "loomloom_poll_retry_after": 0.0,
        "loomloom_poll_paused": False,
        "loomloom_script_candidates": (),
        "loomloom_candidate_errors": (),
        "loomloom_selected_candidate": 0,
        "loomloom_video_batch": None,
        "loomloom_video_quote": None,
        "loomloom_video_input_signature": "",
        "loomloom_video_client_request_id": "",
        "loomloom_video_confirm_charge": False,
        "loomloom_video_quote_error_signature": "",
        "loomloom_video_quote_error": "",
        "loomloom_video_capability": None,
        "loomloom_video_capability_fingerprint": "",
        "loomloom_video_capability_load_attempt": "",
        "loomloom_video_capability_error": "",
        "loomloom_video_model_id": "",
        # 文案或完整配音刚生成时，在视频数量控件创建前消费这个摘要并自动
        # 填入推荐素材数；消费后即清空，避免覆盖用户后续手动调整。
        "loomloom_video_scene_autofill_digest": "",
        "wavespeed_confirm_charge": False,
        "volcengine_seedance_confirm_charge": False,
        "ofox_confirm_charge": False,
        "metaso_minimax_confirm_charge": False,
        "muapi_confirm_charge": False,
        # AI 视频按素材段计费，默认只生成一段，用户确认效果后再主动增加数量。
        "loomloom_video_scene_count": _saved_ui_number(
            "loomloom_video_scene_count",
            1,
            1,
            loomloom.MAX_VIDEO_SCENES,
            int,
        ),
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


_initialize_session_state()


# 内容资源：启动静默检查（字体/模板/音乐/配音），失败静默离线可用
if not st.session_state.get("_content_store_checked"):
    st.session_state["_content_store_checked"] = True
    try:
        from app.services import content_store

        content_store.check_for_updates_async(dict(config.app))
    except Exception:
        pass

def tr(key):
    loc = locales.get(st.session_state["ui_language"], {})
    value = loc.get("Translation", {}).get(key)
    if value is not None:
        return value
    # 新功能优先维护中英文。其它语言缺少单项翻译时统一回退英文，避免在多个
    # locale 中复制相同英文后长期失去同步；英文也没有该键时才显示原始 key。
    return locales.get("en", {}).get("Translation", {}).get(key, key)


# -----------------------------------------------------------------------------
# 任务管理：历史扫描、运行状态、参数恢复与列表交互
# -----------------------------------------------------------------------------


def _format_task_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")


def _format_task_subject(subject, max_length=30):
    subject = str(subject or "").replace("\n", " ").strip()
    if len(subject) <= max_length:
        return subject or "-"
    return f"{subject[:max_length]}..."


def _safe_load_task_script(task_path):
    script_file = os.path.join(task_path, "script.json")
    if not os.path.isfile(script_file):
        return {}

    try:
        with open(script_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.warning(f"failed to read task script data: {script_file}, {e}")
        return {}


def _find_final_task_video(task_path: str) -> str:
    """
    返回任务目录中序号最小的最终成片。

    合成流程还会产生 combined、temp-clip 和 MoviePy 临时文件，这些文件不能
    表示任务已成功完成，因此这里只接受 ``final-<序号>.<扩展名>``。
    """
    try:
        files = os.listdir(task_path)
    except OSError:
        return ""

    candidates = []
    for file_name in files:
        match = _FINAL_VIDEO_PATTERN.fullmatch(file_name)
        if match:
            candidates.append((int(match.group("index")), file_name))

    if not candidates:
        return ""

    _, file_name = min(candidates, key=lambda item: item[0])
    return os.path.join(task_path, file_name)


def _build_restore_upload_requirements(params: Mapping) -> dict:
    """
    记录历史任务中无法由 Streamlit 自动恢复的上传文件依赖。

    浏览器不允许程序重新填充 file_uploader，因此恢复任务时需要单独记录本地
    素材和自定义音频依赖，并在用户重新生成前检查是否已经主动补充或替换。
    """
    return {
        "local_materials": params.get("video_source") == "local",
        "custom_audio": bool(params.get("custom_audio_file")),
        "original_voice_name": params.get("voice_name") or "",
    }


def _get_unmet_restore_upload_requirements(
    requirements: Mapping | None,
    *,
    video_source: str,
    voice_name: str,
    has_local_materials: bool,
    has_custom_audio: bool,
    voice_mode: str | None = None,
) -> set[str]:
    """返回当前表单仍未满足的历史上传文件依赖。"""
    requirements = requirements or {}
    unmet = set()

    if (
        requirements.get("local_materials")
        and video_source == "local"
        and not has_local_materials
    ):
        unmet.add("local_materials")

    if requirements.get("custom_audio") and not has_custom_audio:
        if voice_mode is not None:
            # 新版 WebUI 使用显式配音方式。用户切换到自动配音或无配音，表示
            # 已主动替换历史上传音频；只有继续选择上传模式时才要求重新上传。
            if voice_mode == VOICE_MODE_UPLOAD:
                unmet.add("custom_audio")
        elif voice_name == requirements.get("original_voice_name", ""):
            # 保留旧调用方按音色判断的兼容行为，避免影响 API 和已有测试工具。
            unmet.add("custom_audio")

    return unmet


def _queue_task_restore(task_id):
    # 任务列表运行在 fragment 中，不能直接修改已经创建的主表单控件状态。
    # 这里只记录候选任务并触发整页 rerun，确认和参数恢复由主页面统一处理。
    st.session_state["task_restore_candidate_id"] = task_id
    st.session_state["task_manager_popover_nonce"] = (
        st.session_state.get("task_manager_popover_nonce", 0) + 1
    )
    st.rerun(scope="app")


FLASH_MESSAGE_SESSION_KEY = "app_flash_message"


def _flash(message: str, icon: str | None = None) -> None:
    """记录一条跨重跑的操作反馈。

    Streamlit 1.59 实测：st.toast 后紧跟 st.rerun（无论 scope）都会丢弃
    尚未送达前端的 toast——用户点了按钮却看不到任何反馈。这里先把反馈
    存进 session_state，由下一轮渲染统一弹出（_render_flash_message）。
    """
    st.session_state[FLASH_MESSAGE_SESSION_KEY] = {
        "message": message,
        "icon": icon,
    }


def _render_flash_message() -> None:
    """每轮渲染开头调用：弹出上一轮记录的操作反馈并清除。"""
    flash = st.session_state.pop(FLASH_MESSAGE_SESSION_KEY, None)
    if flash:
        st.toast(str(flash["message"]), icon=flash.get("icon"))


def _normalize_task_state(state):
    if state in (
        const.TASK_STATE_COMPLETE,
        const.TASK_STATE_FAILED,
        const.TASK_STATE_PROCESSING,
    ):
        return state
    try:
        return int(state)
    except (TypeError, ValueError):
        return state


def _active_generation_tasks():
    tasks = st.session_state.setdefault("active_generation_tasks", {})
    if not isinstance(tasks, dict):
        tasks = {}
        st.session_state["active_generation_tasks"] = tasks
    return tasks


def _add_active_generation_task(task_id, subject=None):
    tasks = _active_generation_tasks()
    task = tasks.setdefault(task_id, {})
    task["subject"] = subject or task.get("subject") or task_id
    task["mtime"] = task.get("mtime") or datetime.now().timestamp()


def _remove_active_generation_task(task_id):
    tasks = _active_generation_tasks()
    if task_id in tasks:
        del tasks[task_id]
    if st.session_state.get("pending_generation_task_id") == task_id:
        del st.session_state["pending_generation_task_id"]


def _processing_generation_task_id():
    """返回仍在排队或生成中的任务 ID；没有则返回空串。

    以实时任务状态为准，而不是只信会话登记：任务结束后登记项由各渲染点
    移除，但用户停留在其它页面期间可能残留。「开始制作」类按钮的禁用
    状态每次重算都从这里取值，任务完成或失败后按钮自动恢复可用。

    查不到状态的登记项视为残留垃圾直接清理：正常提交路径一定先写任务
    状态再返回，登记了却查不到只可能是失败清理没走到的边角。
    """
    candidates = []
    pending_id = st.session_state.get("pending_generation_task_id")
    if pending_id:
        candidates.append(pending_id)
    candidates.extend(_active_generation_tasks().keys())
    current_id = st.session_state.get("current_generation_task_id")
    if current_id and current_id not in candidates:
        candidates.append(current_id)

    for task_id in candidates:
        try:
            task = sm.state.get_task(task_id)
        except Exception:
            logger.exception(f"failed to query task state: task_id={task_id}")
            continue
        if not task:
            _remove_active_generation_task(task_id)
            continue
        state = _normalize_task_state(task.get("state"))
        if state in {const.TASK_STATE_COMPLETE, const.TASK_STATE_FAILED}:
            _remove_active_generation_task(task_id)
            continue
        # 其余状态（processing 等）一律视为占用中，包括刚提交、进度还没
        # 推进的窗口期——宁可让按钮多禁用一瞬，也不能挤掉进行中的任务。
        return task_id
    return ""


def _prepare_generation_task():
    # st.button 的 on_click 会在页面脚本重新执行前触发。这里提前生成任务 ID，
    # 顶部任务管理入口就能在同一次 rerun 中显示“生成中”数量。
    task_id = str(uuid4())
    st.session_state["pending_generation_task_id"] = task_id
    subject = st.session_state.get("video_subject") or st.session_state.get(
        "video_script"
    )
    _add_active_generation_task(task_id, subject=subject)


def _task_state_label(state, has_video):
    normalized_state = _normalize_task_state(state)
    if normalized_state == const.TASK_STATE_COMPLETE:
        return tr("Task Status Complete")
    if normalized_state == const.TASK_STATE_FAILED:
        return tr("Task Status Failed")
    if normalized_state == const.TASK_STATE_PROCESSING:
        return tr("Task Status Processing")
    if has_video:
        return tr("Task Status Complete")
    return tr("Task Status History")


def _task_state_filter_key(task):
    normalized_state = _normalize_task_state(task.get("state"))
    if normalized_state == const.TASK_STATE_PROCESSING:
        return "processing"
    if normalized_state == const.TASK_STATE_FAILED:
        return "failed"
    if normalized_state == const.TASK_STATE_COMPLETE or task["video_file"]:
        return "complete"
    return "history"


def _scan_history_tasks(limit=30):
    tasks_root = utils.task_dir()
    if not os.path.isdir(tasks_root):
        return []

    # 任务管理 fragment 每两秒刷新一次。先只读取低成本的目录元数据并截取最近
    # 的任务，再解析 script.json 和视频列表，避免历史任务很多时反复扫描全部内容。
    task_entries = []
    try:
        with os.scandir(tasks_root) as entries:
            for entry in entries:
                try:
                    if entry.name.startswith(".") or not entry.is_dir(
                        follow_symlinks=False
                    ):
                        continue
                    task_entries.append(
                        (
                            entry.stat(follow_symlinks=False).st_mtime,
                            entry.name,
                            entry.path,
                        )
                    )
                except OSError as e:
                    # 单个任务目录可能正在被删除，不应因此让整个任务面板失效。
                    logger.debug(f"skip unavailable task directory: {entry.path}, {e}")
    except OSError as e:
        logger.warning(f"failed to scan task directory: {tasks_root}, {e}")
        return []

    task_entries.sort(key=lambda item: item[0], reverse=True)
    tasks = []
    for mtime, name, task_path in task_entries[:limit]:
        script_data = _safe_load_task_script(task_path)
        params_data = script_data.get("params", {}) if script_data else {}
        video_file = _find_final_task_video(task_path)
        subject = (
            params_data.get("video_subject")
            or script_data.get("script", "")[:40]
            or name
        )
        failed_stage = str(script_data.get("failed_stage") or "")
        tasks.append(
            {
                "task_id": name,
                "subject": subject,
                "state": const.TASK_STATE_COMPLETE
                if video_file
                else (
                    const.TASK_STATE_FAILED if failed_stage else None
                ),
                "progress": 100 if video_file else 0,
                "mtime": mtime,
                "task_path": task_path,
                "video_file": video_file,
                "failed_stage": failed_stage,
                "error": str(script_data.get("error") or ""),
                "source": "history",
            }
        )

    return tasks


def _collect_task_summaries(limit=20):
    history_tasks = {task["task_id"]: task for task in _scan_history_tasks(limit=50)}

    try:
        runtime_tasks, _ = sm.state.get_all_tasks(1, 50)
    except Exception as e:
        logger.warning(f"failed to load runtime tasks: {e}")
        runtime_tasks = []

    for task in runtime_tasks:
        task_id = task.get("task_id", "")
        if not task_id:
            continue

        task_path = os.path.join(utils.task_dir(), task_id)
        history_task = history_tasks.get(task_id, {})
        video_files = task.get("videos") or []
        video_file = (
            video_files[0] if video_files else history_task.get("video_file", "")
        )
        subject = (
            task.get("video_subject")
            or history_task.get("subject")
            or (task.get("script", "")[:40] if task.get("script") else "")
            or task_id
        )

        history_tasks[task_id] = {
            "task_id": task_id,
            "subject": subject,
            "state": task.get("state"),
            "cross_post_state": task.get("cross_post_state"),
            "progress": int(task.get("progress", 0) or 0),
            "mtime": os.path.getmtime(task_path)
            if os.path.isdir(task_path)
            else history_task.get("mtime", 0),
            "task_path": task_path,
            "video_file": video_file,
            "failed_stage": str(task.get("failed_stage") or "")
            or history_task.get("failed_stage", ""),
            "error": str(task.get("error") or "") or history_task.get("error", ""),
            "source": "runtime",
        }

    for task_id, active_task in _active_generation_tasks().items():
        history_task = history_tasks.get(task_id, {})
        if history_task and _task_state_filter_key(history_task) in {
            "complete",
            "failed",
        }:
            # 会话中的 active 标记只负责覆盖任务刚提交到状态存储前的极短窗口。
            # 后台任务结束后必须以真实终态为准，不能把失败任务重新显示为生成中。
            continue

        task_path = os.path.join(utils.task_dir(), task_id)
        history_tasks[task_id] = {
            "task_id": task_id,
            "subject": active_task.get("subject")
            or history_task.get("subject")
            or task_id,
            "state": const.TASK_STATE_PROCESSING,
            "progress": history_task.get("progress", 0),
            "mtime": active_task.get("mtime")
            or history_task.get("mtime", datetime.now().timestamp()),
            "task_path": task_path,
            "video_file": history_task.get("video_file", ""),
            "source": "active",
        }

    tasks = list(history_tasks.values())
    return sorted(tasks, key=lambda item: item["mtime"], reverse=True)[:limit]


def _is_headless_server():
    # Docker 或无桌面的服务器部署中，WebUI 进程接触不到用户的桌面环境：
    # xdg-open / webbrowser 只会在容器内静默失败。此时应改为浏览器内预览
    # 视频、以路径提示代替打开目录。macOS/Windows 桌面部署不受影响。
    if sys.platform == "darwin" or sys.platform.startswith("win"):
        return False
    return not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _open_local_directory(path):
    """在系统文件管理器里打开目录（访达 / 资源管理器 / 文件浏览器）。

    不能用 webbrowser.open("file://...")：macOS 上会调起默认浏览器展示
    "目录索引"页，而不是打开访达（实测事故）。
    """
    normalized = os.path.abspath(path)
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", normalized])
        elif sys.platform.startswith("win"):
            os.startfile(normalized)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", normalized])
    except Exception as e:
        logger.error(f"failed to open directory: {normalized}, {e}")


def _open_task_path(task_path):
    tasks_root = os.path.abspath(utils.task_dir())
    normalized_path = os.path.abspath(task_path)
    if not normalized_path.startswith(tasks_root + os.sep):
        logger.warning(f"invalid task folder path: {normalized_path}")
        return
    if not os.path.isdir(normalized_path):
        return
    if _is_headless_server():
        # storage 目录通常以卷挂载映射回宿主机，提示相对路径即可定位文件。
        rel_path = os.path.relpath(normalized_path, os.path.dirname(tasks_root))
        st.toast(f"{tr('Open Task Folder')}: ./storage/{rel_path}", icon="📂")
        return
    _open_local_directory(normalized_path)


def _open_task_video(video_file):
    tasks_root = os.path.abspath(utils.task_dir())
    normalized_file = os.path.abspath(video_file)

    # 视频路径来自任务目录扫描或运行期状态。这里仍然限制只能打开任务目录
    # 内的文件，避免 UI 操作被异常路径扩展成任意本地文件打开能力。
    if not normalized_file.startswith(tasks_root + os.sep):
        logger.warning(f"invalid task video path: {normalized_file}")
        return
    if not os.path.isfile(normalized_file):
        logger.warning(f"task video does not exist: {normalized_file}")
        return

    if _is_headless_server():
        # 无桌面环境时在任务面板内嵌播放器预览，代替调用系统播放器。
        st.session_state["task_preview_video_file"] = normalized_file
        return

    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", normalized_file])
        elif sys.platform.startswith("win"):
            os.startfile(normalized_file)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", normalized_file])
    except Exception as e:
        logger.error(f"failed to open task video: {normalized_file}, {e}")


def _delete_task(task_id, task_path, task_state=None):
    # 页面展示的状态可能落后于后台任务。删除前同时检查传入状态、当前会话的
    # 活跃任务和最新状态，避免任务刚开始或已产出中间视频时被误删。
    current_task = None
    try:
        current_task = sm.state.get_task(task_id)
    except Exception as e:
        logger.exception(f"failed to verify task state before deletion: {task_id}, {e}")
        return False

    task_snapshot = dict(current_task or {})
    task_snapshot.setdefault("state", task_state)
    if task_id in _active_generation_tasks():
        task_snapshot["state"] = const.TASK_STATE_PROCESSING

    if tm.is_task_busy(task_snapshot):
        logger.warning(f"refused to delete running task: {task_id}")
        return False

    tasks_root = os.path.abspath(utils.task_dir())
    normalized_path = os.path.abspath(task_path)

    # 删除任务会移除任务状态和本地生成文件。这里必须限定在 storage/tasks
    # 下，避免异常 task_path 造成误删其它本地目录。
    if not normalized_path.startswith(tasks_root + os.sep):
        logger.warning(f"invalid task folder path for deletion: {normalized_path}")
        return False

    try:
        if hasattr(sm.state, "delete_task"):
            sm.state.delete_task(task_id)
        if os.path.isdir(normalized_path):
            shutil.rmtree(normalized_path)
        logger.info(f"deleted task: {task_id}")
        return True
    except Exception as e:
        logger.exception(f"failed to delete task: {task_id}, {e}")
        return False


def _count_processing_tasks(tasks):
    # 顶部任务管理入口只需要展示“生成中”任务数量。
    # 这里复用内部状态 key 判断，避免依赖多语言展示文案导致不同语言下统计不一致。
    processing_task_ids = {
        task["task_id"]
        for task in tasks
        if _task_state_filter_key(task) == "processing"
    }
    return len(processing_task_ids)


def _task_manager_label(processing_count):
    label = tr("Task Manager")
    if processing_count <= 0:
        return label
    return f"{label} · {processing_count}"


def _build_video_download_name(subject, index, total):
    """根据视频主题生成跨平台安全的下载文件名。"""
    safe_subject = _DOWNLOAD_FILENAME_INVALID_PATTERN.sub(" ", str(subject or ""))
    safe_subject = re.sub(r"\s+", " ", safe_subject).strip(" .")[:80].rstrip(" .")
    if not safe_subject:
        safe_subject = "video"
    # Win32 在识别设备名时会忽略扩展名前的尾随空格和句点。与背景音乐上传
    # 的现有规则保持一致，避免 ``CON .topic`` 绕过保留名保护。
    windows_basename = safe_subject.split(".", 1)[0].rstrip(" .").upper()
    if windows_basename in _WINDOWS_RESERVED_FILENAMES:
        safe_subject = f"_{safe_subject}"

    suffix = f"-{index}" if total > 1 else ""
    return f"{safe_subject}{suffix}.mp4"


def _desktop_native_save_available() -> bool:
    """桌面端能否弹原生保存对话框。

    单独抽成函数有两个原因：一是网页/服务器端没有原生对话框，必须保留浏览器
    下载；二是测试要能稳定地按平台分支断言，而不是跟着运行机器的系统漂移。
    """
    return sys.platform in ("darwin", "win32")


def _save_video_with_system_dialog_status(video_path: str, default_name: str) -> str:
    """弹出系统保存对话框并把成片复制到用户指定位置。

    返回 ``saved`` / ``cancelled`` / ``unsupported`` / ``failed`` 四态。需要
    区分"用户取消"和"弹不出来"：取消不该再提示保存失败，更不该把用户推向
    打包 App 里那个会全屏播放的浏览器下载按钮。

    打包 App 用系统 WebKit 当窗口：st.download_button 指向视频时会被它当成
    「可显示内容」直接导航过去（整窗全屏播放且无法退出），因此桌面端优先
    使用原生系统对话框。
    """
    if not os.path.isfile(video_path):
        return "failed"

    try:
        if sys.platform == "darwin":
            # macOS: osascript 支持默认文件名与默认位置（下载文件夹）。
            script = f'''
                set defaultLocation to path to downloads folder
                set chosen to choose file name default name "{default_name}" default location defaultLocation
                return POSIX path of chosen
            '''
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=60, check=False
            )
            if result.returncode != 0:
                # osascript 用户取消时返回非零，stderr 里带 -128。
                if "-128" in (result.stderr or ""):
                    return "cancelled"
                return "failed"
            dst = result.stdout.strip()
            if not dst or dst.endswith("/"):
                return "cancelled"
            shutil.copy2(video_path, dst)
            return "saved"

        if sys.platform == "win32":
            # Windows: 用 PowerShell 弹 SaveFileDialog，避免 tkinter 主线程问题。
            ps = f'''
Add-Type -AssemblyName System.Windows.Forms
$dlg = New-Object System.Windows.Forms.SaveFileDialog
$dlg.FileName = "{default_name}"
$dlg.Filter = "MP4 Video|*.mp4"
$dlg.InitialDirectory = [Environment]::GetFolderPath("User")
if ($dlg.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {{
    Write-Output $dlg.FileName
}} else {{
    Write-Output "__CANCELLED__"
}}
'''
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command", ps],
                capture_output=True, text=True, timeout=60, check=False
            )
            if result.returncode != 0:
                return "failed"
            dst = result.stdout.strip()
            if not dst or dst == "__CANCELLED__":
                return "cancelled"
            shutil.copy2(video_path, dst)
            return "saved"

        # Linux 等其它平台暂不弹原生对话框，走降级。
        return "unsupported"
    except Exception:
        logger.exception("system save dialog failed for %s", video_path)
        return "failed"


def _save_video_with_system_dialog(video_path: str, default_name: str) -> bool:
    """保存成功返回 True（保留原有布尔契约，供既有调用方与测试使用）。"""
    return (
        _save_video_with_system_dialog_status(video_path, default_name) == "saved"
    )


def _downloads_dir() -> Path | None:
    """用户「下载」文件夹；不存在或不可写时返回 None。"""
    try:
        candidate = Path.home() / "Downloads"
        if candidate.is_dir() and os.access(candidate, os.W_OK):
            return candidate
    except OSError:
        return None
    return None


def _copy_video_to_downloads(video_path: str, default_name: str) -> str:
    """把成片直接复制到「下载」文件夹，返回落盘路径；失败返回空串。

    这是原生保存对话框不可用时的兜底：比浏览器下载按钮可靠得多——打包 App
    的 Electron 壳会把下载按钮打开成全屏播放页，用户退不出去。
    """
    target_dir = _downloads_dir()
    if not target_dir or not os.path.isfile(video_path):
        return ""
    try:
        destination = target_dir / default_name
        stem, suffix = os.path.splitext(default_name)
        counter = 1
        while destination.exists():
            destination = target_dir / f"{stem}-{counter}{suffix}"
            counter += 1
            if counter > 99:
                break
        shutil.copy2(video_path, destination)
        logger.info(f"video saved to downloads folder: {destination}")
        return str(destination)
    except Exception:
        logger.exception("failed to copy video into downloads folder")
        return ""


def _save_with_system_dialog(source, default_name: str) -> tuple[str, str]:
    """把成片（或内存里的内容）交给系统保存对话框，返回 (状态, 落盘路径)。

    状态四态：``saved`` / ``cancelled`` / ``fallback``（对话框不可用，已直接
    落进「下载」文件夹）/ ``failed``。内存内容先写成临时文件再复用同一套复制
    逻辑——系统保存对话框只会把「已经存在的文件」复制到用户选的位置。
    """
    staged = ""
    try:
        if isinstance(source, (bytes, bytearray)):
            suffix = os.path.splitext(default_name)[1] or ".bin"
            handle, staged = tempfile.mkstemp(prefix="inzir-save-", suffix=suffix)
            with os.fdopen(handle, "wb") as file_obj:
                file_obj.write(bytes(source))
            file_path = staged
        else:
            file_path = str(source)

        if not os.path.isfile(file_path):
            return "failed", ""

        status = _save_video_with_system_dialog_status(file_path, default_name)
        if status in ("saved", "cancelled"):
            return status, ""

        copied = _copy_video_to_downloads(file_path, default_name)
        if copied:
            return "fallback", copied
        return "failed", ""
    except Exception:
        logger.exception("failed to save file with system dialog")
        return "failed", ""
    finally:
        if staged:
            try:
                os.unlink(staged)
            except OSError:
                pass


def _render_save_action(
    source,
    default_name: str,
    key_prefix: str,
    label: str,
    mime: str,
    *,
    disabled: bool = False,
    fallback_label: str | None = None,
) -> None:
    """统一的「保存到本机」入口：桌面端先弹系统保存对话框，弹不出来才降级。

    **不要在桌面端直接摆 st.download_button**：打包 App 用系统 WebKit 当窗口，
    它拿到「自己能直接显示」的内容会把这个窗口导航过去——视频会变成全屏播放页
    且退不出去（2026-10-05 用户报障），预设/密钥这类 json 会变成一页文本；
    拿到「不能显示」的内容（诊断包 zip）又把下载静默取消，按钮看着像没反应。
    （依据：pywebview 的 cocoa 实现里 ``canShowMIMEType`` 成立就 Allow 导航，
    而 ``ALLOW_DOWNLOADS`` 默认关闭。）

    桌面端降级顺序：系统对话框 →（弹不出来/失败）直接落进「下载」文件夹 →
    （连复制都失败）才露出浏览器下载按钮。网页端没有原生对话框，保持原有
    下载按钮不变。
    """
    download_label = fallback_label or label
    if _desktop_native_save_available():
        if st.button(
            label,
            key=f"{key_prefix}_native_save",
            icon=":material/save_alt:",
            use_container_width=True,
            disabled=disabled,
        ):
            status, saved_path = _save_with_system_dialog(source, default_name)
            if status == "saved":
                st.session_state.pop(f"{key_prefix}_needs_download", None)
                _flash(tr("Saved To Computer"))
            elif status == "cancelled":
                # 用户主动取消：静默结束，不提示失败、不露出下载按钮。
                st.session_state.pop(f"{key_prefix}_needs_download", None)
            elif status == "fallback":
                st.session_state.pop(f"{key_prefix}_needs_download", None)
                _flash(
                    tr("Save To Downloads Done").format(
                        name=os.path.basename(saved_path)
                    )
                )
            else:
                st.session_state[f"{key_prefix}_needs_download"] = True
        if not st.session_state.get(f"{key_prefix}_needs_download"):
            return
        st.warning(tr("Save Fallback Info"))

    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
    else:
        if not os.path.isfile(source):
            return
        with open(source, "rb") as source_file:
            data = source_file.read()
    st.download_button(
        download_label,
        data=data,
        file_name=default_name,
        mime=mime,
        key=f"{key_prefix}_download",
        icon=":material/download:",
        on_click="ignore",
        use_container_width=True,
        disabled=disabled,
    )


def _render_video_save_action(
    video_path: str,
    default_name: str,
    key_prefix: str,
    label: str | None = None,
) -> None:
    """成片保存入口（保留原签名，内部走统一的保存实现）。"""
    _render_save_action(
        video_path,
        default_name,
        key_prefix,
        label or tr("Save To Computer"),
        mimetypes.guess_type(video_path)[0] or "video/mp4",
        fallback_label=label or tr("Download Video"),
    )


def _retry_failed_task(task_id):
    """按原参数重新提交一个新任务；失败返回可展示的 i18n key，成功返回 None。"""
    payload = _load_task_restore_payload(task_id)
    if payload is None:
        return "Task Restore Failed"
    try:
        params = VideoParams.model_validate(payload["params"])
    except Exception as exc:
        logger.warning(
            f"retry task rejected invalid params: task_id={task_id}, {exc}"
        )
        return "Task Restore Failed"

    custom_audio = str(params.custom_audio_file or "")
    assessment = task_failure.assess_direct_retry(
        params.video_source,
        has_custom_audio=bool(custom_audio),
        custom_audio_available=bool(custom_audio and os.path.isfile(custom_audio)),
    )
    if not assessment.can_retry:
        return assessment.block_key

    new_task_id = str(uuid4())
    if custom_audio:
        # 自定义配音只允许来自当前任务目录。重试时把文件复制进新任务目录
        # 并改写路径，保持与首次提交相同的约束。
        try:
            copied_audio = os.path.join(
                utils.task_dir(new_task_id),
                f"custom-audio{os.path.splitext(custom_audio)[1]}",
            )
            shutil.copy2(custom_audio, copied_audio)
            params.custom_audio_file = copied_audio
        except OSError as exc:
            logger.warning(
                f"retry task failed to copy custom audio: "
                f"task_id={task_id}, {exc}"
            )
            return "Retry Blocked Custom Audio"

    _add_active_generation_task(
        new_task_id, subject=payload.get("subject") or params.video_subject
    )
    try:
        webui_task.submit_generation(
            task_id=new_task_id,
            params=params,
            capture_logs=not config.ui.get("hide_log", False),
        )
    except Exception as exc:
        _remove_active_generation_task(new_task_id)
        logger.exception(f"retry task submission failed: task_id={task_id}, {exc}")
        return "Video Generation Failed"
    st.session_state["current_generation_task_id"] = new_task_id
    return None


def _render_task_failure_block(
    task_id, task_path, failed_stage, error, key_prefix="row"
):
    """展示失败原因的可执行提示，并提供安全的一键重试入口。"""
    failed_stage = str(failed_stage or "")
    error = str(error or "").strip()
    st.caption(tr(task_failure.failure_guidance_key(failed_stage)))
    if error:
        st.caption(f"{tr('Task Error Detail')}: {_format_task_subject(error, 120)}")

    script_data = _safe_load_task_script(task_path)
    raw_params = script_data.get("params") if isinstance(script_data, dict) else {}
    params_data = raw_params if isinstance(raw_params, dict) else {}
    custom_audio = str(params_data.get("custom_audio_file") or "")
    assessment = task_failure.assess_direct_retry(
        params_data.get("video_source"),
        has_custom_audio=bool(custom_audio),
        custom_audio_available=bool(custom_audio and os.path.isfile(custom_audio)),
    )
    has_restore_data = os.path.isfile(os.path.join(task_path, "script.json"))

    retry_help = tr("Retry Task")
    if assessment.block_key:
        retry_help = tr(assessment.block_key)
    elif not has_restore_data:
        retry_help = tr("Task Restore Failed")

    retry_cols = st.columns([1.2, 3.8], vertical_alignment="center")
    with retry_cols[0]:
        if st.button(
            tr("Retry Task"),
            key=f"retry_task_{key_prefix}_{task_id}",
            icon=":material/refresh:",
            use_container_width=True,
            help=retry_help,
            disabled=not has_restore_data or not assessment.can_retry,
        ):
            retry_error_key = _retry_failed_task(task_id)
            if retry_error_key:
                st.error(tr(retry_error_key))
            else:
                _flash(tr("Retry Task Started"))
                st.rerun()



def _render_task_table(filtered_tasks, key_prefix):
    with st.container(key=f"task_table_header_{key_prefix}"):
        header_cols = st.columns([1.1, 1.7, 3.0, 0.8, 1.6], vertical_alignment="center")
        header_cols[0].caption(tr("Task Status"))
        header_cols[1].caption(tr("Task Updated At"))
        header_cols[2].caption(tr("Task Subject"))
        header_cols[3].caption(tr("Task Progress"))
        header_cols[4].caption(tr("Task Actions"))

    if not filtered_tasks:
        st.info(tr("No Tasks Match Filter"))
        return

    visible_tasks = filtered_tasks[:12]
    list_height = min(390, max(96, len(visible_tasks) * 58))
    with st.container(height=list_height, border=False):
        for task in visible_tasks:
            task_id = task["task_id"]
            has_video = bool(task["video_file"] and os.path.isfile(task["video_file"]))
            is_processing = _task_state_filter_key(task) == "processing"
            is_busy = is_processing or tm.is_task_busy(task)
            has_restore_data = os.path.isfile(
                os.path.join(task["task_path"], "script.json")
            )
            safe_task_key = "".join(ch if ch.isalnum() else "_" for ch in task_id)[:40]

            # 使用 Streamlit 原生 bordered container + columns 保留每行操作。
            # 相比自定义 HTML/CSS 表格，这种方式对 Streamlit 版本变更更稳；
            # 相比 dataframe，又能保留播放、打开目录、删除等行内动作。
            with st.container(
                key=f"task_row_{key_prefix}_{safe_task_key}", border=True
            ):
                row_cols = st.columns(
                    [1.1, 1.7, 3.0, 0.8, 1.6],
                    vertical_alignment="center",
                )
                row_cols[0].write(_task_state_label(task["state"], has_video))
                row_cols[1].write(_format_task_time(task["mtime"]))
                row_cols[2].write(_format_task_subject(task["subject"]))
                row_cols[3].write(f"{task['progress']}%")

                action_cols = row_cols[4].columns(
                    4,
                    vertical_alignment="center",
                    gap="small",
                )
                with action_cols[0]:
                    play_label = tr("Play")
                    if st.button(
                        play_label,
                        key=f"play_task_{key_prefix}_{task_id}",
                        use_container_width=True,
                        icon=":material/play_arrow:",
                        help=play_label,
                        disabled=not has_video,
                    ):
                        _open_task_video(task["video_file"])

                with action_cols[1]:
                    open_label = tr("Open Task Folder")
                    if st.button(
                        open_label,
                        key=f"open_task_{key_prefix}_{task_id}",
                        use_container_width=True,
                        icon=":material/folder_open:",
                        help=open_label,
                    ):
                        _open_task_path(task["task_path"])

                with action_cols[2]:
                    restore_label = tr("Regenerate Task")
                    if st.button(
                        restore_label,
                        key=f"restore_task_{key_prefix}_{task_id}",
                        use_container_width=True,
                        icon=":material/replay:",
                        help=restore_label,
                        disabled=is_processing or not has_restore_data,
                    ):
                        _queue_task_restore(task_id)

                with action_cols[3]:
                    delete_label = tr("Delete Task")
                    delete_help = (
                        f"{delete_label} ({tr('Task Status Processing')})"
                        if is_busy
                        else delete_label
                    )
                    if st.button(
                        delete_label,
                        key=f"delete_task_{key_prefix}_{task_id}",
                        use_container_width=True,
                        icon=":material/delete:",
                        help=delete_help,
                        disabled=is_busy,
                    ):
                        if _delete_task(task_id, task["task_path"], task["state"]):
                            _flash(tr("Task Deleted"))
                            st.rerun()
                        else:
                            st.error(tr("Task Delete Failed"))

                if _task_state_filter_key(task) == "failed":
                    _render_task_failure_block(
                        task_id,
                        task["task_path"],
                        task.get("failed_stage"),
                        task.get("error"),
                        key_prefix=key_prefix,
                    )


def _render_task_manager_panel(tasks=None):
    tasks = tasks if tasks is not None else _collect_task_summaries()
    if not tasks:
        st.info(tr("No Tasks Yet"))
        return

    # Streamlit 1.59 支持有状态 Tabs 的惰性渲染。切换时只重新构建当前列表，
    # 避免定时 Fragment 每两秒重复创建四套任务行和操作按钮。
    status_tabs = [
        ("all", tr("All Tasks")),
        ("processing", tr("Task Status Processing")),
        ("complete", tr("Task Status Complete")),
        ("failed", tr("Task Status Failed")),
    ]
    tabs = st.tabs(
        [label for _, label in status_tabs],
        key="task_manager_status_tabs",
        on_change="rerun",
    )
    for (status_key, _), tab in zip(status_tabs, tabs):
        if not tab.open:
            continue
        with tab:
            filtered_tasks = [
                task
                for task in tasks
                if status_key == "all" or _task_state_filter_key(task) == status_key
            ]
            _render_task_table(filtered_tasks, status_key)

    _render_task_video_preview()


def _render_task_video_preview():
    # 无桌面部署下“播放”按钮的浏览器内回退：在任务面板底部渲染播放器。
    preview_file = st.session_state.get("task_preview_video_file")
    if not preview_file:
        return

    tasks_root = os.path.abspath(utils.task_dir())
    if not (
        preview_file.startswith(tasks_root + os.sep) and os.path.isfile(preview_file)
    ):
        st.session_state.pop("task_preview_video_file", None)
        return

    st.divider()
    preview_cols = st.columns([5, 1], vertical_alignment="center")
    task_name = os.path.basename(os.path.dirname(preview_file))
    preview_cols[0].caption(f"{os.path.basename(preview_file)} · {task_name}")
    closed = preview_cols[1].button(
        "✕",
        key="close_task_video_preview",
        use_container_width=True,
        help=tr("Close"),
    )
    if closed:
        st.session_state.pop("task_preview_video_file", None)
        return
    st.video(preview_file)


@st.fragment(run_every="2s")
def _render_task_manager_entry():
    # 任务可能由当前页面或其它页面触发生成。入口单独用 fragment 定时刷新，
    # 只更新任务数量和 popover 内容，不打断主页面表单输入。
    task_summaries = _collect_task_summaries()
    processing_task_count = _count_processing_tasks(task_summaries)
    with st.container(key="task_manager_entry", width="content"):
        with st.popover(
            _task_manager_label(processing_task_count),
            width="content",
            key=(
                "task_manager_popover_"
                f"{st.session_state.get('task_manager_popover_nonce', 0)}"
            ),
        ):
            _render_task_manager_panel(task_summaries)


def _load_task_restore_payload(task_id):
    tasks_root = os.path.realpath(utils.task_dir())
    task_path = os.path.realpath(os.path.join(tasks_root, str(task_id)))
    try:
        if os.path.commonpath([tasks_root, task_path]) != tasks_root:
            raise ValueError("task path is outside the task directory")
    except ValueError as e:
        logger.warning(f"invalid task restore path: {task_id}, {e}")
        return None

    script_data = _safe_load_task_script(task_path)
    raw_params = script_data.get("params")
    if not isinstance(raw_params, dict):
        logger.warning(f"task has no restorable parameters: {task_id}")
        return None

    params_input = dict(raw_params)
    if script_data.get("script"):
        params_input["video_script"] = script_data["script"]
    if script_data.get("search_terms"):
        params_input["video_terms"] = script_data["search_terms"]

    try:
        params = VideoParams.model_validate(params_input).model_dump(mode="json")
    except Exception as e:
        logger.warning(f"failed to validate task restore parameters: {task_id}, {e}")
        return None

    return {
        "task_id": str(task_id),
        "subject": params.get("video_subject") or script_data.get("script") or task_id,
        "params": params,
    }


def _infer_tts_server_from_voice(voice_name):
    if voice.is_no_voice(voice_name):
        return voice.NO_VOICE_NAME
    if voice.is_siliconflow_voice(voice_name):
        return "siliconflow"
    if voice.is_gemini_voice(voice_name):
        return "gemini-tts"
    if voice.is_mimo_voice(voice_name):
        return "mimo-tts"
    if voice.is_minimax_voice(voice_name):
        return "minimax-tts"
    if voice.is_elevenlabs_voice(voice_name):
        return "elevenlabs"
    if voice.is_chatterbox_voice(voice_name):
        return "chatterbox"
    if voice.is_kokoro_voice(voice_name):
        return "kokoro"
    if voice.is_fish_audio_voice(voice_name):
        return "fish_audio"
    if voice.is_voxcpm_voice(voice_name):
        return "voxcpm"
    if voice.is_azure_v2_voice(voice_name):
        return "azure-tts-v2"
    return "azure-tts-v1"


def _set_stable_widget_value(key, value):
    if value is not None:
        st.session_state[localized_widget_key(key)] = value


def _default_free_voice_for_language():
    """免费降级时按界面语言挑选 Azure（Edge TTS）预置音色。

    必须排除 ``-V2`` 音色：它们是 Azure Speech V2（付费通道）才支持的
    HD 音色，而免费降级走的是 Edge TTS。混入 V2 会让「免费的兜底」反而
    调用需要 Key 的付费接口，最终合成失败。
    """
    ui_language = str(st.session_state.get("ui_language", "") or "").lower()
    language_prefix = ui_language.split("-")[0] if ui_language else ""
    if not language_prefix:
        return FREE_TTS_FALLBACK_VOICE
    azure_voices = voice.get_all_azure_voices()
    for candidate in azure_voices:
        if "V2" in candidate:
            continue
        if candidate.lower().startswith(language_prefix):
            return candidate
    return FREE_TTS_FALLBACK_VOICE


def _apply_pending_task_restore():
    payload = st.session_state.pop("task_restore_payload", None)
    if not payload:
        return False

    _apply_restored_params(payload["params"])
    st.session_state["task_restore_succeeded"] = True
    logger.info(f"restored task configuration: {payload['task_id']}")
    return True


def _apply_restored_params(params):
    """
    把一份完整的生成参数写回页面控件状态。

    历史任务恢复和设置预设导入使用同一份参数模型，因此共用同一个实现，避免
    新增字段时只更新其中一条路径。调用方必须在渲染任何控件之前执行，否则
    Streamlit 会拒绝修改已经实例化的控件状态。
    """
    video_terms = params.get("video_terms") or ""
    if isinstance(video_terms, list):
        video_terms = ", ".join(str(term) for term in video_terms)

    # 商家档案是本地业务数据。恢复任务或作品只传递选择意图，由商家面板
    # 在当前档案列表中确认后应用；已删除的档案会安全忽略。
    merchant_profile_id = str(params.get("merchant_profile_id") or "").strip()
    if merchant_profile_id and merchant_profile_id != NO_MERCHANT_PROFILE_ID:
        st.session_state["merchant_profile_selection_pending"] = merchant_profile_id

    # 行业模板与内容风格同样是稳定业务 ID 元数据。只恢复已知 ID，避免
    # 历史任务里的旧值让单选控件初始化失败；恢复不触发推荐值回调，因此
    # 快照中的高级参数保持原样。
    # 行业方向已改为商家档案自动生成，快照中的 industry_template 仅作
    # 审计记录，不再写回界面；文案要求（video_script_prompt）随快照恢复。
    creation_style = str(params.get("creation_style") or "").strip()
    if creation_style in CREATION_STYLE_PRESETS:
        st.session_state["creation_style"] = creation_style
    # R3：恢复即用户上次的选择——种子里风格/画幅标记为 manual，随后编辑
    # 主题不会把恢复值冲掉；包装模板一并恢复，画廊卡片正确亮起。
    st.session_state["fine_defaults_seed"] = {
        "subject": str(params.get("video_subject") or "").strip(),
        "style": "manual",
        "aspect": "manual",
    }
    packaging_template = str(params.get("packaging_template") or "").strip()
    if packaging_templates.is_valid_packaging_id(packaging_template):
        st.session_state["packaging_template"] = packaging_template
    subtitle_template = str(params.get("subtitle_template") or "").strip()
    if subtitle_template in output_templates.SUBTITLE_TEMPLATES:
        _set_stable_widget_value("subtitle_template", subtitle_template)
    # 封面标题样式随快照恢复：历史任务没有该字段时保持页面现状。
    title_style = str(params.get("title_style") or "").strip()
    if title_style in ("", "none", *text_templates.TEXT_TEMPLATES.keys()):
        if title_style:
            cover_style = "none" if title_style == "" else title_style
        else:
            cover_style = "auto"
        st.session_state["cover_title_style"] = cover_style
        _set_runtime_config("ui", "cover_title_style", cover_style)
        if params.get("title_lines"):
            st.session_state["cover_title_lines_input"] = "\n".join(
                params.get("title_lines") or []
            )
    # 花字强调参数随快照恢复，保证“再次生成”还原完整字幕风格。
    for fancy_key in (
        "subtitle_highlight_style",
        "subtitle_keyword_color",
        "subtitle_highlight_color",
    ):
        fancy_value = params.get(fancy_key)
        if fancy_value:
            _set_runtime_config("ui", fancy_key, fancy_value)
    voice_template = str(params.get("voice_template") or "").strip()
    if voice_template in output_templates.VOICE_TEMPLATES:
        _set_stable_widget_value("voice_template", voice_template)

    # 文案与高级脚本设置。
    st.session_state["video_subject"] = params.get("video_subject") or ""
    st.session_state["video_script"] = params.get("video_script") or ""
    st.session_state["video_terms"] = str(video_terms)
    _set_stable_widget_value(
        "script_language_select", params.get("video_language") or ""
    )
    st.session_state["paragraph_number_input"] = params.get("paragraph_number", 1)
    st.session_state["video_script_prompt"] = params.get("video_script_prompt") or ""
    st.session_state["custom_system_prompt"] = (
        params.get("custom_system_prompt") or llm.DEFAULT_SCRIPT_SYSTEM_PROMPT
    )

    # 视频设置。素材上传控件不能由服务端写入，因此本地素材需要用户重新选择。
    video_source = params.get("video_source") or "pexels"
    _set_stable_widget_value("video_source_select", video_source)
    _set_stable_widget_value(
        "video_concat_mode_select", params.get("video_concat_mode") or "random"
    )
    _set_stable_widget_value(
        "video_transition_mode_select",
        params.get("video_transition_mode") or VideoTransitionMode.none.value,
    )
    _set_stable_widget_value(
        f"video_aspect_for_{video_source}",
        params.get("video_aspect") or VideoAspect.portrait.value,
    )
    _set_stable_widget_value(
        "video_fit_mode_select",
        params.get("video_fit_mode") or VideoFitMode.cover.value,
    )
    _set_stable_widget_value(
        "video_clip_duration_select", params.get("video_clip_duration", 3)
    )
    _set_stable_widget_value(
        "video_clip_speed_slider",
        # API 可以写入超过 WebUI 范围的速度，任务生成阶段会安全归一化，但
        # 历史记录仍可能保留原值。恢复任务前再次归一化，避免给 Streamlit
        # slider 注入越界值、NaN 或无穷值导致控件状态异常。
        utils.normalize_clip_speed(params.get("video_clip_speed", 1.0)),
    )
    _set_stable_widget_value("video_count_select", params.get("video_count", 1))
    st.session_state["match_materials_to_script"] = bool(
        params.get("match_materials_to_script", False)
    )

    # 音频设置。TTS server 未写入旧任务，根据历史 voice_name 推断。
    voice_name = params.get("voice_name") or voice.NO_VOICE_NAME
    tts_server = _infer_tts_server_from_voice(voice_name)
    if params.get("custom_audio_file"):
        voice_mode = VOICE_MODE_UPLOAD
    elif voice.is_no_voice(voice_name):
        voice_mode = VOICE_MODE_NONE
    else:
        voice_mode = VOICE_MODE_TTS
    _set_stable_widget_value("voice_mode_control", voice_mode)
    if tts_server != voice.NO_VOICE_NAME:
        _set_stable_widget_value("tts_server_select", tts_server)
        _set_stable_widget_value(f"speech_synthesis_select_{tts_server}", voice_name)
    _set_stable_widget_value("voice_volume_select", params.get("voice_volume", 1.0))
    _set_stable_widget_value("voice_rate_select", params.get("voice_rate", 1.0))
    bgm_type = params.get("bgm_type") or ""
    _set_stable_widget_value("bgm_type_select", bgm_type)
    _set_stable_widget_value("bgm_volume_select", params.get("bgm_volume", 0.2))
    if bgm_type == "preset" and params.get("bgm_file"):
        # 预设歌曲控件使用文件名作为稳定业务值。历史任务可能保存绝对路径或
        # 相对路径，统一取 basename 后即可匹配当前安全枚举出的歌曲列表。
        _set_stable_widget_value(
            "preset_song_select", os.path.basename(str(params["bgm_file"]))
        )
    st.session_state["custom_bgm_file_input"] = params.get("bgm_file") or ""
    st.session_state["sonilo_bgm_prompt_input"] = (
        params.get("video_music_prompt") or params.get("sonilo_bgm_prompt") or ""
    )
    st.session_state["elevenlabs_music_prompt_input"] = (
        params.get("video_music_prompt") or ""
    )

    # 字幕设置。对旧任务中的越界数值做最小限幅，避免 Slider 无法初始化。
    st.session_state["subtitle_enabled_checkbox"] = bool(
        params.get("subtitle_enabled", True)
    )
    _set_stable_widget_value("font_name_select", params.get("font_name") or "")
    _set_stable_widget_value(
        "subtitle_position_select", params.get("subtitle_position") or "bottom"
    )
    _set_stable_widget_value(
        "subtitle_display_mode_select", params.get("subtitle_display_mode") or "sentence"
    )
    _set_stable_widget_value(
        "subtitle_animation_select", params.get("subtitle_animation") or "none"
    )
    custom_position = min(100.0, max(0.0, float(params.get("custom_position", 70.0))))
    st.session_state["custom_position_input"] = str(custom_position)
    st.session_state["font_color_picker"] = params.get("text_fore_color") or "#FFFFFF"
    st.session_state["font_size_slider"] = min(
        100, max(30, int(params.get("font_size", 60)))
    )
    st.session_state["stroke_color_picker"] = params.get("stroke_color") or "#000000"
    st.session_state["stroke_width_slider"] = min(
        10.0, max(0.0, float(params.get("stroke_width", 1.5)))
    )
    background_color = params.get("text_background_color")
    background_enabled = bool(background_color)
    st.session_state["subtitle_background_enabled_checkbox"] = background_enabled
    if isinstance(background_color, str):
        st.session_state["subtitle_background_color_picker"] = background_color
    st.session_state["rounded_subtitle_background_checkbox"] = bool(
        params.get("rounded_subtitle_background", False) and background_enabled
    )

    # 历史任务只保存素材路径，不能保证这些文件在当前环境仍然存在。
    # 同时清空当前页面已缓存的上传素材，避免恢复后误用另一个任务的文件。
    st.session_state["local_video_materials"] = []
    st.session_state.pop("custom_audio_file_uploader", None)
    st.session_state.pop("voxcpm_reference_audio_uploader", None)
    st.session_state.pop(VOXCPM_REFERENCE_AUDIO_SESSION_KEY, None)
    st.session_state.pop(VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY, None)
    st.session_state.pop("voxcpm_prompt_audio_uploader", None)
    st.session_state.pop(VOXCPM_PROMPT_AUDIO_SESSION_KEY, None)
    st.session_state.pop(VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY, None)
    st.session_state.pop(VOXCPM_PROMPT_TEXT_SESSION_KEY, None)
    st.session_state.pop(VOXCPM_HIGH_FIDELITY_SESSION_KEY, None)
    st.session_state.pop(VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY, None)
    st.session_state.pop(VOXCPM_PROMPT_EXAMPLE_MODE_SESSION_KEY, None)
    st.session_state.pop("custom_bgm_uploader", None)
    st.session_state.pop("custom_bgm_validation", None)
    st.session_state["task_restore_upload_requirements"] = (
        _build_restore_upload_requirements(params)
    )

    return True


def _dismiss_task_restore_dialog():
    st.session_state.pop("task_restore_candidate_id", None)


@st.dialog(
    tr("Regenerate Task"),
    width="small",
    on_dismiss=_dismiss_task_restore_dialog,
)
def _render_task_restore_dialog(task_id):
    payload = _load_task_restore_payload(task_id)
    if payload is None:
        st.error(tr("Task Restore Failed"))
        if st.button(tr("Cancel"), key="cancel_invalid_task_restore"):
            st.session_state.pop("task_restore_candidate_id", None)
            st.rerun(scope="app")
        return

    st.write(tr("Regenerate Task Confirmation"))
    st.caption(_format_task_subject(payload["subject"], max_length=80))
    cancel_col, load_col = st.columns(2)
    if cancel_col.button(
        tr("Cancel"),
        key="cancel_task_restore",
        use_container_width=True,
    ):
        st.session_state.pop("task_restore_candidate_id", None)
        st.rerun(scope="app")
    if load_col.button(
        tr("Load Task Configuration"),
        key="confirm_task_restore",
        type="primary",
        use_container_width=True,
    ):
        st.session_state["task_restore_payload"] = payload
        st.session_state.pop("task_restore_candidate_id", None)
        st.rerun(scope="app")


def _dismiss_settings_dialog():
    """关闭设置弹窗，并确保下一次整页 rerun 不会再次自动打开。"""
    st.session_state["settings_dialog_open"] = False


def _open_settings_dialog(target_tab=None):
    """打开设置弹窗，并可直接定位到指定业务标签页。"""
    st.session_state["settings_dialog_open"] = True
    if target_tab:
        # 这里只保存稳定的业务 ID，不保存翻译文本；真正创建 tabs 前再根据
        # 当前界面语言解析 label，避免用户切换语言后旧文案成为非法选项。
        st.session_state["settings_dialog_target_tab"] = target_tab


def _open_material_settings_dialog():
    """供视频来源组件回调使用：直接打开素材服务设置。"""
    _open_settings_dialog("material")


def _open_material_center_dialog():
    """侧边导航与快捷入口共用：进入「我的素材」整页。"""
    _goto_page("materials")


def _material_profile_options():
    profiles = _get_local_library().list_merchant_profiles()
    no_profile_label = tr("Public Materials")
    labels_by_id = {
        profile.id: " · ".join(
            item for item in (profile.name, profile.city, profile.id[:6]) if item
        )
        for profile in profiles
    }
    ids_by_label = {label: profile_id for profile_id, label in labels_by_id.items()}
    return profiles, no_profile_label, labels_by_id, ids_by_label


def _render_material_center_page():
    """我的素材：整页拖拽导入 + 类型胶囊 + 彩色封面卡片网格（原型风格）。"""
    library = _get_local_library()
    profiles, no_profile_label, labels_by_id, ids_by_label = (
        _material_profile_options()
    )
    profiles_by_id = {profile.id: profile for profile in profiles}

    st.markdown(
        f"""<div class="inzir-page-head">
            <h1>{tr("Material Center")}</h1>
            <p>{tr("Materials Page Sub")}</p>
        </div>""",
        unsafe_allow_html=True,
    )

    with st.container(key="inzir_drop"):
        st.markdown(f"**{tr('Materials Drop Hint')}**")
        st.caption(tr("Materials Drop Privacy"))
        with st.form("material_center_import_form", clear_on_submit=True):
            local_file_types = sorted(
                extension.removeprefix(".")
                for extension in LOCAL_MATERIAL_EXTENSIONS
            )
            files = st.file_uploader(
                tr("Choose Material Files"),
                type=local_file_types
                + [file_type.upper() for file_type in local_file_types],
                accept_multiple_files=True,
                key="material_center_uploader",
            )
            profile_label = st.selectbox(
                tr("Assign To Merchant"),
                options=[no_profile_label] + list(ids_by_label),
                key="material_center_import_profile",
            )
            tags_text = st.text_input(
                tr("Material Tags"),
                help=tr("Material Tags Help"),
                key="material_center_import_tags",
            )
            license_note = st.text_input(
                tr("Material License Note"),
                help=tr("Material License Note Help"),
                key="material_center_import_license",
            )
            import_submitted = st.form_submit_button(
                tr("Import To Material Center"),
                type="primary",
                use_container_width=True,
            )

        if import_submitted:
            if not files:
                st.warning(tr("Choose At Least One Material"))
            else:
                target_dir = utils.storage_dir("material_library", create=True)
                imported_count = 0
                for uploaded_file in files:
                    try:
                        file_path = _build_uploaded_file_path(
                            uploaded_file,
                            target_dir,
                            LOCAL_MATERIAL_EXTENSIONS,
                            "library",
                        )
                        with open(file_path, "wb") as output_file:
                            output_file.write(uploaded_file.getbuffer())
                        library.add_local_asset(
                            LocalAssetDraft(
                                name=uploaded_file.name,
                                file_path=file_path,
                                merchant_profile_id=ids_by_label.get(profile_label),
                                tags=tags_text,
                                source_type="uploaded",
                                license_note=license_note,
                            )
                        )
                    except ValueError as exc:
                        logger.warning(f"material center import rejected: {exc}")
                    else:
                        imported_count += 1
                if imported_count:
                    _flash(
                        tr("Materials Imported").format(count=imported_count)
                    )
                    st.rerun(scope="app")
                else:
                    st.error(tr("No Materials Imported"))

    with st.expander(tr("Import From Folder"), expanded=False):
        st.caption(tr("Import From Folder Help"))
        with st.form("material_center_folder_import_form"):
            folder_path = st.text_input(
                tr("Folder Path"), key="material_center_folder_path"
            )
            folder_recursive = st.checkbox(
                tr("Folder Import Recursive"),
                value=True,
                key="material_center_folder_recursive",
            )
            folder_profile_label = st.selectbox(
                tr("Assign To Merchant"),
                options=[no_profile_label] + list(ids_by_label),
                key="material_center_folder_profile",
            )
            folder_tags = st.text_input(
                tr("Material Tags"), key="material_center_folder_tags"
            )
            folder_license = st.text_input(
                tr("Material License Note"), key="material_center_folder_license"
            )
            folder_submitted = st.form_submit_button(
                tr("Start Folder Import"),
                use_container_width=True,
            )
        if folder_submitted:
            try:
                folder_results = import_local_folder(
                    folder_path,
                    library=library,
                    merchant_profile_id=ids_by_label.get(folder_profile_label),
                    tags=folder_tags,
                    license_note=folder_license,
                    recursive=folder_recursive,
                )
            except ValueError:
                st.error(tr("Folder Import Failed"))
            else:
                _flash(
                    tr("Folder Import Result").format(
                        imported=len(folder_results["imported"]),
                        skipped=len(folder_results["skipped"]),
                        unsupported=folder_results["unsupported"],
                    )
                )
                st.rerun(scope="app")

    chips_col, merchant_col, search_col = st.columns(
        [2, 2, 2], vertical_alignment="bottom"
    )
    with chips_col:
        with st.container(key="inzir_chips_materials"):
            selected_kind = st.segmented_control(
                tr("Material Type"),
                options=["all", "video", "image"],
                format_func=lambda value: {
                    "all": tr("Scope All"),
                    "video": tr("Scope Video"),
                    "image": tr("Scope Image"),
                }[value],
                default="all",
                key="material_center_kind_filter",
                label_visibility="collapsed",
            )
    with merchant_col:
        selected_profile_label = st.selectbox(
            tr("Merchant Filter"),
            options=[tr("All Merchants"), no_profile_label] + list(ids_by_label),
            key="material_center_profile_filter",
            label_visibility="collapsed",
        )
    with search_col:
        keyword = (
            st.text_input(
                tr("Search Materials"),
                key="material_center_keyword_filter",
                placeholder=tr("Search Materials"),
                label_visibility="collapsed",
            )
            .strip()
            .casefold()
        )

    all_assets = library.list_local_assets()
    selected_profile_id = ids_by_label.get(selected_profile_label)
    filtered_assets = []
    for asset in all_assets:
        if selected_kind != "all" and asset.kind != selected_kind:
            continue
        if selected_profile_label == no_profile_label and asset.merchant_profile_id:
            continue
        if selected_profile_id and asset.merchant_profile_id != selected_profile_id:
            continue
        searchable = " ".join((asset.name, *asset.tags, asset.license_note)).casefold()
        if keyword and keyword not in searchable:
            continue
        filtered_assets.append(asset)

    st.caption(
        tr("Material Count").format(
            shown=len(filtered_assets), total=len(all_assets)
        )
    )
    if not filtered_assets:
        st.info(tr("No Matching Materials"))
        return

    # macOS 隐私权限（TCC）会拦住桌面/文稿里的素材：文件“存在但打不开”，
    # 封面和预览都只能静默降级。这里在页面顶部给出一次性的修复指引，
    # 避免用户只看到色块封面却不知道原因。
    blocked_count = sum(
        1
        for asset in filtered_assets
        if asset.is_available and _media_file_status(asset.file_path) == "unreadable"
    )
    if blocked_count:
        st.warning(tr("Material Access Warning").format(count=blocked_count))

    card_rows = [
        filtered_assets[index : index + 3]
        for index in range(0, len(filtered_assets), 3)
    ]
    for row in card_rows:
        columns = st.columns(3, gap="medium")
        for column, asset in zip(columns, row):
            with column:
                _render_material_card(asset, profiles_by_id)


def _media_file_status(file_path: str) -> str:
    """本地媒体可用性：missing（找不到）/ unreadable（在但读不了）/ ok。

    打包 App 读桌面等目录会被 macOS 权限拦截，文件"存在但打不开"同样要
    当成不可用，否则 st.image/st.video 抛异常会把整页炸掉（实测事故）。
    """
    try:
        with open(str(file_path or ""), "rb"):
            return "ok"
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "unreadable"


def _render_material_card(asset, profiles_by_id: dict) -> None:
    """素材卡片：类型大字封面 + 文件名 + 日期 + 预览与安全移除。"""
    library = _get_local_library()
    owner = profiles_by_id.get(asset.merchant_profile_id)
    with st.container(key=f"media_card_asset_{asset.id}"):
        kind_word = tr("Scope Video") if asset.kind == "video" else tr("Scope Image")
        badge = owner.name if owner else tr("Public Materials")
        st.markdown(
            _media_cover_html(
                color_index=_cover_color_index(asset.id),
                image_data_uri=(
                    _media_cover_data_uri(asset.file_path, asset.id, grid=True)
                    if asset.is_available
                    else ""
                ),
                word=kind_word,
                badge=badge,
            ),
            unsafe_allow_html=True,
        )
        # 文件名必须以独立 markdown 文本渲染（回归测试按精确字符串断言）。
        st.markdown(asset.name)
        meta_bits = [str(tag) for tag in asset.tags if tag]
        asset_time = _format_work_time(str(getattr(asset, "created_at", "") or ""))
        if asset_time:
            meta_bits.append(asset_time)
        if meta_bits:
            st.caption(" · ".join(meta_bits))
        with st.expander(tr("Preview Work"), expanded=False):
            status = _media_file_status(asset.file_path)
            if status == "missing":
                st.warning(tr("Material File Missing"))
            elif status == "unreadable":
                st.warning(tr("Media File Unreadable"))
                st.caption(tr("Media File Permission Hint"))
            elif asset.kind == "image":
                try:
                    st.image(asset.file_path)
                except Exception:
                    st.warning(tr("Media File Unreadable"))
            else:
                try:
                    st.video(asset.file_path)
                except Exception:
                    st.warning(tr("Media File Unreadable"))
        if asset.license_note:
            st.caption(f"{tr('Material License Note')}: {asset.license_note}")
        if st.button(
            tr("Remove From Material Center"),
            key=f"remove_asset_{asset.id}",
            help=tr("Remove Material Index Help"),
            use_container_width=True,
        ):
            if library.remove_local_asset(asset.id):
                selected_ids = st.session_state.get(
                    "selected_local_asset_ids", []
                )
                st.session_state["selected_local_asset_ids"] = [
                    asset_id
                    for asset_id in selected_ids
                    if asset_id != asset.id
                ]
                _flash(tr("Material Index Removed"))
                st.rerun(scope="app")

def _open_works_library_dialog():
    """侧边导航与快捷入口共用：进入「我的作品」整页。"""
    _goto_page("works")


def _open_work_rename_dialog(work_id: str):
    """作品改名使用独立弹窗（Streamlit 不支持嵌套 dialog）。"""
    st.session_state["work_rename_target_id"] = work_id
    st.session_state["work_rename_dialog_open"] = True


def _dismiss_work_rename_dialog():
    st.session_state["work_rename_dialog_open"] = False
    st.session_state["work_rename_target_id"] = ""


def _open_work_preview_dialog(work_id: str):
    """点作品封面上的播放按钮 → 打开预览弹窗。"""
    st.session_state["work_preview_target_id"] = work_id
    st.session_state["work_preview_dialog_open"] = True


def _dismiss_work_preview_dialog():
    st.session_state["work_preview_dialog_open"] = False
    st.session_state["work_preview_target_id"] = ""


def _import_historical_works(library: LocalLibrary) -> int:
    """把任务目录中已生成的成片补录进作品库，返回新增作品数。"""
    known_ids = {work.id for work in library.list_local_works()}
    try:
        entries = sorted(
            os.scandir(utils.task_dir()),
            key=lambda entry: entry.name,
            reverse=True,
        )
    except OSError as exc:
        logger.warning(f"failed to scan task directory for works import: {exc}")
        return 0

    for entry in entries:
        try:
            if not entry.is_dir():
                continue
            versions = []
            for file_name in sorted(os.listdir(entry.path)):
                match = re.match(r"^final-(\d+)\.mp4$", file_name)
                if match:
                    versions.append(
                        {
                            "index": int(match.group(1)),
                            "state": "complete",
                            "video": os.path.join(entry.path, file_name),
                        }
                    )
            if not versions:
                continue
            script_data = _safe_load_task_script(entry.path)
            raw_params = script_data.get("params")
            record_generated_works(
                task_id=entry.name,
                params=raw_params if isinstance(raw_params, dict) else {},
                script=str(script_data.get("script") or ""),
                video_terms=script_data.get("search_terms"),
                video_versions=versions,
                library=library,
            )
        except OSError as exc:
            # 单个任务目录可能正在被删除，不应中断其余历史成片导入。
            logger.warning(
                f"skip unavailable task directory during works import: "
                f"{entry.path}, {exc}"
            )

    return sum(
        1 for work in library.list_local_works() if work.id not in known_ids
    )


def _queue_work_restore(work: LocalWork) -> bool:
    """把作品保存的生成参数交回创建页（与历史任务恢复共用入口）。"""
    restored = build_work_restore_params(work)
    if restored is None:
        return False
    st.session_state["task_restore_payload"] = {
        "task_id": work.task_id,
        "subject": work.title or restored.get("video_subject") or work.id,
        "params": restored,
    }
    # 再做一条：带着保存的参数回到「做视频」。
    _goto_page("create")
    return True


def _cover_color_index(seed: str) -> int:
    """按对象 id 稳定取一套封面配色，作品不多时视觉上接近随机分布。"""
    return sum(ord(char) for char in str(seed)) % 6 + 1


def _cover_data_uri_cached(
    source_path: str,
    source_mtime: float,
    source_size: int,
    cache_key: str,
    grid: bool = False,
) -> str:
    """（缓存）源媒体 → 封面 JPEG 的 data URI；失败返回空字符串走纯色封面。"""
    if thumbnail is None:
        return ""
    cover_path = thumbnail.ensure_media_cover(
        source_path, cache_key, grid=grid
    )
    if not cover_path:
        return ""
    try:
        payload = Path(cover_path).read_bytes()
    except OSError:
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(payload).decode("ascii")


_cover_data_uri_cached = st.cache_data(
    show_spinner=False, max_entries=256
)(_cover_data_uri_cached)


def _media_cover_data_uri(
    source_path: str, cache_key: str, *, grid: bool = False
) -> str:
    """真实封面（视频首帧/图片缩略图）的 data URI，源文件缺失时返回空。

    ``grid=True`` 取 240px 网格小图：卡片封面展示宽度用不到 480px 大图，
    且弹窗一次内嵌几十张 base64 图，大图会把 @st.dialog 的消息流撑死
    （真机实测：弹窗假死、关一次后再也打不开）。
    """
    if not source_path:
        return ""
    try:
        source_stat = os.stat(source_path)
    except OSError:
        return ""
    return _cover_data_uri_cached(
        str(source_path),
        source_stat.st_mtime,
        source_stat.st_size,
        cache_key,
        grid,
    )


def _media_cover_html(
    *,
    color_index: int,
    word: str = "",
    badge: str = "",
    badge_class: str = "",
    chip: str = "",
    image_data_uri: str = "",
    play_overlay: bool = False,
) -> str:
    """彩色封面块（原型卡片视觉）：真实画面优先，可选类型大字、左上角状态角标、右下角胶囊。"""
    parts = [f'<div class="inzir-cover inzir-cover--{color_index}">']
    if image_data_uri:
        parts.append(f'<img class="inzir-cover-img" src="{image_data_uri}" alt="">')
    elif word:
        parts.append(f'<div class="inzir-cover-word">{word}</div>')
    if play_overlay:
        parts.append('<div class="inzir-cover-play"><i class="inzir-cover-play-icon"></i></div>')
    if badge:
        parts.append(
            f'<span class="inzir-badge {badge_class}">{badge}</span>'
        )
    if chip:
        parts.append(f'<span class="inzir-cover-chip">{chip}</span>')
    parts.append("</div>")
    return "".join(parts)


def _format_work_time(value: str) -> str:
    """作品时间戳 → '9月24日' 短标签；解析失败回退日期前缀。"""
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return raw[:10]
    return f"{parsed.month}月{parsed.day}日"


def _render_work_publish_page(work: LocalWork, all_works: list) -> None:
    """作品"发出去"独立整页：编辑文案、一键复制并跳转平台发布页，支持页间导航。"""
    st.markdown(
        f"""<div class="inzir-page-head">
            <h1>{tr("Quick Publish")}</h1>
            <p>{work.title}</p>
        </div>""",
        unsafe_allow_html=True,
    )
    nav_back, _nav_spacer, nav_next = st.columns([1, 4, 1])
    with nav_back:
        if st.button(
            tr("Back To Works"),
            key="publish_back_to_works",
            icon=":material/arrow_back:",
            use_container_width=True,
        ):
            st.session_state["works_publish_target_id"] = ""
            st.rerun(scope="app")
    with nav_next:
        available_ids = [
            candidate.id for candidate in all_works if candidate.is_available
        ]
        can_next = work.id in available_ids and len(available_ids) > 1
        if st.button(
            tr("Next Work"),
            key="publish_next_work",
            icon=":material/arrow_forward:",
            disabled=not can_next,
            use_container_width=True,
        ):
            next_id = available_ids[
                (available_ids.index(work.id) + 1) % len(available_ids)
            ]
            st.session_state["works_publish_target_id"] = next_id
            st.rerun(scope="app")

    st.caption(tr("Publish Notice"))
    platform_ids = list(quick_publish.PUBLISH_PLATFORMS)
    # 平台名（抖音/视频号/小红书/快手）用于选平台和提示该平台限制；
    # 动作文案（去抖音发布）留给下面的跳转按钮。
    platform_names = {
        platform_id: tr(quick_publish.PUBLISH_PLATFORMS[platform_id]["name_key"])
        for platform_id in platform_ids
    }
    # 每个平台各存一份文案：标题/正文/话题数按各自平台上限裁剪，切平台就切文案。
    # P2 智能决策：任务产物里已带自动生成的标题+文案+话题标签（title_tags）
    # 时优先使用，没有再回落到「标题 + 脚本 + 检索词」的通用组装。
    work_metadata = (work.params or {}).get("social_metadata")
    if not isinstance(work_metadata, dict):
        work_metadata = {}
    text_keys = {}
    for platform_id in platform_ids:
        state_key = f"publish_text_{work.id}_{platform_id}"
        if state_key not in st.session_state:
            metadata_text = quick_publish.build_platform_publish_text_from_metadata(
                work_metadata, platform_id
            )
            st.session_state[state_key] = metadata_text or (
                quick_publish.build_platform_publish_text(
                    work.title,
                    work.script,
                    (work.params or {}).get("video_terms"),
                    platform_id,
                )
            )
        text_keys[platform_id] = state_key

    # 键里带上界面语言：切语言后选项文案会变，旧值不再匹配选项会被丢弃。
    platform_pick_key = f"publish_platform_{work.id}_{st.session_state['ui_language']}"
    name_to_platform = {name: pid for pid, name in platform_names.items()}
    picked_name = st.radio(
        tr("Publish Platform Pick"),
        options=list(name_to_platform),
        horizontal=True,
        key=platform_pick_key,
    )
    selected_platform = name_to_platform.get(picked_name, platform_ids[0])
    publish_state_key = text_keys[selected_platform]
    spec = quick_publish.platform_spec(selected_platform)
    st.caption(
        tr("Publish Limit Hint").format(
            platform=platform_names[selected_platform],
            title=spec["title_max"],
            caption=spec["caption_max"],
            hashtags=spec["hashtag_count"],
        )
    )
    if st.button(
        tr("Generate Publish Text"),
        key=f"generate_publish_text_{work.id}_{selected_platform}",
        icon=":material/auto_awesome:",
        use_container_width=True,
    ):
        with st.spinner(tr("Generating Publish Text")):
            generated_text = quick_publish.generate_publish_text(
                work.title, work.script, platform_id=selected_platform
            )
        if generated_text.strip():
            # 写入即生效：同级控件（下方文本框）在本轮之后创建，会直接读到新值。
            # 这里不能再 st.rerun——重跑时浏览器会把旧文案回传，把新文案覆盖掉。
            st.session_state[publish_state_key] = generated_text
            st.toast(tr("Publish Text Generated"))
        else:
            st.error(tr("Publish Text Generation Failed"))
    st.text_area(
        tr("Publish Text"),
        value=st.session_state.get(publish_state_key, ""),
        key=publish_state_key,
        height=140,
        help=tr("Publish Text Help"),
    )
    st.code(st.session_state.get(publish_state_key, ""), language=None)
    st.caption(tr("Publish Copy Hint"))
    platform_cols = st.columns(len(quick_publish.PUBLISH_PLATFORMS))
    for column, (platform_id, platform) in zip(
        platform_cols, quick_publish.PUBLISH_PLATFORMS.items()
    ):
        with column:
            if st.button(
                tr(platform["label_key"]),
                key=f"publish_{platform_id}_{work.id}",
                use_container_width=True,
            ):
                # 一键三连：复制该平台文案 → 打开该平台发布页 → 提示去粘贴。
                # 复制的始终是这个平台自己那份文案，不会把抖音文案粘到小红书。
                copied = quick_publish.copy_text_to_clipboard(
                    st.session_state.get(text_keys[platform_id], "")
                )
                if _is_headless_server():
                    st.info(
                        tr("Publish Open Fallback").format(
                            url=platform["url"]
                        )
                    )
                else:
                    webbrowser.open(platform["url"])
                if copied:
                    st.toast(
                        tr("Publish Text Copied").format(
                            platform=platform_names[platform_id]
                        )
                    )
                else:
                    st.warning(tr("Publish Text Copy Manual"))


def _render_work_card(work: LocalWork, profiles_by_id: dict) -> None:
    """作品卡片：真实首帧封面（点封面弹预览）+ 标题 + 主操作行 + 改名/移除。"""
    library = _get_local_library()
    owner = profiles_by_id.get(work.merchant_profile_id)
    with st.container(key=f"media_card_work_{work.id}"):
        badge = tr("Work Status Done") if work.is_available else tr("Work File Missing")
        st.markdown(
            _media_cover_html(
                color_index=_cover_color_index(work.id),
                image_data_uri=(
                    _media_cover_data_uri(work.video_path, work.id)
                    if work.is_available
                    else ""
                ),
                badge=badge,
                badge_class="" if work.is_available else "inzir-badge--warn",
                chip=tr("Video Version Label").format(index=work.version_index),
                play_overlay=work.is_available,
            ),
            unsafe_allow_html=True,
        )
        # 透明按钮盖在封面上（CSS 定位）：点卡片任意位置即弹预览。
        # 播放浮层已表达语义，按钮本体不再带"预览视频"文字与悬浮标签。
        if work.is_available and st.button(
            " ",
            key=f"cover_preview_{work.id}",
            icon=":material/play_arrow:",
        ):
            _open_work_preview_dialog(work.id)
            st.rerun(scope="app")
        # 标题走 clamp 样式（最多两行省略），回归测试按子串断言不受影响。
        st.markdown(
            f'<div class="inzir-card-title">{work.title}</div>',
            unsafe_allow_html=True,
        )
        owner_label = owner.name if owner else tr("Public Materials")
        st.caption(f"{owner_label} · {_format_work_time(work.created_at)}")

        action_cols = st.columns(3, gap="small")
        with action_cols[0]:
            if st.button(
                tr("Quick Publish"),
                key=f"publish_open_{work.id}",
                type="primary",
                disabled=not work.is_available,
                use_container_width=True,
            ):
                st.session_state["works_publish_target_id"] = work.id
                st.rerun(scope="app")
        with action_cols[1]:
            if work.is_available:
                # 打包 App 里 st.download_button 会被系统 WebKit 当成可显示内容
                # 直接导航成整窗全屏播放且无法退出，因此统一走「原生保存优先
                # + 下载兜底」入口。
                _render_video_save_action(
                    work.video_path,
                    _build_video_download_name(
                        work.title, work.version_index, 1
                    ),
                    key_prefix=f"save_work_{work.id}",
                )
        with action_cols[2]:
            if st.button(
                tr("Regenerate From Work"),
                key=f"regenerate_work_{work.id}",
                help=tr("Regenerate From Work Help"),
                use_container_width=True,
            ):
                if _queue_work_restore(work):
                    st.rerun(scope="app")
                else:
                    st.error(tr("Work Restore Failed"))

        more_cols = st.columns([1, 2], gap="small")
        with more_cols[0]:
            if st.button(
                tr("Rename Work"),
                key=f"rename_work_{work.id}",
                use_container_width=True,
            ):
                _open_work_rename_dialog(work.id)
                st.rerun(scope="app")
        with more_cols[1]:
            if st.button(
                tr("Remove From Works Library"),
                key=f"remove_work_{work.id}",
                help=tr("Remove Work Index Help"),
                use_container_width=True,
            ):
                if library.remove_local_work(work.id):
                    _flash(tr("Work Index Removed"))
                    st.rerun(scope="app")


def _render_works_page():
    """我的作品：整页胶囊筛选 + 彩色封面卡片网格（原型风格）。"""
    library = _get_local_library()
    profiles, no_profile_label, labels_by_id, ids_by_label = (
        _material_profile_options()
    )
    profiles_by_id = {profile.id: profile for profile in profiles}

    publish_target_id = str(
        st.session_state.get("works_publish_target_id") or ""
    )
    publish_work = (
        library.get_local_work(publish_target_id) if publish_target_id else None
    )
    if publish_work:
        # 发布是独立整页：进入后不再显示作品列表，靠页内导航前进/返回。
        _render_work_publish_page(publish_work, library.list_local_works())
        return

    st.markdown(
        f"""<div class="inzir-page-head">
            <h1>{tr("Works Library")}</h1>
            <p>{tr("Works Page Sub")}</p>
        </div>""",
        unsafe_allow_html=True,
    )

    chips_col, merchant_col, search_col, refresh_col = st.columns(
        [2, 2, 2, 1], vertical_alignment="bottom"
    )
    with chips_col:
        with st.container(key="inzir_chips_works"):
            scope = st.segmented_control(
                tr("Works Scope Label"),
                options=["all", "week"],
                format_func=lambda value: {
                    "all": tr("Scope All"),
                    "week": tr("Scope Recent Week"),
                }[value],
                default="all",
                key="works_library_scope",
                label_visibility="collapsed",
            )
    with merchant_col:
        selected_profile_label = st.selectbox(
            tr("Merchant Filter"),
            options=[tr("All Merchants"), no_profile_label] + list(ids_by_label),
            key="works_library_profile_filter",
            label_visibility="collapsed",
        )
    with search_col:
        keyword = (
            st.text_input(
                tr("Search Works"),
                key="works_library_keyword_filter",
                placeholder=tr("Search Works"),
                label_visibility="collapsed",
            )
            .strip()
            .casefold()
        )
    with refresh_col:
        if st.button(
            tr("Refresh Works"),
            key="works_library_refresh",
            icon=":material/refresh:",
            use_container_width=True,
        ):
            # loading 放在点击当轮渲染：数据拉取本身极快，不给短暂 loading
            # 用户会以为按钮没反应；停留约半秒后换新数据。
            with st.spinner(tr("Refreshing Works")):
                time.sleep(0.6)
            st.rerun(scope="app")

    with st.expander(tr("Import Works From History"), expanded=False):
        st.caption(tr("Import Works From History Help"))
        if st.button(
            tr("Import Works"),
            key="works_library_import_history",
            use_container_width=True,
        ):
            imported_count = _import_historical_works(library)
            if imported_count:
                _flash(tr("Works Imported").format(count=imported_count))
                st.rerun(scope="app")
            else:
                st.info(tr("No Works Imported"))

    all_works = library.list_local_works()
    selected_profile_id = ids_by_label.get(selected_profile_label)
    # created_at 是 UTC 带时区时间，统一转 UTC 后再比较；直接与本地 naive
    # 时间比较会抛 TypeError（点「最近一周」整页数据消失的根因）。
    week_cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    filtered_works = []
    for work in all_works:
        if selected_profile_label == no_profile_label and work.merchant_profile_id:
            continue
        if selected_profile_id and work.merchant_profile_id != selected_profile_id:
            continue
        if scope == "week":
            try:
                created = datetime.fromisoformat(str(work.created_at or ""))
            except ValueError:
                created = None
            if created is not None:
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                if created.astimezone(timezone.utc) < week_cutoff:
                    continue
        searchable = " ".join((work.title, work.script, work.task_id)).casefold()
        if keyword and keyword not in searchable:
            continue
        filtered_works.append(work)

    st.caption(
        tr("Works Count").format(
            shown=len(filtered_works), total=len(all_works)
        )
    )
    if not filtered_works:
        st.info(tr("No Matching Works"))
        return

    card_rows = [
        filtered_works[index : index + 3]
        for index in range(0, len(filtered_works), 3)
    ]
    for row in card_rows:
        columns = st.columns(3, gap="medium")
        for column, work in zip(columns, row):
            with column:
                _render_work_card(work, profiles_by_id)


def _save_work_rename(work_id: str) -> None:
    """改名弹窗的保存回调；回调先行执行，弹窗以单次干净运行收尾。"""
    library = _get_local_library()
    new_title = str(
        st.session_state.get("work_rename_title_input") or ""
    ).strip()
    try:
        updated = library.rename_local_work(work_id, new_title)
    except ValueError:
        st.session_state["work_rename_save_error"] = "title_required"
        return
    if updated is not None:
        st.session_state["work_rename_save_error"] = ""
        st.toast(tr("Work Title Updated"))
    st.session_state["work_rename_dialog_open"] = False
    st.session_state["work_rename_target_id"] = ""


@st.dialog(tr("Rename Work"), width="medium", on_dismiss=_dismiss_work_rename_dialog)
def _render_work_rename_dialog():
    """作品标题改名弹窗；保存后回到作品库。"""
    library = _get_local_library()
    work_id = str(st.session_state.get("work_rename_target_id") or "")
    work = library.get_local_work(work_id) if work_id else None
    if work is None:
        st.info(tr("Work Rename Target Missing"))
        if st.button(
            tr("Cancel"),
            key="work_rename_cancel_button",
            use_container_width=True,
            on_click=_dismiss_work_rename_dialog,
        ):
            st.rerun(scope="app")
        return

    st.text_input(
        tr("Work Title"),
        value=work.title,
        key="work_rename_title_input",
        max_chars=255,
    )
    if st.session_state.get("work_rename_save_error") == "title_required":
        st.error(tr("Work Title Required"))
    action_cols = st.columns(2)
    with action_cols[0]:
        if st.button(
            tr("Cancel"),
            key="work_rename_cancel_button",
            use_container_width=True,
            on_click=_dismiss_work_rename_dialog,
        ):
            st.rerun(scope="app")
    with action_cols[1]:
        if st.button(
            tr("Save Work Title"),
            key="work_rename_save_button",
            type="primary",
            use_container_width=True,
            on_click=_save_work_rename,
            args=(work.id,),
        ):
            st.rerun(scope="app")


@st.dialog(" ", width="large", on_dismiss=_dismiss_work_preview_dialog)
def _render_work_preview_dialog():
    """作品预览弹窗：点卡片封面上的播放按钮打开，独立弹窗内播放成片。

    弹窗标题不用"预览视频"字样（封面上的播放按钮已表达预览语义），
    标题栏只留空位与关闭按钮，作品名直接显示在内容顶部。
    关闭只走标题栏右上角的 X（on_dismiss 清状态）；弹窗内不再放"取消"按钮
    ——点它只是把弹窗重绘成空壳并误报"成片文件已丢失"（2026-09-30 实测）。
    """
    library = _get_local_library()
    work_id = str(st.session_state.get("work_preview_target_id") or "")
    work = library.get_local_work(work_id) if work_id else None
    if work is None:
        if work_id:
            # 记录真的没了（索引被删）：如实提示，仍由右上角 X 关闭。
            st.warning(tr("Work File Missing"))
        else:
            # 空目标（X 关闭后 fragment 可能再跑一次）：静默收尾，不误报文件丢失。
            _dismiss_work_preview_dialog()
        return
    st.caption(work.title)
    status = _media_file_status(work.video_path)
    if status == "missing":
        st.warning(tr("Work File Missing"))
    elif status == "unreadable":
        st.warning(tr("Media File Unreadable"))
        st.caption(tr("Media File Permission Hint"))
    else:
        try:
            st.video(work.video_path)
        except Exception:
            st.warning(tr("Media File Unreadable"))


def _render_brand(available_update: str | None = None):
    """渲染项目名称、当前版本和可选的更新入口。"""
    update_link = ""
    if available_update:
        update_label = html.escape(
            tr("Update Available").format(version=available_update)
        )
        # Streamlit 会继续用 Markdown 解析传入的 HTML。这里保持链接为单行，
        # 避免多行字符串的缩进被识别成代码块，导致页面直接显示 HTML 源码。
        update_link = (
            '<a class="mpt-brand__update" '
            f'href="{version_checker.LATEST_RELEASE_PAGE_URL}" '
            'target="_blank" rel="noopener noreferrer" '
            f'aria-label="{update_label}" title="{update_label}">'
            f"{update_label}</a>"
        )
    st.markdown(
        f"""
        <h1 class="mpt-brand">
            <span class="mpt-brand__name">{html.escape(str(config.project_name))}</span>
            <a class="mpt-brand__version"
               href="{html.escape(str(config.project_url), quote=True)}"
               target="_blank"
               rel="noopener noreferrer"
               aria-label="打开{html.escape(str(config.project_name), quote=True)}官网"
               title="打开产品官网">v{html.escape(str(config.project_version))}</a>
            {update_link}
        </h1>
        """,
        unsafe_allow_html=True,
    )


@st.fragment(run_every="1s")
def _render_pending_version_check():
    """检查未完成时只刷新品牌区域，避免阻塞或反复执行整页表单。"""
    snapshot = version_checker.poll_available_update(config.project_version)
    if snapshot.complete:
        # 检查完成后刷新一次整页，让顶部栏改为静态渲染并停止 fragment 轮询。
        # 该刷新发生在后台请求完成之后，不会延迟初始页面的其它内容。
        st.rerun(scope="app")
    _render_brand()


def _render_top_bar():
    """渲染品牌、任务管理、设置和语言切换组成的页面顶部栏。"""
    # 顶部栏分为品牌区和操作区两个独立区域。窄屏下由 Streamlit
    # 将两个区域整体换行，操作区内部再根据剩余宽度自动换行。
    with st.container(key="top_bar"):
        brand_col, actions_col = st.columns(
            [3.5, 2.0],
            vertical_alignment="center",
            gap="small",
        )

    with brand_col:
        if not config.show_upstream_updates:
            _render_brand()
        else:
            update_snapshot = version_checker.poll_available_update(config.project_version)
            if update_snapshot.complete:
                _render_brand(update_snapshot.available_version)
            else:
                _render_pending_version_check()

    with actions_col:
        with st.container(
            key="top_bar_actions",
            horizontal=True,
            horizontal_alignment="right",
            vertical_alignment="center",
            gap="small",
            width="stretch",
        ):
            _render_task_manager_entry()

            language_codes = list(locales.keys())
            selected_index = 0
            for i, code in enumerate(language_codes):
                if code == st.session_state.get("ui_language", ""):
                    selected_index = i

            selected_language_code = st.selectbox(
                "Language / 语言",
                options=language_codes,
                index=selected_index,
                format_func=lambda code: locales[code].get("Language", code),
                key="top_language_code_selector",
                label_visibility="collapsed",
                width=180,
            )
            if selected_language_code:
                previous_language = st.session_state.get("ui_language", "")
                if selected_language_code != previous_language:
                    logger.info(
                        "UI language changed by user: "
                        f"previous_language={previous_language or '<empty>'}, "
                        f"selected_language={selected_language_code}"
                    )
                    st.session_state["ui_language"] = selected_language_code
                    # 浏览器自动识别只影响当前会话；只有用户主动切换下拉框时才
                    # 写入 config.toml，后续新会话将优先使用该明确选择。
                    _set_runtime_config("ui", "language", selected_language_code)
                    _save_runtime_config()
                    # 切换语言后强制刷新，避免 selectbox 继续展示旧语言文案。
                    st.rerun()


support_locales = [
    "zh-CN",
    "zh-HK",
    "zh-TW",
    "de-DE",
    "en-US",
    "es-ES",
    "fr-FR",
    "it-IT",
    "ru-RU",
    "vi-VN",
    "th-TH",
    "tr-TR",
]


# -----------------------------------------------------------------------------
# 通用 UI 组件、资源缓存与日志
# -----------------------------------------------------------------------------


@st.cache_data(ttl=30, show_spinner=False)
def get_all_fonts():
    # 字体目录很少变化，但 Streamlit 每次控件交互都会 rerun 页面。短周期缓存
    # 可以避免连续重复 os.walk，同时保证新增字体后最多 30 秒即可被发现。
    fonts = []
    for root, dirs, files in os.walk(font_dir):
        for file in files:
            # .otf 同样是可用字体（思源黑体等），FONT_DISPLAY_NAMES 也已为
            # 部分 OTF 准备了中文名；只认 ttf/ttc 会让这些字体在选单里消失。
            if file.endswith(".ttf") or file.endswith(".ttc") or file.endswith(".otf"):
                fonts.append(file)
    fonts.sort()
    return fonts


# 字体文件名 → 中文友好名。字体文件名直接暴露给用户不可读（英文品牌名+字重
# 后缀），中文界面用这份映射展示“微软雅黑 · 加粗”这类名字；其它语言界面
# 与未收录的新字体保持显示文件名，避免翻译误导。
FONT_DISPLAY_NAMES = {
    "MicrosoftYaHeiBold.ttc": "微软雅黑 · 加粗",
    "MicrosoftYaHeiNormal.ttc": "微软雅黑 · 常规",
    "STHeitiLight.ttc": "华文黑体 · 细",
    "STHeitiMedium.ttc": "华文黑体 · 中黑",
    "SmileySans-Oblique.otf": "得意黑 · 斜体",
    "SmileySans-Oblique.ttf": "得意黑 · 斜体",
    "AlimamaDongFangDaKai-Regular.otf": "阿里妈妈东方大楷",
    "AlimamaDongFangDaKai-Regular.ttf": "阿里妈妈东方大楷",
    "DouyinSansBold.otf": "抖音美好体 · 加粗",
    "SourceHanSansCN-Bold.otf": "思源黑体 · 粗",
    "SourceHanSansCN-Medium.otf": "思源黑体 · 中黑",
    "SourceHanSerifCN-Bold.otf": "思源宋体 · 粗",
    "SourceHanSerifCN-Medium.otf": "思源宋体 · 中黑",
    "MaokenAssortedSans.otf": "猫啃什锦黑",
    "MaokenAssortedSans.ttf": "猫啃什锦黑",
    "MaokenAssortedSans-Lite.otf": "猫啃什锦黑 · 细",
    "MaokenAssortedSans-Lite.ttf": "猫啃什锦黑 · 细",
    "YunFengFeiYun.ttf": "云峰飞云体",
    "ZCOOLQingKeHuangYou-Regular.ttf": "站酷庆科黄油体",
    "Charm-Bold.ttf": "Charm 手写体（英文）",
    "Charm-Regular.ttf": "Charm 手写体（英文）",
    "BeVietnamPro-Bold.ttf": "Be Vietnam Pro（越南文）",
    "BeVietnamPro-Medium.ttf": "Be Vietnam Pro（越南文）",
    "UTM Kabel KT.ttf": "UTM Kabel（越南文）",
}


def _is_chinese_ui() -> bool:
    """当前界面是否为中文。format_func 回调可能在脚本运行上下文之外被
    AppTest 等工具重放，此时不能读取 st.session_state，因此调用方必须在
    渲染期先捕获结果，回调里只使用闭包变量。"""
    try:
        ui_language = str(st.session_state.get("ui_language", "") or "").lower()
    except Exception:
        return False
    return ui_language.startswith("zh")


def _font_display_name(font_file: str) -> str:
    """字体卡片的名称行：中文界面用友好名，其它语言用文件名。"""
    if _is_chinese_ui():
        return FONT_DISPLAY_NAMES.get(font_file, font_file)
    return font_file


def _font_sample_text(font_file: str) -> str:
    """字体预览样字：优先用友好名当样字（看名字即看效果）。

    纯英文字体（名称里标了「英文」「越南文」或文件名本身是纯 ASCII 且
    不在中文映射里）用拉丁样字，避免用缺字形的中文样字渲染出一排豆腐块。
    """
    display = FONT_DISPLAY_NAMES.get(font_file, "")
    if display and not any(marker in display for marker in ("（英文）", "（越南文）")):
        return display
    if display:
        return "AaBbYy 123"
    stem = os.path.splitext(font_file)[0]
    return stem if stem.isascii() else f"{stem} AaBb 123"


def _font_preview_data_uri_cached(
    font_file: str, sample_text: str
) -> str:
    """（缓存）用真实字体文件把样字渲染成预览图 → data URI。

    剪映式字体选择的关键：用户看到的每个选项就是该字体的真实效果，
    而不是字体文件名。PIL 直接读 resource/fonts 里的字体文件渲染，
    打包 App 里同样可用，不依赖浏览器端加载字体。
    """
    try:
        from PIL import Image, ImageDraw, ImageFont

        font_path = os.path.join(font_dir, font_file)
        font = ImageFont.truetype(font_path, 72)
        scale = 2
        width, height = 480, 88
        image = Image.new("RGB", (width * scale, height * scale), "#FFFFFF")
        draw = ImageDraw.Draw(image)
        draw.text(
            (12 * scale, height * scale // 2),
            sample_text,
            font=font,
            fill="#1E2430",
            anchor="lm",
        )
        image = image.resize((width, height), Image.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=82)
    except Exception:
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


_font_preview_data_uri_cached = st.cache_data(
    show_spinner=False, max_entries=128
)(_font_preview_data_uri_cached)


def _select_font_card(font_file: str) -> None:
    """字体卡片回调：写会话（沿用 font_name_select 稳定键）+ 配置。"""
    st.session_state[localized_widget_key("font_name_select")] = font_file
    _set_runtime_config("ui", "font_name", font_file)


def _current_font_choice() -> str:
    """当前字体：会话稳定键 → 运行配置 → 默认值。"""
    font_names = get_all_fonts()
    chosen = str(
        st.session_state.get(localized_widget_key("font_name_select"))
        or config.ui.get("font_name")
        or DEFAULT_SUBTITLE_SETTINGS["font_name"]
        or ""
    )
    if chosen in font_names:
        return chosen
    return font_names[0] if font_names else ""


def _render_font_picker(disabled: bool) -> str:
    """字体选择卡片：每行用该字体真实渲染样字，所见即所得。

    剪映式竖排列表：固定高度容器内滚动，行宽等于栏宽，预览字保持
    清晰可读。沿用 ``font_name_select`` 稳定键：智能包装/模板同步仍在
    用 ``_set_stable_widget_value("font_name_select", ...)`` 写这个键，
    卡片化之后同步链路不用改。
    """
    font_names = get_all_fonts()
    if not font_names:
        return ""
    current = _current_font_choice()
    with st.container(height=320, border=False):
        for font_file in font_names:
            selected = font_file == current
            preview = _font_preview_data_uri_cached(
                font_file, _font_sample_text(font_file)
            )
            preview_html = (
                f'<div class="inzir-font-preview{" inzir-font-preview--on" if selected else ""}">'
                + (
                    f'<img class="inzir-font-img" src="{preview}" alt="">'
                    if preview
                    else f'<div class="inzir-font-fallback">{_font_sample_text(font_file)}</div>'
                )
                + "</div>"
            )
            with st.container(border=True, key=f"font_card_{font_file}"):
                st.markdown(preview_html, unsafe_allow_html=True)
                st.button(
                    f'{tr("Style Card Selected")} · {_font_display_name(font_file)}'
                    if selected
                    else _font_display_name(font_file),
                    key=f"font_card_use_{font_file}",
                    type="primary" if selected else "secondary",
                    on_click=_select_font_card,
                    args=(font_file,),
                    disabled=disabled,
                    use_container_width=True,
                )
    return current


@st.cache_data(ttl=30, show_spinner=False)
def get_all_songs():
    # 背景音乐与字体使用相同的短周期策略，不做永久缓存，兼顾 rerun 性能和
    # 用户运行期间手动添加音乐文件的场景。
    songs = []
    for root, dirs, files in os.walk(song_dir):
        for file in files:
            if file.endswith(".mp3"):
                songs.append(file)
    return songs


def open_task_folder(task_id):
    try:
        # task_id 应始终是服务端生成的 UUID。这里先做格式校验，避免异常值
        # 通过路径拼接访问任务目录之外的位置，也避免后续打开目录时触发
        # 平台 shell 对特殊字符的解释。
        normalized_task_id = str(UUID(str(task_id)))
        tasks_root = os.path.abspath(os.path.join(root_dir, "storage", "tasks"))
        path = os.path.abspath(os.path.join(tasks_root, normalized_task_id))

        # 即使 UUID 校验通过，也再次确认最终路径仍在任务根目录内，避免
        # 未来调用方调整 task_id 来源时引入路径穿越风险。
        if not path.startswith(tasks_root + os.sep):
            logger.warning(f"invalid task folder path: {path}")
            return

        if os.path.isdir(path):
            _open_local_directory(path)
    except Exception as e:
        logger.exception(f"failed to open task folder: task_id={task_id}, error={e}")


@st.cache_resource
def init_log():
    # 基础日志 Handler 属于进程级资源，而不是页面会话状态。Streamlit 每次组件
    # 交互都会 rerun 页面脚本，代码热重载也可能让缓存失效。日志初始化只能
    # 精确替换终端 Handler，不能清空正在生成任务使用的 WebUI 临时 Handler。
    _lvl = "DEBUG"
    # 持久化文件日志供诊断包导出；5MB 轮转、最多保留 3 个文件。
    configure_file_logger(utils.storage_dir("logs", create=True), level=_lvl)

    return configure_terminal_logger(
        sys.stdout,
        level=_lvl,
        colorize=True,
    )


init_log()


def tr_optional(key, fallback_language=""):
    loc = locales.get(st.session_state["ui_language"], {})
    value = loc.get("Translation", {}).get(key, "")
    if not value and fallback_language:
        fallback_loc = locales.get(fallback_language, {})
        value = fallback_loc.get("Translation", {}).get(key, "")
    return value if value else ""


def render_onboarding_tour():
    # 引导只覆盖三个稳定入口，不尝试控制 Dialog、Tabs 或业务表单。这样既能让
    # 新用户理解完整流程，也不会把引导状态与 Streamlit 的动态组件生命周期耦合。
    # 只在首次启动展示：落盘标记防止"每次打开都弹"；会话内用状态保持渲染，
    # 避免引导走到一半被下一次运行卸载。
    marker = os.path.join(utils.storage_dir(), "onboarding_done.marker")
    if not st.session_state.get("onboarding_active"):
        if os.path.exists(marker):
            return
        st.session_state["onboarding_active"] = True
        try:
            with open(marker, "w", encoding="utf-8") as f:
                f.write("done")
        except Exception:
            pass
    # 三个入口都落在默认展示的「一键自动剪辑」面板上：精细模式面板在
    # Tab 未选中时是隐藏的，引导不能指向看不见的元素。
    steps = [
        Tour.bind(
            "open_settings_dialog_button",
            title=tr("Onboarding Model Settings Title"),
            desc=tr("Onboarding Model Settings Description"),
            side="right",
            align="start",
        ),
        Tour.bind(
            "quick_create_card",
            title=tr("Onboarding Creation Settings Title"),
            desc=tr("Onboarding Creation Settings Description"),
            side="top",
            align="center",
        ),
        Tour.bind(
            "quick_create_generate_button",
            title=tr("Onboarding Generate Video Title"),
            desc=tr("Onboarding Generate Video Description"),
            side="top",
            align="center",
        ),
    ]

    # streamlit-tour 1.1.0 没有在 Python 构造参数中暴露导航文案，但底层
    # Driver.js 支持在每一步的 popover 配置中覆盖按钮文本。这里统一注入本地化
    # 文案，并对内容做 HTML 转义，因为组件会通过 innerHTML 渲染这些字段。
    previous_text = html.escape(tr("Onboarding Previous"))
    next_text = html.escape(tr("Onboarding Next"))
    done_text = html.escape(tr("Onboarding Done"))
    for index, step in enumerate(steps):
        step.popover["prevBtnText"] = f"&larr; {previous_text}"
        # Driver.js 会在合并单步配置时覆盖已经替换过变量的进度模板，因此直接
        # 写入当前步骤和总步骤数，避免页面显示未解析的 {{current}} 占位符。
        step.popover["progressText"] = f"{index + 1} / {len(steps)}"
        if index == len(steps) - 1:
            step.popover["doneBtnText"] = done_text
        else:
            step.popover["nextBtnText"] = f"{next_text} &rarr;"

    tour = Tour(
        steps=steps,
        key=ONBOARDING_TOUR_KEY,
        show_progress=True,
        animate=True,
        overlay_opacity=0.55,
        one_time_tour=True,
    )

    # 每个 Streamlit 会话只主动启动一次。是否已经完成则由组件通过浏览器
    # localStorage 判断，避免页面 rerun 或普通控件交互反复弹出引导。
    auto_start_key = f"{ONBOARDING_TOUR_KEY}-auto-started"
    if not st.session_state.get(auto_start_key, False):
        st.session_state[auto_start_key] = True
        tour.start()


def _render_generation_logs(task_id):
    """渲染后台任务日志快照，不从工作线程访问 Streamlit 会话状态。

    技术日志默认折叠进"查看详情"，避免客户在生成过程中看到大段
    程序员日志；技术支持排查时再展开。
    """
    if config.ui.get("hide_log", False):
        return

    log_records = webui_task.get_task_logs(task_id)
    if not log_records:
        return

    with st.expander(tr("Task Technical Logs"), expanded=False):
        st.code("\n".join(log_records))


# 阶段化进度的固定展示顺序。terms（搜索词）不单独展示，与 materials
# 合并为"挑选画面"一个小白可理解的阶段。
_TASK_STAGE_DISPLAY = (
    ("script", "Task Stage Script"),
    ("polish", "Task Stage Polish"),
    ("audio", "Task Stage Audio"),
    ("subtitle", "Task Stage Subtitle"),
    ("materials", "Task Stage Materials"),
    ("video", "Task Stage Video"),
)

# current_stage 缺失时（旧任务/兼容路径）按进度值推断所处阶段。
_TASK_STAGE_PROGRESS_FALLBACK = (
    (50, "video"),
    (40, "materials"),
    (30, "subtitle"),
    (20, "audio"),
    (10, "terms"),
    (0, "script"),
)


def _resolve_task_stage(task) -> str:
    """从任务快照解析当前阶段；terms 归并到 materials 展示。"""
    stage = str((task or {}).get("current_stage") or "").strip().lower()
    if not stage:
        progress = max(0, min(100, int((task or {}).get("progress", 0) or 0)))
        for threshold, fallback in _TASK_STAGE_PROGRESS_FALLBACK:
            if progress >= threshold:
                stage = fallback
                break
    if stage == "terms":
        stage = "materials"
    return stage


def _render_task_stage_progress(task):
    """阶段化进度条 + 科技感动效：当前阶段脉冲高亮，已完成阶段打勾。

    替代原来裸露的"Generating Video"提示，客户能看懂视频做到哪一步了。
    """
    stage = _resolve_task_stage(task)
    progress = max(0, min(100, int((task or {}).get("progress", 0) or 0)))
    stage_order = {stage_id: index for index, (stage_id, _) in enumerate(_TASK_STAGE_DISPLAY)}
    current_index = stage_order.get(stage, 0)

    cells = []
    for index, (_, label_key) in enumerate(_TASK_STAGE_DISPLAY):
        if index < current_index:
            state_class = "is-done"
        elif index == current_index:
            state_class = "is-active"
        else:
            state_class = ""
        cells.append(
            f'<div class="inzir-stage {state_class}">'
            f'<span class="inzir-stage-dot"></span>'
            f'<span class="inzir-stage-label">{tr(label_key)}</span>'
            f"</div>"
        )
    st.markdown(
        f'<div class="inzir-stagebar">'
        f'<div class="inzir-stagebar-track">'
        f'<div class="inzir-stagebar-fill" style="width:{progress}%"></div>'
        f"</div>"
        f'<div class="inzir-stagebar-cells">{"".join(cells)}</div>'
        f"</div>",
        unsafe_allow_html=True,
    )


# 全屏 Loading 中每个阶段的一句话说明，让用户知道这一刻在做什么。
_TASK_STAGE_HINT_KEYS = {
    "script": "Task Loading Hint Script",
    "polish": "Task Loading Hint Polish",
    "audio": "Task Loading Hint Audio",
    "subtitle": "Task Loading Hint Subtitle",
    "materials": "Task Loading Hint Materials",
    "video": "Task Loading Hint Video",
}

# 有子进度的阶段：文案带 {done}/{total}，避免用户盯着不动的百分比以为卡死。
_TASK_STAGE_PROGRESS_HINT_KEYS = {
    "materials": "Task Loading Hint Materials Progress",
    "video": "Task Loading Hint Video Progress",
}

# 用户在全屏 Loading 上点"后台运行"后，记录被收起的任务。
# 按 task_id 记录，新任务天然不受影响，无需额外清理。
GENERATION_OVERLAY_MINIMIZED_KEY = "generation_overlay_minimized_task_id"


def _render_fullscreen_loading(task, task_id):
    """生成期间的全屏 Loading：整屏磨砂背景 + 阶段步骤 + 大号百分比。

    替代原先暴露在页面上的裸进度与可展开技术日志——客户在生成过程中只看到
    "智能剪辑"的画面语言，任何程序日志都不出现。轮询 Fragment 每 0.5s 重绘。

    必须拆成两层独立 st.markdown：背景层（磨砂遮罩 + 呼吸光晕）的 HTML 字符串
    恒定不变，React 轮询时不会重建它，动画因此连续；内容面板层（百分比/提示）
    每 0.5s 变化、会被重建，但面板自身没有长周期动画，重建不可感知。此前单块
    HTML 里混着进度值，进度一变整个遮罩连同 54vw 大光晕一起重建，光晕呼吸
    从 opacity .16 重启，肉眼就是"整屏一闪一闪"。
    """
    stage = _resolve_task_stage(task)
    progress = max(0, min(100, int((task or {}).get("progress", 0) or 0)))
    stage_order = {stage_id: index for index, (stage_id, _) in enumerate(_TASK_STAGE_DISPLAY)}
    current_index = stage_order.get(stage, 0)

    steps = []
    for index, (_, label_key) in enumerate(_TASK_STAGE_DISPLAY):
        if index < current_index:
            state_class = "is-done"
            dot_text = "✓"
            state_text = tr("Task Loading State Done")
        elif index == current_index:
            state_class = "is-active"
            dot_text = str(index + 1)
            state_text = tr("Task Loading State Active")
        else:
            state_class = ""
            dot_text = str(index + 1)
            state_text = tr("Task Loading State Queued")
        if index:
            line_class = " is-done" if index <= current_index else ""
            steps.append(f'<div class="inzir-lstep-line{line_class}"></div>')
        steps.append(
            f'<div class="inzir-lstep {state_class}">'
            f'<span class="inzir-lstep-dot">{dot_text}</span>'
            f'<span class="inzir-lstep-label">{tr(label_key)}</span>'
            f'<span class="inzir-lstep-state">{state_text}</span>'
            f"</div>"
        )

    hint = tr(_TASK_STAGE_HINT_KEYS.get(stage, "Task Loading Hint Video"))
    # 挑画面 / 剪辑合成是最慢的两段（本地照片逐张渲染、片段逐个裁剪拼接），
    # 有"第几个/共几个"时把具体进度写进提示语，用户才知道不是在卡死。
    stage_done = int((task or {}).get("stage_done", 0) or 0)
    stage_total = int((task or {}).get("stage_total", 0) or 0)
    if 0 < stage_done <= stage_total and stage_total > 1:
        progress_hint_key = _TASK_STAGE_PROGRESS_HINT_KEYS.get(stage)
        if progress_hint_key:
            hint = tr(progress_hint_key).format(
                done=stage_done, total=stage_total
            )
    stage_label = tr(dict(_TASK_STAGE_DISPLAY).get(stage, "Task Stage Video"))

    # 背景层：字符串恒定，永不重建，光晕呼吸动画保持连续。
    st.markdown(
        '<div class="inzir-loading-overlay" aria-hidden="true">'
        '<div class="inzir-loading-aurora"></div>'
        "</div>",
        unsafe_allow_html=True,
    )

    panel_html = (
        '<div class="inzir-loading-panelwrap" role="status" aria-live="off">'
        f'<div class="inzir-loading-panel">'
        f'<div class="inzir-lsteps">{"".join(steps)}</div>'
        f'<div class="inzir-loading-title">{tr("Task Loading Title")}</div>'
        f'<div class="inzir-loading-caption">{tr("Task Loading Running")}</div>'
        f'<div class="inzir-loading-stage">{stage_label}</div>'
        f'<div class="inzir-loading-percent">{progress}'
        f'<span class="inzir-loading-percent-unit">%</span></div>'
        f'<div class="inzir-loading-bar">'
        f'<div class="inzir-loading-bar-fill" style="width:{progress}%"></div>'
        f"</div>"
        f'<div class="inzir-loading-hint">{hint}</div>'
        f'<div class="inzir-loading-foot">'
        f'<span class="inzir-loading-foot-dot"></span>'
        f'{tr("Task Loading Foot")}'
        f"</div>"
        f"</div>"
        f"</div>"
    )
    st.markdown(panel_html, unsafe_allow_html=True)

    # 全屏遮罩会阻断页面交互，必须留一条退出路径：收起遮罩后回到卡片内联
    # 进度，用户可以在等待期间继续浏览其它页面，任务仍在后台推进。
    if st.button(
        tr("Task Loading Minimize"),
        key=f"generation_overlay_minimize_{task_id}",
        icon=":material/picture_in_picture_alt:",
    ):
        st.session_state[GENERATION_OVERLAY_MINIMIZED_KEY] = task_id
        st.rerun(scope="app")


def _render_video_version_statuses(task):
    """用小白可理解的状态展示批量成片中的每个版本。"""
    versions = task.get("video_versions") or []
    if len(versions) <= 1:
        return
    status_labels = {
        "queued": tr("Version Status Queued"),
        "processing": tr("Version Status Processing"),
        "complete": tr("Version Status Complete"),
        "failed": tr("Version Status Failed"),
    }
    columns = st.columns(min(len(versions), 5))
    for offset, version in enumerate(versions):
        state = str(version.get("state") or "queued")
        label = tr("Video Version Label").format(index=version.get("index", offset + 1))
        with columns[offset % len(columns)]:
            st.caption(f"{label} · {status_labels.get(state, state)}")
            if state == "processing":
                st.progress(
                    max(0, min(100, int(version.get("progress", 0) or 0))),
                    text=None,
                )
            if state == "failed" and version.get("error"):
                st.caption(str(version["error"]))


def _finish_task_and_restart(task_id: str) -> None:
    """任务收尾验收：清掉当前任务展示，四步向导归位，重新开一条。

    用户视角：看完成片（好或不好）总得能"翻篇"——完成任务占着做视频主
    界面不放，就永远开始不了下一条。只清本次任务相关的状态；店铺档案、
    素材选择、包装与声音这些店级选择保留，下一条直接复用。
    """
    _remove_active_generation_task(task_id)
    if str(st.session_state.get("current_generation_task_id") or "") == task_id:
        st.session_state.pop("current_generation_task_id", None)
    if str(st.session_state.get("handled_generation_task_id") or "") == task_id:
        st.session_state.pop("handled_generation_task_id", None)
    st.session_state.pop(GENERATION_OVERLAY_MINIMIZED_KEY, None)
    st.session_state["quick_wizard_step"] = 1
    st.session_state["quick_create_subject"] = ""
    st.session_state.pop(QUICK_PREFILL_SCRIPT_KEY, None)
    st.session_state.pop(QUICK_PREFILL_SCRIPT_EDITOR_KEY, None)
    st.session_state.pop("quick_script_origin", None)


def _render_completed_task_actions(task_id, task):
    """任务完成后的快速闭环：看文案（可编辑）→ 改文案重做 / 转精细模式 / 发布。

    自动生成的文案必须显眼展示且可修改，这是"一键无确认"模式的质量兜底：
    用户不满意时，改一版的重试成本只是一次点击。
    """
    script = str((task or {}).get("script") or "").strip()
    if not script:
        return
    subject = str((task or {}).get("video_subject") or "").strip()

    # 面向用户展示纯口播文案：停顿标记（[pause: 0.5s]）是给 TTS 的技术记号，
    # 留在编辑框里会显得"程序员化"，重做时 TTS 分句也不依赖这些标记。
    script = utils.remove_pause_tags(script).strip() or script

    with st.expander(tr("Quick Result Script Title"), expanded=True):
        edited_script = st.text_area(
            tr("Quick Result Script Title"),
            value=script,
            height=150,
            key=f"quick_result_script_{task_id}",
            label_visibility="collapsed",
        )
        action_cols = st.columns([1.2, 1, 1])
        with action_cols[0]:
            if st.button(
                tr("Quick Result Redo"),
                key=f"quick_result_redo_{task_id}",
                type="primary",
                use_container_width=True,
                icon=":material/replay:",
            ):
                # R3 决策源贯通：重做决策随本任务的主题与修改后文案走，
                # 与快速通道共用同一决策入口，不再读一键输入框的旧主题。
                redo_subject = subject or edited_script.strip().splitlines()[0][:60]
                decision = _quick_mode_decision(
                    subject_override=redo_subject,
                    script_override=edited_script.strip(),
                )
                new_task_id, blockers = _submit_quick_generation(
                    redo_subject, decision, script=edited_script.strip()
                )
                if blockers:
                    for blocker in blockers:
                        st.error(blocker)
                else:
                    st.session_state["last_generation_mode"] = "quick"
                    st.toast(tr("Quick Create Submitted"), icon=":material/auto_awesome:")
                    _toast_quick_submission_feedback()
                    st.rerun(scope="app")
        with action_cols[1]:
            if st.button(
                tr("Quick Result Refine"),
                key=f"quick_result_refine_{task_id}",
                use_container_width=True,
                icon=":material/tune:",
            ):
                # 复用历史任务恢复机制，把本任务的完整参数带回精细模式。
                st.session_state["task_restore_candidate_id"] = task_id
                st.rerun(scope="app")
        with action_cols[2]:
            if st.button(
                tr("Quick Result Publish"),
                key=f"quick_result_publish_{task_id}",
                use_container_width=True,
                icon=":material/send:",
            ):
                st.session_state["current_page"] = "works"
                st.rerun(scope="app")

        # P3 合规角标：本任务提交时（WebUI 层）或文案生成后（任务管线）
        # 做过自动微调的，逐条列出改了什么。
        compliance_changes = (
            st.session_state.get(f"compliance_changes_{task_id}")
            or (task or {}).get("compliance_changes")
            or []
        )
        if compliance_changes:
            change_text = "、".join(
                f"「{c.get('word', '')}」→「{c.get('suggestion', '')}」"
                for c in compliance_changes
                if c.get("word")
            )
            if change_text:
                st.caption(
                    tr("Compliance Change Caption").format(changes=change_text)
                )

    _render_quick_feedback_bar(task_id, task, script)

    st.write("")
    # 任务收尾：好或不好都能"翻篇"，清掉当前任务回到向导开头开下一条
    # （完成任务占着主界面，用户就永远开始不了新视频）。
    st.button(
        tr("Regenerate From Work"),
        key=f"quick_result_done_{task_id}",
        on_click=_finish_task_and_restart,
        args=(task_id,),
        use_container_width=True,
    )


def _load_task_params_data(task_id: str) -> dict:
    """读取任务落盘的完整生成参数（script.json），供反馈调整取基准值。"""
    script_data = _safe_load_task_script(
        os.path.join(utils.task_dir(), task_id)
    )
    params = script_data.get("params") if isinstance(script_data, dict) else {}
    return params if isinstance(params, dict) else {}


def _build_quick_feedback_overrides(task_id: str, decision: dict, feedback: str) -> dict:
    """把一条轻反馈翻译成 params 字段覆盖；无法翻译时返回空。"""
    params_data = _load_task_params_data(task_id)
    # 免费库存源轮换顺序（画面不搭时换一家素材库）。
    rotation = ("pexels", "pixabay", "coverr")
    if feedback == "pace_fast":
        base = int(params_data.get("video_clip_duration", 5) or 5)
        return {"video_clip_duration": max(2, base - 1)}
    if feedback == "pace_slow":
        base = int(params_data.get("video_clip_duration", 5) or 5)
        return {"video_clip_duration": min(8, base + 1)}
    if feedback == "footage":
        source = str(params_data.get("video_source") or "pexels").strip().lower()
        if source not in rotation:
            return {}
        next_source = rotation[(rotation.index(source) + 1) % len(rotation)]
        return {"video_source": next_source}
    if feedback == "voice":
        current = str(decision.get("voice_name") or "")
        candidates = [
            tmpl.voice_name for tmpl in output_templates.VOICE_TEMPLATES.values()
        ]
        if current in candidates:
            index = candidates.index(current)
            return {"voice_name": candidates[(index + 1) % len(candidates)]}
        return {"voice_name": candidates[0]} if candidates else {}
    return {}


def _render_quick_feedback_bar(task_id, task, script):
    """轻反馈条（P3）：点一下标签就带着单项调整重做，不重填表单。

    反馈是「预设的纠偏动作」而不是自由文本：每个标签映射到一个 params
    覆盖（节奏快慢调单镜时长、画面不搭换素材库、声音不好听换音色），
    用户不用理解任何设置项。反馈选择写进日志供将来数据积累。
    """
    # 常量收在函数体内：WebUI 单测按名称抽函数执行，模块级常量跟不上。
    specs = [
        ("pace_fast", "Feedback Pace Fast", ":material/speed:"),
        ("pace_slow", "Feedback Pace Slow", ":material/slow_motion_video:"),
        ("footage", "Feedback Footage Mismatch", ":material/movie_filter:"),
        ("voice", "Feedback Voice Not Good", ":material/graphic_eq:"),
    ]
    params_data = _load_task_params_data(task_id)
    source = str(params_data.get("video_source") or "").strip().lower()
    specs = [
        (key, label, icon)
        for key, label, icon in specs
        # 本地素材任务没有"换一家素材库"的救济，不显示画面反馈。
        if not (key == "footage" and source == "local")
    ]
    if not specs:
        return

    st.caption(tr("Feedback Bar Caption"))
    feedback_cols = st.columns(len(specs))
    for col, (feedback_key, label, icon) in zip(feedback_cols, specs):
        if col.button(
            tr(label),
            key=f"quick_feedback_{feedback_key}_{task_id}",
            use_container_width=True,
            icon=icon,
        ):
            subject = str((task or {}).get("video_subject") or "").strip()
            if not subject and script:
                subject = script.strip().splitlines()[0][:60]
            decision = _quick_mode_decision(
                subject_override=subject, script_override=script
            )
            overrides = _build_quick_feedback_overrides(task_id, decision, feedback_key)
            if not overrides:
                st.toast(tr("Feedback Not Applicable"))
                return
            logger.info(
                "quick feedback redo: "
                f"task_id={task_id}, feedback={feedback_key}, overrides={overrides}"
            )
            st.session_state["last_quick_feedback"] = feedback_key
            _, blockers = _submit_quick_generation(
                subject, decision, script=script, overrides=overrides
            )
            if blockers:
                for blocker in blockers:
                    st.error(blocker)
                return
            st.session_state["last_generation_mode"] = "quick"
            st.toast(
                tr("Feedback Redo Toast").format(feedback=tr(label)),
                icon=":material/replay:",
            )
            _toast_quick_submission_feedback()
            st.rerun(scope="app")


def _render_generation_task_snapshot(task_id, task):
    """根据状态存储中的快照渲染进度、失败原因或最终成片。

    生成期间不再向客户暴露任何程序日志：整屏交给全屏 Loading，日志只在
    任务结束（失败排查 / 普通收尾）后以折叠形式保留。
    """
    if not task:
        # 提交后快照尚未落盘的短暂窗口：不显示技术日志，避免用户看到程序输出。
        st.info(tr("Generating Video"))
        return

    state = _normalize_task_state(task.get("state"))
    progress = max(0, min(100, int(task.get("progress", 0) or 0)))
    if state == const.TASK_STATE_PROCESSING:
        if st.session_state.get(GENERATION_OVERLAY_MINIMIZED_KEY) == task_id:
            # 用户主动收起全屏 Loading：回到卡片内联进度，依旧不展示技术日志。
            st.info(tr("Generating Video"))
            _render_task_stage_progress(task)
            st.progress(
                progress,
                text=f"{tr('Task Progress')}: {progress}%",
            )
            _render_video_version_statuses(task)
        else:
            _render_fullscreen_loading(task, task_id)
        return

    if state == const.TASK_STATE_FAILED:
        message = tr("Video Generation Failed")
        st.error(message)
        _render_task_failure_block(
            task_id,
            os.path.join(utils.task_dir(), task_id),
            task.get("failed_stage"),
            task.get("error"),
            key_prefix="snapshot",
        )
        _render_video_version_statuses(task)
        st.write("")
        st.button(
            tr("Regenerate From Work"),
            key=f"quick_result_done_{task_id}",
            on_click=_finish_task_and_restart,
            args=(task_id,),
            use_container_width=True,
        )
        return

    video_files = task.get("videos") or []
    if state != const.TASK_STATE_COMPLETE or not video_files:
        st.error(tr("Video Generation Failed"))
        return

    st.success(tr("Video Generation Completed"))
    _render_video_version_statuses(task)
    for warning in task.get("warnings") or []:
        if isinstance(warning, Mapping) and warning.get("code") == "batch_materials_reused":
            st.warning(
                tr("Batch Material Reuse Warning").format(
                    index=warning.get("video_index", ""), count=warning.get("count", 0)
                )
            )
        elif isinstance(warning, Mapping) and warning.get("code") == "sonilo_bgm_failed":
            st.warning(
                tr("Sonilo BGM Fallback Warning").format(
                    index=warning.get("video_index", "")
                )
            )
        elif (
            isinstance(warning, Mapping)
            and warning.get("code") == "elevenlabs_bgm_failed"
        ):
            st.warning(
                tr("ElevenLabs BGM Fallback Warning").format(
                    index=warning.get("video_index", "")
                )
            )
        elif isinstance(warning, Mapping) and warning.get("code") == "batch_video_failed":
            st.warning(
                tr("Batch Video Failed Warning").format(
                    index=warning.get("video_index", ""),
                    error=warning.get("error", ""),
                )
            )
        else:
            st.warning(str(warning))

    try:
        player_cols = st.columns(len(video_files) * 2 + 1)
        completed_versions = {
            version.get("video"): int(version.get("index", 0) or 0)
            for version in task.get("video_versions") or []
            if version.get("state") == "complete" and version.get("video")
        }
        total_versions = max(len(task.get("video_versions") or []), len(video_files))
        for i, url in enumerate(video_files):
            version_index = completed_versions.get(url, i + 1)
            with player_cols[i * 2 + 1]:
                st.video(url)
                if not os.path.isfile(url):
                    logger.warning(
                        f"generated video is unavailable for download: "
                        f"task_id={task_id}, video_file={url}"
                    )
                    continue

                download_label = tr("Download Video")
                if total_versions > 1:
                    download_label = f"{download_label} {version_index}"
                download_name = _build_video_download_name(
                    task.get("video_subject"),
                    version_index,
                    total_versions,
                )
                # 桌面端先弹系统保存对话框：打包 App 里直接摆下载按钮会被
                # Electron 打开成全屏播放页且退不出去。
                _render_video_save_action(
                    url,
                    download_name,
                    key_prefix=f"download_generated_video_{task_id}_{i}",
                    label=download_label,
                )
    except Exception as exc:
        logger.exception(
            f"failed to render generated video preview: task_id={task_id}, "
            f"video_files={video_files}, error={exc}"
        )

    _render_completed_task_actions(task_id, task)
    if st.session_state.get("handled_generation_task_id") != task_id:
        # Fragment 可能重复渲染同一个完成任务。无论是否开启自动打开目录，
        # 每个任务都只处理一次完成事件，避免重复弹出资源管理器或重复写入日志。
        st.session_state["handled_generation_task_id"] = task_id
        if config.ui.get("open_task_folder_on_completion", True):
            open_task_folder(task_id)
        logger.info(f"{tr('Video Generation Completed')}: task_id={task_id}")


@st.fragment(run_every=webui_task.TASK_LOG_REFRESH_INTERVAL_SECONDS)
def _render_running_generation_task(task_id):
    """只在任务运行期间轮询；结束后切回静态结果，停止不必要的定时刷新。"""
    try:
        task = sm.state.get_task(task_id)
    except Exception as exc:
        logger.exception(
            f"failed to query WebUI generation task: task_id={task_id}, error={exc}"
        )
        st.error(tr("Video Generation Failed"))
        return

    state = _normalize_task_state((task or {}).get("state"))
    if state in {const.TASK_STATE_COMPLETE, const.TASK_STATE_FAILED}:
        _remove_active_generation_task(task_id)
        # 完整页面脚本现在没有耗时生成逻辑，可以安全 rerun 并把结果改为静态
        # 渲染。这样任务结束后不会让浏览器永久保留一个两秒轮询的 Fragment。
        st.rerun(scope="app")

    _render_generation_task_snapshot(task_id, task)


def _render_current_generation_task():
    """在生成按钮下方恢复当前页面最近提交任务的可查询 UI。"""
    task_id = st.session_state.get("current_generation_task_id", "")
    if not task_id:
        return

    try:
        task = sm.state.get_task(task_id)
    except Exception as exc:
        logger.exception(
            f"failed to query current WebUI task: task_id={task_id}, error={exc}"
        )
        st.error(tr("Video Generation Failed"))
        return

    state = _normalize_task_state((task or {}).get("state"))
    if state in {const.TASK_STATE_COMPLETE, const.TASK_STATE_FAILED}:
        _remove_active_generation_task(task_id)
        _render_generation_task_snapshot(task_id, task)
        return

    _render_running_generation_task(task_id)


def get_llm_provider_tips(provider_id, **kwargs):
    # LLM provider 说明文案统一使用 `llm_provider_tips.<provider_id>` 规则。
    # 这样新增 provider 时只需要在 locale 中补文案；没有文案时不展示提示块，
    # 避免 Main.py 里继续堆叠大量中英文硬编码说明。
    provider = get_llm_provider(provider_id)
    if provider is None:
        return ""

    # Provider 配置说明目前统一维护中文和英文两套规范模板；其它界面语言
    # 统一使用英文，避免在 locale 中复制英文后长期不同步。后续某个语种完成
    # 全量翻译后，再将它加入这里的独立维护范围。
    ui_language = st.session_state.get("ui_language", "en")
    tips_language = ui_language if ui_language in {"zh", "en"} else "en"
    tips = (
        locales.get(tips_language, {}).get("Translation", {}).get(provider.tips_key, "")
    )
    if not tips:
        return tips

    service_endpoint = provider.preferred_service_endpoint(
        prefer_international=tips_language == "en"
    )
    api_key_url = (
        service_endpoint.api_key_url
        if service_endpoint
        else provider.effective_api_key_url()
    )
    format_context = {
        "api_key_url": api_key_url,
        "default_model": provider.default_model,
        "default_base_url": (
            service_endpoint.base_url
            if service_endpoint
            else provider.effective_default_base_url
        ),
        "model_docs_url": (
            service_endpoint.model_docs_url
            if service_endpoint and service_endpoint.model_docs_url
            else provider.effective_model_docs_url(
                prefer_international=tips_language == "en"
            )
        ),
        **{
            f"default_{field.config_suffix}": field.default_value
            for field in provider.extra_fields
        },
        **kwargs,
    }
    try:
        return tips.format(**format_context)
    except Exception as e:
        logger.warning(f"format llm provider tips failed: {provider_id}, {e}")
        return tips


def format_llm_connection_error(provider_id, base_url, error):
    """为可明确定位的鉴权错误补充配置检查建议，同时保留原始响应。"""
    error_text = str(error or "").strip()
    normalized_error = error_text.lower()
    authentication_markers = (
        "401",
        "authentication",
        "invalid api key",
        "invalid_api_key",
        "unauthorized",
    )
    provider = get_llm_provider(provider_id)
    if provider is None or not provider.service_endpoints or not any(
        marker in normalized_error for marker in authentication_markers
    ):
        return error_text

    message = tr_optional(
        provider.authentication_error_key,
        fallback_language="en",
    )
    if not message:
        return error_text
    return message.format(base_url=base_url or "-", error=error_text)


def get_llm_provider_label(provider):
    return tr_optional(provider.label_key) or provider.default_label


def get_tts_provider_tips(provider_id):
    # TTS 配置说明与 LLM Provider 采用相同维护策略：只维护中英文，
    # 其它界面语言统一回退英文，避免复制后长期不同步。
    ui_language = st.session_state.get("ui_language", "en")
    tips_language = ui_language if ui_language in {"zh", "en"} else "en"
    return (
        locales.get(tips_language, {})
        .get("Translation", {})
        .get(f"tts_provider_tips.{provider_id}", "")
    )


def localized_widget_key(name, *parts):
    # 部分 Streamlit selectbox 使用稳定 key 记住选择状态，但展示文本来自 locale。
    # 语言切换时把语言也放进 key，可以强制重建控件，避免选中项仍显示旧语言。
    language = st.session_state.get("ui_language", config.ui.get("language", ""))
    suffix_parts = [name, language, *[str(part) for part in parts if part]]
    return "_".join(suffix_parts)


def stable_selectbox(label, options, default_value, key, format_func=None, **kwargs):
    # Streamlit 1.59 对 selectbox 的状态复用更敏感：如果控件没有固定 key，
    # 或者真实选项只是一组临时下标，页面 rerun 后容易被重新计算的 index 覆盖，
    # 表现为用户第一次选择不生效、需要再选一次。这个 helper 统一用稳定业务值
    # 作为真实选项，并在 session_state 里保存该值；展示文案只通过 format_func
    # 转换，避免翻译文案、选项顺序或上游配置变化影响选择状态。
    options = list(options)
    if not options:
        raise ValueError(f"selectbox options cannot be empty: {key}")

    if default_value not in options:
        default_value = options[0]

    widget_key = localized_widget_key(key)
    selected_value = st.session_state.get(widget_key)
    accepts_custom_value = bool(kwargs.get("accept_new_options"))
    has_valid_custom_value = (
        accepts_custom_value
        and isinstance(selected_value, str)
        and bool(selected_value.strip())
    )
    if selected_value not in options and not has_valid_custom_value:
        # 如果上游选项发生变化（例如切换 TTS provider 后声音列表变了），
        # 旧值已经不合法。控件创建前直接初始化 session_state，之后只让 key
        # 管理状态，不再同时传入 index。这样可以避免 Streamlit 在 rerun 时
        # 用重新计算的 index 覆盖用户刚选择的值，导致第一次选择不生效。
        st.session_state[widget_key] = default_value

    if format_func is None:
        format_func = str

    return st.selectbox(
        label,
        options=options,
        format_func=format_func,
        key=widget_key,
        **kwargs,
    )


# Streamlit 原生 selectbox 暂不支持 HTML optgroup。这里使用 1.59 自带的
# Components v2 封装原生 <select>/<optgroup>，无需引入前端依赖，同时保留浏览器
# 原生的键盘导航、无障碍语义和移动端选择体验。组件只传递固定业务值和翻译文本，
# 不接收任意 HTML，从边界上避免配置内容进入 innerHTML。
_GROUPED_SELECT_COMPONENT = st.components.v2.component(
    "mpt_grouped_select",
    html="""
        <div class="mpt-grouped-select">
            <div class="mpt-grouped-select__label-row">
                <label class="mpt-grouped-select__label"></label>
                <button class="mpt-grouped-select__settings" type="button"></button>
            </div>
            <div class="mpt-grouped-select__control">
                <select></select>
            </div>
        </div>
    """,
    css="""
        .mpt-grouped-select {
            width: 100%;
            color: var(--st-text-color);
            font-family: var(--st-font);
        }

        .mpt-grouped-select__label-row {
            display: flex;
            flex-wrap: wrap;
            align-items: baseline;
            gap: 0.45rem;
            margin-bottom: 0.35rem;
        }

        .mpt-grouped-select__label {
            font-size: 0.875rem;
            line-height: 1.25rem;
        }

        .mpt-grouped-select__settings {
            padding: 0;
            border: 0;
            background: transparent;
            color: var(--st-link-color);
            font: inherit;
            font-size: 0.8rem;
            line-height: 1.25rem;
            cursor: pointer;
        }

        .mpt-grouped-select__settings:hover {
            text-decoration: underline;
            text-underline-offset: 0.15rem;
        }

        .mpt-grouped-select__settings:focus-visible {
            border-radius: 0.2rem;
            outline: 2px solid var(--st-primary-color);
            outline-offset: 2px;
        }

        .mpt-grouped-select__control {
            position: relative;
        }

        .mpt-grouped-select__control::after {
            position: absolute;
            top: 50%;
            right: 1rem;
            width: 0.55rem;
            height: 0.55rem;
            border-right: 2px solid currentColor;
            border-bottom: 2px solid currentColor;
            content: "";
            pointer-events: none;
            transform: translateY(-70%) rotate(45deg);
        }

        .mpt-grouped-select select {
            width: 100%;
            min-height: 2.5rem;
            padding: 0.45rem 2.75rem 0.45rem 0.75rem;
            border: 1px solid color-mix(in srgb, currentColor 20%, transparent);
            border-radius: 0.5rem;
            outline: none;
            appearance: none;
            background: var(--st-secondary-background-color);
            color: inherit;
            font: inherit;
            cursor: pointer;
        }

        .mpt-grouped-select select:hover {
            border-color: color-mix(in srgb, currentColor 36%, transparent);
        }

        .mpt-grouped-select select:focus-visible {
            border-color: var(--st-primary-color);
            box-shadow: 0 0 0 1px var(--st-primary-color);
        }
    """,
    js="""
        export default function(component) {
            const { data, parentElement, setTriggerValue } = component;
            const label = parentElement.querySelector("label");
            const settings = parentElement.querySelector(".mpt-grouped-select__settings");
            const select = parentElement.querySelector("select");

            label.textContent = data.label;
            settings.textContent = data.settingsLabel;
            settings.hidden = !data.settingsLabel;
            select.id = data.controlId;
            label.htmlFor = data.controlId;
            select.setAttribute("aria-label", data.label);
            select.replaceChildren();

            for (const groupData of data.groups) {
                const group = document.createElement("optgroup");
                group.label = groupData.label;
                for (const optionData of groupData.options) {
                    const option = document.createElement("option");
                    option.value = optionData.value;
                    option.textContent = optionData.label;
                    group.appendChild(option);
                }
                select.appendChild(group);
            }

            select.value = data.value;
            const handleChange = () => {
                setTriggerValue("selected", select.value);
            };
            const handleSettings = () => {
                setTriggerValue("settings", true);
            };
            select.addEventListener("change", handleChange);
            settings.addEventListener("click", handleSettings);

            return () => {
                select.removeEventListener("change", handleChange);
                settings.removeEventListener("click", handleSettings);
            };
        }
    """,
)


def grouped_selectbox(
    label,
    groups,
    default_value,
    key,
    format_func=None,
    settings_label="",
    on_settings=None,
):
    """渲染带不可选分组标题的单个下拉框，并返回稳定业务值。"""
    if format_func is None:
        format_func = str

    normalized_groups = []
    valid_values = []
    for group_label, options in groups:
        normalized_options = []
        for option in options:
            valid_values.append(option)
            normalized_options.append(
                {"value": option, "label": str(format_func(option))}
            )
        if normalized_options:
            normalized_groups.append(
                {"label": str(group_label), "options": normalized_options}
            )

    if not valid_values:
        raise ValueError(f"grouped selectbox options cannot be empty: {key}")
    if len(set(valid_values)) != len(valid_values):
        raise ValueError(f"grouped selectbox options must be unique: {key}")
    if default_value not in valid_values:
        default_value = valid_values[0]

    # 业务选择保存在与旧 selectbox 相同的 session key 中，设置预设恢复和
    # 语言切换逻辑无需分叉；组件自身使用独立 key，避免与业务状态冲突。
    widget_key = localized_widget_key(key)
    if widget_key not in st.session_state:
        st.session_state[widget_key] = default_value
    selected_value = st.session_state[widget_key]
    if selected_value not in valid_values:
        selected_value = default_value
        st.session_state[widget_key] = selected_value

    result = _GROUPED_SELECT_COMPONENT(
        key=f"{widget_key}_component",
        data={
            "label": label,
            "settingsLabel": settings_label,
            # 显式关联可见 label 与原生 select。组件 key 由固定业务名称和
            # 语言代码组成，在页面内唯一，既方便鼠标点击标签聚焦控件，
            # 也不会引入随机 ID 导致每次 rerun 都重建前端状态。
            "controlId": f"{widget_key}_control",
            "value": selected_value,
            "groups": normalized_groups,
        },
        on_selected_change=lambda: None,
        on_settings_change=on_settings or (lambda: None),
    )
    changed_value = getattr(result, "selected", None)
    if changed_value in valid_values and changed_value != selected_value:
        st.session_state[widget_key] = changed_value
        # Components v2 在当前脚本轮次返回事件时，本轮传给前端的 data 仍是
        # 事件发生前的旧值。立即自动 rerun，让组件和依赖 video_source 的控件
        # 同时收到新值；否则下拉框会被旧 data 短暂覆盖，用户只能再选一次。
        st.rerun()

    return selected_value


def sync_script_order_concat_mode():
    """在文案顺序匹配开启时固定使用顺序拼接，并在关闭后恢复原选择。"""
    widget_key = localized_widget_key("video_concat_mode_select")
    previous_key = "video_concat_mode_before_script_order_match"
    match_script_order = bool(st.session_state.get("match_materials_to_script", False))

    if match_script_order:
        current_mode = st.session_state.get(widget_key, VideoConcatMode.random.value)
        if current_mode != VideoConcatMode.sequential.value:
            st.session_state[previous_key] = current_mode
        st.session_state[widget_key] = VideoConcatMode.sequential.value
        return

    previous_mode = st.session_state.pop(previous_key, None)
    if previous_mode in {
        VideoConcatMode.sequential.value,
        VideoConcatMode.random.value,
    }:
        st.session_state[widget_key] = previous_mode


def reset_script_system_prompt():
    """将高级脚本设置中的系统提示词恢复为当前版本的默认内容。"""
    st.session_state["custom_system_prompt"] = llm.DEFAULT_SCRIPT_SYSTEM_PROMPT


def reset_subtitle_settings():
    """恢复 WebUI 字幕控件和持久化配置中的默认值。"""
    defaults = DEFAULT_SUBTITLE_SETTINGS
    st.session_state["subtitle_enabled_checkbox"] = defaults["subtitle_enabled"]
    _set_stable_widget_value("font_name_select", defaults["font_name"])
    _set_stable_widget_value("subtitle_position_select", defaults["subtitle_position"])
    _set_stable_widget_value(
        "subtitle_display_mode_select", defaults["subtitle_display_mode"]
    )
    _set_stable_widget_value(
        "subtitle_animation_select", defaults["subtitle_animation"]
    )
    st.session_state["custom_position_input"] = str(defaults["custom_position"])
    st.session_state["font_color_picker"] = defaults["text_fore_color"]
    st.session_state["font_size_slider"] = defaults["font_size"]
    st.session_state["stroke_color_picker"] = defaults["stroke_color"]
    st.session_state["stroke_width_slider"] = defaults["stroke_width"]
    st.session_state["subtitle_background_enabled_checkbox"] = defaults[
        "subtitle_background_enabled"
    ]
    st.session_state["subtitle_background_color_picker"] = defaults[
        "subtitle_background_color"
    ]
    st.session_state["rounded_subtitle_background_checkbox"] = defaults[
        "rounded_subtitle_background"
    ]

    # 同步会持久化的 UI 选项，确保恢复后刷新页面仍保持默认设置。
    for key in (
        "subtitle_enabled",
        "font_name",
        "subtitle_position",
        "subtitle_display_mode",
        "subtitle_animation",
        "custom_position",
        "text_fore_color",
        "font_size",
        "stroke_color",
        "stroke_width",
        "subtitle_background_enabled",
        "subtitle_background_color",
        "rounded_subtitle_background",
    ):
        if key in defaults:
            _set_runtime_config("ui", key, defaults[key])

    # 恢复默认值等价于「简洁」预设（与 classic 模板一致）：同步模板状态。
    # 预设卡片每轮直接读配置，无需额外的控件重建。
    _set_runtime_config("ui", "subtitle_template", "classic")
    st.session_state[localized_widget_key("subtitle_template")] = "classic"


@st.dialog(tr("Final Prompt Preview"), width="large")
def render_script_prompt_preview(prompt):
    """展示将要发送给大模型的完整脚本生成提示词。"""
    st.code(prompt, language="markdown", wrap_lines=True)


def stable_segmented_control(
    label, options, default_value, key, format_func=None, **kwargs
):
    """使用稳定业务值创建单选分段控件，避免语言切换后状态被展示文案覆盖。"""
    options = list(options)
    if not options:
        raise ValueError(f"segmented control options cannot be empty: {key}")

    if default_value not in options:
        default_value = options[0]

    widget_key = localized_widget_key(key)
    if st.session_state.get(widget_key) not in options:
        st.session_state[widget_key] = default_value

    return st.segmented_control(
        label,
        options=options,
        selection_mode="single",
        required=True,
        format_func=format_func or str,
        key=widget_key,
        **kwargs,
    )


@st.cache_data(ttl=300, show_spinner=False)
def get_groq_model_ids(api_key: str, base_url: str) -> list[str]:
    if not api_key:
        return []

    normalized_base_url = (
        (base_url or "https://api.groq.com/openai/v1").strip().rstrip("/")
    )
    models_url = f"{normalized_base_url}/models"

    try:
        response = requests.get(
            models_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=10,
        )
        response.raise_for_status()
        payload = response.json()
        data = payload.get("data", [])

        model_ids = []
        for item in data:
            if isinstance(item, dict):
                model_id = item.get("id")
                if isinstance(model_id, str) and model_id.strip():
                    model_ids.append(model_id.strip())

        return sorted(set(model_ids))
    except Exception as e:
        logger.warning(f"failed to fetch groq models: {e}")
        return []


def _get_material_api_keys(config_key):
    """将配置中的素材 API Key 统一转换为 WebUI 可编辑字符串。"""
    api_keys = config.app.get(config_key, [])
    if isinstance(api_keys, str):
        api_keys = [api_keys]
    return ", ".join(api_keys)


def _save_material_api_keys(config_key, value):
    """保存逗号分隔的素材 API Key，并允许用户显式清空旧配置。"""
    normalized_value = value.replace(" ", "")
    _set_runtime_config(
        "app",
        config_key,
        normalized_value.split(",") if normalized_value else [],
    )


def _format_file_size(size_bytes):
    """将字节数格式化为适合设置页展示的紧凑容量文本。"""
    size = float(max(0, size_bytes))
    units = ("B", "KB", "MB", "GB", "TB")
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.0f} {unit}" if unit in ("B", "KB") else f"{size:.2f} {unit}"
        size /= 1024
    return f"{size_bytes} B"


@st.cache_data(ttl=30, show_spinner=False)
def _get_video_cache_stats(max_age_days=None):
    """
    短周期缓存目录统计，避免设置弹窗内普通控件交互反复扫描大量文件。

    缓存键包含清理天数，因此切换范围只会为每个范围扫描一次；主动刷新或清理
    完成后会显式清空，最多 30 秒的缓存不会影响实际删除时的二次扫描。
    """
    return cache_manager.get_video_cache_stats(max_age_days=max_age_days)


def _render_cache_management_settings(panel):
    """渲染默认在线视频素材缓存的统计、预览和安全清理操作。"""
    with panel:
        cleanup_message = st.session_state.pop("video_cache_cleanup_message", None)
        if cleanup_message:
            message_type, message = cleanup_message
            if message_type == "success":
                st.success(message)
            else:
                st.warning(message)

        st.caption(tr("Video Cache Directory"))
        st.code(cache_manager.video_cache_dir(), language="text")

        total_stats = _get_video_cache_stats()
        metric_count, metric_size, metric_oldest = st.columns(3)
        metric_count.metric(tr("Cache File Count"), total_stats.file_count)
        metric_size.metric(
            tr("Cache Total Size"), _format_file_size(total_stats.total_size)
        )
        oldest_text = (
            datetime.fromtimestamp(total_stats.oldest_mtime).strftime("%Y-%m-%d")
            if total_stats.oldest_mtime is not None
            else "-"
        )
        metric_oldest.metric(tr("Oldest Cache Date"), oldest_text)

        st.caption(tr("Video Cache Management Help"))
        cleanup_options = (30, 7, 90, None)
        cleanup_labels = {
            30: tr("Cache Older Than 30 Days"),
            7: tr("Cache Older Than 7 Days"),
            90: tr("Cache Older Than 90 Days"),
            None: tr("All Video Cache"),
        }
        max_age_days = st.selectbox(
            tr("Cache Cleanup Range"),
            options=cleanup_options,
            format_func=lambda value: cleanup_labels[value],
            key="video_cache_cleanup_range",
        )
        cleanup_preview = _get_video_cache_stats(max_age_days=max_age_days)
        st.info(
            tr("Cache Cleanup Preview").format(
                count=cleanup_preview.file_count,
                size=_format_file_size(cleanup_preview.total_size),
            )
        )

        confirm_nonce = st.session_state.get("video_cache_cleanup_confirm_nonce", 0)
        confirmed = st.checkbox(
            tr("Confirm Cache Cleanup"),
            key=f"video_cache_cleanup_confirm_{confirm_nonce}",
        )
        refresh_col, open_col, cleanup_col = st.columns(3)
        if refresh_col.button(
            tr("Refresh Cache Stats"),
            key="refresh_video_cache_stats",
            use_container_width=True,
            icon=":material/refresh:",
        ):
            _get_video_cache_stats.clear()
            st.rerun(scope="fragment")

        if open_col.button(
            tr("Open Cache Directory"),
            key="open_video_cache_directory",
            use_container_width=True,
            icon=":material/folder_open:",
        ):
            _open_local_directory(str(cache_manager.video_cache_dir()))

        cleanup_disabled = not confirmed or cleanup_preview.file_count == 0
        if cleanup_col.button(
            tr("Clean Cache Now"),
            key="clean_video_cache_now",
            type="primary",
            disabled=cleanup_disabled,
            use_container_width=True,
            icon=":material/delete_sweep:",
        ):
            result = cache_manager.clean_video_cache(max_age_days=max_age_days)
            message_key = (
                "Cache Cleanup Completed With Failures"
                if result.failed_count
                else "Cache Cleanup Completed"
            )
            st.session_state["video_cache_cleanup_message"] = (
                "warning" if result.failed_count else "success",
                tr(message_key).format(
                    count=result.deleted_count,
                    size=_format_file_size(result.deleted_size),
                    failed=result.failed_count,
                ),
            )
            # Streamlit 不允许在控件实例化后修改同名 session_state。通过递增
            # nonce 让下一次 fragment rerun 创建未勾选的新控件，避免清理完成后
            # 危险确认状态被继续保留。
            st.session_state["video_cache_cleanup_confirm_nonce"] = confirm_nonce + 1
            _get_video_cache_stats.clear()
            st.rerun(scope="fragment")


# -----------------------------------------------------------------------------
# 设置预设导出导入与密钥备份
# -----------------------------------------------------------------------------


def _is_credential_config_key(key):
    """判断一个配置项名称是否表示凭据。"""
    return str(key).endswith(CREDENTIAL_KEY_SUFFIXES)


def _is_backup_config_key(section_name, key):
    """凭据本身及其配套配置项都属于密钥备份范围。"""
    if _is_credential_config_key(key):
        return True
    if key in CREDENTIAL_COMPANION_KEYS.get(section_name, ()):
        return True
    return key in NON_LLM_COMPANION_KEYS.get(section_name, ())


def _credential_widget_state_keys(section_name, key):
    """
    返回某个凭据配置项对应的全部 Streamlit 控件 key。

    密码输入框都带 key，Streamlit 中 session_state 的值优先于控件的 value
    参数。恢复备份后必须清除这些残留控件状态，否则页面会继续显示旧密钥，
    并在下一次 rerun 把旧值重新写回配置，让恢复看起来没有生效。多个面板
    共用同一个密钥时会各自持有控件状态，因此返回默认 key 和全部别名。
    """
    if section_name == "app":
        default_widget_key = f"{key}_input"
    else:
        default_widget_key = f"{section_name}_{key}_input"
    return (
        default_widget_key,
        *CREDENTIAL_WIDGET_STATE_ALIASES.get((section_name, key), ()),
    )


def _normalize_backup_value(value):
    """归一化备份值，丢弃空字符串和空列表，避免恢复时覆盖成空配置。"""
    if isinstance(value, list):
        items = [
            str(item).strip()
            for item in value
            if isinstance(item, (str, int, float)) and str(item).strip()
        ]
        return items or None
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        text = str(value).strip()
        return text or None
    return None


def _collect_key_backup(config_sections):
    """从运行期配置分区中收集所有已填写的密钥及其配套配置项。"""
    backup = {}
    for section_name, section in config_sections.items():
        if section_name in KEY_BACKUP_EXCLUDED_SECTIONS:
            continue
        entries = {}
        for key, value in section.items():
            if not _is_backup_config_key(section_name, key):
                continue
            normalized_value = _normalize_backup_value(value)
            if normalized_value is not None:
                entries[key] = normalized_value
        if entries:
            backup[section_name] = entries
    return backup


def _count_backup_keys(backup):
    """统计备份中的配置项数量，用于界面提示和禁用空导出。"""
    return sum(len(entries) for entries in backup.values())


def _build_key_backup_payload(config_sections, app_version):
    """构造密钥备份文件内容。"""
    return {
        "schema": KEY_BACKUP_SCHEMA,
        "version": KEY_BACKUP_VERSION,
        "app_version": str(app_version),
        "keys": _collect_key_backup(config_sections),
    }


def _load_transfer_payload(raw_bytes, schema, version):
    """
    解析导出文件，并校验它确实来自本功能的同一版本。

    用户可能上传任意 JSON。这里只接受声明了正确 schema 和版本的文件，让错误
    提示停留在导入入口，而不是把无法识别的内容写进配置或控件状态。
    Windows 编辑器可能保存带 BOM 的 JSON，因此按 utf-8-sig 解码。
    """
    payload = json.loads(raw_bytes.decode("utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError("exported file must contain a JSON object")
    if payload.get("schema") != schema:
        raise ValueError(f"unexpected schema: {payload.get('schema')!r}")
    if payload.get("version") != version:
        raise ValueError(f"unsupported version: {payload.get('version')!r}")
    return payload


def _parse_key_backup(raw_bytes, config_sections):
    """
    解析密钥备份文件，只保留当前版本认识的分区和配置项。

    备份文件可以手工编辑，也可能来自更新的版本。未知分区或非密钥配置项一律
    忽略，避免通过导入功能改写与凭据无关的配置。
    """
    payload = _load_transfer_payload(raw_bytes, KEY_BACKUP_SCHEMA, KEY_BACKUP_VERSION)
    keys = payload.get("keys")
    if not isinstance(keys, dict):
        raise ValueError("key backup file has no keys object")

    restored = {}
    for section_name, entries in keys.items():
        if section_name not in config_sections:
            continue
        if section_name in KEY_BACKUP_EXCLUDED_SECTIONS:
            continue
        if not isinstance(entries, dict):
            continue
        section_entries = {}
        for key, value in entries.items():
            if not _is_backup_config_key(section_name, key):
                continue
            normalized_value = _normalize_backup_value(value)
            if normalized_value is not None:
                section_entries[key] = normalized_value
        if section_entries:
            restored[section_name] = section_entries

    if not restored:
        raise ValueError("key backup file contains no restorable keys")
    return restored


def _build_settings_preset_payload(params, app_version):
    """构造生成参数预设文件内容。"""
    preset_params = {
        key: value
        for key, value in params.items()
        if key not in PRESET_EXCLUDED_PARAM_KEYS
    }
    if params.get("bgm_type") == "preset" and params.get("bgm_file"):
        try:
            builtin_bgm_path = bgm_service.resolve_builtin_bgm_file(
                str(params["bgm_file"])
            )
        except ValueError:
            # 自定义文件属于本机资源，不能进入可移植的设置预设。异常场景下保持
            # 既有排除行为，避免导出文件包含绝对路径或另一台设备不存在的 UUID。
            pass
        else:
            preset_params["bgm_file"] = Path(builtin_bgm_path).name
    return {
        "schema": SETTINGS_PRESET_SCHEMA,
        "version": SETTINGS_PRESET_VERSION,
        "app_version": str(app_version),
        "params": preset_params,
    }


def _parse_settings_preset(raw_bytes):
    """
    解析预设文件并交给 VideoParams 校验。

    预设可以在其它机器上生成，也可能被手工编辑。统一走模型校验可以复用既有
    的取值范围约束，非法预设在导入时就被拒绝，而不是在生成任务时才失败。
    """
    payload = _load_transfer_payload(
        raw_bytes, SETTINGS_PRESET_SCHEMA, SETTINGS_PRESET_VERSION
    )
    preset_params = payload.get("params")
    if not isinstance(preset_params, dict):
        raise ValueError("settings preset file has no params object")

    params_input = {
        key: value
        for key, value in preset_params.items()
        if key not in PRESET_EXCLUDED_PARAM_KEYS
    }
    if preset_params.get("bgm_type") == "preset" and preset_params.get("bgm_file"):
        # 设置预设只能恢复当前版本真实存在的内置歌曲。服务层同时拒绝目录分隔符
        # 和用户上传文件，防止导入文件借试听功能读取任意本机路径。
        builtin_bgm_path = bgm_service.resolve_builtin_bgm_file(
            str(preset_params["bgm_file"])
        )
        params_input["bgm_file"] = Path(builtin_bgm_path).name
    # video_subject 是 VideoParams 的必填字段，但预设允许只保存风格设置。
    params_input.setdefault("video_subject", "")
    return VideoParams.model_validate(params_input).model_dump(mode="json")


def _apply_key_backup(restored_keys):
    """把解析后的密钥写回运行期配置，并清除对应控件的残留状态。"""
    restored_count = 0
    for section_name, entries in restored_keys.items():
        for key, value in entries.items():
            _set_runtime_config(section_name, key, value)
            for widget_key in _credential_widget_state_keys(section_name, key):
                st.session_state.pop(widget_key, None)
            restored_count += 1
    # ElevenLabs 音色列表按密钥缓存，换用另一份备份后必须重新拉取。
    for cache_key in list(st.session_state.keys()):
        if str(cache_key).startswith("elevenlabs_voices_"):
            del st.session_state[cache_key]
    return restored_count


def _apply_pending_settings_preset():
    """在渲染任何控件之前应用已导入的预设。"""
    preset_params = st.session_state.pop("settings_preset_payload", None)
    if not preset_params:
        return False

    _apply_restored_params(preset_params)
    logger.info("applied imported settings preset")
    return True


def _render_settings_transfer(params):
    """渲染生成参数预设的导出与导入入口。"""
    with st.expander(tr("Settings Preset"), expanded=False):
        st.caption(tr("Settings Preset Help"))
        preset_payload = _build_settings_preset_payload(
            params.model_dump(mode="json"), config.project_version
        )
        _render_save_action(
            json.dumps(preset_payload, ensure_ascii=False, indent=2).encode(
                "utf-8"
            ),
            SETTINGS_PRESET_FILE_NAME,
            "export_settings_preset",
            tr("Export Settings"),
            "application/json",
        )
        uploaded_preset = st.file_uploader(
            tr("Import Settings"),
            type=["json"],
            key="settings_preset_uploader",
        )
        if uploaded_preset is None:
            return
        # 上传的文件在之后每次 rerun 都会重新出现。记录已处理的文件标识，
        # 避免用户改完控件后被同一个预设反复覆盖。
        if st.session_state.get("settings_preset_file_id") == uploaded_preset.file_id:
            return

        st.session_state["settings_preset_file_id"] = uploaded_preset.file_id
        try:
            preset_params = _parse_settings_preset(uploaded_preset.getvalue())
        except Exception as e:
            logger.warning(f"failed to import settings preset: {e}")
            st.error(tr("Settings Preset Import Failed"))
            return

        st.session_state["settings_preset_payload"] = preset_params
        st.rerun()


def _render_key_backup_settings(panel):
    """渲染密钥备份的导出与恢复入口。"""
    with panel:
        backup_message = st.session_state.pop("key_backup_message", None)
        if backup_message:
            message_type, message = backup_message
            if message_type == "success":
                st.success(message)
            else:
                st.error(message)

        st.caption(tr("Key Backup Help"))
        st.warning(tr("Key Backup Warning"))

        backup_payload = _build_key_backup_payload(
            _RUNTIME_CONFIG_SECTIONS, config.project_version
        )
        backup_key_count = _count_backup_keys(backup_payload["keys"])
        st.caption(tr("Key Backup Summary").format(count=backup_key_count))
        _render_save_action(
            json.dumps(backup_payload, ensure_ascii=False, indent=2).encode(
                "utf-8"
            ),
            KEY_BACKUP_FILE_NAME,
            "export_key_backup",
            tr("Export Keys"),
            "application/json",
            disabled=backup_key_count == 0,
        )

        uploaded_backup = st.file_uploader(
            tr("Import Keys"),
            type=["json"],
            key="key_backup_uploader",
        )
        if uploaded_backup is None:
            return
        if st.session_state.get("key_backup_file_id") == uploaded_backup.file_id:
            return

        st.session_state["key_backup_file_id"] = uploaded_backup.file_id
        try:
            restored_keys = _parse_key_backup(
                uploaded_backup.getvalue(), _RUNTIME_CONFIG_SECTIONS
            )
        except Exception as e:
            logger.warning(f"failed to import key backup: {e}")
            st.session_state["key_backup_message"] = (
                "error",
                tr("Key Restore Failed"),
            )
        else:
            restored_count = _apply_key_backup(restored_keys)
            _save_runtime_config()
            logger.info(f"restored keys from backup file: count={restored_count}")
            st.session_state["key_backup_message"] = (
                "success",
                tr("Keys Restored").format(count=restored_count),
            )
        # 主页面上的 TTS 密钥输入框也需要读取恢复后的配置，因此整页刷新。
        # 设置弹窗的打开状态保存在 session_state 中，刷新后会重新展开。
        st.rerun(scope="app")


# -----------------------------------------------------------------------------
# 设置与提示词弹窗
# -----------------------------------------------------------------------------


# 活动页签以普通会话键为准（懒渲染门控与 st.tabs 可见页签必须保持一致）。
# st.tabs 的控件状态偶发被控件机制重置回第一个页签（如在弹窗内切换配音引擎后），
# 因此每轮渲染前都用这个键把状态重申回 st.tabs，两边永远指向同一页签。
SETTINGS_ACTIVE_TAB_LABEL_KEY = "_settings_active_tab_label"


def _on_settings_tab_changed() -> None:
    """st.tabs 被用户切换后记录新页签，供懒渲染门控与状态重申使用。"""
    st.session_state[SETTINGS_ACTIVE_TAB_LABEL_KEY] = st.session_state.get(
        localized_widget_key("settings_dialog_tabs")
    )


# 设置属于低频操作，使用中等尺寸 Dialog 避免长期占用主页面纵向空间，
# 同时控制阅读行宽，避免弹窗在宽屏设备上显得过于松散。
# Dialog 继承 fragment 行为，内部控件交互只重绘弹窗；函数末尾单独保存配置，
# 关闭时通过回调触发整页同步，确保生成流程读取最新 Provider 和界面设置。
@st.dialog(
    tr("Settings"),
    width="medium",
    on_dismiss=_dismiss_settings_dialog,
)
def _render_settings_dialog():
    with st.container():
        # 历史 hide_config 只用于隐藏旧基础设置面板。改为固定设置入口后，该值
        # 不再有用户可见意义，统一迁移为 false，避免旧配置影响后续版本。
        _set_runtime_config("app", "hide_config", False)
        # 标签页按「业务 ID → 显示文案」声明，面板再按同一顺序映射回 ID。
        # 位置解包一旦与标签顺序错位，就会出现「标签写着 A、内容是 B」的静默
        # 串页（控件仍能渲染，测试也不会失败），因此这里不做位置解包。
        settings_tab_specs = [
            ("llm", tr("LLM Settings Tab")),
            ("material", tr("Material API Tab")),
            ("interface", tr("Interface Settings Tab")),
            ("voice_engine", tr("Voice Engine Tab")),
            ("key_backup", tr("Key Backup Tab")),
            ("cache", tr("Cache Management Tab")),
            ("diagnostics", tr("Diagnostics Tab")),
        ]
        settings_tab_targets = {tab_id: label for tab_id, label in settings_tab_specs}
        settings_tabs_key = localized_widget_key("settings_dialog_tabs")
        target_tab = st.session_state.pop("settings_dialog_target_tab", None)
        if target_tab in settings_tab_targets:
            # st.tabs 使用显示 label 作为状态值。入口按钮只保存稳定业务 ID，
            # 到这里再写入当前语言的 label，即可精确定位且兼容语言切换。
            st.session_state[SETTINGS_ACTIVE_TAB_LABEL_KEY] = settings_tab_targets[
                target_tab
            ]

        # 性能（2026-10-06）：七个页签全部渲染时，弹窗每次交互都要携带近千个
        # DOM 元素（实测 950 个、90KB HTML），慢设备上每次点击都要秒级重绘。
        # 现在只渲染当前标签页的内容；切换标签由 st.tabs 的 on_change 重绘新页。
        # 活动页签以普通会话键为准，每轮渲染前重申回 st.tabs 的控件状态——
        # 控件机制偶发把它重置回第一个页签（如切换配音引擎后），懒渲染门控与
        # 可见页签一旦分家，用户就会看到一个空的标签页。
        remembered_label = st.session_state.get(SETTINGS_ACTIVE_TAB_LABEL_KEY)
        active_tab_label = (
            remembered_label
            if remembered_label in set(settings_tab_targets.values())
            else st.session_state.get(settings_tabs_key)
        )
        active_tab_id = settings_tab_specs[0][0]
        resolved_label = settings_tab_specs[0][1]
        for tab_id, tab_label in settings_tab_specs:
            if tab_label == active_tab_label:
                active_tab_id = tab_id
                resolved_label = tab_label
                break
        st.session_state[SETTINGS_ACTIVE_TAB_LABEL_KEY] = resolved_label
        st.session_state[settings_tabs_key] = resolved_label
        tab_panels = dict(
            zip(
                (tab_id for tab_id, _ in settings_tab_specs),
                st.tabs(
                    [label for _, label in settings_tab_specs],
                    key=settings_tabs_key,
                    on_change=_on_settings_tab_changed,
                ),
            )
        )
        middle_config_panel = tab_panels["llm"]
        right_config_panel = tab_panels["material"]
        left_config_panel = tab_panels["interface"]
        voice_engine_panel = tab_panels["voice_engine"]
        key_backup_panel = tab_panels["key_backup"]
        cache_config_panel = tab_panels["cache"]
        diagnostics_panel = tab_panels["diagnostics"]

        if active_tab_id == "diagnostics":
            with diagnostics_panel:
                st.write(tr("Diagnostics Intro"))
                task_summaries = _collect_task_summaries(limit=50)
                failed_count = sum(
                    1
                    for task in task_summaries
                    if _task_state_filter_key(task) == "failed"
                )
                diagnostics = diagnostics_service.collect_diagnostics(
                    project_name=str(config.project_name),
                    project_version=str(config.project_version),
                    config_app=config.app,
                    config_system=getattr(config, "system", {}) or {},
                    ffmpeg_ready=utils.check_ffmpeg_ready(),
                    ffmpeg_binary=utils.get_ffmpeg_binary(),
                    task_summaries=task_summaries,
                )
                if diagnostics["ffmpeg"]["ready"]:
                    st.success(tr("Diagnostics FFmpeg Ready"))
                else:
                    st.error(tr("Diagnostics FFmpeg Missing"))
                disk = diagnostics["disk"]
                if disk.get("free_gb") is not None:
                    st.caption(
                        tr("Diagnostics Disk Status").format(
                            free_gb=disk["free_gb"], total_gb=disk["total_gb"]
                        )
                    )
                    if disk["free_gb"] < 10:
                        st.warning(tr("Diagnostics Disk Low Warning"))
                key_status = diagnostics["provider_keys"]
                st.caption(
                    tr("Diagnostics Key Status").format(
                        configured=key_status["configured"], total=key_status["total"]
                    )
                )
                st.caption(
                    tr("Diagnostics Task Stats").format(
                        total=len(task_summaries), failed=failed_count
                    )
                )
                if st.button(
                    tr("Diagnostics Export"),
                    key="diagnostics_export_button",
                    help=tr("Diagnostics Export Help"),
                    use_container_width=True,
                ):
                    log_lines = diagnostics_service.read_log_tail(
                        utils.storage_dir("logs", create=True)
                    )
                    st.session_state["diagnostics_package"] = (
                        diagnostics_service.build_diagnostics_zip(
                            diagnostics, log_lines
                        )
                    )
                    st.session_state["diagnostics_package_name"] = (
                        f"inzir-diagnostics-"
                        f"{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
                    )
                diagnostics_package = st.session_state.get("diagnostics_package")
                if diagnostics_package:
                    _render_save_action(
                        diagnostics_package,
                        st.session_state.get(
                            "diagnostics_package_name", "inzir-diagnostics.zip"
                        ),
                        "diagnostics_package",
                        tr("Diagnostics Download"),
                        "application/zip",
                    )
                st.caption(tr("Diagnostics Privacy Note"))

        # 左侧面板 - 日志设置
        if active_tab_id == "interface":
            with left_config_panel:
                hide_log = st.checkbox(
                    tr("Hide Log"),
                    value=config.ui.get("hide_log", False),
                    key="hide_log_checkbox",
                )
                _set_runtime_config("ui", "hide_log", hide_log)

                st.markdown(f"**{tr('Content Store Section')}**")
                st.caption(tr("Content Store Hint"))
                if st.button(
                    tr("Content Store Check"),
                    key="content_store_check_button",
                    use_container_width=True,
                ):
                    from app.services import content_store

                    result = content_store.check_for_updates(dict(config.app), force=True)
                    if result.get("installed"):
                        _flash(
                            tr("Content Store Result").format(count=result["installed"])
                        )
                    elif result.get("error") == "no_api":
                        _flash(tr("Content Store Offline"))
                    else:
                        _flash(tr("Content Store UpToDate"))
                    st.rerun(scope="app")

        if active_tab_id == "cache":
            _render_cache_management_settings(cache_config_panel)
        # 声音引擎分区承接创作流程迁出的配音凭证配置（R1 拆层）。
        if active_tab_id == "voice_engine":
            _render_voice_engine_settings(voice_engine_panel)
        # 密钥恢复会写回配置并清除密码控件状态，必须在下面渲染这些控件之前执行。
        if active_tab_id == "key_backup":
            _render_key_backup_settings(key_backup_panel)

        # 中间面板 - LLM 设置

        if active_tab_id == "llm":
            with middle_config_panel:
                # 下拉顺序、默认 label 和稳定 provider id 全部来自 Registry；locale
                # 只覆盖展示文案，不再让 Main.py 维护第二份 Provider 列表。
                llm_provider_ids = [
                    provider.provider_id for provider in LLM_PROVIDER_REGISTRY
                ]
                llm_provider_labels = {
                    provider.provider_id: get_llm_provider_label(provider)
                    for provider in LLM_PROVIDER_REGISTRY
                }
                saved_llm_provider = config.app.get(
                    "llm_provider", DEFAULT_LLM_PROVIDER_ID
                ).lower()
                if saved_llm_provider not in llm_provider_ids:
                    saved_llm_provider = DEFAULT_LLM_PROVIDER_ID

                llm_provider = stable_selectbox(
                    tr("LLM Provider"),
                    options=llm_provider_ids,
                    default_value=saved_llm_provider,
                    key="llm_provider_select",
                    format_func=lambda provider_id: llm_provider_labels[provider_id],
                )
                # 配置表单和 Provider 说明并排展示，减少长说明在窄列中的换行，
                # 同时充分利用基础设置面板的横向空间。
                llm_form_panel, llm_help_panel = st.columns(
                    [0.9, 1.1],
                    gap="large",
                    vertical_alignment="top",
                )
                llm_helper = llm_help_panel.container()
                _set_runtime_config("app", "llm_provider", llm_provider)
                llm_provider_spec = get_llm_provider(llm_provider)
                if llm_provider_spec is None:
                    # 正常情况下下拉选项全部来自 Registry，不会进入该分支；保留
                    # 明确错误用于诊断损坏的 session state 或后续接入遗漏。
                    raise RuntimeError(f"unsupported llm provider: {llm_provider}")

                llm_api_key = config.app.get(llm_provider_spec.config_key("api_key"), "")
                configured_llm_base_url = config.app.get(
                    llm_provider_spec.config_key("base_url"), ""
                )
                llm_default_base_url = llm_provider_spec.effective_default_base_url
                llm_base_url = configured_llm_base_url or llm_default_base_url
                llm_model_name = llm_provider_spec.resolve_model_name(
                    config.app.get(llm_provider_spec.config_key("model_name"), "")
                )

                provider_tip_context = {}
                selected_service_endpoint = None
                if llm_provider_spec.service_endpoints:
                    # Kimi 等 Provider 的中国站和国际站使用不同账号体系。只让用户
                    # 选择服务区域，再由 Registry 同步 API 申请入口和 Base URL，
                    # 避免手工组合错误。已有空 Base URL 配置继续沿用中国站，只有
                    # 尚未填写 Key 的全新配置才根据界面语言推荐对应入口。
                    selected_service_endpoint = (
                        llm_provider_spec.select_service_endpoint(
                            configured_llm_base_url,
                            has_api_key=bool(str(llm_api_key).strip()),
                            prefer_international=(
                                st.session_state.get("ui_language", "en") != "zh"
                            ),
                        )
                    )
                    endpoint_options = [
                        endpoint.endpoint_id
                        for endpoint in llm_provider_spec.service_endpoints
                    ] + [CUSTOM_LLM_ENDPOINT_ID]
                    default_endpoint_id = (
                        selected_service_endpoint.endpoint_id
                        if selected_service_endpoint
                        else CUSTOM_LLM_ENDPOINT_ID
                    )
                    endpoint_labels = {
                        endpoint.endpoint_id: (
                            tr_optional(
                                llm_provider_spec.endpoint_label_key(endpoint.endpoint_id),
                                fallback_language="en",
                            )
                            or endpoint.default_label
                        )
                        for endpoint in llm_provider_spec.service_endpoints
                    }
                    endpoint_labels[CUSTOM_LLM_ENDPOINT_ID] = (
                        tr_optional("Custom API Endpoint", fallback_language="en")
                        or "Custom API Endpoint"
                    )
                    with llm_form_panel:
                        selected_endpoint_id = stable_selectbox(
                            tr_optional(
                                llm_provider_spec.endpoint_selector_label_key,
                                fallback_language="en",
                            )
                            or tr("API Platform"),
                            options=endpoint_options,
                            default_value=default_endpoint_id,
                            key=f"{llm_provider}_service_endpoint_select",
                            format_func=lambda endpoint_id: endpoint_labels[endpoint_id],
                            help=(
                                tr_optional(
                                    llm_provider_spec.endpoint_selector_help_key,
                                    fallback_language="en",
                                )
                                or None
                            ),
                        )
                    selected_service_endpoint = next(
                        (
                            endpoint
                            for endpoint in llm_provider_spec.service_endpoints
                            if endpoint.endpoint_id == selected_endpoint_id
                        ),
                        None,
                    )
                    if selected_service_endpoint:
                        llm_base_url = selected_service_endpoint.base_url
                        provider_tip_context.update(
                            {
                                "api_key_url": selected_service_endpoint.api_key_url,
                                "default_base_url": selected_service_endpoint.base_url,
                                "model_docs_url": selected_service_endpoint.model_docs_url,
                            }
                        )
                    else:
                        # 自定义模式只保留用户明确保存的地址，不将某个标准区域伪装
                        # 成自定义值。输入为空时配置不会持久化，下一次仍回到兼容默认。
                        llm_base_url = str(configured_llm_base_url or "").strip()

                if llm_provider == "ollama":
                    llm_default_base_url = config.get_default_ollama_base_url()
                    if not llm_base_url:
                        llm_base_url = llm_default_base_url
                    docker_hint = ""
                    if config.is_running_in_container():
                        docker_hint = tr_optional(
                            "llm_provider_tips.ollama.docker_hint",
                            fallback_language="en",
                        )
                    provider_tip_context["docker_hint"] = docker_hint

                tips = get_llm_provider_tips(llm_provider, **provider_tip_context)
                if tips:
                    with llm_helper:
                        st.info(tips)

                st_llm_api_key = llm_api_key
                if llm_provider_spec.show_api_key:
                    st_llm_api_key = llm_form_panel.text_input(
                        tr("API Key"),
                        value=llm_api_key,
                        type="password",
                        key=f"{llm_provider}_api_key_input",
                    )

                st_llm_base_url = llm_base_url
                if llm_provider_spec.show_base_url:
                    st_llm_base_url = llm_form_panel.text_input(
                        tr("Base Url"),
                        value=llm_base_url,
                        key=(
                            f"{llm_provider}_base_url_"
                            f"{selected_service_endpoint.endpoint_id}_input"
                            if selected_service_endpoint
                            else f"{llm_provider}_base_url_custom_input"
                        ),
                        disabled=selected_service_endpoint is not None,
                    )
                st_llm_model_name = ""
                if llm_provider == "groq":
                    effective_api_key = st_llm_api_key or llm_api_key
                    effective_base_url = st_llm_base_url or llm_base_url
                    groq_models = get_groq_model_ids(
                        api_key=effective_api_key,
                        base_url=effective_base_url,
                    )

                    if groq_models:
                        selected_index = 0
                        if llm_model_name in groq_models:
                            selected_index = groq_models.index(llm_model_name)

                        st_llm_model_name = llm_form_panel.selectbox(
                            tr("Model Name"),
                            options=groq_models,
                            index=selected_index,
                            key="groq_model_name_select",
                        )
                    else:
                        st_llm_model_name = llm_form_panel.text_input(
                            tr("Model Name"),
                            value=llm_model_name,
                            key="groq_model_name_input",
                        )
                        if effective_api_key:
                            llm_form_panel.caption(tr("Groq Model List Load Failed"))
                        else:
                            llm_form_panel.caption(
                                tr("Groq API Key Required for Model List")
                            )
                else:
                    st_llm_model_name = llm_form_panel.text_input(
                        tr("Model Name"),
                        value=llm_model_name,
                        key=f"{llm_provider}_model_name_input",
                    )
                # 输入框展示 Registry 默认值，但配置只保存真实的用户覆盖值。
                # 这样默认模型、Base URL 更新后，未自定义的用户能够自动跟随。
                _set_runtime_config(
                    "app",
                    llm_provider_spec.config_key("api_key"),
                    st_llm_api_key,
                )
                _set_runtime_config(
                    "app",
                    llm_provider_spec.config_key("base_url"),
                    normalize_provider_override(
                        st_llm_base_url,
                        llm_default_base_url,
                    ),
                )
                _set_runtime_config(
                    "app",
                    llm_provider_spec.config_key("model_name"),
                    normalize_provider_override(
                        st_llm_model_name,
                        llm_provider_spec.default_model,
                    ),
                )

                # Provider 专用字段也由 Registry 声明。例如 Cloudflare AI Gateway
                # 需要 Account ID；以后新增类似字段时无需再在 Main.py 增加判断。
                for field in llm_provider_spec.extra_fields:
                    field_config_key = llm_provider_spec.config_key(field.config_suffix)
                    field_value = llm_form_panel.text_input(
                        tr(field.label_key),
                        value=(config.app.get(field_config_key, "") or field.default_value),
                        type="password" if field.secret else "default",
                        key=f"{llm_provider}_{field.config_suffix}_input",
                    )
                    _set_runtime_config(
                        "app",
                        field_config_key,
                        normalize_provider_override(
                            field_value,
                            field.default_value,
                        ),
                    )

                if llm_form_panel.button(
                    tr("Test LLM Connection"),
                    key="test_llm_connection_button",
                    use_container_width=True,
                    type="secondary",
                    icon=":material/network_check:",
                ):
                    with config.try_runtime_config_lock() as lock_acquired:
                        if not lock_acquired:
                            llm_form_panel.warning(tr("Runtime Configuration Busy"))
                        else:
                            with llm_form_panel.spinner(tr("Testing LLM Connection")):
                                connection_ok, connection_error, connection_elapsed = (
                                    llm.test_connection()
                                )

                    if not lock_acquired:
                        connection_ok = None
                    elif connection_ok:
                        llm_form_panel.success(
                            tr("LLM Connection Test Succeeded").format(
                                provider=llm_provider_labels[llm_provider],
                                model=st_llm_model_name or "-",
                                elapsed=f"{connection_elapsed:.2f}",
                            )
                        )
                    else:
                        connection_error = format_llm_connection_error(
                            llm_provider,
                            st_llm_base_url,
                            connection_error,
                        )
                        llm_form_panel.error(
                            tr("LLM Connection Test Failed").format(error=connection_error)
                        )

        # 右侧面板 - API 密钥设置
        if active_tab_id == "material":
            with right_config_panel:
                # 素材 Provider 按「搜索库存素材 / AI 生成视频 / AI 生成图片」
                # 分组，避免随着 Provider 增多后所有字段在一个长列表中混排。
                # 分组只调整展示层级，不改动已有配置键，旧用户升级后
                # 会继续读取原有 config.toml 值。
                with st.container(border=True):
                    st.markdown(f"#### {tr('Stock Video APIs')}")
                    st.caption(tr("Stock Video APIs Help"))

                    pexels_api_key = _get_material_api_keys("pexels_api_keys")
                    pixabay_api_key = _get_material_api_keys("pixabay_api_keys")
                    coverr_api_key = _get_material_api_keys("coverr_api_keys")
                    pexels_api_key = st.text_input(
                        tr("Pexels API Key"),
                        value=pexels_api_key,
                        type="password",
                        key="pexels_api_keys_input",
                    )
                    _save_material_api_keys("pexels_api_keys", pexels_api_key)

                    pixabay_api_key = st.text_input(
                        tr("Pixabay API Key"),
                        value=pixabay_api_key,
                        type="password",
                        key="pixabay_api_keys_input",
                    )
                    _save_material_api_keys("pixabay_api_keys", pixabay_api_key)

                    coverr_api_key = st.text_input(
                        tr("Coverr API Key"),
                        value=coverr_api_key,
                        type="password",
                        key="coverr_api_keys_input",
                    )
                    _save_material_api_keys("coverr_api_keys", coverr_api_key)

                with st.container(border=True):
                    st.markdown(f"#### {tr('AI Video Generation APIs')}")
                    st.caption(tr("AI Video Generation APIs Help"))

                    # 视频生成 Provider 按赞助商优先展示，赞助商内部顺序
                    # 与 VIDEO_SOURCE_GROUPS 一致：秘塔、OFox、胜算云、火山引擎。
                    st.markdown(f"**{tr('Metaso MiniMax H3')}**")
                    metaso_api_key = st.text_input(
                        tr("Metaso MiniMax API Key"),
                        value=str(
                            config.app.get("metaso_minimax_api_key", "") or ""
                        ).strip(),
                        type="password",
                        help=tr("Metaso MiniMax API Key Help"),
                        key="metaso_minimax_api_key_input",
                    )
                    _set_runtime_config(
                        "app", "metaso_minimax_api_key", metaso_api_key.strip()
                    )
                    configured_metaso_base_url = str(
                        config.app.get(
                            "metaso_minimax_base_url",
                            metaso_minimax.DEFAULT_BASE_URL,
                        )
                        or metaso_minimax.DEFAULT_BASE_URL
                    ).strip()
                    metaso_base_url = st.text_input(
                        tr("Metaso MiniMax Base URL"),
                        value=(
                            ""
                            if configured_metaso_base_url == metaso_minimax.DEFAULT_BASE_URL
                            else configured_metaso_base_url
                        ),
                        placeholder=metaso_minimax.DEFAULT_BASE_URL,
                        key="metaso_minimax_base_url_input",
                    )
                    _set_runtime_config(
                        "app",
                        "metaso_minimax_base_url",
                        metaso_base_url.strip() or metaso_minimax.DEFAULT_BASE_URL,
                    )
                    configured_metaso_resolution = (
                        str(
                            config.app.get(
                                "metaso_minimax_resolution",
                                metaso_minimax.DEFAULT_RESOLUTION,
                            )
                        )
                        .strip()
                        .upper()
                    )
                    metaso_resolution_options = sorted(
                        metaso_minimax.SUPPORTED_RESOLUTIONS,
                        key=lambda value: value != metaso_minimax.DEFAULT_RESOLUTION,
                    )
                    resolution_is_valid = (
                        configured_metaso_resolution
                        in metaso_minimax.SUPPORTED_RESOLUTIONS
                    )
                    if not resolution_is_valid:
                        # 分辨率直接影响计费。手工配置错误时保留原值并要求用户
                        # 主动选择，不能在打开设置弹窗时静默改成价格更高的 2K。
                        st.error(
                            tr("Metaso MiniMax Invalid Resolution").format(
                                value=configured_metaso_resolution,
                                supported=", ".join(metaso_resolution_options),
                            )
                        )
                    metaso_resolution = st.selectbox(
                        tr("Metaso MiniMax Resolution"),
                        options=metaso_resolution_options,
                        index=(
                            metaso_resolution_options.index(configured_metaso_resolution)
                            if resolution_is_valid
                            else None
                        ),
                        key="metaso_minimax_resolution_input",
                        help=tr("Metaso MiniMax Resolution Help"),
                        placeholder=tr("Select Metaso MiniMax Resolution"),
                    )
                    if metaso_resolution is not None:
                        _set_runtime_config(
                            "app", "metaso_minimax_resolution", metaso_resolution
                        )

                    st.divider()
                    st.markdown("**OfoxAI**")
                    st.caption(f"[OfoxAI]({OFOX_API_KEY_URL}) · {tr('OFox AI Video Help')}")
                    ofox_api_key = st.text_input(
                        tr("OFox API Key"),
                        value=str(config.app.get("ofox_api_key", "") or ""),
                        type="password",
                        key="ofox_api_key_input",
                    )
                    _set_runtime_config("app", "ofox_api_key", ofox_api_key.strip())
                    ofox_model = st.text_input(
                        tr("OFox Text-to-Video Model"),
                        value=str(
                            config.app.get(
                                "ofox_text_to_video_model",
                                ofox.DEFAULT_MODEL_ID,
                            )
                            or ofox.DEFAULT_MODEL_ID
                        ),
                        key="ofox_text_to_video_model_input",
                    )
                    _set_runtime_config(
                        "app", "ofox_text_to_video_model", ofox_model.strip()
                    )
                    configured_ofox_base_url = str(
                        config.app.get("ofox_base_url", ofox.DEFAULT_BASE_URL)
                        or ofox.DEFAULT_BASE_URL
                    ).strip()
                    ofox_base_url = st.text_input(
                        tr("OFox Base URL"),
                        value=(
                            ""
                            if configured_ofox_base_url == ofox.DEFAULT_BASE_URL
                            else configured_ofox_base_url
                        ),
                        placeholder=ofox.DEFAULT_BASE_URL,
                        key="ofox_base_url_input",
                    )
                    _set_runtime_config(
                        "app",
                        "ofox_base_url",
                        ofox_base_url.strip() or ofox.DEFAULT_BASE_URL,
                    )
                    ofox_vendor_options = [
                        (tr("OFox Vendor BytePlus"), "byteplus"),
                        (tr("OFox Vendor Volcengine"), "volcengine"),
                        (tr("OFox Vendor Auto"), ""),
                    ]
                    configured_ofox_vendor = str(
                        config.app.get("ofox_provider", ofox.DEFAULT_PROVIDER_TYPE)
                        or ""
                    ).strip()
                    if configured_ofox_vendor not in {
                        value for _, value in ofox_vendor_options
                    }:
                        # 用户在 config.toml 手工钉定了其它厂商名时保留该选择，
                        # 避免打开设置页就被下拉框覆盖回默认值。
                        ofox_vendor_options.append(
                            (configured_ofox_vendor, configured_ofox_vendor)
                        )
                    selected_ofox_vendor = stable_selectbox(
                        tr("OFox Upstream Vendor"),
                        options=[value for _, value in ofox_vendor_options],
                        default_value=configured_ofox_vendor,
                        key="ofox_provider_select",
                        format_func=lambda value: dict(
                            (v, label) for label, v in ofox_vendor_options
                        )[value],
                        help=tr("OFox Upstream Vendor Help"),
                    )
                    _set_runtime_config("app", "ofox_provider", selected_ofox_vendor)

                    st.divider()
                    st.markdown(f"**{tr('Shengsuan Cloud AI Video')}**")
                    app_config_snapshot = config.snapshot_config_with_pending(config.app)
                    if (
                        str(app_config_snapshot.get("llm_provider", "") or "").lower()
                        == "shengsuanyun"
                    ):
                        # 大模型 Provider 已选胜算云时，视频生成直接复用
                        # 同一密钥，不再展示一个容易引起歧义的独立输入框。
                        st.caption(tr("Shengsuan Cloud API Key Reused"))
                    else:
                        configured_loomloom_token = str(
                            app_config_snapshot.get("loomloom_api_token", "") or ""
                        ).strip()
                        loomloom_api_token = st.text_input(
                            tr("Shengsuan Cloud API Key"),
                            value=configured_loomloom_token,
                            type="password",
                            key="loomloom_api_token_input",
                            help=tr("Shengsuan Cloud API Key Help"),
                            placeholder=tr("Shengsuan Cloud API Key Placeholder"),
                        ).strip()
                        _set_runtime_config(
                            "app", "loomloom_api_token", loomloom_api_token
                        )

                    st.divider()
                    seedance_api_key_value = str(
                        config.app.get("volcengine_seedance_api_key", "") or ""
                    ).strip()
                    shared_ark_api_key = str(
                        config.app.get("volcengine_api_key", "") or ""
                    ).strip()
                    environment_ark_api_key = os.getenv(
                        "VOLCENGINE_ARK_API_KEY", ""
                    ).strip()
                    seedance_reuses_llm_key = bool(
                        not seedance_api_key_value
                        and not environment_ark_api_key
                        and shared_ark_api_key
                    )
                    seedance_title = f"**{tr('Volcano Engine Seedance')}**"
                    if seedance_reuses_llm_key:
                        # 只有复用大模型密钥无法从当前输入框直接看出，保留该提示
                        # 可以避免用户误以为必须重复填写；普通配置状态不再赘述。
                        seedance_title += f" :blue[{tr('Reusing LLM API Key')}]"
                    st.markdown(seedance_title)
                    seedance_api_key = st.text_input(
                        tr("Volcano Engine Ark API Key"),
                        value=seedance_api_key_value,
                        type="password",
                        help=tr("Volcano Engine Ark API Key Help"),
                        key="volcengine_seedance_api_key_input",
                    )
                    _set_runtime_config(
                        "app", "volcengine_seedance_api_key", seedance_api_key.strip()
                    )
                    configured_seedance_model = str(
                        config.app.get(
                            "volcengine_seedance_model",
                            volcengine_seedance.DEFAULT_MODEL_ID,
                        )
                        or volcengine_seedance.DEFAULT_MODEL_ID
                    ).strip()
                    seedance_model = st.text_input(
                        tr("Volcano Engine Seedance Model"),
                        # 内置默认值通过 placeholder 展示，用户自定义的
                        # 模型或接入点 ID 仍作为真实值展示和保存。
                        value=(
                            ""
                            if configured_seedance_model
                            == volcengine_seedance.DEFAULT_MODEL_ID
                            else configured_seedance_model
                        ),
                        placeholder=volcengine_seedance.DEFAULT_MODEL_ID,
                        key="volcengine_seedance_model_input",
                    )
                    _set_runtime_config(
                        "app",
                        "volcengine_seedance_model",
                        seedance_model.strip() or volcengine_seedance.DEFAULT_MODEL_ID,
                    )
                    configured_seedance_base_url = str(
                        config.app.get(
                            "volcengine_seedance_base_url",
                            volcengine_seedance.DEFAULT_BASE_URL,
                        )
                        or volcengine_seedance.DEFAULT_BASE_URL
                    ).strip()
                    seedance_base_url = st.text_input(
                        tr("Volcano Engine Ark Base URL"),
                        value=(
                            ""
                            if configured_seedance_base_url
                            == volcengine_seedance.DEFAULT_BASE_URL
                            else configured_seedance_base_url
                        ),
                        placeholder=volcengine_seedance.DEFAULT_BASE_URL,
                        key="volcengine_seedance_base_url_input",
                    )
                    _set_runtime_config(
                        "app",
                        "volcengine_seedance_base_url",
                        seedance_base_url.strip() or volcengine_seedance.DEFAULT_BASE_URL,
                    )

                    st.divider()
                    wavespeed_api_key = _get_material_api_keys("wavespeed_api_keys")
                    st.markdown("**WaveSpeed**")
                    wavespeed_api_key = st.text_input(
                        tr("WaveSpeed API Key"),
                        value=wavespeed_api_key,
                        type="password",
                        key="wavespeed_api_keys_input",
                    )
                    _save_material_api_keys("wavespeed_api_keys", wavespeed_api_key)

                    st.divider()
                    st.markdown(f"**{tr('MuAPI AI Video')}**")
                    st.caption(tr("MuAPI AI Video Help"))
                    muapi_api_key = st.text_input(
                        tr("MuAPI API Key"),
                        value=str(config.app.get("muapi_api_key", "") or ""),
                        type="password",
                        help=tr("MuAPI API Key Help"),
                        key="muapi_api_key_input",
                    )
                    _set_runtime_config("app", "muapi_api_key", muapi_api_key.strip())
                    configured_muapi_base_url = str(
                        config.app.get("muapi_base_url", muapi.DEFAULT_BASE_URL)
                        or muapi.DEFAULT_BASE_URL
                    ).strip()
                    muapi_base_url = st.text_input(
                        tr("MuAPI Base URL"),
                        value=(
                            ""
                            if configured_muapi_base_url == muapi.DEFAULT_BASE_URL
                            else configured_muapi_base_url
                        ),
                        placeholder=muapi.DEFAULT_BASE_URL,
                        key="muapi_base_url_input",
                        help=tr("MuAPI Base URL Help"),
                    )
                    _set_runtime_config(
                        "app",
                        "muapi_base_url",
                        muapi_base_url.strip() or muapi.DEFAULT_BASE_URL,
                    )
                    configured_muapi_endpoint = str(
                        config.app.get("muapi_video_endpoint", muapi.DEFAULT_ENDPOINT)
                        or muapi.DEFAULT_ENDPOINT
                    ).strip()
                    muapi_endpoint = st.text_input(
                        tr("MuAPI Video Endpoint"),
                        value=(
                            ""
                            if configured_muapi_endpoint == muapi.DEFAULT_ENDPOINT
                            else configured_muapi_endpoint
                        ),
                        placeholder=muapi.DEFAULT_ENDPOINT,
                        key="muapi_video_endpoint_input",
                        help=tr("MuAPI Video Endpoint Help"),
                    )
                    _set_runtime_config(
                        "app",
                        "muapi_video_endpoint",
                        muapi_endpoint.strip() or muapi.DEFAULT_ENDPOINT,
                    )
                    configured_muapi_resolution = str(
                        config.app.get("muapi_resolution", muapi.DEFAULT_RESOLUTION)
                        or muapi.DEFAULT_RESOLUTION
                    ).strip()
                    muapi_resolution = st.text_input(
                        tr("MuAPI Resolution"),
                        value=(
                            ""
                            if configured_muapi_resolution == muapi.DEFAULT_RESOLUTION
                            else configured_muapi_resolution
                        ),
                        placeholder=muapi.DEFAULT_RESOLUTION,
                        key="muapi_resolution_input",
                        help=tr("MuAPI Resolution Help"),
                    )
                    _set_runtime_config(
                        "app",
                        "muapi_resolution",
                        muapi_resolution.strip() or muapi.DEFAULT_RESOLUTION,
                    )


                with st.container(border=True):
                    st.markdown(f"#### {tr('AI Image Generation APIs')}")
                    st.caption(tr("AI Image Generation APIs Help"))
                    st.markdown(f"**{tr('OpenAI Compatible Text-to-Image')}**")

                    openai_image_base_url = st.text_input(
                        tr("OpenAI Image Base URL"),
                        value=str(config.app.get("openai_image_base_url", "") or ""),
                        placeholder="https://api.openai.com/v1",
                        key="openai_image_base_url_input",
                    )
                    _set_runtime_config(
                        "app", "openai_image_base_url", openai_image_base_url.strip()
                    )

                    openai_image_api_key = _get_material_api_keys(
                        "openai_image_api_keys"
                    )
                    openai_image_api_key = st.text_input(
                        tr("OpenAI Image API Key"),
                        value=openai_image_api_key,
                        type="password",
                        help=tr("OpenAI Image API Key Help"),
                        key="openai_image_api_keys_input",
                    )
                    _save_material_api_keys(
                        "openai_image_api_keys", openai_image_api_key
                    )

                    openai_image_model = st.text_input(
                        tr("OpenAI Image Model"),
                        value=str(config.app.get("openai_image_model", "") or ""),
                        placeholder="gpt-image-2",
                        key="openai_image_model_input",
                    )
                    _set_runtime_config(
                        "app", "openai_image_model", openai_image_model.strip()
                    )
                    # 只展示参考值，不将 OpenAI 官方端点写成默认配置。
                    # 兼容服务的 Base URL 和模型 ID 没有统一值；留空不会让
                    # 用户在未知情时误连官方付费接口，也不会覆盖旧配置。
                    st.caption(tr("OpenAI Image Configuration Example"))

                    with st.expander(
                        tr("OpenAI Image Advanced Settings"), expanded=False
                    ):
                        openai_image_size = st.text_input(
                            tr("OpenAI Image Size"),
                            value=str(config.app.get("openai_image_size", "") or ""),
                            placeholder="1024x1536",
                            help=tr("OpenAI Image Size Help"),
                            key="openai_image_size_input",
                        )
                        _set_runtime_config(
                            "app", "openai_image_size", openai_image_size.strip()
                        )

                        openai_image_prompt_template = st.text_input(
                            tr("OpenAI Image Prompt Template"),
                            value=str(
                                config.app.get("openai_image_prompt_template", "") or ""
                            ),
                            placeholder="cinematic photo of {term}, photorealistic",
                            help=tr("OpenAI Image Prompt Template Help"),
                            key="openai_image_prompt_template_input",
                        )
                        _set_runtime_config(
                            "app",
                            "openai_image_prompt_template",
                            openai_image_prompt_template.strip(),
                        )

    _save_runtime_config()


# -----------------------------------------------------------------------------
# 主生成表单：文案、视频、音频与字幕面板
# -----------------------------------------------------------------------------


def _create_loomloom_script_backend():
    """从当前 WebUI/config.toml 配置创建批量文案客户端。"""
    app_config_snapshot = config.snapshot_config_with_pending(config.app)
    settings = loomloom.LoomLoomSettings.from_mapping(app_config_snapshot)
    return loomloom.LoomLoomScriptBackend(settings)


def _create_loomloom_video_backend():
    """使用项目默认 SkillBot 和当前有效凭证创建视频客户端。"""
    app_config_snapshot = config.snapshot_config_with_pending(config.app)
    settings = loomloom.video_settings_from_mapping(app_config_snapshot)
    return loomloom.LoomLoomVideoBackend(settings)


def _effective_loomloom_api_token():
    """读取 WebUI 尚未落盘或 config.toml 中的胜算云 API Key。"""
    app_config_snapshot = config.snapshot_config_with_pending(config.app)
    return loomloom.resolve_api_token(app_config_snapshot)


def _effective_script_generation_backend():
    """读取包含 WebUI 待保存修改的文案生成方式。"""
    # 控件位于 Step B 高级设置，但文案生成区在页面执行顺序上更早。优先读取
    # Streamlit 已保存的控件状态，使用户切换生成方式后的同一次 rerun 就能
    # 展示对应入口，而不要求额外操作一次页面。
    widget_backend = st.session_state.get(
        localized_widget_key("script_generation_backend_select")
    )
    if widget_backend in {"local", "loomloom"}:
        return widget_backend
    app_config_snapshot = config.snapshot_config_with_pending(config.app)
    backend = str(
        app_config_snapshot.get("script_generation_backend", "local") or "local"
    ).strip()
    return backend if backend in {"local", "loomloom"} else "local"




def _script_generation_method_help(selected_backend):
    """让“文案生成方式”的问号内容严格跟随当前选择。"""
    if selected_backend != "loomloom":
        return tr("Script Generation Method Help")

    app_config_snapshot = config.snapshot_config_with_pending(config.app)
    guidance = [tr("LoomLoom Batch Script Generation Help")]
    if (
        str(app_config_snapshot.get("llm_provider", "") or "").strip().lower()
        == "shengsuanyun"
    ):
        guidance.append(tr("Shengsuan Cloud API Key Reused"))
    guidance.append(tr("Shengsuan Cloud API Key Link"))
    return "\n\n".join(guidance)


def _loomloom_video_scene_prompts(video_terms, subject, scene_count):
    """按素材关键词生成有限数量的场景描述，供视频模型逐段生成素材。"""
    if isinstance(video_terms, str):
        terms = [
            term.strip() for term in re.split(r"[,，\n]", video_terms) if term.strip()
        ]
    elif isinstance(video_terms, list):
        terms = [
            str(term or "").strip() for term in video_terms if str(term or "").strip()
        ]
    else:
        terms = []
    fallback = str(subject or "").strip()
    if not terms and fallback:
        terms = [fallback]
    if not terms:
        return ()
    return tuple(
        (
            terms[index % len(terms)]
            if index < len(terms)
            else f"{terms[index % len(terms)]}; alternative camera angle {index + 1}"
        )
        for index in range(int(scene_count))
    )


def _loomloom_video_signature(batch, credential_fingerprint):
    """将全部计费输入和凭证摘要纳入签名，参数变化后强制重新报价。"""
    payload = {
        "inputRows": [dict(row) for row in batch.input_rows],
        "credentialFingerprint": str(credential_fingerprint or "").strip(),
    }
    serialized = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _loomloom_video_account_signature(token):
    """服务地址和凭据共同隔离模型目录及报价，不能跨端点复用已确认状态。"""
    values = config.snapshot_config_with_pending(config.app)
    base_url = str(values.get("loomloom_base_url") or loomloom.DEFAULT_BASE_URL).strip().rstrip("/")
    payload = json.dumps([base_url, str(token or "").strip()])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _load_loomloom_video_capability(token, *, force=False):
    """按当前凭证缓存 Profile；刷新失败时保留同一凭证最近的成功结果。"""
    normalized_token = str(token or "").strip()
    if not normalized_token:
        return None

    fingerprint = _loomloom_video_account_signature(normalized_token)
    if st.session_state.get("loomloom_video_capability_fingerprint") != fingerprint:
        st.session_state["loomloom_video_capability"] = None
        st.session_state["loomloom_video_capability_fingerprint"] = fingerprint
        st.session_state["loomloom_video_capability_load_attempt"] = ""
        st.session_state["loomloom_video_capability_error"] = ""

    should_load = force or (
        st.session_state.get("loomloom_video_capability_load_attempt") != fingerprint
    )
    if should_load:
        st.session_state["loomloom_video_capability_load_attempt"] = fingerprint
        try:
            capability = _create_loomloom_video_backend().resolve_video_capability()
        except (loomloom.LoomLoomError, ValueError) as exc:
            logger.warning(
                f"failed to load LoomLoom video capability: error={type(exc).__name__}"
            )
            st.session_state["loomloom_video_capability_error"] = str(exc)
        else:
            st.session_state["loomloom_video_capability"] = capability
            st.session_state["loomloom_video_capability_error"] = ""

    capability = st.session_state.get("loomloom_video_capability")
    return (
        capability if isinstance(capability, loomloom.LoomLoomVideoCapability) else None
    )


def _normalize_loomloom_model_identifier(value):
    """统一展示名和模型 ID 的分隔符、大小写，供本地价格表安全匹配。"""
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", str(value or "").lower())


def _loomloom_video_model_price(model):
    """返回已知模型的（下拉框短价、选中后完整参考价）；未知模型返回空值。"""
    identifiers = {
        _normalize_loomloom_model_identifier(model.model_id),
        _normalize_loomloom_model_identifier(model.display_name),
    }
    for aliases, compact_price, detailed_price in LOOMLOOM_VIDEO_MODEL_PRICES:
        if identifiers.intersection(aliases):
            return compact_price, detailed_price
    return "", ""


def _format_loomloom_video_model_option(model):
    """在模型名右侧展示短价格，避免多档分辨率价格把下拉框撑得过宽。"""
    compact_price, _ = _loomloom_video_model_price(model)
    return f"{model.display_name} · {compact_price}" if compact_price else model.display_name


def _effective_voice_rate_before_audio_panel():
    """视频面板位于音频面板之前，需从现有控件状态或配置读取当前语速。"""
    raw_rate = st.session_state.get(
        localized_widget_key("voice_rate_select"),
        config.ui.get("voice_rate", 1.0),
    )
    try:
        rate = float(raw_rate)
    except (TypeError, ValueError, OverflowError):
        return 1.0
    return rate if math.isfinite(rate) and rate > 0 else 1.0


def _matching_full_voice_preview_duration(script, voice_rate):
    """仅在文案、Provider、音色和语速均未变化时采用完整试听的真实时长。"""
    cached = st.session_state.get("voice_preview_audio")
    if not isinstance(cached, dict) or cached.get("preview_type") != "full":
        return None
    script_digest = hashlib.sha256(str(script or "").encode("utf-8")).hexdigest()
    if cached.get("content_digest") != script_digest:
        return None

    current_tts_server = st.session_state.get(
        localized_widget_key("tts_server_select"),
        config.ui.get("tts_server", "azure-tts-v1"),
    )
    current_voice_name = st.session_state.get(
        localized_widget_key(f"speech_synthesis_select_{current_tts_server}"),
        config.ui.get("voice_name", ""),
    )
    try:
        cached_voice_rate = float(cached.get("voice_rate", 0))
    except (TypeError, ValueError, OverflowError):
        return None
    if (
        cached.get("tts_server") != current_tts_server
        or cached.get("voice_name") != current_voice_name
        or not math.isfinite(cached_voice_rate)
        or not math.isclose(cached_voice_rate, voice_rate)
    ):
        return None

    duration = cached.get("duration")
    if (
        not isinstance(duration, (int, float))
        or not math.isfinite(duration)
        or duration <= 0
    ):
        return None
    return float(duration)


def _loomloom_video_coverage_plan(params):
    """按真实或估算旁白时长推荐素材数；不足部分仍由原有循环逻辑补齐。"""
    script = str(params.video_script or "").strip()
    if not script:
        return None

    voice_rate = _effective_voice_rate_before_audio_panel()
    actual_duration = _matching_full_voice_preview_duration(script, voice_rate)
    if actual_duration is not None:
        duration_min = duration_max = actual_duration
        basis_key = "AI Video Duration Basis Actual"
    else:
        estimated = _estimate_voiceover_duration_range(script, voice_rate)
        if not estimated:
            return None
        duration_min, duration_max = estimated
        basis_key = "AI Video Duration Basis Estimated"

    clip_duration = max(float(params.video_clip_duration or 1), 1.0)
    needed_min = max(math.ceil(duration_min / clip_duration), 1)
    needed_max = max(math.ceil(duration_max / clip_duration), needed_min)
    return {
        "script_digest": hashlib.sha256(script.encode("utf-8")).hexdigest(),
        "basis_key": basis_key,
        "duration_min": float(duration_min),
        "duration_max": float(duration_max),
        "clip_duration": clip_duration,
        "needed_min": needed_min,
        "needed_max": needed_max,
        # 推荐值优先覆盖保守上界，但绝不突破服务端允许的付费任务上限。
        "recommended_count": min(needed_max, loomloom.MAX_VIDEO_SCENES),
    }


def _format_numeric_range(minimum, maximum, digits=1):
    if math.isclose(float(minimum), float(maximum)):
        return f"{float(maximum):.{digits}f}"
    return f"{float(minimum):.{digits}f}–{float(maximum):.{digits}f}"


def _selected_loomloom_video_model(capability):
    """返回仍在当前 Profile 候选中的用户选择，不做静默回退。"""
    selected_model_id = str(
        st.session_state.get("loomloom_video_model_id", "") or ""
    ).strip()
    eligible_model_ids = {model.model_id for model in capability.models}
    return selected_model_id if selected_model_id in eligible_model_ids else ""


def _current_loomloom_video_quote_context(params):
    """根据当前页面参数构建默认 SkillBot 的视频报价批次。"""
    token = _effective_loomloom_api_token()
    fingerprint = _loomloom_video_account_signature(token) if token else ""
    capability = st.session_state.get("loomloom_video_capability")
    if (
        not isinstance(capability, loomloom.LoomLoomVideoCapability)
        or st.session_state.get("loomloom_video_capability_fingerprint") != fingerprint
    ):
        return None, ""
    model_id = _selected_loomloom_video_model(capability)
    scene_count = int(st.session_state.get("loomloom_video_scene_count", 1) or 1)
    prompts = _loomloom_video_scene_prompts(
        params.video_terms,
        params.video_subject or params.video_script,
        scene_count,
    )
    aspect_ratio = str(
        params.video_aspect.value
        if isinstance(params.video_aspect, VideoAspect)
        else params.video_aspect
    )
    if (
        not token
        or not model_id
        or not prompts
        or aspect_ratio not in capability.aspect_ratios
    ):
        return None, ""
    try:
        batch = _create_loomloom_video_backend().prepare_video_batch(
            subject=params.video_subject or params.video_script,
            scene_prompts=prompts,
            model_id=model_id,
            aspect_ratio=aspect_ratio,
        )
    except (loomloom.LoomLoomError, ValueError):
        return None, ""
    return batch, _loomloom_video_signature(batch, fingerprint)


def _retry_loomloom_video_quote():
    """用户主动重试时解除失败锁；不沿用之前的付费确认。"""
    st.session_state["loomloom_video_quote_error_signature"] = ""
    st.session_state["loomloom_video_quote_error"] = ""
    st.session_state["loomloom_video_confirm_charge"] = False


def _render_loomloom_video_settings(params):
    """渲染默认视频 SkillBot 的报价、报价失效和付费确认流程。"""
    st.caption(tr("Shengsuan Cloud AI Video Help"))
    if (
        str(
            config.snapshot_config_with_pending(config.app).get("llm_provider", "")
            or ""
        ).lower()
        == "shengsuanyun"
    ):
        st.caption(tr("Shengsuan Cloud API Key Reused"))

    token = _effective_loomloom_api_token()

    refresh_models = st.button(
        tr("Refresh AI Video Models"),
        key="loomloom_refresh_video_models",
        use_container_width=True,
        disabled=not token,
    )
    capability = _load_loomloom_video_capability(token, force=refresh_models)
    capability_error = str(
        st.session_state.get("loomloom_video_capability_error", "") or ""
    ).strip()
    if capability_error:
        st.warning(tr("AI Video Model List Load Failed").format(error=capability_error))

    if capability is not None:
        models_by_id = {model.model_id: model for model in capability.models}
        selected_model_id = str(
            st.session_state.get("loomloom_video_model_id", "") or ""
        ).strip()
        if not selected_model_id:
            selected_model_id = capability.default_model_id
            st.session_state["loomloom_video_model_id"] = selected_model_id

        model_options = list(models_by_id)
        if selected_model_id not in models_by_id:
            # 保留已失效的原选择，让用户明确看到状态并主动重选。直接把控件
            # 改成新的默认模型会让旧报价与用户认知不一致。
            model_options.insert(0, selected_model_id)

        selected_model_id = stable_selectbox(
            tr("AI Video Model"),
            options=model_options,
            default_value=selected_model_id,
            key="loomloom_video_model_select",
            format_func=lambda model_id: (
                _format_loomloom_video_model_option(models_by_id[model_id])
                if model_id in models_by_id
                else tr("Unavailable AI Video Model").format(model=model_id)
            ),
        )
        st.session_state["loomloom_video_model_id"] = selected_model_id
        if selected_model_id not in models_by_id:
            st.error(tr("Selected AI Video Model Unavailable"))
        else:
            _, detailed_price = _loomloom_video_model_price(
                models_by_id[selected_model_id]
            )
            if detailed_price:
                st.caption(
                    tr("AI Video Model Reference Price").format(price=detailed_price)
                )

        current_aspect_ratio = str(
            params.video_aspect.value
            if isinstance(params.video_aspect, VideoAspect)
            else params.video_aspect
        )
        if current_aspect_ratio not in capability.aspect_ratios:
            st.error(tr("Selected AI Video Ratio Unavailable"))

    coverage_plan = _loomloom_video_coverage_plan(params)
    pending_autofill_digest = str(
        st.session_state.get("loomloom_video_scene_autofill_digest", "") or ""
    )
    if (
        coverage_plan is not None
        and pending_autofill_digest == coverage_plan["script_digest"]
    ):
        # 只在“刚生成文案”或“刚取得完整试听真实时长”时推荐一次。
        # 消费标记后不再覆盖，用户随后手动调整段数会被完整保留。
        st.session_state["loomloom_video_scene_count"] = coverage_plan[
            "recommended_count"
        ]
        st.session_state["loomloom_video_scene_autofill_digest"] = ""

    scene_count = st.number_input(
        tr("AI Video Scene Count"),
        min_value=1,
        max_value=loomloom.MAX_VIDEO_SCENES,
        step=1,
        key="loomloom_video_scene_count",
    )
    _set_runtime_config("ui", "loomloom_video_scene_count", int(scene_count))
    if coverage_plan is not None:
        coverage_seconds = int(scene_count) * coverage_plan["clip_duration"]
        shortfall_min = max(
            coverage_plan["duration_min"] - coverage_seconds, 0.0
        )
        shortfall_max = max(
            coverage_plan["duration_max"] - coverage_seconds, 0.0
        )
        duration_basis = tr(coverage_plan["basis_key"]).format(
            duration=_format_numeric_range(
                coverage_plan["duration_min"], coverage_plan["duration_max"]
            )
        )
        coverage_message = tr("AI Video Material Coverage").format(
            basis=duration_basis,
            clip=_format_numeric_range(
                coverage_plan["clip_duration"], coverage_plan["clip_duration"]
            ),
            needed=_format_numeric_range(
                coverage_plan["needed_min"], coverage_plan["needed_max"], digits=0
            ),
            count=int(scene_count),
            coverage=_format_numeric_range(coverage_seconds, coverage_seconds),
            shortfall=_format_numeric_range(shortfall_min, shortfall_max),
        )
        if shortfall_max > 0:
            st.warning(coverage_message)
        else:
            st.caption(coverage_message)

    batch, input_signature = _current_loomloom_video_quote_context(params)
    if not token:
        st.warning(tr("Shengsuan Cloud API Key Required"))

    quote_result = st.session_state.get("loomloom_video_quote")
    quoted_batch = st.session_state.get("loomloom_video_batch")
    quote_is_current = bool(
        quote_result is not None
        and quoted_batch is not None
        and st.session_state.get("loomloom_video_input_signature") == input_signature
    )
    # 同一组参数失败后暂停自动请求，避免普通页面交互反复等待服务超时。
    # 签名包含账号、端点与全部计费输入；参数变化或用户主动重试后再询价。
    if st.session_state.get("loomloom_video_quote_error_signature") != input_signature:
        st.session_state["loomloom_video_quote_error_signature"] = ""
        st.session_state["loomloom_video_quote_error"] = ""
    quote_failed = bool(st.session_state.get("loomloom_video_quote_error"))
    # Quote 不创建付费任务，真正执行仍需用户明确勾选确认。
    if token and batch is not None and not quote_is_current and not quote_failed:
        st.session_state["loomloom_video_confirm_charge"] = False
        try:
            quote_result = _create_loomloom_video_backend().quote(batch)
        except (loomloom.LoomLoomError, ValueError) as exc:
            logger.warning(f"failed to quote LoomLoom videos: error={exc}")
            st.session_state["loomloom_video_quote_error_signature"] = input_signature
            st.session_state["loomloom_video_quote_error"] = str(exc) or type(exc).__name__
        else:
            st.session_state["loomloom_video_batch"] = batch
            st.session_state["loomloom_video_quote"] = quote_result
            st.session_state["loomloom_video_input_signature"] = input_signature
            st.session_state["loomloom_video_client_request_id"] = (
                f"mpt-video-{uuid4()}"
            )
            st.session_state["loomloom_video_confirm_charge"] = False
            logger.info(
                "LoomLoom video quote ready: "
                f"tasks={quote_result.task_count}, currency={quote_result.currency}, "
                f"estimated_payable_t={quote_result.estimated_buyer_payable_t}"
            )

    if st.session_state.get("loomloom_video_quote_error"):
        st.error(st.session_state["loomloom_video_quote_error"])
        st.button(
            tr("Retry AI Video Quote"),
            key="loomloom_retry_video_quote",
            on_click=_retry_loomloom_video_quote,
        )

    quote_result = st.session_state.get("loomloom_video_quote")
    quoted_batch = st.session_state.get("loomloom_video_batch")
    if quote_result is not None and quoted_batch is not None:
        display_amount = (
            quote_result.estimated_buyer_payable_amount
            or f"{quote_result.estimated_buyer_payable_t} T"
        )
        if quote_result.estimated_buyer_payable_t == 0:
            st.warning(tr("AI Video Quote Estimate Incomplete"))
        else:
            st.success(
                tr(
                    "AI Video Quote Summary Singular"
                    if quote_result.task_count == 1
                    else "AI Video Quote Summary"
                ).format(
                    tasks=quote_result.task_count,
                    amount=display_amount,
                    currency=quote_result.currency,
                )
            )
        quote_is_current = (
            st.session_state.get("loomloom_video_input_signature") == input_signature
        )
        if not quote_is_current:
            st.warning(tr("LoomLoom Quote Changed Warning"))
        st.checkbox(
            tr("Confirm AI Video Charge"),
            key="loomloom_video_confirm_charge",
            help=tr("Confirm AI Video Charge Help"),
            disabled=not quote_is_current,
        )


def _loomloom_script_signature(
    *,
    subject,
    language,
    candidate_count,
    duration_seconds,
    style,
    credential_fingerprint,
):
    payload = {
        "subject": str(subject or "").strip(),
        "language": str(language or "auto").strip() or "auto",
        "candidateCount": int(candidate_count),
        "durationSeconds": int(duration_seconds),
        "style": str(style or "").strip(),
        "credentialFingerprint": str(credential_fingerprint or "").strip(),
    }
    serialized = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _render_local_script_generation(params):
    """保留 MoneyPrinterTurbo 原有的本地 LLM 脚本生成路径。"""
    if not st.button(
        tr("Generate Video Script and Keywords"),
        key="auto_generate_script",
        use_container_width=True,
        type="secondary",
        icon=":material/auto_awesome:",
    ):
        return

    if not params.video_subject:
        st.toast(tr("Please Enter the Video Subject First"))
        st.warning(tr("Please Enter the Video Subject First"))
        return

    with st.spinner(tr("Generating Video Script and Keywords")):

        def generate_script_and_terms(app_config_snapshot):
            script = llm.generate_script(
                video_subject=params.video_subject,
                language=params.video_language,
                paragraph_number=params.paragraph_number,
                video_script_prompt=_effective_script_requirements(
                    params.video_script_prompt
                ),
                custom_system_prompt=params.custom_system_prompt,
                app_config=app_config_snapshot,
            )
            terms = llm.generate_terms(
                params.video_subject,
                script,
                amount=8 if params.match_materials_to_script else 5,
                match_script_order=params.match_materials_to_script,
                app_config=app_config_snapshot,
            )
            return script, terms

        script, terms = _run_llm_read_operation(
            "generate_script_and_terms",
            generate_script_and_terms,
        )
        if "Error: " in script:
            st.error(tr(script))
        elif "Error: " in terms:
            st.error(tr(terms))
        else:
            st.session_state["video_script"] = script
            st.session_state["video_terms"] = ", ".join(terms)
            st.session_state["loomloom_video_scene_autofill_digest"] = (
                hashlib.sha256(script.strip().encode("utf-8")).hexdigest()
            )
            # 就地回显生成结果：生成内容直接落入下方编辑框，立即可见。
            _mark_script_generation_succeeded()
            st.toast(tr("Script Generated Toast"))


def _render_loomloom_candidates():
    candidates = tuple(st.session_state.get("loomloom_script_candidates") or ())
    errors = tuple(st.session_state.get("loomloom_candidate_errors") or ())
    if errors:
        st.warning(
            tr("LoomLoom Candidate Errors").format(
                count=len(errors),
                details="; ".join(
                    f"#{error.row_index + 1}: {error.message}" for error in errors
                ),
            )
        )
    if not candidates:
        return

    selected_index = st.radio(
        tr("Choose Script Candidate"),
        options=list(range(len(candidates))),
        key="loomloom_selected_candidate",
        format_func=lambda index: (
            f"#{candidates[index].row_index + 1} {candidates[index].script[:80]}"
        ),
    )
    selected = candidates[selected_index]
    st.code(selected.script, language=None, wrap_lines=True)
    st.caption(", ".join(selected.video_terms))
    if st.button(
        tr("Use Selected Candidate"),
        key="loomloom_apply_candidate",
        type="primary",
        use_container_width=True,
    ):
        st.session_state["video_script"] = selected.script
        st.session_state["video_terms"] = ", ".join(selected.video_terms)
        # 与普通大模型生成文案保持一致：应用新候选后仅推荐一次素材数量。
        st.session_state["loomloom_video_scene_autofill_digest"] = (
            hashlib.sha256(selected.script.strip().encode("utf-8")).hexdigest()
        )
        # 候选应用后同样在 Step A 回显结果，保持两条生成路径体验一致。
        _mark_script_generation_succeeded()
        st.toast(tr("LoomLoom Candidate Applied"))


def _handle_loomloom_poll_error(run_id, exc):
    """对脚本任务轮询错误做有限退避，确定性错误立即停止轮询。"""
    logger.warning(f"failed to poll LoomLoom run: run_id={run_id}, error={exc}")
    failure_count = int(st.session_state.get("loomloom_poll_failure_count", 0) or 0) + 1
    retryable = isinstance(exc, loomloom.LoomLoomAPIError) and exc.retryable
    if not retryable or failure_count >= LOOMLOOM_MAX_POLL_FAILURES:
        st.session_state["loomloom_run_error"] = str(exc)
        st.session_state["loomloom_poll_failure_count"] = 0
        st.session_state["loomloom_poll_retry_after"] = 0.0
        # 查询失败不等于远端付费任务失败。保留 run_id 并暂停自动轮询，让用户
        # 可以继续查询同一个任务；如果直接丢弃 ID 后重新提交，可能重复付费。
        st.session_state["loomloom_poll_paused"] = True
        st.rerun(scope="app")
        return

    retry_delay = min(2**failure_count, 30)
    st.session_state["loomloom_poll_failure_count"] = failure_count
    st.session_state["loomloom_poll_retry_after"] = time.monotonic() + retry_delay
    st.warning(
        tr("LoomLoom Poll Retry Warning").format(
            attempt=failure_count,
            max_attempts=LOOMLOOM_MAX_POLL_FAILURES,
        )
    )


@st.fragment(run_every="2s")
def _render_loomloom_run_progress():
    run_id = str(st.session_state.get("loomloom_run_id", "") or "").strip()
    if not run_id or st.session_state.get("loomloom_poll_paused", False):
        return
    retry_after = float(st.session_state.get("loomloom_poll_retry_after", 0.0) or 0.0)
    retry_wait_seconds = max(0, int(math.ceil(retry_after - time.monotonic())))
    if retry_wait_seconds > 0:
        st.info(
            tr("LoomLoom Poll Retry Pending").format(
                seconds=retry_wait_seconds,
            )
        )
        return
    try:
        backend = _create_loomloom_script_backend()
        run = backend.get_run(run_id)
    except loomloom.LoomLoomError as exc:
        _handle_loomloom_poll_error(run_id, exc)
        return

    st.session_state["loomloom_run_status"] = run.status
    if run.status == "completed":
        try:
            result = backend.get_script_results(run_id)
        except loomloom.LoomLoomError as exc:
            _handle_loomloom_poll_error(run_id, exc)
            return
        st.session_state["loomloom_poll_failure_count"] = 0
        st.session_state["loomloom_poll_retry_after"] = 0.0
        st.session_state["loomloom_poll_paused"] = False
        st.session_state["loomloom_script_candidates"] = result.candidates
        st.session_state["loomloom_candidate_errors"] = result.errors
        st.session_state["loomloom_selected_candidate"] = 0
        st.session_state["loomloom_run_id"] = ""
        st.rerun(scope="app")
        return
    if run.status in {"failed", "cancelled", "canceled"}:
        st.session_state["loomloom_run_error"] = run.first_error_message or run.status
        st.session_state["loomloom_run_id"] = ""
        st.session_state["loomloom_poll_paused"] = False
        st.rerun(scope="app")
        return

    st.session_state["loomloom_poll_failure_count"] = 0
    st.session_state["loomloom_poll_retry_after"] = 0.0
    st.info(
        tr("LoomLoom Run Progress").format(
            completed=run.completed_tasks,
            total=run.total_tasks,
        )
    )


def _render_loomloom_script_generation(params):
    st.caption(tr("LoomLoom Batch Script Generation Help"))
    effective_token = _effective_loomloom_api_token()
    if not effective_token:
        st.warning(tr("Shengsuan Cloud API Key Required"))

    candidate_col, duration_col = st.columns(2)
    candidate_count = candidate_col.number_input(
        tr("Script Candidate Count"),
        min_value=1,
        max_value=loomloom.MAX_SCRIPT_CANDIDATES,
        step=1,
        key="loomloom_candidate_count",
    )
    duration_seconds = duration_col.number_input(
        tr("Target Script Duration Seconds"),
        min_value=10,
        max_value=600,
        step=10,
        key="loomloom_script_duration_seconds",
    )
    _set_runtime_config("ui", "loomloom_candidate_count", int(candidate_count))
    _set_runtime_config(
        "ui", "loomloom_script_duration_seconds", int(duration_seconds)
    )
    input_signature = _loomloom_script_signature(
        subject=params.video_subject,
        language=params.video_language,
        candidate_count=candidate_count,
        duration_seconds=duration_seconds,
        style=_effective_script_requirements(params.video_script_prompt),
        credential_fingerprint=(
            hashlib.sha256(effective_token.encode("utf-8")).hexdigest()
            if effective_token
            else ""
        ),
    )

    if st.button(
        tr("Get LoomLoom Quote"),
        key="loomloom_quote_scripts",
        use_container_width=True,
        type="secondary",
        icon=":material/request_quote:",
        disabled=not effective_token or bool(st.session_state.get("loomloom_run_id")),
    ):
        if not params.video_subject:
            st.toast(tr("Please Enter the Video Subject First"))
            st.warning(tr("Please Enter the Video Subject First"))
        else:
            try:
                backend = _create_loomloom_script_backend()
                batch = backend.prepare_script_batch(
                    subject=params.video_subject,
                    candidate_count=int(candidate_count),
                    language=params.video_language,
                    duration_seconds=int(duration_seconds),
                    style=_effective_script_requirements(params.video_script_prompt),
                )
                quote_result = backend.quote(batch)
            except (loomloom.LoomLoomError, ValueError) as exc:
                logger.warning(f"failed to quote LoomLoom scripts: error={exc}")
                st.error(str(exc))
            else:
                st.session_state["loomloom_script_batch"] = batch
                st.session_state["loomloom_script_quote"] = quote_result
                st.session_state["loomloom_script_input_signature"] = input_signature
                st.session_state["loomloom_client_request_id"] = f"mpt-{uuid4()}"
                st.session_state["loomloom_run_id"] = ""
                st.session_state["loomloom_run_status"] = "quoted"
                st.session_state["loomloom_run_error"] = ""
                st.session_state["loomloom_poll_failure_count"] = 0
                st.session_state["loomloom_poll_retry_after"] = 0.0
                st.session_state["loomloom_poll_paused"] = False
                st.session_state["loomloom_script_candidates"] = ()
                st.session_state["loomloom_candidate_errors"] = ()
                st.session_state["loomloom_confirm_charge"] = False
                logger.info(
                    "LoomLoom script quote ready: "
                    f"tasks={quote_result.task_count}, currency={quote_result.currency}, "
                    f"estimated_payable_t={quote_result.estimated_buyer_payable_t}"
                )

    quote_result = st.session_state.get("loomloom_script_quote")
    batch = st.session_state.get("loomloom_script_batch")
    if quote_result is not None and batch is not None:
        display_amount = (
            quote_result.estimated_buyer_payable_amount
            or f"{quote_result.estimated_buyer_payable_t} T"
        )
        st.success(
            tr(
                "LoomLoom Quote Summary Singular"
                if quote_result.task_count == 1
                else "LoomLoom Quote Summary"
            ).format(
                tasks=quote_result.task_count,
                amount=display_amount,
                currency=quote_result.currency,
            )
        )
        quote_is_current = (
            st.session_state.get("loomloom_script_input_signature") == input_signature
        )
        if not quote_is_current:
            st.warning(tr("LoomLoom Quote Changed Warning"))
        confirm_charge = st.checkbox(
            tr("Confirm LoomLoom Charge"),
            key="loomloom_confirm_charge",
            disabled=not quote_is_current,
        )
        run_in_progress = bool(st.session_state.get("loomloom_run_id"))
        if st.button(
            tr("Run LoomLoom Batch"),
            key="loomloom_execute_scripts",
            use_container_width=True,
            type="primary",
            disabled=(not quote_is_current or not confirm_charge or run_in_progress),
        ):
            try:
                execution = _create_loomloom_script_backend().execute(
                    batch,
                    client_request_id=st.session_state["loomloom_client_request_id"],
                    listing_version_id=quote_result.listing_version_id,
                    confirm=True,
                )
            except (loomloom.LoomLoomError, ValueError) as exc:
                logger.warning(f"failed to execute LoomLoom scripts: error={exc}")
                st.error(str(exc))
            else:
                st.session_state["loomloom_run_id"] = execution.run_id
                st.session_state["loomloom_run_status"] = "running"
                st.session_state["loomloom_poll_paused"] = False
                # 一次报价只允许启动一次付费批次。后台状态只依赖 run_id，提交
                # 后即可丢弃报价与幂等请求 ID；失败后用户需要重新报价再重试。
                st.session_state["loomloom_script_batch"] = None
                st.session_state["loomloom_script_quote"] = None
                st.session_state["loomloom_script_input_signature"] = ""
                st.session_state["loomloom_client_request_id"] = ""
                logger.info(
                    f"LoomLoom script run submitted: run_id={execution.run_id}, "
                    f"tasks={len(batch.input_rows)}"
                )
                st.toast(tr("LoomLoom Run Submitted"))

    run_error = str(st.session_state.get("loomloom_run_error", "") or "").strip()
    if run_error:
        st.error(tr("LoomLoom Run Failed").format(error=run_error))
    run_id = str(st.session_state.get("loomloom_run_id", "") or "").strip()
    if run_id and st.session_state.get("loomloom_poll_paused", False):
        retry_col, stop_col = st.columns(2)
        if retry_col.button(
            tr("Resume LoomLoom Status Check"),
            key="loomloom_resume_status_check",
            use_container_width=True,
            type="secondary",
        ):
            st.session_state["loomloom_run_error"] = ""
            st.session_state["loomloom_poll_failure_count"] = 0
            st.session_state["loomloom_poll_retry_after"] = 0.0
            st.session_state["loomloom_poll_paused"] = False
            st.rerun(scope="app")
        if stop_col.button(
            tr("Stop Tracking LoomLoom Run"),
            key="loomloom_stop_tracking_run",
            use_container_width=True,
            type="secondary",
            help=tr("Stop Tracking LoomLoom Run Help"),
        ):
            # 这里只停止本地状态查询，不声称取消远端执行。用户确认放弃跟踪后
            # 才清理 run_id，下一次付费运行仍需重新报价和确认。
            st.session_state["loomloom_run_id"] = ""
            st.session_state["loomloom_run_error"] = ""
            st.session_state["loomloom_poll_paused"] = False
            st.rerun(scope="app")
    # 只有真实运行中的批次才启动两秒轮询，报价阶段和结果展示阶段不创建
    # 定时 fragment，避免用户停留在页面时产生无意义的网络请求和 rerun。
    if run_id and not st.session_state.get("loomloom_poll_paused", False):
        _render_loomloom_run_progress()
    _render_loomloom_candidates()


def _get_local_library():
    return LocalLibrary()


def _selected_merchant_profile() -> MerchantProfile | None:
    profile_id = str(
        st.session_state.get(
            "selected_merchant_profile_id", NO_MERCHANT_PROFILE_ID
        )
        or NO_MERCHANT_PROFILE_ID
    ).strip()
    if profile_id == NO_MERCHANT_PROFILE_ID:
        return None
    return _get_local_library().get_merchant_profile(profile_id)


def _effective_script_requirements(custom_requirements: str) -> str:
    return combine_script_requirements(
        _selected_merchant_profile(),
        custom_requirements,
        llm.MAX_SCRIPT_PROMPT_LENGTH,
    )


def _available_creation_assets():
    """返回当前商家可用的视频/图片素材。"""
    selected_profile = _selected_merchant_profile()
    assets = _get_local_library().list_local_assets(
        merchant_profile_id=selected_profile.id if selected_profile else None,
        include_unassigned=bool(selected_profile),
    )
    return [
        asset
        for asset in assets
        if asset.kind in {"video", "image"} and asset.is_available
    ]


def _selected_creation_asset_paths() -> list[str]:
    """重新从数据库验证选中素材，不信任页面会话中的文件路径。"""
    selected_ids = {
        str(asset_id)
        for asset_id in st.session_state.get("selected_local_asset_ids", [])
    }
    return [
        asset.file_path
        for asset in _available_creation_assets()
        if asset.id in selected_ids
    ]


INDUSTRY_TEMPLATE_LABEL_KEYS = {
    "general": "Industry General",
    "renovation": "Industry Renovation",
    "enterprise": "Industry Enterprise",
    "knowledge": "Industry Knowledge",
}


def _select_store_profile(profile_id: str) -> None:
    """店铺卡片“就选这家”回调：只改选中档案，不触碰其它生成参数。"""
    st.session_state["selected_merchant_profile_id"] = profile_id


# 商家档案预设：选项化（普通商家凭直觉就能挑）。label=界面文案，value=给 AI 写文案的描述句
TONE_PRESETS = (
    ("Tone Preset boss", "实在老板：说话直来直去，报价实在，不玩虚的"),
    ("Tone Preset friend", "热情朋友：像熟人推荐，亲切有感染力"),
    ("Tone Preset pro", "专业靠谱：讲数据、讲流程、讲保障"),
    ("Tone Preset premium", "高端品质：讲工艺、讲细节、讲服务体验"),
    ("Tone Preset fun", "轻松幽默：爱玩梗，接地气，有网感"),
)
CTA_PRESETS = (
    ("CTA Preset comment", "引导评论：评论区扣关键词（比如“报价”），一条条回复"),
    ("CTA Preset dm", "引导私信：私信或留言咨询，一对一报价"),
    ("CTA Preset link", "引导下单：点下方链接下单或预约"),
    ("CTA Preset visit", "引导到店：到店免费估价/免费体验"),
    ("CTA Preset follow", "引导关注：关注我，下期接着讲"),
)


def _preset_select(presets: tuple, label_key: str, help_key: str, current: str,
                   widget_key: str, custom_label_key: str, custom_placeholder_key: str,
                   custom_widget_key: str, custom_saved: str) -> str:
    """选项框 + 自定义输入；返回最终保存值（描述句或自定义文本）。

    注意：选项不用 format_func（AppTest/Streamlit 测试层不兼容），选项文案即展示文案。
    """
    known = {tr(key): value for key, value in presets}
    custom_display = tr("Custom Choice")
    default_display = custom_display
    for display, value in known.items():
        if current and current.startswith(value.split("：")[0]):
            default_display = display
            break
    display = st.selectbox(
        tr(label_key),
        options=list(known) + [custom_display],
        index=(list(known) + [custom_display]).index(default_display),
        help=tr(help_key),
        key=widget_key,
    )
    custom = st.text_input(
        tr(custom_label_key),
        value=custom_saved,
        placeholder=tr(custom_placeholder_key),
        key=custom_widget_key,
    )
    if display == custom_display:
        return custom
    return known.get(display, custom)


def _generate_profile_draft(name: str, industry: str, city: str) -> dict | None:
    """让大模型按店铺名/行业/城市补全商家档案字段。

    返回 `{字段名: 值}` 时字段名与表单控件 key 的后缀一致
    （business/customer/points/tone_custom/cta_custom）。信息不足、模型
    返回不可解析内容或整段为空时返回 None——调用方给明确提示，避免把
    「信息不全」之类的占位话术写进档案。
    """
    name = str(name or "").strip()
    industry = str(industry or "").strip()
    city = str(city or "").strip()
    if not name and not industry:
        return None

    from app.services import llm as _llm_fill

    prompt = (
        "你是短视频运营。按店铺信息补全商家档案，只返回 JSON："
        '{"main_business":"主营（40字内）","target_customer":"目标客户（30字内）",'
        '"selling_points":"卖点，3条，用/分隔","brand_tone":"语气描述（20字内）",'
        '"default_cta":"结尾引导话术（20字内）"}。'
        f"店铺名：{name}；行业：{industry}；城市：{city}。用大白话，别用书面语。"
    )
    raw = str(_llm_fill._generate_response(prompt))
    if "Error: " in raw:
        return None
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None

    # 卖点是竖排输入框（保存时按行/逗号拆分），把模型给的「/」分隔换成换行。
    points = str(data.get("selling_points", "")).replace("/", "\n").strip()

    # 模型信息不足时可能把「信息不足/无法补全」这类占位话术包成 JSON 返回，
    # 直接写入会污染档案——命中占位模式的字段按空值处理，整段为空则放弃。
    junk_pattern = re.compile(
        r"信息不足|无法补全|无法判断|暂无|未知|请提供|待补充|N/A",
        re.IGNORECASE,
    )

    def _clean_value(value: str) -> str:
        text = str(value or "").strip()
        return "" if junk_pattern.search(text) else text

    fields = {
        "business": _clean_value(data.get("main_business", "")),
        "customer": _clean_value(data.get("target_customer", "")),
        "points": "\n".join(
            line
            for line in (_clean_value(line) for line in points.splitlines())
            if line
        ),
        "tone_custom": _clean_value(data.get("brand_tone", "")),
        "cta_custom": _clean_value(data.get("default_cta", "")),
    }
    if not any(fields.values()):
        return None
    return fields


def _classify_industry_cached(profile) -> str:
    """按档案缓存行业分类结果，同一档案内容只分类一次。

    `classify_industry` 在关键词未命中时会调用大模型；店铺卡片在每次
    页面重跑时逐个渲染，不缓存的话一个档案就会触发一次模型调用。
    缓存键含 `updated_at`：档案保存后自动重新分类。
    """
    cache = st.session_state.get("industry_template_cache_by_profile") or {}
    cache_key = f"{profile.id}:{profile.updated_at}"
    cached = cache.get(cache_key)
    if isinstance(cached, str) and cached:
        return cached
    template_id = industry_inference.classify_industry(
        " ".join((profile.name, profile.industry, profile.main_business))
    )
    # 缓存字典淘汰：只保留最近 32 个档案，避免长期会话无限增长。
    if len(cache) > 32:
        cache = dict(sorted(cache.items())[:32])
    cache[cache_key] = template_id
    st.session_state["industry_template_cache_by_profile"] = cache
    return template_id


def _render_merchant_profile_panel():
    library = _get_local_library()
    profiles = library.list_merchant_profiles()
    profiles_by_id = {profile.id: profile for profile in profiles}
    selected_id = str(
        st.session_state.get(
            "selected_merchant_profile_id", NO_MERCHANT_PROFILE_ID
        )
        or NO_MERCHANT_PROFILE_ID
    )
    if selected_id not in profiles_by_id:
        selected_id = (
            profiles[0].id if len(profiles) == 1 else NO_MERCHANT_PROFILE_ID
        )
        st.session_state["selected_merchant_profile_id"] = selected_id

    no_profile_label = tr("No Merchant Profile")
    labels_by_id = {
        profile.id: " · ".join(
            item
            for item in (profile.name, profile.city, profile.id[:6])
            if item
        )
        for profile in profiles
    }
    pending_profile_id = str(
        st.session_state.get("merchant_profile_selection_pending", "") or ""
    )
    if pending_profile_id in labels_by_id:
        selected_id = pending_profile_id
        st.session_state["selected_merchant_profile_id"] = selected_id
        st.session_state["merchant_profile_selection_pending"] = ""

    # 店铺卡片（原型第一步）：整卡展示 + “已自动识别”行业徽章，点按钮选定。
    store_cards = [(NO_MERCHANT_PROFILE_ID, no_profile_label, None)] + [
        (profile_id, label, profiles_by_id.get(profile_id))
        for profile_id, label in labels_by_id.items()
    ]
    card_cols = st.columns(2, gap="medium")
    for index, (profile_id, label, profile) in enumerate(store_cards):
        is_selected = profile_id == selected_id
        display_name = profile.name if profile else no_profile_label
        if profile:
            meta_text = " · ".join(
                item
                for item in (profile.city, profile.industry)
                if item
            )
        else:
            meta_text = tr("Merchant No Profile Meta")
        selected_class = " is-selected" if is_selected else ""
        with card_cols[index % 2]:
            st.markdown(
                f"""<div class="inzir-store-card{selected_class}">
                    <p class="inzir-store-name">{display_name}</p>
                    <p class="inzir-store-meta">{meta_text or "&nbsp;"}</p>
                </div>""",
                unsafe_allow_html=True,
            )
            if profile is not None:
                template_id = _classify_industry_cached(profile)
                template_label = tr(
                    INDUSTRY_TEMPLATE_LABEL_KEYS.get(
                        template_id, "Industry General"
                    )
                )
                st.markdown(
                    f'<span class="inzir-tag-ok">'
                    f'{tr("Industry Auto Badge").format(template=template_label)}'
                    f"</span>",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f'<span class="inzir-tag-info">{tr("Manual Input Tag")}</span>',
                    unsafe_allow_html=True,
                )
            st.button(
                tr("Store Selected Button")
                if is_selected
                else tr("Store Select Button"),
                key=f"select_store_{profile_id}",
                disabled=is_selected,
                use_container_width=True,
                on_click=_select_store_profile,
                args=(profile_id,),
            )

    if st.button(tr("Store Add CTA"), key="merchant_profile_add_store"):
        st.session_state["merchant_profile_create_new_pending"] = True
        st.session_state["merchant_profile_expand"] = True
        st.rerun(scope="app")

    st.caption(tr("Merchant Profile Help"))
    selected = profiles_by_id.get(
        st.session_state.get(
            "selected_merchant_profile_id", NO_MERCHANT_PROFILE_ID
        )
    )

    with st.expander(
        tr("Manage Merchant Profile"),
        expanded=not profiles
        or bool(st.session_state.get("merchant_profile_expand", False)),
    ):
        pending_create_new = st.session_state.get(
            "merchant_profile_create_new_pending"
        )
        if pending_create_new is not None:
            st.session_state["merchant_profile_create_new"] = bool(
                pending_create_new
            )
            st.session_state["merchant_profile_create_new_pending"] = None
        create_new = st.checkbox(
            tr("Create New Merchant Profile"),
            value=not bool(selected),
            key="merchant_profile_create_new",
        )
        editing = None if create_new else selected
        form_identity = editing.id if editing else "new"
        # 店铺名/行业/城市放在表单外：st.form 里的控件值只在「提交」时才回传服务端，
        # 而「AI 帮我填好整个档案」必须能立刻读到用户刚敲进去的店铺名和行业。
        name = st.text_input(
            tr("Merchant Name"),
            value=editing.name if editing else "",
            placeholder=tr("Merchant Name Placeholder"),
            key=f"merchant_profile_name_{form_identity}",
        )
        industry_col, city_col = st.columns(2)
        industry = industry_col.text_input(
            tr("Merchant Industry"),
            value=editing.industry if editing else "",
            placeholder=tr("Merchant Industry Placeholder"),
            key=f"merchant_profile_industry_{form_identity}",
        )
        city = city_col.text_input(
            tr("Merchant City"),
            value=editing.city if editing else "",
            placeholder=tr("Merchant City Placeholder"),
            key=f"merchant_profile_city_{form_identity}",
        )
        if st.button(
            tr("AI Fill Profile"),
            key=f"merchant_profile_ai_fill_{form_identity}",
            use_container_width=True,
        ):
            if not (name.strip() or industry.strip()):
                # 光有城市不足以判断生意，先给明确提示而不是让模型瞎编。
                st.toast(tr("AI Fill Need Shop Info"))
            else:
                with st.spinner(tr("AI Fill Hint")):
                    ai_fields = _generate_profile_draft(name, industry, city)
                if ai_fields is None:
                    st.toast(tr("AI Fill Failed"))
                else:
                    for field_name, field_value in ai_fields.items():
                        st.session_state[
                            f"merchant_profile_{field_name}_{form_identity}"
                        ] = field_value
                    # 语气/结尾话术走「自定义」，让 AI 文案落到可直接保存的字段上。
                    st.session_state[
                        f"merchant_profile_tone_{form_identity}"
                    ] = tr("Custom Choice")
                    st.session_state[
                        f"merchant_profile_cta_{form_identity}"
                    ] = tr("Custom Choice")
                    st.toast(tr("AI Fill Done"))
        st.caption(tr("AI Fill Hint"))

        with st.form(f"merchant_profile_form_{form_identity}"):
            main_business = st.text_area(
                tr("Merchant Main Business"),
                value=editing.main_business if editing else "",
                height=80,
                placeholder=tr("Merchant Business Placeholder"),
                key=f"merchant_profile_business_{form_identity}",
            )
            target_customer = st.text_area(
                tr("Merchant Target Customer"),
                value=editing.target_customer if editing else "",
                height=80,
                placeholder=tr("Merchant Customer Placeholder"),
                key=f"merchant_profile_customer_{form_identity}",
            )
            selling_points = st.text_area(
                tr("Merchant Selling Points"),
                value="\n".join(editing.selling_points) if editing else "",
                height=100,
                help=tr("Merchant Selling Points Help"),
                placeholder=tr("Merchant Points Placeholder"),
                key=f"merchant_profile_points_{form_identity}",
            )
            brand_tone = _preset_select(
                TONE_PRESETS,
                "Merchant Brand Tone",
                "Merchant Brand Tone Help",
                editing.brand_tone if editing else "",
                f"merchant_profile_tone_{form_identity}",
                "Merchant Tone Custom Label",
                "Merchant Tone Custom Placeholder",
                f"merchant_profile_tone_custom_{form_identity}",
                st.session_state.get(f"merchant_profile_tone_custom_{form_identity}", "")
                or (editing.brand_tone if editing else ""),
            )
            default_cta = _preset_select(
                CTA_PRESETS,
                "Merchant Default CTA",
                "Merchant Default CTA Help",
                editing.default_cta if editing else "",
                f"merchant_profile_cta_{form_identity}",
                "Merchant CTA Custom Label",
                "Merchant CTA Custom Placeholder",
                f"merchant_profile_cta_custom_{form_identity}",
                st.session_state.get(f"merchant_profile_cta_custom_{form_identity}", "")
                or (editing.default_cta if editing else ""),
            )
            contact = st.text_input(
                tr("Merchant Contact"),
                value=editing.contact if editing else "",
                key=f"merchant_profile_contact_{form_identity}",
            )
            submitted = st.form_submit_button(
                tr("Save Merchant Profile"),
                type="primary",
                use_container_width=True,
                key=f"merchant_profile_save_{form_identity}",
            )

        if submitted:
            try:
                draft = MerchantProfileDraft(
                    name=name,
                    industry=industry,
                    city=city,
                    main_business=main_business,
                    target_customer=target_customer,
                    selling_points=selling_points,
                    brand_tone=brand_tone,
                    default_cta=default_cta,
                    contact=contact,
                )
            except ValueError:
                st.error(tr("Merchant Name Required"))
            else:
                saved = (
                    library.update_merchant_profile(editing.id, draft)
                    if editing
                    else library.create_merchant_profile(draft)
                )
                if saved is not None:
                    st.session_state["selected_merchant_profile_id"] = saved.id
                    st.session_state["merchant_profile_selection_pending"] = saved.id
                    st.session_state["merchant_profile_create_new_pending"] = False
                    _flash(tr("Merchant Profile Saved"))
                    st.rerun(scope="app")


INDUSTRY_TEMPLATE_PROMPTS = {
    "general": "",
    "renovation": "突出改造前后对比、设计亮点、施工品质和真实空间价值。",
    "enterprise": "突出企业能力、客户价值、可信证明，并以清晰行动号召收尾。",
    "knowledge": "用通俗语言解释一个核心知识点，先给结论，再给依据和应用建议。",
}


def _write_creation_style_presets(style_id: str):
    """把风格推荐值写入专业控件（画幅/转场/节奏联动），不标记用户选择。

    供两条路径共用：用户手动切风格（_apply_creation_style）与 R3 自动
    种默认值（_seed_fine_mode_defaults）。程序化写入不触发控件回调。
    """
    preset = CREATION_STYLE_PRESETS.get(
        style_id, CREATION_STYLE_PRESETS["professional"]
    )
    language = st.session_state.get("ui_language", config.ui.get("language", "en"))
    source = st.session_state.get(
        localized_widget_key("video_source_select"),
        config.app.get("video_source", "pexels"),
    )
    st.session_state[f"video_transition_mode_select_{language}"] = preset[
        "transition"
    ]
    st.session_state[f"video_aspect_for_{source}_{language}"] = preset["aspect"]
    st.session_state[f"video_clip_duration_select_{language}"] = preset[
        "clip_duration"
    ]


def _apply_creation_style():
    """用户手动切换风格：联动推荐值、记住选择并停止自动推断接管。"""
    style_id = st.session_state.get("creation_style", "professional")
    _write_creation_style_presets(style_id)
    # 跨会话记住上次选择：有保存值后 _seed_fine_mode_defaults 不再覆盖。
    _set_runtime_config("ui", "creation_style", style_id)
    seed = st.session_state.get("fine_defaults_seed")
    if isinstance(seed, dict):
        seed["style"] = "manual"
        st.session_state["fine_defaults_seed"] = seed
    else:
        st.session_state["fine_defaults_seed"] = {"style": "manual"}


def _mark_fine_aspect_manual():
    """用户手动改画幅后，主题变化不再自动建议横竖屏。"""
    seed = st.session_state.get("fine_defaults_seed")
    if isinstance(seed, dict):
        seed["aspect"] = "manual"
        st.session_state["fine_defaults_seed"] = seed
    else:
        st.session_state["fine_defaults_seed"] = {"aspect": "manual"}


def _seed_fine_aspect_hint(subject: str):
    """主题带平台/横竖屏信号时建议画幅；coverr 素材库保持横屏默认。"""
    hint = quick_publish.detect_aspect_hint(subject)
    if not hint:
        return
    value = (
        VideoAspect.landscape.value
        if hint == "landscape"
        else VideoAspect.portrait.value
    )
    source = str(
        st.session_state.get(
            localized_widget_key("video_source_select"),
            config.app.get("video_source", "pexels"),
        )
    )
    # Coverr 库 99% 是 16:9 横屏，竖屏建议会让画面被大量黑边包围。
    if source == "coverr" and value == VideoAspect.portrait.value:
        return
    st.session_state[localized_widget_key(f"video_aspect_for_{source}")] = value


def _seed_fine_mode_defaults():
    """R3 默认值贯通：精细模式初值来自自动决策，用户选择优先。

    主题变化（text_area 失焦提交，不是每次按键）时重新种一次：
    - 风格 chips 初值 = 风格推断结果；用户手动选过（本会话 on_change 标记
      或 ui.creation_style 历史保存值）永不覆盖；
    - 画幅初值随主题的平台/横竖屏信号；用户手动改过画幅后不再接管；
    - 画面包装保持 auto 哨兵，画廊会展示 auto 实际命中的模板。

    风格 preset 联动（转场/节奏/画幅）**只在用户手动切风格时发生**：
    自动种子绝不写这些专业控件——用户保存过的设置（video_clip_duration、
    video_aspect_* 等）必须原样幸存；停在与默认值上的项由智能包装在
    提交期用「默认值哨兵」接管，两条链路互不打架。主题为空时不做
    任何决策（没有内容可推断），控件保持各自默认值与历史选择。
    """
    subject = str(st.session_state.get("video_subject") or "").strip()
    if not subject:
        return
    seed = st.session_state.get("fine_defaults_seed")
    if isinstance(seed, dict) and seed.get("subject") == subject:
        return
    previous = seed if isinstance(seed, dict) else {}
    style_manual = previous.get("style") == "manual" or (
        str(config.ui.get("creation_style") or "").strip() in CREATION_STYLE_PRESETS
    )
    if not style_manual:
        style_id = _infer_quick_creation_style(subject)
        if style_id in CREATION_STYLE_PRESETS:
            st.session_state["creation_style"] = style_id
    aspect_manual = previous.get("aspect") == "manual"
    if not aspect_manual:
        _seed_fine_aspect_hint(subject)
    st.session_state["fine_defaults_seed"] = {
        "subject": subject,
        "style": "manual" if style_manual else "inferred",
        "aspect": "manual" if aspect_manual else "inferred",
    }


def _render_industry_template_step():
    """行业方向由商家档案自动生成（产品决策：不再手动选择行业模板）。"""
    merchant = _selected_merchant_profile()
    cache_key = f"{merchant.id}:{merchant.updated_at}" if merchant else ""
    cache = st.session_state.get("industry_template_auto_cache") or {}
    if cache.get("key") == cache_key:
        template_id = str(cache.get("template") or "general")
    else:
        previous_template_id = str(cache.get("template") or "")
        template_id = (
            _classify_industry_cached(merchant) if merchant else "general"
        )
        st.session_state["industry_template_auto_cache"] = {
            "key": cache_key,
            "template": template_id,
        }
        # 仅在用户未自定义文案要求时应用新方向的推荐值；用户改过的内容
        # 和恢复任务带来的历史文案永不被覆盖。
        current_prompt = str(st.session_state.get("video_script_prompt") or "")
        previous_recommendation = INDUSTRY_TEMPLATE_PROMPTS.get(
            previous_template_id, ""
        )
        if not current_prompt.strip() or current_prompt == previous_recommendation:
            st.session_state["video_script_prompt"] = INDUSTRY_TEMPLATE_PROMPTS.get(
                template_id, ""
            )
    st.session_state["industry_template"] = template_id
    label_keys = {
        "general": "Industry General",
        "renovation": "Industry Renovation",
        "enterprise": "Industry Enterprise",
        "knowledge": "Industry Knowledge",
    }
    st.caption(
        tr("Industry Auto Matched").format(
            template=tr(label_keys.get(template_id, "Industry General"))
        )
    )


# —— 样式卡片预览 ——
# 卡片用 HTML 模拟成片里的标题条观感：深色"画面"底 + 按模板参数内联
# 渲染的文字样式。纯展示，不承载任何交互状态，交互仍走 Streamlit 按钮。
_PREVIEW_FRAME_MIN_HEIGHT = 72


def _cover_preview_html(template, sample_text: str) -> str:
    """按文字模板参数生成封面标题条预览 HTML。"""
    banner_css = ""
    if template.banner == "capsule":
        banner_css = (
            f"background:linear-gradient(90deg,{template.bg_start},{template.bg_end});"
            "border-radius:999px;padding:4px 14px;"
        )
    elif template.banner == "slant_bar":
        banner_css = (
            f"background:linear-gradient(90deg,{template.bg_start},{template.bg_end});"
            "padding:4px 14px;transform:skewX(-10deg);"
        )
    elif template.banner == "glow_box":
        banner_css = (
            f"background:linear-gradient(180deg,{template.bg_start},{template.bg_end});"
            f"border:1px solid {template.accent};border-radius:6px;"
            f"box-shadow:0 0 10px {template.accent}55;padding:4px 12px;"
        )
    elif template.banner == "outline":
        banner_css = (
            f"border:2px solid {template.text_color};border-radius:6px;"
            "padding:3px 12px;"
        )
    else:  # ink：无背景，仅描边大字
        banner_css = "padding:4px 6px;"

    text_css = f"color:{template.text_color};font-weight:700;font-size:15px;"
    stroke_width = round(float(template.stroke_width or 0))
    if template.stroke_color and stroke_width > 0:
        offset = max(1, stroke_width)
        shadow = ",".join(
            f"{dx * offset}px {dy * offset}px 0 {template.stroke_color}"
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1))
        )
        text_css += f"text-shadow:{shadow};"
    inner = (
        f'<span style="{text_css}display:inline-block;transform:skewX(10deg);">'
        f"{sample_text}</span>"
        if template.banner == "slant_bar"
        else f'<span style="{text_css}">{sample_text}</span>'
    )
    return (
        f'<div style="background:linear-gradient(135deg,#2c3540,#141a20);'
        f"border-radius:8px;min-height:{_PREVIEW_FRAME_MIN_HEIGHT}px;"
        f'display:flex;align-items:center;justify-content:flex-start;padding:0 10px;">'
        f'<span style="{banner_css}display:inline-block;">{inner}</span></div>'
    )


def _special_card_preview_html(icon: str, text: str) -> str:
    """智能匹配 / 不加标题等特殊选项的占位预览。"""
    return (
        f'<div style="background:linear-gradient(135deg,#f0f2f5,#dfe3e8);'
        f"border-radius:8px;min-height:{_PREVIEW_FRAME_MIN_HEIGHT}px;"
        f'display:flex;align-items:center;justify-content:center;'
        f'gap:6px;color:#4b5563;font-size:14px;">'
        f'<span style="font-size:18px;">{icon}</span>{text}</div>'
    )


def _packaging_rhythm_dots_html(preset) -> str:
    """用圆点数量示意节奏快慢：4 点=快、3 点=中、2 点=慢。"""
    dots = {"fast": 4, "medium": 3, "slow": 2}.get(preset.rhythm_key, 3)
    return "".join(
        f'<i style="display:inline-block;width:12px;height:5px;border-radius:3px;'
        f'background:{preset.accent};opacity:{0.95 - index * 0.18:.2f};"></i>'
        for index in range(dots)
    )


@st.cache_data(show_spinner=False)
def _template_cover_data_uri(cover_file: str, stamp: float) -> str:
    """模板真封面（resource/template_covers/，参考片抽帧）→ base64 data URI。

    文件缺失/不可读返回空串，卡片回落样式占位块——半成品包缺封面只是不好看，
    不能白屏（打包半更新先例）。stamp 是文件 mtime，只为缓存失效用。
    """
    cover_file = str(cover_file or "").strip()
    if not cover_file:
        return ""
    path = os.path.join(root_dir, "resource", "template_covers", cover_file)
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError:
        return ""
    suffix = os.path.splitext(cover_file)[1].lstrip(".").lower() or "jpg"
    return f"data:image/{'jpeg' if suffix in ('jpg', 'jpeg') else suffix};base64,{base64.b64encode(raw).decode('ascii')}"


def _packaging_cover_uri(preset) -> str:
    """按 preset.cover_file 取真封面；无封面/文件丢失回落空串。"""
    cover_file = str(getattr(preset, "cover_file", "") or "").strip()
    if not cover_file:
        return ""
    path = os.path.join(root_dir, "resource", "template_covers", cover_file)
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return ""
    return _template_cover_data_uri(cover_file, stamp)


def _packaging_preview_html(preset) -> str:
    """包装卡片缩略图：优先参考片真封面（客户看到的封面=做出来的样子），
    无封面按模板真实字幕样式渲染示意条。"""
    cover_uri = _packaging_cover_uri(preset)
    if cover_uri:
        return (
            f'<img src="{cover_uri}" alt="template-cover" style="width:100%;display:block;'
            f"border-radius:10px;min-height:{_PREVIEW_FRAME_MIN_HEIGHT}px;"
            f'object-fit:cover;" />'
        )
    subtitle = output_templates.get_subtitle_template(preset.subtitle_template)
    params = subtitle.params
    fore = str(params.get("text_fore_color") or "#FFFFFF")
    raw_background = params.get("text_background_color", False)
    if isinstance(raw_background, str) and raw_background:
        background = raw_background
    elif raw_background:
        background = "rgba(255,255,255,.92)"
    else:
        background = "transparent"
    stroke_width = float(params.get("stroke_width") or 0)
    stroke = str(params.get("stroke_color") or "#000000")
    border = (
        f"1.5px solid {stroke}" if stroke_width > 0 and background == "transparent" else "none"
    )
    return (
        f'<div style="background:linear-gradient(135deg,{preset.accent}1F,{preset.accent}0A);'
        f"border-radius:10px;min-height:{_PREVIEW_FRAME_MIN_HEIGHT}px;"
        f'display:flex;flex-direction:column;align-items:center;justify-content:center;'
        f'gap:6px;">'
        f'<span style="font-size:20px;line-height:1;">{preset.icon}</span>'
        f'<span style="font-size:12px;font-weight:700;padding:2px 8px;'
        f"border-radius:4px;background:{background};color:{fore};border:{border};"
        f'box-shadow:0 1px 3px rgba(0,0,0,.08);">Aa</span>'
        f'<span style="display:flex;gap:3px;">{_packaging_rhythm_dots_html(preset)}</span>'
        f"</div>"
    )


def _select_packaging_template(template_id: str):
    """卡片选择包装模板：写会话/配置，并把字幕预设同步成模板自带的样式。

    同步字幕预设是为了让「字幕样式」下拉与包装保持一致——否则用户选了
    综艺包装、字幕却还停在经典样式，出片效果与卡片预览不符。选「智能推荐」
    时反把字幕交还给自动匹配。
    """
    template_id = str(template_id or "").strip().lower()
    st.session_state["packaging_template"] = template_id
    _set_runtime_config("ui", "packaging_template", template_id)
    if template_id == packaging_templates.PACKAGING_ID_AUTO:
        _select_subtitle_template("auto")
        return
    if template_id in packaging_templates.PACKAGING_TEMPLATES:
        preset = packaging_templates.PACKAGING_TEMPLATES[template_id]
        _select_subtitle_template(preset.subtitle_template)


def _current_packaging_template() -> str:
    current = str(
        st.session_state.get("packaging_template")
        or config.ui.get("packaging_template")
        or packaging_templates.PACKAGING_ID_AUTO
    ).strip().lower()
    if not packaging_templates.is_valid_packaging_id(current):
        return packaging_templates.PACKAGING_ID_AUTO
    return current


def _packaging_option_label(template_id: str) -> str:
    """包装选项文案：智能推荐 + 七套预设（带图标）。"""
    if template_id == packaging_templates.PACKAGING_ID_AUTO:
        return tr("Packaging Auto")
    preset = packaging_templates.PACKAGING_TEMPLATES.get(template_id)
    if preset is None:
        return str(template_id)
    return f"{preset.icon} {tr(preset.name_key)}"


from app.services import prompt_director, style_packs


def _current_style_pack() -> str:
    """当前风格包 id（未知/空值回落默认）。"""
    return style_packs.get_style_pack(st.session_state.get("style_pack_id")).id


def _select_style_pack(pack_id: str) -> None:
    """风格包点选回调：锚点在任务层进每一个镜头提示词。"""
    st.session_state["style_pack_id"] = pack_id


def _render_style_pack_picker() -> None:
    """风格包卡（AI 生成档的第③步，v3 点卡即选中）。

    全 AI 广告的画面风格从模板转移到提示词：选风格包 = 选灌进每个镜头
    提示词的风格锚点（PRD 4.2.2）。
    """
    current = _current_style_pack()
    columns = st.columns(4, gap="small")
    for index, pack_id in enumerate(style_packs.style_pack_option_ids()):
        pack = style_packs.get_style_pack(pack_id)
        selected = pack_id == current
        with columns[index % 4]:
            with st.container(border=True, key=f"quick_style_pack_card_{pack_id}"):
                state_class = "inzir-tpl-on" if selected else ""
                check = (
                    '<span class="inzir-mat-check on">✓</span>' if selected else ""
                )
                st.markdown(
                    f'<div class="inzir-tpl-wrap {state_class}">'
                    f'{_special_card_preview_html("🎬", tr(pack.name_key))}{check}</div>',
                    unsafe_allow_html=True,
                )
                st.button(
                    " ",
                    key=f"quick_style_pack_hit_{pack_id}",
                    on_click=_select_style_pack,
                    args=(pack_id,),
                )
                st.caption(("✅ " if selected else "") + tr(pack.name_key))
    st.caption(tr(style_packs.get_style_pack(current).desc_key))


def _render_quick_ai_quote() -> None:
    """出片前报价卡（AI 生成档）：镜头数 × 约秒数 = 画面用量，按用量计费。"""
    source = _configured_ai_video_source()
    if not source:
        st.warning(tr("Wizard AI Provider Missing"))
        return
    script_text = _current_quick_prefill_script() or str(
        st.session_state.get("quick_create_subject") or ""
    )
    sentences = prompt_director.split_sentences(script_text) or [script_text]
    shot_count = max(1, len(sentences))
    per_shot = max(
        prompt_director.DEFAULT_CLIP_BOUNDS[0],
        min(
            prompt_director.DEFAULT_CLIP_BOUNDS[1],
            int(
                sum(prompt_director.estimate_seconds(s) for s in sentences) / shot_count
            )
            or 5,
        ),
    )
    total = shot_count * per_shot
    st.markdown(
        f'<div class="inzir-wiz-rows"><div class="inzir-wiz-row">'
        f'<span class="inzir-wiz-row-k">{tr("Wizard Quote Title")}</span>'
        f'<span class="inzir-wiz-row-v">'
        f'{tr("Wizard Quote Detail").format(shots=shot_count, seconds=per_shot, total=total, provider=source)}'
        f"</span></div></div>",
        unsafe_allow_html=True,
    )
    st.caption(tr("Wizard Quote Billing Note"))


def _render_quick_packaging_picker() -> None:
    """一键模式的「画面包装」选择区。

    一键模式默认按内容智能匹配（用户零选择也能出片），但"能不能自己挑"
    是另一回事：这里把同一份包装选择开放出来，选了就覆盖自动匹配；选回
    「智能推荐」则重新交还给内容分析。卡片呈现（与精细模式同一套预览），
    但用独立的 widget key 前缀——两种模式面板同屏渲染，共用 key 会撞。
    """
    options = packaging_templates.packaging_option_ids()
    current = _current_packaging_template()
    if current not in options:
        current = packaging_templates.PACKAGING_ID_AUTO
    columns = st.columns(4, gap="small")
    for index, template_id in enumerate(options):
        with columns[index % 4]:
            if template_id == packaging_templates.PACKAGING_ID_AUTO:
                preview = _special_card_preview_html("✨", tr("Packaging Auto"))
                name = tr("Packaging Auto")
            else:
                preset = packaging_templates.PACKAGING_TEMPLATES[template_id]
                preview = _packaging_preview_html(preset)
                name = tr(preset.name_key)
            with st.container(border=True, key=f"quick_packaging_card_{template_id}"):
                selected = template_id == current
                state_class = "inzir-tpl-on" if selected else ""
                tpl_check = '<span class="inzir-mat-check on">✓</span>' if selected else ""
                st.markdown(
                    f'<div class="inzir-tpl-wrap {state_class}">{preview}{tpl_check}</div>',
                    unsafe_allow_html=True,
                )
                # 点整卡即选中（v3 原型）：透明覆盖按钮盖在预览上，选中态由
                # ✅ 标注 + 预览蓝框给出，不再每卡一个「使用这个」按钮。
                st.button(
                    " ",
                    key=f"quick_packaging_hit_{template_id}",
                    on_click=_select_packaging_template,
                    args=(template_id,),
                )
                st.caption(("✅ " if selected else "") + name)
    if current != packaging_templates.PACKAGING_ID_AUTO:
        preset = packaging_templates.PACKAGING_TEMPLATES[current]
        st.caption(tr(preset.desc_key))
    else:
        subject = str(st.session_state.get("quick_create_subject") or "").strip()
        if subject:
            recommended = packaging_templates.get_packaging_template(
                packaging_templates.recommend_packaging_template(subject=subject)
            )
            st.caption(
                tr("Packaging Auto Matched").format(
                    template=tr(recommended.name_key)
                )
            )


def _render_packaging_gallery():
    """「画面包装」卡片画廊：一键套用整套成片效果（剪辑+字幕+节奏+配乐）。"""
    options = packaging_templates.packaging_option_ids()
    current = _current_packaging_template()
    columns = st.columns(4)
    for index, template_id in enumerate(options):
        with columns[index % 4]:
            if template_id == packaging_templates.PACKAGING_ID_AUTO:
                preview = _special_card_preview_html("✨", tr("Packaging Auto"))
                name = tr("Packaging Auto")
            else:
                preset = packaging_templates.PACKAGING_TEMPLATES[template_id]
                preview = _packaging_preview_html(preset)
                name = tr(preset.name_key)
            with st.container(border=True):
                st.markdown(preview, unsafe_allow_html=True)
                st.caption(("✅ " if template_id == current else "") + name)
                st.button(
                    tr("Style Card Selected")
                    if template_id == current
                    else tr("Style Card Use"),
                    key=f"packaging_card_{template_id}",
                    use_container_width=True,
                    type="primary" if template_id == current else "secondary",
                    on_click=_select_packaging_template,
                    args=(template_id,),
                )
    if current != packaging_templates.PACKAGING_ID_AUTO:
        preset = packaging_templates.PACKAGING_TEMPLATES[current]
        st.caption(tr(preset.desc_key))
    else:
        # R3：auto 不是黑盒——展示按当前主题/文案实际会命中的模板，
        # 用户在精细模式里也能预判一键包装的选择。内容为空时不显示，
        # 避免给空主题挂一条无意义的推荐。
        subject = str(st.session_state.get("video_subject") or "").strip()
        script = str(st.session_state.get("video_script") or "").strip()
        if subject or script:
            recommended = packaging_templates.recommend_packaging_template(
                script=script, subject=subject
            )
            recommended_preset = packaging_templates.get_packaging_template(
                recommended
            )
            st.caption(
                tr("Packaging Auto Matched").format(
                    template=tr(recommended_preset.name_key)
                )
            )


def _subtitle_preview_html(template) -> str:
    """字幕模板卡片预览：按模板真实参数渲染一条字幕示意（颜色/描边/底框/强调）。"""
    params = template.params
    fore = str(params.get("text_fore_color") or "#FFFFFF")
    raw_background = params.get("text_background_color", False)
    if isinstance(raw_background, str) and raw_background:
        background = raw_background
    elif raw_background:
        background = "rgba(255,255,255,.92)"
    else:
        background = "transparent"
    stroke_width = float(params.get("stroke_width") or 0)
    stroke = str(params.get("stroke_color") or "#000000")
    border = (
        f"1.5px solid {stroke}"
        if stroke_width > 0 and background == "transparent"
        else "none"
    )
    radius = "999px" if params.get("rounded_subtitle_background") else "6px"
    font_size = 14
    highlight_color = str(params.get("subtitle_highlight_color") or "")
    highlight_style = str(params.get("subtitle_highlight_style") or "")
    # 窄卡片（半宽栏里三列）放不下长句，样字固定五个字，关键词「画面」带强调。
    if highlight_color and highlight_style == "block":
        sample = (
            f'<span style="background:{highlight_color};color:'
            f'{params.get("subtitle_keyword_color") or fore};padding:0 3px;'
            f'border-radius:3px;">画面</span>会说话'
        )
    elif highlight_color and highlight_style == "marker":
        sample = (
            f'<span style="background:linear-gradient(transparent 55%,'
            f"{highlight_color} 55%,{highlight_color} 90%,transparent 90%);"
            f'">画面</span>会说话'
        )
    else:
        sample = "画面会说话"
    return (
        f'<div style="background:linear-gradient(135deg,#3b4654,#1d2530);'
        f"border-radius:10px;min-height:{_PREVIEW_FRAME_MIN_HEIGHT}px;"
        f'display:flex;align-items:center;justify-content:center;padding:0 8px;">'
        f'<span style="display:inline-flex;align-items:center;white-space:nowrap;'
        f"font-size:{font_size}px;font-weight:700;color:{fore};"
        f"background:{background};border:{border};border-radius:{radius};"
        f'padding:3px 9px;">{sample}</span></div>'
    )


def _select_subtitle_preset_card(preset_id: str) -> None:
    """字幕预设卡片回调：与旧预设下拉同一套落地逻辑。"""
    if preset_id == "custom":
        _set_runtime_config("ui", "subtitle_template", "custom")
        st.session_state[localized_widget_key("subtitle_template")] = "custom"
        return
    if preset_id == "auto" or preset_id in output_templates.SUBTITLE_TEMPLATES:
        _select_subtitle_template(preset_id)


def _render_subtitle_preset_cards(disabled: bool) -> None:
    """字幕样式预设卡片：每张卡用模板真实参数渲染字幕条，所见即所得。"""
    current = _current_subtitle_preset()
    columns = st.columns(3, gap="small")
    for index, preset_id in enumerate(SUBTITLE_PRESET_OPTIONS):
        with columns[index % 3]:
            if preset_id == "auto":
                preview = _special_card_preview_html("✨", tr("Subtitle Template Auto"))
                name = tr("Subtitle Template Auto")
            elif preset_id == "custom":
                preview = _special_card_preview_html("🎛️", tr("Subtitle Preset Custom"))
                name = tr("Subtitle Preset Custom")
            else:
                template = output_templates.get_subtitle_template(preset_id)
                preview = _subtitle_preview_html(template)
                name = tr(template.name_key)
            with st.container(border=True, key=f"subtitle_preset_card_{preset_id}"):
                st.markdown(preview, unsafe_allow_html=True)
                st.caption(("✅ " if preset_id == current else "") + name)
                st.button(
                    tr("Style Card Selected")
                    if preset_id == current
                    else tr("Style Card Use"),
                    key=f"subtitle_preset_use_{preset_id}",
                    type="primary" if preset_id == current else "secondary",
                    on_click=_select_subtitle_preset_card,
                    args=(preset_id,),
                    disabled=disabled,
                    use_container_width=True,
                )


def _select_subtitle_template(template_id: str):
    """应用字幕模板：写会话/配置并立即同步字幕控件。"""
    widget_key = localized_widget_key("subtitle_template")
    st.session_state[widget_key] = template_id
    _set_runtime_config("ui", "subtitle_template", template_id)
    if template_id != "auto":
        _apply_subtitle_template()
    # 预设卡片每轮直接读 ui.subtitle_template 配置，切换后立即正确高亮。


def _select_cover_title_style(style_id: str):
    """卡片选择封面标题样式：写会话/配置；auto 交给智能模板包决策。"""
    st.session_state["cover_title_style"] = style_id
    _set_runtime_config("ui", "cover_title_style", style_id)


def _cover_title_default_lines() -> str:
    """封面标题默认文字：取视频主题第一行，超长截断。"""
    subject = str(st.session_state.get("video_subject") or "").strip()
    if not subject:
        return ""
    return subject.splitlines()[0].strip()[:14]


def _render_cover_title_style_cards():
    """封面标题样式卡片：暴露文字模板引擎（剪映风格标题条）。"""
    options = ["auto", "none", *text_templates.TEXT_TEMPLATES.keys()]
    current = str(
        st.session_state.get("cover_title_style")
        or config.ui.get("cover_title_style")
        or "auto"
    )
    if current not in options:
        current = "auto"

    sample_text = tr("Cover Card Sample Text")
    columns = st.columns(4)
    for index, style_id in enumerate(options):
        with columns[index % 4]:
            if style_id == "auto":
                preview = _special_card_preview_html("✨", tr("Cover Title Style Auto"))
                name = tr("Cover Title Style Auto")
            elif style_id == "none":
                preview = _special_card_preview_html("🚫", tr("Cover Title Style None"))
                name = tr("Cover Title Style None")
            else:
                template = text_templates.TEXT_TEMPLATES[style_id]
                preview = _cover_preview_html(template, sample_text)
                name = tr(template.name_key)
            with st.container(border=True):
                st.markdown(preview, unsafe_allow_html=True)
                st.caption(("✅ " if style_id == current else "") + name)
                st.button(
                    tr("Style Card Selected")
                    if style_id == current
                    else tr("Style Card Use"),
                    key=f"cover_card_{style_id}",
                    use_container_width=True,
                    type="primary" if style_id == current else "secondary",
                    on_click=_select_cover_title_style,
                    args=(style_id,),
                )

    # 选了具体样式后可改标题文字；默认取视频主题第一行。
    if current not in ("auto", "none"):
        if st.session_state.get("cover_title_lines_input") is None:
            st.session_state["cover_title_lines_input"] = _cover_title_default_lines()
        st.text_area(
            tr("Cover Title Lines"),
            key="cover_title_lines_input",
            height=68,
            help=tr("Cover Title Lines Help"),
        )


def _apply_subtitle_template():
    """把字幕模板写入现有字幕控件；仅在用户主动切换时应用推荐值。"""
    template = output_templates.get_subtitle_template(
        st.session_state.get(localized_widget_key("subtitle_template"))
    )
    values = template.params
    st.session_state["subtitle_enabled_checkbox"] = values.get(
        "subtitle_enabled", True
    )
    _set_stable_widget_value("font_name_select", values.get("font_name"))
    _set_stable_widget_value(
        "subtitle_position_select", values.get("subtitle_position")
    )
    _set_stable_widget_value(
        "subtitle_display_mode_select", values.get("subtitle_display_mode")
    )
    _set_stable_widget_value(
        "subtitle_animation_select", values.get("subtitle_animation")
    )
    st.session_state["font_color_picker"] = values.get("text_fore_color")
    st.session_state["font_size_slider"] = values.get("font_size")
    st.session_state["stroke_color_picker"] = values.get("stroke_color")
    st.session_state["stroke_width_slider"] = values.get("stroke_width")
    background_color = values.get("text_background_color")
    st.session_state["subtitle_background_enabled_checkbox"] = bool(background_color)
    st.session_state["subtitle_background_color_picker"] = (
        background_color if isinstance(background_color, str) else "#000000"
    )
    st.session_state["rounded_subtitle_background_checkbox"] = values.get(
        "rounded_subtitle_background", False
    )
    # 同步会持久化的 UI 选项，刷新页面后仍保持模板选择。
    config_values = {
        "subtitle_enabled": values.get("subtitle_enabled", True),
        "font_name": values.get("font_name"),
        "subtitle_position": values.get("subtitle_position"),
        "subtitle_display_mode": values.get("subtitle_display_mode"),
        "subtitle_animation": values.get("subtitle_animation"),
        "text_fore_color": values.get("text_fore_color"),
        "font_size": values.get("font_size"),
        "stroke_color": values.get("stroke_color"),
        "stroke_width": values.get("stroke_width"),
        "subtitle_background_enabled": bool(background_color),
        "subtitle_background_color": (
            background_color if isinstance(background_color, str) else "#000000"
        ),
        "rounded_subtitle_background": values.get(
            "rounded_subtitle_background", False
        ),
        "subtitle_highlight_style": values.get("subtitle_highlight_style"),
        "subtitle_keyword_color": values.get("subtitle_keyword_color"),
        "subtitle_highlight_color": values.get("subtitle_highlight_color"),
    }
    for config_key, config_value in config_values.items():
        if config_value is not None:
            _set_runtime_config("ui", config_key, config_value)


def _apply_voice_template():
    """把配音风格写入配音控件（音色/语速/音量），仅在用户主动切换时调用。"""
    template = output_templates.get_voice_template(
        st.session_state.get(localized_widget_key("voice_template"))
    )
    _set_stable_widget_value("voice_mode_control", VOICE_MODE_TTS)
    _set_stable_widget_value("tts_server_select", template.tts_server)
    _set_stable_widget_value(
        f"speech_synthesis_select_{template.tts_server}", template.voice_name
    )
    _set_stable_widget_value("voice_volume_select", template.voice_volume)
    _set_stable_widget_value("voice_rate_select", template.voice_rate)


def _render_advanced_script_settings(params):
    """渲染模型与提示词等专业文案参数。"""
    st.markdown(tr("Advanced Script Settings"))
    script_backend_options = ["local", "loomloom"]
    script_backend_labels = {
        "local": tr("Local LLM Script Generation"),
        "loomloom": tr("Shengsuan Cloud Batch Script Generation"),
    }
    script_backend_widget_key = localized_widget_key(
        "script_generation_backend_select"
    )
    current_script_backend = st.session_state.get(
        script_backend_widget_key,
        _effective_script_generation_backend(),
    )
    script_generation_backend = stable_selectbox(
        tr("Script Generation Method"),
        options=script_backend_options,
        default_value=_effective_script_generation_backend(),
        key="script_generation_backend_select",
        format_func=lambda value: script_backend_labels[value],
        help=_script_generation_method_help(current_script_backend),
    )
    _set_runtime_config("app", "script_generation_backend", script_generation_backend)

    params.paragraph_number = st.slider(
        tr("Script Paragraph Number"),
        min_value=llm.MIN_SCRIPT_PARAGRAPH_NUMBER,
        max_value=llm.MAX_SCRIPT_PARAGRAPH_NUMBER,
        key="paragraph_number_input",
    )
    _set_runtime_config("ui", "paragraph_number", params.paragraph_number)
    params.video_script_prompt = st.text_area(
        tr("Custom Script Requirements"),
        height=100,
        max_chars=llm.MAX_SCRIPT_PROMPT_LENGTH,
        placeholder=tr("Custom Script Requirements Placeholder"),
        key="video_script_prompt",
    ).strip()
    _set_runtime_config("ui", "video_script_prompt", params.video_script_prompt)

    system_prompt = st.text_area(
        tr("Custom System Prompt"),
        height=240,
        max_chars=llm.MAX_SCRIPT_SYSTEM_PROMPT_LENGTH,
        key="custom_system_prompt",
    ).strip()
    params.custom_system_prompt = (
        "" if system_prompt == llm.DEFAULT_SCRIPT_SYSTEM_PROMPT.strip() else system_prompt
    )
    _set_runtime_config("ui", "custom_system_prompt", params.custom_system_prompt)

    restore_prompt_col, preview_prompt_col = st.columns(2)
    if restore_prompt_col.button(
        tr("Restore Default System Prompt"),
        key="restore_default_system_prompt",
        icon=":material/restart_alt:",
        on_click=reset_script_system_prompt,
        use_container_width=True,
    ):
        st.toast(tr("Default System Prompt Restored"))
    if preview_prompt_col.button(
        tr("Preview Final Prompt"),
        key="preview_final_script_prompt",
        icon=":material/preview:",
        use_container_width=True,
    ):
        render_script_prompt_preview(
            llm.build_script_prompt(
                video_subject=params.video_subject,
                language=params.video_language,
                paragraph_number=params.paragraph_number,
                video_script_prompt=_effective_script_requirements(
                    params.video_script_prompt
                ),
                custom_system_prompt=params.custom_system_prompt,
            )
        )


TOTAL_CREATE_STEPS = 2


def _normalize_create_step(value) -> int:
    """把 create_step 归一化到两步流程（R2 前为五步）。

    旧值 1~4（选店铺/说内容/挑风格/看文案）全部属于 Step A，旧值 5
    （开始做）属于 Step B。历史会话或书签里的旧值在这里统一映射，避免
    两个卡片被同时隐藏。
    """
    try:
        raw = int(value or 1)
    except (TypeError, ValueError):
        raw = 1
    if raw >= 5:
        return 2
    if raw >= 3:
        return 1
    return min(max(raw, 1), TOTAL_CREATE_STEPS)


def _creation_step_card(step_index: int):
    """分步卡片容器：当前步骤展开，其余步骤 CSS 隐藏（DOM 保留，兼容回归测试）。"""
    current = _normalize_create_step(st.session_state.get("create_step"))
    state = "open" if step_index == current else "hidden"
    return st.container(key=f"create_step_card_{step_index}_{state}")


QUICK_CREATE_MAX_LOCAL_MATERIALS = 12

# 做视频页的两种模式：顶部 Tab 切换（默认一键自动剪辑）。
CREATE_MODE_QUICK = "quick"
CREATE_MODE_FINE = "fine"
CREATE_MODE_TAB_KEY = "create_mode_tabs"

_QUICK_CREATE_INDUSTRY_LABELS = {
    "general": "Industry General",
    "renovation": "Industry Renovation",
    "enterprise": "Industry Enterprise",
    "knowledge": "Industry Knowledge",
}

_QUICK_CREATE_STYLE_LABELS = {
    "professional": "Style Professional",
    "energetic": "Style Energetic",
    "warm": "Style Warm",
    "cinematic": "Style Cinematic",
}


def _quick_mode_stock_sources():
    """素材阶梯的第二级候选：全部已配置 Key 的免费库存源，按优先级排序。

    「换一批」在这些源之间轮换；付费的 AI 文生视频源永远不会自动出现
    （产品原则：付费 Provider 必须报价确认）。
    """
    sources = []
    for source, config_key in (
        ("pexels", "pexels_api_keys"),
        ("pixabay", "pixabay_api_keys"),
        ("coverr", "coverr_api_keys"),
    ):
        if config.app.get(config_key, ""):
            sources.append(source)
    return sources


def _quick_mode_stock_source():
    """素材阶梯的第二级：返回第一个已配置 Key 的免费库存素材源。

    本地素材库优先级在调用方处理；付费的 AI 文生视频源永远不会在快速
    通道里自动选择（产品原则：付费 Provider 必须报价确认）。
    """
    sources = _quick_mode_stock_sources()
    return sources[0] if sources else ""


def _quick_decision_rotation() -> int:
    """「换一批」的轮换序号：每次点击 +1，用于在候选之间轮转。"""
    try:
        return int(st.session_state.get("quick_decision_rotation") or 0)
    except (TypeError, ValueError):
        return 0


def _rotate_quick_choice(candidates, rotation):
    """按轮换序号取候选；序号为 0 时取首个（即自动推断出来的首选）。"""
    values = [str(value) for value in (candidates or []) if value]
    if not values:
        return ""
    try:
        index = int(rotation)
    except (TypeError, ValueError):
        index = 0
    return values[index % len(values)]


def _infer_quick_creation_style(subject: str) -> str:
    """快速通道的创作风格：主题文本驱动，会话级缓存 LLM 结果。

    关键词命中（零成本）直接返回；未命中时由大模型精判一次并按主题
    缓存（上限 32 条），同一主题反复 rerun 不会重复调用模型。主题为空
    时回落到用户在精细模式选过的风格。
    """
    text = str(subject or "").strip()
    if not text:
        return str(st.session_state.get("creation_style") or "professional")
    keyword_result = style_inference.infer_style_from_keywords(text)
    if keyword_result != style_inference.FALLBACK_STYLE_ID:
        return keyword_result
    cache = st.session_state.get("quick_style_inference_cache") or {}
    cached = cache.get(text)
    if isinstance(cached, str) and cached in style_inference.STYLE_IDS:
        return cached
    style_id = style_inference.classify_creation_style(text)
    if len(cache) > 32:
        cache = {}
    cache[text] = style_id
    st.session_state["quick_style_inference_cache"] = cache
    return style_id


def _quick_packaging_voice(packaging_id: str) -> str:
    """包装模板自带的配音腔调；非中文界面回落到该语言的免费默认音色。

    模板音色本身就是中文腔调选择（活力女声 / 沉稳男声…），直接套到
    其它语言会让英文、日文视频配上中文声音，因此这里按界面语言分流。
    """
    ui_language = str(st.session_state.get("ui_language", "") or "").lower()
    language_prefix = ui_language.split("-")[0] if ui_language else ""
    if language_prefix and language_prefix != "zh":
        return _default_free_voice_for_language()
    preset = packaging_templates.get_packaging_template(packaging_id)
    return output_templates.get_voice_template(preset.voice_template).voice_name


# 文生视频源 → 配置键（判断「已配置哪家」；顺序即 VIDEO_SOURCE_GROUPS 业务序）。
_AI_PROVIDER_CONFIG_KEYS = {
    "metaso_minimax": "metaso_minimax_api_key",
    "ofox": "ofox_api_key",
    "loomloom": "loomloom_api_token",
    "volcengine_seedance": "volcengine_seedance_api_key",
    "wavespeed": "wavespeed_api_key",
    "muapi": "muapi_api_key",
}


def _configured_ai_video_source() -> str:
    """已配置密钥的文生视频源（业务顺序取第一个）；一个都没配返回空串。"""
    for source in VIDEO_SOURCE_GROUPS["ai_video"]:
        config_key = _AI_PROVIDER_CONFIG_KEYS.get(source)
        if config_key and str(config.app.get(config_key, "") or "").strip():
            return source
    return ""


def _quick_mode_decision(subject_override=None, script_override=""):
    """计算快速通道的自动决策（行业、风格、包装、声音、画幅、素材来源）。

    行业/风格关键词与已保存默认值全部离线可得；风格的主题精判与画幅的
    平台提示按会话缓存，避免卡片每次 rerun 都触发 LLM 调用。

    「换一批」通过会话里的轮换序号在同一组候选之间轮转：序号为 0 时
    全部取自动推断的首选，点击一次才偏离首选，且轮转范围始终是合理
    候选（风格四选一、包装七选一、已配置的免费库存源）。

    R3 决策源贯通：`subject_override` / `script_override` 供「改文案重做」
    闭环传入**被重做任务**的主题与修改后文案——此时决策随重做内容走，
    而不是一键输入框里可能已经换掉的旧主题。不传时行为与原先一致。
    """
    assets = _available_creation_assets()
    pickup = str(st.session_state.get("quick_material_pickup") or "")
    if pickup in ("ai", create_wizard.SOURCE_AI_GENERATE):
        # 「AI 自动配画面」/「AI 生成画面」：忽略已选素材，挑选保留不清空，
        # 切回「用我的素材」原样恢复。
        assets = []
    rotation = _quick_decision_rotation()

    profile = _selected_merchant_profile()
    profile_text = " ".join(
        part
        for part in (
            profile.name,
            getattr(profile, "industry", ""),
            getattr(profile, "main_business", ""),
        )
        if part
    ) if profile else ""
    industry_template = industry_inference.infer_industry_template(profile_text)

    # P2 智能决策：主题里有平台名/横竖屏信号时，画幅跟随建议。
    subject = str(
        subject_override
        if subject_override is not None
        else st.session_state.get("quick_create_subject")
        or ""
    ).strip()
    script = str(script_override or "").strip()
    aspect_hint = quick_publish.detect_aspect_hint(subject)
    if aspect_hint == "landscape":
        video_aspect = VideoAspect.landscape.value
    else:
        video_aspect = VideoAspect.portrait.value

    inferred_style = _infer_quick_creation_style(subject)
    style_candidates = [inferred_style] + [
        style_id
        for style_id in style_inference.STYLE_IDS
        if style_id != inferred_style
    ]

    # 智能包装：按内容自动匹配，首选排第一；「换一批」换的是整套包装
    # （字幕/配音/转场/节奏/配乐一起变），而不是只换一个标签。
    # 用户在下拉里显式挑过包装时以他的选择为准，不再参与轮换。
    explicit_packaging = _current_packaging_template()
    if explicit_packaging != packaging_templates.PACKAGING_ID_AUTO:
        packaging_template = explicit_packaging
    else:
        packaging_template = _rotate_quick_choice(
            packaging_templates.packaging_candidates(script=script, subject=subject),
            rotation,
        ) or packaging_templates.recommend_packaging_template(
            script=script, subject=subject
        )

    # 用户在音色页显式选过声音就尊重他的选择，不参与轮换。
    explicit_voice = str(st.session_state.get("voice_name") or "")
    if explicit_voice:
        voice_name = explicit_voice
    else:
        voice_name = _quick_packaging_voice(packaging_template)

    decision = {
        "industry_template": industry_template,
        "creation_style": _rotate_quick_choice(style_candidates, rotation)
        or inferred_style,
        "packaging_template": packaging_template,
        "packaging_name_key": packaging_templates.get_packaging_template(
            packaging_template
        ).name_key,
        "voice_name": voice_name,
        "video_aspect": video_aspect,
        "aspect_hint": aspect_hint,
        "platform_hint": quick_publish.detect_platform_hint(subject),
        "video_source": "local"
        if assets
        else (
            _configured_ai_video_source()
            if pickup == create_wizard.SOURCE_AI_GENERATE
            else _rotate_quick_choice(_quick_mode_stock_sources(), rotation)
        ),
        "local_asset_count": len(assets),
    }
    return decision


def _collect_generation_blockers(params, has_local_materials=False):
    """纯函数校验：返回阻止任务提交的本地化问题文案列表。

    覆盖快速通道会用到的校验项（必填、素材源 Key、本地素材为空、配乐
    服务 Key）。精细模式保留原有的逐条交互校验，行为不变。
    """
    blockers = []
    subject = str(params.video_subject or "").strip()
    script = str(params.video_script or "").strip()
    if not subject and not script:
        blockers.append(tr("Video Script and Subject Cannot Both Be Empty"))

    valid_sources = [
        "pexels",
        "pixabay",
        "coverr",
        "wavespeed",
        "volcengine_seedance",
        "ofox",
        "metaso_minimax",
        "muapi",
        "loomloom",
        "openai_image",
        "local",
    ]
    source = params.video_source or ""
    if source not in valid_sources:
        blockers.append(tr("Please Select a Valid Video Source"))
    if source == "pexels" and not config.app.get("pexels_api_keys", ""):
        blockers.append(tr("Please Enter the Pexels API Key"))
    if source == "pixabay" and not config.app.get("pixabay_api_keys", ""):
        blockers.append(tr("Please Enter the Pixabay API Key"))
    if source == "coverr" and not config.app.get("coverr_api_keys", ""):
        blockers.append(tr("Please Enter the Coverr API Key"))
    if source == "local" and not has_local_materials:
        blockers.append(tr("Please Upload Local Materials First"))

    if params.bgm_type == "sonilo" and bgm_service.should_use_bgm(
        params.bgm_type, params.bgm_volume
    ) and not sonilo_service.is_enabled():
        blockers.append(tr("Sonilo API Key Required"))
    if params.bgm_type == "elevenlabs" and bgm_service.should_use_bgm(
        params.bgm_type, params.bgm_volume
    ) and not elevenlabs_music_service.is_enabled():
        blockers.append(tr("ElevenLabs API Key Required"))

    # 配音引擎预检：VoxCPM 没配好 Key/模型 ID 就提前拦下，给可操作提示，
    # 而不是让任务跑到配音阶段才失败（写文案、下素材的钱都白花）。
    if voice.is_voxcpm_voice(params.voice_name or "") and not (
        voice.is_voxcpm_configured()
    ):
        blockers.append(tr("VoxCPM Not Configured Blocker"))
    return blockers


def _degrade_quick_local_source(params, local_materials) -> str:
    """素材源智能降级：本地素材在提交瞬间为空时改用已配置的免费库存源。

    返回降级到的源 ID（未降级返回空串）并就地修改 params。付费的 AI
    文生视频源永远不会被自动降级选择（产品原则：报价确认）。
    """
    if getattr(params, "video_source", "") != "local" or local_materials:
        return ""
    fallback_source = _quick_mode_stock_source()
    if not fallback_source:
        return ""
    params.video_source = fallback_source
    params.video_materials = []
    return fallback_source


def _submit_quick_generation(subject, decision, script="", overrides=None):
    """提交快速通道任务：返回 (task_id, blockers)。

    video_script 留空时由任务管线自动生成，并执行精写第二遍（去 AI 化
    逐字稿）。所有默认值在这里一次配齐，用户侧零确认。
    ``overrides``（轻反馈重做用）在全部自动决策落定后按字段覆盖 params，
    单项调整优先于整套自动决策。
    """
    params = VideoParams(video_subject=subject)
    params.polish_script = not script.strip()
    # P3 合规微调：提交前对文案做违禁词预检（用户编辑过/重做的文案才会
    # 走到这里）；默认自动改写保持口播节奏，改写详情进会话供结果区展示。
    compliance_changes: list[dict] = []
    if script.strip():
        script, compliance_changes = script_compliance.auto_rewrite(script)
    params.video_script = script
    params.video_language = str(st.session_state.get("video_language") or "")
    # 版本数：第④步「想做几个版本？」的选择（1 或 3，批量失败隔离由管线负责）。
    params.video_count = int(st.session_state.get("quick_video_count") or 1)
    params.video_aspect = decision.get("video_aspect") or VideoAspect.portrait.value
    params.voice_name = decision.get("voice_name") or ""
    params.subtitle_enabled = True
    params.bgm_type = "random"
    # 智能混剪：按文案顺序匹配素材，画面跟得上内容。
    params.match_materials_to_script = True
    params.video_source = decision.get("video_source") or "pexels"
    params.paragraph_number = int(
        st.session_state.get("paragraph_number_input") or 1
    )
    params.video_script_prompt = str(
        st.session_state.get("video_script_prompt", "")
    ).strip()
    # 口气预设真正进提示词：选「实在老板」就生成直来直去报实价的文案。
    tone_fragment = _quick_tone_prompt()
    if tone_fragment:
        params.video_script_prompt = " ".join(
            part for part in (params.video_script_prompt, tone_fragment) if part
        ).strip()
    # 一键追爆款：同行爆款参照只影响文案生成（学手法不抄内容）。
    # 长度由输入框 max_chars 与 VideoParams.max_length 双重约束。
    params.viral_reference = str(
        st.session_state.get("viral_reference_input", "")
    ).strip()
    # 剪辑指导方案（内部合同，用户永远看不到 JSON）：随任务落盘由引擎执行；
    # 文案以确认页改后的内容为准，方案句子同步（角色/画面指导按序对位）。
    plan_data = st.session_state.get("quick_director_plan") or {}
    if plan_data:
        plan = director.DirectorPlan.from_dict(dict(plan_data))
        if script.strip():
            plan = director.sync_plan_sentences(plan, script)
        params.director_plan = plan.to_dict()
        rebuilt = director.plan_to_script(plan).strip()
        if rebuilt:
            # 停顿记号从方案回注：确认区看的是干净稿，TTS 要的是带节奏稿。
            params.video_script = rebuilt
        if plan.title_text:
            params.title_lines = [plan.title_text]
            # 标题窗口参数化（P2）：方案说几秒到几秒就几秒到几秒。
            window = max(
                1.0, float(plan.title_end_sec) - float(plan.title_start_sec)
            )
            params.title_display_seconds = window
            params.title_start_sec = float(plan.title_start_sec or 0.0)
        if plan.title_style_id:
            params.title_style = plan.title_style_id

    selected_profile = _selected_merchant_profile()
    # 全 AI 广告（PRD 4.2.2）：风格包锚点进镜头提示词（任务层 prompt_director
    # 解析）；「只补缺的镜头」勾选随参传递（引擎语义 P0-c）。
    params.style_pack_id = str(st.session_state.get("style_pack_id") or "") or None
    params.ai_fill_missing = bool(st.session_state.get("quick_ai_fill_missing"))
    params.merchant_profile_id = selected_profile.id if selected_profile else None
    params.industry_template = decision.get("industry_template") or "general"
    params.creation_style = decision.get("creation_style") or "professional"
    # 一键通道的包装全部交给智能匹配：字幕样式由包装模板带回，
    # 因此这里显式置为 auto，避免精细模式里选过的样式串到这条路径上。
    params.subtitle_template = "auto"
    params.voice_template = str(
        st.session_state.get(localized_widget_key("voice_template"))
        or output_templates.DEFAULT_VOICE_TEMPLATE_ID
    )
    # 智能包装：剪辑风格 + 字幕样式 + 镜头节奏 + 配乐一次配齐。
    params.packaging_template = str(
        decision.get("packaging_template") or packaging_templates.PACKAGING_ID_AUTO
    )
    # 封面标题默认交给智能模板包。
    params.cover_title_locked = False

    # 轻反馈 overrides：全部自动决策落定后按字段覆盖（单项调整优先）。
    if overrides:
        for field, value in overrides.items():
            if hasattr(params, field) and value is not None:
                setattr(params, field, value)

    local_materials = []
    if params.video_source == "local":
        # 四步流程第一步：用户挑过素材就只用挑的（挑了什么用什么）；
        # 没挑过才维持原行为——素材库全部素材自动用。落参逻辑在服务层
        # collect_selected_local_materials，WebUI 与测试共用。
        selected_paths = _selected_creation_asset_paths()
        if selected_paths:
            local_materials = tm.collect_selected_local_materials(
                selected_paths, QUICK_CREATE_MAX_LOCAL_MATERIALS
            )
        else:
            local_materials = [
                MaterialInfo(provider="local", url=asset.file_path)
                for asset in _available_creation_assets()[
                    :QUICK_CREATE_MAX_LOCAL_MATERIALS
                ]
            ]
        params.video_materials = local_materials

    # P2 素材源智能降级：决策时本地素材库有货、提交瞬间被清空时，
    # 自动改用已配置的免费库存源，而不是把任务卡在"请先上传素材"。
    degraded_to_source = _degrade_quick_local_source(params, local_materials)
    if degraded_to_source:
        logger.info(
            "quick create degraded local materials to stock source: "
            f"{degraded_to_source}"
        )
    # 降级信息经会话标记带给提交点，由 _toast_quick_submission_feedback 提示。
    st.session_state["quick_create_source_degraded"] = degraded_to_source

    blockers = _collect_generation_blockers(
        params, has_local_materials=bool(local_materials)
    )
    if blockers:
        return "", blockers

    task_id = str(uuid4())
    # 合规微调详情挂到本任务：结果区文案框下角标展示，可还原原文重做。
    if compliance_changes:
        st.session_state[f"compliance_changes_{task_id}"] = compliance_changes
    _add_active_generation_task(task_id, subject=subject or task_id)
    try:
        webui_task.submit_generation(
            task_id=task_id,
            params=params,
            capture_logs=not config.ui.get("hide_log", False),
        )
    except Exception:
        _remove_active_generation_task(task_id)
        logger.exception(f"quick create submission failed: task_id={task_id}")
        return "", [tr("Video Generation Failed")]

    st.session_state["current_generation_task_id"] = task_id
    if compliance_changes:
        st.session_state["pending_compliance_toast_count"] = len(compliance_changes)
    logger.info(f"quick create task submitted: task_id={task_id}, subject={subject}")
    return task_id, []


_QUICK_DEGRADED_SOURCE_LABELS = ("pexels", "pixabay", "coverr")


def _toast_quick_submission_feedback():
    """快速通道提交成功后的补充提示（素材源降级 / 合规微调说明）。"""
    compliance_count = int(
        st.session_state.pop("pending_compliance_toast_count", 0) or 0
    )
    if compliance_count > 0:
        st.toast(
            tr("Compliance Auto Adjusted").format(count=compliance_count),
            icon=":material/verified:",
        )
    degraded_source = str(
        st.session_state.pop("quick_create_source_degraded", "") or ""
    )
    if degraded_source:
        label = (
            tr(degraded_source.capitalize())
            if degraded_source in _QUICK_DEGRADED_SOURCE_LABELS
            else degraded_source
        )
        st.toast(tr("Quick Create Source Degraded").format(source=label))


def _reroll_quick_decision() -> None:
    """「换一批」按钮回调：换一组自动决策。

    轮换序号 +1 让包装模板/风格/素材源在候选之间轮转（包装换的是整套
    成片效果：字幕、配音、转场、节奏、配乐一起变）；同时清掉当前主题的
    风格精判缓存，让大模型有机会给出不同判断（无模型时立即回落关键词，
    零成本）。必须作为 on_click 回调执行：它要在下一次页面脚本运行前
    改会话状态。
    """
    subject = str(st.session_state.get("quick_create_subject") or "").strip()
    if subject:
        cache = dict(st.session_state.get("quick_style_inference_cache") or {})
        if cache.pop(subject, None) is not None:
            st.session_state["quick_style_inference_cache"] = cache
    rotation = _quick_decision_rotation() + 1
    st.session_state["quick_decision_rotation"] = rotation
    logger.info(f"quick create decision rerolled: rotation={rotation}")


def _switch_quick_card_to_fine_mode(subject: str) -> None:
    """「调整」按钮回调：把这一句话带进精细模式并切到精细模式 Tab。

    以回调形式执行（而不是在按钮分支里直接写状态）：Tab 控件的会话键
    在本轮脚本里已经实例化过，回调在脚本重跑前运行，写状态才合法。
    """
    text = str(subject or "").strip()
    if text:
        st.session_state["video_subject"] = text
    # 一键追爆款带来的文案同步带进精细模式：Step A 文案区直接就位。
    prefill_script = _current_quick_prefill_script()
    if prefill_script:
        st.session_state["video_script"] = prefill_script
    st.session_state["create_step"] = 1
    # 模式状态改存普通会话键（页顶模式页签已随 v3 移除）：写入不经控件机制，
    # 回调里随时可写，不踩「控件键本轮已实例化」的坑。
    st.session_state["create_mode"] = CREATE_MODE_FINE


def _switch_fine_to_quick() -> None:
    """精细模式头部「返回一键剪辑」回调：回到四步向导，模式由出片按钮决定。"""
    st.session_state["create_mode"] = CREATE_MODE_QUICK


# 选材弹窗（一键第一步与精细模式 Step B 共用）：开窗时把当前已选快照成
# 「本次挑选草稿」，弹窗内点选只改草稿，点「确定」才落为正式选择。
MATERIAL_PICKER_OPEN_KEY = "material_picker_open"
MATERIAL_PICKER_DRAFT_KEY = "material_picker_draft_ids"


def _open_material_picker() -> None:
    """「添加素材」回调：打开弹窗，当前已选快照为挑选草稿。"""
    st.session_state[MATERIAL_PICKER_OPEN_KEY] = True
    st.session_state[MATERIAL_PICKER_DRAFT_KEY] = list(
        st.session_state.get("selected_local_asset_ids", [])
    )


def _dismiss_material_picker() -> None:
    """弹窗关闭（右上角 X 的 on_dismiss）：收 flag，草稿作废。"""
    st.session_state[MATERIAL_PICKER_OPEN_KEY] = False


def _apply_material_picker_confirm() -> None:
    """「确定」的状态写入：草稿按点选顺序落为正式选择并收 flag。"""
    st.session_state["selected_local_asset_ids"] = list(
        st.session_state.get(MATERIAL_PICKER_DRAFT_KEY, [])
    )
    st.session_state[MATERIAL_PICKER_OPEN_KEY] = False


def _toggle_material_picker_draft(asset_id: str) -> None:
    """弹窗内点素材卡：切换草稿选中状态。"""
    selected = list(st.session_state.get(MATERIAL_PICKER_DRAFT_KEY, []))
    if asset_id in selected:
        selected.remove(asset_id)
    else:
        selected.append(asset_id)
    st.session_state[MATERIAL_PICKER_DRAFT_KEY] = selected


def _clear_material_picker_draft() -> None:
    st.session_state[MATERIAL_PICKER_DRAFT_KEY] = []


def _remove_selected_material(asset_id: str) -> None:
    """主界面回显卡的移除回调：从正式选择里拿掉该素材。"""
    selected = [
        item_id
        for item_id in st.session_state.get("selected_local_asset_ids", [])
        if item_id != asset_id
    ]
    st.session_state["selected_local_asset_ids"] = selected


def _import_material_picker_upload(library, uploaded_files) -> int:
    """选材弹窗里上传的素材直接入素材库并加入挑选草稿：选完即生效。"""
    imported = 0
    draft = list(st.session_state.get(MATERIAL_PICKER_DRAFT_KEY, []))
    target_dir = utils.storage_dir("material_library", create=True)
    for uploaded_file in uploaded_files:
        try:
            file_path = _build_uploaded_file_path(
                uploaded_file,
                target_dir,
                LOCAL_MATERIAL_EXTENSIONS,
                "library",
            )
            with open(file_path, "wb") as output_file:
                output_file.write(uploaded_file.getbuffer())
            asset = library.add_local_asset(
                LocalAssetDraft(
                    name=uploaded_file.name,
                    file_path=file_path,
                    merchant_profile_id=getattr(
                        _selected_merchant_profile(), "id", None
                    ),
                    source_type="uploaded",
                )
            )
        except ValueError:
            logger.warning(f"quick material upload rejected: {uploaded_file.name}")
        else:
            draft.append(asset.id)
            imported += 1
    if imported:
        st.session_state[MATERIAL_PICKER_DRAFT_KEY] = draft
    return imported


def _ensure_material_picker_filter_state() -> None:
    """类型筛选单选的状态兜底（每轮无条件保证键存在且取值合法）。

    该单选只在选材弹窗打开时才渲染；AppTest 的元素树会把上一轮的残留节点
    留在树里，一旦状态键缺失，``get_widget_states`` 就 KeyError 打崩整轮
    （实测踩坑）。这里在弹窗挂载前播种/归一化状态：既是控件初值，也让残留
    节点能安全解析；语言切换后旧值不合法时自动回默认。
    """
    options = {
        tr("All Material Types"),
        tr("Video Materials"),
        tr("Image Materials"),
    }
    value = st.session_state.get("material_picker_filter")
    if value not in options:
        st.session_state["material_picker_filter"] = tr("All Material Types")


@st.dialog(tr("Material Picker Title"), width="large", on_dismiss=_dismiss_material_picker)
def _render_material_picker_dialog():
    """选材弹窗：上传入库 + 类型筛选 + 封面卡片多选草稿 + 确定/取消。

    主界面只留「添加素材」按钮和已选回显；挑选动作全部收进弹窗，
    点「确定」草稿落为正式选择并回显到主界面，取消/关闭则全部作废。

    用 flag 驱动的条件调用挂载（同作品预览弹窗先例）：按钮 on_click 回调
    置 flag，下一轮脚本据此调用本函数维持弹窗打开。
    """
    library = _get_local_library()
    st.caption(tr("Quick Material Picker Help"))

    # 上传即入库并自动加入挑选草稿（不与主界面其它 uploader 撞 key）。
    local_file_types = sorted(
        extension.removeprefix(".") for extension in LOCAL_MATERIAL_EXTENSIONS
    )
    uploaded_files = st.file_uploader(
        tr("Upload Local Files"),
        type=local_file_types + [file_type.upper() for file_type in local_file_types],
        accept_multiple_files=True,
        key="material_picker_uploader",
    )
    if uploaded_files:
        imported = _import_material_picker_upload(library, uploaded_files)
        if imported:
            st.toast(tr("Quick Materials Picked").format(count=imported))
        # 入库完成后清掉控件值，避免同一份文件在下轮渲染时被重复入库。
        st.session_state.pop("material_picker_uploader", None)

    indexed_assets = _available_creation_assets()
    if not indexed_assets:
        _render_material_empty_state()
        # 空库没有操作条，也要能随时取消退出弹窗（按钮体 + rerun，理由同上）。
        if st.button(
            tr("Material Picker Cancel"),
            key="material_picker_cancel",
            use_container_width=True,
        ):
            _dismiss_material_picker()
            st.rerun()
    else:
        # 类型筛选：素材多起来之后，按视频/图片收窄点选范围。
        filter_labels = {
            "all": tr("All Material Types"),
            "video": tr("Video Materials"),
            "image": tr("Image Materials"),
        }
        draft_ids = list(
            st.session_state.get(MATERIAL_PICKER_DRAFT_KEY, [])
        )
        # 吸顶操作条：筛选 + 已选计数 + 清空/取消/确定。素材多时网格很长，
        # 滚动中操作条吸附在弹窗顶部，随时可以确定或取消（样式见 styles.css）。
        # 筛选单选的「选项值就是显示串」：带 format_func 的控件在 AppTest 的
        # 状态回放里会 KeyError 打崩整轮脚本（已实测），显示→内部值事后映射。
        filter_display_to_id = {label: kind for kind, label in filter_labels.items()}
        with st.container(key="material_picker_topbar"):
            pick_filter_label = st.radio(
                tr("Material Type"),
                options=list(filter_labels.values()),
                key="material_picker_filter",
                horizontal=True,
                label_visibility="collapsed",
            )
            pick_filter = filter_display_to_id.get(pick_filter_label, "all")
            filtered_assets = [
                asset
                for asset in indexed_assets
                if pick_filter == "all" or asset.kind == pick_filter
            ]
            action_cols = st.columns([2.6, 1, 1, 1])
            with action_cols[0]:
                st.caption(
                    tr("Selected Materials Count").format(count=len(draft_ids))
                    if draft_ids
                    else tr("Select Saved Materials Help")
                )
            with action_cols[1]:
                if draft_ids:
                    st.button(
                        tr("Clear Selected Materials"),
                        key="material_picker_clear",
                        on_click=_clear_material_picker_draft,
                    )
            # 取消/确定必须走「按钮体 + st.rerun()」：st.dialog 是 fragment，
            # on_click 回调里触发全页 rerun 会把前端搞成白屏（真机实测），
            # 而只写状态不 rerun 又没人卸载弹窗、主界面回显也不刷新。
            with action_cols[2]:
                if st.button(
                    tr("Material Picker Cancel"),
                    key="material_picker_cancel",
                    use_container_width=True,
                ):
                    _dismiss_material_picker()
                    st.rerun()
            with action_cols[3]:
                if st.button(
                    tr("Material Picker Confirm"),
                    key="material_picker_confirm",
                    type="primary",
                    use_container_width=True,
                ):
                    _apply_material_picker_confirm()
                    st.rerun()
        if not filtered_assets:
            st.caption(tr("No Matching Materials"))
        else:
            # 首次渲染会逐个生成封面缩略图（ffmpeg 取首帧），给个加载反馈。
            with st.spinner(tr("Materials Preparing")):
                card_rows = [
                    filtered_assets[index : index + 4]
                    for index in range(0, len(filtered_assets), 4)
                ]
                for row in card_rows:
                    columns = st.columns(4, gap="small")
                    for column, asset in zip(columns, row):
                        with column:
                            _render_material_pick_card(
                                asset,
                                key_prefix="material_dialog",
                                show_preview=False,
                                draft_mode=True,
                            )


# WebUI 组件层（组件化第一刀，见 docs/ARCHITECTURE.md §10）。Main 以脚本方式
# 运行时 sys.path 里是 webui/ 目录而非仓库根，两种导入形态都要能落地。
try:
    from webui.components import create_wizard, material_echo
except ImportError:  # pragma: no cover - 取决于启动方式
    import pathlib
    import sys

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    from components import create_wizard, material_echo


def _quick_material_cover_html(asset, selected: bool) -> str:
    """原型形态素材卡封面（v3）：真实画面 + 类型角标 + 选中对勾角标。"""
    kind_word = tr("Scope Video") if asset.kind == "video" else tr("Scope Image")
    has_picture = bool(asset.is_available)
    cover = _media_cover_html(
        color_index=_cover_color_index(asset.id),
        image_data_uri=_media_cover_data_uri(asset.file_path, asset.id, grid=True)
        if has_picture
        else "",
        word=kind_word,
        chip="",
        play_overlay=asset.kind == "video" and has_picture,
    )
    check = (
        '<span class="inzir-mat-check on">✓</span>'
        if selected
        else '<span class="inzir-mat-check"></span>'
    )
    wrap_state = " sel" if selected else ""
    return (
        f'<div class="inzir-mat-wrap{wrap_state}">{cover}{check}'
        f'<span class="inzir-mat-chip">{kind_word}</span></div>'
    )


def _render_quick_material_step() -> None:
    """四步向导第①步「用什么画面」（v3 原型形态）：来源二选一 + 可点选素材网格。

    网格第一格是「添加素材」入口（点开选材弹窗，复用既有弹窗与逻辑，选定后
    回显刷新）；点素材卡即选中 / 取消，选中态整卡蓝框 + 对勾角标——选中必须
    有明显反馈。主页面最多显示 10 张，超出进弹窗管理。「AI 自动配画面」时
    生成忽略已选素材，挑选保留不清空，随时可切回。
    """
    pickup = str(
        st.session_state.get("quick_material_pickup") or create_wizard.SOURCE_MINE
    )
    with st.container(key="quick_material_step"):
        create_wizard.source_choice(
            st,
            tr,
            current=pickup,
            key_prefix="wizard_source",
            on_select=_set_quick_material_pickup,
        )
        if pickup == create_wizard.SOURCE_AI:
            st.caption(tr("Wizard Source AI Caption"))
            return
        if pickup == create_wizard.SOURCE_AI_GENERATE:
            # 全 AI 广告档（PRD 4.2.2）：画面逐句生成，按用量报价。
            source = _configured_ai_video_source()
            if source:
                st.caption(
                    tr("Wizard Source AI Generate Caption").format(provider=source)
                )
            else:
                st.warning(tr("Wizard AI Provider Missing"))
            st.checkbox(
                tr("Wizard Fill Missing Only"),
                key="quick_ai_fill_missing",
                help=tr("Wizard Fill Missing Only Help"),
            )
            return
        library = list(_available_creation_assets())
        known_ids = {asset.id for asset in library}
        selected_ids = [
            asset_id
            for asset_id in st.session_state.get("selected_local_asset_ids", [])
            if asset_id in known_ids
        ]
        st.session_state["selected_local_asset_ids"] = selected_ids
        head_cols = st.columns([4, 1.2, 1.2])
        with head_cols[0]:
            header_text = (
                tr("Wizard Materials Header").format(
                    selected=len(selected_ids), total=len(library)
                )
                if library
                else tr("Wizard Materials Empty Header")
            )
            st.markdown(
                f'<div class="inzir-quick-step-title">{header_text}</div>',
                unsafe_allow_html=True,
            )
        with head_cols[1]:
            st.button(
                tr("Add Materials"),
                key="quick_material_pick_open",
                icon=":material/video_library:",
                type="primary",
                use_container_width=True,
                on_click=_open_material_picker,
            )
        with head_cols[2]:
            st.button(
                tr("Wizard Upload From Computer"),
                key="quick_material_upload_open",
                icon=":material/upload:",
                use_container_width=True,
                on_click=_open_material_picker,
            )
        with st.spinner(tr("Materials Preparing")):
            material_echo.render_pick_grid(
                st,
                tr,
                assets=library,
                selected_ids=selected_ids,
                on_toggle=_toggle_local_asset_selection,
                on_add=_open_material_picker,
                cover_html=_quick_material_cover_html,
                total=len(library),
            )


def _render_quick_material_picker_if_open() -> None:
    """兼容占位：选素材已改为弹窗，由页面级 dialog 挂载点统一渲染。"""
    return


# 常用主题胶囊：点一下直接填进主题框。商家表单不许出裸填空题（PRD 3.1）——
# 抽象字段给预设选项 + 示例占位，用户「也知道填什么」。
QUICK_SUBJECT_CHIPS = (
    ("Wizard Subject Chip Store Event", "门店活动"),
    ("Wizard Subject Chip New Arrival", "新品上架"),
    ("Wizard Subject Chip Case Study", "案例展示"),
    ("Wizard Subject Chip Price Quote", "价格报价"),
    ("Wizard Subject Chip Knowledge", "知识科普"),
    ("Wizard Subject Chip Holiday", "节日促销"),
)

# 文案口气预设：标签（一句话说明）+ 真正进提示词的语气要求。选「实在老板」
# 就该生成直来直去报实价的文案——预设值必须进提示词，不是存个标签不用。
QUICK_TONE_PRESETS = {
    "boss": ("Wizard Tone Boss", "语气要求：像实在老板，直接报实价、不绕弯、敢承诺。"),
    "advisor": ("Wizard Tone Advisor", "语气要求：像贴心顾问，帮业主做功课、讲利弊、给建议。"),
    "teacher": ("Wizard Tone Teacher", "语气要求：像专业老师，把门道讲清楚、有条理、有依据。"),
    "neighbor": ("Wizard Tone Neighbor", "语气要求：像热心邻居，口语化、亲切、像朋友聊天。"),
    "custom": ("Wizard Tone Custom", ""),
}


# 「AI 帮我写好」的草稿走 pending 中转：确认区编辑框在按钮上方、本轮已
# 实例化，直接写它的控件键会被 Streamlit 拒绝；下一轮渲染前统一落键。
QUICK_PLAN_PENDING_KEY = "quick_plan_pending"


def _quick_generate_plan_draft(subject: str) -> None:
    """「AI 帮我写好」：一次调用出剪辑指导方案（标题+文案+逐句剪辑指导）。

    用户只看文案（进确认区可改）；方案 JSON 存会话、随提交进任务，机器
    执行。方案失败降级为「只出文案」老路径；再失败明确报错，绝不假装
    成功（此前有"说写好了、框里是空的"实案）。
    """
    if not str(subject or "").strip():
        st.session_state[QUICK_PLAN_PENDING_KEY] = {"warning": tr("Quick Create Empty")}
        return
    draft = ""
    plan_dict: dict = {}
    with st.spinner(tr("Wizard Script Draft Working")):
        try:
            profile = _selected_merchant_profile()
            merchant_text = (
                "、".join(
                    bit
                    for bit in (
                        getattr(profile, "industry", ""),
                        getattr(profile, "main_business", ""),
                        getattr(profile, "target_customer", ""),
                    )
                    if bit
                )
                if profile
                else ""
            )
            plan = director.generate_director_plan(
                _quick_script_subject_anchor(subject),
                merchant_text=merchant_text,
                tone=_quick_tone_prompt(),
                packaging_id=str(st.session_state.get("packaging_template") or ""),
                has_local_materials=bool(
                    st.session_state.get("selected_local_asset_ids")
                ),
                title_styles=tuple(text_templates.TEXT_TEMPLATES),
                subtitle_styles=tuple(output_templates.SUBTITLE_TEMPLATES),
                transitions=tuple(
                    sorted(
                        {
                            preset.transition
                            for preset in packaging_templates.PACKAGING_TEMPLATES.values()
                            if preset.transition
                        }
                    )
                ),
            )
        except Exception as exc:  # noqa: BLE001 - 对用户说人话
            logger.warning(f"director plan failed: {exc}")
            plan = None
        if plan is not None:
            draft = director.plan_to_script(plan).strip()
            plan_dict = plan.to_dict()
    if not draft:
        # 降级链：方案没成，至少把文案写出来（老路径，用户可继续）。
        try:
            draft = str(
                llm.generate_script(
                    video_subject=_quick_script_subject_anchor(subject),
                    language=str(st.session_state.get("video_language") or ""),
                    video_script_prompt=_quick_tone_prompt(),
                    viral_reference=str(
                        st.session_state.get("viral_reference_input") or ""
                    ).strip(),
                )
                or ""
            ).strip()
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"quick script draft failed: {exc}")
    st.session_state[QUICK_PLAN_PENDING_KEY] = {
        "draft": draft,
        "plan": plan_dict,
    }


def _apply_pending_quick_script() -> None:
    """把 AI 草稿从 pending 中转落进确认区（控件键必须在实例化前写）。"""
    pending = st.session_state.pop(QUICK_PLAN_PENDING_KEY, None) or {}
    if not pending:
        return
    if pending.get("warning"):
        st.warning(str(pending["warning"]))
        return
    draft = str(pending.get("draft") or "").strip()
    if not draft:
        st.error(tr("Wizard Script Draft Failed"))
        return
    st.session_state[QUICK_PREFILL_SCRIPT_KEY] = draft
    # 确认区给用户看干净口播稿；[pause] 停顿记号留在方案里，出片时注入。
    st.session_state[QUICK_PREFILL_SCRIPT_EDITOR_KEY] = (
        utils.remove_pause_tags(draft).strip() or draft
    )
    st.session_state["quick_script_origin"] = "ai"
    if pending.get("plan"):
        st.session_state["quick_director_plan"] = dict(pending["plan"])
    st.toast(tr("Wizard Script Draft Done"), icon=":material/auto_awesome:")


def _clear_quick_script_draft() -> None:
    """「不用这条文案，重新写」回调（回调里写控件键合法）。"""
    st.session_state.pop(QUICK_PREFILL_SCRIPT_KEY, None)
    st.session_state.pop(QUICK_PREFILL_SCRIPT_EDITOR_KEY, None)
    st.session_state.pop("quick_script_origin", None)
    st.session_state.pop("quick_director_plan", None)


def _quick_script_subject_anchor(subject: str) -> str:
    """主题锚点：把所选商家档案拼进主题，防止宽泛主题写成别人家的故事。

    （实测："知识科普"四个字被写成儿童电路实验，而这家店是汽车托运——
    文案与生意脱节，成片门不对题。）
    """
    subject = str(subject or "").strip()
    profile = _selected_merchant_profile()
    if not profile:
        return subject
    store = "，".join(
        bit
        for bit in (profile.industry, profile.main_business, profile.target_customer)
        if bit
    )
    if not store:
        return subject
    if not subject:
        return store
    return f"{subject}（本店是{store}；文案必须围绕本店的生意讲）"


def _quick_tone_prompt() -> str:
    """口气预设 → 提示词片段：自定义走用户输入，没选就不加戏。"""
    tone_id = str(st.session_state.get("quick_tone_preset") or "")
    preset = QUICK_TONE_PRESETS.get(tone_id)
    if not preset:
        return ""
    if tone_id == "custom":
        custom = str(st.session_state.get("quick_tone_custom_text") or "").strip()
        return f"语气要求：{custom}" if custom else ""
    return preset[1]


def _set_quick_subject(text: str) -> None:
    """主题胶囊回调：把示例主题填进输入框（回调写控件键合法）。"""
    st.session_state["quick_create_subject"] = text


def _set_quick_tone_preset(tone_id: str) -> None:
    """口气胶囊回调（普通会话键，随时可写）。"""
    st.session_state["quick_tone_preset"] = tone_id


def _set_quick_video_count(count: int) -> None:
    """版本数回调：1 个版本或 3 个版本（挑一条）。"""
    st.session_state["quick_video_count"] = int(count)


def _quick_wizard_step() -> int:
    """四步向导当前步骤（quick_wizard_step 会话键，1~4）。"""
    try:
        value = int(st.session_state.get("quick_wizard_step") or 1)
    except (TypeError, ValueError):
        value = 1
    return min(max(value, 1), create_wizard.WIZARD_TOTAL_STEPS)


def _quick_wizard_summary_items(decision: dict) -> list[str]:
    """已选摘要条内容：画面 / 主题 / 包装 / 声音，一屏看全当前配置。"""
    pickup = str(
        st.session_state.get("quick_material_pickup") or create_wizard.SOURCE_MINE
    )
    if pickup == create_wizard.SOURCE_AI_GENERATE:
        materials = tr("Wizard Summary Materials AI")
    elif pickup == create_wizard.SOURCE_AI:
        materials = tr("Wizard Summary Materials Auto")
    else:
        count = len(st.session_state.get("selected_local_asset_ids") or [])
        materials = (
            tr("Wizard Summary Materials Count").format(count=count)
            if count
            else tr("Wizard Summary Materials None")
        )
    subject = str(st.session_state.get("quick_create_subject") or "").strip()
    if len(subject) > 14:
        subject = subject[:14] + "…"
    packaging_preset = packaging_templates.get_packaging_template(
        decision.get("packaging_template")
    )
    packaging_label = (
        f"{packaging_preset.icon} "
        f"{tr(decision.get('packaging_name_key') or packaging_preset.name_key)}"
    )
    return [
        materials,
        tr("Wizard Summary Subject").format(text=subject) if subject else "",
        tr("Wizard Summary Packaging").format(name=packaging_label),
        tr("Wizard Summary Voice").format(name=_friendly_voice_label(decision["voice_name"])),
    ]


def _quick_wizard_footer(step_index: int, show_next: bool = True) -> None:
    """向导步进：上一步 / 下一步。

    每一步都要有回头路（含最后一步）：第④步只渲染「上一步」，前进由出片
    按钮接管（``show_next=False``）。
    """
    if not show_next:
        if st.button(
            tr("Step Prev"),
            key=f"quick_wizard_prev_{step_index}",
        ):
            st.session_state["quick_wizard_step"] = step_index - 1
            st.rerun(scope="app")
        return
    prev_col, _gap, next_col = st.columns([1, 4, 1])
    with prev_col:
        if step_index > 1 and st.button(
            tr("Step Prev"),
            key=f"quick_wizard_prev_{step_index}",
            use_container_width=True,
        ):
            st.session_state["quick_wizard_step"] = step_index - 1
            st.rerun(scope="app")
    with next_col:
        if st.button(
            tr("Step Next"),
            key=f"quick_wizard_next_{step_index}",
            type="primary",
            use_container_width=True,
        ):
            if step_index == 2 and not (
                str(st.session_state.get("quick_create_subject") or "").strip()
                or _current_quick_prefill_script()
            ):
                # 前置校验：内容问题在第②步就说，不许拖到第④步才报
                # （用户实报"都到最后一步了才说没写想做什么样的视频"）。
                st.warning(tr("Quick Create Empty"))
                return
            st.session_state["quick_wizard_step"] = step_index + 1
            st.rerun(scope="app")


def _set_quick_material_pickup(value: str) -> None:
    """素材来源二选一的回调：选「AI 自动配画面」时生成忽略已选素材。

    用户的挑选保留不清空（切回「用我的素材」原样还在），只是生成时不再用。
    """
    st.session_state["quick_material_pickup"] = value


def _render_quick_create_card():
    """四步向导（v3 原型）：用什么画面 → 想说什么 → 套什么包装 → 确认出片。

    一步一决策：步骤条与已选摘要常驻页顶，非当前步骤由样式隐藏（DOM 保留，
    回归测试兼容）。模式不在页顶二选一——「一键 / 精细」在第④步出片时决定
    要多少控制权（PRD 4.2.1）。
    """
    decision = _quick_mode_decision()
    current_step = _quick_wizard_step()
    with st.container(key="quick_create_card"):
        create_wizard.step_bar(
            st,
            [tr(label_key) for label_key in create_wizard.WIZARD_STEP_LABEL_KEYS],
            current_step,
        )
        create_wizard.summary_strip(st, _quick_wizard_summary_items(decision))

        # ---- 第①步 · 用什么画面（挑过就用挑的，不想挑就 AI 自动配） ----
        with create_wizard.step_card(st, 1, current_step):
            create_wizard.question(
                st, tr("Wizard Material Question"), tr("Wizard Material Hint")
            )
            _render_quick_material_step()
            _quick_wizard_footer(1)

        # ---- 第②步 · 想说什么（主题与文案） ----
        with create_wizard.step_card(st, 2, current_step):
            create_wizard.question(
                st, tr("Wizard Script Question"), tr("Wizard Script Hint")
            )
            # 常用主题 = 输入辅助小胶囊（v3 口径：点一下填进下面的框），
            # 紧贴输入框上方；点击必须给选中态（用户报过「点了没反馈」）。
            st.markdown(
                f'<div class="inzir-quick-step-title inzir-subject-chips-title">'
                f'{tr("Wizard Subject Chips Title")}</div>',
                unsafe_allow_html=True,
            )
            current_subject = str(
                st.session_state.get("quick_create_subject") or ""
            ).strip()
            chip_cols = st.columns([1] * len(QUICK_SUBJECT_CHIPS))
            for chip_col, (chip_key, chip_fallback) in zip(
                chip_cols, QUICK_SUBJECT_CHIPS
            ):
                chip_label = tr(chip_key) or chip_fallback
                with chip_col:
                    st.button(
                        chip_label,
                        key=f"quick_subject_chip_{chip_key}",
                        type="primary"
                        if current_subject == chip_label
                        else "secondary",
                        on_click=_set_quick_subject,
                        args=(chip_label,),
                        use_container_width=True,
                    )
            subject = st.text_area(
                tr("Quick Create Title"),
                placeholder=tr("Quick Create Placeholder"),
                height=68,
                key="quick_create_subject",
                label_visibility="collapsed",
            ).strip()



            st.markdown(
                f'<div class="inzir-quick-step-title">'
                f'{tr("Wizard Tone Title")}</div>',
                unsafe_allow_html=True,
            )
            tone_cols = st.columns([1] * len(QUICK_TONE_PRESETS))
            current_tone = str(st.session_state.get("quick_tone_preset") or "")
            for tone_col, (tone_id, (tone_label_key, _fragment)) in zip(
                tone_cols, QUICK_TONE_PRESETS.items()
            ):
                with tone_col:
                    st.button(
                        tr(tone_label_key),
                        key=f"quick_tone_chip_{tone_id}",
                        type="primary" if current_tone == tone_id else "secondary",
                        on_click=_set_quick_tone_preset,
                        args=(tone_id,),
                        use_container_width=True,
                    )
            if current_tone == "custom":
                st.text_input(
                    tr("Wizard Tone Custom"),
                    key="quick_tone_custom_text",
                    placeholder=tr("Wizard Tone Custom Placeholder"),
                    label_visibility="collapsed",
                )

            # ---- 文案确认区（常驻）：AI 的方案草稿或自己写的文案 ----
            # 文案是这条片的"合同"：生成前必须看到、能改（2026-10-08 拍板：
            # 不能整条视频做完了才知道说了什么）；自己写的文案同等出片效力。
            _apply_pending_quick_script()
            with st.container(border=True):
                if str(st.session_state.get("quick_script_origin") or "") == "ai":
                    st.caption(tr("Wizard Script Draft Notice"))
                elif str(
                    st.session_state.get(QUICK_PREFILL_SCRIPT_KEY) or ""
                ).strip():
                    st.caption(tr("Trending Prefill Notice"))
                else:
                    st.caption(tr("Wizard Script Editor Help"))
                st.text_area(
                    tr("Trending Draft Title"),
                    key=QUICK_PREFILL_SCRIPT_EDITOR_KEY,
                    height=170,
                    label_visibility="collapsed",
                )
                action_cols = st.columns([1.6, 1])
                with action_cols[0]:
                    if st.button(
                        tr("Wizard Script Draft Button"),
                        key="quick_script_draft_generate",
                        type="primary",
                        use_container_width=True,
                    ):
                        _quick_generate_plan_draft(subject)
                        st.rerun(scope="app")
                        return
                with action_cols[1]:
                    if st.button(
                        tr("Trending Prefill Clear"),
                        key="quick_prefill_clear_button",
                        icon=":material/refresh:",
                        use_container_width=True,
                    ):
                        _clear_quick_script_draft()
                        st.rerun(scope="app")
                        return
            _quick_wizard_footer(2)

        # ---- 第③步 · 套什么包装（可选） ----
        with create_wizard.step_card(st, 3, current_step):
            pickup = str(
                st.session_state.get("quick_material_pickup")
                or create_wizard.SOURCE_MINE
            )
            if pickup == create_wizard.SOURCE_AI_GENERATE:
                # AI 生成档：画面风格从模板转移到提示词（风格包，PRD 4.2.2），
                # 后期只留字幕 / 配音 / 配乐三件套。
                create_wizard.question(
                    st, tr("Wizard Style Question"), tr("Wizard Style Hint")
                )
                _render_style_pack_picker()
            else:
                create_wizard.question(
                    st, tr("Wizard Packaging Question"), tr("Wizard Packaging Hint")
                )
                # 想自己挑画面包装的用户在这里换；默认「智能推荐」= 交给内容自动匹配。
                _render_quick_packaging_picker()
            link_cols = st.columns([1, 1])
            with link_cols[0]:
                st.button(
                    tr("Quick Create Refresh Decision"),
                    key="quick_create_refresh_button",
                    use_container_width=True,
                    help=tr("Quick Create Refresh Hint"),
                    on_click=_reroll_quick_decision,
                )
            with link_cols[1]:
                st.button(
                    tr("Wizard Manual Packaging"),
                    key="quick_packaging_manual_button",
                    use_container_width=True,
                    help=tr("Quick Create Adjust Hint"),
                    on_click=_switch_quick_card_to_fine_mode,
                    args=(subject,),
                )
            _quick_wizard_footer(3)

        # ---- 第④步 · 确认出片：AI 自动补齐的部分在这里公示，可一键可精细 ----
        with create_wizard.step_card(st, 4, current_step):
            create_wizard.question(
                st, tr("Wizard Export Question"), tr("Wizard Export Hint")
            )
            # 汇总行（v3 原型）：AI 会用到的全部内容一眼看全，想改哪项回步骤改。
            pickup = str(
                st.session_state.get("quick_material_pickup")
                or create_wizard.SOURCE_MINE
            )
            if pickup == create_wizard.SOURCE_AI_GENERATE:
                materials_value = tr("Wizard Summary Materials AI")
            elif pickup == create_wizard.SOURCE_AI:
                materials_value = tr("Wizard Summary Materials Auto")
            else:
                picked = len(st.session_state.get("selected_local_asset_ids") or [])
                materials_value = (
                    tr("Wizard Summary Materials Count").format(count=picked)
                    if picked
                    else tr("Wizard Summary Materials None")
                )
            subject_text = str(
                st.session_state.get("quick_create_subject") or ""
            ).strip()
            if not subject_text:
                prefill_text = _current_quick_prefill_script()
                subject_text = (prefill_text[:14] + "…") if prefill_text else "—"
            if pickup == create_wizard.SOURCE_AI_GENERATE:
                packaging_value = tr(
                    style_packs.get_style_pack(
                        st.session_state.get("style_pack_id")
                    ).name_key
                )
            else:
                packaging_preset = packaging_templates.get_packaging_template(
                    decision.get("packaging_template")
                )
                packaging_value = (
                    f"{packaging_preset.icon} "
                    f"{tr(decision.get('packaging_name_key') or packaging_preset.name_key)}"
                )
            voice_value = _friendly_voice_label(decision["voice_name"])
            script_len = len(_current_quick_prefill_script() or subject_text)
            seconds = max(15, min(60, int(script_len / 4.5 / 5) * 5 or 30))
            summary_rows = [
                (tr("Wizard Row Materials"), materials_value),
                (tr("Wizard Row Subject"), subject_text),
                (tr("Wizard Row Packaging"), packaging_value),
                (tr("Wizard Row Voice"), voice_value),
                (
                    tr("Wizard Row Duration"),
                    tr("Wizard Duration Rough").format(seconds=seconds),
                ),
            ]
            rows_html = "".join(
                f'<div class="inzir-wiz-row">'
                f'<span class="inzir-wiz-row-k">{row_label}</span>'
                f'<span class="inzir-wiz-row-v">{row_value}</span></div>'
                for row_label, row_value in summary_rows
            )
            st.markdown(
                f'<div class="inzir-wiz-rows">{rows_html}</div>',
                unsafe_allow_html=True,
            )

            st.markdown(
                f'<div class="inzir-quick-step-title">'
                f'{tr("Wizard Versions Title")}</div>',
                unsafe_allow_html=True,
            )
            current_versions = int(st.session_state.get("quick_video_count") or 1)
            version_cols = st.columns([1, 2])
            with version_cols[0]:
                st.button(
                    tr("Wizard Version One"),
                    key="quick_version_1",
                    type="primary" if current_versions == 1 else "secondary",
                    on_click=_set_quick_video_count,
                    args=(1,),
                    use_container_width=True,
                )
            with version_cols[1]:
                st.button(
                    tr("Wizard Version Three"),
                    key="quick_version_3",
                    type="primary" if current_versions == 3 else "secondary",
                    on_click=_set_quick_video_count,
                    args=(3,),
                    use_container_width=True,
                )

            # 全 AI 广告档：出片前报价卡（镜头数 × 秒 = 用量，按用量计费）。
            if pickup == create_wizard.SOURCE_AI_GENERATE:
                _render_quick_ai_quote()

            # 出片按钮（v3 原型）：一键剪辑大按钮为主，精细剪辑为次入口。
            # 已有任务在排队/生成中时禁用「开始制作」：重复提交不会取消旧任务，
            # 只会把界面切到 0% 的新任务、把进行中的进度挤出展示（后台运行场景
            # 用户感知为"任务丢失"）。禁用状态每次 rerun 重算，任务结束后自动恢复。
            busy_task_id = _processing_generation_task_id()
            generate_clicked = st.button(
                tr("Generate Button In Progress")
                if busy_task_id
                else tr("Quick Create Generate"),
                key="quick_create_generate_button",
                type="primary",
                use_container_width=True,
                icon=":material/auto_awesome:",
                help=tr("Generate Busy Hint")
                if busy_task_id
                else tr("Quick Create Generate Hint"),
                disabled=bool(busy_task_id),
            )
            if busy_task_id:
                st.caption(tr("Generate Busy Hint"))
            st.button(
                tr("Quick Create Fine Mode"),
                key="quick_create_adjust_button",
                use_container_width=True,
                help=tr("Quick Create Adjust Hint"),
                on_click=_switch_quick_card_to_fine_mode,
                args=(subject,),
            )
            st.caption(tr("Wizard Export Footer Hint"))

            if generate_clicked:
                if busy_task_id:
                    # 按钮禁用后正常点不进来；兜底拦截，保证进行中的任务不受影响。
                    st.warning(tr("Generate Busy Hint"))
                    return
                # 追爆款路径下文案已就绪：主题可为空，任务标题退回文案首句。
                prefill_script = _current_quick_prefill_script()
                if not subject and not prefill_script:
                    st.warning(tr("Quick Create Empty"))
                    return
                if not decision["video_source"]:
                    st.error(tr("Quick Create No Source Available"))
                    return
                task_id, blockers = _submit_quick_generation(
                    subject or prefill_script[:24],
                    decision,
                    script=prefill_script,
                )
                if blockers:
                    for blocker in blockers:
                        st.error(blocker)
                    return
                st.toast(tr("Quick Create Submitted"), icon=":material/auto_awesome:")
                _toast_quick_submission_feedback()
                # 就地渲染任务进度（不整页 rerun，保住 toast 与滚动位置）。
                st.session_state["last_generation_mode"] = "quick"
                _render_current_generation_task()
                return
            _quick_wizard_footer(4, show_next=False)

    # 快速通道提交过的任务，进度持续展示在卡片下方；精细模式提交的任务
    # 仍由 Step B 的生成控制区负责展示。只有本面板在前后台时才渲染：另一个
    # 模式激活时由页面级补渲染接管（同一任务全页只渲染一处，见 _active_create_mode）。
    if (
        st.session_state.get("last_generation_mode") == "quick"
        and _active_create_mode() == "quick"
    ):
        _render_current_generation_task()


def _active_create_mode() -> str:
    """当前处于哪个做视频模式（Tab 选中项）。

    两个模式面板都会渲染（未激活的只被样式隐藏），因此面板内部需要知道
    "自己在不在前台"：任务进度必须全页只渲染一处，否则重试/取消这类带
    key 的按钮会触发 StreamlitDuplicateElementKey 直接崩页。
    """
    value = st.session_state.get("create_mode") or st.session_state.get(
        localized_widget_key(CREATE_MODE_TAB_KEY)
    )
    if value in (CREATE_MODE_QUICK, CREATE_MODE_FINE):
        return value
    return CREATE_MODE_QUICK


def _hide_inactive_create_mode(active_mode: str) -> None:
    """做视频页的 Tab 切换：把未激活的模式面板折叠掉。

    没有直接用 ``st.tabs``：它的选中项只能在浏览器里点，服务端无法切换，
    而「调整」按钮需要把用户直接送进精细模式。因此两个面板都渲染（两种
    模式的状态与控件始终存活，切换零成本），只补一条样式隐藏非激活面板。

    **不能用 display:none**：Streamlit 的列宽是按容器实测宽度算出来的，
    隐藏期间全部测成 0；切回该面板时旧 DOM 会先以 0 宽露出来（文字竖排、
    布局炸开），要等重测完成才恢复。改用「零高度 + 不可见」，面板宽度
    始终是真实值，列宽从一开始就是对的。
    """
    inactive = (
        CREATE_MODE_FINE if active_mode == CREATE_MODE_QUICK else CREATE_MODE_QUICK
    )
    # 面板高度已归零，父级纵向 gap（Streamlit 默认 1rem）留下的空档要一并
    # 抵消，否则两个模式面板之间会多出一段空白。
    #
    # 关键点：Streamlit 给纵向块的子节点设了 flex:1 1 0%，主尺寸由 flex 算法
    # 决定，只写 height:0 不起作用（会被 grow 撑回来），必须同时把 flex 归零；
    # overflow:hidden 还顺带把自动最小尺寸（min-height:auto）降为 0。
    st.markdown(
        f'<style>div[class*="st-key-create_mode_panel_{inactive}"]'
        f"{{flex:0 0 0 !important;height:0 !important;min-height:0 !important;"
        f"overflow:hidden !important;visibility:hidden !important;"
        f"pointer-events:none !important;margin:-1rem 0 0 !important;}}</style>",
        unsafe_allow_html=True,
    )


def _render_creation_step_bar():
    """两步路线条（原型做视频页头）：当前步骤高亮，走过的步骤弱化着色。

    R2 步骤合并：原五步（选店铺/说内容/挑风格/看文案/开始做）收敛为
    Step A 写文案 + Step B 定画面与声音。
    """
    current = _normalize_create_step(st.session_state.get("create_step"))
    labels = {
        1: tr("Creation Step A Short"),
        2: tr("Creation Step B Short"),
    }
    cells = []
    for index in range(1, TOTAL_CREATE_STEPS + 1):
        if index == current:
            state = "is-active"
        elif index < current:
            state = "is-done"
        else:
            state = ""
        cells.append(
            f'<div class="inzir-step {state}">'
            f'<span class="inzir-step-num">{index}</span>'
            f'<span class="inzir-step-label">{labels[index]}</span>'
            f"</div>"
        )
    st.markdown(
        f'<div class="inzir-stepbar">{"".join(cells)}</div>',
        unsafe_allow_html=True,
    )


def _render_step_nav(step_index: int) -> None:
    """分步卡片底部：上一步 / 下一步（原型的大按钮节奏）。"""
    prev_col, _gap, next_col = st.columns([1, 4, 1])
    with prev_col:
        if step_index > 1 and st.button(
            tr("Step Prev"),
            key=f"create_step_prev_{step_index}",
            use_container_width=True,
        ):
            st.session_state["create_step"] = step_index - 1
            st.rerun(scope="app")
    with next_col:
        if step_index < TOTAL_CREATE_STEPS and st.button(
            tr("Step Next"),
            key=f"create_step_next_{step_index}",
            type="primary",
            use_container_width=True,
        ):
            st.session_state["create_step"] = step_index + 1
            st.rerun(scope="app")


def _render_creation_context_row():
    """Step A 上下文标签行：店铺档案一句话状态 + 展开编辑。

    原第一步的 9 个档案控件全部收进折叠区；档案配置一次后全程生效，
    主流程只留一条状态标签。行业方向继续由档案自动推断。
    """
    profile = _selected_merchant_profile()
    if profile:
        industry_label = tr(
            INDUSTRY_TEMPLATE_LABEL_KEYS.get(
                _classify_industry_cached(profile), "Industry General"
            )
        )
        summary = tr("Context Row Profile Ready").format(
            name=profile.name or tr("No Merchant Profile"),
            industry=industry_label,
        )
        st.markdown(
            f'<span class="inzir-tag-ok">{summary}</span>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<span class="inzir-tag-info">{tr("Context Row No Profile")}</span>',
            unsafe_allow_html=True,
        )
    with st.expander(tr("Context Row Expander"), expanded=False):
        _render_merchant_profile_panel()
        _render_industry_template_step()


def _render_creation_style_chips():
    """风格 chips：一行四个选项（原第三步独占一步的样式选择收编为就地选项）。

    风格会带出合适的画幅、转场和节奏（_apply_creation_style 联动），
    封面标题随之取默认值，具体样式可在 Step B 的封面卡片里推翻。
    """
    labels = {
        "professional": tr("Style Professional"),
        "energetic": tr("Style Energetic"),
        "warm": tr("Style Warm"),
        "cinematic": tr("Style Cinematic"),
    }
    st.radio(
        tr("Content Style"),
        options=list(labels),
        format_func=labels.get,
        key="creation_style",
        horizontal=True,
        on_change=_apply_creation_style,
    )
    st.caption(tr("Content Style Help"))


def _render_script_editor(params):
    """文案区：生成结果就地确认与编辑（原第四步并入 Step A）。"""
    params.video_script = st.text_area(
        tr("Video Script"),
        help=tr("Video Script Help"),
        height=180,
        key="video_script",
    )
    # 素材搜索词只服务于素材检索（素材库只接受英文查询），对用户没有
    # 编辑价值，界面不展示任何关键词控件。文案生成、示例内容和任务恢复
    # 写入会话的搜索词在这里静默复用；会话里没有时，任务管线会在生成
    # 视频时按需自动补齐（app/services/task.py::generate_terms）。
    params.video_terms = str(st.session_state.get("video_terms") or "")


def _render_script_settings(panel, params):
    """渲染两步流程的 Step A：上下文、主题、风格与文案（合并原 ①②③④）。

    R2 步骤合并：选店铺（①）、说内容（②）、挑风格（③）、看文案（④）
    收敛为一步；引擎管线式的五步划分改为按用户决策划分——先说清楚
    "说什么"，再去 Step B 定"用什么画面与声音"。
    """
    with panel:
        with _creation_step_card(1):
            # 高级控件在 Step B 才渲染；文案生成发生在它之前，因此先从当前会话
            # 取出同一组值，保证折叠布局不会改变原有生成参数。
            params.paragraph_number = int(st.session_state["paragraph_number_input"])
            params.video_script_prompt = str(
                st.session_state.get("video_script_prompt", "")
            ).strip()
            current_system_prompt = str(
                st.session_state.get("custom_system_prompt", "")
            ).strip()
            params.custom_system_prompt = (
                ""
                if current_system_prompt == llm.DEFAULT_SCRIPT_SYSTEM_PROMPT.strip()
                else current_system_prompt
            )
            st.subheader(tr("Creation Step A"))
            _render_creation_context_row()

            # —— 主题输入（同快速通道的一句话/一段介绍） ——
            demo_cols = st.columns([3, 1], vertical_alignment="center")
            with demo_cols[0]:
                st.caption(tr("Demo Content Hint"))
            with demo_cols[1]:
                if st.button(
                    tr("Load Demo Content"),
                    key="load_demo_content_button",
                    icon=":material/lightbulb:",
                    use_container_width=True,
                ):
                    demo = demo_content.get_demo_content(
                        str(st.session_state.get("industry_template") or "general")
                    )
                    st.session_state["video_subject"] = demo.subject
                    st.session_state["video_script"] = demo.script
                    st.session_state["video_terms"] = ", ".join(demo.search_terms)
                    # 示例内容同样走回显提示，用户能在下方编辑框立刻看到载入结果。
                    _mark_script_generation_succeeded()
            # 标签行需要容纳“配置大模型”入口，因此无法继续使用 text_area
            # 内置标签。把标签和输入框收进同一个字段容器后，可覆盖内部间距，
            # 同时让该字段与页面上的其它表单控件保持一致的外部节奏。
            with st.container(key="video_subject_field"):
                with st.container(
                    key="video_subject_label_row",
                    horizontal=True,
                    vertical_alignment="center",
                    gap="small",
                ):
                    st.markdown(
                        tr("Video Subject"),
                        help=tr("Video Subject Help"),
                        width="content",
                    )
                    st.button(
                        tr("Configure LLM"),
                        key="open_llm_settings_from_subject",
                        type="tertiary",
                        on_click=_open_settings_dialog,
                        args=("llm",),
                    )
                params.video_subject = st.text_area(
                    tr("Video Subject"),
                    placeholder=tr("Video Subject Placeholder"),
                    height=96,
                    key="video_subject",
                    label_visibility="collapsed",
                ).strip()

            video_languages = [
                (tr("Auto Detect"), ""),
            ]
            for code in support_locales:
                video_languages.append((code, code))

            selected_language_code = stable_selectbox(
                tr("Script Language"),
                options=[value for _, value in video_languages],
                default_value=_saved_ui_choice(
                    "video_language",
                    [value for _, value in video_languages],
                    "",
                ),
                key="script_language_select",
                format_func=lambda value: dict(
                    (v, label) for label, v in video_languages
                )[value],
            )
            params.video_language = selected_language_code
            _set_runtime_config("ui", "video_language", params.video_language)

            # —— 风格 chips（原第三步）：不独占步骤，封面标题随风格联动默认值 ——
            # R3：渲染前先把自动决策结果种进控件（风格推断 + 画幅建议），
            # 用户手动选过的项不会被覆盖。
            _seed_fine_mode_defaults()
            _render_creation_style_chips()

            # —— 文案区：生成 → 就地编辑（原第二步生成 + 第四步确认合并） ——
            # 模型发现只增强视频素材，不改变用户明确选择的文案 Provider。
            if _effective_script_generation_backend() == "loomloom":
                _render_loomloom_script_generation(params)
            else:
                _render_local_script_generation(params)
            # 两条生成路径共用同一个结果提示：生成完在下方编辑框就地可见。
            _render_script_generation_result()
            _render_script_editor(params)
            _render_step_nav(1)


def _toggle_local_asset_selection(asset_id: str) -> None:
    """点素材卡片回调：切换该素材的选中状态。"""
    selected = list(st.session_state.get("selected_local_asset_ids", []))
    if asset_id in selected:
        selected.remove(asset_id)
    else:
        selected.append(asset_id)
    st.session_state["selected_local_asset_ids"] = selected


def _open_material_preview_dialog(asset_id: str) -> None:
    st.session_state["material_preview_target_id"] = asset_id
    st.session_state["material_preview_dialog_open"] = True


def _dismiss_material_preview_dialog() -> None:
    st.session_state["material_preview_dialog_open"] = False
    st.session_state["material_preview_target_id"] = ""


def _material_pick_cover_html(
    asset, image_data_uri: str, selected: bool
) -> str:
    """素材点选卡封面：真实画面优先 + 类型胶囊 + 选中角标。"""
    kind_word = tr("Scope Video") if asset.kind == "video" else tr("Scope Image")
    has_picture = bool(image_data_uri) and asset.is_available
    cover = _media_cover_html(
        color_index=_cover_color_index(asset.id),
        image_data_uri=image_data_uri if has_picture else "",
        word=kind_word,
        chip=kind_word if has_picture else "",
        play_overlay=asset.kind == "video" and has_picture,
    )
    check = '<span class="inzir-pick-check">✓</span>' if selected else ""
    state_class = "inzir-pick-on" if selected else "inzir-pick-off"
    return f'<div class="inzir-pick-state {state_class}">{check}{cover}</div>'


def _render_material_pick_card(
    asset,
    key_prefix: str = "material_pick",
    show_preview: bool = True,
    draft_mode: bool = False,
) -> None:
    """素材点选卡：封面点任意位置即选中/取消，选中态整卡高亮。

    ``key_prefix`` 允许同一素材在多个选择器（精细模式区块 / 选材弹窗）
    同时存活——两处渲染时互不撞控件 key。弹窗内不开预览（避免弹窗叠弹窗）。

    ``draft_mode`` 供选材弹窗使用：点选写进「本次挑选草稿」，点「确定」
    才落为正式选择；主界面直选路径仍直接写 selected_local_asset_ids。
    """
    if draft_mode:
        selected_ids = st.session_state.get(MATERIAL_PICKER_DRAFT_KEY, [])
        toggle_selection = _toggle_material_picker_draft
    else:
        selected_ids = st.session_state.get("selected_local_asset_ids", [])
        toggle_selection = _toggle_local_asset_selection
    selected = asset.id in selected_ids
    with st.container(border=True, key=f"{key_prefix}_{asset.id}"):
        st.markdown(
            _material_pick_cover_html(
                asset,
                _media_cover_data_uri(asset.file_path, asset.id, grid=True),
                selected,
            ),
            unsafe_allow_html=True,
        )
        # 透明按钮盖在封面上（同作品卡片的 CSS 定位手法）：点封面即切换选中。
        st.button(
            " ",
            key=f"{key_prefix}_hit_{asset.id}",
            on_click=toggle_selection,
            args=(asset.id,),
            disabled=not asset.is_available,
        )
        st.markdown(
            f'<div class="inzir-pick-name">{asset.name}</div>',
            unsafe_allow_html=True,
        )
        meta_bits = [str(tag) for tag in asset.tags[:3] if tag]
        if meta_bits:
            st.caption(" · ".join(meta_bits))
        # 点卡即选中（封面整卡热区），不再放「使用这个」按钮（v3 原型口径）；
        # 选中反馈由封面对勾角标 + 蓝框给足。
        if show_preview and st.button(
            tr("Material Preview"),
            key=f"{key_prefix}_preview_{asset.id}",
            disabled=not asset.is_available,
            help=tr("Material Preview Help"),
            use_container_width=True,
        ):
            _open_material_preview_dialog(asset.id)
            st.rerun(scope="app")


def _render_material_empty_state() -> None:
    """素材库空状态：告诉用户素材从哪来、选中后会发生什么。"""
    st.markdown(
        f'<div class="inzir-empty">'
        f'<div class="inzir-empty-icon">🎞️</div>'
        f'<div class="inzir-empty-title">{tr("Materials Library Empty")}</div>'
        f'<div class="inzir-empty-hint">{tr("Materials Library Empty Hint")}</div>'
        f"</div>",
        unsafe_allow_html=True,
    )


def _preview_material_and_rerun(asset_id: str) -> None:
    """预览素材弹窗后整页刷新（组件回调用）。"""
    _open_material_preview_dialog(asset_id)
    st.rerun(scope="app")


def _render_selected_materials_echo(add_tile: bool = False) -> None:
    """主界面回显已选素材：封面小卡 + 就地移除/预览（显示上限 10 张）。

    弹窗「确定」后由一键第一步 / 精细模式 Step B 调用：选中的视频/图片以
    真实封面展示在主界面，用户一眼看到「这条片子会用到哪些画面」。超出
    上限的部分不占版面，进选材弹窗管理（PRD 4.2.1）。``add_tile`` 在网格
    第一格放醒目的「添加素材」入口（v3 原型：核心控件不能被忽略）。
    """
    asset_by_id = {asset.id: asset for asset in _available_creation_assets()}
    selected_ids = [
        asset_id
        for asset_id in st.session_state.get("selected_local_asset_ids", [])
        if asset_id in asset_by_id
    ]
    st.session_state["selected_local_asset_ids"] = selected_ids
    if not selected_ids and not add_tile:
        st.caption(tr("No Materials Selected Hint"))
        return
    if not selected_ids:
        st.caption(tr("No Materials Selected Hint"))
    material_echo.render_echo_grid(
        st,
        tr,
        assets=[asset_by_id[asset_id] for asset_id in selected_ids],
        on_add=_open_material_picker,
        on_remove=_remove_selected_material,
        on_preview=_preview_material_and_rerun,
        cover_html=lambda asset: _material_pick_cover_html(
            asset,
            _media_cover_data_uri(asset.file_path, asset.id, grid=True),
            True,
        ),
        add_tile=add_tile,
    )


def _render_local_material_selectors():
    """本地素材选择器（弹窗式）：主界面回显已选 + 「添加素材」开弹窗挑选。

    旧版把整面素材卡片网格平铺在 Step B；现收进弹窗——点「添加素材」
    打开选材弹窗（上传/筛选/多选），确定后选中的素材回显到这里。
    生成链路改吃素材库选择（selected_local_asset_ids → 落盘路径），
    不再依赖 uploader 直接返回文件。
    """
    _render_selected_materials_echo()
    st.button(
        tr("Add Materials"),
        key="material_pick_open",
        icon=":material/video_library:",
        type="primary",
        use_container_width=True,
        on_click=_open_material_picker,
    )
    return []


@st.dialog(tr("Preview Work"), width="large", on_dismiss=_dismiss_material_preview_dialog)
def _render_material_preview_dialog():
    """素材预览弹窗：点素材卡片的「预览」打开，视频/图片原比例播放。"""
    asset_id = str(st.session_state.get("material_preview_target_id") or "")
    asset = next(
        (item for item in _available_creation_assets() if item.id == asset_id),
        None,
    )
    if asset is None:
        st.warning(tr("Material File Missing"))
        return
    status = _media_file_status(asset.file_path)
    if status == "missing":
        st.warning(tr("Material File Missing"))
        return
    if status == "unreadable":
        st.warning(tr("Media File Unreadable"))
        st.caption(tr("Media File Permission Hint"))
        return
    st.markdown(f'<div class="inzir-card-title">{asset.name}</div>', unsafe_allow_html=True)
    try:
        if asset.kind == "image":
            st.image(asset.file_path)
        else:
            st.video(asset.file_path)
    except Exception:
        st.warning(tr("Media File Unreadable"))


def _material_pickup_choice_on_change():
    """素材区块二选一切换：同步 video_source，切回自动时恢复上次非本地来源。"""
    choice = st.session_state.get("material_pickup_choice")
    if choice == "local":
        _set_stable_widget_value("video_source_select", "local")
        _set_runtime_config("app", "video_source", "local")
        return
    previous = str(
        st.session_state.get("last_nonlocal_video_source")
        or config.app.get("video_source")
        or "pexels"
    )
    if previous == "local":
        previous = "pexels"
    _set_stable_widget_value("video_source_select", previous)
    _set_runtime_config("app", "video_source", previous)


def _render_material_pickup_section(params):
    """Step B“素材”一等区块：自动配素材 / 用我的素材，二选一。

    此前上传与素材选择埋在高级设置的“视频来源=本地文件”之后，用户找不到
    最关键的入口。这里把选择提到主区域：选“用我的素材”直接展开素材库与
    上传控件；选择结果与高级设置里的 video_source 双向同步。
    """
    st.subheader(tr("Material Section"))
    saved_source = str(config.app.get("video_source", "pexels") or "pexels")
    if saved_source != "local":
        # 记住最近一次非本地来源，切回“自动配素材”时恢复原选择。
        st.session_state["last_nonlocal_video_source"] = saved_source
    expected_choice = "local" if saved_source == "local" else "auto"
    if st.session_state.get("material_pickup_choice") != expected_choice:
        # 用户可能直接在高级设置里改了 video_source，这里保持区块显示一致。
        st.session_state["material_pickup_choice"] = expected_choice

    choice_labels = {
        "auto": tr("Material Source Auto"),
        "local": tr("Material Source Mine"),
    }
    choice = st.radio(
        tr("Material Source"),
        options=list(choice_labels),
        format_func=choice_labels.get,
        key="material_pickup_choice",
        horizontal=True,
        on_change=_material_pickup_choice_on_change,
    )
    st.caption(
        tr("Material Source Auto Help")
        if choice == "auto"
        else tr("Material Source Mine Help")
    )

    uploaded_files = []
    if choice == "local":
        params.video_source = "local"
        uploaded_files = _render_local_material_selectors()
    return uploaded_files


def _render_video_settings(panel, params):
    """渲染视频设置并返回本次选择的本地素材。"""
    uploaded_files = []
    with panel:
        with st.container(border=True):
            st.write(tr("Video Settings"))
            video_concat_modes = [
                (tr("Sequential"), "sequential"),
                (tr("Random"), "random"),
            ]
            video_source_labels = {
                "pexels": tr("Pexels"),
                "pixabay": tr("Pixabay"),
                "coverr": tr("Coverr"),
                "wavespeed": tr("WaveSpeed AI Video"),
                "volcengine_seedance": tr("Volcano Engine Seedance"),
                "ofox": tr("OFox AI Video"),
                "metaso_minimax": tr("Metaso MiniMax H3"),
                "muapi": tr("MuAPI AI Video"),
                "loomloom": tr("Shengsuan Cloud AI Video"),
                "openai_image": tr("OpenAI Compatible Text-to-Image"),
                "local": tr("Local file"),
            }
            saved_video_source_name = str(
                config.app.get("video_source", "pexels") or "pexels"
            )
            params.video_source = grouped_selectbox(
                tr("Video Source"),
                groups=(
                    (tr("Stock Video"), VIDEO_SOURCE_GROUPS["stock_video"]),
                    (tr("AI Video"), VIDEO_SOURCE_GROUPS["ai_video"]),
                    (tr("AI Image"), VIDEO_SOURCE_GROUPS["ai_image"]),
                    (tr("Local Material"), VIDEO_SOURCE_GROUPS["local"]),
                ),
                default_value=saved_video_source_name,
                key="video_source_select",
                format_func=video_source_labels.get,
                settings_label=tr("Configure Material Sources"),
                on_settings=_open_material_settings_dialog,
            )
            _set_runtime_config("app", "video_source", params.video_source)

            loomloom_video_capability = None
            if params.video_source == "loomloom":
                # 尽早读取缓存，使下方画面比例控件直接受当前 Profile 约束。
                # 首次输入 Key 后 Streamlit 会 rerun，此处随即加载一次。
                loomloom_video_capability = _load_loomloom_video_capability(
                    _effective_loomloom_api_token()
                )

            if params.video_source == "wavespeed":
                st.caption(tr("WaveSpeed AI Video Help"))
            if params.video_source == "volcengine_seedance":
                st.caption(tr("Volcano Engine Seedance Help"))
            if params.video_source == "ofox":
                st.caption(f"[OfoxAI]({OFOX_API_KEY_URL}) · {tr('OFox AI Video Help')}")
            if params.video_source == "metaso_minimax":
                st.caption(tr("Metaso MiniMax H3 Help"))
            if params.video_source == "muapi":
                st.caption(tr("MuAPI AI Video Help"))
            # 本地素材的选择器已提升为 Step B“素材”一等区块（_render_material_
            # pickup_section），避免同一组控件 key 在两处渲染导致状态冲突。
            # 这里保留来源切换与各来源的说明文案。

            # 文案顺序匹配会从关键词生成到最终合成全程保持叙事顺序，因此开启时
            # 顺序拼接是唯一符合实际执行逻辑的选项。同步控件值可避免界面仍显示
            # “随机拼接”，同时保留用户原选择，关闭后自动恢复。
            sync_script_order_concat_mode()
            selected_concat_mode = stable_selectbox(
                tr("Video Concat Mode"),
                options=[value for _, value in video_concat_modes],
                default_value=_saved_ui_choice(
                    "video_concat_mode",
                    [value for _, value in video_concat_modes],
                    VideoConcatMode.random.value,
                ),
                key="video_concat_mode_select",
                format_func=lambda value: dict(
                    (v, label) for label, v in video_concat_modes
                )[value],
                disabled=bool(st.session_state.get("match_materials_to_script", False)),
            )
            params.video_concat_mode = VideoConcatMode(selected_concat_mode)

            params.match_materials_to_script = st.checkbox(
                tr("Match Materials to Script Order"),
                help=tr("Match Materials to Script Order Help"),
                key="match_materials_to_script",
                on_change=sync_script_order_concat_mode,
            )
            _set_runtime_config(
                "app",
                "match_materials_to_script",
                params.match_materials_to_script,
            )
            # 顺序匹配开启时，sequential 是派生出的强制值，不应覆盖用户在关闭
            # 该功能时选择的拼接偏好；关闭后仍能恢复此前的 random/sequential。
            if not params.match_materials_to_script:
                _set_runtime_config(
                    "ui", "video_concat_mode", params.video_concat_mode.value
                )

            # 视频转场模式
            video_transition_modes = [
                (tr("None"), VideoTransitionMode.none.value),
                (tr("Shuffle"), VideoTransitionMode.shuffle.value),
                (tr("FadeIn"), VideoTransitionMode.fade_in.value),
                (tr("FadeOut"), VideoTransitionMode.fade_out.value),
                (tr("SlideIn"), VideoTransitionMode.slide_in.value),
                (tr("SlideOut"), VideoTransitionMode.slide_out.value),
                (tr("ZoomIn"), VideoTransitionMode.zoom_in.value),
                (tr("ZoomOut"), VideoTransitionMode.zoom_out.value),
            ]
            selected_transition_mode = stable_selectbox(
                tr("Video Transition Mode"),
                options=[value for _, value in video_transition_modes],
                default_value=_saved_ui_choice(
                    "video_transition_mode",
                    [value for _, value in video_transition_modes],
                    VideoTransitionMode.none.value,
                ),
                key="video_transition_mode_select",
                format_func=lambda value: dict(
                    (v, label) for label, v in video_transition_modes
                )[value],
            )
            params.video_transition_mode = VideoTransitionMode(selected_transition_mode)
            _set_runtime_config(
                "ui",
                "video_transition_mode",
                params.video_transition_mode.value,
            )

            video_aspect_ratios = [
                (tr("Portrait"), VideoAspect.portrait.value),
                (tr("Landscape"), VideoAspect.landscape.value),
            ]
            if loomloom_video_capability is not None:
                ratio_labels = {value: label for label, value in video_aspect_ratios}
                video_aspect_ratios = [
                    (ratio_labels[value], value)
                    for value in loomloom_video_capability.aspect_ratios
                ]
            # Coverr 库 99% 是 16:9 横屏,默认竖屏会让画面被大量黑边包围。
            # 用 source-specific widget key 让每个 source 各自记忆 aspect 选择:
            #   - 首次切到 coverr → 默认 Landscape(index=1)
            #   - 其他 source 沿用 Portrait(index=0)
            #   - 用户在某 source 下手动改过 aspect,session_state 会记住,
            #     下次回到同一 source 时尊重用户选择,不会再被强制覆盖。
            default_aspect_index = 1 if params.video_source == "coverr" else 0
            video_aspect_values = [value for _, value in video_aspect_ratios]
            video_aspect_config_key = f"video_aspect_{params.video_source}"
            selected_aspect_ratio = stable_selectbox(
                tr("Video Ratio"),
                options=video_aspect_values,
                default_value=_saved_ui_choice(
                    video_aspect_config_key,
                    video_aspect_values,
                    video_aspect_ratios[default_aspect_index][1],
                ),
                key=f"video_aspect_for_{params.video_source}",
                format_func=lambda value: dict(
                    (v, label) for label, v in video_aspect_ratios
                )[value],
                # R3：用户手动改画幅后，主题变化不再自动建议横竖屏。
                on_change=_mark_fine_aspect_manual,
            )
            params.video_aspect = VideoAspect(selected_aspect_ratio)
            _set_runtime_config(
                "ui", video_aspect_config_key, params.video_aspect.value
            )

            video_fit_modes = [
                (tr("Fill and Crop"), VideoFitMode.cover.value),
                (tr("Fit with Black Bars"), VideoFitMode.contain.value),
            ]
            selected_fit_mode = stable_selectbox(
                tr("Video Fit Mode"),
                options=[value for _, value in video_fit_modes],
                default_value=_saved_ui_choice(
                    "video_fit_mode",
                    [value for _, value in video_fit_modes],
                    VideoFitMode.cover.value,
                ),
                key="video_fit_mode_select",
                format_func=lambda value: dict(
                    (v, label) for label, v in video_fit_modes
                )[value],
                help=tr("Video Fit Mode Help"),
            )
            params.video_fit_mode = VideoFitMode(selected_fit_mode)
            _set_runtime_config(
                "ui", "video_fit_mode", params.video_fit_mode.value
            )

            # MiniMax H3 的远端时长范围是 4～15 秒。选择秘塔时使用完整能力
            # 范围，既避免 2/3 秒被按 4 秒计费，也让 WebUI 与 CLI、服务层一致。
            if params.video_source == "metaso_minimax":
                video_clip_durations = list(
                    range(
                        metaso_minimax.DEFAULT_MIN_DURATION_SECONDS,
                        metaso_minimax.DEFAULT_MAX_DURATION_SECONDS + 1,
                    )
                )
            elif params.video_source == "muapi":
                video_clip_durations = list(
                    range(
                        muapi.DEFAULT_MIN_DURATION_SECONDS,
                        muapi.DEFAULT_MAX_DURATION_SECONDS + 1,
                    )
                )
            else:
                video_clip_durations = [2, 3, 4, 5, 6, 7, 8, 9, 10]
            params.video_clip_duration = stable_selectbox(
                tr("Clip Duration"),
                options=video_clip_durations,
                default_value=_saved_ui_choice(
                    "video_clip_duration",
                    video_clip_durations,
                    5
                    if params.video_source in {"metaso_minimax", "muapi"}
                    else 3,
                ),
                key="video_clip_duration_select",
                help=tr("Clip Duration Help"),
            )
            _set_runtime_config(
                "ui", "video_clip_duration", params.video_clip_duration
            )
            clip_speed_key = localized_widget_key("video_clip_speed_slider")
            # session_state 可能来自旧任务、API 参数或旧版页面状态。控件创建前
            # 统一归一化，既保留合法选择，也确保 slider 始终收到 0.5～2.0
            # 范围内的有限浮点数。
            st.session_state[clip_speed_key] = utils.normalize_clip_speed(
                st.session_state.get(
                    clip_speed_key,
                    _saved_ui_number("video_clip_speed", 1.0, 0.5, 2.0),
                )
            )
            params.video_clip_speed = st.slider(
                tr("Clip Speed"),
                min_value=0.5,
                max_value=2.0,
                step=0.05,
                format="%.2fx",
                key=clip_speed_key,
                help=tr("Clip Speed Help"),
            )
            _set_runtime_config("ui", "video_clip_speed", params.video_clip_speed)
            video_codec_options = [
                (tr("Default Video Encoder"), DEFAULT_VIDEO_CODEC_OPTION),
                ("libx264 (CPU)", "libx264"),
                ("NVIDIA NVENC (h264_nvenc)", "h264_nvenc"),
                ("AMD AMF (h264_amf)", "h264_amf"),
                ("Intel QSV (h264_qsv)", "h264_qsv"),
                ("Windows MediaFoundation (h264_mf)", "h264_mf"),
                ("macOS VideoToolbox (h264_videotoolbox)", "h264_videotoolbox"),
            ]
            saved_video_codec = config.app.get(
                "video_codec", DEFAULT_VIDEO_CODEC_OPTION
            )
            saved_video_codec_values = [item[1] for item in video_codec_options]
            if saved_video_codec not in saved_video_codec_values:
                # 旧版本或手工配置可能留下无效值。UI 回到“默认”而不是替用户
                # 固定某个编码器，后端仍会按稳定策略解析为 libx264。
                saved_video_codec = DEFAULT_VIDEO_CODEC_OPTION
            selected_video_codec = stable_selectbox(
                tr("Video Encoder"),
                options=saved_video_codec_values,
                default_value=saved_video_codec,
                key="video_encoder_select",
                format_func=lambda value: dict(
                    (v, label) for label, v in video_codec_options
                )[value],
                help=tr("Video Encoder Help"),
            )
            if selected_video_codec == DEFAULT_VIDEO_CODEC_OPTION:
                # 默认模式不持久化具体编码器，让配置表达“跟随项目默认值”。
                _delete_runtime_config("app", "video_codec")
            else:
                _set_runtime_config("app", "video_codec", selected_video_codec)

            if params.video_source == "loomloom":
                _render_loomloom_video_settings(params)

            if params.video_source == "wavespeed":
                _render_wavespeed_video_settings(params)
            if params.video_source == "volcengine_seedance":
                _render_seedance_video_settings(params)
            if params.video_source == "ofox":
                _render_ofox_video_settings(params)
            if params.video_source == "metaso_minimax":
                _render_metaso_minimax_video_settings(params)
            if params.video_source == "muapi":
                _render_muapi_video_settings(params)
    return uploaded_files


def _render_wavespeed_video_settings(params):
    """
    渲染 WaveSpeed 生成数量估算与计费确认。

    生成按条计费，提交前必须让用户看到大致会生成多少段。估算完全在本地
    完成：用配音时长估算区间除以片段时长得到需要覆盖的片段数。素材流程
    本身按需逐段生成、凑够所需时长即停，因此实际生成数以运行时为准，
    估算只用于量级提示，不参与任务执行。
    """
    clip_duration = max(int(params.video_clip_duration or 1), 1)
    video_count = max(int(params.video_count or 1), 1)
    estimated_range = _estimate_voiceover_duration_range(
        str(params.video_script or ""),
        params.voice_rate,
    )
    if estimated_range:
        min_clips = max(math.ceil(estimated_range[0] * video_count / clip_duration), 1)
        max_clips = max(
            math.ceil(estimated_range[1] * video_count / clip_duration), min_clips
        )
        st.warning(
            tr("WaveSpeed Billing Notice").format(min=min_clips, max=max_clips)
        )
    else:
        st.warning(tr("WaveSpeed Billing Notice Without Script"))
    st.checkbox(
        tr("Confirm WaveSpeed Charge"),
        key="wavespeed_confirm_charge",
        help=tr("Confirm WaveSpeed Charge Help"),
    )


def _render_seedance_video_settings(params):
    """展示预计付费任务数量，并要求用户明确确认方舟生成费用。"""
    clip_duration = max(int(params.video_clip_duration or 1), 1)
    video_count = max(int(params.video_count or 1), 1)
    estimated_range = _estimate_voiceover_duration_range(
        str(params.video_script or ""), params.voice_rate
    )
    if estimated_range:
        min_clips = max(math.ceil(estimated_range[0] * video_count / clip_duration), 1)
        max_clips = max(
            math.ceil(estimated_range[1] * video_count / clip_duration), min_clips
        )
        st.warning(
            tr("Volcano Engine Seedance Billing Notice").format(
                min=min_clips, max=max_clips
            )
        )
    else:
        st.warning(tr("Volcano Engine Seedance Billing Notice Without Script"))
    st.checkbox(
        tr("Confirm Volcano Engine Seedance Charge"),
        key="volcengine_seedance_confirm_charge",
        help=tr("Confirm Volcano Engine Seedance Charge Help"),
    )


def _render_ofox_video_settings(params):
    """展示预计付费任务数量，并要求用户明确确认 OFox 生成费用。"""
    clip_duration = max(int(params.video_clip_duration or 1), 1)
    video_count = max(int(params.video_count or 1), 1)
    estimated_range = _estimate_voiceover_duration_range(
        str(params.video_script or ""), params.voice_rate
    )
    if estimated_range:
        min_clips = max(math.ceil(estimated_range[0] * video_count / clip_duration), 1)
        max_clips = max(
            math.ceil(estimated_range[1] * video_count / clip_duration), min_clips
        )
        st.warning(
            tr("OFox Billing Notice").format(min=min_clips, max=max_clips)
        )
    else:
        st.warning(tr("OFox Billing Notice Without Script"))
    st.checkbox(
        tr("Confirm OFox Charge"),
        key="ofox_confirm_charge",
        help=tr("Confirm OFox Charge Help"),
    )


def _render_metaso_minimax_video_settings(params):
    """展示预计付费任务数量，并要求用户确认秘塔 MiniMax 生成费用。"""
    clip_duration = max(int(params.video_clip_duration or 1), 1)
    video_count = max(int(params.video_count or 1), 1)
    voice_mode = st.session_state.get(
        localized_widget_key("voice_mode_control"),
        config.ui.get("voice_mode"),
    )
    if voice_mode == VOICE_MODE_UPLOAD:
        # 视频设置渲染在音频设置之前，此时无法可靠读取本轮新上传文件的实际
        # 时长。上传模式不再展示按脚本文字推算的数字，避免用户误以为一个
        # 5 秒音频也会按较长文案创建多个付费任务；运行时仍以文件真实时长为准。
        st.warning(
            tr("Metaso MiniMax Billing Notice Uploaded Audio").format(
                resolution=str(
                    config.app.get(
                        "metaso_minimax_resolution",
                        metaso_minimax.DEFAULT_RESOLUTION,
                    )
                    or metaso_minimax.DEFAULT_RESOLUTION
                ),
                duration=clip_duration,
                count=video_count,
            )
        )
    elif estimated_range := _estimate_voiceover_duration_range(
        str(params.video_script or ""), params.voice_rate
    ):
        min_clips = max(math.ceil(estimated_range[0] * video_count / clip_duration), 1)
        max_clips = max(
            math.ceil(estimated_range[1] * video_count / clip_duration), min_clips
        )
        st.warning(
            tr("Metaso MiniMax Billing Notice").format(
                min=min_clips,
                max=max_clips,
                resolution=str(
                    config.app.get(
                        "metaso_minimax_resolution",
                        metaso_minimax.DEFAULT_RESOLUTION,
                    )
                    or metaso_minimax.DEFAULT_RESOLUTION
                ),
            )
        )
    else:
        st.warning(tr("Metaso MiniMax Billing Notice Without Script"))
    st.checkbox(
        tr("Confirm Metaso MiniMax Charge"),
        key="metaso_minimax_confirm_charge",
        help=tr("Confirm Metaso MiniMax Charge Help"),
    )


def _render_muapi_video_settings(params):
    """Show an estimated MuAPI task count and require explicit billing consent."""
    clip_duration = max(int(params.video_clip_duration or 1), 1)
    video_count = max(int(params.video_count or 1), 1)
    if estimated_range := _estimate_voiceover_duration_range(
        str(params.video_script or ""), params.voice_rate
    ):
        min_clips = max(math.ceil(estimated_range[0] * video_count / clip_duration), 1)
        max_clips = max(
            math.ceil(estimated_range[1] * video_count / clip_duration), min_clips
        )
        st.warning(
            tr("MuAPI Billing Notice").format(min=min_clips, max=max_clips)
        )
    else:
        st.warning(tr("MuAPI Billing Notice Without Script"))
    st.checkbox(
        tr("Confirm MuAPI Charge"),
        key="muapi_confirm_charge",
        help=tr("Confirm MuAPI Charge Help"),
    )


def _estimate_voiceover_duration_range(
    text: str, voice_rate: float
) -> tuple[float, float] | None:
    """
    在本地估算完整配音时长，返回保守的上下界秒数。

    该估算只用于帮助用户在调用付费 TTS 前判断文案量级，不参与任务执行。
    中文、日文和韩文按字符速度估算，其它使用空格分词的语言按单词速度估算，
    再计入常见标点停顿。不同 Provider、音色和语气会造成实际偏差，因此界面
    必须展示区间而不是伪精确的单一结果。
    """
    normalized_text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not normalized_text:
        return None

    script_chars = re.findall(
        r"[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]",
        normalized_text,
    )
    remaining_text = re.sub(
        r"[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]",
        " ",
        normalized_text,
    )
    words = re.findall(r"\b[\w]+(?:[-'’][\w]+)*\b", remaining_text, re.UNICODE)
    punctuation_count = len(re.findall(r"[,，.。!?！？;；:：]", normalized_text))

    # 4.2 字/秒和 2.6 词/秒接近日常解说语速；标点按 0.12 秒加入轻微停顿。
    # voice_rate 只作为估算修正项。部分生成式 TTS 不严格执行倍率，所以最终
    # 仍保留 ±15% 区间，避免让用户误以为该值等同于服务端真实结果。
    base_seconds = len(script_chars) / 4.2 + len(words) / 2.6 + punctuation_count * 0.12
    if base_seconds <= 0:
        return None

    normalized_rate = max(float(voice_rate or 1.0), 0.1)
    estimated_seconds = base_seconds / normalized_rate
    return (
        round(max(estimated_seconds * 0.85, 1.0), 1),
        round(max(estimated_seconds * 1.15, 1.0), 1),
    )


def _get_voice_preview_sample(voice_name: str) -> str:
    """返回适合当前音色的短试听文案，不使用用户的完整视频文案。"""
    # ElevenLabs 音色缺少明确语言字段时，根据展示名称中的越南语字符选择
    # 试听文案，避免用明显不匹配的语言判断音色效果。
    if voice.is_elevenlabs_voice(voice_name):
        parts = voice_name.split(":", 2)
        display = parts[2] if len(parts) >= 3 else ""
        vietnamese_chars = set("àáâãèéêìíòóôõùúýăđơưÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝĂĐƠƯ")
        if any(char in vietnamese_chars for char in display):
            return "Xin chào, đây là đoạn âm thanh thử nghiệm giọng nói."
    return tr("Voice Example")


def _voice_preview_fingerprint(
    *,
    preview_type: str,
    content: str,
    tts_server: str,
    voice_name: str,
    voice_rate: float,
    voice_volume: float,
    provider_signature: dict,
) -> str:
    """生成试听缓存指纹，任一配音参数变化后自动让旧试听结果失效。"""
    payload = {
        "preview_type": preview_type,
        "content": content,
        "tts_server": tts_server,
        "voice_name": voice_name,
        "voice_rate": voice_rate,
        "voice_volume": voice_volume,
        "provider_signature": provider_signature,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _credential_signature(value: str) -> str:
    """
    生成只用于缓存失效判断的凭证摘要。

    摘要不会写入配置、日志或任务文件。用户修改 API Key 后摘要会变化，从而
    强制重新调用当前配音服务，避免旧试听缓存让无效的新凭证看起来可用。
    """
    normalized_value = str(value or "")
    if not normalized_value:
        return ""
    return hashlib.sha256(normalized_value.encode("utf-8")).hexdigest()


def _get_voxcpm_reference_audio() -> bytes | None:
    """Return the current session's normalized reference audio, if any."""
    payload = st.session_state.get(VOXCPM_REFERENCE_AUDIO_SESSION_KEY)
    if not isinstance(payload, dict):
        return None
    audio_bytes = payload.get("audio_bytes")
    return bytes(audio_bytes) if isinstance(audio_bytes, bytes) else None


def _get_voxcpm_reference_audio_digest() -> str:
    payload = st.session_state.get(VOXCPM_REFERENCE_AUDIO_SESSION_KEY)
    if not isinstance(payload, dict):
        return ""
    digest = payload.get("audio_digest")
    return str(digest) if isinstance(digest, str) else ""


def _get_voxcpm_prompt_audio() -> bytes | None:
    payload = st.session_state.get(VOXCPM_PROMPT_AUDIO_SESSION_KEY)
    if not isinstance(payload, dict):
        return None
    audio_bytes = payload.get("audio_bytes")
    return bytes(audio_bytes) if isinstance(audio_bytes, bytes) else None


def _get_voxcpm_prompt_audio_digest() -> str:
    payload = st.session_state.get(VOXCPM_PROMPT_AUDIO_SESSION_KEY)
    if not isinstance(payload, dict):
        return ""
    digest = payload.get("audio_digest")
    return str(digest) if isinstance(digest, str) else ""


def _get_voxcpm_prompt_text() -> str:
    return str(st.session_state.get(VOXCPM_PROMPT_TEXT_SESSION_KEY, "") or "").strip()


def _clear_voxcpm_separate_prompt_audio() -> None:
    st.session_state.pop("voxcpm_prompt_audio_uploader", None)
    st.session_state.pop(VOXCPM_PROMPT_AUDIO_SESSION_KEY, None)
    st.session_state.pop(VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY, None)


def _clear_voxcpm_prompt_state() -> None:
    _clear_voxcpm_separate_prompt_audio()
    _clear_voxcpm_prompt_transcript()
    st.session_state.pop(VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY, None)
    st.session_state.pop(VOXCPM_PROMPT_EXAMPLE_MODE_SESSION_KEY, None)


def _clear_voxcpm_prompt_transcript() -> None:
    st.session_state.pop(VOXCPM_PROMPT_TEXT_SESSION_KEY, None)


def _sync_voxcpm_prompt_example_mode(use_separate_prompt_audio: bool) -> None:
    """Invalidate the transcript whenever its effective example changes mode."""
    previous_mode = st.session_state.get(VOXCPM_PROMPT_EXAMPLE_MODE_SESSION_KEY)
    current_mode = bool(use_separate_prompt_audio)
    if previous_mode is not None and bool(previous_mode) != current_mode:
        _clear_voxcpm_prompt_transcript()
    st.session_state[VOXCPM_PROMPT_EXAMPLE_MODE_SESSION_KEY] = current_mode


def _get_voxcpm_effective_prompt_audio() -> bytes | None:
    if not st.session_state.get(VOXCPM_HIGH_FIDELITY_SESSION_KEY, False):
        return None
    if st.session_state.get(VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY, False):
        return _get_voxcpm_prompt_audio()
    return _get_voxcpm_reference_audio()


def _get_voxcpm_effective_prompt_audio_digest() -> str:
    if not st.session_state.get(VOXCPM_HIGH_FIDELITY_SESSION_KEY, False):
        return ""
    if st.session_state.get(VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY, False):
        return _get_voxcpm_prompt_audio_digest()
    return _get_voxcpm_reference_audio_digest()


def _get_voxcpm_prompt_validation_error() -> str:
    if not st.session_state.get(VOXCPM_HIGH_FIDELITY_SESSION_KEY, False):
        return ""
    upload_error = st.session_state.get(VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY)
    if upload_error:
        return str(upload_error)
    prompt_text = _get_voxcpm_prompt_text()
    if not prompt_text:
        return tr("VoxCPM Prompt Text Required")
    if (
        st.session_state.get(VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY, False)
        and not _get_voxcpm_prompt_audio()
    ):
        return tr("VoxCPM Prompt Pair Required")
    return ""


def _get_voxcpm_preview_validation_error(
    selected_tts_server: str,
    voice_name: str,
) -> str:
    if selected_tts_server != "voxcpm" and not voice.is_voxcpm_voice(voice_name):
        return ""
    reference_error = st.session_state.get(VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY)
    if reference_error:
        return str(reference_error)
    return _get_voxcpm_prompt_validation_error()


CLONE_MY_VOICE_TOGGLE_KEY = "clone_my_voice_toggle"
CLONE_MY_VOICE_RECORD_KEY = "clone_my_voice_record"
CLONE_MY_VOICE_UPLOAD_KEY = "clone_my_voice_upload"
CLONE_MY_VOICE_LAST_SOURCE_KEY = "clone_my_voice_last_source"


def _as_voxcpm_reference_upload(recorded_audio):
    """把 st.audio_input 的返回值适配成参考音频校验需要的上传文件对象。

    录音控件返回的是 WAV 字节流；统一补一个 .wav 文件名，让
    prepare_voxcpm_reference_audio 走明确的 WAV 转换路径。
    """

    class _NamedRecording:
        def __init__(self, payload):
            self._payload = payload

        @property
        def name(self) -> str:
            return "my-voice-recording.wav"

        @property
        def size(self) -> int:
            return len(self.getvalue())

        def getvalue(self) -> bytes:
            return bytes(self._payload.getvalue())

    if recorded_audio is None:
        return None
    return _NamedRecording(recorded_audio)


def _apply_voxcpm_setup(api_key: str, model_id: str, base_url: str) -> bool:
    """保存克隆服务的凭证配置；必填项缺失时返回 False 不落盘。"""
    api_key = str(api_key or "").strip()
    model_id = str(model_id or "").strip()
    base_url = str(base_url or "").strip().rstrip("/") or DEFAULT_VOXCPM_BASE_URL
    if not api_key or not model_id:
        return False
    _set_runtime_config("voxcpm", "api_key", api_key)
    _set_runtime_config("voxcpm", "model_id", model_id)
    _set_runtime_config("voxcpm", "base_url", base_url)
    return True


@st.dialog(tr("Clone Voice Setup Dialog Title"), width="medium")
def _render_voxcpm_setup_dialog() -> None:
    """克隆服务一键引导配置：注册 → 建 Key → 粘贴保存。

    计费原则（产品决策 2026-10-01）：付费模型与技能一律由客户自己的账号
    承担——VoxCPM 云服务走客户在面壁智能开放平台自己的 API Key，按量
    计费、自行充值；模型本身 Apache-2.0 开源，客户也可自行部署完全免费。
    """
    st.markdown(f"**1.** {tr('Clone Voice Setup Step 1')}")
    st.markdown(f"**2.** {tr('Clone Voice Setup Step 2')}")
    st.markdown(f"**3.** {tr('Clone Voice Setup Step 3')}")
    st.page_link(
        "https://platform.modelbest.cn",
        label=tr("Clone Voice Setup Platform Link"),
        icon=":material/open_in_new:",
    )
    st.info(tr("Clone Voice Setup Billing Note"))

    setup_api_key = st.text_input(
        tr("Clone Voice Setup API Key"),
        type="password",
        value=str(config.voxcpm.get("api_key", "") or ""),
        key="voxcpm_setup_api_key",
    )
    setup_model_id = st.text_input(
        tr("Clone Voice Setup Model ID"),
        value=str(config.voxcpm.get("model_id", "") or ""),
        key="voxcpm_setup_model_id",
        help=tr("Clone Voice Setup Model ID Help"),
        placeholder="VoxCPM-0.5B",
    )
    with st.expander(tr("Clone Voice Setup Advanced")):
        setup_base_url = st.text_input(
            tr("Clone Voice Setup Base URL"),
            value=str(config.voxcpm.get("base_url", "") or "")
            or DEFAULT_VOXCPM_BASE_URL,
            key="voxcpm_setup_base_url",
        )

    if st.button(
        tr("Clone Voice Setup Save"),
        type="primary",
        use_container_width=True,
        key="voxcpm_setup_save",
    ):
        if _apply_voxcpm_setup(setup_api_key, setup_model_id, setup_base_url):
            _flash(tr("Clone Voice Setup Saved"), icon="✅")
            st.rerun()
        else:
            st.warning(tr("Clone Voice Setup Need Key"))


def _render_clone_my_voice_panel() -> None:
    """创作流程内的「克隆我自己的声音」面板：录音或上传一段自己的声音。

    走 VoxCPM 参考音频链路（ref_audio），复用设置页的校验与暂存逻辑。
    录音和上传二选一，后提供的覆盖先前的；两个入口都为空时不主动清空
    已有样本（可能来自设置页或上一轮录音），只有用户明确清掉控件时才
    同步清除。这里不暴露 Provider、模型等专业概念——凭证配置仍由下方
    VoxCPM 设置块承载。
    """
    # 克隆模式只用 ref_audio：清掉设置页可能遗留的高保真提示对，否则提交
    # 时会因缺少 prompt 文本被校验拦下。
    st.session_state.pop(VOXCPM_HIGH_FIDELITY_SESSION_KEY, None)
    _clear_voxcpm_prompt_state()
    st.info(tr("Clone My Voice Reading Text"))
    recorded_audio = st.audio_input(
        tr("Clone My Voice Record"),
        key=CLONE_MY_VOICE_RECORD_KEY,
        help=tr("Clone My Voice Record Help"),
    )
    uploaded_audio = st.file_uploader(
        tr("Clone My Voice Upload"),
        type=list(voice.VOXCPM_REFERENCE_AUDIO_FILE_TYPES),
        key=CLONE_MY_VOICE_UPLOAD_KEY,
        help=tr("Clone My Voice Upload Help"),
    )
    # 录音优先：两个都有时以录音为准（录音是最直接的「我的声音」）。
    if recorded_audio is not None:
        _sync_voxcpm_reference_audio(
            _as_voxcpm_reference_upload(recorded_audio)
        )
        st.session_state[CLONE_MY_VOICE_LAST_SOURCE_KEY] = "record"
    elif uploaded_audio is not None:
        _sync_voxcpm_reference_audio(uploaded_audio)
        st.session_state[CLONE_MY_VOICE_LAST_SOURCE_KEY] = "upload"
    elif st.session_state.get(CLONE_MY_VOICE_LAST_SOURCE_KEY):
        # 用户把录音/上传控件清空了：同步清除样本，避免预览和生成继续用
        # 一个界面上已经看不到的旧声音。
        st.session_state.pop(CLONE_MY_VOICE_LAST_SOURCE_KEY, None)
        _sync_voxcpm_reference_audio(None)

    reference_audio = _get_voxcpm_reference_audio()
    reference_error = st.session_state.get(VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY)
    if reference_error:
        st.error(
            tr("VoxCPM Reference Audio Invalid").format(error=reference_error)
        )
    elif reference_audio:
        st.success(tr("Clone My Voice Ready"))
    else:
        st.warning(tr("Clone My Voice Need Sample"))

    # 已通过校验的样本可以命名保存，跨会话复用（storage/clone_voices）。
    if reference_audio:
        save_cols = st.columns([3, 1.2])
        clone_voice_name = save_cols[0].text_input(
            tr("Clone Voice Save Name"),
            key="clone_voice_save_name",
            placeholder=tr("Clone Voice Save Name Placeholder"),
        )
        if save_cols[1].button(
            tr("Clone Voice Save Button"),
            icon=":material/save:",
            use_container_width=True,
            key="clone_voice_save_button",
        ):
            payload = st.session_state.get(VOXCPM_REFERENCE_AUDIO_SESSION_KEY)
            wav_bytes = payload.get("audio_bytes") if isinstance(payload, dict) else None
            if wav_bytes:
                meta = clone_voices.save_clone_voice(
                    clone_voice_name,
                    wav_bytes,
                    duration=_clone_voice_duration(wav_bytes),
                )
                _flash(
                    tr("Clone Voice Saved Toast").format(name=meta["name"]),
                    icon=":material/check_circle:",
                )
                st.rerun()

    _render_saved_clone_voices_section()

    if not str(config.voxcpm.get("api_key", "") or "").strip() or not str(
        config.voxcpm.get("model_id", "") or ""
    ).strip():
        st.warning(tr("Clone My Voice Need Config"))
        if st.button(
            tr("Clone Voice Setup Button"),
            icon=":material/key:",
            use_container_width=True,
            key="clone_voice_setup_open",
        ):
            _render_voxcpm_setup_dialog()


def _clone_voice_duration(wav_bytes: bytes) -> float | None:
    """临时落盘量一下样本时长，供保存的音色列表展示；量不出就存 None。"""
    temp_path = os.path.join(
        utils.storage_dir("temp", create=True), f"clone-dur-{uuid4()}.wav"
    )
    try:
        with open(temp_path, "wb") as file:
            file.write(bytes(wav_bytes or b""))
        duration = voice.get_audio_duration(temp_path)
        return duration if isinstance(duration, (int, float)) else None
    except Exception:  # noqa: BLE001 — 时长仅用于展示，失败不影响保存
        return None
    finally:
        try:
            os.remove(temp_path)
        except OSError:
            pass


def _render_saved_clone_voices_section(source: str = "clone_panel") -> None:
    """已保存克隆音色列表：选用（载入会话）或删除。

    无论 VoxCPM 凭证是否就绪都展示列表——样本管理不该依赖云端状态；
    「使用」时若缺凭证，沿用克隆面板既有的一键配置引导。
    """
    saved_voices = clone_voices.list_clone_voices()
    if not saved_voices:
        if source == "voices_page":
            st.caption(tr("Clone Voices Empty Hint"))
        return

    st.markdown(f"**{tr('Clone Voice Saved List')}**")
    for meta in saved_voices:
        row_cols = st.columns([3, 1.2, 1])
        duration_text = (
            f" · {int(meta['duration'])}s" if meta.get("duration") else ""
        )
        row_cols[0].markdown(
            f"{meta['name']}"
            f"<span style='opacity:.55'> · {meta.get('audio_size', 0) // 1024} KB"
            f"{duration_text}</span>",
            unsafe_allow_html=True,
        )
        if row_cols[1].button(
            tr("Voices Use Button"),
            key=f"clone_voice_use_{meta['id']}_{source}",
            use_container_width=True,
        ):
            wav_bytes = clone_voices.load_clone_voice_audio(meta["id"])
            if wav_bytes:
                st.session_state[VOXCPM_REFERENCE_AUDIO_SESSION_KEY] = {
                    "upload_digest": "",
                    "audio_digest": meta.get("audio_digest", ""),
                    "audio_bytes": wav_bytes,
                }
                st.session_state.pop(VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY, None)
                # 进入克隆模式：服务固定 VoxCPM，音色由参考音频决定。
                _set_runtime_config("ui", "tts_server", "voxcpm")
                st.session_state[localized_widget_key("tts_server_select")] = "voxcpm"
                st.session_state[CLONE_MY_VOICE_TOGGLE_KEY] = True
                _flash(
                    tr("Clone Voice Use Applied Toast").format(name=meta["name"]),
                    icon=":material/check_circle:",
                )
                st.rerun()
            else:
                st.error(tr("VoxCPM Reference Audio Invalid").format(error="file missing"))
        if row_cols[2].button(
            tr("Clone Voice Delete Button"),
            key=f"clone_voice_delete_{meta['id']}_{source}",
            icon=":material/delete:",
            use_container_width=True,
        ):
            clone_voices.delete_clone_voice(meta["id"])
            _flash(tr("Clone Voice Deleted Toast"), icon=":material/delete:")
            st.rerun()


def _sync_voxcpm_reference_audio(uploaded_file) -> bytes | None:
    """Normalize a new upload once and keep only bounded WAV bytes in session."""
    if uploaded_file is None:
        st.session_state.pop(VOXCPM_REFERENCE_AUDIO_SESSION_KEY, None)
        st.session_state.pop(VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY, None)
        _clear_voxcpm_prompt_state()
        st.session_state.pop(VOXCPM_HIGH_FIDELITY_SESSION_KEY, None)
        return None

    upload_size = int(getattr(uploaded_file, "size", 0) or 0)
    if upload_size <= 0:
        st.session_state.pop(VOXCPM_REFERENCE_AUDIO_SESSION_KEY, None)
        _clear_voxcpm_prompt_state()
        st.session_state[VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY] = tr(
            "VoxCPM Reference Audio Empty"
        )
        return None
    if upload_size > voice.VOXCPM_REFERENCE_AUDIO_MAX_UPLOAD_BYTES:
        st.session_state.pop(VOXCPM_REFERENCE_AUDIO_SESSION_KEY, None)
        _clear_voxcpm_prompt_state()
        st.session_state[VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY] = tr(
            "VoxCPM Reference Audio Upload Too Large"
        ).format(limit=voice.VOXCPM_REFERENCE_AUDIO_MAX_UPLOAD_BYTES // (1024 * 1024))
        return None

    previous_digest = _get_voxcpm_reference_audio_digest()
    raw_audio = uploaded_file.getvalue()
    upload_digest = hashlib.sha256(raw_audio).hexdigest()
    cached = st.session_state.get(VOXCPM_REFERENCE_AUDIO_SESSION_KEY)
    if isinstance(cached, dict) and cached.get("upload_digest") == upload_digest:
        st.session_state.pop(VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY, None)
        return _get_voxcpm_reference_audio()

    try:
        with st.spinner(tr("Validating VoxCPM Reference Audio")):
            wav_audio = voice.prepare_voxcpm_reference_audio(
                raw_audio,
                Path(str(getattr(uploaded_file, "name", ""))).suffix,
            )
    except ValueError as exc:
        # Do not retain a prior clip after the user selects a replacement that
        # fails validation. Otherwise preview and generation could silently use
        # a different person's voice than the one currently shown in the UI.
        st.session_state.pop(VOXCPM_REFERENCE_AUDIO_SESSION_KEY, None)
        _clear_voxcpm_prompt_state()
        st.session_state[VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY] = str(exc)
        return None

    st.session_state[VOXCPM_REFERENCE_AUDIO_SESSION_KEY] = {
        "upload_digest": upload_digest,
        "audio_digest": hashlib.sha256(wav_audio).hexdigest(),
        "audio_bytes": wav_audio,
    }
    if (
        previous_digest != hashlib.sha256(wav_audio).hexdigest()
        and not st.session_state.get(VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY, False)
    ):
        _clear_voxcpm_prompt_transcript()
    st.session_state.pop(VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY, None)
    return bytes(wav_audio)


def _sync_voxcpm_prompt_audio(uploaded_file) -> bytes | None:
    """Normalize the optional delivery example without persisting its content."""
    if uploaded_file is None:
        st.session_state.pop(VOXCPM_PROMPT_AUDIO_SESSION_KEY, None)
        st.session_state.pop(VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY, None)
        return None

    upload_size = int(getattr(uploaded_file, "size", 0) or 0)
    if upload_size <= 0:
        st.session_state.pop(VOXCPM_PROMPT_AUDIO_SESSION_KEY, None)
        st.session_state[VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY] = tr(
            "VoxCPM Prompt Audio Empty"
        )
        return None
    if upload_size > voice.VOXCPM_REFERENCE_AUDIO_MAX_UPLOAD_BYTES:
        st.session_state.pop(VOXCPM_PROMPT_AUDIO_SESSION_KEY, None)
        st.session_state[VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY] = tr(
            "VoxCPM Prompt Audio Upload Too Large"
        ).format(limit=voice.VOXCPM_REFERENCE_AUDIO_MAX_UPLOAD_BYTES // (1024 * 1024))
        return None

    previous_digest = _get_voxcpm_prompt_audio_digest()
    raw_audio = uploaded_file.getvalue()
    upload_digest = hashlib.sha256(raw_audio).hexdigest()
    cached = st.session_state.get(VOXCPM_PROMPT_AUDIO_SESSION_KEY)
    if isinstance(cached, dict) and cached.get("upload_digest") == upload_digest:
        st.session_state.pop(VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY, None)
        return _get_voxcpm_prompt_audio()

    try:
        with st.spinner(tr("Validating VoxCPM Prompt Audio")):
            wav_audio = voice.prepare_voxcpm_reference_audio(
                raw_audio,
                Path(str(getattr(uploaded_file, "name", ""))).suffix,
            )
    except ValueError as exc:
        st.session_state.pop(VOXCPM_PROMPT_AUDIO_SESSION_KEY, None)
        st.session_state[VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY] = str(exc)
        return None

    st.session_state[VOXCPM_PROMPT_AUDIO_SESSION_KEY] = {
        "upload_digest": upload_digest,
        "audio_digest": hashlib.sha256(wav_audio).hexdigest(),
        "audio_bytes": wav_audio,
    }
    if previous_digest != hashlib.sha256(wav_audio).hexdigest():
        _clear_voxcpm_prompt_transcript()
    st.session_state.pop(VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY, None)
    return bytes(wav_audio)


def _get_voice_preview_provider_signature(tts_server: str) -> dict:
    """
    返回会影响试听结果的非敏感 Provider 配置。

    API Key 只以单向摘要参与缓存指纹，原始凭证不会进入缓存或日志。模型、
    服务地址、区域或凭证发生变化时都必须重新生成试听，否则界面可能继续播放
    旧 Provider 配置下的音频，让用户误判当前设置已经生效。
    """
    if tts_server == "azure-tts-v2":
        return {
            "speech_region": config.azure.get("speech_region", ""),
            "credential": _credential_signature(config.azure.get("speech_key", "")),
        }
    if tts_server == "siliconflow":
        return {
            "credential": _credential_signature(config.siliconflow.get("api_key", ""))
        }
    if tts_server == "gemini-tts":
        return {
            "credential": _credential_signature(config.app.get("gemini_api_key", ""))
        }
    if tts_server == "mimo-tts":
        return {"credential": _credential_signature(config.app.get("mimo_api_key", ""))}
    if tts_server == "minimax-tts":
        return {
            "base_url": voice.get_minimax_tts_endpoint(),
            "model_id": config.minimax_tts.get("model_id", ""),
            "voice_id": config.minimax_tts.get("voice_id", ""),
            "credential": _credential_signature(voice.get_minimax_tts_api_key()),
        }
    if tts_server == "elevenlabs":
        return {
            "model_id": config.elevenlabs.get("model_id", ""),
            "credential": _credential_signature(config.elevenlabs.get("api_key", "")),
        }
    if tts_server == "chatterbox":
        return {
            "base_url": config.chatterbox.get("base_url", ""),
            "model_id": config.chatterbox.get("model_id", ""),
            "credential": _credential_signature(config.chatterbox.get("api_key", "")),
        }
    if tts_server == "kokoro":
        return {
            "base_url": config.kokoro.get("base_url", ""),
            "model_id": config.kokoro.get("model_id", ""),
            "credential": _credential_signature(config.kokoro.get("api_key", "")),
        }
    if tts_server == "voxcpm":
        return {
            "base_url": config.voxcpm.get("base_url", ""),
            "model_id": config.voxcpm.get("model_id", ""),
            "voice_id": config.voxcpm.get("voice_id", "default"),
            "credential": _credential_signature(config.voxcpm.get("api_key", "")),
            "reference_audio": _get_voxcpm_reference_audio_digest(),
            "prompt_audio": _get_voxcpm_effective_prompt_audio_digest(),
            "prompt_text": _credential_signature(
                _get_voxcpm_prompt_text()
                if st.session_state.get(VOXCPM_HIGH_FIDELITY_SESSION_KEY, False)
                else ""
            ),
        }
    return {}


def _synthesize_voice_preview(
    *,
    content: str,
    preview_type: str,
    selected_tts_server: str,
    voice_name: str,
    voice_rate: float,
    voice_volume: float,
    voxcpm_reference_audio: bytes | None = None,
    voxcpm_prompt_audio: bytes | None = None,
    voxcpm_prompt_text: str = "",
) -> dict | None:
    """生成一次试听并转为内存缓存，临时文件不会跨会话长期保留。"""
    if selected_tts_server == "chatterbox":
        _sync_chatterbox_config_from_session_state()
    if selected_tts_server == "kokoro":
        _sync_kokoro_config_from_session_state()

    temp_dir = utils.storage_dir("temp", create=True)
    audio_file = os.path.join(temp_dir, f"tmp-voice-{str(uuid4())}.mp3")
    logger.info(
        f"generating {preview_type} voice preview: "
        f"voice={voice_name}, rate={voice_rate}, volume={voice_volume}, "
        f"text_length={len(content)}"
    )
    try:
        with config.try_runtime_config_lock() as lock_acquired:
            if not lock_acquired:
                return {"busy": True}
            tts_kwargs = {
                "text": content,
                "voice_name": voice_name,
                "voice_rate": voice_rate,
                "voice_file": audio_file,
                "voice_volume": voice_volume,
            }
            if voxcpm_reference_audio is not None:
                tts_kwargs["voxcpm_reference_audio"] = voxcpm_reference_audio
            if voxcpm_prompt_audio is not None:
                tts_kwargs["voxcpm_prompt_audio"] = voxcpm_prompt_audio
                tts_kwargs["voxcpm_prompt_text"] = voxcpm_prompt_text
            sub_maker = voice.tts(**tts_kwargs)
        if not sub_maker or not os.path.exists(audio_file):
            logger.error(f"{preview_type} voice preview did not produce an audio file")
            return None

        with open(audio_file, "rb") as file:
            audio_bytes = file.read()
        if not audio_bytes:
            logger.error(f"voice preview audio file is empty: {audio_file}")
            return None

        duration = voice.get_audio_duration(audio_file)
        if (
            not isinstance(duration, (int, float))
            or not math.isfinite(duration)
            or duration <= 0
        ):
            logger.warning(
                f"voice preview duration is unavailable: "
                f"preview_type={preview_type}, voice={voice_name}"
            )
            duration = None

        return {
            "audio_bytes": audio_bytes,
            "mime_type": _detect_audio_mime(audio_file, audio_bytes),
            "duration": duration,
            "preview_type": preview_type,
            "sub_maker": sub_maker,
            # 让位于音频面板之前的视频面板只采用与当前设置完全匹配的
            # 完整试听时长；短试听或旧文案绝不能改变推荐素材数。
            "content_digest": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "tts_server": selected_tts_server,
            "voice_name": voice_name,
            "voice_rate": float(voice_rate),
        }
    finally:
        # 浏览器播放器使用内存字节，文件读取完即可清理，避免频繁试听积累临时文件。
        try:
            os.remove(audio_file)
        except FileNotFoundError:
            pass
        except OSError as exc:
            # 清理失败不应覆盖真正的 TTS 响应或异常，但需要保留路径和系统错误，
            # 方便排查权限、只读文件系统等环境问题。
            logger.warning(
                f"failed to delete voice preview file {audio_file}: {str(exc)}"
            )


def _render_voice_preview(params, friendly_names, selected_tts_server, voice_name):
    """渲染低成本短试听、完整文案时长估算和按需完整配音预览。"""
    if not friendly_names:
        return

    script_content = str(params.video_script or "").strip()
    estimated_range = _estimate_voiceover_duration_range(
        script_content,
        params.voice_rate,
    )
    if estimated_range:
        st.caption(
            tr("Estimated Voiceover Duration").format(
                min=estimated_range[0],
                max=estimated_range[1],
            )
        )
    else:
        st.caption(tr("Voiceover Script Required"))

    sample_content = _get_voice_preview_sample(voice_name)
    provider_signature = _get_voice_preview_provider_signature(selected_tts_server)
    preview_validation_error = _get_voxcpm_preview_validation_error(
        selected_tts_server,
        voice_name,
    )
    preview_columns = st.columns(2)
    short_preview_requested = preview_columns[0].button(
        tr("Play Voice"),
        key="play_voice_button",
        icon=":material/graphic_eq:",
        use_container_width=True,
        disabled=bool(preview_validation_error),
    )
    full_preview_requested = preview_columns[1].button(
        tr("Generate Full Voiceover Preview"),
        key="generate_full_voiceover_preview_button",
        icon=":material/article:",
        help=tr("Full Voiceover Preview Cost Hint"),
        use_container_width=True,
        disabled=not bool(script_content) or bool(preview_validation_error),
    )

    preview_type = ""
    preview_content = ""
    if short_preview_requested:
        preview_type = "sample"
        preview_content = sample_content
    elif full_preview_requested:
        preview_type = "full"
        preview_content = script_content

    sample_fingerprint = _voice_preview_fingerprint(
        preview_type="sample",
        content=sample_content,
        tts_server=selected_tts_server,
        voice_name=voice_name,
        voice_rate=params.voice_rate,
        voice_volume=params.voice_volume,
        provider_signature=provider_signature,
    )
    full_fingerprint = (
        _voice_preview_fingerprint(
            preview_type="full",
            content=script_content,
            tts_server=selected_tts_server,
            voice_name=voice_name,
            voice_rate=params.voice_rate,
            voice_volume=params.voice_volume,
            provider_signature=provider_signature,
        )
        if script_content
        else ""
    )

    if preview_type:
        requested_fingerprint = (
            sample_fingerprint if preview_type == "sample" else full_fingerprint
        )
        cached_preview = st.session_state.get("voice_preview_audio")
        if (
            not cached_preview
            or cached_preview.get("fingerprint") != requested_fingerprint
        ):
            try:
                with st.spinner(tr("Synthesizing Voice")):
                    preview_result = _synthesize_voice_preview(
                        content=preview_content,
                        preview_type=preview_type,
                        selected_tts_server=selected_tts_server,
                        voice_name=voice_name,
                        voice_rate=params.voice_rate,
                        voice_volume=params.voice_volume,
                        voxcpm_reference_audio=(
                            _get_voxcpm_reference_audio()
                            if selected_tts_server == "voxcpm"
                            else None
                        ),
                        voxcpm_prompt_audio=(
                            _get_voxcpm_effective_prompt_audio()
                            if selected_tts_server == "voxcpm"
                            else None
                        ),
                        voxcpm_prompt_text=(
                            _get_voxcpm_prompt_text()
                            if selected_tts_server == "voxcpm"
                            else ""
                        ),
                    )
            except Exception as exc:
                logger.exception(f"failed to generate {preview_type} voice preview")
                st.error(tr("Voice Preview Failed").format(error=str(exc)))
            else:
                if preview_result and preview_result.get("busy"):
                    st.warning(tr("Voice Preview Busy"))
                elif preview_result:
                    preview_result["fingerprint"] = requested_fingerprint
                    st.session_state["voice_preview_audio"] = preview_result
                    if (
                        preview_type == "full"
                        and params.video_source == "loomloom"
                        and isinstance(preview_result.get("duration"), (int, float))
                        and math.isfinite(preview_result["duration"])
                        and preview_result["duration"] > 0
                    ):
                        # 视频设置先于音频设置渲染。完整试听成功后触发一次 rerun，
                        # 让上方素材数立刻按真实旁白时长重新推荐并刷新覆盖提示。
                        st.session_state["loomloom_video_scene_autofill_digest"] = (
                            preview_result["content_digest"]
                        )
                        st.rerun()
                else:
                    st.error(tr("Voice Preview No Audio"))

    cached_preview = st.session_state.get("voice_preview_audio")
    valid_fingerprints = {sample_fingerprint, full_fingerprint}
    if (
        cached_preview
        and cached_preview.get("fingerprint") in valid_fingerprints
        and cached_preview.get("audio_bytes")
    ):
        # 只在用户本次明确点击“试听音色”时自动播放。Streamlit 的其它控件
        # 也会触发页面 rerun；如果对缓存音频永久开启 autoplay，修改任意设置
        # 都可能让旧试听从头播放。完整试听继续保留手动播放，避免较长音频在
        # 生成完成后意外打断用户。
        should_autoplay = bool(
            short_preview_requested
            and cached_preview.get("preview_type") == "sample"
            and cached_preview.get("fingerprint") == sample_fingerprint
        )
        st.audio(
            cached_preview["audio_bytes"],
            format=cached_preview.get("mime_type", "audio/mp3"),
            autoplay=should_autoplay,
        )
        if cached_preview.get("preview_type") == "full":
            duration = cached_preview.get("duration")
            if isinstance(duration, (int, float)) and duration > 0:
                st.caption(
                    tr("Actual Voiceover Duration").format(duration=f"{duration:.1f}")
                )
            else:
                st.warning(tr("Voice Preview Duration Unavailable"))


def _get_reusable_full_voice_preview(params, voice_mode: str) -> dict | None:
    """
    返回与当前生成参数完全匹配的完整试听缓存。

    只复用完整文案试听，短音色样例永远不能进入正式任务。指纹统一覆盖文案、
    Provider、音色、语速、音量和非敏感配置摘要；任何参数变化都会自然回退到
    正常 TTS 流程。字幕时间轴和有效时长同样是必需条件，避免只复用音频后让
    Edge 字幕链路失去 SubMaker。
    """
    if voice_mode != VOICE_MODE_TTS:
        return None

    script_content = str(params.video_script or "").strip()
    selected_tts_server = config.ui.get("tts_server", "azure-tts-v1")
    if (
        not script_content
        or not params.voice_name
        # 正式视频会在 MoviePy 合成阶段统一应用配音音量；部分 Provider 又会
        # 在 TTS 阶段直接写入音量增益。非默认音量下复用试听可能造成二次增益，
        # 因此先保守回退原流程，避免为少量场景引入 Provider 特判。
        or not math.isclose(float(params.voice_volume), 1.0)
    ):
        return None

    expected_fingerprint = _voice_preview_fingerprint(
        preview_type="full",
        content=script_content,
        tts_server=selected_tts_server,
        voice_name=params.voice_name,
        voice_rate=params.voice_rate,
        voice_volume=params.voice_volume,
        provider_signature=_get_voice_preview_provider_signature(selected_tts_server),
    )
    cached_preview = st.session_state.get("voice_preview_audio")
    if (
        not cached_preview
        or cached_preview.get("fingerprint") != expected_fingerprint
        or cached_preview.get("preview_type") != "full"
        or not cached_preview.get("audio_bytes")
        or cached_preview.get("sub_maker") is None
    ):
        return None

    duration = cached_preview.get("duration")
    if (
        not isinstance(duration, (int, float))
        or not math.isfinite(duration)
        or duration <= 0
    ):
        return None

    return {
        "audio_bytes": bytes(cached_preview["audio_bytes"]),
        "duration": float(duration),
        "sub_maker": cached_preview["sub_maker"],
        "script": script_content,
        "voice_name": params.voice_name,
        "voice_rate": float(params.voice_rate),
        "voice_volume": float(params.voice_volume),
    }


def _sync_minimax_tts_api_key_input():
    """
    同步 MiniMax TTS 密码控件，并返回当前有效 Key。

    TTS 专用 Key 为空时允许复用 MiniMax LLM Key。共享 Key 只用于当前控件和
    请求，不自动复制到 [minimax_tts]，避免同一凭证在配置文件中重复维护。
    """
    widget_key = "minimax_tts_api_key_input"
    configured_key = str(config.minimax_tts.get("api_key", "") or "").strip()
    shared_key = str(
        config.app.get("minimax_api_key", "") or os.getenv("MINIMAX_API_KEY", "") or ""
    ).strip()
    effective_key = configured_key or shared_key
    had_widget_state = widget_key in st.session_state
    entered_key = str(st.session_state.get(widget_key, "") or "").strip()

    if not entered_key and effective_key:
        # 浏览器重连可能重放空密码状态。恢复已配置凭证，防止空值覆盖配置，
        # 同时确保当前 rerun 的试听请求可以直接使用有效 Key。
        st.session_state[widget_key] = effective_key
        entered_key = effective_key
        if had_widget_state:
            logger.debug("restored MiniMax TTS API key after empty session replay")
    elif not had_widget_state:
        st.session_state[widget_key] = effective_key
        entered_key = effective_key

    if entered_key and entered_key != effective_key:
        _set_runtime_config("minimax_tts", "api_key", entered_key)

    return entered_key


def _get_cached_minimax_voices(api_key: str, endpoint: str) -> list[dict[str, str]]:
    """按站点和凭证摘要读取当前会话中的 MiniMax 音色查询结果。"""
    cache = st.session_state.get("minimax_tts_voice_catalog_cache", {})
    cache_key = f"{endpoint}|{_credential_signature(api_key)}"
    cached_voices = cache.get(cache_key, [])
    return cached_voices if isinstance(cached_voices, list) else []


def _cache_minimax_voices(
    api_key: str,
    endpoint: str,
    voices: list[dict[str, str]],
):
    """缓存主动查询到的音色，避免普通控件 rerun 后重复请求 MiniMax。"""
    cache = st.session_state.setdefault("minimax_tts_voice_catalog_cache", {})
    cache_key = f"{endpoint}|{_credential_signature(api_key)}"
    cache[cache_key] = voices


def _render_minimax_tts_settings() -> tuple[list[str], dict[str, str]]:
    """渲染 MiniMax TTS 配置，并返回统一音色选择器使用的选项和文案。"""
    effective_api_key = _sync_minimax_tts_api_key_input()
    effective_api_key = st.text_input(
        tr("MiniMax TTS API Key"),
        type="password",
        key="minimax_tts_api_key_input",
    ).strip()

    dedicated_key = str(config.minimax_tts.get("api_key", "") or "").strip()
    minimax_tts_endpoints = [voice.MINIMAX_TTS_GLOBAL_URL, voice.MINIMAX_TTS_CN_URL]
    effective_endpoint = voice.get_minimax_tts_endpoint()
    if effective_endpoint not in minimax_tts_endpoints:
        effective_endpoint = voice.MINIMAX_TTS_GLOBAL_URL
    minimax_tts_base_url = stable_selectbox(
        tr("MiniMax TTS Endpoint"),
        options=minimax_tts_endpoints,
        default_value=effective_endpoint,
        key="minimax_tts_endpoint_select",
        # 复用 LLM Key 时必须跟随 LLM 所在区域，避免界面允许选择一个实际
        # 不会生效的地址；填写独立 TTS Key 后即可单独选择站点。
        disabled=not dedicated_key,
    )
    if dedicated_key:
        _set_runtime_config("minimax_tts", "base_url", minimax_tts_base_url)

    configured_model = config.minimax_tts.get(
        "model_id", voice.MINIMAX_TTS_DEFAULT_MODEL
    )
    if configured_model not in voice.MINIMAX_TTS_MODELS:
        configured_model = voice.MINIMAX_TTS_DEFAULT_MODEL
    minimax_tts_model = stable_selectbox(
        tr("MiniMax TTS Model"),
        options=list(voice.MINIMAX_TTS_MODELS),
        default_value=configured_model,
        key="minimax_tts_model_select",
    )
    _set_runtime_config("minimax_tts", "model_id", minimax_tts_model)

    if st.button(
        tr("Load MiniMax Voices"),
        key="load_minimax_voices_button",
        icon=":material/refresh:",
        use_container_width=True,
    ):
        try:
            available_voices = voice.get_minimax_voice_catalog(
                api_key=effective_api_key,
                endpoint=minimax_tts_base_url,
                voice_type="all",
            )
        except Exception as exc:
            # 这里必须把异常暴露给用户并记录日志。账号区域不匹配、Key 权限不足
            # 或网络失败都很常见，静默返回空列表会让用户误以为账号没有音色。
            logger.warning(f"load MiniMax voices failed: {exc}")
            st.error(tr("MiniMax Voices Load Failed").format(error=str(exc)))
        else:
            _cache_minimax_voices(
                effective_api_key,
                minimax_tts_base_url,
                available_voices,
            )
            st.success(tr("MiniMax Voices Loaded").format(count=len(available_voices)))

    available_voices = _get_cached_minimax_voices(
        effective_api_key,
        minimax_tts_base_url,
    )
    voice_labels = {
        f"minimax:{item['voice_id']}": (
            f"{item['voice_name']} ({item['voice_id']})"
            if item["voice_name"] != item["voice_id"]
            else item["voice_id"]
        )
        for item in available_voices
    }
    configured_voice_id = str(
        config.minimax_tts.get("voice_id", voice.MINIMAX_TTS_DEFAULT_VOICE)
        or voice.MINIMAX_TTS_DEFAULT_VOICE
    ).strip()
    configured_voice = f"minimax:{configured_voice_id}"
    # 尚未点击获取音色、接口暂时不可用或配置使用列表外克隆音色时，仍保留
    # 当前 Voice ID，确保原有生成流程不依赖远端音色查询结果。
    voice_labels.setdefault(configured_voice, configured_voice_id)
    return list(voice_labels), voice_labels


def _sync_elevenlabs_api_key_input():
    """
    同步 ElevenLabs 密码控件、持久化配置和环境变量，并返回当前有效 Key。

    Streamlit 在浏览器标签页连接到重启后的服务时，可能重放一个空的密码控件
    状态。这个空值无法与用户主动清空可靠区分，因此当配置文件或环境变量仍有
    Key 时，优先恢复有效值，防止空状态覆盖配置并确保本次 rerun 能立即加载
    音色。需要彻底删除 Key 时应修改配置文件或环境变量，避免重连误判。
    """
    widget_key = "elevenlabs_api_key_input"
    configured_key = str(config.elevenlabs.get("api_key", "") or "").strip()
    env_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    effective_key = configured_key or env_key
    had_widget_state = widget_key in st.session_state
    entered_key = str(st.session_state.get(widget_key, "") or "").strip()

    if not entered_key and effective_key:
        # 重连后的空状态不能覆盖有效凭证，同时必须在渲染音色列表之前恢复，
        # 否则配置文件虽然没有被清空，当前页面仍会使用空 Key 请求 ElevenLabs。
        st.session_state[widget_key] = effective_key
        entered_key = effective_key
        if had_widget_state:
            logger.debug("restored ElevenLabs API key after empty session replay")
    elif not had_widget_state:
        # 先初始化再创建控件，避免同时传 value 和 session_state 触发 Streamlit
        # 的默认值冲突警告；没有任何 Key 时初始化为空即可。
        st.session_state[widget_key] = entered_key

    if entered_key and entered_key != effective_key:
        # 用户主动输入的新值才落入 config.toml。环境变量作为有效值回填时不会
        # 被复制到文件，容器或部署平台注入的密钥仍只保留在运行环境中。
        for cache_key in list(st.session_state.keys()):
            if str(cache_key).startswith("elevenlabs_voices_"):
                del st.session_state[cache_key]
        _set_runtime_config("elevenlabs", "api_key", entered_key)

    return entered_key


def _sync_voxcpm_api_key_input():
    """恢复 VoxCPM 密码控件在重连时被 Streamlit 重放的空状态。"""
    widget_key = "voxcpm_api_key_input"
    configured_key = str(config.voxcpm.get("api_key", "") or "").strip()
    had_widget_state = widget_key in st.session_state
    entered_key = str(st.session_state.get(widget_key, "") or "").strip()

    if not entered_key and configured_key:
        # 浏览器重连可能重放空密码状态。保留已保存凭据，避免本次 rerun
        # 通过 _set_runtime_config 把 config.toml 中的有效 Key 覆盖为空。
        st.session_state[widget_key] = configured_key
        entered_key = configured_key
        if had_widget_state:
            logger.debug("restored VoxCPM API key after empty session replay")
    elif not had_widget_state:
        st.session_state[widget_key] = entered_key

    return entered_key


def _render_elevenlabs_api_key_input(label_key):
    """
    渲染 ElevenLabs TTS 与配乐共用的唯一 API Key 输入状态。

    同一页面若为 TTS 和配乐分别使用两个 widget key，Streamlit 会各自保留旧值，
    后渲染的输入框还会覆盖共享配置。这里统一使用一个 key，并集中处理环境变量
    回填、配置更新和音色缓存失效，确保界面显示与后台任务始终读取同一个值。
    """
    _sync_elevenlabs_api_key_input()
    return st.text_input(
        tr(label_key),
        type="password",
        key="elevenlabs_api_key_input",
    ).strip()


def _render_background_music_settings(params, elevenlabs_api_key_rendered=False):
    """渲染背景音乐来源与音量设置，并返回本次待保存的上传文件。"""
    uploaded_bgm_file = None
    previous_bgm_type = st.session_state.get("last_rendered_bgm_type")
    st.divider()
    bgm_options = [
        (tr("No Background Music"), ""),
        (tr("Random Background Music"), "random"),
        (tr("Preset Song"), "preset"),
        (tr("Custom Background Music"), "custom"),
        (tr("Sonilo Background Music"), "sonilo"),
        (tr("ElevenLabs Background Music"), "elevenlabs"),
    ]
    selected_bgm_type = stable_selectbox(
        tr("Background Music Source"),
        options=[value for _, value in bgm_options],
        default_value=_saved_ui_choice(
            "bgm_type",
            [value for _, value in bgm_options],
            "random",
        ),
        key="bgm_type_select",
        format_func=lambda value: dict((v, label) for label, v in bgm_options)[value],
    )
    params.bgm_type = selected_bgm_type
    _set_runtime_config("ui", "bgm_type", params.bgm_type)
    if params.bgm_type == "sonilo":
        configured_key = str(config.app.get("sonilo_api_key", "") or "").strip()
        effective_key = configured_key or os.getenv("SONILO_API_KEY", "").strip()
        entered_key = st.text_input(
            tr("Sonilo API Key"),
            value=effective_key,
            type="password",
            key="sonilo_api_key_input",
        ).strip()
        # 用户要求已配置的 Key 直接回填到密码输入框。配置值优先于环境变量；
        # 仅当用户确实修改输入或本来就使用配置时写回，避免把环境变量中的 Key
        # 在无操作的情况下复制进 config.toml。
        if configured_key or entered_key != effective_key:
            _set_runtime_config("app", "sonilo_api_key", entered_key)
    elif params.bgm_type == "elevenlabs":
        if elevenlabs_api_key_rendered or _voice_engine_key_was_rendered(
            "elevenlabs_api_key_input"
        ):
            # TTS 区域或设置弹窗的「声音引擎」分区已经渲染共享输入框时不再
            # 创建第二个同键控件；配乐区只提示去哪里改 Key，避免两个独立
            # session_state 值互相覆盖。
            st.caption(tr("Voice Engine Key In Settings"))
            st.button(
                tr("Configure Voice Engine Button"),
                key="bgm_open_voice_engine_button",
                icon=":material/settings:",
                on_click=_open_voice_engine_settings,
                use_container_width=True,
            )
        else:
            _render_elevenlabs_api_key_input("ElevenLabs Music API Key")

    bgm_volume_options = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    params.bgm_volume = stable_selectbox(
        tr("Background Music Volume"),
        options=bgm_volume_options,
        default_value=_saved_ui_choice("bgm_volume", bgm_volume_options, 0.2),
        key="bgm_volume_select",
        format_func=lambda value: f"{int(value * 100)}%",
        disabled=not params.bgm_type,
    )
    _set_runtime_config("ui", "bgm_volume", params.bgm_volume)
    bgm_enabled = bgm_service.should_use_bgm(params.bgm_type, params.bgm_volume)

    if params.bgm_type == "custom":
        uploaded_bgm_file = st.file_uploader(
            tr("Upload Background Music"),
            type=[
                extension.removeprefix(".")
                for extension in bgm_service.SUPPORTED_BGM_EXTENSIONS
            ],
            accept_multiple_files=False,
            key="custom_bgm_uploader",
            help=tr("Upload Background Music Help"),
            # Streamlit 默认会在控件上展示全局 200MB 上限。这里必须与服务层
            # 30MB 硬限制保持一致，避免界面允许选择、提交时才被服务端拒绝。
            max_upload_size=bgm_service.MAX_BGM_UPLOAD_BYTES // (1024 * 1024),
        )
        if uploaded_bgm_file is not None and bgm_enabled:
            try:
                safe_name = bgm_service.sanitize_upload_filename(uploaded_bgm_file.name)
                # Streamlit 在调整音量等任意控件后都会重新执行页面。使用内容哈希
                # 区分上传文件，并在当前会话内缓存完整解码结果，既不能只凭同名、
                # 同大小文件误用旧结果，也避免每次 rerun 都重复调用 FFmpeg。
                validation_key = (
                    safe_name,
                    uploaded_bgm_file.size,
                    hashlib.sha256(uploaded_bgm_file.getbuffer()).hexdigest(),
                )
                cached_validation = st.session_state.get("custom_bgm_validation")
                if (
                    not cached_validation
                    or cached_validation.get("key") != validation_key
                ):
                    try:
                        bgm_service.validate_bgm_upload(
                            uploaded_bgm_file.name, uploaded_bgm_file
                        )
                    except bgm_service.BgmUploadError as exc:
                        cached_validation = {
                            "key": validation_key,
                            "error": str(exc),
                            "error_type": "upload",
                        }
                        # 同一个文件指纹的失败结果会进入会话缓存，因此这里只在
                        # 首次真实执行校验时记录一次，避免普通控件 rerun 刷屏。
                        logger.warning(
                            "WebUI background music validation rejected: "
                            f"name={safe_name}, error={str(exc)}"
                        )
                    except bgm_service.BgmServiceError as exc:
                        cached_validation = {
                            "key": validation_key,
                            "error": str(exc),
                            "error_type": "service",
                        }
                        logger.error(
                            "WebUI background music validation failed: "
                            f"name={safe_name}, error={str(exc)}"
                        )
                    else:
                        cached_validation = {
                            "key": validation_key,
                            "error": "",
                            "error_type": "",
                        }
                    st.session_state["custom_bgm_validation"] = cached_validation

                if cached_validation.get("error"):
                    if cached_validation.get("error_type") == "service":
                        raise bgm_service.BgmServiceError(cached_validation["error"])
                    raise bgm_service.BgmUploadError(cached_validation["error"])
            except bgm_service.BgmUploadError:
                # 非法文件不能沿用上一次有效上传的名称，否则任务参数可能仍指向
                # 历史 BGM。保留 UploadedFile 返回值，让用户点击生成时仍会被最终
                # 服务端校验拦截，而不是静默生成一条没有背景音乐的视频。
                params.bgm_file = ""
                st.error(tr("Invalid Background Music"))
            except bgm_service.BgmServiceError:
                params.bgm_file = ""
                st.error(tr("Background Music Validation Failed"))
            else:
                # 完整解码校验通过后才展示播放器和“已就绪”。文件仍只在点击
                # 生成时持久化，用户仅预览或随后移除文件不会污染 storage/bgm。
                uploaded_mime_type = str(getattr(uploaded_bgm_file, "type", "") or "")
                preview_mime_type = (
                    uploaded_mime_type
                    if uploaded_mime_type.startswith("audio/")
                    else mimetypes.guess_type(safe_name)[0] or "audio/mpeg"
                )
                st.audio(uploaded_bgm_file, format=preview_mime_type)
                st.info(f"{tr('Background Music Ready')}: {safe_name}")
                params.bgm_file = safe_name

        # Streamlit 会在条件控件暂时不渲染时清理其 widget state。
        # 从其它 BGM 来源切回时用已持久化值恢复；同一来源下
        # 用户主动清空时 previous_bgm_type 不变，因此不会被旧值反弹。
        if previous_bgm_type != "custom":
            st.session_state["custom_bgm_file_input"] = _saved_ui_text(
                "custom_bgm_file"
            )
        custom_bgm_file = st.text_input(
            tr("Custom Background Music File"),
            key="custom_bgm_file_input",
            disabled=uploaded_bgm_file is not None,
        )
        _set_runtime_config(
            "ui", "custom_bgm_file", custom_bgm_file.strip()
        )
        if uploaded_bgm_file is None and custom_bgm_file and bgm_enabled:
            # 文件名由服务层映射到 storage/bgm 或 resource/songs 后校验，
            # UI 不接受两个白名单目录之外的任意路径。
            params.bgm_file = custom_bgm_file.strip()
        elif not bgm_enabled:
            # 上传控件继续保留用户已选择的文件，调高音量后的下一次 rerun 会自动
            # 完整校验；当前任务参数必须清空，避免 0 音量任务保存或解析该文件。
            params.bgm_file = ""

    if params.bgm_type == "preset":
        # 服务层已经统一完成扩展名、临时文件和符号链接校验。这里直接复用其
        # 结果，避免 UI 维护第二套枚举规则，后续新增格式时也不会出现差异。
        available_song_paths = bgm_service.list_builtin_bgm_files()
        songs_by_name = {
            os.path.basename(song_path): song_path for song_path in available_song_paths
        }
        available_songs = list(songs_by_name)
        if not available_songs:
            st.warning(tr("No Background Music Available"))
            params.bgm_file = ""
        else:
            default_preset_song = _saved_ui_text("preset_song", available_songs[0])
            requested_preset_song = st.session_state.get(
                localized_widget_key("preset_song_select"), default_preset_song
            )
            if requested_preset_song not in available_songs:
                # 历史任务或其它版本导出的设置可能引用当前安装中不存在的歌曲。
                # 明确提示后由 stable_selectbox 回退第一首，避免静默换歌。
                st.warning(tr("Selected Background Music Unavailable"))
            selected_song = stable_selectbox(
                tr("Preset Song"),
                options=available_songs,
                default_value=(
                    default_preset_song
                    if default_preset_song in available_songs
                    else available_songs[0]
                ),
                key="preset_song_select",
            )
            _set_runtime_config("ui", "preset_song", selected_song)
            # 用户选择歌曲后立即提供在线试听。播放器读取的是刚刚通过服务层
            # 白名单校验得到的真实路径，不接受页面输入的任意文件路径。
            selected_song_path = songs_by_name[selected_song]
            preview_mime_type = (
                mimetypes.guess_type(selected_song_path)[0] or "audio/mpeg"
            )
            preview_available = True
            try:
                # Streamlit 读取路径失败时会把 OSError 包装成内部异常，导致下面
                # 无法按文件错误处理。先自行读取字节，既保持播放器行为，也让
                # Docker 挂载短暂失效、权限变化等情况稳定落入可控分支。
                selected_song_bytes = Path(selected_song_path).read_bytes()
            except OSError as exc:
                preview_available = False
                # 文件可能在枚举后被其它进程删除。试听失败不能中断页面或视频
                # 参数编辑，但需要保留日志以便定位运行环境和挂载问题。
                logger.warning(
                    "failed to preview preset background music: "
                    f"name={selected_song}, error={str(exc)}"
                )
                st.warning(tr("Background Music Preview Failed"))
            else:
                st.audio(selected_song_bytes, format=preview_mime_type)
            if bgm_enabled and preview_available:
                params.bgm_file = selected_song
            else:
                params.bgm_file = ""

    if params.bgm_type == "sonilo":
        if previous_bgm_type != "sonilo":
            st.session_state["sonilo_bgm_prompt_input"] = _saved_ui_text(
                "sonilo_bgm_prompt",
                max_length=sonilo_service.MAX_PROMPT_LENGTH,
            )
        params.video_music_prompt = st.text_input(
            tr("Sonilo Music Prompt"),
            key="sonilo_bgm_prompt_input",
            max_chars=sonilo_service.MAX_PROMPT_LENGTH,
            help=tr("Sonilo Music Prompt Help"),
        ).strip()
        _set_runtime_config(
            "ui", "sonilo_bgm_prompt", params.video_music_prompt
        )
        if params.video_count > 1:
            st.warning(tr("Sonilo Multiple Videos Warning"))
        if st.button(
            tr("Test Sonilo Connection"),
            key="test_sonilo_connection_button",
            use_container_width=True,
        ):
            try:
                sonilo_service.test_connection()
            except sonilo_service.SoniloError as exc:
                logger.warning(f"Sonilo connection test failed: {exc}")
                st.error(tr("Sonilo Connection Test Failed").format(error=str(exc)))
            else:
                st.success(tr("Sonilo Connection Test Succeeded"))
    elif params.bgm_type == "elevenlabs":
        if previous_bgm_type != "elevenlabs":
            st.session_state["elevenlabs_music_prompt_input"] = _saved_ui_text(
                "elevenlabs_music_prompt",
                max_length=elevenlabs_music_service.MAX_PROMPT_LENGTH,
            )
        params.video_music_prompt = st.text_input(
            tr("ElevenLabs Music Prompt"),
            key="elevenlabs_music_prompt_input",
            max_chars=elevenlabs_music_service.MAX_PROMPT_LENGTH,
            help=tr("ElevenLabs Music Prompt Help"),
        ).strip()
        _set_runtime_config(
            "ui", "elevenlabs_music_prompt", params.video_music_prompt
        )
        if params.video_count > 1:
            st.warning(tr("ElevenLabs Multiple Videos Warning"))
        if st.button(
            tr("Test ElevenLabs Connection"),
            key="test_elevenlabs_music_connection_button",
            use_container_width=True,
        ):
            try:
                elevenlabs_music_service.test_connection()
            except elevenlabs_music_service.ElevenLabsPaidPlanRequiredError:
                st.error(tr("ElevenLabs Paid Plan Required"))
            except elevenlabs_music_service.ElevenLabsMusicError as exc:
                logger.warning(f"ElevenLabs connection test failed: {exc}")
                st.error(tr("ElevenLabs Connection Test Failed").format(error=str(exc)))
            else:
                st.success(tr("ElevenLabs Connection Test Succeeded"))
    if params.bgm_type == "sonilo" and bgm_enabled and not sonilo_service.is_enabled():
        # 音量为 0 时任务层不会生成或混合 Sonilo 配乐，因此无需提示 Key；
        # 该判断与任务入口共用服务层规则，避免界面提示和实际执行条件分叉。
        st.warning(tr("Sonilo API Key Required"))
    elif (
        params.bgm_type == "elevenlabs"
        and bgm_enabled
        and not elevenlabs_music_service.is_enabled()
    ):
        st.warning(tr("ElevenLabs API Key Required"))
    st.session_state["last_rendered_bgm_type"] = params.bgm_type
    return uploaded_bgm_file


def _open_voice_engine_settings() -> None:
    """供创作流程按钮使用：打开设置弹窗并定位到「声音引擎」分区。"""
    _open_settings_dialog("voice_engine")


def _mark_voice_engine_key_rendered(widget_key: str) -> None:
    """登记本轮已在「声音引擎」分区渲染的凭证控件键。

    设置弹窗先于页面内容渲染；ElevenLabs 配乐与配音共享同一个 Key 控件，
    创作流程凭此登记避免同一轮出现两个同键控件。
    """
    st.session_state.setdefault("_voice_engine_rendered_keys", set()).add(widget_key)


def _voice_engine_key_was_rendered(widget_key: str) -> bool:
    """判断本轮设置弹窗是否已经渲染了某个凭证控件。"""
    return widget_key in (
        st.session_state.get("_voice_engine_rendered_keys") or set()
    )


def _sync_voice_engine_provider_selection():
    """设置分区切换引擎后，同步创作流程控件与全局配置，两个入口永不漂移。"""
    provider = st.session_state.get(
        localized_widget_key("voice_engine_provider_select")
    )
    if provider not in dict(TTS_SERVER_OPTIONS):
        return
    _set_runtime_config("ui", "tts_server", provider)
    _set_stable_widget_value("tts_server_select", provider)
    st.session_state.pop(localized_widget_key("recommended_voice_select"), None)


def _on_tts_server_select_changed():
    """创作流程高级区切换引擎后，反向同步设置分区并刷新推荐位。"""
    provider = st.session_state.get(localized_widget_key("tts_server_select"))
    if provider in dict(TTS_SERVER_OPTIONS):
        _set_stable_widget_value("voice_engine_provider_select", provider)
    st.session_state.pop(localized_widget_key("recommended_voice_select"), None)


def _select_recommended_voice():
    """推荐位选择回调：写全局配置并同步高级区的引擎/音色控件状态。"""
    selected = st.session_state.get(localized_widget_key("recommended_voice_select"))
    if not selected or voice.is_no_voice(selected):
        return
    if selected == str(config.ui.get("voice_name", "") or ""):
        return
    # 推荐位除当前音色外只收录免费音色；选中即切到免费通道，保证开箱能用。
    _apply_global_voice_selection(FREE_TTS_SERVER, selected)


def _on_advanced_voice_selected():
    """高级区改选音色后，让推荐位在下一轮按最新配置重新初始化。"""
    st.session_state.pop(localized_widget_key("recommended_voice_select"), None)


# 推荐位最多展示的免费音色数量；当前音色始终排在第一位，不占此额度。
RECOMMENDED_FREE_VOICE_LIMIT = 8


def _recommended_voice_options(current_voice: str) -> list[str]:
    """主流程「推荐声音」短名单：当前音色 + 按界面语言的免费音色精选。

    免费音色来自 Edge TTS（Azure V1 预置），不需要任何凭证，保证推荐位
    选了就能用；配音风格模板的音色（亲切店主/专业解说等）优先进入推荐
    位，与「一句话出片」的推荐口径保持一致。
    """
    options = []
    if current_voice and not voice.is_no_voice(current_voice):
        options.append(current_voice)
    ui_language = str(st.session_state.get("ui_language", "") or "").lower()
    language_prefix = ui_language.split("-")[0] if ui_language else ""
    free_voices = [
        v
        for v in voice.get_all_azure_voices(filter_locals=None)
        if "V2" not in v
        and (not language_prefix or v.lower().startswith(language_prefix))
    ]
    template_order = [
        template.voice_name
        for template in output_templates.VOICE_TEMPLATES.values()
        if "V2" not in template.voice_name
    ]
    ordered = [v for v in template_order if v in free_voices]
    ordered += [v for v in free_voices if v not in set(template_order)]
    for candidate in ordered[:RECOMMENDED_FREE_VOICE_LIMIT]:
        if candidate not in options:
            options.append(candidate)
    if not options:
        options.append(_default_free_voice_for_language())
    return options


def _render_minimax_tts_config_section():
    """设置弹窗「声音引擎」分区的 MiniMax 配置（Key/站点/模型/音色目录）。

    原创作流程内联渲染的控件原样迁入，控件键不变；音色目录查询结果仍
    写共享会话缓存，创作流程与音色页继续复用同一份数据。
    """
    _mark_voice_engine_key_rendered("minimax_tts_api_key_input")
    effective_api_key = _sync_minimax_tts_api_key_input()
    effective_api_key = st.text_input(
        tr("MiniMax TTS API Key"),
        type="password",
        key="minimax_tts_api_key_input",
    ).strip()

    dedicated_key = str(config.minimax_tts.get("api_key", "") or "").strip()
    minimax_tts_endpoints = [voice.MINIMAX_TTS_GLOBAL_URL, voice.MINIMAX_TTS_CN_URL]
    effective_endpoint = voice.get_minimax_tts_endpoint()
    if effective_endpoint not in minimax_tts_endpoints:
        effective_endpoint = voice.MINIMAX_TTS_GLOBAL_URL
    minimax_tts_base_url = stable_selectbox(
        tr("MiniMax TTS Endpoint"),
        options=minimax_tts_endpoints,
        default_value=effective_endpoint,
        key="minimax_tts_endpoint_select",
        # 复用 LLM Key 时必须跟随 LLM 所在区域，避免界面允许选择一个实际
        # 不会生效的地址；填写独立 TTS Key 后即可单独选择站点。
        disabled=not dedicated_key,
    )
    if dedicated_key:
        _set_runtime_config("minimax_tts", "base_url", minimax_tts_base_url)

    configured_model = config.minimax_tts.get(
        "model_id", voice.MINIMAX_TTS_DEFAULT_MODEL
    )
    if configured_model not in voice.MINIMAX_TTS_MODELS:
        configured_model = voice.MINIMAX_TTS_DEFAULT_MODEL
    minimax_tts_model = stable_selectbox(
        tr("MiniMax TTS Model"),
        options=list(voice.MINIMAX_TTS_MODELS),
        default_value=configured_model,
        key="minimax_tts_model_select",
    )
    _set_runtime_config("minimax_tts", "model_id", minimax_tts_model)

    _mark_voice_engine_key_rendered("load_minimax_voices_button")
    if st.button(
        tr("Load MiniMax Voices"),
        key="load_minimax_voices_button",
        icon=":material/refresh:",
        use_container_width=True,
    ):
        try:
            available_voices = voice.get_minimax_voice_catalog(
                api_key=effective_api_key,
                endpoint=minimax_tts_base_url,
                voice_type="all",
            )
        except Exception as exc:
            # 这里必须把异常暴露给用户并记录日志。账号区域不匹配、Key 权限不足
            # 或网络失败都很常见，静默返回空列表会让用户误以为账号没有音色。
            logger.warning(f"load MiniMax voices failed: {exc}")
            st.error(tr("MiniMax Voices Load Failed").format(error=str(exc)))
        else:
            _cache_minimax_voices(
                effective_api_key,
                minimax_tts_base_url,
                available_voices,
            )
            st.success(tr("MiniMax Voices Loaded").format(count=len(available_voices)))


def _render_voice_engine_credential_sections(selected_tts_server: str):
    """按所选引擎渲染凭证/模型/地址配置；控件键与迁移前的创作流程一致。

    R1 拆层原则：需要懂技术才动的配置（Key、模型名、服务地址）属于设置
    页，一次配置处处生效；创作流程只保留引擎展示与「去配置」入口。
    """
    if selected_tts_server == "azure-tts-v2":
        _mark_voice_engine_key_rendered("azure_speech_region_input")
        _mark_voice_engine_key_rendered("azure_speech_key_input")
        saved_azure_speech_region = config.azure.get("speech_region", "")
        saved_azure_speech_key = config.azure.get("speech_key", "")
        azure_speech_region = st.text_input(
            tr("Speech Region"),
            value=saved_azure_speech_region,
            key="azure_speech_region_input",
        )
        azure_speech_key = st.text_input(
            tr("Speech Key"),
            value=saved_azure_speech_key,
            type="password",
            key="azure_speech_key_input",
        )
        _set_runtime_config("azure", "speech_region", azure_speech_region)
        _set_runtime_config("azure", "speech_key", azure_speech_key)

    if selected_tts_server == "gemini-tts":
        # Gemini TTS 与 Gemini LLM 共用同一份密钥；在音频面板提供直接入口，
        # 用户无需先切换 LLM Provider 才能完成语音配置。
        _mark_voice_engine_key_rendered("gemini_tts_api_key_input")
        gemini_tts_api_key = st.text_input(
            tr("Gemini API Key"),
            value=config.app.get("gemini_api_key", ""),
            type="password",
            key="gemini_tts_api_key_input",
        )
        _set_runtime_config("app", "gemini_api_key", gemini_tts_api_key)

    if selected_tts_server == "siliconflow":
        _mark_voice_engine_key_rendered("siliconflow_api_key_input")
        saved_siliconflow_api_key = config.siliconflow.get("api_key", "")
        siliconflow_api_key = st.text_input(
            tr("SiliconFlow API Key"),
            value=saved_siliconflow_api_key,
            type="password",
            key="siliconflow_api_key_input",
        )
        _set_runtime_config("siliconflow", "api_key", siliconflow_api_key)

    # Xiaomi MiMo TTS 复用 MiMo LLM provider 的 API Key。这样用户如果
    # 同时使用 MiMo 生成文案和语音，只需要维护一份密钥。
    if selected_tts_server == "mimo-tts":
        _mark_voice_engine_key_rendered("mimo_tts_api_key_input")
        saved_mimo_api_key = config.app.get("mimo_api_key", "")
        mimo_api_key = st.text_input(
            tr("MiMo API Key"),
            value=saved_mimo_api_key,
            type="password",
            key="mimo_tts_api_key_input",
        )
        _set_runtime_config("app", "mimo_api_key", mimo_api_key)

    if selected_tts_server == "elevenlabs":
        _render_elevenlabs_api_key_input("ElevenLabs API Key")
        _mark_voice_engine_key_rendered("elevenlabs_api_key_input")
        _mark_voice_engine_key_rendered("elevenlabs_model_select")
        _elevenlabs_models = [
            "eleven_multilingual_v2",
            "eleven_flash_v2_5",
            "eleven_v3",
        ]
        saved_elevenlabs_model = config.elevenlabs.get(
            "model_id", "eleven_multilingual_v2"
        )
        if saved_elevenlabs_model not in _elevenlabs_models:
            saved_elevenlabs_model = "eleven_multilingual_v2"
        elevenlabs_model = stable_selectbox(
            tr("ElevenLabs Model"),
            options=_elevenlabs_models,
            default_value=saved_elevenlabs_model,
            key="elevenlabs_model_select",
        )
        _set_runtime_config("elevenlabs", "model_id", elevenlabs_model)

    if selected_tts_server == "minimax-tts":
        _render_minimax_tts_config_section()

    if selected_tts_server == "fish_audio":
        _mark_voice_engine_key_rendered("fish_audio_api_key_input")
        _mark_voice_engine_key_rendered("fish_audio_model_select")
        saved_fish_api_key = (
            config.fish_audio.get("api_key", "")
            if hasattr(config, "fish_audio") and isinstance(config.fish_audio, dict)
            else ""
        )
        fish_audio_api_key = st.text_input(
            tr("Fish Audio API Key"),
            value=saved_fish_api_key,
            type="password",
            key="fish_audio_api_key_input",
        )
        _set_runtime_config("fish_audio", "api_key", fish_audio_api_key)

        _fish_audio_models = [
            "s2.1-pro-free",
            "s2.1-pro",
            "s2-pro",
        ]
        saved_fish_model = (
            config.fish_audio.get("model", "s2.1-pro-free")
            if hasattr(config, "fish_audio") and isinstance(config.fish_audio, dict)
            else "s2.1-pro-free"
        )
        if saved_fish_model not in _fish_audio_models:
            saved_fish_model = "s2.1-pro-free"
        fish_model = stable_selectbox(
            tr("Fish Audio Model"),
            options=_fish_audio_models,
            default_value=saved_fish_model,
            key="fish_audio_model_select",
        )
        _set_runtime_config("fish_audio", "model", fish_model)

    # ModelBest hosts VoxCPM behind its streaming Audio Speech API.
    # The fixed provider endpoint is still editable for compatible
    # gateways, while the user only has to supply an API key and a
    # speech_synthesis-capable model id for the standard platform.
    if selected_tts_server == "voxcpm":
        _mark_voice_engine_key_rendered("voxcpm_api_key_input")
        _mark_voice_engine_key_rendered("voxcpm_model_id_input")
        _mark_voice_engine_key_rendered("voxcpm_base_url_input")
        _sync_voxcpm_api_key_input()
        voxcpm_api_key = st.text_input(
            tr("VoxCPM API Key"),
            type="password",
            key="voxcpm_api_key_input",
        )
        _set_runtime_config("voxcpm", "api_key", voxcpm_api_key)

        voxcpm_model = st.text_input(
            tr("VoxCPM Model ID"),
            value=config.voxcpm.get("model_id", ""),
            key="voxcpm_model_id_input",
            placeholder=tr("VoxCPM Model ID Placeholder"),
        )
        _set_runtime_config("voxcpm", "model_id", voxcpm_model.strip())

        voxcpm_base_url = st.text_input(
            tr("VoxCPM Base URL"),
            value=config.voxcpm.get("base_url") or DEFAULT_VOXCPM_BASE_URL,
            key="voxcpm_base_url_input",
            placeholder=DEFAULT_VOXCPM_BASE_URL,
        )
        _set_runtime_config(
            "voxcpm",
            "base_url",
            (voxcpm_base_url or DEFAULT_VOXCPM_BASE_URL).strip().rstrip("/"),
        )

    # Chatterbox (self-hosted, OpenAI-compatible)
    if selected_tts_server == "chatterbox":
        _mark_voice_engine_key_rendered("chatterbox_base_url_input")
        _mark_voice_engine_key_rendered("chatterbox_api_key_input")
        _mark_voice_engine_key_rendered("chatterbox_model_input")
        _mark_voice_engine_key_rendered("chatterbox_voices_input")
        chatterbox_base_url = st.text_input(
            tr("Chatterbox Base URL"),
            value=config.chatterbox.get("base_url") or DEFAULT_CHATTERBOX_BASE_URL,
            key="chatterbox_base_url_input",
            placeholder=tr("Chatterbox Base URL Placeholder"),
        )
        _set_runtime_config(
            "chatterbox", "base_url", (chatterbox_base_url or "").strip()
        )

        chatterbox_api_key = st.text_input(
            tr("Chatterbox API Key"),
            value=config.chatterbox.get("api_key", ""),
            type="password",
            key="chatterbox_api_key_input",
        )
        _set_runtime_config("chatterbox", "api_key", chatterbox_api_key)

        chatterbox_model = st.text_input(
            tr("Chatterbox Model"),
            value=config.chatterbox.get("model_id") or DEFAULT_CHATTERBOX_MODEL,
            key="chatterbox_model_input",
        )
        _set_runtime_config(
            "chatterbox",
            "model_id",
            (chatterbox_model or DEFAULT_CHATTERBOX_MODEL).strip(),
        )

        _saved_chatterbox_voices = (
            _parse_chatterbox_voices(config.chatterbox.get("voices"))
            or DEFAULT_CHATTERBOX_VOICES
        )
        if isinstance(_saved_chatterbox_voices, list):
            _saved_chatterbox_voices = ", ".join(_saved_chatterbox_voices)
        chatterbox_voices = st.text_input(
            tr("Chatterbox Voices"),
            value=str(_saved_chatterbox_voices or ""),
            key="chatterbox_voices_input",
            placeholder=tr("Chatterbox Voices Placeholder"),
        )
        _set_runtime_config(
            "chatterbox",
            "voices",
            _parse_chatterbox_voices(chatterbox_voices),
        )

    # Kokoro (self-hosted, OpenAI-compatible; voices listed from the server when left empty)
    if selected_tts_server == "kokoro":
        _mark_voice_engine_key_rendered("kokoro_base_url_input")
        _mark_voice_engine_key_rendered("kokoro_api_key_input")
        _mark_voice_engine_key_rendered("kokoro_model_input")
        _mark_voice_engine_key_rendered("kokoro_voices_input")
        kokoro_base_url = st.text_input(
            tr("Kokoro Base URL"),
            value=config.kokoro.get("base_url") or DEFAULT_KOKORO_BASE_URL,
            key="kokoro_base_url_input",
            placeholder=tr("Kokoro Base URL Placeholder"),
        )
        _set_runtime_config("kokoro", "base_url", (kokoro_base_url or "").strip())

        kokoro_api_key = st.text_input(
            tr("Kokoro API Key"),
            value=config.kokoro.get("api_key", ""),
            type="password",
            key="kokoro_api_key_input",
        )
        _set_runtime_config("kokoro", "api_key", kokoro_api_key)

        kokoro_model = st.text_input(
            tr("Kokoro Model"),
            value=config.kokoro.get("model_id") or DEFAULT_KOKORO_MODEL,
            key="kokoro_model_input",
        )
        _set_runtime_config(
            "kokoro",
            "model_id",
            (kokoro_model or DEFAULT_KOKORO_MODEL).strip(),
        )

        _saved_kokoro_voices = (
            _parse_chatterbox_voices(config.kokoro.get("voices"))
            or DEFAULT_KOKORO_VOICES
        )
        if isinstance(_saved_kokoro_voices, list):
            _saved_kokoro_voices = ", ".join(_saved_kokoro_voices)
        kokoro_voices = st.text_input(
            tr("Kokoro Voices"),
            value=str(_saved_kokoro_voices or ""),
            key="kokoro_voices_input",
            placeholder=tr("Kokoro Voices Placeholder"),
        )
        _set_runtime_config(
            "kokoro",
            "voices",
            _parse_chatterbox_voices(kokoro_voices),
        )


def _render_voice_engine_settings(panel):
    """设置弹窗「声音引擎」分区：承接从创作流程迁出的凭证与模型配置。

    R1 拆层：配音服务的密钥、模型、地址属于一次配置处处生效的设置项，
    不再出现在「做视频」主流程。控件键与迁移前完全一致，历史会话状态
    与密钥备份流程不受影响。
    """
    with panel:
        st.caption(tr("Voice Engine Settings Hint"))
        tts_server_values = [server_value for server_value, _ in TTS_SERVER_OPTIONS]
        saved_engine = config.ui.get("tts_server", "azure-tts-v1")
        if saved_engine not in tts_server_values:
            saved_engine = "azure-tts-v1"
        engine_provider = stable_selectbox(
            tr("Voiceover Service"),
            options=tts_server_values,
            default_value=saved_engine,
            key="voice_engine_provider_select",
            format_func=lambda value: dict(TTS_SERVER_OPTIONS)[value],
            on_change=_sync_voice_engine_provider_selection,
        )
        if engine_provider == FREE_TTS_SERVER:
            st.info(tr("Voice Engine Free Hint"))
        if not voice.is_tts_server_ready(engine_provider):
            st.warning(tr("TTS Server Not Ready Warning"))
        provider_tips = get_tts_provider_tips(engine_provider)
        if provider_tips:
            st.info(provider_tips)
        _render_voice_engine_credential_sections(engine_provider)


def _render_audio_settings(panel, params):
    """渲染音频设置并返回上传音频与当前配音模式。

    R1 拆层：主流程只保留三个决策点——推荐声音（试听）、克隆我的声音、
    高级折叠区；引擎凭证（密钥/模型/地址）全部迁入设置弹窗的「声音引擎」
    分区，创作流程只展示当前引擎与就绪状态。所有原控件键保持不变。
    """
    with panel:
        with st.container(border=True):
            st.write(tr("Audio Settings"))

            # 配音方式是音频设置的一级状态，负责明确区分自动配音、用户上传和无配音。
            # 旧配置没有 voice_mode 时，根据原 tts_server 的无配音哨兵保持兼容。
            saved_tts_server = config.ui.get("tts_server", "azure-tts-v1")
            saved_voice_mode = config.ui.get("voice_mode")
            if saved_voice_mode not in {
                VOICE_MODE_TTS,
                VOICE_MODE_UPLOAD,
                VOICE_MODE_NONE,
            }:
                saved_voice_mode = (
                    VOICE_MODE_NONE
                    if saved_tts_server == voice.NO_VOICE_NAME
                    else VOICE_MODE_TTS
                )
            voice_mode_options = [VOICE_MODE_TTS, VOICE_MODE_UPLOAD, VOICE_MODE_NONE]
            voice_mode_labels = {
                VOICE_MODE_TTS: tr("Automatic Voiceover"),
                VOICE_MODE_UPLOAD: tr("Upload Voiceover"),
                VOICE_MODE_NONE: tr("No Voiceover"),
            }
            voice_mode = stable_segmented_control(
                tr("Voiceover Mode"),
                options=voice_mode_options,
                default_value=saved_voice_mode,
                key="voice_mode_control",
                format_func=lambda value: voice_mode_labels[value],
                width="stretch",
            )
            _set_runtime_config("ui", "voice_mode", voice_mode)
            tts_mode_enabled = voice_mode == VOICE_MODE_TTS

            # Provider 下拉只负责选择自动配音服务；无配音已经由上方模式控制，
            # 不再作为 TTS Provider 混入列表，避免两个入口表达同一状态。
            tts_servers = list(TTS_SERVER_OPTIONS)
            tts_server_values = [server_value for server_value, _ in tts_servers]

            # 引擎选择提前到渲染前解析：控件状态在脚本运行前已更新，直接读
            # 会话即可拿到用户刚切换的引擎，推荐位与高级位共用同一结论。
            provider_widget_key = localized_widget_key("tts_server_select")
            selected_tts_server = st.session_state.get(provider_widget_key)
            if selected_tts_server not in tts_server_values:
                if saved_tts_server in tts_server_values:
                    selected_tts_server = saved_tts_server
                else:
                    selected_tts_server = "azure-tts-v1"

            # 克隆开关状态同样先读会话再渲染，保证同一轮 rerun 的引擎解析
            # 与界面展示一致。
            use_my_voice = tts_mode_enabled and bool(
                st.session_state.get(CLONE_MY_VOICE_TOGGLE_KEY, False)
            )

            if tts_mode_enabled and use_my_voice:
                # 克隆模式固定走 VoxCPM：音色来自用户的声音样本，不再选服务。
                selected_tts_server = "voxcpm"
            _set_runtime_config("ui", "tts_server", selected_tts_server)

            # ---- 音色目录与默认音色解析（渲染控件前的纯计算） ----
            # 目录读取与音色页共用 _get_voices_page_catalog，两个入口看到的
            # 音色集合完全一致；凭证输入已由设置弹窗「声音引擎」分区承载。
            saved_voice_name = config.ui.get("voice_name", "")
            minimax_voice_labels = {}
            filtered_voices = []
            if tts_mode_enabled:
                filtered_voices, minimax_voice_labels = _get_voices_page_catalog(
                    selected_tts_server, saved_voice_name
                )

            # 音色文案统一由 _friendly_voice_label 生成（中文界面显示
            # 「晓晓 · 中文（简体，中国） · 女声」），与音色选择页同一口径；
            # 渲染期一次性算好，format_func 回调只做字典查找。
            friendly_names = {
                v: _friendly_voice_label(v, minimax_voice_labels)
                for v in filtered_voices
            }

            # Gemini 旧目录把推测的性别放在值里（例如 Charon-Male）。按基础
            # voice name 映射到新的官方风格值，升级后继续保留用户原来的音色。
            if (
                selected_tts_server == "gemini-tts"
                and saved_voice_name not in friendly_names
            ):
                saved_gemini_voice = voice.parse_gemini_voice_name(saved_voice_name)
                saved_voice_name = next(
                    (
                        candidate
                        for candidate in filtered_voices
                        if voice.parse_gemini_voice_name(candidate)
                        == saved_gemini_voice
                    ),
                    saved_voice_name,
                )

            saved_voice_name_index = 0

            # 检查保存的声音是否在当前筛选的声音列表中
            if saved_voice_name in friendly_names:
                saved_voice_name_index = list(friendly_names.keys()).index(
                    saved_voice_name
                )
            else:
                # 如果不在，则根据当前UI语言选择一个默认声音
                for i, v in enumerate(filtered_voices):
                    if v.lower().startswith(st.session_state["ui_language"].lower()):
                        saved_voice_name_index = i
                        break

            # 如果没有找到匹配的声音，使用第一个声音
            if saved_voice_name_index >= len(friendly_names) and friendly_names:
                saved_voice_name_index = 0

            resolved_default_voice = (
                list(friendly_names.keys())[saved_voice_name_index]
                if friendly_names
                else ""
            )

            # ---- 主流程决策点 1：推荐声音（自动配音时） ----
            if tts_mode_enabled and not use_my_voice and friendly_names:
                recommended_options = _recommended_voice_options(resolved_default_voice)
                recommended_friendly_names = dict(friendly_names)
                stable_selectbox(
                    tr("Recommended Voice"),
                    options=recommended_options,
                    default_value=recommended_options[0],
                    key="recommended_voice_select",
                    format_func=lambda value: recommended_friendly_names.get(
                        value,
                        _friendly_voice_label(value, minimax_voice_labels),
                    ),
                    help=tr("Recommended Voice Help"),
                    on_change=_select_recommended_voice,
                )

            # ---- 主流程决策点 2：克隆我的声音 ----
            if tts_mode_enabled:
                use_my_voice = st.toggle(
                    tr("Clone My Voice Toggle"),
                    value=False,
                    key=CLONE_MY_VOICE_TOGGLE_KEY,
                    help=tr("Clone My Voice Toggle Help"),
                )
                if use_my_voice:
                    _render_clone_my_voice_panel()

            # 当前引擎展示：主流程只告诉用户「现在用什么引擎、能不能用」，
            # 凭证配置一键跳到设置弹窗的「声音引擎」分区。
            if tts_mode_enabled and not use_my_voice:
                engine_label = TTS_SERVER_LABELS.get(
                    selected_tts_server, selected_tts_server
                )
                if voice.is_tts_server_ready(selected_tts_server):
                    st.caption(tr("Current Voice Engine").format(engine=engine_label))
                else:
                    # 未配置凭证的服务被选中时，不阻止用户继续选择/去配置 Key，
                    # 但明确告知：生成时会自动降级为免费配音，保证任务不失败。
                    st.warning(tr("TTS Server Not Ready Warning"))
                    st.button(
                        tr("Configure Voice Engine Button"),
                        key="voice_engine_open_from_audio_settings",
                        icon=":material/settings:",
                        on_click=_open_voice_engine_settings,
                        use_container_width=True,
                    )

            # 三种模式只渲染当前任务真正需要的控件。自动配音可调音量和语速；
            # 上传音频只需要文件和音量；无配音不再展示无效设置。
            params.voice_volume = 1.0
            params.voice_rate = 1.0
            uploaded_audio_file = None
            voice_volume_options = [0.6, 0.8, 1.0, 1.2, 1.5, 2.0, 3.0, 4.0, 5.0]
            voice_rate_options = [0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.5, 1.8, 2.0]

            # ---- 主流程决策点 3：高级折叠区（引擎/完整音色/音量语速） ----
            with st.expander(tr("Voice Advanced Settings"), expanded=False):
                if tts_mode_enabled:
                    # 配音风格模板（原第三步迁入）：一键套用音色/语速/音量组合。
                    voice_template_labels = {
                        template_id: tr(template.name_key)
                        for template_id, template in output_templates.VOICE_TEMPLATES.items()
                    }
                    stable_selectbox(
                        tr("Voice Style Template"),
                        options=list(output_templates.VOICE_TEMPLATES),
                        default_value=_saved_ui_choice(
                            "voice_template",
                            list(output_templates.VOICE_TEMPLATES),
                            output_templates.DEFAULT_VOICE_TEMPLATE_ID,
                        ),
                        key="voice_template",
                        format_func=voice_template_labels.get,
                        on_change=_apply_voice_template,
                        help=tr("Voice Style Template Help"),
                    )
                if tts_mode_enabled and use_my_voice:
                    # 克隆模式：音色由参考音频决定，用户不需要（也不应）再选
                    # 预置音色与服务。
                    pass
                elif tts_mode_enabled:
                    selected_tts_server = stable_selectbox(
                        tr("Voiceover Service"),
                        options=tts_server_values,
                        default_value=selected_tts_server,
                        key="tts_server_select",
                        format_func=lambda value: dict(
                            (v, label) for v, label in tts_servers
                        )[value],
                        on_change=_on_tts_server_select_changed,
                    )
                    provider_tips = get_tts_provider_tips(selected_tts_server)
                    if provider_tips:
                        st.info(provider_tips)

                if tts_mode_enabled and use_my_voice:
                    voxcpm_voice_options = voice.get_voxcpm_voices()
                    voice_name = voxcpm_voice_options[0] if voxcpm_voice_options else (
                        f"voxcpm:{DEFAULT_VOXCPM_VOICE}"
                    )
                    params.voice_name = voice_name
                    if not voice.is_no_voice(voice_name):
                        _set_runtime_config("ui", "voice_name", voice_name)
                elif tts_mode_enabled and friendly_names:
                    voice_name = stable_selectbox(
                        tr("Voiceover Voice"),
                        options=list(friendly_names.keys()),
                        default_value=list(friendly_names.keys())[saved_voice_name_index],
                        key=f"speech_synthesis_select_{selected_tts_server}",
                        format_func=lambda value: friendly_names.get(
                            value,
                            str(value).removeprefix("minimax:"),
                        ),
                        # MiniMax 支持用户直接输入列表外的克隆或生成音色 ID；其它
                        # Provider 维持原选择器行为，不扩大本次修改的影响范围。
                        accept_new_options=selected_tts_server == "minimax-tts",
                        on_change=_on_advanced_voice_selected,
                    )

                    if selected_tts_server == "minimax-tts":
                        custom_voice_id = str(voice_name or "").strip()
                        if custom_voice_id and not voice.is_minimax_voice(custom_voice_id):
                            voice_name = f"minimax:{custom_voice_id}"
                        if voice.is_minimax_voice(voice_name):
                            _set_runtime_config(
                                "minimax_tts",
                                "voice_id",
                                voice_name.split(":", 1)[1],
                            )

                    params.voice_name = voice_name
                    if not voice.is_no_voice(voice_name):
                        # 占位 sentinel 仅用于非自动模式的禁用展示，不覆盖用户上一次
                        # 真正选择的音色，切回自动配音后可以恢复原设置。
                        _set_runtime_config("ui", "voice_name", voice_name)
                elif tts_mode_enabled:
                    # 如果没有声音可选，显示提示信息
                    st.warning(
                        tr(
                            "No voices available for the selected TTS server. Please select another server."
                        )
                    )
                    voice_name = ""
                    params.voice_name = ""
                    _set_runtime_config("ui", "voice_name", "")
                else:
                    # 非自动配音模式不显示音色控件，只复用保存值维持参数结构稳定。
                    voice_name = saved_voice_name or voice.NO_VOICE_NAME
                    params.voice_name = voice_name

                # VoxCPM 参考音频属于每条视频的决策，保留在创作流程；
                # Key/模型/地址等凭证已迁设置页，这里只恢复会话状态，
                # 保证重连重放空密码时不会覆盖已保存的凭证。
                if tts_mode_enabled and (
                    selected_tts_server == "voxcpm"
                    or (voice_name and voice.is_voxcpm_voice(voice_name))
                ):
                    _sync_voxcpm_api_key_input()

                    # 克隆模式下参考音频由「克隆我自己的声音」面板统一管理，
                    # 这里不再渲染第二套上传入口，避免两个入口互相覆盖。
                    if not use_my_voice:
                        uploaded_reference_audio = st.file_uploader(
                            tr("VoxCPM Reference Audio"),
                            type=list(voice.VOXCPM_REFERENCE_AUDIO_FILE_TYPES),
                            key="voxcpm_reference_audio_uploader",
                            help=tr("VoxCPM Reference Audio Help"),
                        )
                        reference_audio = _sync_voxcpm_reference_audio(
                            uploaded_reference_audio
                        )
                        st.caption(tr("VoxCPM Reference Audio Notice"))
                        reference_audio_error = st.session_state.get(
                            VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY
                        )
                        if reference_audio_error:
                            st.error(
                                tr("VoxCPM Reference Audio Invalid").format(
                                    error=reference_audio_error
                                )
                            )

                        if reference_audio:
                            high_fidelity_enabled = st.toggle(
                                tr("VoxCPM High Fidelity Delivery"),
                                key=VOXCPM_HIGH_FIDELITY_SESSION_KEY,
                                help=tr("VoxCPM High Fidelity Delivery Help"),
                            )
                            if high_fidelity_enabled:
                                use_separate_prompt_audio = st.toggle(
                                    tr("VoxCPM Separate Prompt Audio"),
                                    key=VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY,
                                    help=tr("VoxCPM Separate Prompt Audio Help"),
                                )
                                _sync_voxcpm_prompt_example_mode(use_separate_prompt_audio)
                                if use_separate_prompt_audio:
                                    prompt_audio_file = st.file_uploader(
                                        tr("VoxCPM Prompt Audio"),
                                        type=list(voice.VOXCPM_REFERENCE_AUDIO_FILE_TYPES),
                                        key="voxcpm_prompt_audio_uploader",
                                        help=tr("VoxCPM Prompt Audio Help"),
                                    )
                                    _sync_voxcpm_prompt_audio(prompt_audio_file)
                                else:
                                    _clear_voxcpm_separate_prompt_audio()
                                effective_prompt_audio = _get_voxcpm_effective_prompt_audio()
                                if st.button(
                                    tr("Transcribe VoxCPM Prompt Audio"),
                                    key="transcribe_voxcpm_prompt_audio_button",
                                    icon=":material/transcribe:",
                                    help=tr("Transcribe VoxCPM Prompt Audio Help"),
                                    use_container_width=True,
                                    disabled=not bool(effective_prompt_audio),
                                ):
                                    try:
                                        with st.spinner(
                                            tr("Transcribing VoxCPM Prompt Audio")
                                        ):
                                            recognized_text = (
                                                subtitle.transcribe_audio_bytes(
                                                    effective_prompt_audio
                                                )
                                            )
                                    except Exception:
                                        logger.exception(
                                            "failed to transcribe VoxCPM prompt audio"
                                        )
                                        recognized_text = ""
                                    if recognized_text:
                                        st.session_state[
                                            VOXCPM_PROMPT_TEXT_SESSION_KEY
                                        ] = recognized_text
                                        st.toast(tr("VoxCPM Prompt Audio Transcribed"))
                                    else:
                                        st.error(
                                            tr("VoxCPM Prompt Audio Transcription Failed")
                                        )
                                st.text_area(
                                    tr("VoxCPM Prompt Text"),
                                    key=VOXCPM_PROMPT_TEXT_SESSION_KEY,
                                    help=tr("VoxCPM Prompt Text Help"),
                                    height=100,
                                )
                                st.caption(tr("VoxCPM Prompt Transcript Review"))
                                prompt_error = _get_voxcpm_prompt_validation_error()
                                if prompt_error:
                                    st.error(
                                        tr("VoxCPM Prompt Invalid").format(
                                            error=prompt_error
                                        )
                                    )
                            else:
                                _clear_voxcpm_prompt_state()

                if tts_mode_enabled:
                    voice_control_cols = st.columns(2)
                    with voice_control_cols[0]:
                        params.voice_volume = stable_selectbox(
                            tr("Voiceover Volume"),
                            options=voice_volume_options,
                            default_value=_saved_ui_choice(
                                "voice_volume", voice_volume_options, 1.0
                            ),
                            key="voice_volume_select",
                            format_func=lambda value: f"{int(value * 100)}%",
                            help=tr("Voiceover Volume Help"),
                        )

                    with voice_control_cols[1]:
                        is_voxcpm = bool(
                            selected_tts_server == "voxcpm"
                            or (voice_name and voice.is_voxcpm_voice(voice_name))
                        )
                        params.voice_rate = stable_selectbox(
                            tr("Voiceover Speed"),
                            options=voice_rate_options,
                            default_value=_saved_ui_choice(
                                "voice_rate", voice_rate_options, 1.0
                            ),
                            key="voice_rate_select",
                            format_func=lambda value: f"{value:.1f}×",
                            help=(
                                tr("VoxCPM Speed Not Supported")
                                if is_voxcpm
                                else tr("Voiceover Speed Help")
                            ),
                            disabled=is_voxcpm,
                        )
                    _set_runtime_config("ui", "voice_volume", params.voice_volume)
                    _set_runtime_config("ui", "voice_rate", params.voice_rate)

            # 试听必须位于音量和语速控件之后，确保调用使用当前控件值。
            if tts_mode_enabled:
                _render_voice_preview(
                    params,
                    friendly_names,
                    selected_tts_server,
                    voice_name,
                )

                # 凭证缺失最终兜底：用户已看到上方警告但仍点击生成时，
                # 把实际交给任务的音色悄悄换成免费的 Edge TTS，避免调用必然
                # 失败的付费/克隆接口。UI 选择保持原样，方便用户去补配 Key。
                if not use_my_voice and not voice.is_tts_server_ready(selected_tts_server):
                    params.voice_name = _default_free_voice_for_language()
                    _flash(
                        tr("TTS Degrade Applied").format(
                            voice=_friendly_voice_label(params.voice_name)
                        )
                    )
            elif voice_mode == VOICE_MODE_UPLOAD:
                custom_audio_file_types = sorted(
                    extension.removeprefix(".") for extension in CUSTOM_AUDIO_EXTENSIONS
                )
                uploaded_audio_file = st.file_uploader(
                    tr("Upload Voiceover File"),
                    type=custom_audio_file_types
                    + [file_type.upper() for file_type in custom_audio_file_types],
                    accept_multiple_files=False,
                    key="custom_audio_file_uploader",
                    help=tr("Upload Voiceover File Help"),
                )
                params.voice_volume = stable_selectbox(
                    tr("Voiceover Volume"),
                    options=voice_volume_options,
                    default_value=_saved_ui_choice(
                        "voice_volume", voice_volume_options, 1.0
                    ),
                    key="voice_volume_select",
                    format_func=lambda value: f"{int(value * 100)}%",
                    help=tr("Voiceover Volume Help"),
                )
                _set_runtime_config("ui", "voice_volume", params.voice_volume)
                if uploaded_audio_file:
                    st.audio(uploaded_audio_file, format="audio/mp3")
                    st.info(
                        tr(
                            "Custom audio will be used directly. TTS synthesis will be skipped for this task."
                        )
                    )
            # ElevenLabs 配乐 Key 已随配音凭证迁入设置弹窗；主流程不再渲染
            # 共享输入框，由配乐区按登记状态自行决定渲染或跳转设置。
            uploaded_bgm_file = _render_background_music_settings(params)
    return uploaded_audio_file, uploaded_bgm_file, voice_mode


# Step B 字幕预设：智能匹配 + 四套精选样式 + 自定义。预设位是
# ui.subtitle_template 状态的唯一入口；"custom" 表示保留用户在自定义
# 折叠区里的当前设置，生成时不做模板覆盖。
SUBTITLE_PRESET_OPTIONS = (
    "auto",
    "classic",
    "viral_seeding",
    "hot_quote",
    "white_outline",
    "custom",
)


def _current_subtitle_preset() -> str:
    """把持久化的模板 ID 映射到预设位的当前选项。

    预设列表之外的模板（知识卡片等，可经任务恢复带入）统一显示为
    「自定义」；实际生成仍使用用户已应用的控件值。
    """
    saved = str(config.ui.get("subtitle_template", "auto") or "auto")
    if saved in SUBTITLE_PRESET_OPTIONS:
        return saved
    return "custom"


def _render_subtitle_settings(panel, params):
    """渲染字幕设置并更新生成参数。

    R1 拆层：主流程只留「字幕开关 + 样式预设」两个决策点；字体、字号、
    颜色、位置等样式细节收进「自定义」折叠区，全部原控件键保持不变。
    """
    with panel:
        with st.container(border=True):
            st.write(tr("Subtitle Settings"))
            st.session_state.setdefault(
                "subtitle_enabled_checkbox",
                _saved_ui_bool(
                    "subtitle_enabled",
                    DEFAULT_SUBTITLE_SETTINGS["subtitle_enabled"],
                ),
            )
            params.subtitle_enabled = st.checkbox(
                tr("Enable Subtitles"),
                key="subtitle_enabled_checkbox",
            )
            _set_runtime_config("ui", "subtitle_enabled", params.subtitle_enabled)
            subtitle_settings_disabled = not params.subtitle_enabled

            # 决策点 2：样式预设。卡片化（剪映式）：每张卡用模板真实参数
            # 渲染字幕条预览，看卡即知出片效果；「自定义」保留折叠区里的
            # 当前设置，生成时不会被模板覆盖。
            _render_subtitle_preset_cards(disabled=subtitle_settings_disabled)
            if _current_subtitle_preset() == "custom":
                st.caption(tr("Subtitle Preset Custom Hint"))

            with st.expander(tr("Custom Subtitle Settings"), expanded=False):
                # 字体选择：卡片用真实字体渲染样字（剪映式所见即所得），
                # 替代凭文件名想象的旧下拉。稳定键仍是 font_name_select。
                params.font_name = _render_font_picker(
                    disabled=subtitle_settings_disabled
                )
                if params.font_name:
                    _set_runtime_config("ui", "font_name", params.font_name)

                subtitle_positions = [
                    (tr("Top"), "top"),
                    (tr("Center"), "center"),
                    (tr("Bottom"), "bottom"),
                    (tr("2/3 from Bottom"), "two_thirds_bottom"),
                    (tr("Custom"), "custom"),
                ]
                saved_subtitle_position = config.ui.get(
                    "subtitle_position", DEFAULT_SUBTITLE_SETTINGS["subtitle_position"]
                )
                saved_position_index = 2
                for i, (_, pos_value) in enumerate(subtitle_positions):
                    if pos_value == saved_subtitle_position:
                        saved_position_index = i
                        break
                selected_subtitle_position = stable_selectbox(
                    tr("Position"),
                    options=[value for _, value in subtitle_positions],
                    default_value=subtitle_positions[saved_position_index][1],
                    key="subtitle_position_select",
                    format_func=lambda value: dict(
                        (v, label) for label, v in subtitle_positions
                    ).get(value, value),
                    disabled=subtitle_settings_disabled,
                )
                params.subtitle_position = selected_subtitle_position
                _set_runtime_config("ui", "subtitle_position", params.subtitle_position)

                # Subtitle Display Mode (Sentence vs Single Word)
                subtitle_display_modes = [
                    (tr("Sentence by Sentence"), "sentence"),
                    (tr("Single Word (Word by Word)"), "word_by_word"),
                ]
                saved_display_mode = config.ui.get(
                    "subtitle_display_mode",
                    DEFAULT_SUBTITLE_SETTINGS["subtitle_display_mode"],
                )
                saved_mode_idx = 0
                for i, (_, mode_val) in enumerate(subtitle_display_modes):
                    if mode_val == saved_display_mode:
                        saved_mode_idx = i
                        break
                selected_display_mode = stable_selectbox(
                    tr("Display Mode"),
                    options=[val for _, val in subtitle_display_modes],
                    default_value=subtitle_display_modes[saved_mode_idx][1],
                    key="subtitle_display_mode_select",
                    format_func=lambda value: dict(
                        (v, label) for label, v in subtitle_display_modes
                    ).get(value, value),
                    help=tr("Word-by-word Timing Help"),
                    disabled=subtitle_settings_disabled,
                )
                params.subtitle_display_mode = selected_display_mode
                _set_runtime_config(
                    "ui", "subtitle_display_mode", params.subtitle_display_mode
                )

                # Subtitle Animation (None vs Fade vs Pop Spring)
                subtitle_animations = [
                    (tr("None (Animation)"), "none"),
                    (tr("Fade In Out"), "fade"),
                    (tr("Pop Up (Spring)"), "pop_spring"),
                ]
                saved_anim = config.ui.get(
                    "subtitle_animation",
                    DEFAULT_SUBTITLE_SETTINGS["subtitle_animation"],
                )
                saved_anim_idx = 0
                for i, (_, anim_val) in enumerate(subtitle_animations):
                    if anim_val == saved_anim:
                        saved_anim_idx = i
                        break
                selected_anim = stable_selectbox(
                    tr("Subtitle Animation"),
                    options=[val for _, val in subtitle_animations],
                    default_value=subtitle_animations[saved_anim_idx][1],
                    key="subtitle_animation_select",
                    format_func=lambda value: dict(
                        (v, label) for label, v in subtitle_animations
                    ).get(value, value),
                    disabled=subtitle_settings_disabled,
                )
                params.subtitle_animation = selected_anim
                _set_runtime_config(
                    "ui", "subtitle_animation", params.subtitle_animation
                )

                # 花字字幕强调（高级模板 P1）：由字幕模板写入运行配置，随参数
                # 快照流转到 Worker；高级设置暂不单独暴露，模板选择即整体风格。
                params.subtitle_highlight_style = config.ui.get(
                    "subtitle_highlight_style"
                ) or None
                params.subtitle_keyword_color = config.ui.get(
                    "subtitle_keyword_color"
                ) or None
                params.subtitle_highlight_color = config.ui.get(
                    "subtitle_highlight_color"
                ) or None

                if params.subtitle_position == "custom":
                    saved_custom_position = config.ui.get(
                        "custom_position", DEFAULT_SUBTITLE_SETTINGS["custom_position"]
                    )
                    st.session_state.setdefault(
                        "custom_position_input", str(saved_custom_position)
                    )
                    custom_position = st.text_input(
                        tr("Custom Position (% from top)"),
                        key="custom_position_input",
                        disabled=subtitle_settings_disabled,
                    )
                    try:
                        params.custom_position = float(custom_position)
                        if params.custom_position < 0 or params.custom_position > 100:
                            st.error(tr("Please enter a value between 0 and 100"))
                        else:
                            _set_runtime_config(
                                "ui", "custom_position", params.custom_position
                            )
                    except ValueError:
                        st.error(tr("Please enter a valid number"))

                # 非中文语言的颜色标签通常比中文更长。为颜色选择器保留适当宽度，
                # 避免标签换行，同时仍给字号滑块保留足够的可操作空间。
                font_cols = st.columns([0.42, 0.58])
                with font_cols[0]:
                    saved_text_fore_color = config.ui.get(
                        "text_fore_color", DEFAULT_SUBTITLE_SETTINGS["text_fore_color"]
                    )
                    st.session_state.setdefault("font_color_picker", saved_text_fore_color)
                    params.text_fore_color = st.color_picker(
                        tr("Font Color"),
                        key="font_color_picker",
                        disabled=subtitle_settings_disabled,
                    )
                    _set_runtime_config("ui", "text_fore_color", params.text_fore_color)

                with font_cols[1]:
                    saved_font_size = config.ui.get(
                        "font_size", DEFAULT_SUBTITLE_SETTINGS["font_size"]
                    )
                    st.session_state.setdefault("font_size_slider", saved_font_size)
                    params.font_size = st.slider(
                        tr("Font Size"),
                        30,
                        100,
                        key="font_size_slider",
                        disabled=subtitle_settings_disabled,
                    )
                    _set_runtime_config("ui", "font_size", params.font_size)

                stroke_cols = st.columns([0.42, 0.58])
                with stroke_cols[0]:
                    st.session_state.setdefault(
                        "stroke_color_picker",
                        _saved_ui_color(
                            "stroke_color", DEFAULT_SUBTITLE_SETTINGS["stroke_color"]
                        ),
                    )
                    params.stroke_color = st.color_picker(
                        tr("Stroke Color"),
                        key="stroke_color_picker",
                        disabled=subtitle_settings_disabled,
                    )
                    _set_runtime_config("ui", "stroke_color", params.stroke_color)
                with stroke_cols[1]:
                    st.session_state.setdefault(
                        "stroke_width_slider",
                        _saved_ui_number(
                            "stroke_width",
                            DEFAULT_SUBTITLE_SETTINGS["stroke_width"],
                            0.0,
                            10.0,
                        ),
                    )
                    params.stroke_width = st.slider(
                        tr("Stroke Width"),
                        0.0,
                        10.0,
                        key="stroke_width_slider",
                        disabled=subtitle_settings_disabled,
                    )
                    _set_runtime_config("ui", "stroke_width", params.stroke_width)

                # 背景开关的本地化名称普遍比颜色标签更长，因此让开关占据略多空间。
                subtitle_bg_cols = st.columns([0.55, 0.45])
                saved_subtitle_background_enabled = config.ui.get(
                    "subtitle_background_enabled",
                    DEFAULT_SUBTITLE_SETTINGS["subtitle_background_enabled"],
                )
                st.session_state.setdefault(
                    "subtitle_background_enabled_checkbox",
                    saved_subtitle_background_enabled,
                )
                with subtitle_bg_cols[0]:
                    subtitle_background_enabled = st.checkbox(
                        tr("Enable Subtitle Background"),
                        key="subtitle_background_enabled_checkbox",
                        disabled=subtitle_settings_disabled,
                    )
                _set_runtime_config(
                    "ui",
                    "subtitle_background_enabled",
                    subtitle_background_enabled,
                )

                # 背景颜色和圆角样式都从属于字幕背景开关。子控件始终保留在页面中，
                # 父开关关闭时统一禁用，避免一个控件消失而另一个控件禁用造成布局跳动。
                # 颜色值仍保存在 UI 配置中，重新启用背景后可以恢复用户之前的选择；
                # 传给生成服务的参数则设为 False，确保关闭状态不会实际渲染背景。
                saved_subtitle_background_color = config.ui.get(
                    "subtitle_background_color",
                    DEFAULT_SUBTITLE_SETTINGS["subtitle_background_color"],
                )
                st.session_state.setdefault(
                    "subtitle_background_color_picker",
                    saved_subtitle_background_color,
                )
                with subtitle_bg_cols[1]:
                    selected_subtitle_background_color = st.color_picker(
                        tr("Subtitle Background Color"),
                        key="subtitle_background_color_picker",
                        disabled=subtitle_settings_disabled
                        or not subtitle_background_enabled,
                    )
                _set_runtime_config(
                    "ui",
                    "subtitle_background_color",
                    selected_subtitle_background_color,
                )
                params.text_background_color = (
                    selected_subtitle_background_color
                    if subtitle_background_enabled
                    else False
                )

                saved_rounded_subtitle_background = config.ui.get(
                    "rounded_subtitle_background",
                    DEFAULT_SUBTITLE_SETTINGS["rounded_subtitle_background"],
                )
                # 背景关闭时，圆角背景没有可渲染的底色。这里禁用控件但保留原配置，
                # 用户下次重新开启字幕背景后，可以继续使用之前保存的圆角偏好。
                rounded_background_disabled = (
                    subtitle_settings_disabled or not subtitle_background_enabled
                )
                st.session_state.setdefault(
                    "rounded_subtitle_background_checkbox",
                    saved_rounded_subtitle_background,
                )
                selected_rounded_subtitle_background = st.checkbox(
                    tr("Rounded Subtitle Background"),
                    help=tr("Rounded Subtitle Background Help"),
                    disabled=rounded_background_disabled,
                    key="rounded_subtitle_background_checkbox",
                )
                params.rounded_subtitle_background = (
                    selected_rounded_subtitle_background
                    if subtitle_background_enabled
                    else False
                )
                if not subtitle_settings_disabled and subtitle_background_enabled:
                    _set_runtime_config(
                        "ui",
                        "rounded_subtitle_background",
                        selected_rounded_subtitle_background,
                    )

                if st.button(
                    tr("Restore Default Subtitle Settings"),
                    key="restore_default_subtitle_settings",
                    icon=":material/restart_alt:",
                    on_click=reset_subtitle_settings,
                    use_container_width=True,
                ):
                    st.toast(tr("Default Subtitle Settings Restored"))

            if video.subtitle_colors_are_indistinguishable(params):
                # 同色配置仍然是合法的用户选择，因此只在字幕设置区域就近提示，
                # 不阻止生成。用户可以根据实际视觉需求决定是否继续。
                st.warning(tr("Subtitle Colors Are Indistinguishable"))

            subtitle_preview_text = params.video_script or params.video_subject
            selected_font_path = os.path.join(font_dir, params.font_name)
            if (
                params.subtitle_enabled
                and subtitle_preview_text
                and not video.subtitle_font_supports_text(
                    selected_font_path, subtitle_preview_text
                )
            ):
                st.warning(tr("Subtitle Font Does Not Support Text"))


def _render_generation_controls(
    params, uploaded_files, uploaded_audio_file, uploaded_bgm_file, voice_mode
):
    """
    校验生成依赖、提交任务，并渲染日志与成片结果。

    返回本次页面执行是否成功提交了新任务。提交前已经请求非阻塞保存，调用方
    据此跳过页面末尾的重复请求。主脚本必须及时结束，定时 Fragment 才能持续
    刷新进度和任务日志。
    """
    restore_upload_requirements = st.session_state.get(
        "task_restore_upload_requirements", {}
    )
    has_local_materials = bool(
        uploaded_files
        or _selected_creation_asset_paths()
        or st.session_state.get("local_video_materials", [])
    )
    has_custom_audio = bool(uploaded_audio_file)
    unmet_restore_requirements = _get_unmet_restore_upload_requirements(
        restore_upload_requirements,
        video_source=params.video_source,
        voice_name=params.voice_name or "",
        has_local_materials=has_local_materials,
        has_custom_audio=has_custom_audio,
        voice_mode=voice_mode,
    )
    if "local_materials" in unmet_restore_requirements:
        st.warning(tr("Task Restore Local Materials Warning"))
    if "custom_audio" in unmet_restore_requirements:
        st.warning(tr("Task Restore Custom Audio Warning"))
    if restore_upload_requirements and not unmet_restore_requirements:
        # 用户已重新上传文件，或主动切换了素材来源/音色。此时历史任务的上传依赖
        # 已经得到明确处理，清除标记，避免后续普通生成继续显示旧提示。
        st.session_state.pop("task_restore_upload_requirements", None)

    _render_settings_transfer(params)

    # 与一键模式同一规则：已有任务在排队/生成中时禁用生成按钮，防止重复
    # 提交把进行中的任务从界面上挤掉。精细面板即使处于样式隐藏状态也会
    # 执行到这里，因此禁用判定必须看全局任务状态而不是本面板的提交记录。
    busy_task_id = _processing_generation_task_id()
    start_button = st.button(
        tr("Generate Button In Progress") if busy_task_id else tr("Generate Video"),
        use_container_width=True,
        type="primary",
        key="generate_video_button",
        on_click=_prepare_generation_task,
        disabled=bool(busy_task_id),
        help=tr("Generate Busy Hint") if busy_task_id else "",
    )
    if busy_task_id:
        st.caption(tr("Generate Busy Hint"))
    if start_button and busy_task_id:
        # 按钮已禁用，正常点不进来；兜底回收 on_click 预登记的任务占位。
        _remove_active_generation_task(
            st.session_state.get("pending_generation_task_id") or ""
        )
        st.warning(tr("Generate Busy Hint"))
        return False
    if start_button:
        _save_runtime_config()
        task_id = st.session_state.get("pending_generation_task_id") or str(uuid4())
        _add_active_generation_task(
            task_id,
            subject=params.video_subject or params.video_script or task_id,
        )
        if not params.video_subject and not params.video_script:
            _remove_active_generation_task(task_id)
            st.error(tr("Video Script and Subject Cannot Both Be Empty"))
            st.stop()

        voxcpm_reference_audio = None
        voxcpm_prompt_audio = None
        voxcpm_prompt_text = ""
        if voice.is_voxcpm_voice(params.voice_name or ""):
            # 引擎未配置直接拦截：参考音频等都处理不了，任务注定在配音
            # 阶段失败。提示里给出两条出路（补配置 / 换免费默认配音）。
            if not voice.is_voxcpm_configured():
                _remove_active_generation_task(task_id)
                st.error(tr("VoxCPM Not Configured Blocker"))
                st.stop()
            reference_audio_error = st.session_state.get(
                VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY
            )
            if reference_audio_error:
                _remove_active_generation_task(task_id)
                st.error(
                    tr("VoxCPM Reference Audio Invalid").format(
                        error=reference_audio_error
                    )
                )
                st.stop()
            voxcpm_reference_audio = _get_voxcpm_reference_audio()
            prompt_validation_error = _get_voxcpm_prompt_validation_error()
            if prompt_validation_error:
                _remove_active_generation_task(task_id)
                st.error(
                    tr("VoxCPM Prompt Invalid").format(
                        error=prompt_validation_error
                    )
                )
                st.stop()
            voxcpm_prompt_audio = _get_voxcpm_effective_prompt_audio()
            voxcpm_prompt_text = _get_voxcpm_prompt_text()

        if params.video_source not in [
            "pexels",
            "pixabay",
            "coverr",
            "wavespeed",
            "volcengine_seedance",
            "ofox",
            "metaso_minimax",
            "muapi",
            "loomloom",
            "openai_image",
            "local",
        ]:
            _remove_active_generation_task(task_id)
            st.error(tr("Please Select a Valid Video Source"))
            st.stop()

        if params.video_source == "pexels" and not config.app.get(
            "pexels_api_keys", ""
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Please Enter the Pexels API Key"))
            st.stop()

        if params.video_source == "pixabay" and not config.app.get(
            "pixabay_api_keys", ""
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Please Enter the Pixabay API Key"))
            st.stop()

        if params.video_source == "coverr" and not config.app.get(
            "coverr_api_keys", ""
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Please Enter the Coverr API Key"))
            st.stop()

        if params.video_source == "wavespeed" and not config.app.get(
            "wavespeed_api_keys", ""
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Please Enter the WaveSpeed API Key"))
            st.stop()

        if params.video_source == "wavespeed" and not st.session_state.get(
            "wavespeed_confirm_charge", False
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Confirm WaveSpeed Charge Required"))
            st.stop()

        if params.video_source == "volcengine_seedance" and not (
            volcengine_seedance.is_enabled(
                config.snapshot_config_with_pending(config.app)
            )
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Please Enter the Volcano Engine Ark API Key"))
            st.stop()

        if params.video_source == "volcengine_seedance" and not st.session_state.get(
            "volcengine_seedance_confirm_charge", False
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Confirm Volcano Engine Seedance Charge Required"))
            st.stop()

        if params.video_source == "ofox" and not (
            ofox.is_enabled(config.snapshot_config_with_pending(config.app))
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Please Enter the OFox API Key"))
            st.stop()

        if params.video_source == "ofox" and not st.session_state.get(
            "ofox_confirm_charge", False
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Confirm OFox Charge Required"))
            st.stop()

        if params.video_source == "metaso_minimax" and not (
            metaso_minimax.is_enabled(
                config.snapshot_config_with_pending(config.app)
            )
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Please Enter the Metaso MiniMax API Key"))
            st.stop()

        if params.video_source == "metaso_minimax" and not st.session_state.get(
            "metaso_minimax_confirm_charge", False
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Confirm Metaso MiniMax Charge Required"))
            st.stop()

        if params.video_source == "muapi" and not (
            muapi.is_enabled(config.snapshot_config_with_pending(config.app))
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Please Enter the MuAPI API Key"))
            st.stop()

        if params.video_source == "muapi" and not st.session_state.get(
            "muapi_confirm_charge", False
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Confirm MuAPI Charge Required"))
            st.stop()

        if params.video_source == "openai_image" and not material.is_openai_image_enabled(
            config.snapshot_config_with_pending(config.app)
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Please Configure the OpenAI Image Source"))
            st.stop()

        loomloom_video_request = None
        if params.video_source == "loomloom":
            current_batch, current_signature = _current_loomloom_video_quote_context(
                params
            )
            quoted_batch = st.session_state.get("loomloom_video_batch")
            quote_result = st.session_state.get("loomloom_video_quote")
            quote_is_current = bool(
                current_batch is not None
                and isinstance(quoted_batch, loomloom.LoomLoomVideoBatch)
                and quote_result is not None
                and st.session_state.get("loomloom_video_input_signature")
                == current_signature
            )
            if not quote_is_current:
                _remove_active_generation_task(task_id)
                st.error(tr("AI Video Quote Required"))
                st.stop()
            if not st.session_state.get("loomloom_video_confirm_charge", False):
                _remove_active_generation_task(task_id)
                st.error(tr("Confirm AI Video Charge Required"))
                st.stop()
            try:
                video_backend = _create_loomloom_video_backend()
                loomloom_video_request = loomloom.LoomLoomConfirmedVideoRequest(
                    settings=video_backend.settings,
                    batch=current_batch,
                    listing_version_id=quote_result.listing_version_id,
                    client_request_id=st.session_state[
                        "loomloom_video_client_request_id"
                    ],
                )
                loomloom_video_request.validate()
            except (loomloom.LoomLoomError, ValueError) as exc:
                _remove_active_generation_task(task_id)
                st.error(str(exc))
                st.stop()

        if (
            params.bgm_type == "sonilo"
            and bgm_service.should_use_bgm(params.bgm_type, params.bgm_volume)
            and not sonilo_service.is_enabled()
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("Sonilo API Key Required"))
            st.stop()

        if (
            params.bgm_type == "elevenlabs"
            and bgm_service.should_use_bgm(params.bgm_type, params.bgm_volume)
            and not elevenlabs_music_service.is_enabled()
        ):
            _remove_active_generation_task(task_id)
            st.error(tr("ElevenLabs API Key Required"))
            st.stop()

        if params.video_source == "local" and not has_local_materials:
            # 本地素材为空时继续执行会先产生 TTS/字幕，最后才在素材预处理阶段失败。
            # 在任务启动前拦截，可以避免无意义的 API 调用和中间文件。
            _remove_active_generation_task(task_id)
            st.error(tr("Please Upload Local Materials First"))
            st.stop()

        if voice_mode == VOICE_MODE_UPLOAD and not uploaded_audio_file:
            # 上传音频是用户显式选择的配音方式，缺少文件时不能静默退回 TTS。
            # 在任务启动前拦截，避免产生与用户选择不一致的成片。
            _remove_active_generation_task(task_id)
            st.error(tr("Please Upload Voiceover File First"))
            st.stop()

        if "custom_audio" in unmet_restore_requirements:
            # 历史自定义音频不能自动回填。用户尚未重新上传且也没有主动更换音色时，
            # 必须阻止静默退回 TTS，否则重新生成的结果会与原任务语音不一致。
            _remove_active_generation_task(task_id)
            st.error(tr("Task Restore Custom Audio Warning"))
            st.stop()

        if uploaded_bgm_file and bgm_service.should_use_bgm(
            params.bgm_type, params.bgm_volume
        ):
            try:
                saved_bgm_name = bgm_service.save_bgm_upload(
                    uploaded_bgm_file.name, uploaded_bgm_file
                )
            except bgm_service.BgmUploadError as exc:
                _remove_active_generation_task(task_id)
                logger.warning(f"WebUI background music upload rejected: {str(exc)}")
                st.error(tr("Invalid Background Music"))
                st.stop()
            except bgm_service.BgmServiceError as exc:
                _remove_active_generation_task(task_id)
                logger.error(f"WebUI background music upload failed: {str(exc)}")
                st.error(tr("Background Music Validation Failed"))
                st.stop()
            # 保存成功后只把文件名写入任务参数。视频服务会在两个 BGM 白名单
            # 目录中重新解析，避免把服务器绝对路径持久化或展示给用户。
            params.bgm_file = saved_bgm_name
        elif uploaded_bgm_file:
            # 0 音量时视频服务不会使用任何 BGM，因此不再把已经预览的上传文件
            # 持久化到 storage。用户之后调高音量时可直接再次点击生成完成保存。
            params.bgm_file = ""

        if uploaded_audio_file:
            task_dir = utils.task_dir(task_id)
            try:
                custom_audio_path = _build_uploaded_file_path(
                    uploaded_audio_file,
                    task_dir,
                    CUSTOM_AUDIO_EXTENSIONS,
                    "custom-audio",
                )
            except ValueError:
                _remove_active_generation_task(task_id)
                st.error(tr("Unsupported Upload File Type"))
                st.stop()
            with open(custom_audio_path, "wb") as f:
                f.write(uploaded_audio_file.getbuffer())
            params.custom_audio_file = custom_audio_path

        selected_asset_paths = (
            _selected_creation_asset_paths() if params.video_source == "local" else []
        )
        if uploaded_files:
            local_videos_dir = utils.storage_dir("local_videos", create=True)
            # 每次重新上传时都以本次选择的素材为准，避免旧素材不断重复追加。
            params.video_materials = []
            persisted_local_materials = []
            for file in uploaded_files:
                try:
                    file_path = _build_uploaded_file_path(
                        file,
                        local_videos_dir,
                        LOCAL_MATERIAL_EXTENSIONS,
                        "material",
                    )
                except ValueError:
                    _remove_active_generation_task(task_id)
                    st.error(tr("Unsupported Upload File Type"))
                    st.stop()
                with open(file_path, "wb") as f:
                    f.write(file.getbuffer())
                try:
                    selected_profile = _selected_merchant_profile()
                    _get_local_library().add_local_asset(
                        LocalAssetDraft(
                            name=file.name,
                            file_path=file_path,
                            merchant_profile_id=(
                                selected_profile.id if selected_profile else None
                            ),
                            source_type="uploaded",
                        )
                    )
                except ValueError as exc:
                    logger.info(f"skip indexing uploaded material: {exc}")
                m = MaterialInfo(provider="local", url=file_path)
                params.video_materials.append(m)
                persisted_local_materials.append(
                    {"provider": "local", "url": file_path, "duration": m.duration}
                )
            known_paths = {item["url"] for item in persisted_local_materials}
            for file_path in selected_asset_paths:
                if file_path not in known_paths:
                    m = MaterialInfo(provider="local", url=file_path)
                    params.video_materials.append(m)
                    persisted_local_materials.append(
                        {"provider": "local", "url": file_path, "duration": 0}
                    )
            # 将已上传并保存到本地的视频素材写入会话，供后续只改文案时直接复用。
            st.session_state["local_video_materials"] = persisted_local_materials
        elif params.video_source == "local" and (
            selected_asset_paths or st.session_state["local_video_materials"]
        ):
            # 当用户没有重新上传文件时，复用最近一次已经保存到磁盘的本地素材列表。
            params.video_materials = []
            reusable_entries = (
                [
                    {"provider": "local", "url": path, "duration": 0}
                    for path in selected_asset_paths
                ]
                if selected_asset_paths
                else st.session_state["local_video_materials"]
            )
            for material_entry in reusable_entries:
                m = MaterialInfo()
                m.provider = material_entry.get("provider", "local")
                m.url = material_entry.get("url", "")
                m.duration = material_entry.get("duration", 0)
                if m.url:
                    params.video_materials.append(m)

        reusable_voice_preview = _get_reusable_full_voice_preview(
            params,
            voice_mode,
        )
        if reusable_voice_preview:
            # 试听缓存只存在当前 Streamlit 会话。提交前把音频写入目标任务目录，
            # 后台线程随后只读取任务自己的文件；即使页面 rerun、浏览器关闭或
            # 用户试听其它音色，也不会影响已经入队的生成任务。
            preview_audio_file = os.path.join(
                utils.task_dir(task_id),
                "audio.mp3",
            )
            with open(preview_audio_file, "wb") as file:
                file.write(reusable_voice_preview.pop("audio_bytes"))
            reusable_voice_preview["audio_file"] = preview_audio_file
            logger.info(
                f"reuse full voice preview for task: "
                f"task_id={task_id}, duration={reusable_voice_preview['duration']:.2f}s"
            )

        # 把当前商家档案写入任务参数快照，作品库据此归属成片，再次生成时
        # 也能自动恢复商家选择。
        selected_profile = _selected_merchant_profile()
        params.merchant_profile_id = selected_profile.id if selected_profile else None
        # 行业模板与内容风格是稳定业务 ID 元数据，一并写入快照用于恢复。
        params.industry_template = (
            st.session_state.get("industry_template") or "general"
        )
        params.creation_style = (
            st.session_state.get("creation_style") or "professional"
        )
        params.subtitle_template = (
            st.session_state.get(localized_widget_key("subtitle_template"))
            or output_templates.DEFAULT_SUBTITLE_TEMPLATE_ID
        )
        params.voice_template = (
            st.session_state.get(localized_widget_key("voice_template"))
            or output_templates.DEFAULT_VOICE_TEMPLATE_ID
        )
        # 智能包装：整套成片效果的入口。auto 时由内容自动匹配模板，
        # 具体模板则按用户选定的风格落参（详见 packaging_templates）。
        params.packaging_template = _current_packaging_template()
        # 封面标题（Step B 选择）：auto 交给智能模板包；none/具体样式是用户
        # 显式选择，锁定后模板包不再覆盖。标题文字默认取视频主题第一行。
        cover_style = str(
            st.session_state.get("cover_title_style")
            or config.ui.get("cover_title_style")
            or "auto"
        )
        params.cover_title_locked = cover_style not in ("", "auto")
        if params.cover_title_locked:
            params.title_style = "" if cover_style == "none" else cover_style
            title_lines_value = str(
                st.session_state.get("cover_title_lines_input") or ""
            )
            title_lines = [
                line.strip()[:14] for line in title_lines_value.splitlines() if line.strip()
            ][:2]
            if not title_lines:
                title_lines = [
                    line.strip()[:14]
                    for line in str(st.session_state.get("video_subject") or "")
                    .strip()
                    .splitlines()
                    if line.strip()
                ][:2]
            params.title_lines = title_lines

        try:
            st.toast(tr("Generating Video"))
            logger.info(tr("Start Generating Video"))
            logger.info(utils.to_json(params))
            webui_task.submit_generation(
                task_id=task_id,
                params=params,
                capture_logs=not config.ui.get("hide_log", False),
                voice_preview=reusable_voice_preview,
                loomloom_video_request=loomloom_video_request,
                voxcpm_reference_audio=voxcpm_reference_audio,
                voxcpm_prompt_audio=voxcpm_prompt_audio,
                voxcpm_prompt_text=voxcpm_prompt_text,
            )
            if loomloom_video_request is not None:
                # 一个报价只允许提交一次。后台请求自带稳定幂等 ID；提交成功后
                # 清除页面报价，下一次生成必须重新询价和确认。
                st.session_state["loomloom_video_batch"] = None
                st.session_state["loomloom_video_quote"] = None
                st.session_state["loomloom_video_input_signature"] = ""
                st.session_state["loomloom_video_client_request_id"] = ""
        except Exception:
            _remove_active_generation_task(task_id)
            st.error(tr("Video Generation Failed"))
            st.stop()

        st.session_state["current_generation_task_id"] = task_id
        st.session_state["last_generation_mode"] = "fine"
        logger.info(f"WebUI generation task submitted: task_id={task_id}")

    # Step B 只负责自己前台时的任务进度；切到快速通道时由页面级补渲染接管。
    if (
        st.session_state.get("last_generation_mode") != "quick"
        and _active_create_mode() == "fine"
    ):
        _render_current_generation_task()
    return start_button


def _render_uploader_locale_style() -> None:
    """上传控件内置英文提示（Upload / 200MB per file）替换为当前语言文案。"""
    btn = tr("Uploader Button Text").replace('"', "'")
    tip = tr("Uploader Limit Text").replace('"', "'")
    st.markdown(
        f"""<style>
[data-testid="stFileUploaderDropzone"] button p {{ font-size: 0 !important; }}
[data-testid="stFileUploaderDropzone"] button p::after {{ content: "{btn}"; font-size: 15px; }}
[data-testid="stFileUploaderDropzoneInstructions"] span {{ font-size: 0 !important; }}
[data-testid="stFileUploaderDropzoneInstructions"] span::after {{ content: "{tip}"; font-size: 13px; }}
</style>""",
        unsafe_allow_html=True,
    )


def _goto_page(page_name):
    """切换主页面并记录来路，供"返回上一页"导航使用。"""
    current = st.session_state.get("current_page", "home")
    history = list(st.session_state.get("page_history") or [])
    if current != page_name and (not history or history[-1] != current):
        history.append(current)
    st.session_state["page_history"] = history[-10:]
    st.session_state["current_page"] = page_name


def _render_back_bar() -> None:
    """子页面顶部统一"返回上一页"：跳到下一页时必须能回到上一页。"""
    history = list(st.session_state.get("page_history") or [])
    if not history:
        return
    # 发布子页有自己的整页导航（返回我的作品 / 下一条），不再叠加通用返回。
    if st.session_state.get("works_publish_target_id"):
        return
    if st.button(
        tr("Back To Previous"),
        key="nav_back_to_previous",
        icon=":material/arrow_back:",
    ):
        st.session_state["current_page"] = history[-1]
        st.session_state["page_history"] = history[:-1]
        st.rerun(scope="app")


def _render_sidebar_nav():
    """C 端侧边导航：七个大白话入口 + 套餐信息。

    我的作品 / 我的素材 / 设置沿用既有弹窗机制（按钮 key 不变，防回归），
    视觉按设计规范卡片化；销售版原生客户端再落成为整页。
    """
    current_page = st.session_state.get("current_page", "home")
    with st.sidebar:
        st.markdown("### 引知智影")
        st.caption(tr("Sidebar Tagline"))
        st.write("")

        st.markdown(
            f'<div class="inzir-nav-group">{tr("Sidebar Group Create")}</div>',
            unsafe_allow_html=True,
        )
        st.button(
            tr("Nav Home"),
            key="nav_home_button",
            type="primary" if current_page == "home" else "secondary",
            icon=":material/home:",
            use_container_width=True,
            on_click=_goto_page,
            args=("home",),
        )
        st.button(
            tr("Nav Create"),
            key="nav_create_button",
            type="primary" if current_page == "create" else "secondary",
            icon=":material/movie_edit:",
            use_container_width=True,
            on_click=_goto_page,
            args=("create",),
        )
        st.button(
            tr("Nav Trending"),
            key="nav_trending_button",
            type="primary" if current_page == "trending" else "secondary",
            icon=":material/local_fire_department:",
            use_container_width=True,
            on_click=_goto_page,
            args=("trending",),
        )
        st.markdown(
            f'<div class="inzir-nav-group">{tr("Sidebar Group Assets")}</div>',
            unsafe_allow_html=True,
        )
        st.button(
            tr("Works Library"),
            key="open_works_library_button",
            type="primary" if current_page == "works" else "secondary",
            icon=":material/movie:",
            use_container_width=True,
            on_click=_open_works_library_dialog,
        )
        st.button(
            tr("Material Center"),
            key="open_material_center_button",
            type="primary" if current_page == "materials" else "secondary",
            icon=":material/video_library:",
            use_container_width=True,
            on_click=_open_material_center_dialog,
        )
        st.button(
            tr("Nav My Shops"),
            key="nav_shops_button",
            type="primary" if current_page == "shops" else "secondary",
            icon=":material/storefront:",
            use_container_width=True,
            on_click=_goto_page,
            args=("shops",),
        )
        st.markdown(
            f'<div class="inzir-nav-group">{tr("Sidebar Group Prefs")}</div>',
            unsafe_allow_html=True,
        )
        st.button(
            tr("Nav Voices"),
            key="nav_voices_button",
            type="primary" if current_page == "voices" else "secondary",
            icon=":material/record_voice_over:",
            use_container_width=True,
            on_click=_goto_page,
            args=("voices",),
        )
        st.button(
            tr("Settings"),
            key="open_settings_dialog_button",
            type="secondary",
            icon=":material/settings:",
            use_container_width=True,
            on_click=_open_settings_dialog,
        )

        st.write("")
        st.caption(tr("Sidebar Plan Hint"))


# ---------------------------------------------------------------------------
# 一键追爆款（独立页）：AI 找同行爆款 → 卡片挑选 → AI 改写 → 精修确认
# → 带着文案进入做视频四步流程（选素材 → 文案已就绪 → 选模板 → 出片）。
# ---------------------------------------------------------------------------
TRENDING_KEYWORD_KEY = "trending_keyword_input"
TRENDING_POSTS_KEY = "trending_posts"
TRENDING_SELECTED_IDS_KEY = "trending_selected_ids"
TRENDING_DRAFT_KEY = "trending_draft"
TRENDING_DRAFT_EDITOR_KEY = "trending_draft_editor"
# 一键追爆款 → 做视频页的文案交接：存在即「文案已就绪」，出片不再另写。
QUICK_PREFILL_SCRIPT_KEY = "quick_prefill_script"
QUICK_PREFILL_SCRIPT_EDITOR_KEY = "quick_prefill_script_editor"


def _trending_business_context() -> str:
    """把当前商家档案拼成改写提示词用的「我这家店」上下文。"""
    profile = _selected_merchant_profile()
    if profile is None:
        return ""
    parts = []
    if profile.industry:
        parts.append(f"行业：{profile.industry}")
    if profile.city:
        parts.append(f"城市：{profile.city}")
    if profile.main_business:
        parts.append(f"主营：{profile.main_business}")
    if profile.target_customer:
        parts.append(f"客群：{profile.target_customer}")
    if profile.selling_points:
        parts.append("卖点：" + "、".join(profile.selling_points[:6]))
    if profile.brand_tone:
        parts.append(f"语气：{profile.brand_tone}")
    if profile.default_cta:
        parts.append(f"行动召唤：{profile.default_cta}")
    return "\n".join(part for part in parts if part)


def _trending_default_keyword() -> str:
    """关键词默认值：优先取商家档案的行业/主营，没档案留空。"""
    profile = _selected_merchant_profile()
    if profile is None:
        return ""
    return profile.industry or profile.main_business or ""


def _toggle_trending_post_selection(post_id: str) -> None:
    """卡片点选回调：切换该条爆款的选中状态。"""
    selected = list(st.session_state.get(TRENDING_SELECTED_IDS_KEY, []))
    if post_id in selected:
        selected.remove(post_id)
    else:
        selected.append(post_id)
    st.session_state[TRENDING_SELECTED_IDS_KEY] = selected


def _render_trending_post_card(post: dict, is_selected: bool) -> None:
    """单张爆款参照卡：标题 + 平台/钩子标签 + 文案全文 + 为什么火 + 挑选。"""
    with st.container(border=True):
        st.markdown(f"**{post['title']}**")
        chip_bits = [
            str(post.get("platform") or "").strip(),
            str(post.get("hook") or "").strip(),
        ]
        chips = "".join(
            f'<span class="inzir-quick-tag">{bit}</span>'
            for bit in chip_bits
            if bit
        )
        if chips:
            st.markdown(
                f'<div class="inzir-quick-decision">{chips}</div>',
                unsafe_allow_html=True,
            )
        # 文案全文直接展示：用户挑的就是文案本身，不能只给标题。
        st.write(post["content"])
        reason = str(post.get("reason") or "").strip()
        if reason:
            st.caption(reason)
        st.button(
            tr("Trending Card Selected") if is_selected else tr("Trending Card Select"),
            key=f"trending_pick_{post['id']}",
            type="primary" if is_selected else "secondary",
            use_container_width=True,
            on_click=_toggle_trending_post_selection,
            args=(post["id"],),
        )


def _handoff_trending_to_create(script: str, keyword: str) -> None:
    """把精修确认的文案带进做视频页：文案已就绪，素材/模板照常可选。

    同时种好快速通道与精细通道两侧的会话值——用户无论点「一键剪辑」还是
    「精细剪辑」，文案都在位，不需要再生成一遍。
    """
    text = str(script or "").strip()
    if not text:
        return
    st.session_state[QUICK_PREFILL_SCRIPT_KEY] = text
    st.session_state[QUICK_PREFILL_SCRIPT_EDITOR_KEY] = text
    st.session_state["video_script"] = text
    subject = str(keyword or "").strip() or text[:24]
    st.session_state["quick_create_subject"] = subject
    st.session_state["video_subject"] = subject
    _goto_page("create")


def _current_quick_prefill_script() -> str:
    """四步流程「我的文案」当前值：AI 写的草稿或用户自己写的文案。

    一律取编辑框当前内容——自己写的文案同样是出片依据（此前只有 AI 草稿
    才生效、自己写的会被无视，且空稿 bug 让"写好了"变谎言）。
    """
    return str(st.session_state.get(QUICK_PREFILL_SCRIPT_EDITOR_KEY) or "").strip()


def _render_trending_page() -> None:
    """一键追爆款页：找参照 → 挑卡片 → AI 改写 → 精修 → 去生成视频。"""
    st.markdown(
        f'<div class="inzir-page-head"><h1>{tr("Trending Page Title")}</h1>'
        f'<p>{tr("Trending Page Sub")}</p></div>',
        unsafe_allow_html=True,
    )
    st.write("")

    if TRENDING_KEYWORD_KEY not in st.session_state:
        st.session_state[TRENDING_KEYWORD_KEY] = _trending_default_keyword()
    keyword = st.text_input(
        tr("Trending Keyword Label"),
        placeholder=tr("Trending Keyword Placeholder"),
        key=TRENDING_KEYWORD_KEY,
    ).strip()
    st.caption(tr("Trending Keyword Help"))
    fetch_clicked = st.button(
        tr("Trending Fetch Button"),
        key="trending_fetch_button",
        type="primary",
        icon=":material/local_fire_department:",
        use_container_width=True,
    )
    if fetch_clicked:
        if not keyword:
            st.warning(tr("Trending Fetch Empty"))
            return
        with st.spinner(tr("Trending Fetching")):
            posts = trending.fetch_trending_posts(
                keyword=keyword,
                business_context=_trending_business_context(),
                language=str(st.session_state.get("video_language") or ""),
            )
        if not posts:
            st.error(tr("Trending Fetch Failed"))
            return
        # 新一批参照到手：清掉旧挑选与旧草稿，避免跨批次串状态。
        st.session_state[TRENDING_POSTS_KEY] = posts
        st.session_state[TRENDING_SELECTED_IDS_KEY] = []
        st.session_state.pop(TRENDING_DRAFT_KEY, None)
        st.session_state.pop(TRENDING_DRAFT_EDITOR_KEY, None)

    posts = st.session_state.get(TRENDING_POSTS_KEY) or []
    if not posts:
        return

    # ---- 卡片区：文案全文展示，挑中意的（可多选） ----
    st.caption(tr("Trending Source Hint"))
    selected_ids = list(st.session_state.get(TRENDING_SELECTED_IDS_KEY, []))
    card_cols = st.columns(2, gap="medium")
    for index, post in enumerate(posts):
        with card_cols[index % 2]:
            _render_trending_post_card(post, post["id"] in selected_ids)

    selected_posts = [post for post in posts if post["id"] in selected_ids]
    if selected_posts:
        st.markdown(
            f'<div class="inzir-quick-step-title">'
            f'{tr("Trending Selected Count").format(count=len(selected_posts))}'
            f"</div>",
            unsafe_allow_html=True,
        )

    # ---- AI 改写：挑中的参照 → 这家店自己的文案 ----
    if st.button(
        tr("Trending Rewrite Button"),
        key="trending_rewrite_button",
        type="primary",
        icon=":material/auto_fix_high:",
        use_container_width=True,
        disabled=not selected_posts,
    ):
        with st.spinner(tr("Trending Rewriting")):
            draft = trending.rewrite_trending_posts(
                posts=selected_posts,
                keyword=keyword,
                business_context=_trending_business_context(),
                language=str(st.session_state.get("video_language") or ""),
            )
        if draft:
            st.session_state[TRENDING_DRAFT_KEY] = draft
            st.session_state[TRENDING_DRAFT_EDITOR_KEY] = draft
            st.toast(tr("Trending Rewrite Button"), icon=":material/auto_fix_high:")
        else:
            st.error(tr("Trending Rewrite Failed"))

    # ---- 精修确认：文案可直接改，确认后带着它进入做视频流程 ----
    draft = str(st.session_state.get(TRENDING_DRAFT_KEY) or "").strip()
    if not draft:
        return
    st.markdown(
        f'<div class="inzir-quick-step-title">'
        f'{tr("Trending Draft Title")}'
        f'<span class="inzir-quick-step-hint">'
        f'{tr("Trending Draft Help")}</span></div>',
        unsafe_allow_html=True,
    )
    st.text_area(
        tr("Trending Draft Title"),
        key=TRENDING_DRAFT_EDITOR_KEY,
        height=160,
        label_visibility="collapsed",
    )
    action_cols = st.columns([3, 1])
    with action_cols[0]:
        go_clicked = st.button(
            tr("Trending Go Create"),
            key="trending_go_create_button",
            type="primary",
            icon=":material/movie:",
            use_container_width=True,
        )
    with action_cols[1]:
        if st.button(
            tr("Trending Rewrite Again"),
            key="trending_rewrite_again_button",
            use_container_width=True,
        ):
            # 换一版：清掉草稿退回挑选区，重挑或直接再改写都行。
            st.session_state.pop(TRENDING_DRAFT_KEY, None)
            st.session_state.pop(TRENDING_DRAFT_EDITOR_KEY, None)
            st.rerun(scope="app")
            return
    if go_clicked:
        final_script = str(
            st.session_state.get(TRENDING_DRAFT_EDITOR_KEY) or draft
        ).strip()
        if not final_script:
            st.warning(tr("Trending Draft Empty"))
            return
        _handoff_trending_to_create(final_script, keyword)
        st.rerun(scope="app")


def _home_page_greeting():
    hour = datetime.now().hour
    if hour < 11:
        return tr("Home Greeting Morning")
    if hour < 14:
        return tr("Home Greeting Noon")
    if hour < 18:
        return tr("Home Greeting Afternoon")
    return tr("Home Greeting Evening")


def _render_home_page():
    """首页：问候 + 快速开始 + 正在制作 + 最近作品（设计规范 §4）。"""
    st.markdown(
        f"""<div class="inzir-hero">
            <h1>{_home_page_greeting()}</h1>
            <p>{tr("Home Hero Sub")}</p>
        </div>""",
        unsafe_allow_html=True,
    )
    st.write("")

    quick_cols = st.columns(3, gap="large")
    with quick_cols[0]:
        st.button(
            tr("Home Quick Create"),
            key="home_start_button",
            type="primary",
            use_container_width=True,
            on_click=_goto_page,
            args=("create",),
        )
        st.caption(tr("Home Quick Create Hint"))
    with quick_cols[1]:
        st.button(
            tr("Home Quick Trending"),
            key="home_open_trending_button",
            type="secondary",
            use_container_width=True,
            on_click=_goto_page,
            args=("trending",),
        )
        st.caption(tr("Home Quick Trending Hint"))
    with quick_cols[2]:
        st.button(
            tr("Home Quick Works"),
            key="home_open_works_button",
            type="secondary",
            use_container_width=True,
            on_click=_open_works_library_dialog,
        )
        st.caption(tr("Home Quick Works Hint"))

    st.subheader(tr("Home In Progress"))
    summaries = _collect_task_summaries()
    running = [
        t
        for t in summaries
        if _normalize_task_state(t.get("state")) == const.TASK_STATE_PROCESSING
    ]
    if running:
        task = running[0]
        st.markdown(
            f"""<div class="inzir-card">
                <div style="font-weight:600;font-size:15.5px">{task.get("subject", "")}</div>
                <div class="inzir-muted" style="font-size:13px;margin-top:6px">
                    {tr("Home Task Running Hint")}
                </div>
            </div>""",
            unsafe_allow_html=True,
        )
    else:
        st.caption(tr("Home No Running Task"))

    st.subheader(tr("Home Recent Works"))
    done = [
        t
        for t in summaries
        if _normalize_task_state(t.get("state")) == const.TASK_STATE_COMPLETE
        and t.get("video_file")
    ][:3]
    if done:
        work_cols = st.columns(len(done), gap="large")
        for col, task in zip(work_cols, done):
            with col:
                st.markdown(
                    f"""<div class="inzir-card">
                        <div class="inzir-tag-ok">{tr("Task Status Complete")}</div>
                        <div style="font-weight:600;margin-top:10px;line-height:1.5">
                            {task.get("subject", "")}
                        </div>
                        <div class="inzir-muted" style="font-size:12px;margin-top:8px">
                            {_format_task_time(task.get("mtime"))}
                        </div>
                    </div>""",
                    unsafe_allow_html=True,
                )
        st.button(
            tr("Home Go Works"),
            key="home_go_works_button",
            type="secondary",
            on_click=_open_works_library_dialog,
        )
    else:
        st.caption(tr("Home No Works Yet"))


def _render_shops_page():
    """我的店铺：商家档案管理（行业门类自动填好，用户不可见手选）。"""
    st.markdown(f"## {tr('Nav My Shops')}")
    st.caption(tr("Shops Page Hint"))
    _render_merchant_profile_panel()


def _voice_display_language() -> str:
    """当前界面语言对应的音色展示语言（中文或英文兜底）。

    format_func 回调可能在脚本运行上下文之外被 AppTest 等工具重放，此时
    不能读取 st.session_state，因此这里统一吞掉异常并回退英文。
    """
    try:
        return voice_display.resolve_language(st.session_state.get("ui_language", ""))
    except Exception:
        return voice_display.FALLBACK_LANGUAGE


def _voice_gender_labels() -> dict:
    """性别词跟随界面语言。

    「女声/男声」是音色语境下的说法，与素材、店铺等页面的「女性/男性」
    不是同一批文案，因此单独维护两个 key，缺翻译时由展示模块回退内建词。
    """
    try:
        return {
            "Female": tr("Voice Label Female"),
            "Male": tr("Voice Label Male"),
        }
    except Exception:
        return {}


def _voice_display_info(voice_name: str, minimax_voice_labels=None, language=None):
    """把原始音色标识转成展示信息（名称/语言/性别/单行名）。

    音色标识是 Provider 的内部编码（``zh-CN-XiaoxiaoNeural-Female``），
    对任何语言的用户都不可读，统一交给 ``app.services.voice_display``
    翻译成「晓晓 · 中文（简体，中国）· 女声」。
    """
    value = str(voice_name or "")
    if voice.is_no_voice(value):
        # 「无配音」是产品语义而不是音色，由调用方按界面语言展示。
        return voice_display.VoiceDisplay(
            name=tr("No Voice Selected"), subtitle="", gender="", label=tr("No Voice Selected")
        )
    return voice_display.describe(
        value,
        language=language or _voice_display_language(),
        gender_labels=_voice_gender_labels(),
        minimax_voice_labels=minimax_voice_labels,
    )


def _friendly_voice_label(voice_name: str, minimax_voice_labels=None, language=None) -> str:
    """把各服务的原始音色 ID 转成浏览用的单行展示名，与配音下拉框口径一致。"""
    return _voice_display_info(
        voice_name,
        minimax_voice_labels=minimax_voice_labels,
        language=language,
    ).label


def _get_voices_page_catalog(tts_server: str, saved_voice_name: str):
    """读取某个配音服务的可选音色目录，返回 (音色列表, MiniMax 文案映射)。

    与「做视频」Step B 使用同一批 Provider 目录函数和会话缓存，确保两个
    入口看到的音色集合完全一致；凭证输入由设置页承载。
    """
    if tts_server == "minimax-tts":
        effective_api_key = _sync_minimax_tts_api_key_input()
        endpoint = voice.get_minimax_tts_endpoint()
        if endpoint not in (voice.MINIMAX_TTS_GLOBAL_URL, voice.MINIMAX_TTS_CN_URL):
            endpoint = voice.MINIMAX_TTS_GLOBAL_URL
        available_voices = _get_cached_minimax_voices(effective_api_key, endpoint)
        voice_labels = {
            f"minimax:{item['voice_id']}": (
                f"{item['voice_name']} ({item['voice_id']})"
                if item["voice_name"] != item["voice_id"]
                else item["voice_id"]
            )
            for item in available_voices
            if item.get("voice_id")
        }
        configured_voice_id = str(
            config.minimax_tts.get("voice_id", voice.MINIMAX_TTS_DEFAULT_VOICE)
            or voice.MINIMAX_TTS_DEFAULT_VOICE
        ).strip()
        configured_voice = f"minimax:{configured_voice_id}"
        # 配置里的 Voice ID 可能来自列表外的克隆音色，浏览时同样要能看到并选中。
        voice_labels.setdefault(configured_voice, configured_voice_id)
        return list(voice_labels), voice_labels
    if tts_server == "siliconflow":
        return list(voice.get_siliconflow_voices()), {}
    if tts_server == "gemini-tts":
        return list(voice.get_gemini_voices()), {}
    if tts_server == "mimo-tts":
        return list(voice.get_mimo_voices()), {}
    if tts_server == "elevenlabs":
        saved_elevenlabs_api_key = _sync_elevenlabs_api_key_input()
        cache_key = f"elevenlabs_voices_{saved_elevenlabs_api_key}"
        if cache_key not in st.session_state:
            st.session_state[cache_key] = voice.get_elevenlabs_voices(
                saved_elevenlabs_api_key
            )
        return list(st.session_state[cache_key]), {}
    if tts_server == "chatterbox":
        _sync_chatterbox_config_from_session_state()
        return list(voice.get_chatterbox_voices()), {}
    if tts_server == "kokoro":
        _sync_kokoro_config_from_session_state()
        return _get_kokoro_voice_options(saved_voice_name), {}
    if tts_server == "fish_audio":
        return list(voice.get_fish_audio_voices()), {}
    if tts_server == "voxcpm":
        return list(voice.get_voxcpm_voices()), {}

    # Azure V1/V2：V2 音色名含 "V2"，其余为 V1（Edge TTS）。
    filtered_voices = [
        v
        for v in voice.get_all_azure_voices(filter_locals=None)
        if ("V2" in v) == (tts_server == "azure-tts-v2")
    ]
    return filtered_voices, {}


def _apply_global_voice_selection(tts_server: str, voice_name: str) -> None:
    """把音色选择页的决定写入全局配置，并同步创作流程的控件会话状态。

    音色与服务只存一份：config.ui 的 ``tts_server`` / ``voice_name``。
    「做视频」Step B 的两个下拉框持有各自的 Streamlit 会话状态，只改配置
    会让它们在本会话内继续显示旧值，因此这里同时预写控件键，保证试听、
    提交和音色选择页读到的都是同一个音色。
    """
    _set_runtime_config("ui", "tts_server", tts_server)
    if voice_name and not voice.is_no_voice(voice_name):
        _set_runtime_config("ui", "voice_name", voice_name)
    if voice.is_minimax_voice(voice_name):
        _set_runtime_config(
            "minimax_tts", "voice_id", voice_name.split(":", 1)[1]
        )
    # 只同步当前语言的控件键；语言切换时 localized_widget_key 会强制重建
    # 控件并重新读取配置，不会残留旧状态。
    st.session_state[localized_widget_key("tts_server_select")] = tts_server
    st.session_state[
        localized_widget_key(f"speech_synthesis_select_{tts_server}")
    ] = voice_name


def _render_voices_page_card_preview(tts_server: str, voice_value: str) -> None:
    """音色卡片试听：固定短文案 + 会话级指纹缓存，控制付费 Provider 成本。

    复用 Step B 的试听合成与指纹机制（`_synthesize_voice_preview` /
    `_voice_preview_fingerprint` / `_get_voice_preview_sample`），但缓存
    按指纹独立保存，浏览多个音色时每个音色只合成一次，参数不变不重复
    扣费。服务未配置凭证时按钮禁用，避免点了必然失败。
    """
    if not voice.is_tts_server_ready(tts_server):
        return
    preview_requested = st.button(
        tr("Play Voice"),
        key=f"voices_page_preview_{voice_value}",
        icon=":material/graphic_eq:",
        use_container_width=True,
    )
    if not preview_requested:
        return

    sample_content = _get_voice_preview_sample(voice_value)
    provider_signature = _get_voice_preview_provider_signature(tts_server)
    fingerprint = _voice_preview_fingerprint(
        preview_type="voices_page_sample",
        content=sample_content,
        tts_server=tts_server,
        voice_name=voice_value,
        voice_rate=1.0,
        voice_volume=1.0,
        provider_signature=provider_signature,
    )
    preview_cache = st.session_state.setdefault("voices_page_preview_cache", {})
    cached = preview_cache.get(fingerprint)
    if cached is None:
        try:
            with st.spinner(tr("Synthesizing Voice")):
                preview_result = _synthesize_voice_preview(
                    content=sample_content,
                    preview_type="voices_page_sample",
                    selected_tts_server=tts_server,
                    voice_name=voice_value,
                    voice_rate=1.0,
                    voice_volume=1.0,
                )
        except Exception as exc:
            logger.exception("voices page voice preview failed")
            st.error(tr("Voice Preview Failed").format(error=str(exc)))
            return
        if preview_result and preview_result.get("busy"):
            st.warning(tr("Voice Preview Busy"))
            return
        if not preview_result:
            st.error(tr("Voice Preview Failed").format(error="empty audio"))
            return
        preview_cache[fingerprint] = preview_result
        cached = preview_result

    audio_bytes = cached.get("audio_bytes")
    if audio_bytes:
        st.audio(audio_bytes, format=cached.get("mime_type") or "audio/mpeg")


def _render_voices_page():
    """音色选择：浏览各配音服务的可选音色，选中的音色作为视频配音的默认值。

    选中状态写入 config.ui（与「做视频」Step B 共享同一份配置），因此两条
    路径天然同步：本页选择会更新 Step B 下拉框的默认值，Step B 的选择也会
    在本页的卡片高亮中反映出来。
    """
    st.markdown(f"## {tr('Nav Voices')}")
    st.caption(tr("Voices Page Hint"))

    # 我的克隆声音分区：与预置音色库分开，两种选音色方式一目了然。
    st.markdown(f"### {tr('Clone Voices Section')}")
    _render_saved_clone_voices_section(source="voices_page")
    st.divider()

    tts_server_values = [server_value for server_value, _ in TTS_SERVER_OPTIONS]
    saved_tts_server = str(config.ui.get("tts_server", "azure-tts-v1"))
    if saved_tts_server not in tts_server_values:
        saved_tts_server = "azure-tts-v1"

    # 本页选择器与会话状态绑定；若服务是在「做视频」Step B（或上一轮任务）
    # 修改的，这里强制跟随全局配置，避免本页显示一个已被替换的旧服务。
    provider_widget_key = localized_widget_key("voices_page_tts_server_select")
    last_known_server = st.session_state.get("voices_page_last_known_server")
    if last_known_server is not None and saved_tts_server != last_known_server:
        st.session_state[provider_widget_key] = saved_tts_server
    # 未配置凭证的服务在下拉框里直接标注，用户不用点进去才发现不可用。
    # 标注文案在闭包外取好，避免 format_func 在 AppTest 环境访问会话状态。
    missing_marker = tr("Voices Provider Missing Credentials")

    def _voices_provider_label(value):
        label = TTS_SERVER_LABELS.get(value, value)
        if voice.is_tts_server_ready(value):
            return label
        return f"{label} {missing_marker}"

    tts_server = stable_selectbox(
        tr("Voices Page Provider"),
        options=tts_server_values,
        default_value=saved_tts_server,
        key="voices_page_tts_server_select",
        format_func=_voices_provider_label,
    )
    if not voice.is_tts_server_ready(tts_server):
        st.warning(tr("Voices Provider Not Ready Warning"))
    if tts_server != saved_tts_server:
        # 服务切换立即写回全局；音色保持原值，由 Step B 按新服务的语言默认
        # 音色兜底，避免把旧服务的音色 ID 误写进新服务。
        _set_runtime_config("ui", "tts_server", tts_server)
        st.session_state[localized_widget_key("tts_server_select")] = tts_server
    st.session_state["voices_page_last_known_server"] = tts_server

    saved_voice_name = str(config.ui.get("voice_name", "") or "")
    voices_catalog, minimax_voice_labels = _get_voices_page_catalog(
        tts_server, saved_voice_name
    )

    # MiniMax 音色需要主动查询账号目录；未加载时先给一次性加载入口。
    if tts_server == "minimax-tts" and not voices_catalog:
        if st.button(
            tr("Load MiniMax Voices"),
            key="voices_page_load_minimax_button",
            icon=":material/refresh:",
            use_container_width=True,
        ):
            effective_api_key = _sync_minimax_tts_api_key_input()
            endpoint = voice.get_minimax_tts_endpoint()
            if endpoint not in (
                voice.MINIMAX_TTS_GLOBAL_URL,
                voice.MINIMAX_TTS_CN_URL,
            ):
                endpoint = voice.MINIMAX_TTS_GLOBAL_URL
            try:
                available_voices = voice.get_minimax_voice_catalog(
                    api_key=effective_api_key,
                    endpoint=endpoint,
                    voice_type="all",
                )
                _cache_minimax_voices(effective_api_key, endpoint, available_voices)
                st.toast(
                    tr("MiniMax Voices Loaded").format(count=len(available_voices))
                )
            except Exception as exc:
                logger.warning(f"load MiniMax voices failed: {exc}")
                st.error(tr("MiniMax Voices Load Failed").format(error=str(exc)))
        voices_catalog, minimax_voice_labels = _get_voices_page_catalog(
            tts_server, saved_voice_name
        )

    if tts_server == "voxcpm":
        st.info(tr("Voices Clone Hint"))

    # Azure 目录有数百个音色，先按语言收窄再浏览；其余服务目录较小不筛选。
    if tts_server in ("azure-tts-v1", "azure-tts-v2") and voices_catalog:
        locales = sorted(
            {
                "-".join(v.split("-")[:2])
                for v in voices_catalog
                if v.count("-") >= 2
            }
        )
        locale_options = [""] + locales
        ui_language = str(st.session_state.get("ui_language", "") or "").lower()
        preferred_locale = next(
            (
                locale
                for locale in locales
                if locale.split("-")[0].lower() == ui_language.split("-")[0]
            ),
            "",
        )
        # format_func 在控件会话回放时也会被 AppTest/前端调用，不能在里面
        # 再访问 st.session_state（tr 需要）；标签先在脚本运行期取好再闭包捕获。
        # 语言名同样要翻译：下拉框里出现 zh-CN 这种标识，用户根本看不懂。
        display_language = _voice_display_language()
        all_languages_label = tr("Voices Language All")
        locale_labels = {
            locale: voice_display.locale_name(locale, display_language) or locale
            for locale in locales
        }
        selected_locale = stable_selectbox(
            tr("Voices Language Filter"),
            options=locale_options,
            default_value=preferred_locale,
            key=f"voices_page_locale_{tts_server}",
            format_func=lambda value, _all=all_languages_label, _labels=locale_labels: (
                _all if not value else _labels.get(value, value)
            ),
        )
        if selected_locale:
            voices_catalog = [
                v for v in voices_catalog if v.startswith(f"{selected_locale}-")
            ]

    search_text = str(
        st.text_input(
            tr("Voices Search Label"),
            value="",
            key=f"voices_page_search_{tts_server}",
            placeholder=tr("Voices Search Placeholder"),
        )
    ).strip()

    def _matches(voice_value: str) -> bool:
        if not search_text:
            return True
        # 原始标识与友好名都参与匹配：老用户按 ID 搜得到，新用户搜
        # 「晓晓」「中文」也能命中。
        haystack = " ".join(
            (
                voice_value.lower(),
                _friendly_voice_label(
                    voice_value, minimax_voice_labels
                ).lower(),
            )
        )
        return search_text.lower() in haystack

    visible_voices = [v for v in voices_catalog if _matches(v)]

    if saved_voice_name in visible_voices:
        st.success(
            tr("Voices Current Selection").format(
                voice=_friendly_voice_label(saved_voice_name, minimax_voice_labels)
            )
        )
    elif voices_catalog:
        st.info(tr("Voices No Selection"))

    if not voices_catalog:
        st.warning(tr("Voices Empty Hint"))
        return
    if not visible_voices:
        st.caption(tr("Voices No Matches"))
        return

    # 店铺卡片同款网格：整卡展示 + 标签 + 选定按钮，选中项高亮。
    card_cols = st.columns(2, gap="medium")
    for index, voice_value in enumerate(visible_voices):
        is_selected = voice_value == saved_voice_name
        info = _voice_display_info(voice_value, minimax_voice_labels)
        selected_class = " is-selected" if is_selected else ""
        with card_cols[index % 2]:
            # 标题是音色昵称（晓晓），第二行是语言（中文（简体，中国）），
            # 原始 voice ID 不再直接展示——它是 Provider 的内部编码。
            # 展示名可能来自用户自建房服务配置，注入前统一做 HTML 转义。
            st.markdown(
                f"""<div class="inzir-store-card{selected_class}">
                    <p class="inzir-store-name">{html.escape(info.name)}</p>
                    <p class="inzir-store-meta">{html.escape(info.subtitle) or "&nbsp;"}</p>
                </div>""",
                unsafe_allow_html=True,
            )
            if info.gender:
                st.markdown(
                    f'<span class="inzir-tag-info">{html.escape(info.gender)}</span>',
                    unsafe_allow_html=True,
                )
            st.button(
                tr("Voices Using Button")
                if is_selected
                else tr("Voices Use Button"),
                key=f"voices_page_use_{voice_value}",
                type="primary" if is_selected else "secondary",
                disabled=is_selected,
                use_container_width=True,
                on_click=_select_voice_from_voices_page,
                args=(tts_server, voice_value),
            )
            _render_voices_page_card_preview(tts_server, voice_value)


def _select_voice_from_voices_page(tts_server: str, voice_name: str) -> None:
    """卡片按钮回调：写全局配置 + 跨重跑的操作反馈。"""
    _apply_global_voice_selection(tts_server, voice_name)
    _flash(
        tr("Voices Selected Toast").format(
            voice=_friendly_voice_label(voice_name)
        ),
        icon=":material/check_circle:",
    )


def _render_application():
    """按固定顺序渲染侧边导航、顶部栏、弹窗与当前页面内容。"""
    # 每轮开头重置「声音引擎」凭证控件登记：设置弹窗先于页面内容渲染，
    # 页面（如 ElevenLabs 配乐）凭本轮登记判断能否安全渲染共享 Key 控件。
    st.session_state["_voice_engine_rendered_keys"] = set()
    # 操作反馈先行弹出：上一轮记录的 flash 消息必须在任何页面内容之前
    # 显示，否则弹窗/页面渲染的耗时会让用户再次"看不到反馈"。
    _render_flash_message()
    _render_sidebar_nav()
    _render_top_bar()

    if st.session_state.get("work_rename_dialog_open", False):
        _render_work_rename_dialog()

    if st.session_state.get("work_preview_dialog_open", False):
        _render_work_preview_dialog()

    if st.session_state.get("material_preview_dialog_open", False):
        _render_material_preview_dialog()

    if st.session_state.get("material_picker_open", False):
        _render_material_picker_dialog()

    if st.session_state.get("settings_dialog_open", False):
        _render_settings_dialog()

    if _apply_pending_settings_preset():
        st.success(tr("Settings Preset Imported"))

    restore_applied = _apply_pending_task_restore()
    restore_candidate_id = st.session_state.get("task_restore_candidate_id")
    if restore_candidate_id:
        _render_task_restore_dialog(restore_candidate_id)
    restore_succeeded = st.session_state.pop("task_restore_succeeded", False)
    if restore_applied or restore_succeeded:
        # 恢复确认走 toast（事件容器）而不是内联 success：内联提示只出现在恢复的
        # 那一次运行里，会让同页元素在相邻运行间产生位移，破坏 AppTest 的树对齐。
        st.toast(tr("Task Configuration Loaded"))

    _render_uploader_locale_style()
    current_page = st.session_state.get("current_page", "home")
    # 引导浮层只属于做视频页：离开后残留的浮层会压住内容，统一清掉。
    if current_page != "create":
        st.markdown(
            "<style>.driver-popover, .driver-overlay, .driver-active-element"
            " { display: none !important; }</style>",
            unsafe_allow_html=True,
        )
    if current_page != "home":
        _render_back_bar()
    if current_page == "home":
        _render_home_page()
        _save_runtime_config()
        return

    if current_page == "shops":
        _render_shops_page()
        _save_runtime_config()
        return

    if current_page == "voices":
        _render_voices_page()
        _save_runtime_config()
        return

    if current_page == "works":
        _render_works_page()
        _save_runtime_config()
        return

    if current_page == "materials":
        _render_material_center_page()
        _save_runtime_config()
        return

    if current_page == "trending":
        _render_trending_page()
        _save_runtime_config()
        return

    # 做视频（v3）：默认走四步向导，模式不再页顶二选一——「一键剪辑 / 精细
    # 剪辑」在第④步出片时决定要多少控制权；精细模式头部提供返回入口。
    st.markdown(
        f'<div class="inzir-page-head"><h1>{tr("Create Page Title")}</h1>'
        f'<p>{tr("Create Page Sub")}</p></div>',
        unsafe_allow_html=True,
    )
    active_mode = _active_create_mode()
    _hide_inactive_create_mode(active_mode)
    # 引导浮层放在两个面板之外：面板会被 Tab 折叠，引导必须始终可见。
    render_onboarding_tour()

    _ensure_material_picker_filter_state()
    # 选素材弹窗挂在两个模式面板之外（st.dialog 在容器内不渲染，见函数注释）。
    _render_quick_material_picker_if_open()

    with st.container(key="create_mode_panel_quick"):
        _render_quick_create_card()

    with st.container(key="create_mode_panel_fine"):
        st.button(
            tr("Back To Quick Mode"),
            key="fine_mode_back_button",
            icon=":material/arrow_back:",
            on_click=_switch_fine_to_quick,
        )
        _render_creation_step_bar()
        params = VideoParams(video_subject="")
        params.match_materials_to_script = bool(
            st.session_state.get("match_materials_to_script", False)
        )
        with st.container(key="main_settings_grid"):
            _render_script_settings(st.container(), params)

        with _creation_step_card(2):
            st.subheader(tr("Creation Step B"))
            template_labels = {
                "general": tr("Industry General"),
                "renovation": tr("Industry Renovation"),
                "enterprise": tr("Industry Enterprise"),
                "knowledge": tr("Industry Knowledge"),
            }
            style_labels = {
                "professional": tr("Style Professional"),
                "energetic": tr("Style Energetic"),
                "warm": tr("Style Warm"),
                "cinematic": tr("Style Cinematic"),
            }
            st.info(
                tr("Creation Summary").format(
                    template=template_labels.get(
                        str(st.session_state.get("industry_template") or ""),
                        tr("Industry General"),
                    ),
                    style=style_labels.get(
                        str(st.session_state.get("creation_style") or ""),
                        tr("Style Professional"),
                    ),
                )
            )

            video_count_options = [1, 3, 5]
            video_count_option_template = tr("Video Version Count Option")
            params.video_count = stable_selectbox(
                tr("How Many Video Versions"),
                options=video_count_options,
                default_value=_saved_ui_choice("video_count", video_count_options, 1),
                key="video_count_select",
                format_func=lambda count: video_count_option_template.format(count=count),
                help=tr("How Many Video Versions Help"),
            )
            _set_runtime_config("ui", "video_count", params.video_count)

            # 画面包装：剪辑风格 + 字幕样式 + 镜头节奏 + 配乐打包成一套效果，
            # 点一张卡就完成「智能包装」，不用逐项调参数。
            st.subheader(tr("Packaging Section"))
            st.caption(tr("Packaging Section Help"))
            _render_packaging_gallery()

            # 选了具体模板时：字幕样式/配音/转场节奏/配乐/封面标题全部由
            # 模板接管，细节选项不再平铺——收进一个折叠区，想覆盖才展开。
            # 没选模板（智能推荐）时保持原有布局，全部细节可见可调。
            packaging_takes_over = (
                _current_packaging_template()
                != packaging_templates.PACKAGING_ID_AUTO
            )
            uploaded_files = _render_material_pickup_section(params)

            if packaging_takes_over:
                st.info(tr("Packaging Took Over"))
                with st.expander(tr("Override Template Details"), expanded=False):
                    st.caption(tr("Cover Title Style Help"))
                    _render_cover_title_style_cards()
                    st.divider()
                    st.caption(tr("Voice & Subtitle Section"))
                    voice_panels = st.columns(2)
                    (
                        uploaded_audio_file,
                        uploaded_bgm_file,
                        voice_mode,
                    ) = _render_audio_settings(voice_panels[0], params)
                    _render_subtitle_settings(voice_panels[1], params)
                    st.divider()
                    _render_advanced_script_settings(params)
                    _render_video_settings(st.container(), params)
            else:
                # 封面标题样式（原第三步卡片迁入）：随风格 chips 取默认值，
                # 需要时在这里推翻；收进折叠区保持 Step B 在 1.5 屏内。
                with st.expander(tr("Cover Title Style"), expanded=False):
                    st.caption(tr("Cover Title Style Help"))
                    _render_cover_title_style_cards()

                # 声音与字幕是小白最关心的选择，按设计规范从详细设置提升为主
                # 流程显眼区块；画面细节（画幅、转场等）继续收在详细设置里。
                st.subheader(tr("Voice & Subtitle Section"))
                voice_panels = st.columns(2)
                (
                    uploaded_audio_file,
                    uploaded_bgm_file,
                    voice_mode,
                ) = _render_audio_settings(voice_panels[0], params)
                _render_subtitle_settings(voice_panels[1], params)

                with st.container(key="advanced_settings_creation"):
                    with st.expander(tr("Advanced Settings"), expanded=False):
                        _render_advanced_script_settings(params)
                        _render_video_settings(st.container(), params)

            # Step B 也要能退回上一步（用户要求：跳页必须可返回）。
            _render_step_nav(2)

            generation_submitted = _render_generation_controls(
                params,
                uploaded_files,
                uploaded_audio_file,
                uploaded_bgm_file,
                voice_mode,
            )

    # 生成中的任务进度不能随模式面板折叠被隐藏：当正在看的模式不是提交任务
    # 的那个模式时，把当前任务的进度补渲染到页面级（同一任务始终只渲染一处）。
    submitted_mode = st.session_state.get("last_generation_mode")
    viewing_other_mode = (
        submitted_mode == CREATE_MODE_QUICK and active_mode == CREATE_MODE_FINE
    ) or (
        active_mode == CREATE_MODE_QUICK and submitted_mode != CREATE_MODE_QUICK
    )
    if viewing_other_mode and st.session_state.get("current_generation_task_id"):
        _render_current_generation_task()

    # 生成分支在启动后台线程前已经请求过保存。普通控件交互继续请求非阻塞保存；
    # 如果后台任务正在使用配置，配置层会在任务结束时自动应用并落盘最新值。
    if not generation_submitted:
        _save_runtime_config()


_render_application()
