"""本地媒体直读：/media/{area}/{path}，支持 Range 断点续播。

area 白名单：asset（素材索引文件）/ workfile（作品成片）/ task（任务目录）/
local_videos（上传目录）/ template_covers（包装封面）。全部做路径穿越校验。
"""

from __future__ import annotations

import mimetypes
import re
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, StreamingResponse

from app.utils import utils

from .. import engine
from ..errors import NOT_FOUND, BizError

router = APIRouter(tags=["media"])

_CHUNK = 64 * 1024


def _resolve(area: str, rest: str) -> Path | None:
    if ".." in rest or rest.startswith("/"):
        return None
    if area == "asset":
        asset = engine.get_library().get_local_asset(rest)
        if not asset or not asset.file_path:
            return None
        return Path(asset.file_path)
    if area == "workfile":
        work = engine.get_library().get_local_work(rest)
        if not work or not work.video_path:
            return None
        return Path(work.video_path)
    if area == "task":
        parts = rest.split("/", 1)
        if len(parts) != 2 or not re.fullmatch(r"[A-Za-z0-9_-]+", parts[0]):
            return None
        root = Path(utils.task_dir(parts[0])).resolve()
        target = (root / parts[1]).resolve()
        if root not in target.parents and target != root:
            return None
        return target
    if area == "local_videos":
        if "/" in rest:
            return None
        return Path(utils.storage_dir("local_videos")) / rest
    if area == "template_covers":
        if "/" in rest:
            return None
        # media.py 在 client_api/routers/ 下，仓库根是上三级
        repo_root = Path(__file__).resolve().parent.parent.parent
        return repo_root / "resource" / "template_covers" / rest
    if area == "previews":
        if "/" in rest:
            return None
        return Path(utils.storage_dir("previews")) / rest
    return None


def _file_stream(path: Path, start: int = 0, end: int | None = None):
    with path.open("rb") as f:
        f.seek(start)
        remaining = (end - start + 1) if end is not None else None
        while True:
            size = _CHUNK if remaining is None else min(_CHUNK, remaining)
            if remaining is not None and remaining <= 0:
                break
            data = f.read(size)
            if not data:
                break
            if remaining is not None:
                remaining -= len(data)
            yield data


@router.get("/media/thumb/{area}/{rest:path}", summary="视频首帧缩略图（JPEG）")
def read_thumb(area: str, rest: str):
    """素材/作品视频的首帧 JPEG。

    浏览器（Chromium）播不了 iPhone 的 HEVC 等编码，封面不能靠 <video> 取首帧；
    这里用引擎自带的 ffmpeg 在服务端抽帧，带缓存，失败时前端回退占位图。
    注意：必须注册在通用 /media/{area} 路由之前，否则会被它吞掉。
    """
    if area not in ("asset", "workfile"):
        raise NOT_FOUND("该文件")
    path = _resolve(area, rest)
    if path is None or not path.is_file():
        raise NOT_FOUND("该文件")
    from app.services import thumbnail

    cover = thumbnail.ensure_media_cover(path, cache_key=f"{area}-{rest}", grid=True)
    if not cover:
        raise NOT_FOUND("该文件")
    return FileResponse(cover, media_type="image/jpeg")


@router.get("/media/{area}/{rest:path}", summary="本地媒体文件直读")
def read_media(area: str, rest: str, request: Request):
    path = _resolve(area, rest)
    if path is None or not path.is_file():
        raise NOT_FOUND("该文件")
    size = path.stat().st_size
    media_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"

    range_header = request.headers.get("range")
    if range_header:
        match = re.match(r"bytes=(\d*)-(\d*)", range_header.strip())
        if not match:
            raise BizError(41601, "看不了这段视频，请重试", 416)
        start = int(match.group(1)) if match.group(1) else 0
        end = int(match.group(2)) if match.group(2) else size - 1
        end = min(end, size - 1)
        if start >= size:
            raise BizError(41601, "看不了这段视频，请重试", 416)
        headers = {
            "Content-Range": f"bytes {start}-{end}/{size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(end - start + 1),
        }
        return StreamingResponse(
            _file_stream(path, start, end),
            status_code=206,
            media_type=media_type,
            headers=headers,
        )
    headers = {"Accept-Ranges": "bytes", "Content-Length": str(size)}
    return StreamingResponse(_file_stream(path), media_type=media_type, headers=headers)
