"""免费配音默认与凭证缺失降级行为的回归测试。

覆盖三层兜底：
1. `voice.is_tts_server_ready` 的凭证判定；
2. 上次保存的服务缺凭证时，第五步默认切回免费 Edge TTS（自愈）；
3. 用户显式选择缺凭证服务时，生成参数自动降级为免费音色并提示。
"""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.config import config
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


def _new_create_app():
    app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
    app.session_state["ui_language"] = "en"
    app.session_state["current_page"] = "create"
    app.run()
    assert [str(item.value) for item in app.exception] == []
    return app


def _new_voices_app():
    app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
    app.session_state["ui_language"] = "en"
    app.session_state["current_page"] = "voices"
    app.run()
    assert [str(item.value) for item in app.exception] == []
    return app


def test_is_tts_server_ready_credential_matrix():
    """免费通道无需凭证；付费/克隆 Provider 缺 Key 时必须判定不可用。"""
    with (
        patch.object(config, "voxcpm", dict(config.voxcpm, api_key="")),
        patch.object(config, "azure", dict(config.azure, speech_key="", speech_region="")),
        patch.object(
            voice, "get_minimax_tts_api_key", return_value=""
        ),
    ):
        assert voice.is_tts_server_ready("") is True
        assert voice.is_tts_server_ready("azure-tts-v1") is True
        assert voice.is_tts_server_ready("voxcpm") is False
        assert voice.is_tts_server_ready("azure-tts-v2") is False
        assert voice.is_tts_server_ready("minimax-tts") is False
        # 未知 Provider 不武断拦截。
        assert voice.is_tts_server_ready("unknown-tts") is True

    with patch.object(config, "voxcpm", dict(config.voxcpm, api_key="mb-key")):
        assert voice.is_tts_server_ready("voxcpm") is True

    with patch.object(
        config, "azure", dict(config.azure, speech_key="k", speech_region="r")
    ):
        assert voice.is_tts_server_ready("azure-tts-v2") is True


def test_saved_server_without_credentials_warns_and_preserves_selection():
    """上次选的 VoxCPM 无 Key 时：保留用户选择并提示，生成时自动降级。"""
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
        patch.object(
            voice,
            "get_all_azure_voices",
            return_value=["en-US-JennyNeural-Female"],
        ),
    ):
        app = _new_create_app()

    # 显式选择保留，不替用户做主切换；警告提示其未配置凭证。
    assert _widget_by_key(app.selectbox, "tts_server_select").value == "voxcpm"
    assert any(
        "Edge TTS" in str(item.value) for item in app.warning
    ), [str(item.value) for item in app.warning]


def test_unset_tts_server_defaults_to_free():
    """TTS 服务从未选择或为空字符串时，默认选中免费 Edge TTS。"""
    test_ui_config = dict(
        config.ui,
        language="en",
        voice_mode="tts",
        tts_server="",
        voice_name="",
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
        app = _new_create_app()

    assert _widget_by_key(app.selectbox, "tts_server_select").value == "azure-tts-v1"
    assert test_ui_config["tts_server"] == "azure-tts-v1"


def test_explicit_unready_selection_warns_and_degrades_at_generation():
    """用户显式选择缺 Key 服务：保留选择并警告，生成参数最终降级为免费音色。"""
    test_ui_config = dict(
        config.ui,
        language="en",
        voice_mode="tts",
        tts_server="voxcpm",
        voice_name="voxcpm:default",
    )

    with (
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "voxcpm", dict(config.voxcpm, api_key="")),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(
            voice,
            "get_all_azure_voices",
            return_value=["en-US-JennyNeural-Female"],
        ),
    ):
        app = _new_create_app()

        # 显式切回缺凭证的 VoxCPM：允许选择，但给出降级警告。
        _widget_by_key(app.selectbox, "tts_server_select").set_value("voxcpm").run()
        assert any(
            "Edge TTS" in str(item.value) for item in app.warning
        ), [str(item.value) for item in app.warning]

        # UI 配置保持原样（用户还要去配 Key），只有生成参数会悄悄降级。
        assert test_ui_config["tts_server"] == "voxcpm"
        assert test_ui_config["voice_name"] == "voxcpm:default"
        # AppTest 的 session_state 代理不支持 .get()，直接按键取。
        assert "app_flash_message" in app.session_state
        flash = app.session_state["app_flash_message"]
        # 提示语展示友好音色名，不把 en-US-JennyNeural-Female 这类
        # Provider 内部编码抛给用户。
        assert "Jenny · English (United States) · Female voice" in str(
            flash.get("message")
        )


def test_clone_mode_does_not_degrade_to_free_voice():
    """克隆模式（用户明确要用自己的声音）缺 Key 时不静默降级。"""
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
        patch.object(
            voice,
            "get_all_azure_voices",
            return_value=["en-US-JennyNeural-Female"],
        ),
        patch.object(voice, "get_voxcpm_voices", return_value=["voxcpm:female-1"]),
    ):
        app = _new_create_app()
        # 克隆开关打开后：服务固定 voxcpm，即使无 Key 也不降级为免费音色。
        _widget_by_key(app.toggle, "clone_my_voice_toggle").set_value(True).run()
        assert test_ui_config["tts_server"] == "voxcpm"
        assert "app_flash_message" not in app.session_state


def test_voices_page_marks_providers_without_credentials():
    """音色选择页：缺凭证的服务在下拉框标注（未配置 Key）并给出警告。"""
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
    ):
        app = _new_voices_app()

    provider_select = _widget_by_key(
        app.selectbox, "voices_page_tts_server_select"
    )
    assert provider_select.value == "voxcpm"
    # AppTest 的 options 属性记录的是 format_func 输出后的展示文案。
    assert "VoxCPM TTS (key not set)" in provider_select.options
    assert "Azure TTS V1 (Edge TTS)" in provider_select.options
    assert "MiniMax TTS (key not set)" in provider_select.options
    assert any(
        "credentials" in str(item.value) for item in app.warning
    ), [str(item.value) for item in app.warning]
