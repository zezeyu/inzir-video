"""媒体封面（缩略图）生成：作品与素材卡片用真实画面代替纯色块。

设计约束：
1. 封面属于展示缓存，不是业务数据——生成失败只降级为纯色封面（返回 None），
   绝不打断卡片渲染；
2. 生成结果按"源文件修改时间不新于封面"复用，源文件被重新生成后自动重抽；
3. 抽帧走 FFmpeg（与出片引擎同一套 `utils.get_ffmpeg_binary` 解析优先级），
   图片在 FFmpeg 不可用时可退化到 Pillow；
4. 缓存目录跟随本地作品库位置（`INZIR_LOCAL_LIBRARY_PATH`），只在真正需要
   生成封面时才创建，避免测试/无头场景留下无关目录。
"""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from loguru import logger

from app.utils import utils

COVER_WIDTH = 480
GRID_COVER_WIDTH = 240
COVER_JPEG_QUALITY = 4
EXTRACT_TIMEOUT_SECONDS = 20


def cover_cache_dir() -> Path:
    """封面缓存目录：与本地作品库数据库同级的 covers/。"""
    from app.services.local_library import default_database_path

    cache_dir = default_database_path().parent / "covers"
    os.makedirs(cache_dir, exist_ok=True)
    return cache_dir


def _safe_cache_key(cache_key: str) -> str:
    """缓存键消毒为文件名安全字符，防止路径穿越与非法文件名。"""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", str(cache_key or "")).strip("_")
    return (cleaned or "cover")[:120]


def _source_signature(source_path: Path) -> dict:
    source_stat = source_path.stat()
    return {"source_mtime": source_stat.st_mtime, "source_size": source_stat.st_size}


def _is_cache_fresh(cover_path: Path, source_path: Path) -> bool:
    """封面有效 = 封面存在且 sidecar 记录的源签名与当前源文件一致。

    不用"封面 mtime >= 源 mtime"判新鲜：源文件时间被保留/回拨（备份恢复、
    打包重排）时该比较会永久失效或永久命中，签名比对没有这个歧义。
    """
    meta_path = cover_path.with_suffix(".json")
    try:
        if not (cover_path.is_file() and cover_path.stat().st_size > 0):
            return False
        if not meta_path.is_file():
            return False
        saved = json.loads(meta_path.read_text(encoding="utf-8"))
        return saved == _source_signature(source_path)
    except (OSError, ValueError):
        return False


def _extract_first_frame(
    source_path: Path, target_path: Path, *, width: int = COVER_WIDTH
) -> bool:
    """用 FFmpeg 抽取首帧为 JPEG，写入 target_path。成功返回 True。"""
    ffmpeg = utils.get_ffmpeg_binary()
    handle, tmp_name = tempfile.mkstemp(
        prefix=f".{_safe_cache_key(target_path.stem)}-",
        suffix=".jpg",
        dir=str(target_path.parent),
    )
    os.close(handle)
    tmp_path = Path(tmp_name)
    try:
        command = [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(source_path),
            "-frames:v",
            "1",
            "-vf",
            f"scale={width}:-2",
            "-q:v",
            str(COVER_JPEG_QUALITY),
            str(tmp_path),
        ]
        result = subprocess.run(
            command,
            capture_output=True,
            timeout=EXTRACT_TIMEOUT_SECONDS,
        )
        if result.returncode != 0 or not tmp_path.is_file() or tmp_path.stat().st_size <= 0:
            stderr_tail = (result.stderr or b"").decode("utf-8", "ignore")[-200:]
            logger.warning(
                f"cover extraction failed for {source_path}: {stderr_tail}"
            )
            return False
        os.replace(tmp_path, target_path)
        return True
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning(f"cover extraction failed for {source_path}: {str(exc)}")
        return False
    finally:
        if tmp_path.is_file():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _extract_image_cover_with_pillow(
    source_path: Path, target_path: Path, *, width: int = COVER_WIDTH
) -> bool:
    """FFmpeg 不可用时的图片封面兜底（只处理图片，不碰视频）。"""
    try:
        from PIL import Image

        with Image.open(source_path) as image:
            image = image.convert("RGB")
            image.thumbnail((width, width * 4))
            handle, tmp_name = tempfile.mkstemp(
                prefix=".cover-",
                suffix=".jpg",
                dir=str(target_path.parent),
            )
            os.close(handle)
            tmp_path = Path(tmp_name)
            try:
                image.save(tmp_path, "JPEG", quality=85)
                if tmp_path.stat().st_size <= 0:
                    return False
                os.replace(tmp_path, target_path)
                return True
            finally:
                if tmp_path.is_file():
                    try:
                        tmp_path.unlink()
                    except OSError:
                        pass
    except Exception as exc:
        logger.warning(f"pillow cover extraction failed for {source_path}: {str(exc)}")
        return False


def ensure_media_cover(
    source_path: str | Path,
    cache_key: str,
    *,
    cache_dir: str | Path | None = None,
    grid: bool = False,
) -> str | None:
    """确保（视频/图片）源文件的封面 JPEG 已生成，返回封面文件路径。

    - 命中缓存直接复用；源文件更新后自动重抽；
    - ``grid=True`` 生成 240px 网格小图（卡片封面展示宽度远小于 480px，
      且弹窗一次要内嵌几十张 base64 小图——2026-10-07 实测大图会把
      @st.dialog 的消息流撑死，页面假死）；失败只降级不抛错；
    - 任何失败只记警告并返回 None（调用方回退纯色封面）。
    """
    source = Path(str(source_path or "")).expanduser()
    if not source.is_file():
        return None

    directory = Path(cache_dir) if cache_dir else cover_cache_dir()
    os.makedirs(directory, exist_ok=True)
    target = directory / (
        f"{_safe_cache_key(cache_key)}_grid.jpg"
        if grid
        else f"{_safe_cache_key(cache_key)}.jpg"
    )
    if _is_cache_fresh(target, source):
        return str(target)

    extracted = _extract_first_frame(source, target, width=GRID_COVER_WIDTH if grid else COVER_WIDTH)
    if not extracted:
        extracted = _extract_image_cover_with_pillow(
            source, target, width=GRID_COVER_WIDTH if grid else COVER_WIDTH
        )
    if not extracted or not target.is_file():
        return None
    try:
        target.with_suffix(".json").write_text(
            json.dumps(_source_signature(source)), encoding="utf-8"
        )
    except OSError as exc:
        logger.warning(f"cover signature write failed for {source}: {str(exc)}")
    return str(target)
