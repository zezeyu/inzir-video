"""Tests for the My Works page save-to-computer button behavior.

The packaged app cannot handle st.download_button correctly for video files:
it opens the video full-screen and leaves the user stuck. We instead render a
normal button that opens the system save dialog and only fall back to the
browser download button if the dialog fails or the platform is unsupported.
"""

import os
import sys
from pathlib import Path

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


def _warm_up_streamlit(app: AppTest) -> None:
    """跑一次脚本，注册 Streamlit 组件。

    ``webui.Main`` 在 Streamlit 运行时之外无法被 import（streamlit-tour 组件
    要求已注册的资源上下文），因此需要先让脚本在本进程内跑过一次，否则
    单独运行测试时会报 ``Component ... must be declared in pyproject.toml``。
    """
    app.run(timeout=10)


def _install_fake_osascript(tmp_path: Path, *, dest: Path | None = None) -> Path:
    """在临时目录里放一个假 osascript，并把它的目录返回给调用方加进 PATH。

    真机运行测试绝不能弹出系统保存对话框（既阻塞又会往用户的下载目录写文件），
    因此统一在这里替换 osascript：``dest`` 为 None 时模拟用户点了取消。
    """
    shim_dir = tmp_path / "fake-bin"
    shim_dir.mkdir(exist_ok=True)
    shim = shim_dir / "osascript"
    if dest is None:
        shim.write_text(
            '#!/bin/bash\necho "execution error: User canceled. (-128)" >&2\nexit 1\n'
        )
    else:
        shim.write_text(f'#!/bin/bash\necho "{dest}"\n')
    shim.chmod(0o755)
    return shim_dir


def test_works_save_success_copies_file(monkeypatch, tmp_path, sample_video):
    """对话框成功后，成片会被真实复制到用户选定的路径。"""
    src = sample_video
    dst = tmp_path / "saved.mp4"
    shim_dir = _install_fake_osascript(tmp_path, dest=dst)
    monkeypatch.setenv("PATH", f"{shim_dir}:{os.environ['PATH']}")

    _warm_up_streamlit(_app())
    from webui.Main import _save_video_with_system_dialog

    assert _save_video_with_system_dialog(src, "saved.mp4") is True
    assert dst.exists()
    assert dst.read_bytes() == Path(src).read_bytes()


def test_works_save_failure_falls_back_to_download(monkeypatch, tmp_path, sample_video):
    """用户取消对话框时，界面给出浏览器下载兜底按钮。"""
    work_id = _seed_work(monkeypatch, tmp_path, sample_video, "w-test-save-fb", "国庆托运 FB")
    shim_dir = _install_fake_osascript(tmp_path)
    monkeypatch.setenv("PATH", f"{shim_dir}:{os.environ['PATH']}")
    app = _app()
    _set_works_session(app)
    app.session_state["ui_language"] = "zh"
    _warm_up_streamlit(app)
    save_button = next(
        b for b in app.button if b.key == f"save_work_{work_id}"
    )
    save_button.click().run(timeout=20)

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
