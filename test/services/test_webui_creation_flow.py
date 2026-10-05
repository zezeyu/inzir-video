from pathlib import Path
from unittest.mock import patch

from PIL import Image
from streamlit.testing.v1 import AppTest

from app.config import config
from app.models.local_library import LocalAssetDraft
from app.services import industry_inference
from app.services.demo_content import get_demo_content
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


def test_five_step_flow_applies_presets_without_overwriting_manual_changes(tmp_path, monkeypatch):
    # 档案库必须隔离：不设 env 时 LocalLibrary 落到开发者真实 storage。
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(tmp_path / "library.db"))
    # 建一个装修档案并选中：行业推断的输入是「已选商家档案」，无档案时
    # 走 general 是正确行为（2026-10-01 推理审查明确）。
    from app.services.local_library import LocalLibrary

    renovation_profile = LocalLibrary(
        tmp_path / "library.db"
    ).create_merchant_profile(
        {
            "name": "安居旧房改造工作室",
            "industry": "装修装饰",
            "main_business": "旧房翻新、厨卫改造",
        }
    )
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
        patch.object(
            industry_inference,
            "classify_industry",
            return_value="renovation",
        ),
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        app.session_state["ui_language"] = "en"
        app.session_state["current_page"] = "create"
        app.session_state["selected_merchant_profile_id"] = renovation_profile.id
        app.run()
        assert [str(item.value) for item in app.exception] == []

        # 行业方向由商家档案自动推断（不再手动选择），推荐文案要求自动应用。
        assert app.session_state["industry_template"] == "renovation"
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
        app.session_state["current_page"] = "create"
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
        app.session_state["current_page"] = "create"
        app.run()
        _widget_by_key(app.button, "open_material_center_button").click().run()

    assert [str(item.value) for item in app.exception] == []
    assert any(item.value == "Store Front" for item in app.markdown)
    remove_button = next(
        item
        for item in app.button
        if str(getattr(item, "key", "")).startswith("remove_asset_")
    )
    # 移除按钮直接可点：不再要求勾选"只移除记录"确认。
    assert not remove_button.disabled


def test_load_demo_content_fills_subject_script_and_terms(tmp_path, monkeypatch):
    """首次进入可用演示内容填充表单，避免空白起步。"""
    # 档案库必须隔离：不设 env 时 LocalLibrary 落到开发者真实 storage。
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(tmp_path / "library.db"))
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

        _widget_by_key(app.button, "load_demo_content_button").click().run()
        assert [str(item.value) for item in app.exception] == []
        demo = get_demo_content("general")
        assert _widget_by_key(app.text_area, "video_subject").value == demo.subject
        assert _widget_by_key(app.text_area, "video_script").value == demo.script
        # 关键词控件已下线：演示搜索词只写入会话，供任务管线静默复用。
        assert app.session_state["video_terms"] == ", ".join(demo.search_terms)


def test_output_templates_apply_subtitle_and_voice_settings():
    """字幕样式与配音风格模板会映射到现有专业控件。"""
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
            return_value=[
                "en-US-JennyNeural-Female",
                "zh-CN-XiaoxiaoNeural-Female",
                "zh-CN-YunjianNeural-Male",
            ],
        ),
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        app.session_state["ui_language"] = "en"
        app.session_state["current_page"] = "create"
        app.run()
        assert [str(item.value) for item in app.exception] == []

        # R2 后字幕预设下拉是模板状态的唯一入口（第三步卡片已移除）。
        _widget_by_key(app.selectbox, "subtitle_preset_select").set_value(
            "viral_seeding"
        ).run()
        assert [str(item.value) for item in app.exception] == []
        assert _widget_by_key(app.slider, "font_size_slider").value == 54
        assert (
            _widget_by_key(app.selectbox, "subtitle_position_select").value
            == "two_thirds_bottom"
        )
        assert (
            _widget_by_key(app.selectbox, "subtitle_animation_select").value
            == "pop_spring"
        )

        _widget_by_key(app.selectbox, "voice_template").set_value("calm_boss").run()
        assert [str(item.value) for item in app.exception] == []
        assert _widget_by_key(app.selectbox, "voice_rate_select").value == 0.9
        assert _widget_by_key(app.selectbox, "voice_volume_select").value == 1.0
