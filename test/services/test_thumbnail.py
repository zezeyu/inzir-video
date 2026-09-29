import os
import subprocess
from pathlib import Path

import pytest

from app.services import thumbnail
from app.utils import utils


def _make_test_video(target: Path) -> bool:
    """用 FFmpeg 合成一段 1 秒纯色测试视频；环境不支持时返回 False。"""
    try:
        result = subprocess.run(
            [
                utils.get_ffmpeg_binary(),
                "-y",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=red:s=64x64:d=1",
                str(target),
            ],
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and target.is_file() and target.stat().st_size > 0


def _make_test_image(target: Path) -> None:
    from PIL import Image

    Image.new("RGB", (320, 240), (30, 120, 220)).save(target)


@pytest.fixture()
def cover_env(tmp_path, monkeypatch):
    """封面测试环境：源媒体 + 独立缓存目录，不触碰真实 storage。"""
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(tmp_path / "library.db"))
    cache_dir = tmp_path / "covers"
    source = tmp_path / "sample.mp4"
    if not _make_test_video(source):
        pytest.skip("ffmpeg cannot synthesize the test video")
    return source, cache_dir


def test_video_cover_created_and_reused(cover_env, monkeypatch):
    """视频封面生成一次后命中缓存，重复调用不重抽。"""
    source, cache_dir = cover_env
    calls = []
    original_extract = thumbnail._extract_first_frame

    def counting_extract(*args, **kwargs):
        calls.append(args[0])
        return original_extract(*args, **kwargs)

    monkeypatch.setattr(thumbnail, "_extract_first_frame", counting_extract)

    first = thumbnail.ensure_media_cover(source, "work-1", cache_dir=cache_dir)
    assert first is not None
    first_path = Path(first)
    payload = first_path.read_bytes()
    assert payload[:2] == b"\xff\xd8"  # JPEG 魔数

    second = thumbnail.ensure_media_cover(source, "work-1", cache_dir=cache_dir)
    assert second == first
    assert len(calls) == 1  # 第二次命中缓存，没有重抽


def test_video_cover_regenerated_when_source_updates(cover_env, monkeypatch):
    """源视频更新（签名变化）后封面自动重抽。"""
    source, cache_dir = cover_env
    calls = []
    original_extract = thumbnail._extract_first_frame

    def counting_extract(*args, **kwargs):
        calls.append(args[0])
        return original_extract(*args, **kwargs)

    monkeypatch.setattr(thumbnail, "_extract_first_frame", counting_extract)

    first = thumbnail.ensure_media_cover(source, "work-1", cache_dir=cache_dir)
    assert first is not None
    # 修改源文件内容与时间，模拟重新出片。
    with open(source, "ab") as source_file:
        source_file.write(b"\x00")
    future = Path(first).stat().st_mtime + 60
    os.utime(source, (future, future))

    second = thumbnail.ensure_media_cover(source, "work-1", cache_dir=cache_dir)
    assert second is not None
    assert second == first
    assert len(calls) == 2  # 签名变化触发重抽


def test_image_cover_created_via_pillow(tmp_path, monkeypatch):
    """图片素材封面走 Pillow 兜底也能生成 JPEG。"""
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(tmp_path / "library.db"))
    cache_dir = tmp_path / "covers"
    source = tmp_path / "photo.png"
    _make_test_image(source)

    # 强制 FFmpeg 失效以走 Pillow 兜底。
    monkeypatch.setattr(
        thumbnail, "_extract_first_frame", lambda *args, **kwargs: False
    )
    cover = thumbnail.ensure_media_cover(source, "asset-1", cache_dir=cache_dir)
    assert cover is not None
    assert Path(cover).read_bytes()[:2] == b"\xff\xd8"


def test_missing_source_returns_none(tmp_path):
    """源文件不存在时返回 None（调用方回退纯色封面），不抛异常。"""
    assert (
        thumbnail.ensure_media_cover(
            tmp_path / "absent.mp4", "work-1", cache_dir=tmp_path / "covers"
        )
        is None
    )


def test_cache_key_is_sanitized(cover_env):
    """缓存键里的路径字符被消毒，不会写出缓存目录之外。"""
    source, cache_dir = cover_env

    cover = thumbnail.ensure_media_cover(
        source, "../evil/key:1", cache_dir=cache_dir
    )
    assert cover is not None
    assert Path(cover).parent == cache_dir
    assert list(cache_dir.glob("**/*")) != []
    for item in cache_dir.iterdir():
        assert item.parent == cache_dir
