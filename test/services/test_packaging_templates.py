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


def test_rhythm_key_buckets_fast_medium_slow():
    assert pk.get_packaging_template("variety").rhythm_key == "fast"
    assert pk.get_packaging_template("knowledge").rhythm_key == "medium"
    assert pk.get_packaging_template("story").rhythm_key == "slow"


# ---------------------------------------------------------------------------
# 内容自动匹配：一键生成的「智能」体现在这里，必须离线可用
# ---------------------------------------------------------------------------


def test_recommend_quote_content():
    text = "三亚到北京 2000，海口到武汉 1100，汽车托运报价，你想运到哪里？"
    assert pk.recommend_packaging_template(text) == "quote"


def test_recommend_seeding_content():
    text = "这个清洁神器我闭眼入，安利给所有开店的老板，好物推荐"
    assert pk.recommend_packaging_template(text) == "marketing"


def test_recommend_knowledge_content():
    text = "三个方法教你学会门店排班，干货教程，注意这几个细节"
    assert pk.recommend_packaging_template(text) == "knowledge"


def test_recommend_tech_content():
    text = "这台手机的芯片和算法升级了，聊聊人工智能与黑科技"
    assert pk.recommend_packaging_template(text) == "tech"


def test_recommend_vlog_content():
    text = "记录我开店的一天，日常探店 vlog，早餐到打烊"
    assert pk.recommend_packaging_template(text) == "vlog"


def test_recommend_variety_content():
    text = "搞笑挑战整活现场，开箱测评还有反转"
    assert pk.recommend_packaging_template(text) == "variety"


def test_recommend_empty_text_falls_back_to_generic_preset():
    assert pk.recommend_packaging_template("", "") == pk.DEFAULT_PACKAGING_ID


def test_candidates_keep_recommended_first_and_stay_unique():
    candidates = pk.packaging_candidates(subject="汽车托运报价")
    assert candidates[0] == "quote"
    assert sorted(candidates) == sorted(pk.PACKAGING_ORDER)


# ---------------------------------------------------------------------------
# 落参：模板写全，但绝不覆盖用户显式选择
# ---------------------------------------------------------------------------


def test_apply_writes_full_bundle():
    params = _params()
    resolved = pk.apply_packaging_template(params, "marketing")
    preset = pk.PACKAGING_TEMPLATES["marketing"]

    assert resolved == "marketing"
    assert params.packaging_template == "marketing"
    assert params.subtitle_template == preset.subtitle_template
    assert params.voice_template == preset.voice_template
    assert params.video_transition_mode == preset.transition
    assert params.video_clip_duration == preset.clip_duration
    assert params.video_clip_speed == preset.clip_speed
    assert params.bgm_type == preset.bgm_type
    assert params.bgm_volume == preset.bgm_volume
    # 营销带货的观感核心是花字字幕：关键词高亮必须真的落到参数上
    assert params.subtitle_highlight_style


def test_apply_auto_resolves_by_content():
    params = _params(video_subject="汽车托运报价", video_script="三亚到广州 800")
    resolved = pk.apply_packaging_template(params, pk.PACKAGING_ID_AUTO)
    assert resolved == "quote"
    assert params.packaging_template == "quote"


def test_apply_auto_with_unknown_id_also_resolves():
    params = _params(video_script="三个方法教你做门店排班，干货")
    assert pk.apply_packaging_template(params, "bogus-id") == "knowledge"


def test_apply_keeps_explicit_voice_choice():
    params = _params(voice_name="zh-CN-YunxiNeural-Male")
    pk.apply_packaging_template(params, "vlog")
    assert params.voice_name == "zh-CN-YunxiNeural-Male"


def test_apply_keeps_explicit_transition_and_rhythm():
    params = _params(
        video_transition_mode="SlideOut", video_clip_duration=8, video_clip_speed=1.5
    )
    pk.apply_packaging_template(params, "variety")
    assert params.video_transition_mode == "SlideOut"
    assert params.video_clip_duration == 8
    assert params.video_clip_speed == 1.5


def test_apply_keeps_explicit_bgm_settings():
    params = _params(bgm_type="preset", bgm_volume=0.5)
    pk.apply_packaging_template(params, "tech")
    assert params.bgm_type == "preset"
    assert params.bgm_volume == 0.5


def test_apply_respects_subtitle_lock_but_still_sets_rhythm():
    params = _params(subtitle_template="white_outline")
    pk.apply_packaging_template(params, "variety", subtitle_locked=True)
    assert params.subtitle_template == "white_outline"
    # 节奏、转场属于包装要素，用户没动过就照样生效
    assert params.video_clip_duration == pk.PACKAGING_TEMPLATES["variety"].clip_duration
    assert params.video_transition_mode == pk.PACKAGING_TEMPLATES["variety"].transition


def test_apply_respects_cover_title_lock():
    params = _params(title_style="black_gold", cover_title_locked=True)
    pk.apply_packaging_template(params, "quote", title_locked=True)
    assert params.title_style == "black_gold"


def test_apply_sets_title_lines_from_subject():
    params = _params(video_subject="东北到三亚汽车托运")
    pk.apply_packaging_template(params, "quote")
    assert params.title_style == pk.PACKAGING_TEMPLATES["quote"].title_style
    assert params.title_lines
    assert all(len(line) <= 8 for line in params.title_lines)


def test_apply_quote_collects_price_numbers_into_terms():
    params = _params(video_script="三亚到广州 800，三亚到北京 2000", video_terms="托运")
    pk.apply_packaging_template(params, "quote")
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
    assert pk.apply_packaging_template(broken, "quote") == "quote"
    assert broken.packaging_template == "quote"


def test_summary_exposes_display_fields():
    summary = pk.packaging_summary("quote")
    assert summary["id"] == "quote"
    assert summary["icon"]
    assert summary["accent"].startswith("#")
    assert summary["rhythm"] == "fast"
    assert summary["voice_name"]
    assert summary["subtitle_name_key"]
