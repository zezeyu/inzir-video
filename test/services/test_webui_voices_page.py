from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.config import config
from app.services import voice


ROOT_DIR = Path(__file__).parent.parent.parent
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"

AZURE_TEST_VOICES = [
    "en-US-JennyNeural-Female",
    "en-US-GuyNeural-Male",
    "zh-CN-XiaoxiaoNeural-Female",
]


def _widget_by_key(elements, key):
    return next(
        item
        for item in elements
        if str(getattr(item, "key", "")) == key
        or str(getattr(item, "key", "")).startswith(f"{key}_")
    )


def _new_voices_app(page="voices", language="en"):
    app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
    app.session_state["ui_language"] = language
    app.session_state["current_page"] = page
    app.run()
    assert [str(item.value) for item in app.exception] == []
    return app


def _voices_page_config(extra=None):
    test_ui_config = dict(
        config.ui,
        language="en",
        voice_mode="tts",
        tts_server="azure-tts-v1",
        voice_name="",
    )
    if extra:
        test_ui_config.update(extra)
    return test_ui_config


def test_voices_page_renders_cards_and_sidebar_entry():
    """音色选择页渲染卡片与侧边栏入口，且不抛异常。"""
    test_ui_config = _voices_page_config(
        {"voice_name": "en-US-JennyNeural-Female"}
    )
    with (
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(
            voice, "get_all_azure_voices", return_value=list(AZURE_TEST_VOICES)
        ),
    ):
        app = _new_voices_app()

        sidebar_keys = {str(item.key) for item in app.button}
        assert "nav_voices_button" in sidebar_keys

        # 语言筛选默认跟随界面语言（en → en-US），只显示英文音色卡片。
        assert _widget_by_key(
            app.selectbox, "voices_page_locale_azure-tts-v1"
        ).value == "en-US"
        use_buttons = [
            item
            for item in app.button
            if str(item.key).startswith("voices_page_use_")
        ]
        assert [str(item.key) for item in use_buttons] == [
            "voices_page_use_en-US-JennyNeural-Female",
            "voices_page_use_en-US-GuyNeural-Male",
        ]
        # 已选音色的按钮呈选中态（禁用），其余可点击。
        assert use_buttons[0].disabled is True
        assert use_buttons[1].disabled is False


def test_selecting_a_voice_updates_global_default_and_create_flow():
    """在音色选择页选中音色后，全局配置与「做视频」第五步下拉框同步。"""
    test_ui_config = _voices_page_config()
    with (
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(
            voice, "get_all_azure_voices", return_value=list(AZURE_TEST_VOICES)
        ),
    ):
        app = _new_voices_app()

        _widget_by_key(
            app.button, "voices_page_use_en-US-GuyNeural-Male"
        ).click()
        app.run()
        assert [str(item.value) for item in app.exception] == []

        # 全局配置被更新：视频生成流程未主动选择时即采用这份默认音色。
        assert test_ui_config["voice_name"] == "en-US-GuyNeural-Male"

        # 创作第五步的音色下拉框会话状态被同步，切回「做视频」即读到同一音色。
        assert (
            app.session_state["speech_synthesis_select_azure-tts-v1_en"]
            == "en-US-GuyNeural-Male"
        )

        app.session_state["current_page"] = "create"
        app.run()
        assert [str(item.value) for item in app.exception] == []
        assert (
            _widget_by_key(
                app.selectbox, "speech_synthesis_select_azure-tts-v1"
            ).value
            == "en-US-GuyNeural-Male"
        )


def test_voices_page_provider_follows_external_change():
    """服务在「做视频」页被修改后，音色选择页的选择器跟随全局配置。"""
    test_ui_config = _voices_page_config()
    with (
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(
            voice, "get_all_azure_voices", return_value=list(AZURE_TEST_VOICES)
        ),
    ):
        app = _new_voices_app()
        assert (
            _widget_by_key(app.selectbox, "voices_page_tts_server_select").value
            == "azure-tts-v1"
        )
        assert app.session_state["voices_page_last_known_server"] == "azure-tts-v1"

        # 模拟外部（做视频第五步）把服务切换到 VoxCPM。
        test_ui_config["tts_server"] = "voxcpm"
        app.run()
        assert [str(item.value) for item in app.exception] == []
        assert (
            _widget_by_key(app.selectbox, "voices_page_tts_server_select").value
            == "voxcpm"
        )


def test_voices_page_provider_change_syncs_create_flow():
    """在音色选择页切换服务也会写回全局配置并同步第五步服务下拉框。"""
    test_ui_config = _voices_page_config()
    with (
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(
            voice, "get_all_azure_voices", return_value=list(AZURE_TEST_VOICES)
        ),
    ):
        app = _new_voices_app()

        _widget_by_key(app.selectbox, "voices_page_tts_server_select").set_value(
            "voxcpm"
        ).run()
        assert [str(item.value) for item in app.exception] == []

        assert test_ui_config["tts_server"] == "voxcpm"
        assert app.session_state["tts_server_select_en"] == "voxcpm"


def test_voices_page_uses_friendly_names_in_chinese():
    """中文界面不出现 zh-CN、zh-CN-XiaoxiaoNeural-Female 这类技术标识。

    语言筛选显示「中文（简体，中国）」，卡片显示「晓晓」+ 语言名，
    标签与「当前默认音色」提示同样是中文。
    """
    test_ui_config = _voices_page_config(
        {"language": "zh", "voice_name": "zh-CN-XiaoxiaoNeural-Female"}
    )
    with (
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(
            voice, "get_all_azure_voices", return_value=list(AZURE_TEST_VOICES)
        ),
    ):
        app = _new_voices_app(language="zh")

        assert _widget_by_key(
            app.selectbox, "voices_page_locale_azure-tts-v1"
        ).options == ["全部语言", "英语（美国）", "中文（简体，中国）"]

        rendered = "\n".join(str(item.value) for item in app.markdown)
        assert "晓晓" in rendered
        assert "中文（简体，中国）" in rendered
        assert "女声" in rendered
        for marker in ("Neural", "zh-CN-", "-Female"):
            assert marker not in rendered, marker

        assert [
            str(item.value) for item in app.success
        ] == ["当前默认音色：晓晓 · 中文（简体，中国） · 女声"]


def test_voices_page_search_filters_cards():
    """搜索框按名称/关键词过滤音色卡片。"""
    test_ui_config = _voices_page_config()
    with (
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(
            voice, "get_all_azure_voices", return_value=list(AZURE_TEST_VOICES)
        ),
    ):
        app = _new_voices_app()

        # 全部语言下搜索中文音色名。format_func 会让 AppTest 的 set_value
        # 失焦，这里直接写控件会话状态。
        app.session_state["voices_page_locale_azure-tts-v1_en"] = ""
        app.run()
        _widget_by_key(
            app.text_input, "voices_page_search_azure-tts-v1"
        ).set_value("xiaoxiao").run()
        assert [str(item.value) for item in app.exception] == []

        use_buttons = [
            str(item.key)
            for item in app.button
            if str(item.key).startswith("voices_page_use_")
        ]
        assert use_buttons == ["voices_page_use_zh-CN-XiaoxiaoNeural-Female"]


def test_voices_page_card_preview_uses_cached_sample():
    """卡片试听：点击后走免费 azure 服务合成短文案，二次点击命中缓存。"""
    import os
    import tempfile

    test_ui_config = dict(
        config.ui,
        language="en",
        voice_mode="tts",
        tts_server="azure-tts-v1",
        voice_name="",
    )

    class _FakeSubMaker:
        pass

    synth_calls = []

    def _fake_tts(**kwargs):
        synth_calls.append(kwargs["voice_name"])
        with open(kwargs["voice_file"], "wb") as f:
            f.write(b"fake-mp3-bytes")
        return _FakeSubMaker()

    with tempfile.TemporaryDirectory() as tmp_dir:
        with (
            patch.object(config, "ui", test_ui_config),
            patch.object(config, "try_save_config", return_value=True),
            patch.object(
                voice,
                "get_all_azure_voices",
                return_value=["en-US-JennyNeural-Female"],
            ),
            patch.object(voice, "tts", side_effect=_fake_tts),
            patch.object(voice, "get_audio_duration", return_value=1.2),
        ):
            app = _new_voices_app()
            assert any(
                str(b.key).startswith("voices_page_preview_") for b in app.button
            )
            _widget_by_key(app.button, "voices_page_preview_en-US-JennyNeural-Female").click().run()
            assert [str(e.value) for e in app.exception] == []
            assert synth_calls == ["en-US-JennyNeural-Female"]
            assert len(app.get("audio")) == 1, "试听成功后卡片下方应出现播放器"

            # 第二次点击同一音色：命中会话缓存，不再发起合成。
            _widget_by_key(app.button, "voices_page_preview_en-US-JennyNeural-Female").click().run()
            assert [str(e.value) for e in app.exception] == []
            assert synth_calls == ["en-US-JennyNeural-Female"]
            assert len(app.get("audio")) == 1


def test_voices_page_preview_skipped_when_provider_not_ready():
    """服务未配置凭证时卡片不渲染试听按钮，避免点击必然失败。"""
    test_ui_config = dict(
        config.ui,
        language="en",
        voice_mode="tts",
        tts_server="voxcpm",
        voice_name="",
    )

    with (
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "voxcpm", dict(config.voxcpm, api_key="")),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(voice, "get_voxcpm_voices", return_value=["voxcpm:female-1"]),
    ):
        app = _new_voices_app()

    assert not any(
        str(b.key).startswith("voices_page_preview_") for b in app.button
    ), [str(b.key) for b in app.button]
