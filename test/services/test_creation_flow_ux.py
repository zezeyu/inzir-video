"""第十八批：创建流程体验修复的回归测试。

覆盖四块：
1. 第二步 AI 生成后就地回显结果卡片 + 跳转第四步；
2. 第四步关键词生成成功提示与中文释义（zh 界面）；
3. 第三步字幕模板/封面标题样式卡片选择（含智能模板包锁定保护）；
4. 第五步素材一等区块与 video_source 双向同步。
"""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.config import config
from app.models.schema import VideoParams
from app.services import llm
from app.services import template_matcher

ROOT_DIR = Path(__file__).parent.parent.parent
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"


def _widget_by_key(elements, key):
    return next(
        item
        for item in elements
        if str(getattr(item, "key", "")) == key
        or str(getattr(item, "key", "")).startswith(f"{key}_")
    )


def _new_create_app(language="en"):
    app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
    app.session_state["ui_language"] = language
    app.session_state["current_page"] = "create"
    app.run()
    assert [str(item.value) for item in app.exception] == []
    return app


def _local_llm_config():
    return dict(
        config.app,
        llm_provider="openai",
        script_generation_backend="local",
        video_source="pexels",
    )


# ---------------------------------------------------------------------------
# llm.translate_terms 单元测试
# ---------------------------------------------------------------------------


def test_translate_terms_parses_json_array():
    with patch.object(
        llm,
        "_generate_response",
        return_value='["汽车托运", "物流运输"]',
    ):
        assert llm.translate_terms(["car transport", "logistics"]) == [
            "汽车托运",
            "物流运输",
        ]


def test_translate_terms_degrades_on_error():
    with patch.object(llm, "_generate_response", return_value="Error: bad key"):
        assert llm.translate_terms(["car transport"]) == []
    with patch.object(llm, "_generate_response", return_value="not json"):
        assert llm.translate_terms(["car transport"]) == []
    with patch.object(
        llm, "_generate_response", return_value='["只有一个"]'
    ):
        # 数量与输入不一致时视为失败，宁缺毋滥。
        assert llm.translate_terms(["a", "b"]) == []
    assert llm.translate_terms([]) == []


# ---------------------------------------------------------------------------
# 第二步：生成结果回显
# ---------------------------------------------------------------------------


def test_step2_generation_result_shown_inline():
    """本地 LLM 生成成功后：成功提示 + 结果卡片 + 跳转第四步按钮。"""
    test_ui_config = dict(config.ui, language="en")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(llm, "generate_script", return_value="Hello generated script"),
        patch.object(llm, "generate_terms", return_value=["car shipping"]),
    ):
        app = _new_create_app()
        _widget_by_key(app.text_area, "video_subject").set_value(
            "Car shipping promo"
        ).run()
        _widget_by_key(app.button, "auto_generate_script").click().run()

        assert any(
            "ready" in str(item.value).lower() for item in app.success
        ), [str(item.value) for item in app.success]
        assert app.session_state["video_script"] == "Hello generated script"
        assert app.session_state["video_terms"] == "car shipping"

        goto_button = _widget_by_key(app.button, "goto_step4_after_generation")
        assert goto_button is not None
        goto_button.click().run()
        assert app.session_state["create_step"] == 4
        assert (
            _widget_by_key(app.text_area, "video_script").value
            == "Hello generated script"
        )


def test_step2_generation_error_does_not_show_result_card():
    """生成失败时不出现成功回显，只显示错误。"""
    test_ui_config = dict(config.ui, language="en")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(llm, "generate_script", return_value="Error: no key"),
    ):
        app = _new_create_app()
        _widget_by_key(app.text_area, "video_subject").set_value(
            "Car shipping promo"
        ).run()
        _widget_by_key(app.button, "auto_generate_script").click().run()

        assert not any(
            item.key == "goto_step4_after_generation" for item in app.button
        )
        assert "script_generation_succeeded" not in app.session_state


# ---------------------------------------------------------------------------
# 第四步：关键词中文释义
# ---------------------------------------------------------------------------


def test_step4_keywords_show_chinese_translation():
    """zh 界面重新生成关键词后展示中文释义。"""
    test_ui_config = dict(config.ui, language="zh")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(
            llm, "generate_terms", return_value=["car transport", "logistics"]
        ),
        patch.object(
            llm,
            "translate_terms",
            return_value=["汽车托运", "物流运输"],
        ),
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        app.session_state["ui_language"] = "zh"
        app.session_state["current_page"] = "create"
        app.session_state["create_step"] = 4
        app.session_state["video_script"] = "国庆出行把车托运到目的地"
        app.run()
        assert [str(item.value) for item in app.exception] == []

        _widget_by_key(app.button, "auto_generate_terms").click().run()
        assert app.session_state["video_terms"] == "car transport, logistics"
        assert app.session_state["video_terms_translation"] == ["汽车托运", "物流运输"]
        # 中文释义以 caption 呈现在关键词输入框下方。
        assert any(
            "汽车托运" in str(item.value) for item in app.caption
        ), [str(item.value) for item in app.caption]


def test_step4_keywords_translation_skipped_for_non_chinese_ui():
    """非中文界面不做翻译调用（释义只面向中文用户）。"""
    test_ui_config = dict(config.ui, language="en")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(llm, "generate_terms", return_value=["car transport"]),
        patch.object(llm, "translate_terms", return_value=["汽车托运"]) as translate,
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        app.session_state["ui_language"] = "en"
        app.session_state["current_page"] = "create"
        app.session_state["create_step"] = 4
        app.session_state["video_script"] = "Ship the car"
        app.run()
        assert [str(item.value) for item in app.exception] == []

        _widget_by_key(app.button, "auto_generate_terms").click().run()
        translate.assert_not_called()
        # AppTest 的 session_state 代理不支持 .get()，直接按键断言空列表。
        assert list(app.session_state["video_terms_translation"]) == []


# ---------------------------------------------------------------------------
# 第三步：样式卡片
# ---------------------------------------------------------------------------


def test_step3_subtitle_card_selection_applies_template():
    """点击字幕卡片：会话/配置写入模板 ID，并应用到第五步字幕控件。"""
    test_ui_config = dict(config.ui, language="en")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
    ):
        app = _new_create_app()
        assert any(
            item.key == "subtitle_card_viral_seeding" for item in app.button
        )
        _widget_by_key(app.button, "subtitle_card_viral_seeding").click().run()

        assert (
            app.session_state["subtitle_template_en"] == "viral_seeding"
        )
        assert test_ui_config["subtitle_template"] == "viral_seeding"
        # 模板参数同步进第五步字体控件。
        assert (
            _widget_by_key(app.selectbox, "font_name_select").value
            == "MicrosoftYaHeiBold.ttc"
        )


def test_step3_cover_title_style_cards_and_title_lines():
    """点击封面标题卡片：写入选择并可编辑标题文字。"""
    test_ui_config = dict(config.ui, language="en")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
    ):
        app = _new_create_app()
        # 默认智能匹配：不出现标题文字输入框。
        assert not any(
            item.key == "cover_title_lines_input" for item in app.text_area
        )
        _widget_by_key(app.button, "cover_card_hot_red").click().run()

        assert app.session_state["cover_title_style"] == "hot_red"
        assert test_ui_config["cover_title_style"] == "hot_red"
        lines_input = _widget_by_key(app.text_area, "cover_title_lines_input")
        assert lines_input is not None


def test_apply_package_respects_cover_title_lock():
    """用户显式选过封面标题后，智能模板包不得覆盖。"""
    params = VideoParams(video_subject="x")
    params.cover_title_locked = True
    params.title_style = ""
    template_matcher.apply_package(
        params,
        {
            "category": "quote",
            "subtitle_template": "classic",
            "voice_template": "friendly_owner",
            "title_style": "red_ribbon",
            "title_lines": ["促销报价"],
        },
    )
    assert params.title_style == ""
    assert params.title_lines is None

    # 未锁定时保持原有自动行为。
    params_unlocked = VideoParams(video_subject="x")
    template_matcher.apply_package(
        params_unlocked,
        {
            "category": "quote",
            "subtitle_template": "classic",
            "voice_template": "friendly_owner",
            "title_style": "red_ribbon",
            "title_lines": ["促销报价"],
        },
    )
    assert params_unlocked.title_style == "hot_red"


# ---------------------------------------------------------------------------
# 第五步：素材一等区块
# ---------------------------------------------------------------------------


def test_material_pickup_section_switches_video_source():
    """选“用我的素材”切到 local 并显示上传控件；切回自动恢复原来源。"""
    test_ui_config = dict(config.ui, language="en")
    test_app_config = _local_llm_config()

    with (
        patch.object(config, "app", test_app_config),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
    ):
        app = _new_create_app()

        # 默认自动配素材：不渲染素材库选择器（AppTest 不暴露 file_uploader，
        # 用素材库 multiselect 作为本地选择器的存在性标志）。
        pickup = _widget_by_key(app.radio, "material_pickup_choice")
        assert pickup.value == "auto"
        assert not any(
            item.key == "local_library_asset_selector" for item in app.multiselect
        )

        # 切到“用我的素材”：来源切 local，素材库/上传控件出现。
        pickup.set_value("local").run()
        assert test_app_config["video_source"] == "local"
        assert any(
            item.key == "local_library_asset_selector" for item in app.multiselect
        )

        # 切回“自动配素材”：恢复上次的非本地来源（pexels）。
        _widget_by_key(app.radio, "material_pickup_choice").set_value("auto").run()
        assert test_app_config["video_source"] == "pexels"
        assert not any(
            item.key == "local_library_asset_selector" for item in app.multiselect
        )


def test_font_selectbox_shows_chinese_names_in_zh_ui():
    """zh 界面字体下拉显示中文友好名，而非英文字体文件名。"""
    test_ui_config = dict(config.ui, language="zh")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
    ):
        app = _new_create_app(language="zh")
        font_select = _widget_by_key(app.selectbox, "font_name_select")
        assert any("微软雅黑" in str(option) for option in font_select.options)
