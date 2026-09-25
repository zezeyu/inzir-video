from pathlib import Path
from unittest.mock import patch

from PIL import Image
from streamlit.testing.v1 import AppTest

from app.config import config
from app.models.local_library import LocalAssetDraft
from app.services.local_library import LocalLibrary
from app.services import voice


ROOT_DIR = Path(__file__).parent.parent.parent
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"


def _widget_by_key(elements, key):
    return next(
        item
        for item in elements
        if str(getattr(item, "key", "")) == key
        or str(getattr(item, "key", "")).startswith(f"{key}_")
    )


def test_five_step_flow_applies_presets_without_overwriting_manual_changes():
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
        app.run()
        assert [str(item.value) for item in app.exception] == []

        _widget_by_key(app.radio, "industry_template").set_value("renovation").run()
        assert "改造前后对比" in _widget_by_key(
            app.text_area, "video_script_prompt"
        ).value

        _widget_by_key(app.radio, "creation_style").set_value("cinematic").run()
        assert _widget_by_key(
            app.selectbox, "video_transition_mode_select"
        ).value == "ZoomIn"
        assert _widget_by_key(
            app.selectbox, "video_aspect_for_pexels"
        ).value == "16:9"
        assert _widget_by_key(
            app.selectbox, "video_clip_duration_select"
        ).value == 5

        _widget_by_key(app.selectbox, "video_clip_duration_select").set_value(7).run()
        app.run()
        assert _widget_by_key(
            app.selectbox, "video_clip_duration_select"
        ).value == 7


def test_merchant_profile_can_be_saved_from_beginner_flow(tmp_path, monkeypatch):
    database_path = tmp_path / "library.db"
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(database_path))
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
        app.run()
        assert [str(item.value) for item in app.exception] == []

        _widget_by_key(app.text_input, "merchant_profile_name_new").set_value(
            "Jiangcheng Auto Transport"
        )
        _widget_by_key(app.text_input, "merchant_profile_industry_new").set_value(
            "Auto Transport"
        )
        _widget_by_key(app.text_input, "merchant_profile_city_new").set_value("Wuhan")
        _widget_by_key(app.text_area, "merchant_profile_business_new").set_value(
            "Nationwide vehicle delivery"
        )
        _widget_by_key(app.text_area, "merchant_profile_points_new").set_value(
            "Insured\nDoor-to-door"
        )
        _widget_by_key(app.button, "merchant_profile_save_new").click().run()

    assert [str(item.value) for item in app.exception] == []
    profiles = LocalLibrary(database_path).list_merchant_profiles()
    assert len(profiles) == 1
    assert profiles[0].name == "Jiangcheng Auto Transport"
    assert profiles[0].selling_points == ["Insured", "Door-to-door"]


def test_material_center_opens_and_renders_indexed_asset(tmp_path, monkeypatch):
    database_path = tmp_path / "library.db"
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(database_path))
    image_path = tmp_path / "store-front.png"
    Image.new("RGB", (8, 8), "white").save(image_path)
    LocalLibrary(database_path).add_local_asset(
        LocalAssetDraft(
            name="Store Front",
            file_path=str(image_path),
            tags=["store", "exterior"],
            license_note="Self-shot commercial material",
        )
    )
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
        app.run()
        _widget_by_key(app.button, "open_material_center_button").click().run()

    assert [str(item.value) for item in app.exception] == []
    assert any(item.value == "Store Front" for item in app.markdown)
    remove_button = next(
        item
        for item in app.button
        if str(getattr(item, "key", "")).startswith("remove_asset_")
    )
    assert remove_button.disabled
