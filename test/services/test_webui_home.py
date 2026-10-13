"""首页（C 端产品落地页）回归测试：默认渲染首页、导航可达创建页与店铺页。

设计规范见 docs/DESIGN_DESKTOP_UI.md §4。
"""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

WEBUI_MAIN = Path(__file__).resolve().parents[2] / "webui" / "Main.py"


def _widget_by_key(collection, key):
    for widget in collection:
        if widget.key == key:
            return widget
    raise AssertionError(f"missing widget with key={key}")


def test_home_page_renders_by_default_and_navigation_works(monkeypatch, tmp_path):
    from app.config import config
    from app.services import voice

    test_app_config = {
        "storage_path": str(tmp_path),
        "pexels_api_keys": [],
        "pixabay_api_keys": [],
    }
    test_ui_config = {}

    with (
        patch.object(config, "app", test_app_config),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(voice, "get_all_azure_voices", return_value=[]),
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        # 生产环境经 resolve_ui_language 归一化后存的是 "zh"（而非浏览器的 "zh-CN"），
        # 测试直接写 session_state 时也要用归一化后的值，否则 tr() 取不到中文文案。
        app.session_state["ui_language"] = "zh"
        app.run()
        assert [str(item.value) for item in app.exception] == []

        # 默认落地首页：问候 hero + 三个快速开始入口。
        markdown_text = " ".join(str(block.value) for block in app.markdown)
        assert "告诉我你的店铺" in markdown_text
        _widget_by_key(app.button, "home_start_button")
        _widget_by_key(app.button, "home_open_works_button")
        _widget_by_key(app.button, "home_open_trending_button")

        # 首页点击「做一条新视频」进入创建页。
        _widget_by_key(app.button, "home_start_button").click().run()
        assert [str(item.value) for item in app.exception] == []
        assert app.session_state["current_page"] == "create"
        _widget_by_key(app.text_area, "video_subject")

        # 侧边导航回首页，再去「我的店铺」。
        _widget_by_key(app.button, "nav_home_button").click().run()
        assert app.session_state["current_page"] == "home"
        _widget_by_key(app.button, "nav_shops_button").click().run()
        assert app.session_state["current_page"] == "shops"
        assert [str(item.value) for item in app.exception] == []
