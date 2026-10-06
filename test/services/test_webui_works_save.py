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
        (b for b in app.button if b.key == f"save_work_{work_id}_native_save"), None
    )
    assert save_button is not None, f"buttons: {[b.key for b in app.button]}"
    # The primary download button must not be rendered any more.
    assert not any(
        b.key == f"save_work_{work_id}_download" for b in app.download_button
    )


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


def test_works_save_cancel_is_silent(monkeypatch, tmp_path, sample_video):
    """用户主动取消对话框时：静默结束，不提示失败、不露出下载兜底按钮。"""
    work_id = _seed_work(monkeypatch, tmp_path, sample_video, "w-test-cancel", "国庆托运 取消")
    shim_dir = _install_fake_osascript(tmp_path)
    monkeypatch.setenv("PATH", f"{shim_dir}:{os.environ['PATH']}")
    app = _app()
    _set_works_session(app)
    app.session_state["ui_language"] = "zh"
    _warm_up_streamlit(app)
    save_button = next(
        b for b in app.button if b.key == f"save_work_{work_id}_native_save"
    )
    save_button.click().run(timeout=20)

    # 取消不是失败：不露出浏览器下载兜底按钮，也不提示对话框不可用。
    assert not any(
        b.key == f"save_work_{work_id}_download" for b in app.download_button
    ), f"download buttons: {[b.key for b in app.download_button]}"
    assert not any(
        "系统对话框不可用" in str(w.value) or "System dialog unavailable" in str(w.value)
        for w in app.warning
    )


def test_works_save_failure_copies_to_downloads(monkeypatch, tmp_path, sample_video):
    """对话框弹不出来时的兜底：把成片直接复制到「下载」文件夹（含重名自增）。

    注意：不能通过 AppTest 在界面层测这条路径——AppTest 从文件重新执行
    Main.py，monkeypatch 打在导入模块上的 ``_downloads_dir`` 对脚本实例
    无效，会真的往用户下载目录写文件。这里直接单测复制函数本身。
    """
    _warm_up_streamlit(_app())
    from webui import Main as webui_main

    downloads_dir = tmp_path / "Downloads"
    downloads_dir.mkdir()
    monkeypatch.setattr(webui_main, "_downloads_dir", lambda: downloads_dir)

    first = webui_main._copy_video_to_downloads(sample_video, "成片.mp4")
    second = webui_main._copy_video_to_downloads(sample_video, "成片.mp4")

    assert first == str(downloads_dir / "成片.mp4")
    assert second == str(downloads_dir / "成片-1.mp4")
    assert Path(first).read_bytes() == Path(sample_video).read_bytes()
    assert Path(second).read_bytes() == Path(sample_video).read_bytes()


def _save_with_system_dialog(monkeypatch, tmp_path):
    """拿到模块里的统一保存实现，并把「下载」目录换成临时目录。

    ``_downloads_dir`` 必须打在模块对象上：直接调模块函数（不走 AppTest）
    时打桩才生效，也就不会碰到用户真实的下载目录。
    """
    _warm_up_streamlit(_app())
    from webui import Main as webui_main

    downloads_dir = tmp_path / "Downloads"
    downloads_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(webui_main, "_downloads_dir", lambda: downloads_dir)
    return webui_main, downloads_dir


def test_memory_content_saves_through_system_dialog(monkeypatch, tmp_path):
    """内存里的内容（预设/密钥/诊断包）走对话框成功后落到用户选的位置。"""
    dst = tmp_path / "preset.json"
    shim_dir = _install_fake_osascript(tmp_path, dest=dst)
    monkeypatch.setenv("PATH", f"{shim_dir}:{os.environ['PATH']}")
    webui_main, downloads_dir = _save_with_system_dialog(monkeypatch, tmp_path)

    status, saved_path = webui_main._save_with_system_dialog(
        b'{"version": "1.3.7"}', "settings-preset.json"
    )

    assert status == "saved"
    assert saved_path == ""
    assert dst.read_bytes() == b'{"version": "1.3.7"}'
    # 中转用的临时文件必须清理干净，别在系统临时目录留垃圾。
    assert not list(downloads_dir.iterdir())
    assert not list(tmp_path.glob("inzir-save-*"))


def test_memory_content_cancel_stays_silent(monkeypatch, tmp_path):
    """取消对话框：状态为 cancelled，不写任何文件、不落「下载」兜底。"""
    shim_dir = _install_fake_osascript(tmp_path)
    monkeypatch.setenv("PATH", f"{shim_dir}:{os.environ['PATH']}")
    webui_main, downloads_dir = _save_with_system_dialog(monkeypatch, tmp_path)

    status, saved_path = webui_main._save_with_system_dialog(
        b"{}", "keys.json"
    )

    assert status == "cancelled"
    assert saved_path == ""
    assert not list(downloads_dir.iterdir())


def test_memory_content_dialog_failure_falls_back_to_downloads(monkeypatch, tmp_path):
    """对话框弹不出来时兜底写「下载」文件夹（重名自增），并如实报状态。"""
    shim_dir = tmp_path / "fake-bin"
    shim_dir.mkdir()
    shim = shim_dir / "osascript"
    shim.write_text('#!/bin/bash\necho "boom (-1708)" >&2\nexit 2\n')
    shim.chmod(0o755)
    monkeypatch.setenv("PATH", f"{shim_dir}:{os.environ['PATH']}")
    webui_main, downloads_dir = _save_with_system_dialog(monkeypatch, tmp_path)

    first_status, first_path = webui_main._save_with_system_dialog(
        b"diagnostics", "inzir-diagnostics.zip"
    )
    second_status, second_path = webui_main._save_with_system_dialog(
        b"diagnostics", "inzir-diagnostics.zip"
    )

    assert first_status == second_status == "fallback"
    assert Path(first_path).read_bytes() == b"diagnostics"
    assert Path(second_path).name == "inzir-diagnostics-1.zip"
    assert Path(second_path).read_bytes() == b"diagnostics"
