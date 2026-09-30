from app.services import industry_inference


def test_keyword_inference_covers_target_industries():
    assert (
        industry_inference.infer_industry_template("老房改造 装修设计工作室")
        == "renovation"
    )
    assert (
        industry_inference.infer_industry_template("江城汽车托运 物流公司")
        == "enterprise"
    )
    assert (
        industry_inference.infer_industry_template("少儿英语培训 课程咨询")
        == "knowledge"
    )
    assert industry_inference.infer_industry_template("") == "general"
    assert industry_inference.infer_industry_template("美容美甲") == "general"


def test_classify_returns_keyword_result_without_llm_when_matched(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("LLM should not be called when keywords match")

    monkeypatch.setattr(
        "app.services.llm._generate_response", fail_if_called, raising=False
    )
    assert (
        industry_inference.classify_industry("专业从事装修二十年")
        == "renovation"
    )


def test_classify_uses_llm_when_keywords_miss(monkeypatch):
    monkeypatch.setattr(
        "app.services.llm._generate_response", lambda *a, **k: "knowledge"
    )
    assert industry_inference.classify_industry("美容美甲小店") == "knowledge"


def test_classify_falls_back_to_general_on_llm_error_or_garbage(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("llm down")

    monkeypatch.setattr("app.services.llm._generate_response", boom)
    assert industry_inference.classify_industry("美容美甲小店") == "general"

    monkeypatch.setattr(
        "app.services.llm._generate_response", lambda *a, **k: "not-a-category"
    )
    assert industry_inference.classify_industry("美容美甲小店") == "general"
    assert industry_inference.classify_industry("") == "general"


def test_classify_extracts_template_id_from_decorated_llm_output(monkeypatch):
    """模型输出常带装饰（“行业：enterprise。”），应仍能提取到模板 ID。"""
    cases = [
        ("行业：enterprise。", "enterprise"),
        ("我认为最匹配的是 renovation", "renovation"),
        ("General（服务业/零售）", "general"),
        ("knowledge\n", "knowledge"),
    ]
    for response, expected in cases:
        monkeypatch.setattr(
            "app.services.llm._generate_response", lambda *a, **k: response
        )
        assert (
            industry_inference.classify_industry("美容美甲小店") == expected
        ), response
