"""包装层主题框翻译单元测试（不动引擎一行）。

覆盖：主路径成功 / LLM 失败兜底 / 约束保留不丢失 / 标题绝不含指令原文。
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from client_api.subject_intent import (
    SubjectIntent,
    understand_subject,
    _extract_keywords,
    _extract_seconds,
    _naive_title_lines,
    _strip_command_phrases,
)


# ===== 兜底 regex 单元 =====


def test_strip_command_phrases_removes_duration_tail():
    assert _strip_command_phrases("讲解控制在30秒以内") == "讲解"
    assert _strip_command_phrases("讲解控制在30秒") == "讲解"
    assert _strip_command_phrases("控制在30秒以内") == ""
    assert _strip_command_phrases("北美黑胡桃木") == "北美黑胡桃木"  # 无指令，原样


def test_strip_command_phrases_removes_head_command():
    assert _strip_command_phrases("请帮我写一个关于猫的讲解") == "关于猫的讲解"
    assert _strip_command_phrases("麻烦给我剪一段关于木作的片") == "关于木作的片"


def test_extract_seconds_picks_minutes_and_seconds():
    assert _extract_seconds("讲解控制在30秒以内") == 30
    assert _extract_seconds("讲解控制在2分钟以内") == 120
    assert _extract_seconds("30秒以内讲清楚") == 30
    assert _extract_seconds("北美黑胡桃木") == 0


def test_extract_keywords_filters_stopwords():
    kw = _extract_keywords("讲解北美黑胡桃木")
    # 关键词长度限制 4 + 去重保序；不一定要拆出 4 字短语
    assert "讲解" in kw[0] or "北美黑胡桃木" in kw[0]
    assert "的" not in kw
    assert "和" not in kw
    assert "是" not in kw


def test_naive_title_lines_respects_eight_char_limit():
    lines = _naive_title_lines("北美黑胡桃木的特点与选购诀窍")
    assert lines
    for line in lines:
        assert len(line) <= 8
        assert "秒" not in line and "内" not in line and "分钟" not in line


# ===== 主路径 + 兜底集成 =====


@pytest.fixture()
def fake_llm_factory():
    """patch app.services.llm._generate_response，返回可控文本。"""

    def factory(text_or_exc):
        if isinstance(text_or_exc, Exception):
            return patch(
                "app.services.llm._generate_response",
                side_effect=text_or_exc,
            )
        return patch(
            "app.services.llm._generate_response",
            return_value=text_or_exc,
        )

    return factory


def test_empty_subject_returns_intent_with_hint():
    intent = understand_subject("")
    assert intent.ai_ok is False
    assert "主题框不能为空" in intent.hint


def test_main_path_clean_title_and_seconds(fake_llm_factory):
    llm_json = '{"title_lines": ["北美黑胡桃木", "选购诀窍"], "target_duration_seconds": 30, "language_register": "知识口播", "key_phrases": ["黑胡桃", "木材"]}'
    with patch(
        "app.services.llm._generate_response", return_value=llm_json
    ):
        intent = understand_subject("讲解控制在30秒以内（北美黑胡桃木）")
    assert intent.ai_ok is True
    assert intent.title_lines == ["北美黑胡桃木", "选购诀窍"]
    assert intent.target_duration_seconds == 30
    assert "讲解控制在30秒" not in " ".join(intent.title_lines)
    assert "30秒以内" not in " ".join(intent.title_lines)


def test_llm_failure_keeps_constraint_not_silent(fake_llm_factory):
    """LLM 整个挂掉时，兜底必须保留时长约束，标题不能瞎凑。"""
    with patch(
        "app.services.llm._generate_response",
        side_effect=RuntimeError("network"),
    ):
        intent = understand_subject("讲解控制在40秒以内")
    assert intent.ai_ok is False
    assert intent.target_duration_seconds == 40  # 约束保留
    assert intent.hint  # 必须告诉用户 AI 没看清


def test_llm_failure_no_constraint_still_returns_useful():
    with patch(
        "app.services.llm._generate_response",
        side_effect=RuntimeError("fail"),
    ):
        intent = understand_subject("北美黑胡桃木怎么挑")
    assert intent.target_duration_seconds == 0
    # 兜底标题首行 ≤8 字、不含指令词
    assert intent.title_lines
    for line in intent.title_lines:
        assert len(line) <= 8
        assert "秒" not in line
        assert "以内" not in line


def test_main_path_title_capped_at_eight_chars(fake_llm_factory):
    llm_json = '{"title_lines": ["ABBBBBBBBBBBBBBBBBBBBBB"], "target_duration_seconds": 0, "language_register": "知识口播", "key_phrases": []}'
    with patch(
        "app.services.llm._generate_response", return_value=llm_json
    ):
        intent = understand_subject("随便一个主题")
    assert intent.ai_ok is True
    for line in intent.title_lines:
        assert len(line) <= 8


def test_main_path_bad_json_triggers_fallback(fake_llm_factory):
    with patch(
        "app.services.llm._generate_response",
        return_value="这是非 JSON 的回复",
    ):
        intent = understand_subject("讲解控制在30秒以内")
    assert intent.ai_ok is False
    assert intent.target_duration_seconds == 30
