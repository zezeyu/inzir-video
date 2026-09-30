"""本地目录打开与封面降级的兜底回归。

实测事故（打包 App）：
1. 点"打开目录"调起浏览器展示 file:// 目录索引页，而不是打开访达。
2. 打包产物半更新（新 Main.py + 缺 app/services/thumbnail.py）时，
   `from app.services import thumbnail` ImportError 把整页炸掉。
"""

import ast
import base64
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from app.config import config
from app.services import voice

ROOT_DIR = Path(__file__).parent.parent.parent
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"


def _load_function(name, namespace):
    """从 webui/Main.py 抽出单个顶层函数执行（同 test_webui_task 的打法）。"""
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == name
    )
    exec(compile(ast.Module([function], []), str(WEBUI_MAIN), "exec"), namespace)
    return namespace[name]


def test_open_local_directory_uses_finder_not_browser():
    """macOS 上打开目录必须调 访达(open)，不能走 webbrowser（会弹目录索引页）。"""
    calls = []
    namespace = {
        "os": os,
        "sys": SimpleNamespace(platform="darwin"),
        "subprocess": SimpleNamespace(Popen=lambda cmd: calls.append(cmd)),
        "logger": MagicMock(),
    }
    open_directory = _load_function("_open_local_directory", namespace)

    target = str(ROOT_DIR / "docs")
    open_directory(target)

    assert calls == [["open", os.path.abspath(target)]]


def test_main_py_keeps_browser_out_of_directory_open():
    """源码级防线：目录打开不允许再退回 webbrowser file:// 方案。"""
    source = WEBUI_MAIN.read_text(encoding="utf-8")
    assert 'webbrowser.open(f"file://' not in source


def test_cover_generation_degrades_when_thumbnail_module_missing():
    """thumbnail 模块缺失时封面生成返回空串（下游走纯色封面），不能抛异常。"""
    namespace = {
        "thumbnail": None,
        "Path": Path,
        "base64": base64,
    }
    cover_data_uri = _load_function("_cover_data_uri_cached", namespace)

    assert cover_data_uri("missing.mp4", 1.0, 123, "work-1") == ""


def test_app_renders_when_thumbnail_module_missing(monkeypatch):
    """打包缺 app/services/thumbnail.py 时页面照常渲染（用户崩溃场景复现）。"""
    import app.services as services_pkg

    # None in sys.modules + 移除已缓存属性，让 `from app.services import thumbnail`
    # 抛出与事故完全一致的 ImportError，验证 Main.py 的降级分支接得住。
    monkeypatch.setitem(sys.modules, "app.services.thumbnail", None)
    monkeypatch.delattr(services_pkg, "thumbnail", raising=False)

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
        app.session_state["current_page"] = "works"
        app.run()

    assert [str(item.value) for item in app.exception] == []
