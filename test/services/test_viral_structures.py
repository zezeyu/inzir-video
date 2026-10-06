"""P1 爆款结构库 + 历史去重的回归测试。

设计意图见 docs/RESEARCH_copy_and_templates_20261006.md：结构库存的是
人工拆解的「结构规律」（钩子手法 + 骨架 + 演示例句），生成时抽一条注入；
历史去重带上这家店最近用过的钩子和开头句。两层都必须 best-effort——
失败退化为 P0 行为（随机钩子），绝不阻断文案生成。
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from app.models.schema import VideoParams
from app.services import llm, task as tm, viral_structures


class TestViralStructures(unittest.TestCase):
    def test_pick_structure_matches_industry_template_id(self):
        """行业模板 ID 命中的必须是该行业的结构，不是通用条目。"""
        for _ in range(10):
            structure = viral_structures.pick_structure("renovation")
            self.assertIn("renovation", structure.industries)

    def test_pick_structure_keyword_fallback(self):
        """行业 ID 没有条目时用关键词兜底（餐饮等无模板 ID 的行业）。"""
        text = "我们是一家火锅店，招牌是毛肚"
        structure = viral_structures.pick_structure("", extra_text=text)
        # 多个餐饮条目都命中关键词时随机抽一个，但抽中的必须真的匹配。
        self.assertTrue(
            any(keyword in text for keyword in structure.keywords),
            f"structure {structure.id} does not match text keywords",
        )

    def test_pick_structure_general_fallback(self):
        """什么都没匹配到时退回通用条目，绝不返回 None。"""
        structure = viral_structures.pick_structure("unknown-industry")
        self.assertIsNotNone(structure)
        self.assertEqual(structure.industries, ("general",))

    def test_pick_structure_excludes_recent_hooks(self):
        """历史去重：排除最近用过的钩子手法对应的结构。"""
        excluded = {"提问式", "反差式"}
        for _ in range(20):
            structure = viral_structures.pick_structure(
                "general", exclude_hook_names=list(excluded)
            )
            self.assertNotIn(
                structure.hook_name,
                excluded,
                f"hook {structure.hook_name} should have been excluded",
            )

    def test_format_structure_reference_contains_compliance_rules(self):
        """注入提示词的参照段必须带「只学结构不抄内容」的合规边界。"""
        structure = viral_structures.pick_structure("general")
        text = viral_structures.format_structure_reference(structure)
        self.assertIn(structure.skeleton, text)
        self.assertIn(structure.hook_name, text)
        self.assertIn("禁止照抄", text)
        self.assertIn("全部换成", text)

    def test_library_has_enough_entries_per_priority(self):
        """P1 验收线：通用 ≥ 8 条，三大行业各有 ≥ 2 条。"""
        general = [
            s
            for s in viral_structures.VIRAL_STRUCTURES
            if s.industries == ("general",)
        ]
        self.assertGreaterEqual(len(general), 8)
        for template_id in ("renovation", "knowledge", "enterprise"):
            count = sum(
                1
                for s in viral_structures.VIRAL_STRUCTURES
                if template_id in s.industries
            )
            self.assertGreaterEqual(
                count, 2, f"industry {template_id} needs >= 2 structures"
            )
        # 每条结构的钩子名必须是 llm 钩子库里的合法名称。
        valid_hook_names = {
            style.split("：", 1)[0] for style in llm.SCRIPT_HOOK_STYLES
        }
        for structure in viral_structures.VIRAL_STRUCTURES:
            self.assertIn(
                structure.hook_name,
                valid_hook_names,
                f"structure {structure.id} has unknown hook name",
            )


class TestHookStyleHelpers(unittest.TestCase):
    def test_pick_script_hook_style_excludes_names(self):
        for _ in range(20):
            style = llm.pick_script_hook_style(exclude_names=["提问式", "反差式"])
            name = style.split("：", 1)[0]
            self.assertNotIn(name, {"提问式", "反差式"})

    def test_pick_script_hook_style_all_excluded_falls_back(self):
        """全部钩子被排除时退回全量随机，去重失败不阻断生成。"""
        all_names = [style.split("：", 1)[0] for style in llm.SCRIPT_HOOK_STYLES]
        style = llm.pick_script_hook_style(exclude_names=all_names)
        self.assertIn(style, llm.SCRIPT_HOOK_STYLES)

    def test_script_hook_style_by_name(self):
        self.assertTrue(llm.script_hook_style_by_name("提问式").startswith("提问式："))
        self.assertEqual(llm.script_hook_style_by_name("不存在"), "")


class TestBuildScriptPromptVariation(unittest.TestCase):
    def test_structure_reference_injected_and_hook_follows_structure(self):
        structure = viral_structures.pick_structure("general")
        prompt = llm.build_script_prompt(
            video_subject="汽车托运",
            hook_style=structure.hook_name,
            structure_reference=viral_structures.format_structure_reference(
                structure
            ),
        )
        self.assertIn("爆款结构参照", prompt)
        self.assertIn(structure.skeleton, prompt)
        # 指定的钩子（可只传名字）要展开成完整手法并写进 Initialization。
        full_style = llm.script_hook_style_by_name(structure.hook_name)
        self.assertIn(f"- hook style for the opening (rotate per run): {full_style}", prompt)

    def test_viral_reference_suppresses_structure_reference(self):
        """追爆款与结构库互斥：同一生成只注入一个参照，避免结构打架。"""
        prompt = llm.build_script_prompt(
            video_subject="咖啡",
            viral_reference="同行的爆款原文……",
            structure_reference="# 爆款结构参照（只学结构，不抄内容）：\n- 骨架",
        )
        self.assertIn("同行爆款参照", prompt)
        self.assertNotIn("爆款结构参照", prompt)

    def test_dedup_context_injected(self):
        prompt = llm.build_script_prompt(
            video_subject="咖啡",
            dedup_context="用过的开头钩子手法：提问式\n用过的开头句：「九块九，全包」",
        )
        self.assertIn("换新要求", prompt)
        self.assertIn("提问式", prompt)
        self.assertIn("「九块九，全包」", prompt)


class _FakeWork:
    def __init__(self, script, params):
        self.script = script
        self.params = params


class TestScriptVariationInputs(unittest.TestCase):
    def _params(self, **overrides):
        base = dict(video_subject="汽车托运")
        base.update(overrides)
        return VideoParams(**base)

    def test_history_dedup_uses_recent_works(self):
        """最近作品带 script_meta 时，本次钩子必须避开、开头句进换新要求。"""
        fake_library = MagicMock()
        fake_library.list_local_works.return_value = [
            _FakeWork(
                "三亚到广州，八百。你还想知道哪里到哪里，评论区打出来",
                {"script_meta": {"hook_name": "价格冲击式"}},
            ),
            _FakeWork(
                "国庆返程不想堵车。现在多条线路正在打特价",
                {"script_meta": {"hook_name": "场景代入式"}},
            ),
        ]
        with patch(
            "app.services.local_library.LocalLibrary", return_value=fake_library
        ):
            hook_style, structure_ref, dedup, meta = tm._build_script_variation_inputs(
                self._params()
            )
        self.assertNotIn("价格冲击式", hook_style)
        self.assertNotIn("场景代入式", hook_style)
        self.assertIn("价格冲击式", dedup)
        self.assertIn("三亚到广州，八百", dedup)
        self.assertTrue(structure_ref)  # 没有追爆款参照时结构库照常注入
        self.assertIn("hook_name", meta)

    def test_viral_reference_skips_structure_library(self):
        """用户粘贴了追爆款参照：结构库让位，钩子仍做历史去重。"""
        fake_library = MagicMock()
        fake_library.list_local_works.return_value = []
        with patch(
            "app.services.local_library.LocalLibrary", return_value=fake_library
        ):
            hook_style, structure_ref, dedup, meta = tm._build_script_variation_inputs(
                self._params(viral_reference="同行的爆款原文")
            )
        self.assertEqual(structure_ref, "")
        self.assertEqual(dedup, "")
        self.assertEqual(meta, {})

    def test_history_failure_degrades_gracefully(self):
        """作品库异常时退化为 P0 行为（结构库 + 随机钩子），不抛异常。"""
        with patch(
            "app.services.local_library.LocalLibrary",
            side_effect=RuntimeError("db broken"),
        ):
            hook_style, structure_ref, dedup, meta = tm._build_script_variation_inputs(
                self._params()
            )
        self.assertEqual(dedup, "")
        self.assertTrue(structure_ref)

    def test_first_script_sentence(self):
        self.assertEqual(
            tm._first_script_sentence("三亚到广州，八百。后面还有"),
            "三亚到广州，八百",
        )
        # 停顿标记替换为单个空格，不进历史
        self.assertEqual(
            tm._first_script_sentence("第一句 [pause: 0.5s] 继续。后面"),
            "第一句 继续",
        )
        self.assertEqual(tm._first_script_sentence(""), "")


if __name__ == "__main__":
    unittest.main()
