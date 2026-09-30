from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.config import config
from app.models.schema import VideoParams
from app.services import voice
from app.services.local_library import LocalLibrary, record_generated_works

ROOT_DIR = Path(__file__).parent.parent.parent
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"


def _widget_by_key(elements, key):
    return next(
        item
        for item in elements
        if str(getattr(item, "key", "")) == key
        or str(getattr(item, "key", "")).startswith(f"{key}_")
    )


def test_works_library_dialog_supports_preview_download_and_regenerate(
    tmp_path, monkeypatch
):
    """作品库对话框展示可查询作品，并把保存的参数交回创建页。"""
    database_path = tmp_path / "library.db"
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(database_path))
    library = LocalLibrary(database_path)
    merchant = library.create_merchant_profile({"name": "江城汽车托运"})
    video_path = tmp_path / "final-1.mp4"
    video_path.write_bytes(b"fake-mp4-content")
    work_params = VideoParams(
        video_subject="春季焕新",
        video_script="这是一条视频文案。",
        merchant_profile_id=merchant.id,
        industry_template="renovation",
        creation_style="cinematic",
    )
    works = record_generated_works(
        task_id="works-app-task",
        params=work_params,
        script="这是一条视频文案。",
        video_versions=[
            {"index": 1, "state": "complete", "video": str(video_path)},
        ],
        library=library,
    )
    assert len(works) == 1

    test_app_config = dict(
        config.app,
        video_source="pexels",
        match_materials_to_script=False,
    )
    test_ui_config = dict(
        config.ui,
        language="en",
        voice_mode="tts",
        tts_server="azure-tts-v1",
        voice_name="en-US-JennyNeural-Female",
    )

    with (
        patch.object(config, "app", test_app_config),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(
            voice,
            "get_all_azure_voices",
            return_value=["en-US-JennyNeural-Female"],
        ),
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        app.session_state["ui_language"] = "en"
        app.session_state["current_page"] = "create"
        app.run()
        assert [str(item.value) for item in app.exception] == []

        _widget_by_key(app.button, "open_works_library_button").click().run()
        assert [str(item.value) for item in app.exception] == []
        rendered_text = "\n".join(
            str(getattr(item, "value", ""))
            for item in list(app.markdown) + list(app.caption)
        )
        assert "春季焕新" in rendered_text
        assert "江城汽车托运" in rendered_text

        # 封面点开预览弹窗（透明播放按钮）；假 mp4 触发媒体兜底提示但不崩页。
        _widget_by_key(app.button, "cover_preview").click().run()
        assert [str(item.value) for item in app.exception] == []
        assert app.session_state["work_preview_dialog_open"] is True
        preview_texts = "\n".join(
            str(getattr(item, "value", ""))
            for item in list(app.markdown) + list(app.caption) + list(app.warning)
        )
        assert "春季焕新" in preview_texts
        # 弹窗内不再提供「取消」按钮（2026-09-30：只保留标题栏右上角 X 关闭）。
        assert all(
            str(getattr(item, "key", "")) != "work_preview_close_button"
            for item in app.button
        )
        # 右上角 X 关闭 = on_dismiss 清状态：再跑一轮必须整页收掉弹窗，
        # 不允许残留空弹窗，也不允许误报"成片文件已丢失"。
        app.session_state["work_preview_dialog_open"] = False
        app.session_state["work_preview_target_id"] = ""
        app.run()
        assert [str(item.value) for item in app.exception] == []
        assert app.session_state["work_preview_dialog_open"] is False
        assert list(app.warning) == []
        # 空目标仍标记弹窗打开（X 关闭瞬间弹窗 fragment 再跑一次的场景）：
        # 静默收掉状态，同样不许误报"成片文件已丢失"。
        app.session_state["work_preview_dialog_open"] = True
        app.session_state["work_preview_target_id"] = ""
        app.run()
        assert [str(item.value) for item in app.exception] == []
        assert list(app.warning) == []
        assert app.session_state["work_preview_dialog_open"] is False

        # 「最近一周」筛选：created_at 是 UTC 带时区时间，回归 naive/aware
        # 比较崩溃（点一下整页数据消失）。
        _widget_by_key(app.segmented_control, "works_library_scope").set_value(
            "week"
        ).run()
        assert [str(item.value) for item in app.exception] == []
        week_text = "\n".join(
            str(getattr(item, "value", ""))
            for item in list(app.markdown) + list(app.caption)
        )
        assert "春季焕新" in week_text
        _widget_by_key(app.segmented_control, "works_library_scope").set_value(
            "all"
        ).run()

        # 改名：独立弹窗保存后回到作品库并立即展示新标题。
        _widget_by_key(app.button, "rename_work").click().run()
        assert [str(item.value) for item in app.exception] == []
        _widget_by_key(app.text_input, "work_rename_title_input").set_value(
            "改名后的作品"
        ).run()
        _widget_by_key(app.button, "work_rename_save_button").click().run()
        assert [str(item.value) for item in app.exception] == []
        renamed = library.get_local_work(works[0].id)
        assert renamed is not None
        assert renamed.title == "改名后的作品"
        renamed_text = "\n".join(
            str(getattr(item, "value", ""))
            for item in list(app.markdown) + list(app.caption)
        )
        assert "改名后的作品" in renamed_text

        _widget_by_key(app.button, "regenerate_work").click().run()
        assert [str(item.value) for item in app.exception] == []
        assert app.session_state["video_subject"] == "春季焕新"
        assert app.session_state["video_script"] == "这是一条视频文案。"
        assert app.session_state["selected_merchant_profile_id"] == merchant.id
        assert app.session_state["creation_style"] == "cinematic"


def test_work_remove_button_needs_no_confirm_checkbox(tmp_path, monkeypatch):
    """「从作品库移除」直接可点（确认勾选框已删除），点击即移除索引。"""
    database_path = tmp_path / "library.db"
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(database_path))
    library = LocalLibrary(database_path)
    video_path = tmp_path / "final-1.mp4"
    video_path.write_bytes(b"fake-mp4-content")
    works = record_generated_works(
        task_id="works-remove-task",
        params=VideoParams(video_subject="待移除作品", video_script="文案。"),
        script="文案。",
        video_versions=[{"index": 1, "state": "complete", "video": str(video_path)}],
        library=library,
    )
    assert len(works) == 1

    test_ui_config = dict(
        config.ui,
        language="en",
        voice_mode="tts",
        tts_server="azure-tts-v1",
        voice_name="en-US-JennyNeural-Female",
    )
    with (
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(
            voice,
            "get_all_azure_voices",
            return_value=["en-US-JennyNeural-Female"],
        ),
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        app.session_state["ui_language"] = "en"
        app.session_state["current_page"] = "create"
        app.run()
        _widget_by_key(app.button, "open_works_library_button").click().run()
        assert [str(item.value) for item in app.exception] == []

        # 确认勾选框已不存在，移除按钮默认可点。
        confirm_boxes = [
            item
            for item in app.checkbox
            if str(getattr(item, "key", "")).startswith("confirm_remove_work")
        ]
        assert confirm_boxes == []
        remove_button = _widget_by_key(app.button, "remove_work")
        assert remove_button.disabled is False

        remove_button.click().run()
        assert [str(item.value) for item in app.exception] == []
        assert library.list_local_works() == []
