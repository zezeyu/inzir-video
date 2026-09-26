from app.services import quick_publish


def test_build_publish_text_joins_title_script_and_hashtags():
    text = quick_publish.build_publish_text(
        "春季焕新案例",
        "这是一条视频文案。",
        ["汽车托运", "#武汉汽车托运", "汽车托运"],
    )
    assert text == "春季焕新案例\n\n这是一条视频文案。\n\n#汽车托运 #武汉汽车托运"


def test_build_publish_text_normalizes_string_terms_and_caps_hashtags():
    text = quick_publish.build_publish_text(
        "标题",
        "正文",
        "a，b, c\n#d",
        max_hashtags=2,
    )
    assert text == "标题\n\n正文\n\n#a #b"


def test_build_publish_text_handles_empty_parts():
    assert quick_publish.build_publish_text("", "", None) == ""
    assert quick_publish.build_publish_text("", "只有正文", []) == "只有正文"
    assert quick_publish.build_publish_text("只有标题", "", "") == "只有标题"


def test_publish_platforms_only_link_to_official_creator_pages():
    for platform in quick_publish.PUBLISH_PLATFORMS.values():
        assert platform["url"].startswith("https://")
        assert platform["label_key"].startswith("Publish Platform")


def test_generate_publish_text_composes_ai_metadata(monkeypatch):
    captured = {}

    def fake_social_metadata(video_subject, video_script, language, platform):
        captured.update(
            subject=video_subject,
            script=video_script,
            language=language,
            platform=platform,
        )
        return {
            "title": "30 天旧房焕新",
            "caption": "采光差、收纳少的老房怎么改？看这一条就够了。",
            "hashtags": ["#旧房改造", "#装修前后对比"],
        }

    monkeypatch.setattr(
        "app.services.llm.generate_social_metadata", fake_social_metadata
    )
    text = quick_publish.generate_publish_text(
        "老房焕新记", "这是一条视频文案。", platform_id="xiaohongshu"
    )
    assert captured["platform"] == "xiaohongshu"
    assert text == (
        "30 天旧房焕新\n\n采光差、收纳少的老房怎么改？看这一条就够了。"
        "\n\n#旧房改造 #装修前后对比"
    )


def test_generate_publish_text_requires_content():
    assert quick_publish.generate_publish_text("", "") == ""
