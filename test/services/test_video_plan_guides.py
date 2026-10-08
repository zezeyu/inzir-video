"""字幕 × 方案逐句指导守护：词级强调对位 + 角色分级依据。

方案（导演 JSON）是内部合同：emphasis 词进花字高亮、role 决定字幕分级
（hook/proof/cta 大字、point 小字）；无方案时回落原启发式（视频层零破坏）。
"""

from types import SimpleNamespace

from app.services.video import (
    _match_plan_sentence,
    _phrase_emphasis_terms,
    _plan_sentence_guides,
)


def _params_with_plan():
    return SimpleNamespace(
        video_terms="",
        director_plan={
            "sentences": [
                {
                    "id": "s1",
                    "text": "三千多公里你不会真的托运回去吧？",
                    "role": "hook",
                    "emphasis": ["三千多公里"],
                },
                {
                    "id": "s2",
                    "text": "现在汽车托运每公里不到5毛钱",
                    "role": "point",
                    "emphasis": ["不到5毛钱"],
                },
            ]
        },
    )


def test_plan_guides_without_plan_are_empty():
    assert _plan_sentence_guides(SimpleNamespace(director_plan=None)) == []


def test_match_plan_sentence_handles_phrase_slices():
    guides = _plan_sentence_guides(_params_with_plan())
    # 整句命中
    assert _match_plan_sentence(guides, "三千多公里你不会真的托运回去吧？") == (
        "hook",
        ["三千多公里"],
    )
    # 块是句的一段（字幕按停顿切块）：句首互含
    assert _match_plan_sentence(guides, "三千多公里你不会真的") == (
        "hook",
        ["三千多公里"],
    )
    # 无关句子不乱配
    assert _match_plan_sentence(guides, "今天天气不错") is None
    assert _match_plan_sentence([], "随便") is None


def test_phrase_emphasis_terms_returns_director_words():
    params = _params_with_plan()
    assert _phrase_emphasis_terms(params, "现在汽车托运每公里不到5毛钱") == [
        "不到5毛钱"
    ]
    assert _phrase_emphasis_terms(params, "无关句子") == []
