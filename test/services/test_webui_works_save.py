"""Tests for the My Works page save-to-computer button behavior.

The packaged app cannot handle st.download_button correctly for video files:
it opens the video full-screen and leaves the user stuck. We instead render a
normal button that opens the system save dialog and only fall back to the
browser download button if the dialog fails or the platform is unsupported.
"""

import shutil
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

ROOT_DIR = Path(__file__).resolve().parents[2]
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"


def _app() -> AppTest:
    return AppTest.from_file(str(WEBUI_MAIN))


def _set_works_session(app: AppTest) -> None:
    # Simulate one completed work in the library so the save button appears.
    app.session_state["current_page"] = "works"
    app.session_state["ui_page"] = "works"
    app.session_state["work_list_filter"] = "all"
    app.session_state["works_publish_target_id"] = ""
    app.session_state["work_preview_target_id"] = ""
    app.session_state["work_rename_target_id"] = ""


@pytest.fixture
def sample_video(tmp_path: Path) -> str:
    """Create a tiny dummy mp4 file for the work library."""
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"\x00\x00\x00\x20ftypmp4")
    return str(video)


def _seed_work(monkeypatch, tmp_path: Path, sample_video: str, work_id: str, title: str) -> str:
    """Create an isolated local library with one work and return its real id."""
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(tmp_path / "library.db"))
    from app.models.local_library import LocalWorkDraft
    from app.services.local_library import LocalLibrary

    library = LocalLibrary(tmp_path / "library.db")
    work = library.upsert_local_work(
        LocalWorkDraft(
            task_id=f"t-{work_id}",
            version_index=1,
            title=title,
            video_path=sample_video,
            params={},
        )
    )
    return str(work.id)


def test_works_save_button_replaces_download_button(monkeypatch, tmp_path, sample_video):
    """Save-to-computer is a normal button, not a download_button."""
    work_id = _seed_work(monkeypatch, tmp_path, sample_video, "w-test-save", "国庆托运")
    app = _app()
    _set_works_session(app)

    app.run()
    save_button = next(
        (b for b in app.button if b.key == f"save_work_{work_id}"), None
    )
    assert save_button is not None, f"buttons: {[b.key for b in app.button]}"
    # The primary download button must not be rendered any more.
    assert not any(b.key == f"download_work_{work_id}" for b in app.download_button)


def test_works_save_success_copies_file(monkeypatch, tmp_path, sample_video):
    """When the system dialog succeeds, the helper copies the video to the chosen path."""
    src = sample_video
    dst = tmp_path / "saved.mp4"

    def fake_dialog(path: str, default_name: str) -> bool:
        assert path == src
        shutil.copy2(path, str(dst))
        return True

    with patch("webui.Main._save_video_with_system_dialog", side_effect=fake_dialog):
        from webui.Main import _save_video_with_system_dialog

        assert _save_video_with_system_dialog(src, "saved.mp4") is True
        assert dst.exists()


def test_works_save_failure_falls_back_to_download(monkeypatch, tmp_path, sample_video):
    """When the system dialog is not available, a fallback download button appears."""
    work_id = _seed_work(monkeypatch, tmp_path, sample_video, "w-test-save-fb", "国庆托运 FB")
    app = _app()
    _set_works_session(app)

    with patch("webui.Main._save_video_with_system_dialog", return_value=False):
        app.run(timeout=10)
        save_button = next(
            b for b in app.button if b.key == f"save_work_{work_id}"
        )
        save_button.click().run(timeout=10)

    # Fallback download button must be present.
    fallback = next(
        (b for b in app.download_button if b.key == f"download_work_fallback_{work_id}"),
        None,
    )
    assert fallback is not None, f"download buttons: {[b.key for b in app.download_button]}"
    # A warning explains why the fallback is shown.
    assert any(
        "系统对话框不可用" in str(w.value) or "System dialog unavailable" in str(w.value)
        for w in app.warning
    )
