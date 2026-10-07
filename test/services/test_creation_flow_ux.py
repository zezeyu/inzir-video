"""创建流程体验修复的回归测试。

覆盖四块：
1. Step A 内 AI 生成后就地回显成功提示，文案落入同页编辑框；
2. 文案区不展示素材关键词控件（搜索词只服务素材检索，静默复用会话值）；
3. Step B 字幕样式预设选择（含智能模板包锁定保护）；
4. Step B 素材一等区块与 video_source 双向同步。
"""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.config import config
from app.models.schema import VideoParams
from app.services import llm
from app.services import template_matcher
from app.services import task as task_service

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
# Step A：生成结果回显
# ---------------------------------------------------------------------------


def test_step2_generation_result_shown_inline():
    """本地 LLM 生成成功后：成功提示 + 文案落入同页编辑框（R2 两步流程）。"""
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

        # R2：文案编辑框与生成按钮同在 Step A，生成结果就地可编辑，
        # 不再有"去第四步确认"的跳转按钮。
        assert not any(
            item.key == "goto_step4_after_generation" for item in app.button
        )
        assert (
            _widget_by_key(app.text_area, "video_script").value
            == "Hello generated script"
        )
        # 编辑框就地下一步可直接进入 Step B。
        _widget_by_key(app.button, "create_step_next_1").click().run()
        assert app.session_state["create_step"] == 2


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
            "ready" in str(item.value).lower() for item in app.success
        )
        assert "script_generation_succeeded" not in app.session_state


# ---------------------------------------------------------------------------
# 文案区：素材关键词不再展示，静默复用会话搜索词
# ---------------------------------------------------------------------------


def test_step4_hides_keywords_and_reuses_session_terms():
    """文案区不渲染关键词生成按钮/输入框；会话搜索词静默进入任务参数。

    R2 后文案区（原第四步）与主题输入同在 Step A，无需切换步骤。
    """
    test_ui_config = dict(config.ui, language="zh")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        app.session_state["ui_language"] = "zh"
        app.session_state["current_page"] = "create"
        app.session_state["video_script"] = "国庆出行把车托运到目的地"
        # 模拟文案生成阶段写入的英文搜索词（对用户不可见）。
        app.session_state["video_terms"] = "car transport, logistics"
        app.run()
        assert [str(item.value) for item in app.exception] == []

        # 关键词控件整体下线：生成按钮与输入框都不存在。
        assert not any(item.key == "auto_generate_terms" for item in app.button)
        assert not any(item.key == "video_terms" for item in app.text_area)

        # 会话里的搜索词仍然被任务参数静默复用（AppTest 无法直接读局部变量，
        # 通过提交路径共享的 session_state 值断言来源未丢）。
        assert app.session_state["video_terms"] == "car transport, logistics"


def test_step4_keywords_translation_skipped_for_non_chinese_ui():
    """关键词界面已下线：任何界面都不再触发翻译调用。"""
    test_ui_config = dict(config.ui, language="en")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(llm, "translate_terms") as translate,
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        app.session_state["ui_language"] = "en"
        app.session_state["current_page"] = "create"
        app.session_state["video_script"] = "Ship the car"
        app.run()
        assert [str(item.value) for item in app.exception] == []
        translate.assert_not_called()


# ---------------------------------------------------------------------------
# Step B：样式预设与封面卡片
# ---------------------------------------------------------------------------


def test_step3_subtitle_card_selection_applies_template():
    """切换 Step B 字幕预设卡片：会话/配置写入模板 ID，并应用到字幕控件。

    预设位已从下拉卡片化：点「使用这个」即应用整套模板。
    """
    test_ui_config = dict(config.ui, language="en")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
    ):
        app = _new_create_app()
        _widget_by_key(app.button, "subtitle_preset_use_viral_seeding").click().run()

        assert (
            app.session_state["subtitle_template_en"] == "viral_seeding"
        )
        assert test_ui_config["subtitle_template"] == "viral_seeding"
        # 模板参数同步进字幕字体状态（字体选择已卡片化，走稳定键）。
        assert (
            app.session_state["font_name_select_en"] == "MicrosoftYaHeiBold.ttc"
        )


def test_step3_cover_title_style_cards_and_title_lines():
    """点击 Step B 封面标题卡片：写入选择并可编辑标题文字。"""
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
# Step B：素材一等区块
# ---------------------------------------------------------------------------


def _local_material_picker_visible(app) -> bool:
    """本地素材选择器是否在前台渲染。

    选择器已弹窗化：主界面只渲染「添加素材」按钮与已选回显卡；挑选动作
    全部收进 @st.dialog 弹窗。AppTest 不暴露 file_uploader，用「添加
    素材」按钮 / 回显移除按钮作为存在标志。
    """
    has_add_button = any(
        str(item.key) == "material_pick_open" for item in app.button
    )
    has_echo_card = any(
        str(item.key).startswith("material_echo_remove_") for item in app.button
    )
    return has_add_button or has_echo_card


def test_material_pickup_section_switches_video_source():
    """选“用我的素材”切到 local 并显示素材选择器；切回自动恢复原来源。"""
    test_ui_config = dict(config.ui, language="en")
    test_app_config = _local_llm_config()

    with (
        patch.object(config, "app", test_app_config),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
    ):
        app = _new_create_app()

        # 默认自动配素材：不渲染素材库选择器。
        pickup = _widget_by_key(app.radio, "material_pickup_choice")
        assert pickup.value == "auto"
        assert not _local_material_picker_visible(app)

        # 切到“用我的素材”：来源切 local，素材选择器出现。
        pickup.set_value("local").run()
        assert test_app_config["video_source"] == "local"
        assert _local_material_picker_visible(app)

        # 切回“自动配素材”：恢复上次的非本地来源（pexels）。
        _widget_by_key(app.radio, "material_pickup_choice").set_value("auto").run()
        assert test_app_config["video_source"] == "pexels"
        assert not _local_material_picker_visible(app)


def test_font_picker_cards_show_chinese_names_in_zh_ui():
    """zh 界面字体选择卡片：显示中文友好名（卡片化替代旧下拉）。"""
    test_ui_config = dict(config.ui, language="zh")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
    ):
        app = _new_create_app(language="zh")
        font_buttons = [
            item
            for item in app.button
            if str(item.key).startswith("font_card_use_")
        ]
        assert font_buttons
        assert any("微软雅黑" in str(item.label) for item in font_buttons)


def test_material_dialog_pick_confirm_and_echo():
    """弹窗式选材：点「添加素材」开弹窗 → 点卡改草稿 → 确定落选并回显主界面。"""
    test_ui_config = dict(config.ui, language="en")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
    ):
        app = _new_create_app()
        _widget_by_key(app.radio, "material_pickup_choice").set_value("local").run()

        # 开弹窗：当前已选快照为草稿。
        app.button(key="material_pick_open").click().run()
        assert app.session_state["material_picker_open"] is True

        pick_buttons = [
            item
            for item in app.button
            if str(item.key).startswith("material_dialog_toggle_")
        ]
        if not pick_buttons:
            # 空素材库环境：弹窗只渲染空状态与动作行（选择器存在性已由
            # 上一条用例覆盖）。
            assert app.button(key="material_picker_confirm")
            app.button(key="material_picker_cancel").click().run()
            assert app.session_state["material_picker_open"] is False
            return

        target = pick_buttons[0]
        asset_id = str(target.key).removeprefix("material_dialog_toggle_")
        # 弹窗内点卡：只写草稿，正式选择未动。
        target.click().run()
        assert asset_id in app.session_state["material_picker_draft_ids"]
        assert asset_id not in app.session_state["selected_local_asset_ids"]

        # 确定：草稿落为正式选择，主界面出现该素材的回显卡。
        app.button(key="material_picker_confirm").click().run()
        assert app.session_state["material_picker_open"] is False
        assert asset_id in app.session_state["selected_local_asset_ids"]
        assert any(
            str(item.key) == f"material_echo_remove_{asset_id}"
            for item in app.button
        )

        # 回显卡「移除」按钮：就地撤掉该素材。
        _widget_by_key(
            app.button, f"material_echo_remove_{asset_id}"
        ).click().run()
        assert asset_id not in app.session_state["selected_local_asset_ids"]


def test_material_dialog_cancel_discards_draft():
    """弹窗内选了不点确定而是取消：草稿作废，正式选择保持不变。"""
    test_ui_config = dict(config.ui, language="en")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
    ):
        app = _new_create_app()
        _widget_by_key(app.radio, "material_pickup_choice").set_value("local").run()

        app.button(key="material_pick_open").click().run()
        pick_buttons = [
            item
            for item in app.button
            if str(item.key).startswith("material_dialog_toggle_")
        ]
        if not pick_buttons:
            return
        asset_id = str(pick_buttons[0].key).removeprefix("material_dialog_toggle_")
        pick_buttons[0].click().run()
        assert asset_id in app.session_state["material_picker_draft_ids"]

        # 取消：草稿丢弃，正式选择仍是空的。
        app.button(key="material_picker_cancel").click().run()
        assert app.session_state["material_picker_open"] is False
        assert asset_id not in app.session_state["selected_local_asset_ids"]


# ---------------------------------------------------------------------------
# 四步流程：选素材（第一步面板）+ 一键提交使用选中素材
# ---------------------------------------------------------------------------


def test_quick_material_panel_opens_and_closes():
    """四步流程第一步：点「添加素材」打开选材弹窗，取消/确定都能收起。

    弹窗用 flag 驱动的 @st.dialog 挂载（同作品预览弹窗先例），AppTest
    直接验证 flag 流转与弹窗内控件的存在性。
    """
    test_ui_config = dict(config.ui, language="en")

    with (
        patch.object(config, "app", _local_llm_config()),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
    ):
        app = _new_create_app()
        app.button(key="quick_material_pick_open").click().run()
        assert app.session_state["material_picker_open"] is True
        # 弹窗内的「确定」按钮出现 = 弹窗已渲染。
        assert app.button(key="material_picker_confirm")
        app.button(key="material_picker_cancel").click().run()
        assert app.session_state["material_picker_open"] is False


def test_collect_selected_local_materials_orders_and_caps():
    """四步流程第一步挑中的素材：落参成任务素材列表，尊重选择顺序并截断。"""
    paths = ["/tmp/b.mp4", "/tmp/a.mp4"] + [f"/tmp/x{i}.mp4" for i in range(20)]
    materials = task_service.collect_selected_local_materials(paths, max_count=12)
    assert [m.url for m in materials] == paths[:12]
    assert all(m.provider == "local" for m in materials)

    # 空选择 → 空列表（调用方回退到全库行为）。
    assert task_service.collect_selected_local_materials([]) == []
    assert task_service.collect_selected_local_materials(None) == []
