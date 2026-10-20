"""物流图纸的可复用包装行为。"""

from app.models.schema import VideoParams
from app.services.logistics_template import (
    split_caption_cues,
    title_image,
    unverified_business_claims,
    uses_ai_footage,
)
from app.services.packaging_templates import PACKAGING_TEMPLATES, apply_packaging_template


def test_logistics_template_uses_profile_safe_headline():
    params = VideoParams(video_subject="某店东北到海南只要999元", video_script="展示车辆装载")
    apply_packaging_template(params, "logistics_route")
    assert params.title_lines == []
    assert params.title_style == "logistics_red_blue"
    assert params.subtitle_template == "logistics_route_caption"
    assert params.video_transition_mode is None
    assert params.video_clip_duration == 22
    assert PACKAGING_TEMPLATES["logistics_route"].shot_durations == (
        5.4, 21.5, 4.3, 3.8, 9.2, 3.3
    )


def test_title_review_uses_confirmed_script_instead_of_placeholder():
    from app.services.packaging_templates import review_packaging_title

    params = VideoParams(
        video_subject="东北到海南汽车托运多少钱",
        video_script="跨省托运一辆车，费用到底差在哪？车型和线路都会影响报价。",
        packaging_template="logistics_yellow_blue",
    )
    apply_packaging_template(params, "logistics_yellow_blue")
    assert params.title_lines == []
    assert review_packaging_title(params, params.video_script)
    assert params.title_lines == ["跨省托运一辆车", "费用到底差在哪"]
    assert "主题亮点" not in params.title_lines


def test_title_review_rejects_unusable_copy_before_render():
    from app.services.packaging_templates import review_packaging_title

    params = VideoParams(
        video_subject="东北到海南2000元起",
        packaging_template="logistics_yellow_blue",
    )
    params.title_lines = ["主题亮点", "重点呈现"]
    assert not review_packaging_title(params, "私信我了解更多")
    assert params.title_lines == []


def test_title_review_also_covers_auto_selected_title_style():
    from app.services.packaging_templates import review_packaging_title

    params = VideoParams(video_subject="跨省托运服务", packaging_template="auto")
    params.title_style = "logistics_red_blue"
    assert review_packaging_title(params, "跨省托运一辆车，费用到底差在哪？")
    assert "".join(params.title_lines) == "跨省托运一辆车费用到底差在哪"


def test_long_director_title_keeps_complete_meaning_and_fits_safety_area():
    from app.services.packaging_templates import _heuristic_title_lines

    subject = "同样跑长途为什么汽车托运报价能差这么多"
    lines = _heuristic_title_lines(subject)
    assert "".join(lines) == subject
    assert len(lines) == 2
    params = VideoParams(video_subject="汽车托运报价差异", video_script="讲清运输方式")
    params.director_plan = {"title_text": subject, "script": "讲清运输方式"}
    apply_packaging_template(params, "logistics_route")
    assert "".join(params.title_lines) == subject
    from app.services.logistics_template import title_image, yellow_blue_title_image

    for renderer in (title_image, yellow_blue_title_image):
        image = renderer(lines, (720, 1280))
        assert image.getbbox() is not None
        assert image.getbbox()[0] >= 0.07 * 720
        assert image.getbbox()[2] <= 0.94 * 720


def test_yellow_blue_template_registered():
    from client_api import engine

    params = VideoParams(video_subject="室内装修设计亮点", video_script="讲空间布局")
    apply_packaging_template(params, "logistics_yellow_blue")
    assert params.title_style == "logistics_yellow_blue"
    assert params.subtitle_template == "logistics_yellow_caption"
    assert params.custom_position == 81
    assert "".join(params.title_lines) == "室内装修设计亮点"
    assert engine.zh(PACKAGING_TEMPLATES["logistics_yellow_blue"].name_key) == "黄蓝撞色"
    assert params.video_transition_mode is None


def test_yellow_blue_title_centers_one_or_two_rows():
    from app.services.logistics_template import yellow_blue_title_image

    for size in ((720, 1280), (1080, 1920)):
        w, h = size
        board_center = (.135 * h + .235 * h) / 2
        for lines in (["装修空间更通透"], ["装修空间", "更通透"]):
            image = yellow_blue_title_image(lines, size).convert("RGB")
            # 白色字芯独立于黄板和蓝描边，可以直接量出可见文字的边界。
            pixels = image.load()
            rows = []
            for y in range(int(.13 * h), int(.25 * h)):
                xs = [x for x in range(int(.08 * w), int(.92 * w))
                      if min(pixels[x, y]) > 235]
                if xs:
                    rows.append((y, min(xs), max(xs)))
            assert rows
            assert abs((rows[0][0] + rows[-1][0]) / 2 - board_center) < .012 * h
            assert abs((min(row[1] for row in rows) + max(row[2] for row in rows)) / 2 - w / 2) < .012 * w


def test_logistics_title_is_full_frame():
    title = title_image(["汽车托运", "运输服务"], (540, 960))
    assert title.size == (540, 960)
    assert title.getpixel((0, 0))[3] == 0


def test_ai_footage_detection():
    assert uses_ai_footage(VideoParams(video_subject="物流", video_source="wavespeed"))
    assert uses_ai_footage(VideoParams(video_subject="物流", video_source="local", ai_fill_missing=True))
    assert not uses_ai_footage(VideoParams(video_subject="物流", video_source="local"))


def test_unverified_price_and_phone_do_not_reach_video():
    assert unverified_business_claims("汽车托运报价 2000元，电话 13800138000", None) == [
        "2000元", "13800138000"
    ]
    assert unverified_business_claims("实拍车辆运输服务", None) == []


def test_data_discipline_only_blocks_ai_authored_copy():
    """2026-10-14 分流：AI 编档案外数据照拦；用户手填=数据主人放行。"""
    from app.services.logistics_template import should_reject_unverified_claims

    off_profile = "汽车托运报价 2000元，电话 13800138000"
    # AI 生成（没手填）：档案外报价/电话 → 拦
    assert should_reject_unverified_claims(off_profile, None, user_authored=False)
    # 用户手填：数据主人，放行
    assert not should_reject_unverified_claims(off_profile, None, user_authored=True)
    # AI 生成但干净：放行
    assert not should_reject_unverified_claims("实拍车辆运输服务", None, user_authored=False)


def test_user_authored_title_keeps_own_price():
    """用户手填文案的标题含自己的价格/线路也放行（原硬闸会拦）。"""
    from app.services.packaging_templates import review_packaging_title

    params = VideoParams(
        video_subject="我的托运价格",
        video_script="东北到三亚托运 2500元，电话 13800138000。",
        packaging_template="logistics_yellow_blue",
    )
    assert review_packaging_title(params, params.video_script, user_authored=True)
    assert params.title_lines
    # 同样的文案走 AI 生成路径：标题仍安全——不许把档案外数字放进标题
    params2 = VideoParams(
        video_subject="我的托运价格",
        packaging_template="logistics_yellow_blue",
    )
    assert review_packaging_title(
        params2, "东北到三亚托运 2500元，电话 13800138000。", user_authored=False
    )
    chosen = "".join(params2.title_lines or [])
    assert "2500" not in chosen and "13800138000" not in chosen


def test_long_subtitle_is_split_into_short_timed_cues():
    from app.services.video import wrap_text

    content = "从华北到华南的长途干线每天发车全程都有专人跟进车辆到达之后第一时间电话通知提车"
    cues = split_caption_cues([([1.0, 7.0], content)])
    assert len(cues) >= 4
    assert "".join(text for _, text in cues) == content
    assert all(len(text) <= 10 for _, text in cues)
    assert cues[0][0][0] == 1.0
    assert cues[-1][0][1] == 7.0
    assert all(left[0][1] == right[0][0] for left, right in zip(cues, cues[1:]))
    assert all(
        wrap_text(text, 1080 * 0.8, "resource/fonts/SourceHanSansCN-Bold.otf", 82)[0].count("\n") <= 1
        for _, text in cues
    )
    bilingual = "ABC Logistics，车辆正在装载"
    assert "".join(text for _, text in split_caption_cues([([0.0, 2.0], bilingual)])) == bilingual


def test_logistics_director_keeps_two_row_title_clear():
    from app.services import director

    prompts = []
    def fake_llm(prompt):
        prompts.append(prompt)
        return ('{"sentences":[{"id":"s1","text":"车辆正在装载"}],'
                '"title_segments":[{"start_sec":1,"lines":["额外标题"]}],'
                '"sticker_segments":[{"start_sec":1,"end_sec":3}],'
                '"keyword_effects":[{"keyword":"装载","style":"effect_yellow_quote"}]}')

    plan = director.generate_director_plan(
        "车辆运输服务", packaging_id="logistics_route", llm_fn=fake_llm,
        max_attempts=1,
    )
    assert plan is not None
    assert (plan.title_segments, plan.sticker_segments, plan.keyword_effects) == ([], [], [])
    assert "上方已有持续显示的两排红蓝标题" in prompts[0]


def test_logistics_director_retries_long_sentence():
    from app.services import director

    responses = iter([
        '{"sentences":[{"text":"这是一段完全没有断句而且超过十六个汉字的口播文案"}]}',
        '{"sentences":[{"text":"车辆正在装载"}]}',
    ])
    plan = director.generate_director_plan(
        "车辆运输服务", packaging_id="logistics_route",
        llm_fn=lambda _prompt: next(responses), max_attempts=2,
    )
    assert plan is not None
    assert [sentence.text for sentence in plan.sentences] == ["车辆正在装载"]
