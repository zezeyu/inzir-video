import io
import json
import zipfile

from app.services import diagnostics


def test_mask_config_hides_secret_values_but_keeps_names():
    masked = diagnostics.mask_config(
        {
            "openai_api_key": "sk-abcdefghijklmnop",
            "upload_post_token": "super-secret-token",
            "video_subject": "普通文本",
            "nested": {"pexels_api_key": "pexels-12345678", "threads": 2},
        }
    )
    assert masked["openai_api_key"] == "******"
    assert masked["upload_post_token"] == "******"
    assert masked["video_subject"] == "普通文本"
    assert masked["nested"]["pexels_api_key"] == "******"
    assert masked["nested"]["threads"] == 2


def test_mask_text_redacts_key_shaped_values_in_free_text():
    text = (
        "request failed with Authorization: Bearer abcdef123456 "
        "and api_key=sk-abcdefghijklmnop for debugging"
    )
    masked = diagnostics.mask_text(text)
    assert "abcdef123456" not in masked
    assert "sk-abcdefghijklmnop" not in masked
    assert "request failed" in masked


def test_collect_diagnostics_reports_key_status_without_values():
    result = diagnostics.collect_diagnostics(
        project_name="引知智影",
        project_version="1.0.0",
        config_app={
            "openai_api_key": "sk-secret-value-123456",
            "empty_key": "   ",
            "video_source": "pexels",
        },
        config_system={},
        ffmpeg_ready=True,
        ffmpeg_binary="/usr/bin/ffmpeg",
        task_summaries=[
            {
                "task_id": "t1",
                "state": 3,
                "failed_stage": "audio",
                "error": "tts timeout with sk-secret-value-123456",
            }
        ],
    )
    assert result["provider_keys"]["total"] == 2
    assert result["provider_keys"]["configured"] == 1
    assert result["tasks"]["recent_failures"][0]["failed_stage"] == "audio"
    assert "sk-secret-value-123456" not in json.dumps(result, ensure_ascii=False)
    assert result["config"]["openai_api_key"] == "******"


def test_diagnostics_zip_contains_no_secrets_anywhere():
    secret = "sk-super-secret-key-1234567890"
    result = diagnostics.collect_diagnostics(
        project_name="引知智影",
        project_version="1.0.0",
        config_app={"openai_api_key": secret},
        config_system={},
        ffmpeg_ready=False,
        task_summaries=[],
    )
    package = diagnostics.build_diagnostics_zip(
        result,
        log_lines=[f"retry with api_key={secret}", "normal log line"],
    )

    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        names = set(archive.namelist())
        assert names == {"diagnostics.json", "recent-log.txt", "README.txt"}
        combined = b"".join(
            archive.read(name) for name in names
        ).decode("utf-8", errors="replace")

    assert secret not in combined
    assert "normal log line" in combined


def test_read_log_tail_returns_latest_file_tail(tmp_path):
    log_file = tmp_path / "inzir-video.log"
    log_file.write_text(
        "\n".join(f"line {index}" for index in range(10)), encoding="utf-8"
    )

    lines = diagnostics.read_log_tail(str(tmp_path), max_lines=3)
    assert lines == ["line 7", "line 8", "line 9"]
    assert diagnostics.read_log_tail(str(tmp_path / "missing")) == []
