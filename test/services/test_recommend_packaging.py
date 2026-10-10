"""包装层 home_vlog 主题推荐 helper 单元测试。"""

from __future__ import annotations

from app.services import packaging_templates as pk
from client_api.recommend_packaging import (
    is_home_vlog_topic,
    recommend_packaging_for_subject,
)


def test_is_home_vlog_topic_picks_furniture_signal():
    assert is_home_vlog_topic("新到的实木餐桌怎么挑") is True
    assert is_home_vlog_topic("家具成品推荐") is True
    assert is_home_vlog_topic("床和沙发选购") is True
    assert is_home_vlog_topic("家电优惠") is True


def test_is_home_vlog_topic_ignores_non_furniture():
    assert is_home_vlog_topic("讲解控制在30秒以内") is False
    assert is_home_vlog_topic("AI 工具推荐") is False
    assert is_home_vlog_topic("") is False


def test_recommend_auto_returns_home_vlog_for_furniture():
    assert recommend_packaging_for_subject("新到实木餐桌", "auto") == "home_vlog"
    assert recommend_packaging_for_subject("家具推荐", "auto") == "home_vlog"
    assert recommend_packaging_for_subject("家居成品展示", "auto") == "home_vlog"


def test_recommend_auto_keeps_auto_for_non_furniture():
    assert recommend_packaging_for_subject("AI 工具推荐", "auto") == "auto"
    assert recommend_packaging_for_subject("讲解手机壳", "auto") == "auto"


def test_recommend_respects_user_explicit_choice():
    """用户精细模式已选具体模板时，包装层推荐 helper 不抢推荐。"""
    assert recommend_packaging_for_subject("新到实木餐桌", "beat_story") == "beat_story"
    assert recommend_packaging_for_subject("家居成品", "clean_news") == "clean_news"
    assert recommend_packaging_for_subject("家居成品", "home_vlog") == "home_vlog"


def test_recommend_handles_empty_requested():
    """用户没传 packaging_template 时也走 auto 推荐。"""
    assert recommend_packaging_for_subject("新到实木餐桌", "") == "home_vlog"
    assert recommend_packaging_for_subject("手机壳", "") == "auto"


def test_home_vlog_registered_in_engine():
    """home_vlog 在引擎注册表里（5c42250 已撤回；本批 60c58e6 5 步门槛独立注册回来）。"""
    assert "home_vlog" in pk.PACKAGING_TEMPLATES
    assert "home_vlog" in pk.PACKAGING_ORDER
    tpl = pk.PACKAGING_TEMPLATES["home_vlog"]
    assert tpl.subtitle_template == "beat_plain"
    assert tpl.voice_template == "friendly_owner"
    assert tpl.title_style == "open_headline"
    assert tpl.clip_duration == 5
