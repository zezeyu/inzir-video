"""操作反馈回归测试：改变数据的操作必须有用户可见的成功提示。

对应 2026-09-30 用户反馈「点保存商家档案没有任何页面反馈，不知道成功没」。

根因（Streamlit 1.59 实测，见 /tmp 探针结论，已沉淀进 Main.py 注释）：
`st.toast` 后紧跟 `st.rerun`（无论 scope）都会丢弃尚未送达前端的 toast。
修复：`_flash()` 把反馈写进 session_state，`_render_flash_message()` 在
下一轮渲染开头统一弹出。本文件锁住「保存后必须出现 toast」这条链路。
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


def _with_app(tmp_path, body, language="zh"):
    """在与真实运行一致的配置补丁下启动 AppTest，把 app 交给 body。"""
    from app.config import config
    from app.services import voice

    test_app_config = dict(
        config.app,
        storage_path=str(tmp_path),
        video_source="pexels",
        match_materials_to_script=False,
    )
    test_ui_config = dict(
        config.ui,
        language=language,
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
        app.session_state["ui_language"] = language
        app.run()
        body(app)


def _open_shops_page(app):
    app.session_state["current_page"] = "shops"
    app.session_state["merchant_profile_expand"] = True
    app.run()
    assert [str(item.value) for item in app.exception] == []


def _isolate_library(tmp_path, monkeypatch):
    """隔离档案库数据库：必须指到临时目录，严禁读写开发者真实 storage。"""
    database_path = tmp_path / "library.db"
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(database_path))
    return database_path


def test_save_merchant_profile_shows_success_toast(tmp_path, monkeypatch):
    """保存商家档案后必须出现「商家档案已保存」toast，不允许静默成功。"""
    _isolate_library(tmp_path, monkeypatch)

    def body(app):
        _open_shops_page(app)
        # 店铺名在表单外（batch11 修复），主营在表单内。
        _widget_by_key(app.text_input, "merchant_profile_name_new").set_value(
            "向远物流汽车托运"
        ).run()
        _widget_by_key(app.text_area, "merchant_profile_business_new").set_value(
            "汽车托运，全国往返"
        ).run()

        # 保存按钮触发 st.rerun：toast 若不经过 _flash 通道就会被重跑吞掉。
        _widget_by_key(
            app.button, "merchant_profile_save_new"
        ).click().run()

        assert [str(item.value) for item in app.exception] == []
        toasts = [str(toast.value) for toast in app.toast]
        assert any("商家档案已保存" in message for message in toasts), toasts

        # 保存确实生效：档案被创建并选中。
        assert "selected_merchant_profile_id" in app.session_state
        assert app.session_state["selected_merchant_profile_id"]

    _with_app(tmp_path, body)


def test_flash_message_renders_once_then_clears(tmp_path, monkeypatch):
    """flash 消息只弹一次：弹出后必须从 session_state 清除，不重复打扰。"""
    _isolate_library(tmp_path, monkeypatch)

    def body(app):
        _open_shops_page(app)
        # 直接注入一条遗留 flash（模拟上一轮保存），本轮渲染必须弹出并清空。
        app.session_state["app_flash_message"] = {
            "message": "测试反馈消息",
            "icon": None,
        }
        app.run()
        assert [str(item.value) for item in app.exception] == []
        assert any(
            "测试反馈消息" in str(toast.value) for toast in app.toast
        ), [str(t.value) for t in app.toast]
        # 再跑一轮：不允许同一条消息重复弹出。
        app.run()
        assert not any(
            "测试反馈消息" in str(toast.value) for toast in app.toast
        ), [str(t.value) for t in app.toast]
        assert "app_flash_message" not in app.session_state

    _with_app(tmp_path, body)
