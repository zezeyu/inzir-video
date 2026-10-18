from app.services import llm


def test_configured_providers_follow_saved_order_without_model_swap(monkeypatch):
    runtime = {
        "llm_provider": "moonshot",
        "moonshot_api_key": "test-key",
        "moonshot_model_name": "user-chosen-moonshot",
        "deepseek_api_key": "test-key",
        "deepseek_model_name": "user-chosen-deepseek",
        "llm_provider_order": ["deepseek", "moonshot"],
    }
    calls = []

    def fake_response(_prompt, app_config=None, model_override=None):
        calls.append((app_config["llm_provider"], model_override))
        return "Error: unavailable" if len(calls) == 1 else "第二个成功"

    monkeypatch.setattr(llm, "_generate_response_one", fake_response)
    assert llm._generate_response("测试", app_config=runtime) == "第二个成功"
    assert calls == [("deepseek", None), ("moonshot", None)]
    assert llm.fast_model_override(runtime) == ""


def test_provider_connection_checks_only_selected_provider(monkeypatch):
    runtime = {
        "llm_provider": "moonshot",
        "moonshot_api_key": "test-key",
        "deepseek_api_key": "test-key",
        "llm_provider_order": ["deepseek"],
        "llm_provider_strict": True,
    }
    calls = []

    def fake_response(_prompt, app_config=None, model_override=None):
        calls.append(app_config["llm_provider"])
        return "Error: unavailable"

    monkeypatch.setattr(llm, "_generate_response_one", fake_response)
    assert llm._generate_response("测试", app_config=runtime).startswith("Error:")
    assert calls == ["deepseek"]
