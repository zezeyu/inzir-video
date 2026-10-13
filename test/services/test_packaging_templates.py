"""智能包装模板：预设完整性、内容自动匹配、落参规则与用户选择优先。"""

from app.models.schema import VideoParams
from app.services import packaging_templates as pk
from app.services import output_templates, text_templates
from app.services.video import VideoTransitionMode


def _params(**kwargs) -> VideoParams:
    base = {"video_subject": "装修公司工地巡检", "video_script": ""}
    base.update(kwargs)
    return VideoParams(**base)


# ---------------------------------------------------------------------------
# 预设本身必须自洽：任何引用失效都会在成片阶段才暴露，代价很高
# ---------------------------------------------------------------------------


def test_every_preset_references_real_assets():
    for preset in pk.PACKAGING_TEMPLATES.values():
        assert preset.subtitle_template in output_templates.SUBTITLE_TEMPLATES
        assert preset.voice_template in output_templates.VOICE_TEMPLATES
        assert preset.title_style in ("", *text_templates.TEXT_TEMPLATES.keys())
        if preset.transition:
            assert preset.transition in {mode.value for mode in VideoTransitionMode}
        assert preset.clip_duration >= 1
        assert 0 < preset.clip_speed <= 2
        # 无 BGM 时（bgm_type=none）音量必须为 0，其余 (0,1]。
        if preset.bgm_type == "none":
            assert preset.bgm_volume == 0
        else:
            assert 0 < preset.bgm_volume <= 1
        assert preset.name_key and preset.desc_key and preset.icon


def test_packaging_order_covers_every_preset_exactly_once():
    assert set(pk.PACKAGING_ORDER) == set(pk.PACKAGING_TEMPLATES)
    assert len(pk.PACKAGING_ORDER) == len(set(pk.PACKAGING_ORDER))


def test_packaging_option_ids_puts_auto_first():
    options = pk.packaging_option_ids()
    assert options[0] == pk.PACKAGING_ID_AUTO
    assert set(options[1:]) == set(pk.PACKAGING_ORDER)
    assert pk.packaging_option_ids(include_auto=False) == list(pk.PACKAGING_ORDER)


def test_unknown_id_falls_back_to_default_without_raising():
    fallback = pk.get_packaging_template("不存在的模板")
    assert fallback.id == pk.DEFAULT_PACKAGING_ID
    assert pk.get_packaging_template(None).id == pk.DEFAULT_PACKAGING_ID
    assert pk.get_packaging_template("").id == pk.DEFAULT_PACKAGING_ID


def test_rhythm_key_buckets_cover_survivors():
    # 2026-10-13：9 模板下线后仅剩 fast/medium 两档；slow 档随 story 一起下线。
    assert pk.get_packaging_template("price_crash").rhythm_key == "fast"
    assert pk.get_packaging_template("beat_story").rhythm_key == "fast"
    assert pk.get_packaging_template("knowledge").rhythm_key == "medium"
    assert pk.get_packaging_template("clean_news").rhythm_key == "medium"
    assert pk.get_packaging_template("home_vlog").rhythm_key == "medium"


# ---------------------------------------------------------------------------
# 内容自动匹配：一键生成的「智能」体现在这里，必须离线可用
# ---------------------------------------------------------------------------


def test_recommend_quote_content():
    text = "三亚到北京 2000，海口到武汉 1100，汽车托运报价，你想运到哪里？"
    assert pk.recommend_packaging_template(text) == "price_crash"


def test_recommend_seeding_content():
    text = "这个清洁神器我闭眼入，安利给所有开店的老板，好物推荐"
    assert pk.recommend_packaging_template(text) == "beat_story"


def test_recommend_knowledge_content():
    text = "三个方法教你学会门店排班，干货教程，注意这几个细节"
    assert pk.recommend_packaging_template(text) == "knowledge"


def test_recommend_tech_content():
    text = "这台手机的芯片和算法升级了，聊聊人工智能与黑科技"
    assert pk.recommend_packaging_template(text) == "clean_news"


def test_recommend_vlog_content():
    text = "记录我开店的一天，日常探店 vlog，早餐到打烊"
    assert pk.recommend_packaging_template(text) == "home_vlog"


def test_recommend_variety_content():
    text = "搞笑挑战整活现场，开箱测评还有反转"
    assert pk.recommend_packaging_template(text) == "beat_story"


def test_recommend_empty_text_falls_back_to_generic_preset():
    assert pk.recommend_packaging_template("", "") == pk.DEFAULT_PACKAGING_ID


def test_candidates_keep_recommended_first_and_stay_unique():
    candidates = pk.packaging_candidates(subject="汽车托运报价")
    assert candidates[0] == "price_crash"
    assert sorted(candidates) == sorted(pk.PACKAGING_ORDER)


# ---------------------------------------------------------------------------
# 落参：模板写全，但绝不覆盖用户显式选择
# ---------------------------------------------------------------------------


def test_apply_writes_full_bundle():
    params = _params()
    resolved = pk.apply_packaging_template(params, "price_crash")
    preset = pk.PACKAGING_TEMPLATES["price_crash"]

    assert resolved == "price_crash"
    assert params.packaging_template == "price_crash"
    assert params.subtitle_template == preset.subtitle_template
    assert params.voice_template == preset.voice_template
    assert params.video_transition_mode == preset.transition
    assert params.video_clip_duration == preset.clip_duration
    assert params.video_clip_speed == preset.clip_speed
    assert params.bgm_type == preset.bgm_type
    assert params.bgm_volume == preset.bgm_volume
    # 价格直降的观感核心是花字字幕：关键词高亮必须真的落到参数上
    assert params.subtitle_highlight_style


def test_apply_auto_resolves_by_content():
    params = _params(video_subject="汽车托运报价", video_script="三亚到广州 800")
    resolved = pk.apply_packaging_template(params, pk.PACKAGING_ID_AUTO)
    assert resolved == "price_crash"
    assert params.packaging_template == "price_crash"


def test_apply_auto_with_unknown_id_also_resolves():
    params = _params(video_script="三个方法教你做门店排班，干货")
    assert pk.apply_packaging_template(params, "bogus-id") == "knowledge"


def test_apply_keeps_explicit_voice_choice():
    params = _params(voice_name="zh-CN-YunxiNeural-Male")
    pk.apply_packaging_template(params, "home_vlog")
    assert params.voice_name == "zh-CN-YunxiNeural-Male"


def test_apply_keeps_explicit_transition_and_rhythm():
    params = _params(
        video_transition_mode="SlideOut", video_clip_duration=8, video_clip_speed=1.5
    )
    pk.apply_packaging_template(params, "beat_story")
    assert params.video_transition_mode == "SlideOut"
    assert params.video_clip_duration == 8
    assert params.video_clip_speed == 1.5


def test_apply_keeps_explicit_bgm_settings():
    params = _params(bgm_type="preset", bgm_volume=0.5)
    pk.apply_packaging_template(params, "clean_news")
    assert params.bgm_type == "preset"
    assert params.bgm_volume == 0.5


def test_apply_respects_subtitle_lock_but_still_sets_rhythm():
    params = _params(subtitle_template="white_outline")
    # 2026-10-13：原 variety 已下线；price_crash 同为快节奏且有真实转场，
    # 保持本测试"用户没动过的转场照样生效"的原意。
    pk.apply_packaging_template(params, "price_crash", subtitle_locked=True)
    assert params.subtitle_template == "white_outline"
    # 节奏、转场属于包装要素，用户没动过就照样生效
    assert params.video_clip_duration == pk.PACKAGING_TEMPLATES["price_crash"].clip_duration
    assert params.video_transition_mode == pk.PACKAGING_TEMPLATES["price_crash"].transition


def test_apply_respects_cover_title_lock():
    params = _params(title_style="black_gold", cover_title_locked=True)
    pk.apply_packaging_template(params, "price_crash", title_locked=True)
    assert params.title_style == "black_gold"


def test_apply_sets_title_lines_from_subject():
    params = _params(video_subject="东北到三亚汽车托运")
    pk.apply_packaging_template(params, "price_crash")
    assert params.title_style == pk.PACKAGING_TEMPLATES["price_crash"].title_style
    assert params.title_lines
    assert all(len(line) <= 8 for line in params.title_lines)


def test_apply_quote_collects_price_numbers_into_terms():
    params = _params(video_script="三亚到广州 800，三亚到北京 2000", video_terms="托运")
    pk.apply_packaging_template(params, "price_crash")
    assert "800" in params.video_terms
    assert "2000" in params.video_terms
    assert "托运" in params.video_terms


def test_apply_never_crashes_on_broken_params():
    class _Broken:
        video_subject = "报价"
        video_script = "价格 500"
        video_clip_duration = "abc"
        video_clip_speed = None
        bgm_type = "random"
        bgm_volume = "bad"

    broken = _Broken()
    assert pk.apply_packaging_template(broken, "price_crash") == "price_crash"
    assert broken.packaging_template == "price_crash"


def test_summary_exposes_display_fields():
    summary = pk.packaging_summary("price_crash")
    assert summary["id"] == "price_crash"
    assert summary["icon"]
    assert summary["accent"].startswith("#")
    assert summary["rhythm"] == "fast"
    assert summary["voice_name"]
    assert summary["subtitle_name_key"]


# ---------------------------------------------------------------------------
# 干净大方 / 快剪同款：智能包装前两个「规格化模板」（2026-10-06）
# ---------------------------------------------------------------------------


def _font_file_exists(font_name: str) -> bool:
    import os

    from app.utils import utils

    return os.path.isfile(os.path.join(utils.font_dir(), font_name))


def test_clean_news_applies_clean_safe_subtitle_bundle():
    params = _params()
    pk.apply_packaging_template(params, "clean_news")

    assert params.subtitle_template == "clean_safe"
    assert params.font_name == "SourceHanSansCN-Medium.otf"
    assert _font_file_exists(params.font_name)
    assert params.subtitle_position == "safe_bottom"
    assert params.subtitle_animation == "fade"
    assert params.font_size == 65
    assert params.stroke_width == 1.6
    # 规格要求「字幕主文字字号统一」：分级必须关闭。
    assert params.subtitle_emphasis_grading is False
    assert params.title_style == "clean_top"
    assert params.video_transition_mode == VideoTransitionMode.fade_in.value


def test_beat_story_applies_reference_video_bundle():
    params = _params()
    pk.apply_packaging_template(params, "beat_story")

    assert params.subtitle_template == "beat_plain"
    # 参考片字幕为衬线体（宋体），非黑体。
    assert params.font_name == "SourceHanSerifCN-Bold.otf"
    assert _font_file_exists(params.font_name)
    # 参考片字幕带实测在 76-80% 高度（底部安全区上沿）。
    assert params.subtitle_position == "custom"
    assert 75 <= params.custom_position <= 82
    assert params.subtitle_animation == "fade"
    assert params.font_size == 68
    assert params.stroke_color == "#000000"
    assert params.stroke_width == 2.0
    # 参考片实测全片同字号：分级必须关闭。
    assert params.subtitle_emphasis_grading is False
    # 参考片镜头全部硬切：模板不得写入任何转场。
    assert params.video_transition_mode in (None, "", "None")
    assert params.video_clip_duration == 2
    assert params.title_style == "open_headline"


def test_clean_templates_title_specs_follow_user_rules():
    clean_top = text_templates.get_text_template("clean_top")
    open_headline = text_templates.get_text_template("open_headline")

    # 标题字号 = 正文字号的 1.6 倍：65 * 1.6 / 1080 ≈ 0.096，允许 ±10%。
    assert clean_top.banner == "plain"
    assert clean_top.relative_size is not None
    assert abs(clean_top.relative_size - 65 * 1.6 / 1080) < 0.010
    # 标题放上方区域，距顶 15-22%。
    assert 0.15 <= clean_top.y_ratio <= 0.22
    assert clean_top.animation == "breathe"
    assert clean_top.stroke_width == 0  # 不加厚重粗描边，用柔和阴影

    # 开头大标题：短时显示（参考片约 5.5s）后交给底部字幕。
    assert open_headline.banner == "plain"
    assert open_headline.display_seconds is not None
    assert 4 <= open_headline.display_seconds <= 8
    assert open_headline.animation == "fade_in"


def test_recommend_matches_custom_home_and_brand_promo():
    assert pk.recommend_packaging_template("全屋定制设计案例", "全屋定制") == "beat_story"
    assert pk.recommend_packaging_template("品牌形象介绍", "企业宣传片") == "clean_news"


def test_new_presets_are_first_in_gallery_order():
    options = pk.packaging_option_ids()
    # 2026-10-10：热门 5 模板置顶（反推视频2 + 4 个热门剪辑模板）。
    # 2026-10-12：furniture_talk/logistics_blue/logistics_pop 已下线（用户验收不通过），
    # 置顶位顺延。
    # 2026-10-13：用户验收下线 9 模板，仅剩 5 个。
    assert options[:5] == [
        "auto",
        "price_crash",
        "home_vlog",
        "clean_news",
        "beat_story",
    ]
    for gone in (
        "furniture_talk", "logistics_blue", "logistics_pop",
        "marketing", "product_fast", "story_emotional", "story",
        "tech", "tutorial_pro", "variety", "vlog", "quote",
    ):
        assert gone not in options
