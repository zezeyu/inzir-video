"""「克隆我自己的声音」配音功能回归测试。

对应 2026-09-30 需求：用户要能用自己克隆的声音给视频配音。后端 VoxCPM
参考音频链路早已具备，但埋在设置页 TTS Provider 配置里，普通商家找不到。
本批把它提升为创作流程「想用什么声音」区块的一等开关：

1. 开关打开 → TTS 服务固定 voxcpm、音色绑定 voxcpm 声音（提交链路会
   自动携带参考音频）；
2. 面板提供录音（st.audio_input）与上传两个入口，复用设置页的校验；
3. 没有声音样本时给明确提示，不允许静默生成非克隆音色。
"""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

WEBUI_MAIN = Path(__file__).resolve().parents[2] / "webui" / "Main.py"


def _widget_by_key(collection, key):
    for widget in collection:
        if str(getattr(widget, "key", "")) == key:
            return widget
    raise AssertionError(f"missing widget with key={key}")


def _with_create_app(tmp_path, monkeypatch, body):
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
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        app.session_state["ui_language"] = "zh"
        app.session_state["current_page"] = "create"
        app.run()
        assert [str(item.value) for item in app.exception] == []
        body(app)


def test_clone_toggle_switches_to_voxcpm_cloned_voice(tmp_path, monkeypatch):
    """打开「用我自己克隆的声音」：服务固定 voxcpm，音色即克隆链路。"""

    def body(app):
        from app.config import config
        from app.services import voice as voice_service

        # 默认关闭，入口存在且不改变原音色。
        toggle = _widget_by_key(app.toggle, "clone_my_voice_toggle")
        assert toggle.value is False
        assert not str(config.ui.get("voice_name", "")).startswith("voxcpm:")

        toggle.set_value(True).run()
        assert [str(item.value) for item in app.exception] == []

        # 提交链路以 voice_name 前缀识别克隆：必须绑到 voxcpm 音色。
        assert voice_service.is_voxcpm_voice(
            str(config.ui.get("voice_name", ""))
        ), config.ui.get("voice_name")
        # 没有声音样本时必须提示，不允许静默用非克隆音色。
        assert any(
            "先录一段或上传你的声音" in str(warning.value)
            for warning in app.warning
        ), [str(w.value) for w in app.warning]

    _with_create_app(tmp_path, monkeypatch, body)


def test_clone_panel_accepts_reference_sample_from_session(tmp_path, monkeypatch):
    """声音样本就绪后面板给出成功状态，参考音频进入 VoxCPM 暂存。"""

    def body(app):
        # 直接注入已验证的参考音频（AppTest 无法驱动麦克风录音控件）。
        payload = {
            "upload_digest": "digest-upload",
            "audio_digest": "digest-audio",
            "audio_bytes": b"fake-wav-bytes",
        }
        app.session_state["voxcpm_reference_audio"] = payload
        app.session_state["clone_my_voice_toggle"] = True
        app.run()
        assert [str(item.value) for item in app.exception] == []

        assert any(
            "声音样本已就绪" in str(success.value) for success in app.success
        ), [str(s.value) for s in app.success]
        # 参考音频确实还在会话暂存里（提交链路从这里取字节）。
        payload = app.session_state["voxcpm_reference_audio"]
        assert payload["audio_bytes"] == b"fake-wav-bytes"

    _with_create_app(tmp_path, monkeypatch, body)
