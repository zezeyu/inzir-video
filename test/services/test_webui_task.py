import ast
import os
import re
import threading
import time
from collections.abc import Mapping
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from loguru import logger

from app.models import const
from app.models.schema import MaterialInfo, VideoParams
from app.services import (
    output_templates,
    packaging_templates,
    script_compliance,
    webui_task,
)
from app.utils import logging_utils, utils


ROOT_DIR = Path(__file__).parent.parent.parent
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"


def _attribute_name(node):
    """把 ``module.function`` 形式的 AST 调用还原为稳定字符串。"""
    names = []
    while isinstance(node, ast.Attribute):
        names.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        names.append(node.id)
    return ".".join(reversed(names))


def _log_record(file_path, message="generation finished"):
    """构造 ``format_log_record`` 需要的最小 loguru 记录。"""
    return {
        "file": SimpleNamespace(name=os.path.basename(file_path), path=file_path),
        "message": message,
    }


def test_generation_controls_submit_background_task_instead_of_blocking_page():
    """
    WebUI 生成按钮不能重新直接调用同步流水线。

    这是 Issue #1120 白屏的核心回归保护：只要完整页面脚本再次阻塞在
    ``tm.start``，用户在生成期间刷新时仍可能收到指向旧渲染树的 delta。
    """
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_render_generation_controls"
    )
    calls = {
        _attribute_name(node.func)
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
    }

    assert "webui_task.submit_generation" in calls
    assert "tm.start" not in calls


def test_webui_runtime_config_updates_do_not_use_blocking_writes():
    """
    生成期间的普通控件 rerun 不能重新等待长任务持有的配置锁。

    所有 WebUI 配置写入都必须经过非阻塞 helper；LLM 连接测试和语音试听可
    使用 try lock 快速返回，但页面代码不能直接调用阻塞锁或阻塞保存函数。
    """
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    calls = {
        _attribute_name(node.func)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
    }
    assert "config.runtime_config_lock" not in calls
    assert "config.save_config" not in calls
    assert not calls.intersection(
        {
            "config.app.clear",
            "config.app.pop",
            "config.app.setdefault",
            "config.app.update",
            "config.azure.clear",
            "config.azure.pop",
            "config.azure.setdefault",
            "config.azure.update",
            "config.chatterbox.clear",
            "config.chatterbox.pop",
            "config.chatterbox.setdefault",
            "config.chatterbox.update",
            "config.elevenlabs.clear",
            "config.elevenlabs.pop",
            "config.elevenlabs.setdefault",
            "config.elevenlabs.update",
            "config.siliconflow.clear",
            "config.siliconflow.pop",
            "config.siliconflow.setdefault",
            "config.siliconflow.update",
            "config.ui.clear",
            "config.ui.pop",
            "config.ui.setdefault",
            "config.ui.update",
        }
    )

    synchronized_sections = {
        "app",
        "azure",
        "chatterbox",
        "elevenlabs",
        "siliconflow",
        "ui",
    }
    direct_writes = []
    for node in ast.walk(tree):
        targets = []
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        elif isinstance(node, ast.AugAssign):
            targets = [node.target]

        for target in targets:
            if not isinstance(target, ast.Subscript):
                continue
            section = target.value
            if (
                isinstance(section, ast.Attribute)
                and isinstance(section.value, ast.Name)
                and section.value.id == "config"
                and section.attr in synchronized_sections
            ):
                direct_writes.append(node.lineno)

    assert direct_writes == []


@pytest.mark.parametrize(
    ("ui_config", "expected_open_count"),
    [
        ({}, 1),
        ({"open_task_folder_on_completion": True}, 1),
        ({"open_task_folder_on_completion": False}, 0),
    ],
)
def test_completed_task_renders_subject_named_video_download(
    tmp_path, ui_config, expected_open_count
):
    """完成任务应提供成片下载，并按 WebUI 配置决定是否自动打开目录。"""
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    selected_nodes = []
    target_names = {
        "_DOWNLOAD_FILENAME_INVALID_PATTERN",
        "_WINDOWS_RESERVED_FILENAMES",
            "_build_video_download_name",
            "_normalize_task_state",
            "_render_video_version_statuses",
            "_render_generation_task_snapshot",
            "_render_video_save_action",
            # 保存入口已收口成统一实现：只抽 _render_video_save_action
            # 会让它调用的 _render_save_action 变成未定义名（AST 抽取的
            # 命名空间只认被点名的函数）。
            "_render_save_action",
            "_save_with_system_dialog",
    }
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id in target_names
            for target in node.targets
        ):
            selected_nodes.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name in target_names:
            selected_nodes.append(node)

    class FakeColumn:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class FakeStreamlit:
        def __init__(self):
            self.session_state = {}
            self.downloads = []
            self.videos = []
            self.warnings = []

        def columns(self, count):
            return [FakeColumn() for _ in range(count)]

        def video(self, video_path):
            self.videos.append(video_path)

        def download_button(self, label, data, **kwargs):
            # 保存入口统一收口后，兜底下载按钮拿到的是已经读好的 bytes；
            # 兼容文件对象写法，方便两种来源共用同一个假实现。
            payload = data.read() if hasattr(data, "read") else data
            self.downloads.append((label, payload, kwargs))

        def button(self, _label, **_kwargs):
            # 网页端分支不会渲染原生保存按钮；这里只是兜底，避免误调用崩掉。
            return False

        def success(self, _message):
            pass

        def warning(self, message):
            self.warnings.append(message)

        def error(self, _message):
            pass

    video_path = tmp_path / "final-1.mp4"
    video_path.write_bytes(b"video-content")
    fake_st = FakeStreamlit()
    open_task_folder = MagicMock()
    namespace = {
        "Mapping": Mapping,
        "config": SimpleNamespace(ui=ui_config),
        "const": const,
        "logger": MagicMock(),
        "mimetypes": __import__("mimetypes"),
        "open_task_folder": open_task_folder,
        "os": os,
        "re": re,
        "st": fake_st,
        "tr": lambda key: (
            "Video {index} reused {count} source clips."
            if key == "Batch Material Reuse Warning" else key
        ),
        "_render_generation_logs": lambda _task_id: None,
        # 完成任务快照里的保存入口按「网页端」分支走：桌面端原生对话框无法
        # 在单测里弹出（真机弹系统对话框会阻塞并污染真实下载目录）。
        "_desktop_native_save_available": lambda: False,
        # 完成后的快速闭环（改文案重做/转精细模式）不属于本测试关注点；
        # 任务快照没有 script 时该函数本来也会提前返回，这里直接桩掉。
        "_render_completed_task_actions": lambda *_args, **_kwargs: None,
    }
    module = ast.fix_missing_locations(ast.Module(body=selected_nodes, type_ignores=[]))
    exec(compile(module, str(WEBUI_MAIN), "exec"), namespace)

    namespace["_render_generation_task_snapshot"](
        "download-test",
        {
            "state": const.TASK_STATE_COMPLETE,
            "progress": 100,
            "videos": [str(video_path)],
            "warnings": [
                {"code": "batch_materials_reused", "video_index": 2, "count": 3}
            ],
            "video_subject": "A day: in / Shanghai?",
        },
    )

    assert fake_st.videos == [str(video_path)]
    assert fake_st.warnings == ["Video 2 reused 3 source clips."]
    assert fake_st.downloads == [
        (
            "Download Video",
            b"video-content",
            {
                "file_name": "A day in Shanghai.mp4",
                "mime": "video/mp4",
                "key": "download_generated_video_download-test_0_download",
                "icon": ":material/download:",
                "on_click": "ignore",
                "use_container_width": True,
                "disabled": False,
            },
        )
    ]
    assert open_task_folder.call_count == expected_open_count
    if expected_open_count:
        open_task_folder.assert_called_once_with("download-test")


def test_submit_generation_returns_while_pipeline_is_still_running():
    """后台流水线未结束时，提交函数必须已经返回，让 Streamlit 完成本次渲染。"""
    task_id = "background-submit-test"
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    def blocking_start(**_kwargs):
        started.set()
        release.wait(timeout=5)
        finished.set()
        return {"videos": ["/tmp/final-1.mp4"]}

    params = VideoParams(video_subject="异步生成测试")
    try:
        with (
            patch.object(webui_task.tm, "start", side_effect=blocking_start),
            patch.object(
                webui_task.config,
                "runtime_config_lock",
                return_value=nullcontext(),
            ),
        ):
            started_at = time.monotonic()
            webui_task.submit_generation(task_id, params, capture_logs=False)
            elapsed = time.monotonic() - started_at

            assert started.wait(timeout=2)
            assert elapsed < 0.5
            assert not finished.is_set()
            task = webui_task.sm.state.get_task(task_id)
            assert task["state"] == const.TASK_STATE_PROCESSING
    finally:
        release.set()
        assert finished.wait(timeout=2)
        webui_task.sm.state.delete_task(task_id)


def test_submit_generation_copies_params_before_starting_worker():
    """页面后续 rerun 或流水线内部修改参数时，不能反向污染当前表单对象。"""
    params = VideoParams(video_subject="参数隔离测试")
    with patch.object(webui_task._task_manager, "add_task") as add_task:
        webui_task.submit_generation("copied-params-test", params, capture_logs=False)

    submitted_params = add_task.call_args.kwargs["params"]
    assert submitted_params == params
    assert submitted_params is not params
    webui_task.sm.state.delete_task("copied-params-test")


def test_submit_generation_keeps_voxcpm_reference_audio_out_of_params():
    """参考音频仅属于内存中的当前请求，不能进入可持久化任务参数。"""
    params = VideoParams(video_subject="task isolation")
    reference_audio = b"bounded-reference-wav"
    prompt_audio = b"bounded-prompt-wav"
    prompt_text = "delivery transcript"
    with patch.object(webui_task._task_manager, "add_task") as add_task:
        webui_task.submit_generation(
            "reference-audio-isolation",
            params,
            capture_logs=False,
            voxcpm_reference_audio=reference_audio,
            voxcpm_prompt_audio=prompt_audio,
            voxcpm_prompt_text=prompt_text,
        )

    submitted_params = add_task.call_args.kwargs["params"]
    serialized_params = submitted_params.model_dump_json()
    assert "voxcpm_reference_audio" not in serialized_params
    assert "voxcpm_prompt_audio" not in serialized_params
    assert "voxcpm_prompt_text" not in serialized_params
    assert reference_audio.decode("ascii") not in serialized_params
    assert prompt_audio.decode("ascii") not in serialized_params
    assert prompt_text not in serialized_params
    assert add_task.call_args.kwargs["voxcpm_reference_audio"] == reference_audio
    assert add_task.call_args.kwargs["voxcpm_prompt_audio"] == prompt_audio
    assert add_task.call_args.kwargs["voxcpm_prompt_text"] == prompt_text
    webui_task.sm.state.delete_task("reference-audio-isolation")


def test_scheduling_failure_is_saved_as_terminal_task_state():
    """队列或线程启动失败时不能让任务管理器永久停留在“生成中”。"""
    task_id = "scheduling-failure-test"
    params = VideoParams(video_subject="调度失败测试")
    with patch.object(
        webui_task._task_manager,
        "add_task",
        side_effect=RuntimeError("worker unavailable"),
    ):
        with pytest.raises(RuntimeError, match="worker unavailable"):
            webui_task.submit_generation(task_id, params, capture_logs=False)

    task = webui_task.sm.state.get_task(task_id)
    assert task["state"] == const.TASK_STATE_FAILED
    assert task["failed_stage"] == "scheduling"
    assert task["error"] == "RuntimeError: worker unavailable"
    webui_task.sm.state.delete_task(task_id)


def test_worker_logs_are_available_without_streamlit_session_state():
    """后台日志写入线程安全缓存，页面只需轮询快照即可恢复实时日志。"""
    task_id = "captured-log-test"
    with webui_task._task_logs_lock:
        webui_task._task_logs.pop(task_id, None)

    def logged_start(**_kwargs):
        logger.info("unique background task log")
        return {"videos": ["/tmp/final-1.mp4"]}

    with (
        patch.object(webui_task.tm, "start", side_effect=logged_start),
        patch.object(
            webui_task.config,
            "runtime_config_lock",
            return_value=nullcontext(),
        ),
    ):
        result = webui_task._run_generation(
            task_id,
            VideoParams(video_subject="日志测试"),
            capture_logs=True,
        )

    assert result == {"videos": ["/tmp/final-1.mp4"]}
    records = webui_task.get_task_logs(task_id)
    assert len(records) == 1
    assert re.fullmatch(
        r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \| INFO \| "
        r'"\./test/services/test_webui_task\.py:\d+": logged_start '
        r"- unique background task log",
        records[0],
    )


def test_webui_worker_forwards_reference_audio_to_pipeline():
    reference_audio = b"task-local-reference-wav"
    prompt_audio = b"task-local-prompt-wav"
    prompt_text = "task-local transcript"
    with (
        patch.object(webui_task.tm, "start", return_value={"videos": []}) as start,
        patch.object(
            webui_task.config,
            "runtime_config_lock",
            return_value=nullcontext(),
        ),
    ):
        webui_task._run_generation(
            "reference-audio-forwarding",
            VideoParams(video_subject="reference forwarding"),
            capture_logs=False,
            voxcpm_reference_audio=reference_audio,
            voxcpm_prompt_audio=prompt_audio,
            voxcpm_prompt_text=prompt_text,
        )

    assert start.call_args.kwargs["voxcpm_reference_audio"] == reference_audio
    assert start.call_args.kwargs["voxcpm_prompt_audio"] == prompt_audio
    assert start.call_args.kwargs["voxcpm_prompt_text"] == prompt_text


def test_log_paths_stay_posix_style_on_every_platform():
    """
    调用位置必须始终显示为 ``./app/services/task.py``。

    Windows 的 ``os.path.relpath`` 返回反斜杠分隔的路径，直接拼接会输出
    ``./app\\services\\task.py``，同一份日志在不同系统上格式不一致，也无法
    和上面按正斜杠断言的后台日志回归测试对齐。
    """
    record = _log_record(
        os.path.join(logging_utils.PROJECT_ROOT, "app", "services", "task.py")
    )

    logging_utils.format_log_record(record)

    assert record["file"].path == "./app/services/task.py"


def test_log_paths_on_another_mount_do_not_discard_the_record():
    """
    映射盘或 ``subst`` 盘启动时不能让整条日志消失。

    这种部署下调用栈里的路径仍在 ``X:``，而 ``PROJECT_ROOT`` 已被 realpath
    解析回 ``C:``，``os.path.relpath`` 会抛出 ``ValueError``。loguru 捕获
    格式化异常后会丢弃记录，终端和 WebUI 日志面板会同时变空。
    """
    absolute_path = os.path.join(
        logging_utils.PROJECT_ROOT, "app", "services", "task.py"
    )
    record = _log_record(absolute_path)

    with patch.object(
        logging_utils.os.path,
        "relpath",
        side_effect=ValueError("path is on mount 'X:', start on mount 'C:'"),
    ):
        log_format = logging_utils.format_log_record(record)

    assert log_format == logging_utils.LOG_RECORD_FORMAT
    assert record["file"].path == absolute_path


def test_log_paths_outside_the_project_keep_the_absolute_path():
    """项目目录之外的文件保持绝对路径，避免输出 ``./../..`` 这类回溯路径。"""
    outside_path = os.path.join(
        os.path.dirname(logging_utils.PROJECT_ROOT), "site-packages", "worker.py"
    )
    record = _log_record(outside_path)

    logging_utils.format_log_record(record)

    assert record["file"].path == outside_path


def test_generation_log_fragment_refreshes_within_half_a_second():
    """日志轮询间隔不能退回到明显落后于终端输出的秒级刷新。"""
    assert webui_task.TASK_LOG_REFRESH_INTERVAL_SECONDS <= 0.5

    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_render_running_generation_task"
    )
    decorator = function.decorator_list[0]
    assert isinstance(decorator, ast.Call)
    assert _attribute_name(decorator.func) == "st.fragment"
    run_every = next(
        keyword.value for keyword in decorator.keywords if keyword.arg == "run_every"
    )
    assert ast.unparse(run_every) == ("webui_task.TASK_LOG_REFRESH_INTERVAL_SECONDS")


def test_generation_submit_skips_duplicate_config_save():
    """
    提交任务后不能在页面末尾再次等待配置锁。

    后台任务会在完整生成期间持有 runtime_config_lock。生成分支已经请求过
    非阻塞保存，页面末尾无需重复请求；普通交互则继续通过同一个非阻塞 helper
    保存，不能重新退回 config.save_config。
    """
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    controls = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_render_generation_controls"
    )
    application = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_render_application"
    )

    assert isinstance(controls.body[-1], ast.Return)
    assert ast.unparse(controls.body[-1].value) == "start_button"

    submitted_assignment = next(
        node
        for node in ast.walk(application)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "generation_submitted"
            for target in node.targets
        )
    )
    assert isinstance(submitted_assignment.value, ast.Call)
    assert _attribute_name(submitted_assignment.value.func) == (
        "_render_generation_controls"
    )

    guarded_save = next(
        node
        for node in application.body
        if isinstance(node, ast.If)
        and ast.unparse(node.test) == "not generation_submitted"
    )
    guarded_calls = {
        _attribute_name(node.func)
        for node in ast.walk(guarded_save)
        if isinstance(node, ast.Call)
    }
    assert guarded_calls == {"_save_runtime_config"}


def test_terminal_logger_reload_preserves_task_log_handler():
    """热重载只能替换终端 handler，不能清空后台任务的日志 sink。"""
    previous_handler_id = logging_utils._terminal_handler_id
    try:
        with (
            patch.object(logging_utils.logger, "remove") as remove,
            patch.object(logging_utils.logger, "add", return_value=456) as add,
        ):
            logging_utils._terminal_handler_id = 123
            handler_id = logging_utils.configure_terminal_logger(
                sink=object(),
                level="DEBUG",
                colorize=True,
            )

        assert handler_id == 456
        remove.assert_called_once_with(123)
        add.assert_called_once()
        assert logging_utils._terminal_handler_id == 456
    finally:
        logging_utils._terminal_handler_id = previous_handler_id


def test_worker_wrapper_failure_is_saved_instead_of_leaving_processing_state():
    """日志或配置包装层异常也必须转换成可查询的失败终态。"""
    task_id = "worker-wrapper-failure-test"
    with (
        patch.object(webui_task.tm, "start", side_effect=RuntimeError("lock failed")),
        patch.object(
            webui_task.config,
            "runtime_config_lock",
            return_value=nullcontext(),
        ),
    ):
        result = webui_task._run_generation(
            task_id,
            VideoParams(video_subject="工作线程失败测试"),
            capture_logs=False,
        )

    assert result["state"] == const.TASK_STATE_FAILED
    assert result["failed_stage"] == "webui_worker"
    task = webui_task.sm.state.get_task(task_id)
    assert task["state"] == const.TASK_STATE_FAILED
    assert task["error"] == "RuntimeError: lock failed"
    webui_task.sm.state.delete_task(task_id)


def _exec_webui_function(name, namespace):
    """按名称从 Main.py 抽取单个函数并在给定命名空间里执行。"""
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == name
    )
    module = ast.fix_missing_locations(
        ast.Module(body=[function], type_ignores=[])
    )
    exec(compile(module, str(WEBUI_MAIN), "exec"), namespace)


class _FakeExpander:
    def __init__(self, fake_st):
        self._fake_st = fake_st

    def __call__(self, title, expanded=False):
        self._fake_st.expanders.append((title, expanded))
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def test_completed_task_actions_render_script_and_redo_loop():
    """一键任务完成后必须显眼展示文案并提供改文案重做闭环。"""
    fake_st = MagicMock()
    fake_st.session_state = {}
    fake_st.expanders = []
    fake_st.expander = _FakeExpander(fake_st)
    fake_st.text_area.return_value = "改过的逐字稿"
    fake_st.button.return_value = False

    submitted = {}

    def fake_submit(subject, decision, script=""):
        submitted["subject"] = subject
        submitted["script"] = script
        return "redo-task-id", []

    namespace = {
        "st": fake_st,
        "tr": lambda key: key,
        "utils": utils,
        "_quick_mode_decision": lambda: {"video_source": "local"},
        "_submit_quick_generation": fake_submit,
        "_toast_quick_submission_feedback": lambda: None,
        # 反馈条有自己的测试；文案闭环用例里 stub 掉。
        "_render_quick_feedback_bar": lambda *args, **kwargs: None,
        "_finish_task_and_restart": lambda _task_id: None,
    }
    _exec_webui_function("_render_completed_task_actions", namespace)

    task = {
        # 停顿标记是 TTS 技术记号，展示给用户前必须过滤掉。
        "script": "拖车救援，24小时待命。[pause: 0.5s] 一个电话就到。",
        "video_subject": "拖车救援宣传",
    }
    namespace["_render_completed_task_actions"]("quick-done", task)

    # 文案区默认展开，脚本回填时已去掉停顿标记。
    assert fake_st.expanders == [("Quick Result Script Title", True)]
    fake_st.text_area.assert_called_once()
    assert (
        fake_st.text_area.call_args.kwargs.get("value")
        == "拖车救援，24小时待命。 一个电话就到。"
    )
    # 三个闭环按钮都要渲染（重做 / 转精细 / 发布）。
    labels = [call.args[0] for call in fake_st.button.call_args_list]
    assert labels == [
        "Quick Result Redo",
        "Quick Result Refine",
        "Quick Result Publish",
        "Regenerate From Work",
    ]
    assert submitted == {}

    # 没有脚本时整个闭环区不渲染（比如素材预处理任务）。
    fake_st.reset_mock()
    fake_st.expanders = []
    namespace["_render_completed_task_actions"]("no-script", {"script": ""})
    assert fake_st.expanders == []


def test_completed_task_actions_redo_resubmits_with_edited_script():
    """点击改文案重做时，用编辑后的脚本文案重新提交一键任务。"""
    fake_st = MagicMock()
    fake_st.session_state = {}
    fake_st.expander = _FakeExpander(fake_st)
    fake_st.text_area.return_value = "改过的逐字稿"
    # 第一个按钮（重做）返回 True 模拟点击。
    fake_st.button.side_effect = [True, False, False, False]

    submitted = {}

    def fake_submit(subject, decision, script=""):
        submitted["subject"] = subject
        submitted["script"] = script
        return "redo-task-id", []

    decision_calls = {}

    def fake_decision(subject_override=None, script_override=""):
        decision_calls["subject"] = subject_override
        decision_calls["script"] = script_override
        return {"video_source": "local"}

    namespace = {
        "st": fake_st,
        "tr": lambda key: key,
        "utils": utils,
        "_quick_mode_decision": fake_decision,
        "_submit_quick_generation": fake_submit,
        "_toast_quick_submission_feedback": lambda: None,
        "_render_quick_feedback_bar": lambda *args, **kwargs: None,
        "_finish_task_and_restart": lambda _task_id: None,
    }
    _exec_webui_function("_render_completed_task_actions", namespace)

    namespace["_render_completed_task_actions"](
        "quick-done",
        {"script": "原稿", "video_subject": "拖车救援宣传"},
    )

    assert submitted["script"] == "改过的逐字稿"
    assert submitted["subject"] == "拖车救援宣传"
    assert fake_st.session_state.get("last_generation_mode") == "quick"
    # R3 决策源贯通：重做决策随本任务的主题与修改后文案走
    assert decision_calls["subject"] == "拖车救援宣传"
    assert decision_calls["script"] == "改过的逐字稿"


def test_quick_feedback_bar_pace_feedback_adjusts_clip_duration():
    """轻反馈条（P3）：点「节奏太快」用本任务基准时长 -1s 重新提交。"""
    fake_st = MagicMock()
    fake_st.session_state = {}
    # MagicMock 的 __iter__ 返回空迭代器，zip 后循环体不执行——必须给真列。
    # 列返回 fake_st 本身：按钮真值由 fake_st.button.side_effect 统一控制。
    fake_st.columns.side_effect = lambda n, **k: [fake_st] * n
    # 4 个反馈按钮：第一个（节奏太快）返回 True。
    fake_st.button.side_effect = [True, False, False, False]

    submitted = {}

    def fake_submit(subject, decision, script="", overrides=None):
        submitted["overrides"] = overrides
        submitted["script"] = script
        return "feedback-redo-task", []

    namespace = {
        "st": fake_st,
        "tr": lambda key: key,
        "utils": utils,
        "os": os,
        "output_templates": output_templates,
        "logger": MagicMock(),
        "_quick_mode_decision": lambda subject_override=None, script_override="": {
            "voice_name": "v1"
        },
        "_submit_quick_generation": fake_submit,
        "_toast_quick_submission_feedback": lambda: None,
        "_safe_load_task_script": lambda path: {
            "params": {"video_clip_duration": 5, "video_source": "pexels"}
        },
    }
    _exec_webui_function("_load_task_params_data", namespace)
    _exec_webui_function("_build_quick_feedback_overrides", namespace)
    _exec_webui_function("_render_quick_feedback_bar", namespace)

    task = {"script": "原稿", "video_subject": "拖车救援宣传"}
    namespace["_render_quick_feedback_bar"]("quick-done", task, "原稿")

    # 节奏太快：5s 基准 → 4s。
    assert submitted["overrides"] == {"video_clip_duration": 4}
    assert submitted["script"] == "原稿"
    assert fake_st.session_state.get("last_quick_feedback") == "pace_fast"
    # 引导文案 + 4 个反馈按钮都渲染了。
    labels = [call.args[0] for call in fake_st.button.call_args_list]
    assert labels == [
        "Feedback Pace Fast",
        "Feedback Pace Slow",
        "Feedback Footage Mismatch",
        "Feedback Voice Not Good",
    ]


def test_quick_feedback_bar_local_source_hides_footage_option():
    """本地素材任务没有"换素材库"救济：画面反馈不渲染，其余照常。"""
    fake_st = MagicMock()
    fake_st.session_state = {}
    # 列返回 fake_st 本身：按钮真值由 fake_st.button.side_effect 统一控制。
    fake_st.columns.side_effect = lambda n, **k: [fake_st] * n
    fake_st.button.return_value = False

    namespace = {
        "st": fake_st,
        "tr": lambda key: key,
        "utils": utils,
        "os": os,
        "output_templates": output_templates,
        "logger": MagicMock(),
        "_quick_mode_decision": lambda subject_override=None, script_override="": {},
        "_submit_quick_generation": lambda *a, **k: ("t", []),
        "_toast_quick_submission_feedback": lambda: None,
        "_safe_load_task_script": lambda path: {
            "params": {"video_clip_duration": 5, "video_source": "local"}
        },
    }
    _exec_webui_function("_load_task_params_data", namespace)
    _exec_webui_function("_build_quick_feedback_overrides", namespace)
    _exec_webui_function("_render_quick_feedback_bar", namespace)

    namespace["_render_quick_feedback_bar"]("local-done", {"script": "s"}, "s")

    labels = [call.args[0] for call in fake_st.button.call_args_list]
    assert "Feedback Footage Mismatch" not in labels
    assert "Feedback Pace Fast" in labels
    assert "Feedback Voice Not Good" in labels


def test_quick_feedback_bar_footage_feedback_rotates_stock_source():
    """「画面不搭」轮换到下一家免费素材库。"""
    fake_st = MagicMock()
    fake_st.session_state = {}
    # 列返回 fake_st 本身：按钮真值由 fake_st.button.side_effect 统一控制。
    fake_st.columns.side_effect = lambda n, **k: [fake_st] * n
    # 第三个按钮是「画面不搭」。
    fake_st.button.side_effect = [False, False, True, False]

    submitted = {}

    def fake_submit(subject, decision, script="", overrides=None):
        submitted["overrides"] = overrides
        return "footage-redo-task", []

    namespace = {
        "st": fake_st,
        "tr": lambda key: key,
        "utils": utils,
        "os": os,
        "output_templates": output_templates,
        "logger": MagicMock(),
        "_quick_mode_decision": lambda subject_override=None, script_override="": {},
        "_submit_quick_generation": fake_submit,
        "_toast_quick_submission_feedback": lambda: None,
        "_safe_load_task_script": lambda path: {
            "params": {"video_clip_duration": 5, "video_source": "pexels"}
        },
    }
    _exec_webui_function("_load_task_params_data", namespace)
    _exec_webui_function("_build_quick_feedback_overrides", namespace)
    _exec_webui_function("_render_quick_feedback_bar", namespace)

    namespace["_render_quick_feedback_bar"]("quick-done", {"script": "s"}, "s")
    assert submitted["overrides"] == {"video_source": "pixabay"}


def test_submit_quick_generation_applies_compliance_and_overrides():
    """一键提交（P3）：极限词自动改写 + 轻反馈 overrides 优先于自动决策。"""
    fake_st = MagicMock()
    fake_st.session_state = {}

    captured = {}

    def fake_submit_generation(*, task_id, params, capture_logs=True):
        captured["params"] = params
        captured["task_id"] = task_id

    namespace = {
        "st": fake_st,
        "tr": lambda key: key,
        "utils": utils,
        "logger": MagicMock(),
        "config": SimpleNamespace(ui={}, project_name="t", config_file="t"),
        "uuid4": lambda: "fixed-uuid",
        "VideoParams": VideoParams,
        "MaterialInfo": MaterialInfo,
        "packaging_templates": packaging_templates,
        "output_templates": output_templates,
        "script_compliance": script_compliance,
        "video_aspect_hint": None,
        "_collect_generation_blockers": lambda *a, **k: [],
        "_add_active_generation_task": lambda *a, **k: None,
        "_remove_active_generation_task": lambda *a, **k: None,
        "_selected_merchant_profile": lambda: None,
        "_degrade_quick_local_source": lambda *a, **k: "",
        "localized_widget_key": lambda key: key,
        "webui_task": SimpleNamespace(
            submit_generation=fake_submit_generation
        ),
        "_available_creation_assets": lambda: [],
    }
    namespace.setdefault("_quick_tone_prompt", lambda: "")
    _exec_webui_function("_submit_quick_generation", namespace)

    decision = {
        "video_aspect": "9:16",
        "voice_name": "zh-CN-XiaoxiaoNeural-Female",
        "video_source": "pexels",
        "packaging_template": "auto",
        "creation_style": "professional",
        "industry_template": "general",
    }
    task_id, blockers = namespace["_submit_quick_generation"](
        "最好吃的红烧肉",
        decision,
        script="这是最好吃的红烧肉，加微信聊",
        overrides={"video_clip_duration": 4},
    )

    assert blockers == []
    assert task_id
    params = captured["params"]
    # 极限词自动改写：文案里的「最好吃」和「加微信」都不能再出现。
    assert "最好吃" not in params.video_script
    assert "加微信" not in params.video_script
    # 改写详情挂在本任务的会话键上，供结果区角标展示。
    changes = fake_st.session_state.get(f"compliance_changes_{task_id}") or []
    assert any(c["word"] == "最好吃" for c in changes)
    # 轻反馈 overrides 优先于自动决策。
    assert params.video_clip_duration == 4
    assert params.video_subject == "最好吃的红烧肉"


def test_fullscreen_loading_splits_stable_backdrop_from_dynamic_panel():
    """全屏 Loading 必须把"恒定背景层"与"随进度重建的面板层"拆开。

    2026-10-06 修复"生成时界面一闪一闪"：进度 Fragment 每 0.5s 重绘，百分
    比/提示几乎每次都变；旧版单块 HTML 把 54vw 呼吸光晕和进度值混在一起，
    进度一变整个遮罩 DOM 连带光晕动画一起重建（呼吸从 opacity .16 重启），
    肉眼就是整屏闪烁。背景层字符串必须恒定（无任何插值），动态值只允许
    出现在面板层。
    """
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_render_fullscreen_loading"
    )

    markdown_calls = [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Call) and _attribute_name(node.func) == "st.markdown"
    ]
    assert len(markdown_calls) == 2, "背景层与面板层必须是两次独立 st.markdown"

    # 第一层（背景）：第一个位置参数是纯常量字符串——隐式拼接的常量在 AST
    # 里折叠为单个 Constant；出现 JoinedStr 即说明混入了动态插值。
    backdrop_expr = markdown_calls[0].args[0]
    assert isinstance(backdrop_expr, ast.Constant), (
        "背景层 HTML 必须是恒定字符串（不允许 f-string 插值），"
        "否则轮询会连带光晕动画一起重建，整屏闪烁复发"
    )
    backdrop_html = backdrop_expr.value
    assert "inzir-loading-overlay" in backdrop_html
    assert "inzir-loading-aurora" in backdrop_html
    assert "percent" not in backdrop_html, "背景层不得包含随进度变化的内容"

    # 第二层（面板）：panel_html 由带插值的 f-string 组装，承载进度值。
    panel_assign = next(
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(t, ast.Name) and t.id == "panel_html" for t in node.targets
        )
    )
    assert isinstance(panel_assign.value, ast.JoinedStr), (
        "面板层必须包含动态插值（进度/提示），否则进度不再更新"
    )


def test_collect_generation_blockers_catches_unconfigured_voxcpm():
    """配音引擎预检：VoxCPM 没配好 Key/模型 ID 时提交前拦下。

    2026-10-06 用户任务 a80273af 在配音阶段失败（VoxCPM model ID is not
    set），写文案、下素材的等待全部白花。预检在提交前给出可操作提示。
    """
    cases = [
        ("voxcpm:default", False, True),   # 未配置 → 拦截
        ("voxcpm:default", True, False),   # 已配置 → 放行
        ("zh-CN-XiaoxiaoNeural-Female", False, False),  # 免费默认音色 → 放行
        ("", False, False),                # 未选声音 → 放行（后续链路处理）
    ]
    for voice_name, configured, should_block in cases:
        namespace = {
            "tr": lambda key: key,
            "config": SimpleNamespace(app={}),
            "bgm_service": SimpleNamespace(should_use_bgm=lambda *a, **k: False),
            "sonilo_service": SimpleNamespace(is_enabled=lambda: False),
            "elevenlabs_music_service": SimpleNamespace(is_enabled=lambda: False),
            "voice": SimpleNamespace(
                is_voxcpm_voice=lambda v: (v or "").startswith("voxcpm:"),
                is_voxcpm_configured=lambda: configured,
            ),
        }
        _exec_webui_function("_collect_generation_blockers", namespace)
        params = VideoParams(
            video_subject="汽车托运",
            voice_name=voice_name,
            video_source="pexels",
        )
        blockers = namespace["_collect_generation_blockers"](params)
        assert ("VoxCPM Not Configured Blocker" in blockers) is should_block, (
            f"voice={voice_name!r} configured={configured} blockers={blockers}"
        )


def test_submit_quick_generation_tone_goes_into_prompt_and_versions_apply():
    """口气预设必须真正进提示词（选「实在老板」就报实价不绕弯），版本数按第④步选择。"""
    fake_st = MagicMock()
    fake_st.session_state = {
        "quick_tone_preset": "boss",
        "quick_video_count": 3,
    }

    captured = {}

    def fake_submit_generation(*, task_id, params, capture_logs=True):
        captured["params"] = params

    namespace = {
        "st": fake_st,
        "tr": lambda key: key,
        "utils": utils,
        "logger": MagicMock(),
        "config": SimpleNamespace(ui={}, project_name="t", config_file="t"),
        "uuid4": lambda: "fixed-uuid",
        "VideoParams": VideoParams,
        "MaterialInfo": MaterialInfo,
        "packaging_templates": packaging_templates,
        "output_templates": output_templates,
        "script_compliance": script_compliance,
        "video_aspect_hint": None,
        "_collect_generation_blockers": lambda *a, **k: [],
        "_add_active_generation_task": lambda *a, **k: None,
        "_remove_active_generation_task": lambda *a, **k: None,
        "_selected_merchant_profile": lambda: None,
        "_degrade_quick_local_source": lambda *a, **k: "",
        "localized_widget_key": lambda key: key,
        "webui_task": SimpleNamespace(submit_generation=fake_submit_generation),
        "_available_creation_assets": lambda: [],
        # 真函数 + 真常量：断言「预设值进提示词」必须走真实映射。
    }
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    namespace["QUICK_TONE_PRESETS"] = next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(getattr(target, "id", "") == "QUICK_TONE_PRESETS" for target in node.targets)
    )
    _exec_webui_function("_quick_tone_prompt", namespace)
    _exec_webui_function("_submit_quick_generation", namespace)

    decision = {
        "video_aspect": "9:16",
        "voice_name": "zh-CN-XiaoxiaoNeural-Female",
        "video_source": "pexels",
        "packaging_template": "auto",
        "creation_style": "professional",
        "industry_template": "general",
    }
    namespace["_submit_quick_generation"]("工地巡检", decision, script="文案")

    params = captured["params"]
    assert params.video_count == 3
    assert "语气要求" in params.video_script_prompt
    assert "实价" in params.video_script_prompt

    # 没选口气就不加戏。
    fake_st.session_state = {}
    namespace["_submit_quick_generation"]("工地巡检", decision, script="文案")
    assert captured["params"].video_script_prompt == ""
    assert captured["params"].video_count == 1


def test_submit_quick_generation_passes_viral_reference():
    """一键追爆款：粘贴框内容必须完整透传到任务参数。"""
    fake_st = MagicMock()
    fake_st.session_state = {"viral_reference_input": "  同行爆款的原文  "}

    captured = {}

    def fake_submit_generation(*, task_id, params, capture_logs=True):
        captured["params"] = params

    namespace = {
        "st": fake_st,
        "tr": lambda key: key,
        "utils": utils,
        "logger": MagicMock(),
        "config": SimpleNamespace(ui={}, project_name="t", config_file="t"),
        "uuid4": lambda: "fixed-uuid",
        "VideoParams": VideoParams,
        "MaterialInfo": MaterialInfo,
        "packaging_templates": packaging_templates,
        "output_templates": output_templates,
        "script_compliance": script_compliance,
        "video_aspect_hint": None,
        "_collect_generation_blockers": lambda *a, **k: [],
        "_add_active_generation_task": lambda *a, **k: None,
        "_remove_active_generation_task": lambda *a, **k: None,
        "_selected_merchant_profile": lambda: None,
        "_degrade_quick_local_source": lambda *a, **k: "",
        "localized_widget_key": lambda key: key,
        "webui_task": SimpleNamespace(submit_generation=fake_submit_generation),
        "_available_creation_assets": lambda: [],
    }
    namespace.setdefault("_quick_tone_prompt", lambda: "")
    _exec_webui_function("_submit_quick_generation", namespace)

    decision = {
        "video_aspect": "9:16",
        "voice_name": "zh-CN-XiaoxiaoNeural-Female",
        "video_source": "pexels",
        "packaging_template": "auto",
        "creation_style": "professional",
        "industry_template": "general",
    }
    task_id, blockers = namespace["_submit_quick_generation"](
        "汽车托运", decision
    )

    assert blockers == []
    assert task_id
    # 粘贴框内容去首尾空白后透传；留空时为空串（不启用）。
    assert captured["params"].viral_reference == "同行爆款的原文"
