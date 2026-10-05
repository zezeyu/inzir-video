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


def test_platform_spec_reuses_llm_platform_limits():
    """限额只维护一份：快捷发布读的就是大模型层各平台的定义。"""
    from app.services import llm

    for platform_id, platform in quick_publish.PUBLISH_PLATFORMS.items():
        spec = quick_publish.platform_spec(platform_id)
        expected = llm.SOCIAL_PLATFORMS[platform["social"]]
        assert spec == {
            "title_max": expected["title_max"],
            "caption_max": expected["caption_max"],
            "hashtag_count": expected["hashtag_count"],
        }
    # 未知平台按抖音兜底，不允许返回空限额。
    assert quick_publish.platform_spec("unknown") == quick_publish.platform_spec(
        "douyin"
    )


def test_build_platform_publish_text_clips_title_caption_and_hashtags():
    """默认文案就要守平台限制：标题/正文裁剪，话题数量按平台取。"""
    long_title = "老" * 60
    long_script = "文" * 1200
    text = quick_publish.build_platform_publish_text(
        long_title,
        long_script,
        ["装修", "旧房改造", "武汉"],
        "xiaohongshu",
    )
    title, caption, hashtags = text.split("\n\n")

    assert len(title) == 20  # 小红书标题上限
    assert len(caption) == 1000  # 小红书正文上限
    assert hashtags == "#装修 #旧房改造 #武汉"


def test_generate_publish_text_clips_overlong_ai_metadata(monkeypatch):
    """模型不守规矩时也要按平台上限裁一次，复制出去能直接发。"""
    monkeypatch.setattr(
        "app.services.llm.generate_social_metadata",
        lambda **kwargs: {
            "title": "超" * 80,
            "caption": "长" * 1500,
            "hashtags": [f"#标签{index}" for index in range(12)],
        },
    )
    text = quick_publish.generate_publish_text(
        "标题", "正文", platform_id="kuaishou"
    )
    title, caption, hashtags = text.split("\n\n")

    assert len(title) == 30  # 快手标题上限
    assert len(caption) == 1000
    assert len(hashtags.split(" ")) == 5  # 快手话题数上限


def test_detect_platform_hint_matches_supported_platforms():
    """主题里提到平台名时能识别出发布平台，供画幅建议联动。"""
    assert quick_publish.detect_platform_hint("给我们的装修公司做一条抖音宣传视频") == "douyin"
    assert quick_publish.detect_platform_hint("发视频号的工地巡检视频") == "channels"
    assert quick_publish.detect_platform_hint("小红书种草文案") == "xiaohongshu"
    assert quick_publish.detect_platform_hint("快手同城探店") == "kuaishou"
    assert quick_publish.detect_platform_hint("来一条英文 douyin video") == "douyin"


def test_detect_platform_hint_ignores_unrelated_text():
    assert quick_publish.detect_platform_hint("") == ""
    assert quick_publish.detect_platform_hint("装修案例宣传") == ""
    assert quick_publish.detect_platform_hint("聊聊视频剪辑技巧") == ""


def test_detect_aspect_hint_prefers_landscape_signals():
    """横屏信号优先于平台信号：四家平台默认竖屏，横屏词覆盖之。"""
    assert quick_publish.detect_aspect_hint("做一条横屏品牌宣传片") == "landscape"
    assert quick_publish.detect_aspect_hint("发B站的深度测评") == "landscape"
    assert quick_publish.detect_aspect_hint("YouTube 频道封面视频") == "landscape"
    assert quick_publish.detect_aspect_hint("16:9 宽屏企业介绍") == "landscape"


def test_detect_aspect_hint_portrait_for_platform_mentions():
    assert quick_publish.detect_aspect_hint("抖音装修案例视频") == "portrait"
    assert quick_publish.detect_aspect_hint("小红书探店") == "portrait"


def test_detect_aspect_hint_empty_without_signals():
    assert quick_publish.detect_aspect_hint("") == ""
    assert quick_publish.detect_aspect_hint("给装修公司做宣传") == ""


def test_build_platform_publish_text_from_metadata_uses_generated_fields():
    """任务产物里的发布元数据直接组装平台文案，并按上限裁剪。"""
    metadata = {
        "title": "题" * 40,
        "caption": "文" * 1200,
        "hashtags": ["装修", "旧房改造", "工地巡检"],
    }
    text = quick_publish.build_platform_publish_text_from_metadata(
        metadata, "xiaohongshu"
    )
    title, caption, hashtags = text.split("\n\n")

    assert len(title) == 20  # 小红书标题上限
    assert len(caption) == 1000
    assert hashtags == "#装修 #旧房改造 #工地巡检"


def test_build_platform_publish_text_from_metadata_handles_bad_input():
    assert quick_publish.build_platform_publish_text_from_metadata(None, "douyin") == ""
    assert quick_publish.build_platform_publish_text_from_metadata({}, "douyin") == ""
    assert (
        quick_publish.build_platform_publish_text_from_metadata(
            {"title": "", "caption": "", "hashtags": []}, "douyin"
        )
        == ""
    )


def test_build_platform_publish_text_from_metadata_strips_hashtag_marks():
    text = quick_publish.build_platform_publish_text_from_metadata(
        {"title": "标题", "caption": "正文", "hashtags": ["#装修", " 工地 "]},
        "douyin",
    )
    assert text.endswith("#装修 #工地")
