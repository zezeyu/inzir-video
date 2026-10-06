"""封面缩略图管线（F-03 / DEV 5.1）。

视频：ffprobe 提元信息 → 1s 抽帧 → 平均亮度 < 20 视为黑帧，+1s 重探
（≤3 次）→ cover（宽 ≤1280）+ thumb（480×360 webp）。
图片：EXIF 转正 + 检测真实格式（防 jpg 后缀的 png）→ 同规格产出。
失败重试 3 次后放弃派生图但不卡死列表（status=active，thumb 留空由前端
类型图标兜底）。
"""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from admin_api import config

logger = logging.getLogger("admin_api.covers")


class CoverError(RuntimeError):
    pass


@dataclass
class MediaMeta:
    duration: float | None = None
    width: int | None = None
    height: int | None = None


def probe_video(path: Path) -> MediaMeta:
    """ffprobe 提取时长/分辨率（DEV 5.1）。"""
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=60, check=True).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise CoverError(f"视频解析失败: {exc}") from exc
    data = json.loads(out or b"{}")
    meta = MediaMeta()
    fmt = data.get("format") or {}
    if fmt.get("duration"):
        try:
            meta.duration = float(fmt["duration"])
        except (TypeError, ValueError):
            pass
    for stream in data.get("streams") or []:
        if stream.get("codec_type") == "video":
            try:
                meta.width = int(stream.get("width") or 0) or None
                meta.height = int(stream.get("height") or 0) or None
            except (TypeError, ValueError):
                pass
            break
    return meta


def _extract_frame(path: Path, at: float, dest: Path) -> None:
    cmd = [
        "ffmpeg", "-y", "-ss", f"{at:.3f}", "-i", str(path),
        "-frames:v", "1", "-q:v", "2", str(dest),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=120, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CoverError(f"抽帧失败: {exc}") from exc
    if not dest.is_file() or dest.stat().st_size == 0:
        raise CoverError("抽帧失败：该时间点无画面")


def _mean_luma(frame: Path) -> float:
    with Image.open(frame) as img:
        gray = img.convert("L").resize((32, 32))
        pixels = list(gray.getdata())  # type: ignore[arg-type]
    return sum(pixels) / max(len(pixels), 1)


def _center_crop_resize(img: Image.Image, width: int, height: int) -> Image.Image:
    """按目标宽高比中心裁切（cover 语义，杜绝拉伸变形）后缩放。"""
    src_w, src_h = img.size
    target_ratio = width / height
    src_ratio = src_w / src_h
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    elif src_ratio < target_ratio:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))
    return img.resize((width, height), Image.Resampling.LANCZOS)


def _write_cover_and_thumb(frame_img: Image.Image, asset_id: str) -> tuple[str, str]:
    config.ensure_dirs()
    cover_img = frame_img.copy()
    if cover_img.width > config.COVER_MAX_WIDTH:
        ratio = config.COVER_MAX_WIDTH / cover_img.width
        cover_img = cover_img.resize(
            (config.COVER_MAX_WIDTH, max(1, int(cover_img.height * ratio))),
            Image.Resampling.LANCZOS,
        )
    cover_key = f"covers/{asset_id}.jpg"
    cover_img.convert("RGB").save(
        config.COVERS_DIR / f"{asset_id}.jpg", "JPEG", quality=88
    )

    thumb_key = f"thumbs/{asset_id}.webp"
    thumb = _center_crop_resize(
        frame_img.convert("RGB"), config.THUMB_WIDTH, config.THUMB_HEIGHT
    )
    thumb.save(
        config.THUMBS_DIR / f"{asset_id}.webp",
        "WEBP",
        quality=config.THUMB_WEBP_QUALITY,
    )
    return cover_key, thumb_key


def make_video_cover(
    path: Path, asset_id: str, cover_time: float | None = None
) -> tuple[str, str, float]:
    """返回 (cover_key, thumb_key, 实际抽帧时间)。黑帧自动后移探测。"""
    config.ensure_dirs()
    start = config.COVER_DEFAULT_TIME if cover_time is None else float(cover_time)
    tmp = config.COVERS_DIR / f".frame_{asset_id}.jpg"
    last_error: CoverError | None = None
    try:
        for attempt in range(config.BLACK_FRAME_MAX_PROBES + 1):
            at = start + attempt  # 1s → 2s → 3s → 4s
            try:
                _extract_frame(path, at, tmp)
                luma = _mean_luma(tmp)
                if luma < config.BLACK_FRAME_LUMA_THRESHOLD and attempt < config.BLACK_FRAME_MAX_PROBES:
                    logger.info("black frame at %.1fs (luma=%.1f), probing later", at, luma)
                    continue
                with Image.open(tmp) as img:
                    frame = ImageOps.exif_transpose(img).copy()
                cover_key, thumb_key = _write_cover_and_thumb(frame, asset_id)
                return cover_key, thumb_key, at
            except CoverError as exc:
                last_error = exc
        raise last_error or CoverError("抽帧失败")
    finally:
        tmp.unlink(missing_ok=True)


def make_image_cover(path: Path, asset_id: str, cover_time: float | None = None) -> tuple[str, str, float]:
    """图片封面：EXIF 转正 + 真实格式检测（防 jpg 后缀的 png）。"""
    try:
        with Image.open(path) as img:
            img.verify()  # 结构校验
        with Image.open(path) as img:
            frame = ImageOps.exif_transpose(img).convert("RGB")
            frame.load()
    except OSError as exc:
        raise CoverError(f"图片无法读取: {exc}") from exc
    cover_key, thumb_key = _write_cover_and_thumb(frame, asset_id)
    return cover_key, thumb_key, 0.0


def detect_image_format(path: Path) -> str:
    """真实格式（jpg/png/webp），用于修正「jpg 后缀的 png」。"""
    try:
        with Image.open(path) as img:
            fmt = (img.format or "").lower()
    except OSError:
        return ""
    return {"jpeg": "jpg"}.get(fmt, fmt)
