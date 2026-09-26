from app.services import task_failure


def test_failure_guidance_key_maps_known_stages_and_falls_back():
    assert task_failure.failure_guidance_key("audio") == "Failure Guidance Audio"
    assert task_failure.failure_guidance_key("WEBUI_WORKER") == (
        "Failure Guidance Worker"
    )
    assert task_failure.failure_guidance_key(None) == "Failure Guidance Unknown"
    assert task_failure.failure_guidance_key("brand_new_stage") == (
        "Failure Guidance Unknown"
    )


def test_assess_direct_retry_allows_free_and_local_sources():
    for source in ("pexels", "pixabay", "coverr", "local", None, ""):
        result = task_failure.assess_direct_retry(source)
        assert result.can_retry is True
        assert result.block_key is None


def test_assess_direct_retry_blocks_paid_sources():
    for source in (
        "loomloom",
        "metaso_minimax",
        "volcengine_seedance",
        "muapi",
        "ofox",
        "wavespeed",
        "openai_image",
    ):
        result = task_failure.assess_direct_retry(source)
        assert result.can_retry is False
        assert result.block_key == "Retry Blocked Paid Source"


def test_assess_direct_retry_blocks_missing_custom_audio():
    allowed = task_failure.assess_direct_retry(
        "pexels", has_custom_audio=True, custom_audio_available=True
    )
    assert allowed.can_retry is True

    blocked = task_failure.assess_direct_retry(
        "pexels", has_custom_audio=True, custom_audio_available=False
    )
    assert blocked.can_retry is False
    assert blocked.block_key == "Retry Blocked Custom Audio"
