"""自动标题与话题标签（P2 智能决策）单元测试。

服务是 best-effort：LLM 结果会被规范化，任何异常/未配置/超时都返回
None，绝不让发布元数据生成影响已完成的视频任务。

注意：``test/services/conftest.py`` 的 autouse 夹具默认把
``generate_social_metadata_for_work`` 关闭（防止回归测试真实发起 LLM
请求）；本文件显式恢复真实实现后再测。
"""

from types import SimpleNamespace

import pytest

from app.services import title_tags

_REAL_GENERATE = title_tags.generate_social_metadata_for_work


@pytest.fixture(autouse=True)
def _restore_real_implementation(monkeypatch):
    monkeypatch.setattr(
        title_tags, "generate_social_metadata_for_work", _REAL_GENERATE
    )


def _params(subject="装修案例宣传", language="zh-CN"):
    return SimpleNamespace(video_subject=subject, video_language=language)


def test_generate_social_metadata_for_work_normalizes_llm_result(monkeypatch):
    monkeypatch.setattr(
        "app.services.llm.generate_social_metadata",
        lambda **kwargs: {
            "title": " 装修避坑指南 ",
            "caption": "三分钟看完",
            "hashtags": ["#装修", " 旧房改造 ", "", "#翻新"],
        },
    )
    monkeypatch.setattr(title_tags, "_llm_ready", lambda: True)
    metadata = title_tags.generate_social_metadata_for_work(
        _params(), script="这是脚本"
    )
    assert metadata == {
        "title": "装修避坑指南",
        "caption": "三分钟看完",
        "hashtags": ["装修", "旧房改造", "翻新"],
    }


def test_generate_social_metadata_for_work_passes_subject_and_language(monkeypatch):
    captured = {}

    def _fake(**kwargs):
        captured.update(kwargs)
        return {"title": "t", "caption": "c", "hashtags": ["h"]}

    monkeypatch.setattr("app.services.llm.generate_social_metadata", _fake)
    monkeypatch.setattr(title_tags, "_llm_ready", lambda: True)
    title_tags.generate_social_metadata_for_work(
        _params(subject="拖车救援", language="en-US"), script="脚本"
    )
    assert captured["video_subject"] == "拖车救援"
    assert captured["video_script"] == "脚本"
    assert captured["language"] == "en-US"


def test_generate_social_metadata_for_work_skips_empty_inputs():
    assert (
        title_tags.generate_social_metadata_for_work(_params(subject=""), script="")
        is None
    )


def test_generate_social_metadata_for_work_skips_when_llm_not_configured(monkeypatch):
    """LLM 未配置（无 Key）时零成本跳过，不做注定失败的重试。"""
    monkeypatch.setattr(title_tags, "_llm_ready", lambda: False)

    def _fail(**kwargs):
        raise AssertionError("llm must not be called when not configured")

    monkeypatch.setattr("app.services.llm.generate_social_metadata", _fail)
    assert (
        title_tags.generate_social_metadata_for_work(_params(), script="脚本") is None
    )


def test_generate_social_metadata_for_work_times_out(monkeypatch):
    """LLM 挂起时最多等 20s（测试里把超时压到 0.1s 验证行为）。"""
    import time

    def _hang(**kwargs):
        time.sleep(5)
        return {"title": "t", "caption": "c", "hashtags": []}

    monkeypatch.setattr("app.services.llm.generate_social_metadata", _hang)
    monkeypatch.setattr(title_tags, "_llm_ready", lambda: True)
    monkeypatch.setattr(title_tags, "_METADATA_TIMEOUT_SECONDS", 0.1)
    started = time.monotonic()
    assert (
        title_tags.generate_social_metadata_for_work(_params(), script="脚本") is None
    )
    assert time.monotonic() - started < 3


def test_generate_social_metadata_for_work_returns_none_on_llm_error(monkeypatch):
    def _boom(**kwargs):
        raise RuntimeError("llm down")

    monkeypatch.setattr("app.services.llm.generate_social_metadata", _boom)
    monkeypatch.setattr(title_tags, "_llm_ready", lambda: True)
    assert (
        title_tags.generate_social_metadata_for_work(_params(), script="脚本") is None
    )


def test_generate_social_metadata_for_work_returns_none_on_empty_result(monkeypatch):
    monkeypatch.setattr(
        "app.services.llm.generate_social_metadata",
        lambda **kwargs: {"title": "", "caption": "", "hashtags": []},
    )
    monkeypatch.setattr(title_tags, "_llm_ready", lambda: True)
    assert title_tags.generate_social_metadata_for_work(_params(), script="脚本") is None


def test_generate_social_metadata_for_work_defaults_language_to_auto(monkeypatch):
    captured = {}

    def _fake(**kwargs):
        captured.update(kwargs)
        return {"title": "t", "caption": "c", "hashtags": []}

    monkeypatch.setattr("app.services.llm.generate_social_metadata", _fake)
    monkeypatch.setattr(title_tags, "_llm_ready", lambda: True)
    title_tags.generate_social_metadata_for_work(
        SimpleNamespace(video_subject="主题", video_language=""), script=""
    )
    assert captured["language"] == "auto"
