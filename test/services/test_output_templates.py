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
        "viral_seeding",
        "knowledge_card",
        "classic",
        "bold_pop",
        "knowledge",
        "emotional",
        "marketing",
        "hot_quote",
        "white_outline",
        "tech_neon",
        # 干净风格包装模板（2026-10-06：干净大方 / 快剪同款）
        "clean_safe",
        "beat_plain",
        # 2026-10-09 Muse a060a01 加 furniture_bottom，但漏改稳定 ID 期望列表
        # （ENG-1783 跟踪）。本批重新补上。
        "furniture_bottom",
        # 2026-10-11 物流模板：logistics_quote（蓝）、hot_quote_red（爆款）
        "logistics_quote",
        "hot_quote_red",
        "logistics_route_caption",
        "logistics_yellow_caption",
    }
    assert set(output_templates.VOICE_TEMPLATES) == {
        "friendly_owner",
        "pro_narrator",
        "energetic_seeding",
        "calm_boss",
        "hot_pitch",
    }


def test_fancy_templates_enable_highlight_engine():
    """高级模板 A/C（P1）必须开启花字强调并给出明确风格。"""
    viral = output_templates.get_subtitle_template("viral_seeding")
    assert viral.params["subtitle_highlight_style"] == "block"
    assert viral.params["subtitle_highlight_color"] == "#FF3B30"
    assert viral.params["subtitle_animation"] == "pop_spring"

    knowledge = output_templates.get_subtitle_template("knowledge_card")
    assert knowledge.params["subtitle_highlight_style"] == "marker"
    assert knowledge.params["subtitle_highlight_color"] == "#FFE066"
    assert knowledge.params["subtitle_keyword_color"] == "#2563EB"
    assert knowledge.params["rounded_subtitle_background"] is True

    for template in output_templates.SUBTITLE_TEMPLATES.values():
        style = template.params.get("subtitle_highlight_style")
        assert style in (None, "block", "marker", "color")


def test_unknown_template_falls_back_to_defaults():
    assert output_templates.get_subtitle_template("not-a-template").id == (
        output_templates.DEFAULT_SUBTITLE_TEMPLATE_ID
    )
    assert output_templates.get_voice_template(None).id == (
        output_templates.DEFAULT_VOICE_TEMPLATE_ID
    )
