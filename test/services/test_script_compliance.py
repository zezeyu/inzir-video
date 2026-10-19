"""script_compliance 单测：命中分级 / 安全替换 / 删句兜底 / LLM 降级 / 自证。"""

from unittest.mock import patch

from app.services import script_compliance as sc


class TestCheck:
    def test_final_review_blocks_private_message_cta(self):
        assert sc.has_blocked_call_to_action("把车型私信发我")
        assert not sc.has_blocked_call_to_action("请关注保险额度和在途时效")

    def test_clean_text_has_no_violations(self):
        assert sc.check("今天给大家介绍我们家的招牌红烧肉。") == []

    def test_soft_word_found_with_suggestion(self):
        violations = sc.check("这是最好吃的红烧肉")
        assert len(violations) == 1
        v = violations[0]
        assert v.level == sc.LEVEL_SOFT
        assert v.word == "最好吃"
        assert v.suggestion == "好吃"
        assert v.start == 2 and v.end == 5

    def test_hard_word_found(self):
        violations = sc.check("感兴趣的话加微信聊聊")
        assert len(violations) == 1
        assert violations[0].level == sc.LEVEL_HARD
        assert violations[0].word == "加微信"

    def test_private_message_variant_is_caught(self):
        violations = sc.check("把车型私信发我")
        assert any(v.level == sc.LEVEL_HARD and v.word == "私信" for v in violations)

    def test_hint_word_found_without_suggestion(self):
        violations = sc.check("这个真的超级好吃")
        assert any(v.level == sc.LEVEL_HINT and v.word == "超级" for v in violations)

    def test_longer_word_wins_at_same_position(self):
        # 「最好吃的」里同时命中「最好吃」和「最好的」——保留更长的「最好吃」。
        violations = sc.check("最好吃的")
        assert len(violations) == 1
        assert violations[0].word == "最好吃"

    def test_repeated_word_all_found(self):
        violations = sc.check("顶级品质，顶级服务")
        assert len([v for v in violations if v.word == "顶级"]) == 2

    def test_time_expression_not_flagged(self):
        # 「最后一天」不是广告极限词场景：词表按词组收录，单「最」不命中。
        assert sc.check("活动最后一天") == []


class TestAutoRewrite:
    def test_soft_replaced_in_place(self):
        new_text, changes = sc.auto_rewrite("这是最好吃的红烧肉", use_llm=False)
        assert new_text == "这是好吃的红烧肉"
        assert changes == [
            {"word": "最好吃", "level": "soft", "suggestion": "好吃"}
        ]

    def test_multiple_soft_words(self):
        new_text, changes = sc.auto_rewrite(
            "顶级品质，第一品牌", use_llm=False
        )
        assert "顶级" not in new_text and "第一品牌" not in new_text
        assert len(changes) == 2

    def test_hard_clause_removed_offline(self):
        new_text, changes = sc.auto_rewrite(
            "我们家的菜特别好吃，想吃的加微信聊，位置就在老街口", use_llm=False
        )
        assert "加微信" not in new_text
        assert "老街口" in new_text  # 其余分句保留
        assert any(c["level"] == "hard" for c in changes)

    def test_private_message_clause_removed_offline(self):
        text, _ = sc.auto_rewrite("跨省托运先问清保险，车型私信发我", use_llm=False)
        assert text == "跨省托运先问清保险"

    def test_hint_only_keeps_original(self):
        new_text, changes = sc.auto_rewrite("这个超级实用", use_llm=False)
        assert new_text == "这个超级实用"
        assert changes == []

    def test_clean_text_unchanged(self):
        text = "招牌红烧肉，二十年老味道"
        new_text, changes = sc.auto_rewrite(text, use_llm=False)
        assert new_text == text and changes == []

    def test_llm_rewrite_used_when_available(self):
        fake = "我们家菜很好吃，欢迎来老街口坐坐"
        with patch.object(sc.llm, "_generate_response", return_value=fake):
            new_text, changes = sc.auto_rewrite(
                "我们家的菜特别好吃，想吃的加微信聊", use_llm=True
            )
        assert new_text == fake
        assert any(c["level"] == "hard" for c in changes)

    def test_llm_failure_falls_back_to_offline(self):
        with patch.object(
            sc.llm, "_generate_response", side_effect=RuntimeError("no llm")
        ):
            new_text, changes = sc.auto_rewrite(
                "我们家的菜特别好吃，想吃的加微信聊", use_llm=True
            )
        assert "加微信" not in new_text
        assert any(c["level"] == "hard" for c in changes)

    def test_llm_dirty_result_rejected(self):
        # LLM 返回的改写仍然带 hard 词 → 拒绝，落回离线兜底。
        dirty = "想吃就加微信吧，地址在老街口"
        with patch.object(sc.llm, "_generate_response", return_value=dirty):
            new_text, _ = sc.auto_rewrite(
                "我们家的菜特别好吃，想吃的加微信聊", use_llm=True
            )
        assert "加微信" not in new_text
        assert new_text != dirty

    def test_rewrite_does_not_introduce_new_hits(self):
        # 替换建议本身不能命中词表（防自伤）。
        new_text, _ = sc.auto_rewrite(
            "顶级、最好吃、万能、绝对值回票价", use_llm=False
        )
        assert sc.check(new_text) == []
