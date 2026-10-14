"""物流图纸的可复用包装行为。"""

from app.models.schema import VideoParams
from app.services.logistics_template import (
    end_card_image,
    title_image,
    unverified_business_claims,
    uses_ai_footage,
)
from app.services.packaging_templates import PACKAGING_TEMPLATES, apply_packaging_template


def test_logistics_template_uses_profile_safe_headline():
    params = VideoParams(video_subject="某店东北到海南只要999元", video_script="展示车辆装载")
    apply_packaging_template(params, "logistics_route", title_locked=True)
    assert params.title_lines == ["汽车托运服务介绍", "车辆运输服务展示"]
    assert params.title_style == "logistics_red_blue"
    assert params.subtitle_template == "logistics_route_caption"
    assert params.video_transition_mode is None
    assert params.video_clip_duration == 22
    assert PACKAGING_TEMPLATES["logistics_route"].shot_durations == (
        5.4, 21.5, 4.3, 3.8, 9.2, 3.3
    )


def test_logistics_title_and_card_are_full_frame():
    title = title_image(["汽车托运", "运输服务"], (540, 960))
    card = end_card_image("", (540, 960), ai_generated=True)
    assert title.size == card.size == (540, 960)
    assert title.getpixel((0, 0))[3] == 0
    assert card.getpixel((0, 0)) == (0, 0, 0)


def test_ai_footage_detection():
    assert uses_ai_footage(VideoParams(video_subject="物流", video_source="wavespeed"))
    assert uses_ai_footage(VideoParams(video_subject="物流", video_source="local", ai_fill_missing=True))
    assert not uses_ai_footage(VideoParams(video_subject="物流", video_source="local"))


def test_unverified_price_and_phone_do_not_reach_video():
    assert unverified_business_claims("汽车托运报价 2000元，电话 13800138000", None) == [
        "2000元", "13800138000"
    ]
    assert unverified_business_claims("实拍车辆运输服务", None) == []
