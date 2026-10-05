"""风格自动推断（P2 智能决策）单元测试。

关键词命中零成本返回；未命中时由大模型精判并在异常时回退默认风格。
"""

from app.services import style_inference


def test_infer_style_from_keywords_matches_promotion_words():
    assert style_inference.infer_style_from_keywords("周年庆促销视频") == "energetic"
    assert style_inference.infer_style_from_keywords("开业活动宣传") == "energetic"


def test_infer_style_from_keywords_matches_warm_words():
    assert style_inference.infer_style_from_keywords("老客户的暖心故事") == "warm"
    assert style_inference.infer_style_from_keywords("客户见证口碑合集") == "warm"


def test_infer_style_from_keywords_matches_cinematic_words():
    assert style_inference.infer_style_from_keywords("高端品牌形象片") == "cinematic"
    assert style_inference.infer_style_from_keywords("电影质感大片") == "cinematic"


def test_infer_style_from_keywords_defaults_to_professional():
    assert style_inference.infer_style_from_keywords("") == "professional"
    assert style_inference.infer_style_from_keywords("介绍我们的服务流程") == "professional"


def test_classify_creation_style_returns_keyword_hit_without_llm(monkeypatch):
    """关键词命中时绝不调用大模型（零成本承诺）。"""
    def _fail(*args, **kwargs):
        raise AssertionError("keyword hit must not call llm")

    monkeypatch.setattr(
        "app.services.llm._generate_response", _fail, raising=False
    )
    assert (
        style_inference.classify_creation_style("双十一秒杀抢购宣传")
        == "energetic"
    )


def test_classify_creation_style_uses_llm_when_keywords_miss(monkeypatch):
    monkeypatch.setattr(
        "app.services.llm._generate_response",
        lambda prompt, app_config=None: "我认为是 cinematic",
    )
    assert (
        style_inference.classify_creation_style("塑造可信赖的专家形象")
        == "cinematic"
    )


def test_classify_creation_style_falls_back_on_llm_failure(monkeypatch):
    def _boom(prompt, app_config=None):
        raise RuntimeError("llm unavailable")

    monkeypatch.setattr(
        "app.services.llm._generate_response", _boom, raising=False
    )
    assert (
        style_inference.classify_creation_style("介绍我们的服务流程")
        == "professional"
    )


def test_classify_creation_style_ignores_unexpected_llm_output(monkeypatch):
    monkeypatch.setattr(
        "app.services.llm._generate_response",
        lambda prompt, app_config=None: "vlog",
    )
    assert (
        style_inference.classify_creation_style("介绍我们的服务流程")
        == "professional"
    )


def test_classify_creation_style_empty_subject_short_circuits():
    assert style_inference.classify_creation_style("") == "professional"
    assert style_inference.classify_creation_style("   ") == "professional"
