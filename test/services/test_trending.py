"""一键追爆款（trending）服务层回归：抓取解析 + 改写提示词。

抓取/改写都走 llm._generate_response，这里全部打桩，不发起真实请求。
"""
from __future__ import annotations

import json

from app.services import trending


def _sample_posts_payload(count: int = 3) -> str:
    posts = [
        {
            "title": f"同行爆款标题{i}",
            "content": f"这是第{i}条同行的完整口播文案，钩子很抓人，节奏很快。",
            "platform": "抖音",
            "hook": "反常识提问",
            "reason": "开头三秒制造冲突",
        }
        for i in range(1, count + 1)
    ]
    return json.dumps(posts, ensure_ascii=False)


class TestFetchTrendingPosts:
    def test_provider_failure_does_not_repeat_entire_order(self, monkeypatch):
        calls = []
        monkeypatch.setattr(
            trending.llm, "_generate_response",
            lambda *a, **k: calls.append(1) or "Error: all providers failed",
        )
        assert trending.fetch_trending_posts("汽车托运") == []
        assert len(calls) == 1

    def test_parses_json_array_and_assigns_ids(self, monkeypatch):
        captured = {}

        def fake_generate(prompt, app_config=None, **kwargs):
            captured["prompt"] = prompt
            return _sample_posts_payload(3)

        monkeypatch.setattr(trending.llm, "_generate_response", fake_generate)
        posts = trending.fetch_trending_posts("全屋定制", business_context="装修公司")

        assert len(posts) == 3
        assert [p["id"] for p in posts] == ["t1", "t2", "t3"]
        assert posts[0]["source"] == "ai"
        assert posts[0]["platform"] == ""
        assert posts[0]["account"] == ""
        # 提示词必须带关键词与店铺上下文。
        assert "全屋定制" in captured["prompt"]
        assert "装修公司" in captured["prompt"]

    def test_strips_code_fence(self, monkeypatch):
        fenced = f"```json\n{_sample_posts_payload(2)}\n```"

        monkeypatch.setattr(
            trending.llm, "_generate_response", lambda *a, **k: fenced
        )
        posts = trending.fetch_trending_posts("汽车托运")
        assert len(posts) == 2

    def test_regex_fallback_when_json_dirty(self, monkeypatch):
        dirty = f"好的，以下是结果：{_sample_posts_payload(2)} 请参考。"

        monkeypatch.setattr(
            trending.llm, "_generate_response", lambda *a, **k: dirty
        )
        posts = trending.fetch_trending_posts("同城装修")
        assert len(posts) == 2

    def test_failure_returns_empty_list(self, monkeypatch):
        def broken(prompt, app_config=None):
            raise RuntimeError("provider down")

        monkeypatch.setattr(trending.llm, "_generate_response", broken)
        monkeypatch.setattr(trending.llm, "_max_retries", 1)
        assert trending.fetch_trending_posts("全屋定制") == []

    def test_empty_keyword_short_circuits(self, monkeypatch):
        called = []
        monkeypatch.setattr(
            trending.llm,
            "_generate_response",
            lambda *a, **k: called.append(1) or _sample_posts_payload(),
        )
        assert trending.fetch_trending_posts("   ") == []
        assert not called

    def test_dedups_and_drops_invalid_entries(self, monkeypatch):
        payload = json.dumps(
            [
                {"title": "重复标题", "content": "内容A"},
                {"title": "重复标题", "content": "内容B"},
                {"title": "", "content": "没有标题"},
                {"title": "有标题", "content": ""},
                "not-a-dict",
                {"title": "正常标题", "content": "正常内容"},
            ],
            ensure_ascii=False,
        )
        monkeypatch.setattr(
            trending.llm, "_generate_response", lambda *a, **k: payload
        )
        posts = trending.fetch_trending_posts("关键词")
        assert [p["title"] for p in posts] == ["重复标题", "正常标题"]

    def test_excludes_previous_titles_and_never_displays_model_accounts(self, monkeypatch):
        payload = json.dumps([
            {"title": "旧标题", "content": "旧内容", "account": "某博主", "platform": "抖音"},
            {"title": "新标题", "content": "新内容", "account": "伪账号", "platform": "快手"},
        ], ensure_ascii=False)
        seen = []
        monkeypatch.setattr(trending.llm, "_generate_response", lambda prompt, **kw: seen.append(prompt) or payload)
        posts = trending.fetch_trending_posts("汽车托运", exclude_titles=["旧标题"])
        assert [p["title"] for p in posts] == ["新标题"]
        assert posts[0]["account"] == posts[0]["platform"] == ""
        assert "旧标题" in seen[0]

    def test_invalid_model_output_only_calls_once(self, monkeypatch):
        calls = []
        monkeypatch.setattr(trending.llm, "_generate_response", lambda *a, **kw: calls.append(1) or "not json")
        assert trending.fetch_trending_posts("汽车托运") == []
        assert len(calls) == 1

    def test_count_clamped_and_capped(self):
        assert trending._clamp_count(99) == trending.MAX_POST_COUNT
        assert trending._clamp_count(1) == trending.MIN_POST_COUNT
        assert trending._clamp_count("bad") == trending.DEFAULT_POST_COUNT


class TestRewriteTrendingPosts:
    def test_provider_failure_does_not_repeat_entire_order(self, monkeypatch):
        calls = []
        monkeypatch.setattr(
            trending.llm, "_generate_response",
            lambda *a, **k: calls.append(1) or "Error: all providers failed",
        )
        assert trending.rewrite_trending_posts([{"title": "参照"}], "汽车托运") == ""
        assert len(calls) == 1

    def test_prompt_carries_reference_and_business_context(self, monkeypatch):
        captured = {}

        def fake_generate(prompt, app_config=None, **kwargs):
            captured["prompt"] = prompt
            return "改写后的口播文案。"

        monkeypatch.setattr(trending.llm, "_generate_response", fake_generate)
        posts = [
            {"title": "爆款A", "content": "同行的原文文案。"},
            {"title": "爆款B", "content": "另一条同行原文。"},
        ]
        script = trending.rewrite_trending_posts(
            posts, keyword="全屋定制", business_context="主营定制柜，客群是新业主"
        )

        assert script == "改写后的口播文案。"
        assert "爆款A" in captured["prompt"]
        assert "同行的原文文案。" in captured["prompt"]
        assert "主营定制柜" in captured["prompt"]
        # 合规边界必须写进提示词：只学手法不抄内容。
        assert "不抄内容" in captured["prompt"]

    def test_cleans_markdown_decorations(self, monkeypatch):
        monkeypatch.setattr(
            trending.llm,
            "_generate_response",
            lambda *a, **k: "**加粗**的#文案#",
        )
        script = trending.rewrite_trending_posts(
            [{"title": "t", "content": "c"}], keyword="k"
        )
        assert script == "加粗的文案"

    def test_no_posts_returns_empty(self, monkeypatch):
        called = []
        monkeypatch.setattr(
            trending.llm,
            "_generate_response",
            lambda *a, **k: called.append(1) or "x",
        )
        assert trending.rewrite_trending_posts([], keyword="k") == ""
        assert trending.rewrite_trending_posts(None, keyword="k") == ""
        assert not called

    def test_error_response_rejected(self, monkeypatch):
        monkeypatch.setattr(
            trending.llm, "_max_retries", 1
        )
        monkeypatch.setattr(
            trending.llm,
            "_generate_response",
            lambda *a, **k: "Error: quota exceeded",
        )
        assert (
            trending.rewrite_trending_posts(
                [{"title": "t", "content": "c"}], keyword="k"
            )
            == ""
        )


class TestPromptStructure:
    def test_posts_prompt_mentions_json_contract(self):
        prompt = trending.build_trending_posts_prompt("全屋定制", count=8)
        assert "json 数组" in prompt
        assert "全屋定制" in prompt

    def test_language_instruction_included_when_set(self):
        assert (
            "输出语言：zh"
            in trending.build_trending_posts_prompt("k", language="zh")
        )
        assert (
            "输出语言：en"
            in trending.build_rewrite_prompt(
                [{"title": "t", "content": "c"}], "k", language="en"
            )
        )
