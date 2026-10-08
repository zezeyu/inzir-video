"""文案接地守护：宽泛主题必须锁在自家生意上，垃圾存储名不进提示词。

来源：用户实测「知识科普」被写成儿童电路实验（店是汽车托运），成片
门不对题——文案生成只拿到主题四个字，与商家档案完全脱节。
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services import task


class _FakeProfile:
    industry = "物流"
    main_business = "专门做汽车托运，私家车二手车"
    target_customer = "全国"


def test_subject_anchor_without_profile_is_plain_subject():
    params = SimpleNamespace(video_subject="知识科普", merchant_profile_id=None)
    assert task._script_subject_anchor(params) == "知识科普"


def test_subject_anchor_locks_subject_to_store_business():
    params = SimpleNamespace(
        video_subject="知识科普", merchant_profile_id="p-1"
    )
    fake_library = MagicMock()
    fake_library.get_merchant_profile.return_value = _FakeProfile()
    with patch(
        "app.services.local_library.LocalLibrary", return_value=fake_library
    ):
        anchor = task._script_subject_anchor(params)
    assert anchor.startswith("知识科普（本店是物流，专门做汽车托运")
    assert "围绕本店的生意" in anchor


def test_materials_brief_skips_storage_uuid_names():
    """素材存储名（material-<hex>）是垃圾词，不能混进「真实画面清单」。"""
    params = SimpleNamespace(
        video_materials=[
            SimpleNamespace(url="storage/local_videos/material-a4601ce1db6345a0981418405cfe2fda.mov", provider="local"),
            SimpleNamespace(url="storage/local_videos/水电改造.mp4", provider="local"),
        ]
    )
    brief = task._build_materials_brief(params)
    assert "水电改造" in brief
    assert "material" not in brief
    assert "a4601ce1" not in brief


def test_director_plan_editing_overrides_packaging_defaults():
    """方案显式样式赢过包装模板默认；方案没给的字段保持模板值。"""
    from app.models.schema import VideoParams

    params = VideoParams(
        video_subject="x",
        director_plan={
            "subtitle_style_id": "hot_quote",
            "transition": "ZoomIn",
            "sentences": [{"text": "一句台词"}],
        },
    )
    params.subtitle_template = "classic"
    params.video_transition_mode = "FadeIn"
    params.video_clip_duration = 5
    task._apply_director_plan_editing(params)
    assert params.subtitle_template == "hot_quote"
    assert "Zoom" in str(params.video_transition_mode)
    assert params.video_clip_duration == 5  # 方案没给的保持原值

    plain = VideoParams(video_subject="x")
    plain.subtitle_template = "classic"
    task._apply_director_plan_editing(plain)
    assert plain.subtitle_template == "classic"  # 无方案零改动
