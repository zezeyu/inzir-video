"""原始文件落盘 + 媒体签名 URL（DEV 5.5：文件名服务端重写为 UUID）。

浏览器 <img>/<video> 无法携带 Authorization 头，所以媒体走
``/media/<key>?exp=…&sig=…`` 的 HMAC 签名 URL（DEV 4.2 详情含预览签名 URL）。
"""

from __future__ import annotations

import hashlib
import hmac
import time
import uuid
from pathlib import Path

from admin_api import config

MEDIA_TTL_SECONDS = 24 * 60 * 60  # 列表里的缩略图 URL 有效期


class UploadRejected(ValueError):
    """格式/大小不合规（F-02），message 面向运营人员。"""


# magic number 白名单（DEV 4.2）
_MAGIC_CHECKS: dict[str, tuple] = {
    ".mp4": ("ftyp",),
    ".mov": ("ftyp",),
    ".webm": (b"\x1a\x45\xdf\xa3",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".webp": (b"RIFF", b"WEBP"),
}


def _looks_video(head: bytes) -> bool:
    return b"ftyp" in head[4:16] or head[:4] == b"\x1a\x45\xdf\xa3"


def _looks_image(head: bytes) -> bool:
    return (
        head[:3] == b"\xff\xd8\xff"          # jpg
        or head[:8] == b"\x89PNG\r\n\x1a\n"  # png
        or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")  # webp
    )


def validate_magic(path: Path, ext: str) -> None:
    """按「家族」校验文件头（DEV 4.2）。

    扩展名只决定家族（视频/图片）；内容属于该家族的任一支持格式即接收，
    真实格式由封面管线用 Pillow 探测后回写 format 字段（DEV 5.1
    「防 jpg 后缀的 png」——移动端误标扩展名的文件不该被拒收）。
    """
    if ext not in config.VIDEO_EXTENSIONS | config.IMAGE_EXTENSIONS:
        raise UploadRejected("不支持的文件格式")
    with path.open("rb") as fh:
        head = fh.read(32)
    if ext in config.VIDEO_EXTENSIONS:
        matched = _looks_video(head)
    else:
        matched = _looks_image(head)
    if not matched:
        raise UploadRejected("文件无法识别，请确认文件是否损坏")


def kind_for_ext(ext: str) -> str:
    if ext in config.VIDEO_EXTENSIONS:
        return "video"
    if ext in config.IMAGE_EXTENSIONS:
        return "image"
    raise UploadRejected("仅支持 mp4/mov/webm 视频与 jpg/png/webp 图片")


def check_size(kind: str, size: int) -> None:
    limit = config.MAX_VIDEO_BYTES if kind == "video" else config.MAX_IMAGE_BYTES
    if size > limit:
        limit_mb = limit // (1024 * 1024)
        raise UploadRejected(f"文件超过 {limit_mb}MB 上限")


def new_original_path(ext: str) -> tuple[str, Path]:
    """只分配 UUID 路径（内容由调用方流式写入）。"""
    config.ensure_dirs()
    file_key = f"originals/{uuid.uuid4().hex}{ext}"
    return file_key, config.ORIGINALS_DIR / Path(file_key).name


def save_original(filename: str, content: bytes, ext: str) -> tuple[str, Path]:
    """服务端重写文件名（UUID），原名只存 name 字段。返回 (file_key, path)。"""
    config.ensure_dirs()
    file_key = f"originals/{uuid.uuid4().hex}{ext}"
    path = config.ORIGINALS_DIR / Path(file_key).name
    path.write_bytes(content)
    return file_key, path


def original_path(file_key: str) -> Path:
    return config.ORIGINALS_DIR / Path(file_key).name


def cover_path(file_key: str | None) -> Path | None:
    if not file_key:
        return None
    return config.COVERS_DIR / Path(file_key).name


def thumb_path(file_key: str | None) -> Path | None:
    if not file_key:
        return None
    return config.THUMBS_DIR / Path(file_key).name


def _sign(key: str, exp: int) -> str:
    secret = config.SECRET_KEY.encode("utf-8")
    msg = f"{key}:{exp}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def media_url(key: str | None, ttl: int = MEDIA_TTL_SECONDS) -> str:
    if not key:
        return ""
    exp = int(time.time()) + ttl
    return f"/media/{key}?exp={exp}&sig={_sign(key, exp)}"


def verify_media_sig(key: str, exp: int, sig: str) -> bool:
    if exp < int(time.time()):
        return False
    return hmac.compare_digest(_sign(key, exp), sig)


def media_file_path(key: str) -> Path:
    """key 形如 covers/xxx.jpg / thumbs/xxx.webp / originals/xxx.mp4。"""
    bucket, _, name = key.partition("/")
    buckets = {
        "originals": config.ORIGINALS_DIR,
        "covers": config.COVERS_DIR,
        "thumbs": config.THUMBS_DIR,
    }
    base = buckets.get(bucket)
    if base is None or not name or "/" in name:
        raise FileNotFoundError(key)
    return base / name
