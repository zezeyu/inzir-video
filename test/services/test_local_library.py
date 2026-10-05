import sqlite3

import pytest
from PIL import Image
from pydantic import ValidationError

from app.models.local_library import MerchantProfile, MerchantProfileDraft
from app.models.schema import VideoParams
from app.services.local_library import (
    LocalLibrary,
    build_merchant_script_requirements,
    build_work_restore_params,
    combine_script_requirements,
    default_database_path,
    import_local_folder,
    record_generated_works,
)


def _draft(**overrides):
    values = {
        "name": "江城汽车托运",
        "industry": "汽车托运",
        "city": "武汉",
        "main_business": "全国轿车托运",
        "target_customer": "需要异地运车的车主",
        "selling_points": ["全程保险", "上门取车"],
        "brand_tone": "专业、可信",
        "default_cta": "评论出发地和目的地，免费估价",
        "contact": "企业微信",
    }
    values.update(overrides)
    return values


def test_merchant_profile_crud_persists_to_sqlite(tmp_path):
    database_path = tmp_path / "library.db"
    library = LocalLibrary(database_path)

    created = library.create_merchant_profile(_draft())
    assert created.name == "江城汽车托运"
    assert created.selling_points == ["全程保险", "上门取车"]

    reopened = LocalLibrary(database_path)
    assert reopened.get_merchant_profile(created.id) == created
    assert reopened.list_merchant_profiles() == [created]

    updated = reopened.update_merchant_profile(
        created.id,
        _draft(name="江城运车", selling_points=" 全程保险，专人验车，全程保险 "),
    )
    assert updated is not None
    assert updated.name == "江城运车"
    assert updated.selling_points == ["全程保险", "专人验车"]
    assert updated.created_at == created.created_at

    assert reopened.delete_merchant_profile(created.id) is True
    assert reopened.delete_merchant_profile(created.id) is False
    assert reopened.get_merchant_profile(created.id) is None


def test_merchant_profile_rejects_blank_name(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")

    with pytest.raises(ValidationError):
        library.create_merchant_profile(_draft(name="   "))


def test_merchant_profile_does_not_create_secret_columns(tmp_path):
    database_path = tmp_path / "library.db"
    LocalLibrary(database_path)

    with sqlite3.connect(database_path) as connection:
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(merchant_profiles)")
        }

    assert "api_key" not in columns
    assert "access_token" not in columns
    assert "password" not in columns


def test_merchant_profile_draft_normalizes_comma_separated_selling_points():
    draft = MerchantProfileDraft(**_draft(selling_points="价格透明, 全程保险，价格透明"))

    assert draft.selling_points == ["价格透明", "全程保险"]


def test_default_database_path_supports_packaged_app_override(tmp_path, monkeypatch):
    expected = tmp_path / "app-data" / "library.db"
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(expected))

    assert default_database_path() == expected.resolve()


def test_merchant_profile_becomes_factual_script_requirements():
    merchant = MerchantProfile(**_draft())
    requirements = build_merchant_script_requirements(merchant)

    assert "商家名称：江城汽车托运" in requirements
    assert "所在城市：武汉" in requirements
    assert "核心卖点：全程保险、上门取车" in requirements
    assert "不要编造未提供的价格" in requirements


def test_custom_requirements_are_preserved_after_merchant_facts():
    merchant = MerchantProfile(**_draft())
    combined = combine_script_requirements(merchant, "开头使用提问句。", 8000)

    assert combined.endswith("开头使用提问句。")


def test_local_asset_index_filters_by_profile_without_copying_file(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    merchant = library.create_merchant_profile(_draft())
    image_path = tmp_path / "真实案例.png"
    Image.new("RGB", (4, 4), color="red").save(image_path)

    asset = library.add_local_asset(
        {
            "file_path": str(image_path),
            "merchant_profile_id": merchant.id,
            "tags": "完工案例，客厅\n完工案例",
            "license_note": "客户自行拍摄并授权使用",
        }
    )

    assert asset.name == "真实案例.png"
    assert asset.kind == "image"
    assert asset.tags == ["完工案例", "客厅"]
    assert asset.file_path == str(image_path.resolve())
    assert asset.is_available is True
    assert library.list_local_assets(merchant_profile_id=merchant.id) == [asset]
    assert image_path.read_bytes()


def test_removing_asset_index_never_deletes_original_file(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    audio_path = tmp_path / "门店介绍.mp3"
    audio_path.write_bytes(b"test-audio-placeholder")
    asset = library.add_local_asset({"file_path": str(audio_path)})

    assert library.remove_local_asset(asset.id) is True
    assert library.get_local_asset(asset.id) is None
    assert audio_path.exists()


def test_local_asset_reports_missing_file_and_rejects_duplicate_path(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    image_path = tmp_path / "case.jpg"
    Image.new("RGB", (4, 4), color="blue").save(image_path)
    asset = library.add_local_asset({"file_path": str(image_path)})

    with pytest.raises(ValueError, match="already indexed"):
        library.add_local_asset({"file_path": str(image_path)})

    image_path.unlink()
    missing = library.get_local_asset(asset.id)
    assert missing is not None
    assert missing.is_available is False


def test_deleting_profile_keeps_asset_and_clears_assignment(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    merchant = library.create_merchant_profile(_draft())
    image_path = tmp_path / "case.png"
    Image.new("RGB", (4, 4), color="green").save(image_path)
    asset = library.add_local_asset(
        {"file_path": str(image_path), "merchant_profile_id": merchant.id}
    )

    assert library.delete_merchant_profile(merchant.id) is True
    retained = library.get_local_asset(asset.id)
    assert retained is not None
    assert retained.merchant_profile_id is None


def test_local_asset_rejects_missing_unknown_and_unknown_profile(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")

    with pytest.raises(ValueError, match="does not exist"):
        library.add_local_asset({"file_path": str(tmp_path / "missing.mp4")})

    unsupported = tmp_path / "material.txt"
    unsupported.write_text("not media", encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported asset format"):
        library.add_local_asset({"file_path": str(unsupported)})

    image_path = tmp_path / "case.png"
    Image.new("RGB", (4, 4), color="green").save(image_path)
    with pytest.raises(ValueError, match="merchant profile does not exist"):
        library.add_local_asset(
            {"file_path": str(image_path), "merchant_profile_id": "missing"}
        )


def _write_fake_video(tmp_path, name="final-1.mp4"):
    video_path = tmp_path / name
    video_path.write_bytes(b"fake-mp4-content")
    return video_path


def _work_draft(video_path, **overrides):
    values = {
        "task_id": "task-001",
        "version_index": 1,
        "title": "春季焕新案例",
        "video_path": str(video_path),
        "script": "这是一条视频文案。",
        "params": {"video_subject": "春季焕新案例", "video_count": 3},
    }
    values.update(overrides)
    return values


def test_local_work_persists_snapshot_and_filters_by_merchant(tmp_path):
    database_path = tmp_path / "library.db"
    library = LocalLibrary(database_path)
    merchant = library.create_merchant_profile(_draft())
    video_path = _write_fake_video(tmp_path)

    work = library.upsert_local_work(
        _work_draft(video_path, merchant_profile_id=merchant.id)
    )
    assert work.merchant_profile_id == merchant.id
    assert work.size_bytes == video_path.stat().st_size
    assert work.is_available is True

    reopened = LocalLibrary(database_path)
    loaded = reopened.get_local_work(work.id)
    assert loaded is not None
    assert loaded == work
    assert loaded.params == {"video_subject": "春季焕新案例", "video_count": 3}
    assert reopened.list_local_works(merchant_profile_id=merchant.id) == [work]
    assert reopened.list_local_works(merchant_profile_id="other") == []


def test_local_work_upsert_is_idempotent_per_task_version(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    video_path = _write_fake_video(tmp_path)

    first = library.upsert_local_work(_work_draft(video_path))
    updated = library.upsert_local_work(_work_draft(video_path, title="改名后的作品"))
    assert updated.id == first.id
    assert updated.created_at == first.created_at
    assert updated.title == "改名后的作品"
    assert len(library.list_local_works()) == 1

    second_video = _write_fake_video(tmp_path, "final-2.mp4")
    library.upsert_local_work(_work_draft(second_video, version_index=2))
    assert len(library.list_local_works()) == 2


def test_local_work_rejects_video_already_indexed_by_another_work(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    video_path = _write_fake_video(tmp_path)
    library.upsert_local_work(_work_draft(video_path))

    with pytest.raises(ValueError, match="already indexed"):
        library.upsert_local_work(
            _work_draft(video_path, task_id="task-002", version_index=2)
        )


def test_local_work_rejects_missing_file_and_unknown_merchant(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    video_path = _write_fake_video(tmp_path)

    with pytest.raises(ValueError, match="does not exist"):
        library.upsert_local_work(_work_draft(tmp_path / "missing.mp4"))
    with pytest.raises(ValueError, match="merchant profile does not exist"):
        library.upsert_local_work(
            _work_draft(video_path, merchant_profile_id="missing")
        )
    assert library.list_local_works() == []


def test_missing_work_file_is_marked_unavailable(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    video_path = _write_fake_video(tmp_path)
    work = library.upsert_local_work(_work_draft(video_path))

    video_path.unlink()
    refreshed = library.get_local_work(work.id)
    assert refreshed is not None
    assert refreshed.is_available is False


def test_removing_work_index_keeps_video_file(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    video_path = _write_fake_video(tmp_path)
    work = library.upsert_local_work(_work_draft(video_path))

    assert library.remove_local_work(work.id) is True
    assert library.remove_local_work(work.id) is False
    assert library.get_local_work(work.id) is None
    assert video_path.is_file()


def test_rename_local_work_updates_title_and_rejects_blank(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    video_path = _write_fake_video(tmp_path)
    work = library.upsert_local_work(_work_draft(video_path))

    renamed = library.rename_local_work(work.id, "  春季焕新精选  ")
    assert renamed is not None
    assert renamed.title == "春季焕新精选"
    assert renamed.updated_at >= work.updated_at
    assert renamed.script == work.script

    with pytest.raises(ValueError, match="must not be empty"):
        library.rename_local_work(work.id, "   ")
    assert library.rename_local_work("missing", "新标题") is None


def test_record_generated_works_keeps_only_successful_versions(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    merchant = library.create_merchant_profile(_draft())
    video_path = _write_fake_video(tmp_path, "final-2.mp4")

    works = record_generated_works(
        task_id="task-batch",
        params={
            "video_subject": "批量成片",
            "merchant_profile_id": merchant.id,
        },
        script="完整文案",
        video_terms=["汽车托运"],
        video_versions=[
            {"index": 1, "state": "failed", "video": None, "error": "boom"},
            {"index": 2, "state": "complete", "video": str(video_path)},
            {"index": 3, "state": "complete", "video": str(tmp_path / "missing.mp4")},
            {"index": 4, "state": "complete", "video": str(video_path)},
        ],
        library=library,
    )

    assert len(works) == 1
    work = works[0]
    assert work.version_index == 2
    assert work.task_id == "task-batch"
    assert work.merchant_profile_id == merchant.id
    assert work.title == "批量成片"
    assert work.script == "完整文案"
    assert work.params["video_script"] == "完整文案"
    assert work.params["video_terms"] == ["汽车托运"]


def test_record_generated_works_accepts_video_params_and_skips_empty_results(
    tmp_path, monkeypatch
):
    library_path = tmp_path / "library.db"
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(library_path))
    params = VideoParams(video_subject="主题", merchant_profile_id=None)

    # 没有可入库版本时不得打开客户端业务库。
    assert (
        record_generated_works(task_id="task-empty", params=params, video_versions=[])
        == []
    )
    assert not library_path.exists()

    video_path = _write_fake_video(tmp_path)
    works = record_generated_works(
        task_id="task-empty",
        params=params,
        script="文案",
        video_versions=[{"index": 1, "state": "complete", "video": str(video_path)}],
    )
    assert len(works) == 1
    assert works[0].params["video_subject"] == "主题"
    assert works[0].params["merchant_profile_id"] is None


def test_build_work_restore_params_returns_full_video_params(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    video_path = _write_fake_video(tmp_path)
    work = library.upsert_local_work(
        _work_draft(
            video_path,
            params={
                "video_subject": "主题",
                "video_count": 3,
                "industry_template": "renovation",
                "creation_style": "cinematic",
            },
        )
    )

    restored = build_work_restore_params(work)
    assert restored is not None
    assert restored["video_subject"] == "主题"
    assert restored["video_count"] == 3
    assert restored["video_script"] == "这是一条视频文案。"
    assert restored["industry_template"] == "renovation"
    assert restored["creation_style"] == "cinematic"


def test_build_work_restore_params_rejects_broken_snapshot(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    video_path = _write_fake_video(tmp_path)
    work = library.upsert_local_work(
        _work_draft(video_path, params={"video_count": "not-a-number"})
    )

    assert build_work_restore_params(work) is None


def test_import_local_folder_indexes_media_and_skips_duplicates(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    merchant = library.create_merchant_profile(_draft())
    media_root = tmp_path / "media"
    media_root.mkdir()
    (media_root / "clip.mp4").write_bytes(b"fake-mp4")
    (media_root / "photo.JPG").write_bytes(b"fake-jpg")
    (media_root / "notes.txt").write_text("x", encoding="utf-8")
    nested = media_root / "nested"
    nested.mkdir()
    (nested / "clip2.mp4").write_bytes(b"fake-mp4")

    results = import_local_folder(
        str(media_root),
        library=library,
        merchant_profile_id=merchant.id,
        tags="门店, 自拍",
        license_note="自有素材",
    )
    assert len(results["imported"]) == 3
    assert results["skipped"] == []
    assert results["unsupported"] == 1

    assets = library.list_local_assets(merchant_profile_id=merchant.id)
    assert len(assets) == 3
    assert all(asset.tags == ["门店", "自拍"] for asset in assets)

    # 重复导入只跳过，不产生重复索引。
    second = import_local_folder(str(media_root), library=library)
    assert second["imported"] == []
    assert len(second["skipped"]) == 3
    assert len(library.list_local_assets()) == 3


def test_import_local_folder_respects_non_recursive_and_missing_folder(tmp_path):
    library = LocalLibrary(tmp_path / "library.db")
    media_root = tmp_path / "media"
    media_root.mkdir()
    (media_root / "clip.mp4").write_bytes(b"fake-mp4")
    nested = media_root / "nested"
    nested.mkdir()
    (nested / "clip2.mp4").write_bytes(b"fake-mp4")

    results = import_local_folder(str(media_root), library=library, recursive=False)
    assert len(results["imported"]) == 1

    with pytest.raises(ValueError, match="folder does not exist"):
        import_local_folder(str(tmp_path / "missing"), library=library)
    with pytest.raises(ValueError, match="folder does not exist"):
        import_local_folder("", library=library)


def test_storage_dir_override_redirects_release_data_directory(tmp_path, monkeypatch):
    """发行版数据目录通过 INZIR_STORAGE_DIR 重定向，开发期默认不变。"""
    from app.utils import utils

    monkeypatch.setenv("INZIR_STORAGE_DIR", str(tmp_path / "user-data"))
    redirected = utils.storage_dir("tasks", create=True)
    assert str(tmp_path / "user-data" / "tasks") == redirected
    assert (tmp_path / "user-data" / "tasks").is_dir()

    monkeypatch.delenv("INZIR_STORAGE_DIR")
    assert utils.storage_dir().startswith(utils.root_dir())


def test_record_generated_works_prefers_generated_title(tmp_path):
    """P2 自动标题：任务产物带 social_metadata 时作品标题优先用它。"""
    library = LocalLibrary(tmp_path / "library.db")
    video_path = _write_fake_video(tmp_path)

    works = record_generated_works(
        task_id="task-metadata",
        params={"video_subject": "装修案例宣传"},
        script="脚本",
        video_versions=[
            {"index": 1, "state": "complete", "video": str(video_path)}
        ],
        library=library,
        social_metadata={
            "title": "装修避坑指南：这三处千万别省钱",
            "caption": "三分钟看完",
            "hashtags": ["装修", "避坑"],
        },
    )
    assert works[0].title == "装修避坑指南：这三处千万别省钱"
    assert works[0].params["social_metadata"]["hashtags"] == ["装修", "避坑"]

    # 元数据标题为空时回落到视频主题（video_path 唯一，需换一个文件）。
    video_path_2 = _write_fake_video(tmp_path, "final-fallback.mp4")
    works = record_generated_works(
        task_id="task-metadata-2",
        params={"video_subject": "装修案例宣传"},
        script="脚本",
        video_versions=[
            {"index": 1, "state": "complete", "video": str(video_path_2)}
        ],
        library=library,
        social_metadata={"title": "  ", "caption": "", "hashtags": []},
    )
    assert works[0].title == "装修案例宣传"
