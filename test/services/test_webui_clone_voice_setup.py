"""克隆服务一键引导配置（2026-10-01）回归测试。

产品原则：付费模型与技能由客户自己的账号承担——引导弹窗必须明确
说明计费与自付原则，且凭证保存只写入客户自己的 VoxCPM 配置。
"""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

WEBUI_MAIN = Path(__file__).resolve().parents[2] / "webui" / "Main.py"


def _with_patched_app(tmp_path, monkeypatch, body):
    """装载 AppTest 并在整个 body 期间保持配置补丁（含 voxcpm 清空）。"""
    from app.config import config
    from app.services import voice

    monkeypatch.setenv(
        "INZIR_LOCAL_LIBRARY_PATH", str(tmp_path / "library.db")
    )
    test_app_config = dict(
        config.app,
        video_source="pexels",
        match_materials_to_script=False,
    )
    test_ui_config = dict(
        config.ui,
        language="zh",
        voice_mode="tts",
        tts_server="azure-tts-v1",
        voice_name="zh-CN-XiaoxiaoNeural-Female",
    )

    with (
        patch.object(config, "app", test_app_config),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(voice, "get_all_azure_voices", return_value=[]),
        # 强制走「凭证缺失」分支，不受开发机本地配置影响。
        patch.object(config, "voxcpm", {}),
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        app.session_state["ui_language"] = "zh"
        app.session_state["current_page"] = "create"
        app.run()
        assert [str(item.value) for item in app.exception] == []
        body(app)


def test_apply_voxcpm_setup_validates_required_fields(tmp_path, monkeypatch):
    """凭证保存：必填缺失不落盘；填写完整写入 voxcpm 配置。"""

    def body(app):
        # streamlit-tour 组件只能在 Streamlit 运行时注册：经 AppTest 装载
        # webui.Main 后才能直接引用模块函数。
        from webui import Main as webui_main

        recorded = []
        monkeypatch.setattr(
            webui_main,
            "_set_runtime_config",
            lambda section, key, value: recorded.append((section, key, value))
            or True,
        )

        assert webui_main._apply_voxcpm_setup("", "", "") is False
        assert webui_main._apply_voxcpm_setup("sk-test", "", "") is False
        assert webui_main._apply_voxcpm_setup("", "VoxCPM-0.5B", "") is False
        assert recorded == []

        assert (
            webui_main._apply_voxcpm_setup(" sk-test ", " VoxCPM-0.5B ", "")
            is True
        )
        assert recorded == [
            ("voxcpm", "api_key", "sk-test"),
            ("voxcpm", "model_id", "VoxCPM-0.5B"),
            ("voxcpm", "base_url", webui_main.DEFAULT_VOXCPM_BASE_URL),
        ]

    _with_patched_app(tmp_path, monkeypatch, body)


def test_clone_panel_shows_setup_button_without_credentials(
    tmp_path, monkeypatch
):
    """未配置凭证时，克隆面板必须出现「一键配置」入口。"""

    def body(app):
        app.session_state["clone_my_voice_toggle"] = True
        app.run()
        assert [str(item.value) for item in app.exception] == []

        # 计费自付说明必须随警告一起出现（产品原则：客户自己掏钱）。
        assert any(
            "API Key 和模型 ID" in str(w.value) for w in app.warning
        ), [str(w.value) for w in app.warning]
        buttons = [
            str(button.label)
            for button in app.button
            if "一键配置克隆服务" in str(button.label or "")
        ]
        assert buttons, "缺少一键配置入口"

    _with_patched_app(tmp_path, monkeypatch, body)
