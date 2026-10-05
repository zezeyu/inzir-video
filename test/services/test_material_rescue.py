"""material_rescue 单测：不足判定 / 离线换词 / LLM 重产与降级 / 合并去重。"""

from unittest.mock import patch

from app.services import material_rescue as mr


class TestInsufficient:
    def test_empty_is_insufficient(self):
        assert mr.is_material_insufficient([], 30, 5) is True
        assert mr.is_material_insufficient(None, 30, 5) is True

    def test_half_of_needed_is_insufficient(self):
        # 需要 6 条（30s/5s），只下到 2 条（< 3）→ 不足。
        assert mr.is_material_insufficient(["a", "b"], 30, 5) is True

    def test_enough_is_sufficient(self):
        # 需要 6 条，下到 3 条（= needed//2）→ 够用。
        assert mr.is_material_insufficient(["a", "b", "c"], 30, 5) is False

    def test_short_video_never_insufficient_below_floor(self):
        # 极短视频（needed=2）不判不足，避免误触发救援。
        assert mr.is_material_insufficient(["a"], 8, 5) is False

    def test_zero_duration_needs_at_least_one(self):
        assert mr.is_material_insufficient(["a"], 0, 5) is False
        assert mr.is_material_insufficient([], 0, 5) is True


class TestRetryTerms:
    def test_offline_simplifies_decorations(self):
        terms = mr.build_retry_terms(["超级 好吃 美食"], use_llm=False)
        assert any("好吃 美食" == t or "好吃 美食" in t for t in terms)

    def test_offline_appends_generic_suffixes(self):
        terms = mr.build_retry_terms(["city night"], subject="城市夜景", use_llm=False)
        lowered = [t.lower() for t in terms]
        assert any("footage" in t for t in lowered)
        assert any("b-roll" in t for t in lowered)

    def test_no_duplicate_with_original(self):
        terms = mr.build_retry_terms(
            ["城市夜景 footage", "城市夜景 b-roll"], subject="城市夜景", use_llm=False
        )
        assert all(
            t.lower() not in {"城市夜景 footage", "城市夜景 b-roll"} for t in terms
        )

    def test_llm_regeneration_preferred(self):
        with patch.object(
            mr.llm,
            "generate_terms",
            return_value=["fresh term 1", "fresh term 2"],
        ) as gen:
            terms = mr.build_retry_terms(["old"], subject="s", script="sc", use_llm=True)
        assert terms == ["fresh term 1", "fresh term 2"]
        assert gen.call_count == 1

    def test_llm_failure_falls_back_offline(self):
        with patch.object(
            mr.llm, "generate_terms", side_effect=RuntimeError("no llm")
        ):
            terms = mr.build_retry_terms(["old term"], subject="主题", use_llm=True)
        assert terms  # 离线兜底非空
        assert all(t.lower() != "old term" for t in terms)


class TestMerge:
    def test_merge_dedups_and_keeps_order(self):
        merged = mr.merge_material_lists(["a.mp4", "b.mp4"], ["b.mp4", "c.mp4"])
        assert merged == ["a.mp4", "b.mp4", "c.mp4"]

    def test_merge_empty_inputs(self):
        assert mr.merge_material_lists(None, None) == []
        assert mr.merge_material_lists(["a"], []) == ["a"]
