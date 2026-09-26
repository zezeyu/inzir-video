import os
import shutil
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.config import config
from app.models import const
from app.models.schema import VideoParams
from app.services import state as sm
from app.services import task_artifacts
from app.services import voice
from app.utils import utils

ROOT_DIR = Path(__file__).parent.parent.parent
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"


def _widget_by_key(elements, key):
    return next(
        item
        for item in elements
        if str(getattr(item, "key", "")) == key
        or str(getattr(item, "key", "")).startswith(f"{key}_")
    )


def test_failed_task_shows_guidance_and_retries_with_original_params():
    """失败任务展示可执行提示，一键重试按原参数提交新任务。"""
    task_id = f"retry-app-{os.getpid()}"
    task_path = utils.task_dir(task_id)
    params = VideoParams(
        video_subject="重试演示",
        video_script="这是要重试的文案。",
        video_source="pexels",
    )
    submitted = []
    try:
        task_artifacts.write_script_data(
            task_id,
            {
                "script": params.video_script,
                "search_terms": ["demo"],
                "params": params.model_dump(mode="json"),
            },
        )
        task_artifacts.patch_script_data(
            task_id, failed_stage="video", error="render exploded"
        )
        sm.state.update_task(
            task_id,
            state=const.TASK_STATE_FAILED,
            progress=60,
            failed_stage="video",
            error="render exploded",
            video_subject="重试演示",
        )

        def fake_submit(task_id, params, capture_logs=True, **kwargs):
            submitted.append((task_id, params))
            sm.state.update_task(
                task_id,
                state=const.TASK_STATE_PROCESSING,
                progress=0,
                video_subject=params.video_subject,
            )

        test_app_config = dict(
            config.app,
            video_source="pexels",
            match_materials_to_script=False,
        )
        test_ui_config = dict(
            config.ui,
            language="en",
            voice_mode="tts",
            tts_server="azure-tts-v1",
            voice_name="en-US-JennyNeural-Female",
        )
        with (
            patch.object(config, "app", test_app_config),
            patch.object(config, "ui", test_ui_config),
            patch.object(config, "try_save_config", return_value=True),
            patch.object(
                voice,
                "get_all_azure_voices",
                return_value=["en-US-JennyNeural-Female"],
            ),
            patch(
                "app.services.webui_task.submit_generation",
                side_effect=fake_submit,
            ),
        ):
            app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
            app.session_state["ui_language"] = "en"
            app.session_state["current_page"] = "create"
            app.session_state["current_generation_task_id"] = task_id
            app.run()
            assert [str(item.value) for item in app.exception] == []

            rendered_text = "\n".join(
                str(getattr(item, "value", ""))
                for item in list(app.markdown) + list(app.caption)
            )
            assert "render exploded" in rendered_text

            _widget_by_key(
                app.button, f"retry_task_snapshot_{task_id}"
            ).click().run()
            assert [str(item.value) for item in app.exception] == []
            assert len(submitted) == 1
            new_task_id, retried_params = submitted[0]
            assert new_task_id != task_id
            assert retried_params.video_subject == "重试演示"
            assert retried_params.video_script == "这是要重试的文案。"
            assert app.session_state["current_generation_task_id"] == new_task_id
    finally:
        sm.state.delete_task(task_id)
        for new_task_id, _ in submitted:
            sm.state.delete_task(new_task_id)
            shutil.rmtree(utils.task_dir(new_task_id), ignore_errors=True)
        shutil.rmtree(task_path, ignore_errors=True)


def test_failed_task_with_paid_source_blocks_direct_retry():
    """付费 AI 视频源的失败任务不允许一键重试，避免绕过报价确认。"""
    task_id = f"retry-paid-{os.getpid()}"
    task_path = utils.task_dir(task_id)
    params = VideoParams(
        video_subject="付费重试",
        video_script="付费任务文案。",
        video_source="loomloom",
    )
    try:
        task_artifacts.write_script_data(
            task_id,
            {
                "script": params.video_script,
                "search_terms": ["demo"],
                "params": params.model_dump(mode="json"),
            },
        )
        task_artifacts.patch_script_data(
            task_id, failed_stage="video", error="render exploded"
        )
        sm.state.update_task(
            task_id,
            state=const.TASK_STATE_FAILED,
            progress=60,
            failed_stage="video",
            error="render exploded",
            video_subject="付费重试",
        )

        test_app_config = dict(
            config.app,
            video_source="pexels",
            match_materials_to_script=False,
        )
        test_ui_config = dict(
            config.ui,
            language="en",
            voice_mode="tts",
            tts_server="azure-tts-v1",
            voice_name="en-US-JennyNeural-Female",
        )
        with (
            patch.object(config, "app", test_app_config),
            patch.object(config, "ui", test_ui_config),
            patch.object(config, "try_save_config", return_value=True),
            patch.object(
                voice,
                "get_all_azure_voices",
                return_value=["en-US-JennyNeural-Female"],
            ),
            patch("app.services.webui_task.submit_generation") as submit,
        ):
            app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
            app.session_state["ui_language"] = "en"
            app.session_state["current_page"] = "create"
            app.session_state["current_generation_task_id"] = task_id
            app.run()
            assert [str(item.value) for item in app.exception] == []

            retry_button = _widget_by_key(
                app.button, f"retry_task_snapshot_{task_id}"
            )
            assert retry_button.disabled is True
            submit.assert_not_called()
    finally:
        sm.state.delete_task(task_id)
        shutil.rmtree(task_path, ignore_errors=True)
