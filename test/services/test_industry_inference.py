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
