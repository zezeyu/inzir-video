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
