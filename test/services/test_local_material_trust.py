from pathlib import Path

from app.services import video as video_service


def test_resolve_local_material_path_trusts_upload_dir_and_index(tmp_path):
    local_videos_dir = tmp_path / "local_videos"
    local_videos_dir.mkdir()
    upload = local_videos_dir / "upload.mp4"
    upload.write_bytes(b"fake")

    indexed_dir = tmp_path / "user_media"
    indexed_dir.mkdir()
    indexed = indexed_dir / "clip.mp4"
    indexed.write_bytes(b"fake")

    # 上传暂存目录内的文件始终可信（相对文件名也兼容）。
    trusted_upload = video_service.resolve_local_material_path(
        str(upload), str(local_videos_dir), set()
    )
    assert trusted_upload == str(upload.resolve())
    assert (
        video_service.resolve_local_material_path(
            "upload.mp4", str(local_videos_dir), set()
        )
        == str(upload.resolve())
    )

    # 素材中心已登记的任意本地文件同样可信（用户明确授权）。
    trusted_indexed = video_service.resolve_local_material_path(
        str(indexed), str(local_videos_dir), {str(indexed.resolve())}
    )
    assert trusted_indexed == str(indexed.resolve())


def test_resolve_local_material_path_rejects_untrusted_and_traversal(tmp_path):
    local_videos_dir = tmp_path / "local_videos"
    local_videos_dir.mkdir()
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"fake")

    assert (
        video_service.resolve_local_material_path(
            str(outside), str(local_videos_dir), set()
        )
        is None
    )
    assert (
        video_service.resolve_local_material_path(
            "../outside.mp4", str(local_videos_dir), set()
        )
        is None
    )
    assert (
        video_service.resolve_local_material_path("", str(local_videos_dir), set())
        is None
    )
    # 索引中的“不可用”文件（已丢失）不会被信任。
    assert (
        video_service.resolve_local_material_path(
            str(outside),
            str(local_videos_dir),
            {str(Path("/somewhere/else.mp4").resolve())},
        )
        is None
    )
