import itertools
import io
import math
import os
import random
import re
import gc
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from contextlib import ExitStack, redirect_stdout
from functools import lru_cache
from pathlib import Path
from typing import List
from loguru import logger
import numpy as np
from moviepy import (
    AudioFileClip,
    ColorClip,
    CompositeAudioClip,
    CompositeVideoClip,
    ImageClip,
    TextClip,
    VideoFileClip,
    afx,
)
from moviepy.video.tools.subtitles import SubtitlesClip
from PIL import Image, ImageDraw, ImageFont

from app.config import config
from app.models import const
from app.models.schema import (
    MaterialInfo,
    VideoAspect,
    VideoConcatMode,
    VideoFitMode,
    VideoParams,
    VideoTransitionMode,
)
from app.services import bgm as bgm_service
from app.services import fancy_text
from app.services.utils import video_effects
from app.utils import file_security, utils

class SubClippedVideoClip:
    def __init__(
        self,
        file_path,
        start_time=None,
        end_time=None,
        width=None,
        height=None,
        duration=None,
        source_file_path=None,
    ):
        self.file_path = file_path
        self.start_time = start_time
        self.end_time = end_time
        self.width = width
        self.height = height
        self.source_file_path = source_file_path or file_path
        if duration is None:
            self.duration = end_time - start_time
        else:
            self.duration = duration

    def __str__(self):
        return f"SubClippedVideoClip(file_path={self.file_path}, start_time={self.start_time}, end_time={self.end_time}, duration={self.duration}, width={self.width}, height={self.height})"


audio_codec = "aac"
# Docker 里的 ffmpeg/AAC 组合在默认配置下更容易出现音频质量波动，
# 这里显式抬高音频码率，避免成片阶段因为默认值过低而引入明显失真。
audio_bitrate = "192k"
fps = 30
# FFmpeg 按帧率拼接/转码时，最终时长可能比 MoviePy 读到的理论时长短几十毫秒。
# 这里给视频素材多留一个很小的安全余量，避免音频末尾因为帧舍入出现黑屏、
# 卡顿或最后一小段旁白没有画面的情况。
_VIDEO_DURATION_SAFETY_MARGIN = 0.1
_MIN_MATERIAL_DIMENSION = 480
# 消息类应用和部分编码器会把画面尺寸向下取整，例如 WhatsApp 会把 9:16 的
# 素材压成 478x850，比 480 少两个像素。直接按 480 硬卡会让这类素材全部被
# 丢弃，最终以 "no valid materials found" 整体失败。这里留一个很小的容差，
# 既能放行仅仅因为取整而略低于阈值的素材，也仍然能挡住真正的低清素材。
_MIN_DIMENSION_TOLERANCE = 10
_DEFAULT_VIDEO_CODEC = "libx264"
# ffmpeg 串联片段期间没有阶段日志，`subprocess.run` 又阻塞到进程退出，耗时拼接在
# 日志上表现为“无输出”。这里按间隔记录存活信息，便于区分编码中与已经卡死。
_FFMPEG_CONCAT_HEARTBEAT_SECONDS = 30.0
_SUBTITLE_SPRING_DURATION_SECONDS = 0.18
_MIN_SUBTITLE_SPRING_SCALE = 0.05
_MAX_SUBTITLE_SPRING_SCALE = 1.35
# 缓入缓出字幕动画（干净风格包装模板）：0.3-0.5s 淡入、0.3s 淡出，
# 不做弹跳/抖动/缩放等花哨效果。字幕极短（<0.8s）时按比例压缩，避免
# 刚淡入就立即淡出。
_SUBTITLE_FADE_IN_SECONDS = 0.4
_SUBTITLE_FADE_OUT_SECONDS = 0.0  # 2026-10-11：去掉淡出，硬切消失（用户反馈淡出有赶拍子感）
# 标题「微呼吸」动画：幅度 1.2%（约 ±13px @1080 短边），周期 6 秒，
# 慢到不会被当成位移，只提供一点"活着"的空气感。
_TITLE_BREATH_AMPLITUDE = 0.012
_TITLE_BREATH_PERIOD_SECONDS = 6.0
_SUPPORTED_VIDEO_CODECS = (
    "libx264",
    "h264_nvenc",
    "h264_amf",
    "h264_qsv",
    "h264_mf",
    "h264_videotoolbox",
)
_runtime_disabled_video_codecs = set()


def _get_subtitle_spring_scale(time_seconds: float, duration_seconds: float) -> float:
    """返回字幕弹跳动画在指定时间点使用的缩放比例。"""
    if duration_seconds <= 0 or time_seconds >= duration_seconds:
        return 1.0

    progress = max(0.0, min(time_seconds / duration_seconds, 1.0))
    scale = 1.0 - math.exp(-6.0 * progress) * math.cos(2.5 * math.pi * progress)
    return max(
        _MIN_SUBTITLE_SPRING_SCALE,
        min(scale, _MAX_SUBTITLE_SPRING_SCALE),
    )


def _scale_subtitle_frame_on_canvas(frame: np.ndarray, scale: float) -> np.ndarray:
    """
    在保持画布尺寸不变的前提下，围绕中心缩放字幕画面或透明蒙版。

    MoviePy 将字幕颜色帧和透明蒙版分开保存。弹跳动画必须对二者使用完全
    相同的缩放与裁剪，否则动画首帧会把透明区域当成黑色文字轮廓合成到视频
    上。二维数组表示取值为 0～1 的蒙版，三维数组表示 RGB/RGBA 颜色帧。
    """
    if frame.ndim not in (2, 3):
        raise ValueError("subtitle frame must be a 2D mask or 3D color frame")

    height, width = frame.shape[:2]
    scaled_width = max(1, int(round(width * scale)))
    scaled_height = max(1, int(round(height * scale)))
    offset = ((width - scaled_width) // 2, (height - scaled_height) // 2)

    if frame.ndim == 2:
        # MoviePy 蒙版使用 0～1 浮点数，Pillow 的 L 模式使用 0～255；转换后
        # 再恢复原始类型和范围，确保 CompositeVideoClip 的透明度语义不变。
        mask_image = Image.fromarray(
            np.clip(frame * 255.0, 0, 255).astype(np.uint8)
        )
        resized_mask = mask_image.resize(
            (scaled_width, scaled_height),
            Image.Resampling.BILINEAR,
        )
        mask_canvas = Image.new("L", (width, height), 0)
        mask_canvas.paste(resized_mask, offset)
        return (np.asarray(mask_canvas) / 255.0).astype(frame.dtype, copy=False)

    if frame.shape[2] not in (3, 4):
        raise ValueError("subtitle color frame must use RGB or RGBA channels")
    color_image = Image.fromarray(frame)
    resized_color = color_image.resize(
        (scaled_width, scaled_height),
        Image.Resampling.BILINEAR,
    )
    background = (0, 0, 0, 0) if frame.shape[2] == 4 else (0, 0, 0)
    color_canvas = Image.new(color_image.mode, (width, height), background)
    color_canvas.paste(resized_color, offset)
    return np.asarray(color_canvas).astype(frame.dtype, copy=False)


def _apply_subtitle_spring_animation(clip, subtitle_duration: float):
    """同时缩放字幕颜色帧与蒙版，避免弹跳动画出现黑色首帧。"""
    animation_duration = min(
        _SUBTITLE_SPRING_DURATION_SECONDS,
        max(0.0, subtitle_duration),
    )
    if animation_duration <= 0:
        return clip

    def transform_frame(get_frame, time_seconds):
        frame = get_frame(time_seconds)
        scale = _get_subtitle_spring_scale(time_seconds, animation_duration)
        if scale == 1.0:
            return frame
        return _scale_subtitle_frame_on_canvas(frame, scale)

    # apply_to=["mask"] 是修复的关键：MoviePy 默认只处理颜色帧，旧实现因此
    # 在每条字幕出现时短暂保留原尺寸蒙版，并显示黑色文字轮廓。
    return clip.transform(transform_frame, apply_to=["mask"])


def _apply_subtitle_fade_animation(clip, subtitle_duration: float):
    """缓入缓出：淡入 0.4s、淡出 0.3s，字幕极短时按比例压缩。

    与弹跳动画同样走 ``transform(apply_to=["mask"])``：颜色帧和透明蒙版
    使用同一个透明度系数，避免只淡颜色不淡蒙版（字幕底色发黑）。
    """
    duration = max(0.0, float(subtitle_duration))
    if duration <= 0:
        return clip
    fade_in = min(_SUBTITLE_FADE_IN_SECONDS, duration / 2.0)
    fade_out = min(_SUBTITLE_FADE_OUT_SECONDS, duration / 2.0)
    if fade_in <= 0 and fade_out <= 0:
        return clip

    def transform_frame(get_frame, time_seconds):
        alpha = 1.0
        if fade_in > 0 and time_seconds < fade_in:
            alpha = min(alpha, max(0.0, time_seconds / fade_in))
        if fade_out > 0 and time_seconds > duration - fade_out:
            alpha = min(alpha, max(0.0, (duration - time_seconds) / fade_out))
        if alpha >= 1.0:
            return get_frame(time_seconds)
        frame = get_frame(time_seconds)
        # 防御：空帧直接返回（避免 numpy 广播报错）
        if frame.size == 0 or 0 in frame.shape:
            return frame
        if frame.ndim == 2:
            # 蒙版：0~1 浮点
            return frame * alpha
        return (frame * alpha).astype(frame.dtype, copy=False)

    return clip.transform(transform_frame, apply_to=["mask"])


def _scale_frame_around_center(frame: np.ndarray, scale: float, center) -> np.ndarray:
    """围绕指定中心点缩放一帧（颜色帧或蒙版），画布尺寸不变。

    与 :func:`_scale_subtitle_frame_on_canvas` 的区别：后者围绕画布中心，
    而顶部标题的中心在画面上部，围绕画布中心缩放会让标题上下漂移
    （呼吸动画被感知成位移）。
    """
    if frame.ndim not in (2, 3):
        raise ValueError("frame must be a 2D mask or 3D color frame")
    height, width = frame.shape[:2]
    cx, cy = center
    scaled_width = max(1, int(round(width * scale)))
    scaled_height = max(1, int(round(height * scale)))
    # 中心点缩放后必须仍落在同一位置：offset = center*(1-scale)
    offset_x = int(round(cx * (1.0 - scale)))
    offset_y = int(round(cy * (1.0 - scale)))

    if frame.ndim == 2:
        mask_image = Image.fromarray(
            np.clip(frame * 255.0, 0, 255).astype(np.uint8)
        )
        resized = mask_image.resize(
            (scaled_width, scaled_height), Image.Resampling.BILINEAR
        )
        canvas = Image.new("L", (width, height), 0)
        canvas.paste(resized, (offset_x, offset_y))
        return (np.asarray(canvas) / 255.0).astype(frame.dtype, copy=False)

    if frame.shape[2] == 4:
        image = Image.fromarray(frame, "RGBA")
        resized = image.resize(
            (scaled_width, scaled_height), Image.Resampling.BILINEAR
        )
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        canvas.paste(resized, (offset_x, offset_y), resized)
        return np.asarray(canvas).astype(frame.dtype, copy=False)
    if frame.shape[2] == 3:
        image = Image.fromarray(frame, "RGB")
        resized = image.resize(
            (scaled_width, scaled_height), Image.Resampling.BILINEAR
        )
        canvas = Image.new("RGB", (width, height), (0, 0, 0))
        canvas.paste(resized, (offset_x, offset_y))
        return np.asarray(canvas).astype(frame.dtype, copy=False)
    raise ValueError(f"unsupported frame channels: {frame.shape[2]}")


def _get_title_breath_scale(time_seconds: float) -> float:
    """标题微呼吸：1 ± 1.2% 的正弦缩放，周期 6s。"""
    phase = 2.0 * math.pi * (time_seconds % _TITLE_BREATH_PERIOD_SECONDS) / _TITLE_BREATH_PERIOD_SECONDS
    return 1.0 + _TITLE_BREATH_AMPLITUDE * math.sin(phase)


def _apply_title_breathing(clip, center):
    """标题微呼吸动画：颜色帧与蒙版同步缩放，围绕标题自身中心。"""
    breath_center = center

    def transform_frame(get_frame, time_seconds):
        scale = _get_title_breath_scale(time_seconds)
        if abs(scale - 1.0) < 0.0015:
            return get_frame(time_seconds)
        return _scale_frame_around_center(
            get_frame(time_seconds), scale, breath_center
        )

    return clip.transform(transform_frame, apply_to=["mask"])


def _apply_title_fade_in(clip, duration: float, fade_seconds: float = 0.5):
    """标题入场淡入（颜色帧 + 蒙版同步），短标题按时长压缩。"""
    fade = min(fade_seconds, max(0.0, duration) / 2.0)
    if fade <= 0:
        return clip

    def transform_frame(get_frame, time_seconds):
        if time_seconds >= fade:
            return get_frame(time_seconds)
        alpha = max(0.0, time_seconds / fade)
        frame = get_frame(time_seconds)
        if frame.ndim == 2:
            return frame * alpha
        return (frame * alpha).astype(frame.dtype, copy=False)

    return clip.transform(transform_frame, apply_to=["mask"])


def _get_required_video_duration(audio_duration: float) -> float:
    """
    返回视频素材拼接的目标时长。

    使用场景：合成视频时需要素材时长覆盖旁白音频。只做到“刚好等于”
    音频时长时，FFmpeg 可能因为帧率舍入让最终视频略短，因此统一加一个
    轻量余量。函数独立出来，便于测试和后续按实际反馈调整余量大小。
    """
    return max(0.0, float(audio_duration) + _VIDEO_DURATION_SAFETY_MARGIN)


def is_material_resolution_acceptable(width: int, height: int) -> bool:
    """
    判断素材分辨率是否足够用于合成。

    标称最小值是 480x480，但允许比它低 `_MIN_DIMENSION_TOLERANCE` 个像素，
    以兼容编码器/消息应用向下取整导致的尺寸（例如 WhatsApp 的 478x850）。
    """
    min_dimension = _MIN_MATERIAL_DIMENSION - _MIN_DIMENSION_TOLERANCE
    return width >= min_dimension and height >= min_dimension


def _prioritize_unique_source_clips(
    subclipped_items: List[SubClippedVideoClip],
    concat_mode: VideoConcatMode,
    source_usage: dict[str, int] | None = None,
    source_groups: dict[str, str] | None = None,
) -> List[SubClippedVideoClip]:
    """
    优先让每个源素材只出现一次，降低成片里同一素材反复出现的概率。

    线上素材经常会遇到“一个长视频被切成多个短片段”的情况。旧逻辑在
    random 模式下直接打乱所有短片段，导致同一个源视频的多个切片可能
    分布在开头和中间，用户会感知为素材重复。本函数只调整片段顺序：
    先放每个源文件里最长的一个片段，剩余片段作为兜底；当素材总时长不足时，
    仍然允许后续片段补齐音频长度，避免破坏视频生成成功率。优先选择最长
    片段是为了避免随机选中视频尾部的零碎短片段，导致明明有足够素材却过早复用。
    """
    if not subclipped_items:
        return []

    concat_mode_value = getattr(concat_mode, "value", concat_mode)
    if concat_mode_value != VideoConcatMode.random.value:
        if source_usage is None:
            return subclipped_items
        if not source_groups:
            return sorted(
                subclipped_items,
                key=lambda item: source_usage.get(item.source_file_path, 0),
            )
        # Keep keyword rounds in order while rotating candidates within each keyword.
        groups = {}
        for item in subclipped_items:
            key = source_groups.get(item.source_file_path, item.source_file_path)
            groups.setdefault(key, []).append(item)
        for items in groups.values():
            items.sort(key=lambda item: source_usage.get(item.source_file_path, 0))
        return [
            item
            for row in itertools.zip_longest(*groups.values())
            for item in row
            if item is not None
        ]

    grouped_items: dict[str, list[SubClippedVideoClip]] = {}
    for item in subclipped_items:
        grouped_items.setdefault(item.source_file_path, []).append(item)

    primary_items = []
    overflow_items = []
    for items in grouped_items.values():
        primary_item = max(items, key=lambda item: item.duration)
        primary_items.append(primary_item)
        overflow_items.extend(item for item in items if item is not primary_item)

    random.shuffle(primary_items)
    random.shuffle(overflow_items)
    if source_usage is not None:
        # Stable sorting retains randomness among equally used sources.
        primary_items.sort(key=lambda item: source_usage.get(item.source_file_path, 0))
        overflow_items.sort(key=lambda item: source_usage.get(item.source_file_path, 0))
    logger.info(
        "prioritized unique video materials, "
        f"sources: {len(grouped_items)}, "
        f"primary clips: {len(primary_items)}, "
        f"fallback clips: {len(overflow_items)}"
    )
    return primary_items + overflow_items


def get_ffmpeg_binary():
    """
    兼容历史上直接从 video 服务读取 FFmpeg 路径的调用方。

    真正的解析逻辑已经抽到 `app.utils.utils.get_ffmpeg_binary()`，视频、语音
    和后续新增链路都应复用同一套优先级；这里保留薄包装，避免外部脚本或
    旧测试直接导入 `app.services.video.get_ffmpeg_binary` 时出现 AttributeError。
    """
    return utils.get_ffmpeg_binary()


def _get_configured_video_codec() -> str:
    """
    读取用户配置的视频编码器。

    该配置面向高级用户，用于尝试启用 NVENC/AMF/QSV/VideoToolbox 等硬件
    编码。这里刻意只允许固定白名单，避免开放任意 FFmpeg 参数后，用户填错
    参数导致输出格式不可控，甚至让生成任务在后续阶段才失败。
    """
    configured_codec = str(
        config.app.get("video_codec", _DEFAULT_VIDEO_CODEC) or _DEFAULT_VIDEO_CODEC
    ).strip()
    if configured_codec not in _SUPPORTED_VIDEO_CODECS:
        logger.warning(
            f"unsupported video codec configured: {configured_codec}, "
            f"fallback to {_DEFAULT_VIDEO_CODEC}"
        )
        return _DEFAULT_VIDEO_CODEC
    return configured_codec


@lru_cache(maxsize=16)
def _ffmpeg_encoder_exists(ffmpeg_binary: str, codec: str) -> bool:
    """
    检查当前 FFmpeg 是否声明支持指定编码器。

    这只能证明 FFmpeg 编译时包含该 encoder，不能证明当前机器硬件和驱动
    一定可用。因此实际编码失败时仍会再回退到 libx264。
    """
    try:
        result = subprocess.run(
            [ffmpeg_binary, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning(
            "failed to inspect ffmpeg encoders, "
            f"fallback to {_DEFAULT_VIDEO_CODEC}: {str(exc)}"
        )
        return False

    if result.returncode != 0:
        logger.warning(
            "failed to inspect ffmpeg encoders, "
            f"fallback to {_DEFAULT_VIDEO_CODEC}: {(result.stderr or result.stdout or '').strip()}"
        )
        return False
    return codec in result.stdout


def _get_effective_video_codec(preferred_codec: str | None = None) -> str:
    """
    返回本次实际使用的视频编码器。

    用户选择硬件编码器时，先做 FFmpeg encoder 列表检测；如果本进程里已经
    实际编码失败过，也直接回退，避免一个任务里每个片段都重复失败。
    """
    selected_codec = preferred_codec or _get_configured_video_codec()
    if selected_codec == _DEFAULT_VIDEO_CODEC:
        return _DEFAULT_VIDEO_CODEC

    if selected_codec in _runtime_disabled_video_codecs:
        logger.warning(
            f"video codec {selected_codec} was disabled after a runtime failure, "
            f"fallback to {_DEFAULT_VIDEO_CODEC}"
        )
        return _DEFAULT_VIDEO_CODEC

    ffmpeg_binary = utils.get_ffmpeg_binary()
    if not _ffmpeg_encoder_exists(ffmpeg_binary, selected_codec):
        logger.warning(
            f"ffmpeg encoder {selected_codec} is not available, "
            f"fallback to {_DEFAULT_VIDEO_CODEC}"
        )
        return _DEFAULT_VIDEO_CODEC

    return selected_codec


def _disable_runtime_video_codec(codec: str, reason: str):
    if codec == _DEFAULT_VIDEO_CODEC:
        return
    _runtime_disabled_video_codecs.add(codec)
    logger.warning(
        f"video codec {codec} failed, fallback to {_DEFAULT_VIDEO_CODEC}. "
        f"reason: {reason}"
    )


def _get_temp_audio_dir(output_dir: str) -> str:
    """
    Return the directory to use for MoviePy's temporary audio file.

    On Windows, Windows Defender can lock files written to the task output
    directory while scanning them, causing MoviePy to fail with a
    PermissionError (WinError 32) on the TEMP_MPY_wvf_snd temp file and
    leaving the final MP4 at 0 bytes.  Using the system temp directory
    sidesteps the scan without changing behaviour on other platforms.

    On Linux/macOS/Docker the output directory is returned unchanged so
    existing behaviour is preserved.
    """
    if sys.platform == "win32":
        return tempfile.gettempdir()
    return output_dir


def _case_card_clip(lines: list, video_size: tuple, duration: float):
    """案例标识卡（图纸§3.4）：右上角三行右对齐细字。

    规格：
    - 三行：项目名+面积 / 英文风格大写 / 中文风格名
    - 字体：无衬线 Light/Regular（细字）
    - 字高：2.2-2.5%（30px@1280）
    - 位置：右上，右边距4-5%，顶边距6-8%
    - 颜色：白色，无描边
    - 右对齐
    """
    from PIL import Image, ImageDraw, ImageFont
    from moviepy import ImageClip
    import numpy as np
    import os

    video_width, video_height = video_size
    if not lines:
        return None

    # 字体：细体
    font_path = os.path.join(utils.font_dir(), "SourceHanSansCN-Medium.otf")
    if not os.path.exists(font_path):
        font_path = os.path.join(utils.font_dir(), "SourceHanSansCN-Bold.otf")
    font_size = int(video_height * 0.023)  # 2.3%
    font = ImageFont.truetype(font_path, font_size)

    # 计算三行尺寸（右对齐）
    dummy = Image.new("RGBA", (10, 10))
    ddraw = ImageDraw.Draw(dummy)
    line_sizes = []
    max_w = 0
    for line in lines[:3]:
        bbox = ddraw.textbbox((0, 0), line, font=font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        line_sizes.append((w, h, bbox))
        max_w = max(max_w, w)
    line_gap = int(font_size * 0.6)  # 行距1.6
    total_h = sum(h for _, h, _ in line_sizes) + line_gap * (len(line_sizes) - 1)

    # 位置：右上
    right_margin = int(video_width * 0.045)  # 4.5%
    top_margin = int(video_height * 0.07)  # 7%
    img_w = max_w + 20
    img_h = total_h + 20
    img = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 右对齐绘制
    y = 10
    for i, line in enumerate(lines[:3]):
        w, h, bbox = line_sizes[i]
        x = img_w - 10 - w - bbox[0]  # 右对齐
        draw.text((x, y - bbox[1]), line, font=font, fill=(255, 255, 255, 255))
        y += h + line_gap

    clip = ImageClip(np.array(img), transparent=True).with_duration(duration)
    # 定位到右上角
    x_pos = video_width - right_margin - img_w
    y_pos = top_margin
    clip = clip.with_position((x_pos, y_pos))
    return clip


def _plain_title_overlay_clip(params, tpl, video_size: tuple, duration: float):
    """干净标题（无底板）：居中、相对字号、柔和阴影、可选微呼吸/淡入。

    规格来源（智能包装干净模板 / 参考片反推）：
    * 标题放画面上方区域，距顶 15-22%（模板 ``y_ratio`` 指定，默认 0.18）；
    * 白色加粗 + 黑色柔和外阴影（约 75% 黑），不加厚重粗描边；
    * 字号 = 正文字幕的 1.6 倍（``relative_size`` 相对画面短边）；
    * 动画只允许：轻微缓慢的呼吸缩放（幅度 ~1.2%）或入场淡入；
    * ``display_seconds`` > 0 时标题只在开头显示该时长（参考片：开头大标题
      挂 5 秒左右，之后交给底部字幕）。
    """
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    video_width, video_height = video_size
    short_side = min(video_size)
    lines = [
        str(item).strip()
        for item in (getattr(params, "title_lines", None) or [])
        if str(item).strip()
    ][:2]
    # 黄色双箭头前缀（参考片标志性元素）：▶▶ + 标题
    decorations = getattr(tpl, "decorations", ()) or ()
    if "yellow_arrow" in decorations and lines:
        lines[0] = "▶▶ " + lines[0]
    # 图纸§3.2：黄色双引号»（快进符），扁平黄#FFC53D
    if "yellow_dquote" in decorations and lines:
        lines[0] = "» " + lines[0]
    # 黄色闪电前缀：⚡ + 标题
    if "lightning" in decorations and lines:
        lines[0] = "⚡ " + lines[0]
    font_path = os.path.join(utils.font_dir(), tpl.font)
    if not os.path.exists(font_path):
        font_path = os.path.join(utils.font_dir(), "MicrosoftYaHeiBold.ttc")

    img = Image.new("RGBA", (video_width, video_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 标题水平定位比（0=居中，>0=左缘定位）：提前定义，宽度兜底要用
    x_ratio = float(getattr(tpl, "x_ratio", 0.0) or 0.0)

    if getattr(tpl, "relative_size", None) and tpl.relative_size > 0:
        # 相对字号：包装模板按「标题 = 正文 1.6 倍」这类比例直接给出。
        font_size = max(40, int(short_side * tpl.relative_size))
        # 2026-10-11：仿剪映按字数自动调整——字数越多字越小
        # 中文字符约等宽，按最长行字数估算，确保在安全区内
        if lines:
            max_chars = max(len(line) for line in lines)
            # 基准：6字时用模板字号，每多2字缩小10%
            if max_chars > 6:
                scale = 1.0 - (max_chars - 6) * 0.05  # 每多1字缩小5%
                scale = max(0.6, scale)  # 最小不小于60%
                font_size = int(font_size * scale)
        # 宽度兜底：标题单行超出画面时按最长行收缩——标题溢出比字号偏小严重得多。
        # 安全区：左右各留 5% 边距；左对齐时（x_ratio>0）右边界 = 100% - 5%
        if lines:
            probe = ImageFont.truetype(font_path, font_size)
            widest = max(
                draw.textbbox((0, 0), line, font=probe)[2] for line in lines
            )
            # 计算可用宽度：居中时 90%（左右各5%）；左对齐时从 x_left 到右5%
            if x_ratio > 0:
                x_left_px = int(video_width * x_ratio)
                max_text_width = int(video_width * 0.95) - x_left_px
            else:
                max_text_width = int(video_width * 0.90)
            max_text_width = max(max_text_width, int(video_width * 0.5))  # 保底50%
            if widest > max_text_width:
                font_size = max(40, int(font_size * max_text_width / widest))
    else:
        # 兜底：与大字报同策略，按最长行自适应 80% 画面宽。
        probe = ImageFont.truetype(font_path, 100)
        widest = max(
            draw.textbbox((0, 0), line, font=probe)[2] for line in lines
        )
        font_size = max(
            48, min(int(100 * int(video_width * 0.80) / max(widest, 1)), 150)
        )
    font = ImageFont.truetype(font_path, font_size)

    y_ratio = float(getattr(tpl, "y_ratio", 0.0) or 0.0) or 0.18
    y = int(video_height * y_ratio)
    # 图纸§3.2：x_ratio>0时左缘定位（非居中），否则居中（x_ratio 已在上方定义）
    x_left = int(video_width * x_ratio) if x_ratio > 0 else None
    line_gap = int(font_size * 0.38)  # 行间距宽松，多行标题不挤在一起

    shadow_alpha = 191  # 黑色阴影 75%
    shadow_offset = max(3, int(font_size * 0.045))
    shadow_blur = max(4, int(font_size * 0.07))
    stroke_width = int(tpl.stroke_width * font_size / 60) or 0

    # 支持 8 位 hex（含 alpha），如 #FFFFFFCC = 白色 80% 不透明
    def _parse_color(hex_str, default_alpha=255):
        hex_str = hex_str.strip().lstrip("#")
        if len(hex_str) == 8:
            r = int(hex_str[0:2], 16)
            g = int(hex_str[2:4], 16)
            b = int(hex_str[4:6], 16)
            a = int(hex_str[6:8], 16)
            return (r, g, b, a)
        else:
            return tuple(int(hex_str[i : i + 2], 16) for i in (0, 2, 4)) + (default_alpha,)

    text_color = _parse_color(tpl.text_color, 255)
    stroke_color = (
        _parse_color(tpl.stroke_color, 255)
        if stroke_width > 0
        else None
    )

    bounds = [video_width, video_height, 0, 0]
    for line in lines:
        # 黄色双箭头双色渲染：两个实心黄三角（多边形）+ 白色文字。
        # 不用 ▶ 文本字形：抖音体等标题字体缺该字形会渲染为空。
        if line.startswith("▶▶ "):
            text_part = line[3:]
            text_bbox = draw.textbbox((0, 0), text_part, font=font)
            text_w = text_bbox[2] - text_bbox[0]
            text_h = text_bbox[3] - text_bbox[1]
            # 三角尺寸：高取字号 0.72，宽取字号 0.5
            tri_h = int(font_size * 0.72)
            tri_w = int(font_size * 0.50)
            tri_gap = int(font_size * 0.14)
            text_gap = int(font_size * 0.28)
            arrows_w = tri_w * 2 + tri_gap
            total_w = arrows_w + text_gap + text_w
            x_start = x_left if x_left is not None else int((video_width - total_w) / 2)
            # 与文字垂直居中对齐
            text_cy = y - text_bbox[1] + text_h / 2
            tri_top = int(text_cy - tri_h / 2)
            accent_color = _parse_color(getattr(tpl, "accent", "#FFD246"), 255)
            for k in range(2):
                x0 = x_start + k * (tri_w + tri_gap)
                draw.polygon(
                    [(x0, tri_top), (x0, tri_top + tri_h), (x0 + tri_w, tri_top + tri_h / 2)],
                    fill=accent_color,
                )
            tx = x_start + arrows_w + text_gap - text_bbox[0]
            ty = y - text_bbox[1]
            if stroke_width > 0:
                draw.text((tx, ty), text_part, font=font, fill=text_color,
                          stroke_width=stroke_width, stroke_fill=stroke_color)
            else:
                draw.text((tx, ty), text_part, font=font, fill=text_color)
            bounds[0] = min(bounds[0], x_start)
            bounds[2] = max(bounds[2], x_start + total_w)
            bounds[1] = min(bounds[1], min(tri_top, y))
            bounds[3] = max(bounds[3], y + text_h)
            y += text_h + line_gap
            continue

        # 图纸§3.2：黄色»双色渲染（»黄+文字白）。»用文本字形（字体一般都有）。
        if line.startswith("» "):
            # 图纸§3.2：黄色»双色渲染。不用»文本字形：抖音体缺该字形（bbox高为0）。
            # 改画两个黄色人字形（多边形 chevron）。
            text_part = line[2:]
            text_bbox = draw.textbbox((0, 0), text_part, font=font)
            text_w = text_bbox[2] - text_bbox[0]
            text_h = text_bbox[3] - text_bbox[1]
            # 人字形尺寸：高取字号 0.72，单个宽取字号 0.35，间距 0.12
            ch_h = int(font_size * 0.72)
            ch_w = int(font_size * 0.35)
            ch_gap = int(font_size * 0.12)
            text_gap = int(font_size * 0.30)  # 图纸：间距0.3em
            dquote_w = ch_w * 2 + ch_gap
            total_w = dquote_w + text_gap + text_w
            x_start = x_left if x_left is not None else int((video_width - total_w) / 2)
            accent_color = _parse_color(getattr(tpl, "accent", "#FFC53D"), 255)
            # 与文字垂直居中对齐
            text_cy = y - text_bbox[1] + text_h / 2
            ch_top = int(text_cy - ch_h / 2)
            lw = max(6, int(font_size * 0.10))  # 线宽
            for k in range(2):
                x0 = x_start + k * (ch_w + ch_gap)
                # 人字形 ">"：两条斜线
                draw.line([(x0, ch_top), (x0 + ch_w, ch_top + ch_h / 2)], fill=accent_color, width=lw)
                draw.line([(x0 + ch_w, ch_top + ch_h / 2), (x0, ch_top + ch_h)], fill=accent_color, width=lw)
            # 画白色文字
            tx = x_start + dquote_w + text_gap - text_bbox[0]
            ty = y - text_bbox[1]
            if stroke_width > 0:
                draw.text((tx, ty), text_part, font=font, fill=text_color,
                          stroke_width=stroke_width, stroke_fill=stroke_color)
            else:
                draw.text((tx, ty), text_part, font=font, fill=text_color)
            bounds[0] = min(bounds[0], x_start)
            bounds[2] = max(bounds[2], x_start + total_w)
            bounds[1] = min(bounds[1], min(ch_top, y))
            bounds[3] = max(bounds[3], y + text_h)
            y += text_h + line_gap
            continue

        # 黄色闪电双色渲染：实心黄闪电（多边形）+ 蓝色文字。
        # 不用 ⚡ 文本字形：抖音体等标题字体缺该字形会渲染为空。
        if line.startswith("⚡ "):
            text_part = line[2:]
            text_bbox = draw.textbbox((0, 0), text_part, font=font)
            text_w = text_bbox[2] - text_bbox[0]
            text_h = text_bbox[3] - text_bbox[1]
            # 闪电尺寸：高取字号 0.85，宽取字号 0.48
            bolt_h = int(font_size * 0.85)
            bolt_w = int(font_size * 0.48)
            text_gap = int(font_size * 0.28)
            total_w = bolt_w + text_gap + text_w
            x_start = x_left if x_left is not None else int((video_width - total_w) / 2)
            # 与文字垂直居中对齐
            text_cy = y - text_bbox[1] + text_h / 2
            bolt_top = int(text_cy - bolt_h / 2)
            accent_color = _parse_color(getattr(tpl, "accent", "#FFD400"), 255)
            # 闪电折线多边形（上宽下尖的经典闪电形）
            bx, by, bw, bh = x_start, bolt_top, bolt_w, bolt_h
            draw.polygon(
                [
                    (bx + 0.58 * bw, by),
                    (bx + 0.12 * bw, by + 0.58 * bh),
                    (bx + 0.42 * bw, by + 0.58 * bh),
                    (bx + 0.30 * bw, by + bh),
                    (bx + 0.82 * bw, by + 0.40 * bh),
                    (bx + 0.52 * bw, by + 0.40 * bh),
                ],
                fill=accent_color,
            )
            tx = x_start + bolt_w + text_gap - text_bbox[0]
            ty = y - text_bbox[1]
            if stroke_width > 0:
                draw.text((tx, ty), text_part, font=font, fill=text_color,
                          stroke_width=stroke_width, stroke_fill=stroke_color)
            else:
                draw.text((tx, ty), text_part, font=font, fill=text_color)
            bounds[0] = min(bounds[0], x_start)
            bounds[2] = max(bounds[2], x_start + total_w)
            bounds[1] = min(bounds[1], min(bolt_top, y))
            bounds[3] = max(bounds[3], y + text_h)
            y += text_h + line_gap
            continue

        # 蓝色箭头夹心双色渲染：》蓝箭头 + 白字 + 《蓝箭头（物流行业2第二行）
        if line.startswith("》") and line.endswith("《"):
            left_chev = "》"
            right_chev = "《"
            text_part = line[1:-1]
            left_bbox = draw.textbbox((0, 0), left_chev, font=font)
            text_bbox = draw.textbbox((0, 0), text_part, font=font)
            right_bbox = draw.textbbox((0, 0), right_chev, font=font)
            left_w = left_bbox[2] - left_bbox[0]
            text_w = text_bbox[2] - text_bbox[0]
            right_w = right_bbox[2] - right_bbox[0]
            gap = int(font_size * 0.15)
            total_w = left_w + gap + text_w + gap + right_w
            x_start = x_left if x_left is not None else int((video_width - total_w) / 2)
            # 箭头用 accent 蓝色，文字用白色
            accent_color = _parse_color(getattr(tpl, "accent", "#42A5F5"), 255)
            # 左箭头
            draw.text((x_start - left_bbox[0], y - left_bbox[1]), left_chev, font=font, fill=accent_color, stroke_width=stroke_width, stroke_fill=stroke_color)
            # 文字
            tx = x_start + left_w + gap
            draw.text((tx - text_bbox[0], y - text_bbox[1]), text_part, font=font, fill=text_color, stroke_width=stroke_width, stroke_fill=stroke_color)
            # 右箭头
            rx = tx + text_w + gap
            draw.text((rx - right_bbox[0], y - right_bbox[1]), right_chev, font=font, fill=accent_color, stroke_width=stroke_width, stroke_fill=stroke_color)
            bounds[0] = min(bounds[0], x_start)
            bounds[2] = max(bounds[2], x_start + total_w)
            bounds[1] = min(bounds[1], y)
            bounds[3] = max(bounds[3], y + max(left_bbox[3]-left_bbox[1], text_bbox[3]-text_bbox[1], right_bbox[3]-right_bbox[1]))
            y += max(left_bbox[3]-left_bbox[1], text_bbox[3]-text_bbox[1], right_bbox[3]-right_bbox[1]) + line_gap
            continue

        bbox = draw.textbbox((0, 0), line, font=font)
        text_w, text_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = int((video_width - text_w) / 2) - bbox[0]
        text_xy = (x, y - bbox[1])

        # 柔和外阴影：单独一层黑字高斯模糊后叠到主画布，任何背景下可读。
        shadow_layer = Image.new("RGBA", (video_width, video_height), (0, 0, 0, 0))
        ImageDraw.Draw(shadow_layer).text(
            (text_xy[0] + shadow_offset, text_xy[1] + shadow_offset),
            line,
            font=font,
            fill=(0, 0, 0, shadow_alpha),
        )
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(shadow_blur))
        img.alpha_composite(shadow_layer)

        draw.text(
            text_xy,
            line,
            font=font,
            fill=text_color,
            stroke_width=stroke_width,
            stroke_fill=stroke_color,
        )
        bounds[0] = min(bounds[0], x)
        bounds[1] = min(bounds[1], y)
        bounds[2] = max(bounds[2], x + text_w)
        bounds[3] = max(bounds[3], y + text_h)
        y += text_h + line_gap

    # 显示时长：参数显式指定优先，其次模板（开头大标题 ~5s），否则全片。
    display_seconds = getattr(params, "title_display_seconds", None)
    if not display_seconds:
        display_seconds = getattr(tpl, "display_seconds", None)
    if display_seconds and float(display_seconds) > 0:
        duration = min(float(duration), float(display_seconds))
    elif display_seconds is None:
        # 2026-10-11：display_seconds=None 表示跟文案走，按视频时长15%动态（2~5秒）
        auto_dur = float(duration) * 0.15
        auto_dur = max(2.0, min(5.0, auto_dur))
        duration = min(float(duration), auto_dur)

    clip = ImageClip(np.array(img), transparent=True).with_duration(duration)

    anim = tpl.animation
    if anim == "breathe":
        center = ((bounds[0] + bounds[2]) // 2, (bounds[1] + bounds[3]) // 2)
        clip = _apply_title_breathing(clip, center)
    elif anim == "fade_in":
        clip = _apply_title_fade_in(clip, duration)
    return clip


def _apply_title_window(params, clip, video_duration: float):
    """标题窗口（P2）：title_start_sec 起显，长度受剩余片长夹取。

    方案说"标题 0~3s 出现"就真在 0~3s；起始晚于片尾或窗口超长都不让
    标题把成片拖长（Composite 的时长取最长层）。
    """
    start_sec = float(getattr(params, "title_start_sec", 0) or 0)
    if start_sec <= 0:
        return clip
    start_sec = min(start_sec, max(0.0, float(video_duration) - 0.5))
    window = max(0.5, min(float(clip.duration), float(video_duration) - start_sec))
    return clip.with_start(start_sec).with_duration(window)


def _sticker_overlay_clip(params: VideoParams, video_size: tuple, duration: float):
    """中央装饰贴纸：faint 装饰文字（如 WELCOME TO MY HOME）。

    规格（逆向 训练视频模板/装修行业.mp4）：
    * 位置：画面中央
    * 透明度：0.25 左右，若隐若现
    * 字体：英文用无衬线，中文用书法体
    * 全程显示（B-roll 时更明显）
    """
    from app.services import sticker_templates

    sticker_id = str(getattr(params, "sticker_style", "") or "").strip()
    if not sticker_id:
        return None
    tpl = sticker_templates.get_sticker_template(sticker_id)
    if tpl is None:
        return None

    from moviepy import TextClip

    video_width, video_height = video_size
    font_path = os.path.join(utils.font_dir(), tpl.font)
    if not os.path.exists(font_path):
        font_path = os.path.join(utils.font_dir(), "SourceHanSansCN-Medium.otf")

    # 位置映射
    if tpl.position == "top":
        pos = ("center", int(video_height * 0.15))
    elif tpl.position == "bottom":
        pos = ("center", int(video_height * 0.80))
    else:  # center
        pos = "center"

    clip = TextClip(
        text=tpl.text,
        font=font_path,
        font_size=tpl.font_size,
        color=tpl.text_color,
        stroke_color=tpl.stroke_color,
        stroke_width=tpl.stroke_width,
        method="label",
        duration=duration,
    )
    # 透明度
    if tpl.opacity < 1.0:
        clip = clip.with_opacity(tpl.opacity)
    clip = clip.with_position(pos)
    return clip


def _effect_subtitle_clip(text: str, style_id: str, video_size: tuple, duration: float):
    """关键词特效字幕：大号装饰文字（如"相辅相成"黄色大字+白色拐角）。

    2026-10-11：用户要求每个模板都要有，归类到字幕模板。
    当字幕中出现关键词时，在屏幕中央显示大号装饰性文字特效。
    白色拐角用PIL线条绘制（对照原片），不用字形避免截断。
    """
    from app.services import output_templates
    from moviepy import ImageClip
    from PIL import Image, ImageDraw, ImageFont
    import os
    import numpy as np

    tpl = output_templates.EFFECT_SUBTITLE_TEMPLATES.get(style_id)
    if tpl is None:
        return None

    params = tpl.params
    video_width, video_height = video_size

    font_path = os.path.join(utils.font_dir(), params.get("font_name", "DouyinSansBold.otf"))
    if not os.path.exists(font_path):
        font_path = os.path.join(utils.font_dir(), "SourceHanSansCN-Bold.otf")

    font_size = params.get("font_size", 120)
    text_color = params.get("text_fore_color", "#FFD400")
    stroke_color = params.get("stroke_color", "#000000")
    stroke_width = params.get("stroke_width", 1.5)

    # 用PIL直接渲染文字（避免TextClip的字形问题）
    font = ImageFont.truetype(font_path, font_size)
    # 计算文字尺寸
    dummy = Image.new("RGBA", (10, 10))
    ddraw = ImageDraw.Draw(dummy)
    bbox = ddraw.textbbox((0, 0), text, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    # 留边距给拐角装饰
    pad = 40
    img_w = text_w + pad * 2
    img_h = text_h + pad * 2
    img = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # 任务书§2.1：半透明浅色衬底（圆角胶囊）
    if params.get("bg_enabled"):
        bg_opacity = params.get("bg_opacity", 0.25)
        bg_radius = params.get("bg_radius", 20)
        bg_pad_x = params.get("bg_pad_x", 25)
        bg_pad_y = params.get("bg_pad_y", 15)
        # 衬底区域：文字外扩内边距
        bx0 = pad - bg_pad_x
        by0 = pad - bg_pad_y
        bx1 = pad + text_w + bg_pad_x
        by1 = pad + text_h + bg_pad_y
        bg_alpha = int(255 * bg_opacity)
        draw.rounded_rectangle([bx0, by0, bx1, by1], radius=bg_radius,
                               fill=(255, 255, 255, bg_alpha))
    # 画文字（居中）
    tx = pad - bbox[0]
    ty = pad - bbox[1]
    # 解析颜色
    def _parse(c):
        c = c.lstrip("#")
        if len(c) == 6:
            return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), 255)
        return (255, 255, 255, 255)
    tc = _parse(text_color)
    sc = _parse(stroke_color)
    draw.text((tx, ty), text, font=font, fill=tc, stroke_width=int(stroke_width), stroke_fill=sc)

    # 画白色拐角装饰（对照原片：左上、右上、右下拐角）
    decoration = params.get("decoration", "")
    if decoration == "white_brackets":
        bw = 6  # 线宽
        cl = 35  # 拐角长度
        wc = (255, 255, 255, 255)  # 白色
        # 左上拐角
        draw.line([(10, 10+cl), (10, 10), (10+cl, 10)], fill=wc, width=bw)
        # 右上拐角
        draw.line([(img_w-10-cl, 10), (img_w-10, 10), (img_w-10, 10+cl)], fill=wc, width=bw)
        # 右下拐角（原片右下有个小逗号装饰，画短横）
        draw.line([(img_w-10-cl, img_h-10), (img_w-10, img_h-10)], fill=wc, width=bw)

    # 转为MoviePy clip
    clip = ImageClip(np.array(img), transparent=True).with_duration(duration)
    y_ratio = params.get("y_ratio", 0.32)
    y_center = int(video_height * y_ratio)
    y_top = max(0, y_center - img_h // 2)
    # 图纸§3.3：支持左下角定位（x_ratio>0时左缘定位）
    x_ratio = params.get("x_ratio", 0)
    if x_ratio and x_ratio > 0:
        x_pos = int(video_width * x_ratio)
    else:
        x_pos = "center"
    clip = clip.with_position((x_pos, y_top))

    # 入场动画：淡入
    try:
        from moviepy.video.fx import FadeIn
        clip = clip.with_effects([FadeIn(0.3)])
    except Exception:
        pass
    return clip


def _title_overlay_clip(params: VideoParams, video_size: tuple, duration: float):
    """艺术大字报（文字模板引擎）：背景形状 + 渐变配色 + 描边字效 + 入场特效。

    模板定义见 app/services/text_templates.py（对标剪映文字模板）。
    """
    from app.services.text_templates import get_text_template

    lines = [
        str(item).strip()
        for item in (getattr(params, "title_lines", None) or [])
        if str(item).strip()
    ]
    style = str(getattr(params, "title_style", "") or "").strip()
    if not lines or not style:
        return None

    if style == "logistics_red_blue":
        from app.services import logistics_template

        return logistics_template.title_clip(lines[:2], video_size, duration)
    if style == "logistics_yellow_blue":
        from app.services import logistics_template

        return logistics_template.yellow_blue_title_clip(lines[:2], video_size, duration)

    tpl = get_text_template(style)
    from PIL import Image, ImageDraw, ImageFont

    # 蓝色箭头夹心：第二行加 》...《（物流行业2参考片样式）
    decorations = getattr(tpl, "decorations", ()) or ()
    if "chevron_sides" in decorations and len(lines) > 1:
        lines[1] = "》" + lines[1] + "《"

    # plain：无底板的干净标题（居中、相对字号、柔和阴影、微呼吸/淡入）。
    # 智能包装「干净大方 / 快剪同款」模板走这条独立渲染路径，不复用下方
    # 大字报的斜条/胶囊底板布局。
    if tpl.banner == "plain":
        return _plain_title_overlay_clip(params, tpl, video_size, duration)

    video_width, video_height = video_size
    img = Image.new("RGBA", (video_width, video_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font_path = os.path.join(utils.font_dir(), tpl.font)
    if not os.path.exists(font_path):
        font_path = os.path.join(utils.font_dir(), "MicrosoftYaHeiBold.ttc")

    def _gradient(size_hw, start_hex, end_hex):
        h, w = size_hw
        grad = Image.new("RGBA", (w, h))
        s = tuple(int(start_hex[i : i + 2], 16) for i in (1, 3, 5)) + (255,)
        e = tuple(int(end_hex[i : i + 2], 16) for i in (1, 3, 5)) + (255,)
        for row in range(h):
            t = row / max(h - 1, 1)
            color = tuple(int(s[i] + (e[i] - s[i]) * t) for i in range(4))
            grad.paste(color, (0, row, w, row + 1))
        return grad

    target_width = int(video_width * 0.80)
    y = int(video_height * 0.10)
    import math as _math

    for index, line in enumerate(lines[:2]):
        probe = ImageFont.truetype(font_path, 100)
        bbox = draw.textbbox((0, 0), line, font=probe)
        text_w_at_100 = max(bbox[2] - bbox[0], 1)
        font_size = max(48, min(int(100 * target_width / text_w_at_100), 150))
        font = ImageFont.truetype(font_path, font_size)
        bbox = draw.textbbox((0, 0), line, font=font)
        text_w, text_h = bbox[2] - bbox[0], bbox[3] - bbox[1]

        pad_x, pad_y = int(font_size * 0.22), int(font_size * 0.16)
        x = int(video_width * 0.06) + index * int(video_width * 0.08)
        bar_w = text_w + pad_x * 2
        bar_h = text_h + pad_y * 2

        # 整条投影（立体感）：先落一层偏移暗影
        if tpl.banner in ("slant_bar", "capsule", "glow_box"):
            shadow_mask = Image.new("L", (bar_w + 40, bar_h + 40), 0)
            sdraw = ImageDraw.Draw(shadow_mask)
            if tpl.banner == "slant_bar":
                sdraw.polygon(
                    [(20, 20), (bar_w + 20, 20), (bar_w + 20 - int(font_size * 0.42), bar_h + 20),
                     (20 - int(font_size * 0.42), bar_h + 20)],
                    fill=120,
                )
            else:
                sdraw.rounded_rectangle(
                    [20, 20, bar_w + 20, bar_h + 20],
                    radius=bar_h // 2 if tpl.banner == "capsule" else int(font_size * 0.18),
                    fill=120,
                )
            shadow_img = Image.new("RGBA", (bar_w + 40, bar_h + 40), (30, 6, 4, 255))
            img.paste(shadow_img, (x + 6 - 20, y + 12 - 20), shadow_mask)

        if tpl.banner == "slant_bar":
            slant = int(font_size * 0.42)
            grad = _gradient((bar_h, bar_w), tpl.bg_start, tpl.bg_end)
            mask = Image.new("L", (bar_w, bar_h), 0)
            mdraw = ImageDraw.Draw(mask)
            mdraw.polygon(
                [(0, 0), (bar_w, 0), (bar_w - slant, bar_h), (-slant, bar_h)], fill=255
            )
            img.paste(grad, (x, y), mask)
            hl = tuple(int(tpl.accent[i : i + 2], 16) for i in (1, 3, 5)) + (200,)
            draw.line([(x + 6, y + 3), (x + bar_w - 4, y + 3)], fill=hl, width=max(2, font_size // 36))
        elif tpl.banner == "capsule":
            grad = _gradient((bar_h, bar_w), tpl.bg_start, tpl.bg_end)
            mask = Image.new("L", (bar_w, bar_h), 0)
            ImageDraw.Draw(mask).rounded_rectangle(
                [0, 0, bar_w, bar_h], radius=bar_h // 2, fill=255
            )
            img.paste(grad, (x, y), mask)
        elif tpl.banner == "glow_box":
            grad = _gradient((bar_h, bar_w), tpl.bg_start, tpl.bg_end)
            mask = Image.new("L", (bar_w, bar_h), 0)
            ImageDraw.Draw(mask).rounded_rectangle(
                [0, 0, bar_w, bar_h], radius=int(font_size * 0.18), fill=255
            )
            img.paste(grad, (x, y), mask)
            draw.rectangle(
                [x, y, x + bar_w, y + bar_h],
                outline=tuple(int(tpl.accent[i : i + 2], 16) for i in (1, 3, 5)) + (255,),
                width=max(3, font_size // 22),
            )
        elif tpl.banner == "outline":
            draw.rectangle(
                [x - 10, y - 10, x + bar_w + 10, y + bar_h + 10],
                outline=tuple(int(tpl.accent[i : i + 2], 16) for i in (1, 3, 5)) + (120,),
                width=max(2, font_size // 30),
            )
        elif tpl.banner == "blue_bar":
            # 物流蓝白：蓝底白字 + 红色下划线（参考 物流行业2.mp4）
            grad = _gradient((bar_h, bar_w), tpl.bg_start, tpl.bg_end)
            mask = Image.new("L", (bar_w, bar_h), 0)
            ImageDraw.Draw(mask).rectangle([0, 0, bar_w, bar_h], fill=255)
            img.paste(grad, (x, y), mask)
            # 红色下划线
            red = (220, 30, 30, 255)
            draw.line(
                [(x, y + bar_h + 4), (x + bar_w, y + bar_h + 4)],
                fill=red,
                width=max(3, font_size // 25),
            )
        # ink：无背景

        # 装饰：星星 / 蓝边
        if "star" in tpl.decorations:
            for s_index, s_color in enumerate((tpl.accent, tpl.accent)):
                s_cx = min(
                    x + bar_w + int(font_size * 0.10) - s_index * int(bar_w * 0.55),
                    video_width - int(font_size * 0.20),
                )
                s_cy = y - int(font_size * (0.08 + 0.10 * s_index))
                s_r = int(font_size * (0.11 + 0.03 * s_index))
                pts = []
                for k in range(8):
                    radius = s_r if k % 2 == 0 else s_r * 0.38
                    angle = -_math.pi / 2 + k * _math.pi / 4
                    pts.append(
                        (s_cx + radius * _math.cos(angle), s_cy + radius * _math.sin(angle))
                    )
                draw.polygon(pts, fill=tuple(int(s_color[i : i + 2], 16) for i in (1, 3, 5)) + (255,))
        if "blue_edge" in tpl.decorations:
            draw.polygon(
                [
                    (x - 14, y + bar_h + 8),
                    (x + int(bar_w * 0.30), y + bar_h + 8),
                    (x - 14 - int(font_size * 0.42), y + bar_h + 8 + int(font_size * 0.26)),
                ],
                fill=(63, 169, 245, 255),
            )

        # 文字（描边字效 + 投影）
        text_xy = (x + pad_x - bbox[1] // 2, y + pad_y - bbox[1])
        shadow = tuple(int(tpl.stroke_color[i : i + 2], 16) for i in (1, 3, 5)) + (200,)
        text_fill = tuple(int(tpl.text_color[i : i + 2], 16) for i in (1, 3, 5)) + (255,)
        stroke_fill = tuple(int(tpl.stroke_color[i : i + 2], 16) for i in (1, 3, 5)) + (255,)
        sw = int(tpl.stroke_width * font_size / 60) or 1
        # 蓝色箭头夹心双色渲染：》蓝 + 白字 + 《蓝
        if line.startswith("》") and line.endswith("《") and len(line) > 2:
            left_chev, text_part, right_chev = "》", line[1:-1], "《"
            accent_fill = tuple(int(tpl.accent[i : i + 2], 16) for i in (1, 3, 5)) + (255,)
            lb = draw.textbbox((0, 0), left_chev, font=font)
            tb = draw.textbbox((0, 0), text_part, font=font)
            rb = draw.textbbox((0, 0), right_chev, font=font)
            lw, tw, rw = lb[2]-lb[0], tb[2]-tb[0], rb[2]-rb[0]
            gap = int(font_size * 0.12)
            total_w = lw + gap + tw + gap + rw
            cx0 = text_xy[0] + (text_w - total_w) // 2
            # 阴影
            draw.text((cx0 + 4, text_xy[1] + 5), left_chev, font=font, fill=shadow)
            draw.text((cx0 + lw + gap + 4, text_xy[1] + 5), text_part, font=font, fill=shadow)
            draw.text((cx0 + lw + gap + tw + gap + 4, text_xy[1] + 5), right_chev, font=font, fill=shadow)
            # 本体
            draw.text((cx0 - lb[0], text_xy[1]), left_chev, font=font, fill=accent_fill, stroke_width=sw, stroke_fill=stroke_fill)
            draw.text((cx0 + lw + gap - tb[0], text_xy[1]), text_part, font=font, fill=text_fill, stroke_width=sw, stroke_fill=stroke_fill)
            draw.text((cx0 + lw + gap + tw + gap - rb[0], text_xy[1]), right_chev, font=font, fill=accent_fill, stroke_width=sw, stroke_fill=stroke_fill)
        else:
            draw.text((text_xy[0] + 4, text_xy[1] + 5), line, font=font, fill=shadow)
            draw.text(
                text_xy,
                line,
                font=font,
                fill=text_fill,
                stroke_width=sw,
                stroke_fill=stroke_fill,
            )
        y += bar_h + int(font_size * 0.22)

    if tpl.banner == "slant_bar":
        img = img.rotate(1.5, resample=Image.BICUBIC, center=(video_width * 0.3, video_height * 0.18))

    import numpy as np

    frame = np.array(img)
    clip = ImageClip(frame, transparent=True).with_duration(duration)

    # 入场特效（模板驱动）
    anim = tpl.animation

    def _slide(t):
        progress = min(max(float(t) / 0.5, 0.0), 1.0)
        ease = 1 - (1 - progress) ** 3
        return (int(-140 * (1 - ease)), 0)

    if anim == "slide_in":
        return clip.with_position(_slide)
    if anim in ("pop_in", "bounce_in"):
        overshoot = 1.14 if anim == "bounce_in" else 1.0

        def _scale(t):
            progress = min(max(float(t) / 0.45, 0.0), 1.0)
            if progress >= 1.0:
                return 1.0
            base = 1 - (1 - progress) ** 3
            return 0.72 + (overshoot - 0.72) * base

        return clip.resized(lambda t: _scale(t))
    if anim == "wipe_in":
        return clip.with_position(_slide).resized(
            lambda t: 0.92 + 0.08 * min(max(float(t) / 0.5, 0.0), 1.0)
        )
    return clip.with_position(_slide)


def _fallback_write_videofile(clip, output_file: str, failed_codec: str, reason: str, **kwargs):
    """
    硬件编码失败后用 libx264 重试，只有重试成功才禁用该硬件编码器。

    Windows 上 FFmpeg 失败原因比较复杂：可能是显卡/驱动不支持，也可能是输出
    文件被占用、目录权限、杀软拦截等通用 IO 问题。只有 libx264 能成功写出时，
    才能判断原始失败大概率来自硬件编码器本身，避免误伤后续任务。
    """
    clip.write_videofile(output_file, codec=_DEFAULT_VIDEO_CODEC, **kwargs)
    _disable_runtime_video_codec(failed_codec, reason)
    return _DEFAULT_VIDEO_CODEC


def _write_videofile_with_codec_fallback(clip, output_file: str, codec: str, **kwargs):
    """
    使用指定编码器写出视频，失败时自动用 libx264 重试一次。

    硬件编码器是否可用不仅取决于 FFmpeg，还取决于显卡、驱动和当前运行环境。
    生成任务不能因为高级编码器不可用而整体失败，所以这里把回退集中处理。
    """
    effective_codec = _get_effective_video_codec(codec)
    try:
        clip.write_videofile(output_file, codec=effective_codec, **kwargs)
        return effective_codec
    except Exception as exc:
        if effective_codec == _DEFAULT_VIDEO_CODEC:
            raise
        return _fallback_write_videofile(
            clip,
            output_file,
            failed_codec=effective_codec,
            reason=str(exc),
            **kwargs,
        )


def _escape_ffmpeg_concat_path(file_path: str) -> str:
    # concat demuxer 使用单引号包裹路径，路径中的单引号需要先转义。
    return file_path.replace("'", "'\\''")


def _format_ffmpeg_concat_path(file_path: str) -> str:
    """
    生成 concat demuxer 文件列表中的路径。

    FFmpeg 官方文档要求 concat list 中的特殊字符和空格需要转义；Windows
    绝对路径里的反斜杠也容易被解析成转义字符。这里统一转成正斜杠形式，
    让 `C:\\Users\\...` 变成 `C:/Users/...`，再处理单引号，兼容 macOS/Linux。
    """
    absolute_path = os.path.abspath(file_path)
    return _escape_ffmpeg_concat_path(absolute_path.replace("\\", "/"))


def _describe_concat_output_progress(output_file: str) -> str:
    """返回输出文件当前大小的可读描述，用于拼接心跳日志。"""
    try:
        size = os.path.getsize(output_file)
    except OSError:
        # 输出文件尚未创建时同样要安全降级，不能影响拼接本身。
        return "output size not available"
    return f"output size: {size / (1024 * 1024):.2f} MB"


def _run_concat_with_heartbeat(command: list[str], output_file: str):
    """
    阻塞等待 ffmpeg 完成，期间按间隔记录存活日志。

    ffmpeg 串联片段时没有阶段日志，`subprocess.run` 又把输出缓冲到进程退出，耗时拼接
    在日志上表现为“无输出”。记录已等待时长与输出文件大小，便于区分仍在编码与已经卡死。
    """
    started_at = time.monotonic()
    stop_event = threading.Event()

    def log_heartbeat() -> None:
        while not stop_event.wait(_FFMPEG_CONCAT_HEARTBEAT_SECONDS):
            logger.info(
                "ffmpeg concat still running: "
                f"elapsed={time.monotonic() - started_at:.0f}s, "
                f"{_describe_concat_output_progress(output_file)}"
            )

    reporter = threading.Thread(target=log_heartbeat, daemon=True)
    reporter.start()
    try:
        return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    finally:
        stop_event.set()


def concat_video_clips_with_ffmpeg(
    clip_files: List[str],
    output_file: str,
    threads: int,
    output_dir: str,
    max_duration: float | None = None,
):
    concat_list_file = os.path.join(output_dir, "ffmpeg-concat-list.txt")
    with open(concat_list_file, "w", encoding="utf-8") as fp:
        for clip_file in clip_files:
            fp.write(f"file '{_format_ffmpeg_concat_path(clip_file)}'\n")

    def build_command(codec: str) -> list[str]:
        command = [
            utils.get_ffmpeg_binary(),
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            concat_list_file,
            "-c:v",
            codec,
            "-threads",
            str(threads or 2),
            "-pix_fmt",
            "yuv420p",
        ]
        if max_duration is not None and max_duration > 0:
            command.extend(["-t", f"{max_duration:.3f}"])
        command.append(output_file)
        return command

    def run_concat(codec: str):
        command = build_command(codec)
        # 使用 ffmpeg 只做一次串联与编码，避免 MoviePy 逐段合并时反复重编码，
        # 从而降低画质劣化与颜色偏移风险。阻塞等待期间由心跳日志体现任务仍在运行。
        result = _run_concat_with_heartbeat(command, output_file)
        if result.returncode != 0:
            error_message = (result.stderr or result.stdout or "").strip()
            raise RuntimeError(error_message or "ffmpeg concat failed")
        return codec

    try:
        effective_codec = _get_effective_video_codec()
        try:
            return run_concat(effective_codec)
        except Exception as exc:
            if effective_codec == _DEFAULT_VIDEO_CODEC:
                raise
            result_codec = run_concat(_DEFAULT_VIDEO_CODEC)
            _disable_runtime_video_codec(effective_codec, str(exc))
            return result_codec
    finally:
        delete_files(concat_list_file)


def _sanitize_image_file(image_path: str) -> str:
    # 某些本地图片虽然能被 Pillow 打开，但会因为损坏的 EXIF/eXIf 元数据导致
    # ImageClip 在解析阶段直接抛异常。这里重新导出一份“干净图片”，把坏元数据剥离掉。
    image_root, _ = os.path.splitext(image_path)
    sanitized_path = f"{image_root}.sanitized.png"

    with Image.open(image_path) as image:
        image.load()
        # 统一导出为 PNG，避免 JPEG/PNG 不同元数据路径继续把坏块带过去。
        cleaned_image = Image.new(image.mode, image.size)
        cleaned_image.putdata(list(image.getdata()))
        cleaned_image.save(sanitized_path)

    return sanitized_path


def _open_image_clip_with_fallback(image_path: str):
    # 优先直接打开原始图片；如果因为损坏元数据失败，再尝试生成无元数据副本。
    try:
        return ImageClip(image_path), image_path
    except Exception as exc:
        logger.warning(
            f"failed to open image directly, trying sanitized copy: {image_path}, error: {str(exc)}"
        )
        sanitized_path = _sanitize_image_file(image_path)
        return ImageClip(sanitized_path), sanitized_path


def _open_video_clip_quietly(video_path: str, audio: bool = False) -> VideoFileClip:
    """
    安静地打开视频文件，避免 MoviePy 2.1.x 把 ffmpeg 探测信息直接打印到 stdout。

    背景：
    当前依赖版本的 `FFMPEG_VideoReader` 内部存在 `print(self.infos)` 和
    `print(ffmpeg command)`，读取无音轨的中间视频时会输出
    `audio_found: False`。这只是输入素材 metadata，不代表最终成片没有音频，
    但会误导 WebUI/终端用户以为生成失败。

    实现：
    1. 只在打开 VideoFileClip 的短窗口内重定向 stdout；
    2. 默认 `audio=False`，因为项目视频素材阶段不需要保留素材原声，
       最终音频会在 `generate_video()` 阶段统一挂载；
    3. 如果依赖库确实输出了内容，降级为 debug 日志，便于必要时排查。
    """
    captured_stdout = io.StringIO()
    with redirect_stdout(captured_stdout):
        clip = VideoFileClip(video_path, audio=audio)

    moviepy_stdout = captured_stdout.getvalue().strip()
    if moviepy_stdout:
        logger.debug(
            "suppressed MoviePy video reader stdout for "
            f"{video_path}, chars: {len(moviepy_stdout)}"
        )

    return clip


def close_clip(clip):
    if clip is None:
        return
        
    try:
        # close main resources
        if hasattr(clip, 'reader') and clip.reader is not None:
            clip.reader.close()
            
        # close audio resources
        if hasattr(clip, 'audio') and clip.audio is not None:
            if hasattr(clip.audio, 'reader') and clip.audio.reader is not None:
                clip.audio.reader.close()
            del clip.audio
            
        # close mask resources
        if hasattr(clip, 'mask') and clip.mask is not None:
            if hasattr(clip.mask, 'reader') and clip.mask.reader is not None:
                clip.mask.reader.close()
            del clip.mask
            
        # handle child clips in composite clips
        if hasattr(clip, 'clips') and clip.clips:
            for child_clip in clip.clips:
                if child_clip is not clip:  # avoid possible circular references
                    close_clip(child_clip)
            
        # clear clip list
        if hasattr(clip, 'clips'):
            clip.clips = []
            
    except Exception as e:
        logger.error(f"failed to close clip: {str(e)}")
    
    del clip
    gc.collect()

def delete_files(files: List[str] | str):
    if isinstance(files, str):
        files = [files]

    # 循环补足视频时，同一个临时片段路径会在 FFmpeg 拼接列表中出现多次。
    # 拼接必须保留重复项，但清理只能删除一次；这里按原顺序统一去重，让所有
    # 调用方都获得幂等行为，也避免首次删除成功后连续输出 FileNotFoundError。
    unique_files = dict.fromkeys(file for file in files if file)
    for file in unique_files:
        try:
            os.remove(file)
        except FileNotFoundError:
            # 清理动作允许文件已经不存在，例如 FFmpeg 失败路径或并发清理已经
            # 回收文件；这不是需要用户处理的问题，不应污染生成日志。
            continue
        except OSError as e:
            # 权限、只读文件系统或磁盘异常会留下真实临时文件，保留 warning
            # 便于根据具体路径和系统错误定位环境问题。
            logger.warning(f"failed to delete temporary file {file}: {str(e)}")


def get_bgm_file(bgm_type: str = "random", bgm_file: str = ""):
    if not bgm_type:
        return ""

    if bgm_file:
        try:
            resolved_bgm_file = bgm_service.resolve_bgm_file(bgm_file)
        except ValueError as exc:
            # API 请求里的 bgm_file 来自用户输入，只允许解析到用户 BGM 或内置
            # 歌曲目录，阻止 MoviePy 读取配置、密钥等任意服务器文件。
            logger.warning(
                f"reject unsafe bgm file: {bgm_file}, error: {str(exc)}"
            )
            return ""
        return resolved_bgm_file

    if bgm_type == "random":
        files = bgm_service.list_bgm_files()
        # 当背景音乐目录为空时，直接回退为“不使用 BGM”，避免 random.choice([]) 抛异常。
        if not files:
            logger.warning("no background music files found")
            return ""
        return random.choice(files)

    return ""


def _fit_clip_to_canvas(
    clip,
    *,
    target_width: int,
    target_height: int,
    fit_mode: VideoFitMode | str = VideoFitMode.cover,
):
    """Resize a clip to an exact canvas using cover/crop or contain/letterbox."""
    source_width, source_height = (int(value) for value in clip.size)
    target_width = int(target_width)
    target_height = int(target_height)
    if min(source_width, source_height, target_width, target_height) <= 0:
        raise ValueError(
            "video dimensions must be positive: "
            f"source={source_width}x{source_height}, "
            f"target={target_width}x{target_height}"
        )

    mode = VideoFitMode(fit_mode)
    if (source_width, source_height) == (target_width, target_height):
        return clip

    # Exact aspect-ratio matches do not need either a crop or a background.
    if source_width * target_height == source_height * target_width:
        return clip.resized(new_size=(target_width, target_height))

    width_scale = target_width / source_width
    height_scale = target_height / source_height

    if mode == VideoFitMode.cover:
        # ceil guarantees the resized clip covers the complete canvas despite
        # floating-point rounding. Any excess is removed symmetrically.
        scale_factor = max(width_scale, height_scale)
        resized_width = max(target_width, math.ceil(source_width * scale_factor))
        resized_height = max(target_height, math.ceil(source_height * scale_factor))
        resized_clip = clip.resized(new_size=(resized_width, resized_height))
        crop_x = max(0, (resized_width - target_width) // 2)
        crop_y = max(0, (resized_height - target_height) // 2)
        return resized_clip.cropped(
            x1=crop_x,
            y1=crop_y,
            width=target_width,
            height=target_height,
        )

    # contain preserves the legacy behavior: show the complete source frame,
    # centered over a black canvas when the aspect ratios differ.
    scale_factor = min(width_scale, height_scale)
    resized_width = max(1, min(target_width, int(source_width * scale_factor)))
    resized_height = max(1, min(target_height, int(source_height * scale_factor)))
    background = ColorClip(
        size=(target_width, target_height), color=(0, 0, 0)
    ).with_duration(clip.duration)
    resized_clip = clip.resized(
        new_size=(resized_width, resized_height)
    ).with_position("center")
    return CompositeVideoClip(
        [background, resized_clip], size=(target_width, target_height)
    ).with_duration(clip.duration)


def _footage_is_static(clip) -> bool:
    """低分辨率采样判断空镜是否基本静止，避免给已有运动的实拍叠假运镜。"""
    duration = float(getattr(clip, "duration", 0) or 0)
    if duration < 0.8:
        return False
    try:
        samples = []
        for at in (0.0, min(duration / 2, 1.0), duration - .05):
            frame = Image.fromarray(np.asarray(clip.get_frame(at))).convert("L")
            samples.append(np.asarray(frame.resize((48, 27)), dtype=np.float32))
        return all(
            float(np.abs(samples[index] - samples[0]).mean()) < 2.5
            for index in (1, 2)
        )
    except Exception as exc:  # noqa: BLE001 — 不能采样就保留原画面
        logger.debug(f"motion analysis skipped: {exc}")
        return False


def _apply_ken_burns(clip, camera: str = "", shot_index: int = 0):
    """只给稳定空镜加约 3% 的缓慢运镜；实拍运动与导演 static 意图原样保留。"""
    if camera == "static" or not _footage_is_static(clip):
        return clip
    try:
        w, h = clip.size
        duration = float(clip.duration or 0)
        if duration <= 0:
            return clip
        move = camera if camera in {"push_in", "pull_out", "pan"} else (
            "push_in" if shot_index % 2 == 0 else "pan"
        )

        def _progress(t):
            progress = min(max(float(t) / duration, 0.0), 1.0)
            return progress * progress * (3 - 2 * progress)

        def _zoom(t):
            ease = _progress(t)
            if move == "pull_out":
                return 1.035 - .03 * ease
            if move == "push_in":
                return 1.005 + .03 * ease
            return 1.025

        big = clip.resized(_zoom)

        def _pos(t):
            zoom = _zoom(t)
            dx, dy = w * (zoom - 1), h * (zoom - 1)
            if move == "pan":
                return (-dx * _progress(t), -dy / 2)
            return (-dx / 2, -dy / 2)

        positioned = big.with_position(_pos)
        return CompositeVideoClip([positioned], size=(w, h)).with_duration(duration)
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"ken burns skipped: {exc}")
        return clip


def phrase_durations_from_srt(srt_path: str) -> list[float]:
    """按真实配音时间归并字幕块，保留句间停顿并避免一字幕一切。"""
    if not srt_path or not os.path.exists(srt_path):
        return []
    intervals: list[tuple[float, float]] = []
    try:
        with open(srt_path, "r", encoding="utf-8") as f:
            content = f.read()
        import re as _re

        for match in _re.finditer(
            r"(\d{2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,.]\d{3})",
            content,
        ):
            def _sec(text):
                hh, mm, ss = text.replace(",", ".").split(":")
                return int(hh) * 3600 + int(mm) * 60 + float(ss)

            start, end = _sec(match.group(1)), _sec(match.group(2))
            if end > start:
                intervals.append((start, end))
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"phrase durations parse failed: {exc}")
    if not intervals:
        return []
    # 只在字幕边界切；最后不足 2 秒并入上一镜。按绝对时间计时，
    # 因此 TTS 句间的呼吸不会被遗漏，镜头总长也不会越剪越短。
    cuts = [0.0]
    for index, (_, end) in enumerate(intervals):
        span = end - cuts[-1]
        next_start = intervals[index + 1][0] if index + 1 < len(intervals) else end
        next_end = intervals[index + 1][1] if index + 1 < len(intervals) else end
        if span >= 3.2 and (
            next_start - end >= .3 or next_end - cuts[-1] > 6.5 or span >= 5.4
        ):
            cuts.append(end)
    final_end = intervals[-1][1]
    if final_end - cuts[-1] < 2.0 and len(cuts) > 1:
        cuts.pop()
    if final_end > cuts[-1]:
        cuts.append(final_end)
    durations: list[float] = []
    for index in range(len(cuts) - 1):
        span = cuts[index + 1] - cuts[index]
        pieces = max(1, math.ceil(span / 7.0))
        for piece in range(pieces):
            # 以累计边界取差，避免分片四舍五入导致音频尾巴被截掉。
            left = round(span * piece / pieces, 2)
            right = round(span * (piece + 1) / pieces, 2)
            durations.append(round(right - left, 2))
    return durations


def loudness_normalize_audio(audio_path: str, target_i: str = "-14") -> bool:
    """把配音压限拉响到广播响度（爆款片标准），解决“配音很普通/声音软”。"""
    try:
        ffmpeg = utils.get_ffmpeg_binary()
        tmp_path = f"{audio_path}.loud.mp3"
        import subprocess

        result = subprocess.run(
            [
                ffmpeg, "-y", "-i", audio_path,
                "-af", f"loudnorm=I={target_i}:TP=-1.5:LRA=11",
                "-ar", "44100", "-b:a", "192k", tmp_path,
            ],
            capture_output=True,
            timeout=120,
        )
        if result.returncode == 0 and os.path.exists(tmp_path):
            os.replace(tmp_path, audio_path)
            logger.info(f"voice loudness normalized to {target_i} LUFS")
            return True
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"loudness normalize skipped: {exc}")
    return False


def _report_combine_progress(on_progress, done: int, total: int) -> None:
    """合成阶段子进度回调；回调异常绝不能影响出片。"""
    if on_progress is None:
        return
    try:
        on_progress(done, total)
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"combine progress callback failed: {exc}")


def combine_videos(
    combined_video_path: str,
    video_paths: List[str],
    audio_file: str,
    video_aspect: VideoAspect = VideoAspect.portrait,
    video_concat_mode: VideoConcatMode = VideoConcatMode.random,
    video_transition_mode: VideoTransitionMode = None,
    max_clip_duration: int = 5,
    threads: int = 2,
    clip_speed: float = 1.0,
    video_fit_mode: VideoFitMode = VideoFitMode.cover,
    source_usage: dict[str, int] | None = None,
    source_groups: dict[str, str] | None = None,
    used_video_paths: List[str] | None = None,
    clip_durations: List[float] | None = None,
    camera_moves: List[str] | None = None,
    allow_long_clips: bool = False,
    on_progress=None,
) -> str:
    audio_clip = AudioFileClip(audio_file)
    try:
        # 这里只需要读取旁白音频时长来决定素材视频拼接长度；后续不会再使用
        # audio_clip。读取完成后立即关闭，避免早退或异常路径泄漏文件句柄。
        audio_duration = audio_clip.duration
    finally:
        close_clip(audio_clip)
    logger.info(f"audio duration: {audio_duration} seconds")
    logger.info(f"maximum clip duration: {max_clip_duration} seconds")
    required_video_duration = _get_required_video_duration(audio_duration)
    logger.info(
        f"required video duration: {required_video_duration:.2f} seconds "
        f"(audio duration + {_VIDEO_DURATION_SAFETY_MARGIN:.2f}s safety margin)"
    )

    # 兼容 API 直接调用时未传转场模式的情况，避免后续访问 .value 时崩溃。
    transition_value = getattr(video_transition_mode, "value", video_transition_mode)
    normalized_clip_speed = utils.normalize_clip_speed(clip_speed)
    if normalized_clip_speed != 1.0:
        # 只记录一次最终生效值，既方便定位 API 越界参数被归一化的问题，
        # 也避免在逐片段热路径中重复输出相同日志。
        logger.info(f"clip playback speed: {normalized_clip_speed:.2f}x")
    # max_clip_duration 约束的是成片里的最终播放时长，而不是源视频读取时长。
    # MoviePy 以 0.5 倍速播放 1.5 秒源画面会得到 3 秒片段，以 2 倍速播放
    # 6 秒源画面同样会得到 3 秒片段。因此切片前必须按速度反推源时长；如果
    # 仍固定读取 3 秒再慢放、裁剪，下一段却从源视频第 3 秒开始，会跳过中间
    # 1.5 秒画面。该计算同时保证不同速度下的源时间线连续且无重叠。
    source_clip_duration = max_clip_duration * normalized_clip_speed
    output_dir = os.path.dirname(combined_video_path)

    aspect = VideoAspect(video_aspect)
    fit_mode = VideoFitMode(video_fit_mode)
    video_width, video_height = aspect.to_resolution()

    processed_clips = []
    subclipped_items = []
    video_duration = 0
    camera_by_source = (
        dict(zip(video_paths, camera_moves))
        if camera_moves and len(camera_moves) == len(video_paths) else {}
    )
    for video_path in video_paths:
        clip = _open_video_clip_quietly(video_path)
        clip_duration = clip.duration
        clip_w, clip_h = clip.size
        close_clip(clip)
        
        start_time = 0

        while start_time < clip_duration:
            end_time = min(start_time + source_clip_duration, clip_duration)

            # 保留所有有效分段。
            # 这样既不会丢掉“整段视频本身就短于 max_clip_duration”的素材，
            # 也不会吞掉长视频最后剩下的一小段尾部内容。
            if end_time > start_time:
                subclipped_items.append(
                    SubClippedVideoClip(
                        file_path=video_path,
                        start_time=start_time,
                        end_time=end_time,
                        width=clip_w,
                        height=clip_h,
                        source_file_path=video_path,
                    )
                )

            start_time = end_time
            if video_concat_mode.value == VideoConcatMode.sequential.value:
                break

    subclipped_items = _prioritize_unique_source_clips(
        subclipped_items=subclipped_items,
        concat_mode=video_concat_mode,
        **({"source_usage": source_usage, "source_groups": source_groups}
           if source_usage is not None else {}),
    )
        
    logger.debug(f"total subclipped items: {len(subclipped_items)}")
    
    # Add downloaded clips over and over until the duration of the audio (max_duration) has been reached
    for i, subclipped_item in enumerate(subclipped_items):
        if video_duration >= required_video_duration:
            break
        
        logger.debug(
            f"processing clip {i+1}: {subclipped_item.width}x{subclipped_item.height}, "
            f"source: {os.path.basename(subclipped_item.source_file_path)}, "
            f"current duration: {video_duration:.2f}s, "
            f"remaining: {required_video_duration - video_duration:.2f}s"
        )
        
        try:
            clip = _open_video_clip_quietly(subclipped_item.file_path).subclipped(
                subclipped_item.start_time, subclipped_item.end_time
            )
            # 播放速度属于素材本身属性，应在转场前应用。这样 Fade/Slide 等一秒转场
            # 不会跟随素材速度变成 0.5 秒或 2 秒；后续最大时长裁剪继续作为
            # 浮点误差或异常素材时长的安全兜底，保证最终片段不突破配置上限。
            if normalized_clip_speed != 1.0:
                clip = clip.with_speed_scaled(normalized_clip_speed)
            # Normalize every source clip before transitions are applied. In cover mode
            # the clip fills the canvas and the excess edges are cropped; contain keeps
            # the complete source frame and uses black bars for the unused area.
            clip_w, clip_h = clip.size
            if clip_w != video_width or clip_h != video_height:
                clip_ratio = clip.w / clip.h
                video_ratio = video_width / video_height
                logger.debug(
                    "resizing clip, "
                    f"source: {clip_w}x{clip_h}, ratio: {clip_ratio:.2f}, "
                    f"target: {video_width}x{video_height}, ratio: {video_ratio:.2f}, "
                    f"fit_mode: {fit_mode.value}"
                )
                clip = _fit_clip_to_canvas(
                    clip,
                    target_width=video_width,
                    target_height=video_height,
                    fit_mode=fit_mode,
                )

            shuffle_side = random.choice(["left", "right", "top", "bottom"])
            if transition_value in (None, VideoTransitionMode.none.value):
                clip = clip
            elif transition_value == VideoTransitionMode.fade_in.value:
                clip = video_effects.fadein_transition(clip, 1)
            elif transition_value == VideoTransitionMode.fade_out.value:
                clip = video_effects.fadeout_transition(clip, 1)
            elif transition_value == VideoTransitionMode.slide_in.value:
                clip = video_effects.slidein_transition(clip, 1, shuffle_side)
            elif transition_value == VideoTransitionMode.slide_out.value:
                clip = video_effects.slideout_transition(clip, 1, shuffle_side)
            elif transition_value == VideoTransitionMode.zoom_in.value:
                clip = video_effects.zoomin_transition(clip, 1)
            elif transition_value == VideoTransitionMode.zoom_out.value:
                clip = video_effects.zoomout_transition(clip, 1)
            elif transition_value == VideoTransitionMode.flash_in.value:
                clip = video_effects.flashin_transition(clip, 0.6)
            elif transition_value == VideoTransitionMode.flash_out.value:
                clip = video_effects.flashout_transition(clip, 0.6)
            elif transition_value == VideoTransitionMode.blur_in.value:
                clip = video_effects.blurin_transition(clip, 1)
            elif transition_value == VideoTransitionMode.blur_out.value:
                clip = video_effects.blurout_transition(clip, 1)
            elif transition_value == VideoTransitionMode.shuffle.value:
                transition_funcs = [
                    lambda c: video_effects.fadein_transition(c, 1),
                    lambda c: video_effects.fadeout_transition(c, 1),
                    lambda c: video_effects.slidein_transition(c, 1, shuffle_side),
                    lambda c: video_effects.slideout_transition(c, 1, shuffle_side),
                    lambda c: video_effects.zoomin_transition(c, 1),
                    lambda c: video_effects.zoomout_transition(c, 1),
                    lambda c: video_effects.flashin_transition(c, 0.6),
                    lambda c: video_effects.flashout_transition(c, 0.6),
                    lambda c: video_effects.blurin_transition(c, 1),
                    lambda c: video_effects.blurout_transition(c, 1),
                ]
                shuffle_transition = random.choice(transition_funcs)
                clip = shuffle_transition(clip)

            # 每镜跟一句旁白（爆款片节奏 3-7 秒/镜），无字幕时退回统一时长
            target_duration = max_clip_duration
            if clip_durations:
                target_duration = max(
                    2.0,
                    min(
                        clip_durations[i % len(clip_durations)],
                        max_clip_duration if allow_long_clips else 9.0,
                    ),
                )
            if clip.duration > target_duration:
                clip = clip.subclipped(0, target_duration)
            clip = _apply_ken_burns(
                clip,
                camera=camera_by_source.get(subclipped_item.source_file_path, ""),
                shot_index=i,
            )
                
            # wirte clip to temp file
            clip_file = f"{output_dir}/temp-clip-{i+1}.mp4"
            _write_videofile_with_codec_fallback(
                clip,
                clip_file,
                codec=_get_configured_video_codec(),
                logger=None,
                fps=fps,
            )

            # Store clip duration before closing
            clip_duration_saved = clip.duration
            close_clip(clip)

            processed_clips.append(
                SubClippedVideoClip(
                    file_path=clip_file,
                    duration=clip_duration_saved,
                    width=clip_w,
                    height=clip_h,
                    source_file_path=subclipped_item.source_file_path,
                )
            )
            video_duration += clip_duration_saved
            _report_combine_progress(
                on_progress, i + 1, len(subclipped_items)
            )
            
        except Exception as e:
            logger.error(f"failed to process clip: {str(e)}")
    
    # loop processed clips until the video duration covers the audio duration and the small safety margin.
    if video_duration < required_video_duration:
        logger.warning(
            f"video duration ({video_duration:.2f}s) is shorter than required duration "
            f"({required_video_duration:.2f}s), looping clips to match audio length."
        )
        base_clips = processed_clips.copy()
        for clip in itertools.cycle(base_clips):
            if video_duration >= required_video_duration:
                break
            processed_clips.append(clip)
            video_duration += clip.duration
        logger.info(
            f"video duration: {video_duration:.2f}s, audio duration: {audio_duration:.2f}s, "
            f"required duration: {required_video_duration:.2f}s, "
            f"looped {len(processed_clips)-len(base_clips)} clips"
        )
     
    # merge video clips progressively, avoid loading all videos at once to avoid memory overflow
    logger.info("starting clip merging process")
    if not processed_clips:
        logger.warning("no clips available for merging")
        return combined_video_path
    
    clip_files = [clip.file_path for clip in processed_clips]
    logger.info(f"concatenating {len(clip_files)} clips with ffmpeg")
    concat_video_clips_with_ffmpeg(
        clip_files=clip_files,
        output_file=combined_video_path,
        threads=threads,
        output_dir=output_dir,
        max_duration=audio_duration,
    )
    if used_video_paths is not None:
        # Exclude safety-margin clips that FFmpeg trims entirely from the output.
        elapsed = 0.0
        for clip in processed_clips:
            if elapsed >= audio_duration:
                break
            used_video_paths.append(clip.source_file_path)
            elapsed += clip.duration
    
    # clean temp files
    delete_files(clip_files)
            
    logger.info("video combining completed")
    return combined_video_path


def wrap_text(text, max_width, font="Arial", fontsize=60):
    # 字幕换行必须在真正创建 TextClip 前完成，否则 MoviePy 只会按原始文本
    # 计算渲染区域。这里用 PIL 按当前字体和字号测量宽度，确保每一行都尽量
    # 控制在视频可用宽度内，避免大字号或中文长句直接溢出画面。
    font = ImageFont.truetype(font, fontsize)
    max_width = int(max_width)

    # getbbox() 返回的是“当前字形的可见墨迹高度”，并不是字体行高。例如只含
    # A、m、n 等无下伸部字符的英文会缺少 descent，多行时这个误差会逐行累积，
    # 最终让 TextClip 的最后一行被画布裁掉。ascent + descent 来自字体自身，
    # 不受具体语种和字符组合影响，也与 MoviePy 的 baseline 绘制模型一致。
    ascent, descent = font.getmetrics()
    line_height = int(ascent + descent)
    if line_height <= 0:
        # 正常 TrueType/OpenType 字体不会进入这里；保留可诊断日志和字号兜底，
        # 避免损坏或非常规字体返回异常 metrics 后生成零高度字幕。
        logger.warning(
            "invalid subtitle font metrics, fallback to font size: "
            f"ascent={ascent}, descent={descent}, fontsize={fontsize}"
        )
        line_height = max(1, int(fontsize))

    def get_text_size(inner_text):
        inner_text = inner_text.strip()
        if not inner_text:
            return 0, line_height
        left, top, right, bottom = font.getbbox(inner_text)
        # bbox 仍适合测量换行所需的实际宽度；高度必须始终使用稳定字体行高。
        return right - left, line_height

    width, height = get_text_size(text)
    if width <= max_width:
        # SRT 条目允许作者手工换行。即使整段文本在宽度上不需要再次折行，
        # 画布高度仍必须按现有行数计算，否则第二行及后续行会被裁掉。
        return text, (text.count("\n") + 1) * line_height

    def split_long_token(token):
        # 当一个 token 本身就超宽时（常见于中文无空格长句，或英文超长单词），
        # 退化为字符级拆分。关键点是：检测到 candidate 超宽时，先提交上一个
        # 仍然合法的 current，再把当前字符放入下一行，不能把超宽字符塞回上一行。
        lines = []
        current = ""
        for char in token:
            candidate = f"{current}{char}"
            candidate_width, _ = get_text_size(candidate)
            if candidate_width <= max_width or not current:
                current = candidate
                continue
            lines.append(current)
            current = char
        if current:
            lines.append(current)
        return lines

    lines = []
    current = ""
    words = text.split(" ")
    for word in words:
        candidate = f"{current} {word}".strip() if current else word
        candidate_width, _ = get_text_size(candidate)
        if candidate_width <= max_width:
            current = candidate
            continue

        if current:
            lines.append(current)

        word_width, _ = get_text_size(word)
        if word_width <= max_width:
            current = word
        else:
            lines.extend(split_long_token(word))
            current = ""

    if current:
        lines.append(current)

    line_start_punctuation = "，。！？；：、,.!?;:)]}）】》」』”’"
    for index in range(1, len(lines)):
        # 中文长句按字符拆分时，最后一个句号、逗号等闭合标点可能被单独
        # 放到下一行，导致字幕背景被异常撑高，视觉上像一个小点掉在正文
        # 下方。这里在不重新设计换行算法的前提下，把上一行最后一个字
        # 移到标点行前面，让标点跟随文字显示，兼容中英文常见闭合标点。
        if not lines[index] or lines[index][0] not in line_start_punctuation:
            continue
        if len(lines[index - 1]) <= 1:
            continue

        candidate = f"{lines[index - 1][-1]}{lines[index]}"
        candidate_width, _ = get_text_size(candidate)
        if candidate_width <= max_width:
            lines[index] = candidate
            lines[index - 1] = lines[index - 1][:-1]

    result = "\n".join(line.strip() for line in lines if line.strip()).strip()
    # 高度以最终结果为准。原文本中的显式换行可能保留在某个 token 内，
    # 此时临时 lines 列表的长度不等于 MoviePy 实际渲染的行数。
    height = (result.count("\n") + 1) * line_height
    return result, height


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    # 字幕背景色来自 API/WebUI 参数，可能为空或格式不规范。这里统一只接受
    # #RRGGBB 形式，非法值回退为黑色，避免 PIL 渲染阶段抛出异常中断任务。
    if isinstance(color, str) and color.startswith("#") and len(color) == 7:
        try:
            return (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))
        except ValueError:
            pass
    return (0, 0, 0)


def _rounded_subtitle_background_clip(
    width: int,
    height: int,
    color: str,
    alpha: int = 140,
    radius: int = 16,
) -> ImageClip:
    # 新字幕背景仅在用户显式开启时使用：通过 RGBA 图片绘制圆角半透明底板，
    # 再交给 MoviePy 作为透明 ImageClip 参与合成。这样默认路径完全不变，
    # 同时可以低成本试验更柔和的字幕视觉效果。
    rgb = _hex_to_rgb(color)
    safe_alpha = max(0, min(255, int(alpha)))
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [0, 0, max(0, width - 1), max(0, height - 1)],
        radius=max(0, int(radius)),
        fill=(rgb[0], rgb[1], rgb[2], safe_alpha),
    )
    return ImageClip(np.array(img), transparent=True)


def _get_visible_center_position(
    text_clip: TextClip,
    container_width: int,
    container_height: int,
) -> tuple[int, int]:
    """
    按文字真实可见像素把 TextClip 放到背景容器中心。

    MoviePy 的 TextClip 会按字体行高和 baseline 创建透明画布。很多字体的
    可见字形并不在这个画布的几何中心，直接 `with_position("center")`
    会把整块透明画布居中，导致字幕看起来偏上或偏下。这里读取 TextClip
    的透明 mask，只根据实际有像素的 bbox 计算偏移，让用户看到的文字
    在字幕背景里视觉居中。
    """
    x = int(round((container_width - text_clip.w) / 2))
    y = int(round((container_height - text_clip.h) / 2))

    try:
        if text_clip.mask is None:
            return x, y

        mask_frame = text_clip.mask.get_frame(0)
        ys, _ = np.where(mask_frame > 0.01)
        if len(ys) == 0:
            return x, y

        visible_top = int(ys.min())
        visible_bottom = int(ys.max())
        visible_height = visible_bottom - visible_top + 1
        y = int(round((container_height - visible_height) / 2 - visible_top))
    except Exception as exc:
        logger.debug(f"failed to center subtitle text by visible mask: {str(exc)}")

    return x, y


def _subtitle_extra_terms(params: VideoParams) -> list[str]:
    """把素材检索词归一化为列表，供花字引擎强调业务关键词。"""
    raw = getattr(params, "video_terms", None)
    if not raw:
        return []
    if isinstance(raw, str):
        return [part for part in re.split(r"[,，、;；\s]+", raw) if part]
    return [str(item).strip() for item in raw if str(item).strip()]


def _plan_sentence_guides(params) -> list[tuple[str, str, list[str]]]:
    """方案逐句（文本, 角色, 强调词）清单；无方案/解析失败返回空。"""
    plan_data = getattr(params, "director_plan", None) or {}
    if not plan_data:
        return []
    try:
        from app.services import director

        plan = director.DirectorPlan.from_dict(plan_data)
    except Exception as exc:  # noqa: BLE001 - 方案是增强信息，不挡渲染
        logger.debug(f"director plan guides unavailable: {exc}")
        return []
    return [
        (sentence.text, sentence.role, list(sentence.emphasis))
        for sentence in plan.sentences
        if sentence.text.strip()
    ]


def _match_plan_sentence(
    guides: list[tuple[str, str, list[str]]], phrase: str
) -> tuple[str, list[str]] | None:
    """字幕块 → 方案句子（块常是句的一段：双向包含 + 句首/块首互含）。"""
    if not guides:
        return None
    text = re.sub(r"[\s，。！？、；：,.!?;:]+", "", str(phrase or ""))
    if not text:
        return None
    for sentence, role, emphasis in guides:
        norm = re.sub(r"[\s，。！？、；：,.!?;:]+", "", sentence)
        if not norm:
            continue
        if text in norm or norm in text:
            return role, emphasis
        if len(text) >= 6 and text[:6] in norm:
            return role, emphasis
        if len(norm) >= 6 and norm[:6] in text:
            return role, emphasis
    return None


def _phrase_emphasis_terms(params, phrase: str) -> list[str]:
    """字幕块对应的方案强调词（花字引擎 extra_terms：词级高亮）。"""
    guide = _match_plan_sentence(_plan_sentence_guides(params), phrase)
    return list(guide[1]) if guide else []


def _fancy_subtitle_clip(
    phrase: str,
    params: VideoParams,
    font_path: str,
    video_width: int,
    bg_color: str | None,
    rounded_bg_enabled: bool,
    fancy_style: str,
):
    """花字字幕分支（高级模板 P1）：整句渲染为带关键词强调的位图再合成。

    圆角卡片（marker 风格的白底卡片）和矩形底色复用既有背景逻辑；
    色块花字（block）默认无背景，强调全部由花字位图自身完成。
    """
    style = fancy_text.FancyTextStyle(
        highlight_style=fancy_style,
        base_color=str(getattr(params, "text_fore_color", "#FFFFFF") or "#FFFFFF"),
        keyword_color=getattr(params, "subtitle_keyword_color", None) or None,
        highlight_color=getattr(params, "subtitle_highlight_color", None) or None,
        stroke_color=str(getattr(params, "stroke_color", "#000000") or "#000000"),
        stroke_width=float(getattr(params, "stroke_width", 0) or 0),
    )
    max_width = int(video_width * 0.9)
    image = fancy_text.render_fancy_line(
        phrase,
        font_path,
        int(params.font_size),
        style,
        max_width=max_width,
        # 词级强调 = 素材业务词 + 方案逐句强调词（导演点名的词才高亮）。
        extra_terms=_subtitle_extra_terms(params) + _phrase_emphasis_terms(params, phrase),
    )
    text_clip = ImageClip(np.array(image), transparent=True)
    if rounded_bg_enabled and bg_color:
        pad_x = int(params.font_size * 0.4)
        pad_y = int(params.font_size * 0.3)
        box_w = image.width + 2 * pad_x
        box_h = image.height + 2 * pad_y
        bg_clip = _rounded_subtitle_background_clip(
            width=box_w,
            height=box_h,
            color=bg_color,
            # 花字卡片比旧圆角底板更实一些，保证浅色卡片上的深色文字对比度。
            alpha=235,
            radius=max(8, int(params.font_size * 0.4)),
        )
        return CompositeVideoClip(
            [bg_clip, text_clip.with_position(("center", "center"))],
            size=(box_w, box_h),
        )
    if bg_color:
        width = max_width
        height = image.height + int(params.font_size * 0.35)
        bg_clip = _rounded_subtitle_background_clip(
            width=width, height=height, color=bg_color, alpha=255, radius=0
        )
        return CompositeVideoClip(
            [bg_clip, text_clip.with_position(("center", "center"))],
            size=(width, height),
        )
    return text_clip


def subtitle_colors_are_indistinguishable(params: VideoParams) -> bool:
    """判断字幕文字和背景是否同色，提醒用户可能无法看清字幕。"""
    if not params.subtitle_enabled or not params.text_background_color:
        return False

    def normalize_color(value):
        if isinstance(value, bool):
            return "#000000" if value else ""
        return str(value or "").strip().lower()

    text_color = normalize_color(params.text_fore_color)
    background_color = normalize_color(params.text_background_color)
    return bool(text_color and text_color == background_color)


@lru_cache(maxsize=64)
def _subtitle_font_supports_sample(font_path: str, sample: str) -> bool:
    """检查字体是否包含样本文字需要的字形，并缓存重复检查结果。"""
    try:
        font = ImageFont.truetype(font_path, 30)
        missing_mask = font.getmask("\U0010ffff")
        missing_signature = (
            missing_mask.size,
            missing_mask.getbbox(),
            bytes(missing_mask),
        )
        for char in sample:
            char_mask = font.getmask(char)
            char_signature = (
                char_mask.size,
                char_mask.getbbox(),
                bytes(char_mask),
            )
            if char_mask.getbbox() is None or char_signature == missing_signature:
                return False
        return True
    except Exception as e:
        # 字体探测失败不应阻止用户生成；保留日志供环境兼容问题排查。
        logger.warning(f"failed to inspect subtitle font glyphs: {font_path}, {e}")
        return True


def subtitle_font_supports_text(font_path: str, text: str) -> bool:
    """检查字体能否绘制文本中的字母和数字，忽略空白及标点符号。"""
    sample = "".join(
        dict.fromkeys(
            char
            for char in str(text or "")
            if unicodedata.category(char)[0] in {"L", "N"}
        )
    )[:64]
    if not sample:
        return True
    return _subtitle_font_supports_sample(font_path, sample)


def generate_video(
    video_path: str,
    audio_path: str,
    subtitle_path: str,
    output_file: str,
    params: VideoParams,
    bgm_file_override: str | None = None,
) -> bool:
    """
    合成最终视频，并返回本次背景音乐处理是否成功。

    返回值只描述 BGM 处理状态：没有请求 BGM 或成功混合时返回 True；请求了
    BGM 但加载、特效或混合失败时返回 False。即使 BGM 失败仍会继续输出只有
    旁白的视频，让任务编排层决定是否向用户展示降级警告。
    """
    logistics_route = (
        str(getattr(params, "packaging_template", "") or "").strip().lower()
        in ("logistics_route", "logistics_yellow_blue")
    )
    from app.services import logistics_template

    subtitle_choice = str(getattr(params, "subtitle_template", "") or "").strip().lower()
    if logistics_route and subtitle_choice in ("", "auto"):
        # 直调合成入口也应兑现模板字幕规格；显式选择其他样式时尊重用户选择。
        from app.services.output_templates import get_subtitle_template

        subtitle_id = (
            "logistics_yellow_caption"
            if str(getattr(params, "packaging_template", "") or "").strip().lower()
            == "logistics_yellow_blue" else "logistics_route_caption"
        )
        subtitle = get_subtitle_template(subtitle_id)
        for field_name, value in subtitle.params.items():
            setattr(params, field_name, value)
        params.subtitle_template = subtitle.id

    aspect = VideoAspect(params.video_aspect)
    video_width, video_height = aspect.to_resolution()

    logger.info(f"generating video: {video_width} x {video_height}")
    logger.info(f"  ① video: {video_path}")
    logger.info(f"  ② audio: {audio_path}")
    logger.info(f"  ③ subtitle: {subtitle_path}")
    logger.info(f"  ④ output: {output_file}")

    # https://github.com/harry0703/MoneyPrinterTurbo/issues/217
    # PermissionError: [WinError 32] The process cannot access the file because it is being used by another process: 'final-1.mp4.tempTEMP_MPY_wvf_snd.mp3'
    # write into the same directory as the output file
    output_dir = os.path.dirname(output_file)

    font_path = ""
    if params.subtitle_enabled:
        if not params.font_name:
            params.font_name = "STHeitiMedium.ttc"
        font_path = os.path.join(utils.font_dir(), params.font_name)
        if os.name == "nt":
            font_path = font_path.replace("\\", "/")

        logger.info(f"  ⑤ font: {font_path}")

    def resolve_subtitle_background_color():
        # 兼容历史参数：API 里 `text_background_color` 既可能是布尔值，
        # 也可能是实际颜色字符串。统一在这里归一化，避免把 True/False
        # 直接传给 TextClip 后出现不可预期的渲染结果。
        if isinstance(params.text_background_color, bool):
            return "#000000" if params.text_background_color else None
        return params.text_background_color

    def create_text_clip(subtitle_item):
        params.font_size = int(params.font_size)
        params.stroke_width = int(params.stroke_width)
        phrase = subtitle_item[1]
        # 字幕分级（对照参考片）：价格/问句=钩子级大字重描边，说明句=中小字。
        # 历史上全局生效（爆款报价风格）；干净/快剪类包装模板要求字号统一，
        # 通过 subtitle_emphasis_grading=False 显式关闭，其余场景保持旧行为。
        _grading_enabled = getattr(params, "subtitle_emphasis_grading", None)
        if _grading_enabled is not False:
            _plan_guide = _match_plan_sentence(_plan_sentence_guides(params), phrase)
            if _plan_guide is not None:
                # 方案（导演）说了算：钩子/证据/引导句大字重描边，说明句小字。
                _emphasis = _plan_guide[0] in ("hook", "proof", "cta")
            else:
                _emphasis = bool(
                    __import__("re").search(
                        r"\d{2,}|什么价|多少钱|报价|免费|限时", phrase
                    )
                ) or (
                    len(phrase) <= 8 and phrase.strip().endswith(("？", "?", "！", "!"))
                )
            _base_font, _base_stroke = params.font_size, params.stroke_width
            if not _emphasis:
                params.font_size = max(40, int(_base_font * 0.62))
                params.stroke_width = max(2, int(_base_stroke * 0.5))
            try:
                return _create_text_clip_impl(subtitle_item)
            finally:
                params.font_size, params.stroke_width = _base_font, _base_stroke
        return _create_text_clip_impl(subtitle_item)

    def _create_text_clip_impl(subtitle_item):
        phrase = subtitle_item[1]
        # 物流字幕横向各留 10% 安全边界。
        max_width = video_width * (0.8 if logistics_route else 0.9)
        bg_color = resolve_subtitle_background_color()
        rounded_bg_enabled = bool(
            getattr(params, "rounded_subtitle_background", False) and bg_color
        )
        has_subtitle_background = bool(bg_color)
        # 圆角背景按文字真实宽度生成，左右留白应更克制；旧矩形背景仍保留
        # 较大的安全边距，避免历史配置中的长字幕贴边或被裁切。
        padding_ratio = 0.4 if rounded_bg_enabled else 0.6
        pad_x = int(params.font_size * padding_ratio) if has_subtitle_background else 0
        # 字幕背景需要给文字左右留出明确内边距。先从可用宽度中扣除
        # padding 再换行，避免长英文或大字号刚好撑满 90% 视频宽度后，
        # 文字贴到背景框边缘，看起来像被裁切。普通矩形背景和圆角背景
        # 都走这条逻辑；无背景字幕则保持原有最大宽度。
        text_max_width = max(1, int(max_width) - 2 * pad_x)
        wrapped_txt, txt_height = wrap_text(
            phrase,
            max_width=text_max_width,
            font=font_path,
            fontsize=params.font_size,
        )
        interline = int(params.font_size * 0.25)
        line_count = wrapped_txt.count("\n") + 1
        vertical_padding = int(params.font_size * 0.35)
        # Pillow/MoviePy 会把描边向字形上下两侧扩张，并把这部分计入每一行
        # 的行进高度。若只在整个字幕块外增加一次描边留白，粗描边多行文本
        # 仍会逐行累积误差。这里按实际行数计入双侧描边空间，默认细描边只
        # 增加少量高度，而“小字号 + 粗描边 + 多行”也能完整显示。
        stroke_padding = int(params.stroke_width * 2 * line_count)
        text_clip_margin_y = max(
            int(params.font_size * 0.3), int(params.stroke_width * 2)
        )
        # MoviePy 在 `method=label` 下会自动收缩文本框高度，遇到多行字幕、
        # 描边或背景色时，容易把最后一行的下半部分裁掉。这里显式传入
        # 一个更保守的高度，把行间距和额外上下留白一并算进去，保证字幕
        # 背景框与文字本身都能完整渲染出来。
        clip_h = int(
            txt_height
            + vertical_padding
            + (interline * line_count)
            + stroke_padding
        )

        fancy_style = (
            str(getattr(params, "subtitle_highlight_style", "") or "").strip().lower()
        )
        if fancy_style in ("block", "marker", "color") and phrase.strip():
            # 花字字幕（高级模板 P1）：整句走位图渲染，后面的常规 TextClip
            # 分支仅在未启用花字时使用；字幕时长/动画/位置沿用共享尾部逻辑。
            _clip = _fancy_subtitle_clip(
                phrase=phrase,
                params=params,
                font_path=font_path,
                video_width=video_width,
                bg_color=bg_color,
                rounded_bg_enabled=rounded_bg_enabled,
                fancy_style=fancy_style,
            )
        elif rounded_bg_enabled:
            # 圆角背景需要贴合文字宽度，而不是沿用 90% 视频宽度。这里先用
            # PIL 测量最长一行文字，再加水平内边距，避免短字幕出现过宽底板。
            try:
                font = ImageFont.truetype(font_path, params.font_size)
                text_w = max(
                    int(font.getbbox(line)[2] - font.getbbox(line)[0])
                    for line in wrapped_txt.split("\n")
                )
            except Exception as exc:
                logger.warning(
                    f"failed to measure subtitle text width, fallback to max width: {str(exc)}"
                )
                text_w = int(max_width)

            box_w = max(1, min(int(max_width), text_w + 2 * pad_x))
            radius = max(8, int(params.font_size * 0.4))
            text_clip = TextClip(
                text=wrapped_txt,
                font=font_path,
                font_size=params.font_size,
                color=params.text_fore_color,
                bg_color=None,
                stroke_color=params.stroke_color,
                stroke_width=params.stroke_width,
                interline=interline,
                size=(box_w, None),
                text_align="center",
                margin=(0, text_clip_margin_y),
            )
            clip_h = max(clip_h, text_clip.h)
            bg_clip = _rounded_subtitle_background_clip(
                width=box_w,
                height=clip_h,
                color=bg_color,
                alpha=140,
                radius=radius,
            )
            text_position = _get_visible_center_position(text_clip, box_w, clip_h)
            _clip = CompositeVideoClip(
                [bg_clip, text_clip.with_position(text_position)],
                size=(box_w, clip_h),
            )
        elif bg_color:
            size = (
                int(max_width),
                clip_h,
            )
            text_clip = TextClip(
                text=wrapped_txt,
                font=font_path,
                font_size=params.font_size,
                color=params.text_fore_color,
                bg_color=None,
                stroke_color=params.stroke_color,
                stroke_width=params.stroke_width,
                interline=interline,
                size=(int(max_width), None),
                text_align="center",
                margin=(0, text_clip_margin_y),
            )
            size = (size[0], max(size[1], text_clip.h))
            bg_clip = _rounded_subtitle_background_clip(
                width=size[0],
                height=size[1],
                color=bg_color,
                alpha=255,
                radius=0,
            )
            text_position = _get_visible_center_position(text_clip, size[0], size[1])
            _clip = CompositeVideoClip(
                [bg_clip, text_clip.with_position(text_position)],
                size=size,
            )
        else:
            size = (
                int(max_width),
                clip_h,
            )
            _clip = TextClip(
                text=wrapped_txt,
                font=font_path,
                font_size=params.font_size,
                color=params.text_fore_color,
                bg_color=None,
                stroke_color=params.stroke_color,
                stroke_width=params.stroke_width,
                interline=interline,
                size=size,
                text_align="center",
            )
        if logistics_route and _clip.h > video_height * 0.34:
            # 长句也只能占中下部的安全高度，避免字幕压住顶部标题。
            _clip = _clip.resized(video_height * 0.34 / _clip.h)
        # 2026-10-11：应用字幕延迟微调，确保与音频对应
        delay = float(getattr(params, "subtitle_delay_sec", 0.0) or 0.0)
        start_sec = subtitle_item[0][0] + delay
        end_sec = subtitle_item[0][1] + delay
        duration = end_sec - start_sec
        _clip = _clip.with_start(max(0, start_sec))
        _clip = _clip.with_end(max(0, end_sec))
        _clip = _clip.with_duration(max(0.1, duration))

        # 弹跳动画只在用户显式选择时启用；默认 none 完全沿用原字幕渲染路径。
        anim_type = getattr(params, "subtitle_animation", "none")
        if anim_type in ("pop_spring", "spring", "pop"):
            _clip = _apply_subtitle_spring_animation(_clip, duration)
        elif anim_type in ("fade", "fade_in_out", "soft_fade"):
            # 缓入缓出：干净风格包装模板（白字细边、安全区字幕）专用。
            _clip = _apply_subtitle_fade_animation(_clip, duration)

        if params.subtitle_position == "bottom":
            bottom_fraction = 0.84 if logistics_route else 0.95
            _clip = _clip.with_position(("center", video_height * bottom_fraction - _clip.h))
        elif params.subtitle_position in (
            "safe_bottom",
            "safe-area-bottom",
            "safe_area_bottom",
        ):
            # 底部安全区：字幕底边距画面底边 10%（规格 8-12% 的中值），
            # 不贴底边，也给平台 UI / 进度条留空间。
            bottom_fraction = 0.84 if logistics_route else 0.90
            _clip = _clip.with_position(("center", video_height * bottom_fraction - _clip.h))
        elif params.subtitle_position == "top":
            _clip = _clip.with_position(("center", video_height * 0.05))
        elif params.subtitle_position in ("two_thirds_bottom", "two_thirds", "2/3_bottom"):
            # 2/3 from the bottom = 1/3 from the top: y = (video_height - _clip.h) * (1/3)
            y_two_thirds = (video_height - _clip.h) / 3.0
            _clip = _clip.with_position(("center", y_two_thirds))
        elif params.subtitle_position == "custom":
            # Ensure the subtitle is fully within the screen bounds
            margin = 10  # Additional margin, in pixels
            max_y = video_height - _clip.h - margin
            min_y = margin
            if logistics_route:
                # 比前版略低，但底边仍不超过 86%，避开平台操作区。
                max_y = min(max_y, video_height * 0.86 - _clip.h)
            custom_y = (video_height - _clip.h) * (params.custom_position / 100)
            custom_y = max(
                min_y, min(custom_y, max_y)
            )  # Constrain the y value within the valid range
            _clip = _clip.with_position(("center", custom_y))
        else:  # center
            _clip = _clip.with_position(("center", "center"))
        return _clip

    # MoviePy 的 CompositeAudioClip.close() 不会关闭子 AudioFileClip。这里用
    # ExitStack 显式持有所有原始文件 reader，确保成功、字幕异常、混音失败和
    # 视频写入失败等路径都能释放 FFmpeg 子进程，尤其避免 Windows 文件被占用。
    with ExitStack() as clip_stack:
        source_video_clip = clip_stack.enter_context(
            _open_video_clip_quietly(video_path)
        )
        # 对齐：背景视频缩放到目标分辨率，否则覆盖层（按 aspect 分辨率渲染）
        # 与背景尺寸不一致会导致 mask 合成时 numpy 广播报错。
        if (int(source_video_clip.w), int(source_video_clip.h)) != (
            video_width,
            video_height,
        ):
            logger.info(
                f"  resize background {int(source_video_clip.w)}x{int(source_video_clip.h)}"
                f" -> {video_width}x{video_height}"
            )
            source_video_clip = source_video_clip.resized(
                new_size=(video_width, video_height)
            )
        voice_source_clip = clip_stack.enter_context(AudioFileClip(audio_path))
        video_clip = source_video_clip
        audio_clip = voice_source_clip.with_effects(
            [afx.MultiplyVolume(params.voice_volume)]
        )

        def make_textclip(text):
            return TextClip(
                text=text,
                font=font_path,
                font_size=params.font_size,
            )

        if subtitle_path and os.path.exists(subtitle_path):
            sub = clip_stack.enter_context(
                SubtitlesClip(
                    subtitles=subtitle_path,
                    encoding="utf-8",
                    make_textclip=make_textclip,
                )
            )
            text_clips = []
            subtitle_items = (
                logistics_template.split_caption_cues(sub.subtitles)
                if logistics_route else sub.subtitles
            )
            for item in subtitle_items:
                clip = create_text_clip(subtitle_item=item)
                text_clips.append(clip)
            video_clip = CompositeVideoClip([video_clip, *text_clips])
            clip_stack.callback(video_clip.close)

        title_overlay = _title_overlay_clip(
            params, (video_width, video_height), video_clip.duration
        )
        if title_overlay is not None:
            title_overlay = _apply_title_window(
                params, title_overlay, video_clip.duration
            )
            video_clip = CompositeVideoClip([video_clip, title_overlay])
            clip_stack.callback(video_clip.close)
            logger.info(
                f"title overlay applied (style={params.title_style}, "
                f"size={video_width}x{video_height})"
            )

        # 关键词特效字幕：当字幕中出现关键词时，显示大号装饰文字
        # 2026-10-11：用户要求每个模板都要有，归类到字幕模板
        try:
            from app.services import packaging_templates as _pkg_tpl
            pkg = _pkg_tpl.PACKAGING_TEMPLATES.get(str(getattr(params, "packaging_template", "") or "").strip().lower())
            keyword_effects = []
            if pkg and getattr(pkg, "keyword_effects", None):
                keyword_effects = pkg.keyword_effects
            # 也支持 params 直接传入（导演方案可覆盖）
            if getattr(params, "keyword_effects", None):
                keyword_effects = params.keyword_effects
            if keyword_effects and subtitle_path and os.path.exists(subtitle_path):
                # 解析字幕，查找关键词
                import re
                with open(subtitle_path, 'r', encoding='utf-8') as f:
                    srt_content = f.read()
                # 简单解析 SRT：时间 --> 时间 + 文本
                pattern = r'(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\s*\n(.*?)(?=\n\n|\Z)'
                matches = re.findall(pattern, srt_content, re.DOTALL)
                effect_clips = []
                for start_str, end_str, text in matches:
                    text = text.strip().replace('\n', ' ')
                    for ke in keyword_effects:
                        kw = ke.get("keyword", "")
                        style = ke.get("style", "effect_yellow_quote")
                        if kw and kw in text:
                            # 解析时间
                            def _parse_time(t):
                                h, m, s_ms = t.split(':')
                                s, ms = s_ms.split(',')
                                return int(h)*3600 + int(m)*60 + int(s) + int(ms)/1000
                            # 2026-10-11：应用字幕延迟，确保特效与音频对应
                            delay = float(getattr(params, "subtitle_delay_sec", 0.0) or 0.0)
                            start_sec = _parse_time(start_str) + delay
                            end_sec = _parse_time(end_str) + delay
                            dur = min(2.5, end_sec - start_sec)  # 特效最多显示2.5秒
                            eff_clip = _effect_subtitle_clip(kw, style, (video_width, video_height), dur)
                            if eff_clip:
                                eff_clip = eff_clip.with_start(max(0, start_sec))
                                effect_clips.append(eff_clip)
                                logger.info(f"keyword effect applied: '{kw}' at {start_sec:.1f}s (style={style})")
                            break  # 每个字幕只触发一个特效
                if effect_clips:
                    video_clip = CompositeVideoClip([video_clip, *effect_clips])
                    clip_stack.callback(video_clip.close)
        except Exception as e:
            logger.warning(f"keyword effect subtitle failed: {e}")

        # 分段标题卡：title_segments = [{"start_sec": 12, "lines": [...], "duration": 3}]
        # 参考片式：每个案例段开头显示不同标题
        # 图纸§3.4：furniture_talk 用案例标识卡样式（右上三行右对齐细字）
        title_segments = getattr(params, "title_segments", None) or []
        if title_segments and params.title_style:
            from app.services import text_templates
            tpl = text_templates.get_text_template(params.title_style)
            if tpl:
                use_case_card = str(getattr(params, "packaging_template", "") or "").strip().lower() == "furniture_talk"
                for seg in title_segments:
                    seg_start = float(seg.get("start_sec", 0))
                    seg_lines = seg.get("lines", [])
                    seg_duration = float(seg.get("duration", 0) or 0)
                    if not seg_lines or seg_start >= video_clip.duration:
                        continue
                    if use_case_card:
                        # 图纸§3.4：案例标识卡专用渲染
                        seg_clip = _case_card_clip(
                            seg_lines, (video_width, video_height), video_clip.duration
                        )
                    else:
                        # 临时替换 title_lines 渲染该段
                        orig_lines = params.title_lines
                        params.title_lines = seg_lines
                        seg_clip = _plain_title_overlay_clip(
                            params, tpl, (video_width, video_height), video_clip.duration
                        )
                        params.title_lines = orig_lines
                    if seg_clip is not None:
                        # 设置开始时间和时长
                        max_dur = video_clip.duration - seg_start
                        dur = min(seg_duration or 3.0, max_dur)
                        seg_clip = seg_clip.with_start(seg_start).with_duration(dur)
                        video_clip = CompositeVideoClip([video_clip, seg_clip])
                        clip_stack.callback(seg_clip.close)
                logger.info(f"title segments applied: {len(title_segments)} segments")

        # 贴纸：中央装饰（如 WELCOME TO MY HOME）
        # 支持分段时间：sticker_segments=[{"start_sec":12,"end_sec":35}]
        sticker_segments = getattr(params, "sticker_segments", None) or []
        if sticker_segments and params.sticker_style:
            for seg in sticker_segments:
                seg_start = float(seg.get("start_sec", 0))
                seg_end = float(seg.get("end_sec", video_clip.duration))
                if seg_start >= video_clip.duration:
                    continue
                seg_dur = min(seg_end - seg_start, video_clip.duration - seg_start)
                if seg_dur <= 0:
                    continue
                seg_clip = _sticker_overlay_clip(
                    params, (video_width, video_height), seg_dur
                )
                if seg_clip is not None:
                    seg_clip = seg_clip.with_start(seg_start).with_duration(seg_dur)
                    video_clip = CompositeVideoClip([video_clip, seg_clip])
                    clip_stack.callback(seg_clip.close)
            logger.info(f"sticker segments applied: {len(sticker_segments)} segments")
        else:
            sticker_overlay = _sticker_overlay_clip(
                params, (video_width, video_height), video_clip.duration
            )
            if sticker_overlay is not None:
                video_clip = CompositeVideoClip([video_clip, sticker_overlay])
                clip_stack.callback(video_clip.close)
                logger.info(
                    f"sticker overlay applied (style={params.sticker_style}, "
                    f"size={video_width}x{video_height})"
                )

        ai_generated = logistics_template.uses_ai_footage(params)
        if ai_generated:
            badge = logistics_template.ai_badge_clip(
                (video_width, video_height), video_clip.duration
            )
            video_clip = CompositeVideoClip([video_clip, badge])
            clip_stack.callback(video_clip.close)

        bgm_enabled = bgm_service.should_use_bgm(
            params.bgm_type, params.bgm_volume
        )
        if not bgm_enabled and params.bgm_type:
            # 所有 BGM 来源共用这一条短路规则。音量不大于 0 时不能解析随机或
            # 自定义文件，也不能加载提供商返回的文件，避免无意义的 IO 和混音。
            logger.info(
                f"skipping background music because volume is not positive: "
                f"type={params.bgm_type}, volume={params.bgm_volume}"
            )

        # 提供商配乐可由任务编排层直接传入对应文件。None 表示沿用随机/自定义
        # BGM 解析，空字符串明确禁用本条 BGM；但任何来源都必须先通过通用音量规则。
        bgm_file = ""
        if bgm_enabled:
            bgm_file = (
                bgm_file_override
                if bgm_file_override is not None
                else get_bgm_file(
                    bgm_type=params.bgm_type,
                    bgm_file=params.bgm_file,
                )
            )
        bgm_mix_succeeded = True
        if bgm_file:
            try:
                bgm_effects = [
                    afx.MultiplyVolume(params.bgm_volume),
                    afx.AudioFadeIn(2),
                    afx.AudioFadeOut(3),
                ]
                # 服务内解析的随机/自定义音乐可能比成片短，需要循环铺满；任务层
                # 通过 override 传入的文件表示提供商已经完成时长适配。这里依据
                # 文件来源决定是否循环，避免今后每增加一个提供商都修改名称白名单。
                if bgm_file_override is None:
                    bgm_effects.append(afx.AudioLoop(duration=video_clip.duration))
                bgm_source_clip = clip_stack.enter_context(AudioFileClip(bgm_file))
                bgm_clip = bgm_source_clip.with_effects(bgm_effects)
                audio_clip = CompositeAudioClip([audio_clip, bgm_clip])
            except Exception:
                bgm_mix_succeeded = False
                # 记录完整堆栈和稳定上下文，便于区分文件解码、MoviePy 特效和
                # CompositeAudioClip 失败；文件内容与 API Key 不会进入日志。
                logger.exception(
                    f"failed to mix background music: type={params.bgm_type}, "
                    f"file={bgm_file}"
                )

        final_video_clip = video_clip.with_audio(audio_clip)
        clip_stack.callback(final_video_clip.close)
        # 显式沿用输入音频的采样率；如果取不到，再回退 MoviePy 默认的 44100Hz。
        # 这样可以减少不同环境，尤其 Docker 中再次重采样带来的音质波动。
        output_audio_fps = int(getattr(audio_clip, "fps", 0) or 44100)
        _write_videofile_with_codec_fallback(
            final_video_clip,
            output_file=output_file,
            codec=_get_configured_video_codec(),
            audio_codec=audio_codec,
            audio_fps=output_audio_fps,
            audio_bitrate=audio_bitrate,
            temp_audiofile_path=_get_temp_audio_dir(output_dir),
            threads=params.n_threads or 2,
            logger=None,
            fps=fps,
        )
        return bgm_mix_succeeded


def render_image_zoom_video(
    image_path: str, clip_duration: int = 5, target_size: tuple[int, int] | None = None
) -> str:
    """
    将单张本地图片渲染为带缓慢放大效果的 mp4 片段，返回输出文件路径。

    local 素材预处理和 OpenAI 兼容文生图素材共用这段"图片 → 片段"渲染
    逻辑：ImageClip 按 clip_duration 固定时长播放，并叠加每秒约 3% 的
    动态放大，避免静态画面在成片中显得呆板。渲染异常由调用方按各自
    素材源的失败约定处理。

    ``target_size`` 给定时先按 cover 规则把源图缩放并居中裁剪到成片画幅再
    做动态放大。这一步是**性能关键**：手机照片动辄 4000×3000，直接对它做
    逐帧动态缩放再按 30fps 编码，单张要 50 秒以上（实测 11 张照片的素材
    预处理耗时 4 分钟）；先裁到画幅再缩放，可见画面完全一致，但每帧的像素
    量降到 1/6，且后续 combine_videos 的 cover 裁剪变成空操作。
    """
    source_clip = ImageClip(image_path).with_duration(clip_duration).with_position(
        "center"
    )
    clips_to_close = [source_clip]
    try:
        clip = source_clip
        if target_size:
            clip = _fit_clip_to_canvas(
                source_clip,
                target_width=int(target_size[0]),
                target_height=int(target_size[1]),
                fit_mode=VideoFitMode.cover,
            )
            if clip is not source_clip:
                clips_to_close.append(clip)
        # Apply a zoom effect using the resize method.
        # A lambda function is used to make the zoom effect dynamic over time.
        # The zoom effect starts from the original size and gradually scales up to 120%.
        # t represents the current time, and clip.duration is the total duration of the clip.
        # Note: 1 represents 100% size, so 1.2 represents 120%.
        zoom_clip = clip.resized(
            lambda t: 1 + (clip_duration * 0.03) * (t / clip.duration)
        )
        clips_to_close.append(zoom_clip)

        # Optionally, create a composite video clip containing the zoomed clip.
        # This is useful if you want to add other elements to the video.
        final_clip = CompositeVideoClip([zoom_clip])
        clips_to_close.append(final_clip)
        try:
            # Output the video to a file.
            video_file = f"{image_path}.mp4"
            final_clip.write_videofile(video_file, fps=30, logger=None)
            return video_file
        finally:
            close_clip(final_clip)
    finally:
        # 逆序关闭：先放掉派生的缩放/裁剪片段，再放掉持有图片文件的源片段。
        for item in reversed(clips_to_close):
            try:
                close_clip(item)
            except Exception:  # noqa: BLE001
                pass


def _indexed_local_material_paths() -> set[str]:
    """素材中心已登记文件的规范化路径集合（用户明确授权的本地素材）。"""
    try:
        from app.services.local_library import LocalLibrary

        return {
            str(Path(asset.file_path).expanduser().resolve())
            for asset in LocalLibrary().list_local_assets()
            if asset.is_available
        }
    except Exception as exc:
        logger.warning(f"failed to load local material index for trust check: {exc}")
        return set()


def resolve_local_material_path(
    material_url, local_videos_dir: str, indexed_paths=None
) -> str | None:
    """返回允许进入生成的本地素材绝对路径，未授权返回 None。

    授权来源有两个：专用 ``local_videos`` 目录（上传暂存）与素材中心索引
    （用户明确导入的本地文件）。HTTP 调用方无法写入素材索引，因此该
    白名单不会扩大 API 的文件读取面；索引不可用时按未授权处理。
    """
    try:
        return file_security.resolve_path_within_directory(
            local_videos_dir, str(material_url)
        )
    except ValueError:
        pass
    try:
        candidate = str(Path(str(material_url)).expanduser().resolve())
    except OSError:
        return None
    return candidate if candidate in set(indexed_paths or ()) else None


def _reusable_image_clip(
    video_path: str,
    image_path: str,
    clip_duration: float,
    target_size: tuple[int, int] | None,
) -> bool:
    """判断上一次渲染好的图片片段能否直接复用。

    手机相册里的照片动辄 4000×3000，"图片 → 片段"单张要几十秒；同一批素材
    反复出片时不该重复渲染。复用条件严格一些：文件比源图新、时长对得上、
    画幅与本次一致（用户切换横竖屏后必须重渲染）。
    """
    if not video_path or not os.path.exists(video_path):
        return False
    try:
        if os.path.getmtime(video_path) < os.path.getmtime(image_path):
            return False
    except OSError:
        return False
    try:
        clip = _open_video_clip_quietly(video_path)
    except Exception:  # noqa: BLE001
        return False
    try:
        size = tuple(int(value) for value in clip.size)
        duration = float(clip.duration or 0)
    except Exception:  # noqa: BLE001
        return False
    finally:
        close_clip(clip)
    if abs(duration - float(clip_duration)) > 0.25:
        return False
    if target_size and size != (int(target_size[0]), int(target_size[1])):
        return False
    return True


def preprocess_video(
    materials: List[MaterialInfo],
    clip_duration=4,
    target_size: tuple[int, int] | None = None,
    on_progress=None,
):
    """把本地素材整理成可以直接进入合成流程的片段。

    ``target_size`` 为成片画幅（宽, 高）：图片素材会先裁剪缩放到这个尺寸再
    渲染，既避免对 4000×3000 原图逐帧动态缩放（单张 50 秒以上），也让后续
    ``combine_videos`` 的画幅归一化变成空操作。

    ``on_progress(done, total)`` 在每张素材处理完成后回调，供任务层上报子进度
    ——素材预处理是整条流水线最慢的两段之一，没有子进度时用户会以为卡死了。
    """
    # WebUI 在某些二次生成场景下可能传入空素材列表，这里直接返回空结果，避免抛出 NoneType 异常。
    if not materials:
        return []

    # 仅返回通过预处理校验的素材，避免低分辨率图片继续进入后续的视频合成流程。
    valid_materials = []
    local_videos_dir = utils.storage_dir("local_videos", create=True)
    indexed_material_paths = _indexed_local_material_paths()
    total = len([item for item in materials if item.url])
    processed = 0

    def _report_progress() -> None:
        if on_progress is None:
            return
        try:
            on_progress(processed, total)
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"preprocess progress callback failed: {exc}")

    for material in materials:
        if not material.url:
            continue

        # local video_source 的素材路径来自 API 参数，必须限定在授权来源内：
        # 专用素材目录或素材中心索引。允许用户传文件名，也兼容历史返回的
        # 绝对路径，但不允许逃逸到系统其他目录，避免任意文件读取或通过
        # MoviePy 探测本地敏感文件。
        material_source_path = resolve_local_material_path(
            material.url, local_videos_dir, indexed_material_paths
        )
        if material_source_path is None:
            logger.warning(
                f"skip unsafe local material: {material.url}, "
                f"local_videos_dir: {local_videos_dir}, "
                f"error: not uploaded or indexed in the material library"
            )
            processed += 1
            _report_progress()
            continue

        ext = utils.parse_extension(material_source_path)
        try:
            # 图片素材直接按图片方式读取，避免先走 VideoFileClip 误判后触发不稳定的回退分支。
            if ext in const.FILE_TYPE_IMAGES:
                clip, material_source_path = _open_image_clip_with_fallback(
                    material_source_path
                )
            else:
                clip = _open_video_clip_quietly(material_source_path)
        except Exception:
            # 非标准扩展名或探测失败时再回退到图片模式，兼容历史上直接传本地图片路径的情况。
            try:
                clip, material_source_path = _open_image_clip_with_fallback(
                    material_source_path
                )
            except Exception as exc:
                logger.warning(
                    f"skip unreadable local material: {material.url}, error: {str(exc)}"
                )
                processed += 1
                _report_progress()
                continue
        try:
            width = clip.size[0]
            height = clip.size[1]
            if not is_material_resolution_acceptable(width, height):
                logger.warning(
                    f"low resolution material: {width}x{height}, minimum "
                    f"{_MIN_MATERIAL_DIMENSION}x{_MIN_MATERIAL_DIMENSION} required "
                    f"(tolerance {_MIN_DIMENSION_TOLERANCE}px)"
                )
                # 探测到低分辨率素材后立即关闭资源，并且不要把该素材返回给后续流程。
                close_clip(clip)
                processed += 1
                _report_progress()
                continue

            if ext in const.FILE_TYPE_IMAGES:
                logger.info(f"processing image: {material_source_path}")
                # 探测尺寸时已经打开过一次素材，这里先释放探测句柄，再渲染
                # 用于导出的图片片段。
                close_clip(clip)
                cached_path = f"{material_source_path}.mp4"
                if _reusable_image_clip(
                    cached_path, material_source_path, clip_duration, target_size
                ):
                    logger.info(f"reuse rendered image clip: {cached_path}")
                    video_file = cached_path
                else:
                    video_file = render_image_zoom_video(
                        material_source_path, clip_duration, target_size=target_size
                    )
                material.url = video_file
                logger.success(f"image processed: {video_file}")
            else:
                # 普通视频素材只需要读取尺寸做校验，校验完成后立即释放句柄即可。
                close_clip(clip)
                # Update url to the resolved absolute path so that downstream
                # stages (combine_videos) can open the file without re-resolving.
                material.url = material_source_path
        except Exception:
            close_clip(clip)
            raise

        valid_materials.append(material)
        processed += 1
        _report_progress()

    return valid_materials
