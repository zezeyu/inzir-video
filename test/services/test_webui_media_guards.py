"""素材/作品本地媒体的可用性兜底回归。

实测事故：素材文件位于桌面、被打包 App 拒绝读取时，st.image 直接抛异常
把「我的素材」整页炸掉。文件找不到 / 存在但读不了都只能给出提示，
绝不能让单个文件拖垮整页。
"""

from pathlib import Path
from unittest.mock import patch

from PIL import Image
from streamlit.testing.v1 import AppTest

from app.config import config
from app.models.local_library import LocalAssetDraft
from app.services import voice
from app.services.local_library import LocalLibrary

ROOT_DIR = Path(__file__).parent.parent.parent
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"


def _run_materials_page():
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
        app.button[
            next(
                index
                for index, item in enumerate(app.button)
                if str(getattr(item, "key", "")).startswith("open_material_center_button")
            )
        ].click().run()
    return app


def test_material_card_survives_unreadable_file(tmp_path, monkeypatch):
    """文件存在但读不了（如打包 App 被 macOS 拦权限）时只提示，不崩整页。"""
    database_path = tmp_path / "library.db"
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(database_path))
    image_path = tmp_path / "locked-photo.png"
    Image.new("RGB", (8, 8), "white").save(image_path)
    LocalLibrary(database_path).add_local_asset(
        LocalAssetDraft(
            name="Locked Photo",
            file_path=str(image_path),
            tags=["store"],
        )
    )
    image_path.chmod(0o000)
    try:
        app = _run_materials_page()
    finally:
        image_path.chmod(0o600)

    assert [str(item.value) for item in app.exception] == []
    assert any(item.value == "Locked Photo" for item in app.markdown)
    assert len(app.warning) >= 1


def test_material_card_survives_deleted_file(tmp_path, monkeypatch):
    """文件被移走/删除后，卡片显示缺失提示而不是整页报错。"""
    database_path = tmp_path / "library.db"
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(database_path))
    image_path = tmp_path / "gone-photo.png"
    Image.new("RGB", (8, 8), "white").save(image_path)
    LocalLibrary(database_path).add_local_asset(
        LocalAssetDraft(
            name="Gone Photo",
            file_path=str(image_path),
            tags=["store"],
        )
    )
    image_path.unlink()

    app = _run_materials_page()

    assert [str(item.value) for item in app.exception] == []
    assert any(item.value == "Gone Photo" for item in app.markdown)
    assert len(app.warning) >= 1
