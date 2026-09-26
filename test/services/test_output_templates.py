from app.models.schema import VideoParams
from app.services import output_templates

# WebUI 配音控件的固定可选项（Main.py 中的 voice_rate_options / voice_volume_options）。
VOICE_RATE_OPTIONS = [0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.5, 1.8, 2.0]
VOICE_VOLUME_OPTIONS = [0.6, 0.8, 1.0, 1.2, 1.5, 2.0, 3.0, 4.0, 5.0]


def test_subtitle_template_params_are_valid_video_params_fields():
    video_fields = set(VideoParams.model_fields)
    for template in output_templates.SUBTITLE_TEMPLATES.values():
        assert template.id in output_templates.SUBTITLE_TEMPLATES
        assert template.name_key.startswith("Subtitle Template")
        assert template.params
        assert set(template.params) <= video_fields
        assert template.params.get("subtitle_enabled") is True


def test_voice_template_values_fit_webui_options():
    for template in output_templates.VOICE_TEMPLATES.values():
        assert template.name_key.startswith("Voice Template")
        assert template.voice_name
        assert template.voice_rate in VOICE_RATE_OPTIONS
        assert template.voice_volume in VOICE_VOLUME_OPTIONS
        assert template.tts_server == "azure-tts-v1"


def test_template_ids_are_stable_business_ids():
    assert set(output_templates.SUBTITLE_TEMPLATES) == {
        "classic",
        "bold_pop",
        "knowledge",
        "emotional",
        "marketing",
    }
    assert set(output_templates.VOICE_TEMPLATES) == {
        "friendly_owner",
        "pro_narrator",
        "energetic_seeding",
        "calm_boss",
    }


def test_unknown_template_falls_back_to_defaults():
    assert output_templates.get_subtitle_template("not-a-template").id == (
        output_templates.DEFAULT_SUBTITLE_TEMPLATE_ID
    )
    assert output_templates.get_voice_template(None).id == (
        output_templates.DEFAULT_VOICE_TEMPLATE_ID
    )
