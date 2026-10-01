"""克隆音色本地管理（保存/列表/使用/删除）的回归测试。

覆盖两层：
1. `app/services/clone_voices.py` 存储层（持久化、重名去重、损坏容错）；
2. WebUI 音色选择页「我的克隆声音」分区的使用/删除交互。
"""

from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from app.config import config
from app.services import clone_voices
from app.services import voice

ROOT_DIR = Path(__file__).resolve().parents[2]
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"

WAV_BYTES = b"RIFF-fake-wav-bytes-for-test-0123456789"


def _storage_dir_factory(root):
    """构造与真实 storage_dir 行为一致的替身（create=True 时建目录）。"""

    def _storage_dir(sub_dir="", create=False):
        target = root / sub_dir if sub_dir else root
        if create:
            target.mkdir(parents=True, exist_ok=True)
        return target

    return _storage_dir


@pytest.fixture()
def isolated_clone_storage(tmp_path, monkeypatch):
    """把 clone_voices 存储目录指到临时目录，避免污染真实 storage。"""
    monkeypatch.setattr(
        clone_voices, "storage_dir", _storage_dir_factory(tmp_path)
    )
    yield tmp_path


def test_save_list_load_delete_roundtrip(isolated_clone_storage):
    meta = clone_voices.save_clone_voice("老板娘的声音", WAV_BYTES, duration=8.5)
    assert meta["name"] == "老板娘的声音"
    assert meta["duration"] == 8.5
    assert meta["audio_size"] == len(WAV_BYTES)

    entries = clone_voices.list_clone_voices()
    assert [item["id"] for item in entries] == [meta["id"]]

    assert clone_voices.load_clone_voice_audio(meta["id"]) == WAV_BYTES

    assert clone_voices.delete_clone_voice(meta["id"]) is True
    assert clone_voices.list_clone_voices() == []
    assert clone_voices.load_clone_voice_audio(meta["id"]) is None
    # 重复删除返回 False，不抛异常。
    assert clone_voices.delete_clone_voice(meta["id"]) is False


def test_duplicate_audio_updates_name_instead_of_new_entry(isolated_clone_storage):
    first = clone_voices.save_clone_voice("第一次", WAV_BYTES)
    second = clone_voices.save_clone_voice("第二次命名", WAV_BYTES)
    assert second["id"] == first["id"]
    assert second["name"] == "第二次命名"
    assert len(clone_voices.list_clone_voices()) == 1


def test_corrupted_meta_does_not_break_listing(isolated_clone_storage):
    good = clone_voices.save_clone_voice("正常音色", WAV_BYTES)
    # fixture 把存储目录整体指到 tmp_path，坏元数据直接放在同级。
    bad_meta = isolated_clone_storage / "deadbeef.json"
    bad_meta.write_text("{not valid json", encoding="utf-8")

    entries = clone_voices.list_clone_voices()
    assert [item["id"] for item in entries] == [good["id"]]


def test_empty_audio_rejected(isolated_clone_storage):
    with pytest.raises(ValueError):
        clone_voices.save_clone_voice("空样本", b"")


def test_voices_page_lists_saved_clone_voices(tmp_path, monkeypatch):
    """音色选择页顶部展示已保存克隆音色，并可一键切换到克隆模式。"""
    storage_root = tmp_path / "storage"
    monkeypatch.setattr(
        clone_voices, "storage_dir", _storage_dir_factory(storage_root)
    )
    saved = clone_voices.save_clone_voice("Boss voice", WAV_BYTES)

    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(tmp_path / "library.db"))
    test_ui_config = dict(
        config.ui,
        language="en",
        voice_mode="tts",
        tts_server="azure-tts-v1",
        voice_name="",
    )
    # 补丁必须覆盖整个交互过程：AppTest 每轮 run 都会重执行 Main.py 顶层。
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
        app.session_state["current_page"] = "voices"
        app.run()
        assert [str(item.value) for item in app.exception] == []

        use_button = next(
            (
                button
                for button in app.button
                if str(button.key) == f"clone_voice_use_{saved['id']}_voices_page"
            ),
            None,
        )
        assert use_button is not None, [str(b.key) for b in app.button]

        use_button.click().run()
        assert [str(item.value) for item in app.exception] == []
        # 使用后：全局服务切到 voxcpm、克隆开关打开、参考音频载入会话。
        assert test_ui_config["tts_server"] == "voxcpm"
        assert app.session_state["clone_my_voice_toggle"] is True
        payload = app.session_state["voxcpm_reference_audio"]
        assert payload["audio_bytes"] == WAV_BYTES

        # 删除入口同样可用。
        delete_button = next(
            (
                button
                for button in app.button
                if str(button.key) == f"clone_voice_delete_{saved['id']}_voices_page"
            ),
            None,
        )
        delete_button.click().run()
        assert [str(item.value) for item in app.exception] == []
        assert clone_voices.list_clone_voices() == []
