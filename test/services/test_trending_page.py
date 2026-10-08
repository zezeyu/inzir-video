"""一键追爆款（独立页）的 WebUI 流程回归。

覆盖四块：
1. 页面可达：侧边入口 + 页面骨架（关键词输入 + 抓取按钮）；
2. 抓取 → 卡片渲染 → 点选切换（session flag 驱动）；
3. AI 改写 → 草稿精修 → 「去生成视频」把文案交接进做视频页；
4. 做视频页「文案已就绪」：快速通道公示与丢弃、精细通道携带 video_script。

AppTest 是本项目 UI 交互验证的唯一可信通道（agent-browser 的 click 对
Streamlit 失效，见 MEMORY.md）。
"""
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.config import config
from app.services import llm
from app.services import trending as trending_service

ROOT_DIR = Path(__file__).parent.parent.parent
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"


def _widget_by_key(elements, key):
    return next(
        item
        for item in elements
        if str(getattr(item, "key", "")) == key
        or str(getattr(item, "key", "")).startswith(f"{key}_")
    )


def _new_app(page: str, language: str = "en") -> AppTest:
    app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
    app.session_state["ui_language"] = language
    app.session_state["current_page"] = page
    app.run()
    assert [str(item.value) for item in app.exception] == [], [
        str(item.value) for item in app.exception
    ]
    return app


def _sample_posts(count: int = 3) -> list[dict]:
    return [
        {
            "id": f"t{i}",
            "title": f"Viral title {i}",
            "content": f"Competitor viral copy number {i}, strong hook and fast pace.",
            "platform": "Douyin",
            "hook": "question hook",
            "reason": "conflict in first 3 seconds",
            "source": "ai",
        }
        for i in range(1, count + 1)
    ]


# ---------------------------------------------------------------------------
# 1. 页面可达
# ---------------------------------------------------------------------------


def test_trending_page_renders_skeleton():
    """独立页骨架：关键词输入 + 抓取主按钮就位。"""
    app = _new_app("trending")
    assert any(item.key == "trending_keyword_input" for item in app.text_input)
    assert any(item.key == "trending_fetch_button" for item in app.button)
    # 侧边导航入口存在且指向 trending。
    assert any(item.key == "nav_trending_button" for item in app.button)


# ---------------------------------------------------------------------------
# 2. 抓取 → 卡片 → 点选
# ---------------------------------------------------------------------------


def test_fetch_renders_cards_and_selection_toggles():
    """抓取成功：卡片逐条渲染（含文案全文）；点选回调切换选中状态。"""
    with patch.object(trending_service, "fetch_trending_posts") as fake_fetch:
        fake_fetch.return_value = _sample_posts(3)
        app = _new_app("trending")
        _widget_by_key(app.text_input, "trending_keyword_input").set_value(
            "custom cabinetry"
        ).run()
        _widget_by_key(app.button, "trending_fetch_button").click().run()

        assert fake_fetch.call_count >= 1
        call_kwargs = fake_fetch.call_args.kwargs
        assert call_kwargs.get("keyword") == "custom cabinetry"

    # 三张卡片各自的挑选按钮都渲染出来了。
    for post_id in ("t1", "t2", "t3"):
        assert any(
            item.key == f"trending_pick_{post_id}" for item in app.button
        ), f"missing pick button for {post_id}"
    # 文案全文必须展示（用户挑的是文案，不是标题）。
    body_text = "\n".join(str(item.value) for item in app.markdown)
    assert "Competitor viral copy number 1" in body_text

    # 点选第一条：选中集合写入会话；再点一次撤掉。
    _widget_by_key(app.button, "trending_pick_t1").click().run()
    assert app.session_state["trending_selected_ids"] == ["t1"]
    _widget_by_key(app.button, "trending_pick_t1").click().run()
    assert app.session_state["trending_selected_ids"] == []


def test_fetch_failure_shows_error_without_cards():
    """抓取失败：错误提示出现，不渲染卡片。"""
    with patch.object(trending_service, "fetch_trending_posts", return_value=[]):
        app = _new_app("trending")
        _widget_by_key(app.text_input, "trending_keyword_input").set_value(
            "renovation"
        ).run()
        _widget_by_key(app.button, "trending_fetch_button").click().run()

    assert [str(item.value) for item in app.error] != []
    assert not any(
        item.key.startswith("trending_pick_") for item in app.button
    )


def test_empty_keyword_warns_without_llm_call():
    """空关键词：提示 + 不发起任何 LLM 请求。"""
    with patch.object(
        trending_service, "fetch_trending_posts"
    ) as fake_fetch, patch.object(
        llm, "_generate_response"
    ) as fake_generate:
        app = _new_app("trending")
        _widget_by_key(app.button, "trending_fetch_button").click().run()

    assert [str(item.value) for item in app.warning] != []
    assert fake_fetch.call_count == 0
    assert fake_generate.call_count == 0


# ---------------------------------------------------------------------------
# 3. 改写 → 精修 → 去生成视频
# ---------------------------------------------------------------------------


def test_rewrite_then_go_create_hands_off_script():
    """改写产出草稿；「去生成视频」把文案带进做视频页并切页。"""
    posts = _sample_posts(2)
    app = _new_app("trending")
    app.session_state["trending_posts"] = posts
    app.session_state["trending_selected_ids"] = ["t1", "t2"]
    app.session_state["trending_keyword_input"] = "custom cabinetry"
    app.run()

    with patch.object(
        trending_service, "rewrite_trending_posts"
    ) as fake_rewrite:
        fake_rewrite.return_value = "My own rewritten script for the shop."
        _widget_by_key(app.button, "trending_rewrite_button").click().run()

        assert fake_rewrite.call_count == 1
        rewrite_kwargs = fake_rewrite.call_args.kwargs
        assert [p["id"] for p in rewrite_kwargs["posts"]] == ["t1", "t2"]
        assert rewrite_kwargs["keyword"] == "custom cabinetry"

    assert (
        app.session_state["trending_draft"]
        == "My own rewritten script for the shop."
    )
    # 草稿编辑框出现且值正确。
    assert any(
        item.key == "trending_draft_editor" for item in app.text_area
    )

    _widget_by_key(app.button, "trending_go_create_button").click().run()

    # 交接断言：文案进快速通道 + 精细通道 + 页面切到做视频。
    assert app.session_state["current_page"] == "create"
    assert (
        app.session_state["quick_prefill_script"]
        == "My own rewritten script for the shop."
    )
    assert (
        app.session_state["quick_prefill_script_editor"]
        == "My own rewritten script for the shop."
    )
    assert (
        app.session_state["video_script"]
        == "My own rewritten script for the shop."
    )
    assert app.session_state["quick_create_subject"] == "custom cabinetry"


def test_rewrite_failure_shows_error():
    """改写失败：错误提示出现，不产生草稿。"""
    posts = _sample_posts(1)
    app = _new_app("trending")
    app.session_state["trending_posts"] = posts
    app.session_state["trending_selected_ids"] = ["t1"]
    app.session_state["trending_keyword_input"] = "renovation"
    app.run()

    with patch.object(
        trending_service, "rewrite_trending_posts", return_value=""
    ):
        _widget_by_key(app.button, "trending_rewrite_button").click().run()

    assert [str(item.value) for item in app.error] != []
    assert "trending_draft" not in app.session_state


# ---------------------------------------------------------------------------
# 4. 做视频页「文案已就绪」
# ---------------------------------------------------------------------------


def test_create_page_prefill_notice_and_clear():
    """文案就绪公示：出现提示与编辑框；丢弃后回到默认路径。"""
    app = _new_app("create")
    app.session_state["quick_prefill_script"] = "Confirmed script text."
    app.session_state["quick_prefill_script_editor"] = "Confirmed script text."
    app.run()

    # 公示提示（caption）与就地微调编辑框都在。
    assert any(
        "Confirmed script text" not in str(item.value)
        and "ready" in str(item.value).lower()
        for item in app.caption
    )
    assert any(
        item.key == "quick_prefill_script_editor" for item in app.text_area
    )

    # 丢弃：草稿键清掉；编辑区常驻后控件键随控件存在，
    # 新契约是"值清空"（键本身由 text_area 常驻持有）。
    _widget_by_key(app.button, "quick_prefill_clear_button").click().run()
    assert "quick_prefill_script" not in app.session_state
    assert not str(
        app.session_state["quick_prefill_script_editor"] or ""
    ).strip()


def test_fine_mode_switch_carries_prefill_script():
    """精细剪辑入口：文案随主题一起带进精细模式（video_script 就位）。"""
    app = _new_app("create")
    app.session_state["quick_prefill_script"] = "Fine mode script text."
    app.session_state["quick_prefill_script_editor"] = "Fine mode script text."
    app.run()

    _widget_by_key(app.button, "quick_create_adjust_button").click().run()

    assert app.session_state["video_script"] == "Fine mode script text."
    assert app.session_state["create_step"] == 1


def test_submit_quick_generation_uses_prefill_script():
    """提交参数：文案已就绪时 video_script 带上精修文案、不再二遍精写。"""
    from app.services import webui_task

    captured = {}

    class FakeST:
        session_state = {
            "quick_prefill_script": "Script body.",
            "quick_prefill_script_editor": "Script body.",
            "viral_reference_input": "",
            "video_language": "",
            "paragraph_number_input": 1,
            "video_script_prompt": "",
            "selected_merchant_profile_id": "__none__",
        }

        class _Toast:
            def __call__(self, *args, **kwargs):
                pass

        toast = _Toast()

    decision = {
        "video_aspect": "9:16",
        "voice_name": "a-voice",
        "video_source": "pexels",
        "industry_template": "general",
        "creation_style": "professional",
        "packaging_template": "auto",
    }

    def fake_submit(task_id, params, capture_logs=True):
        captured["params"] = params

    # AST 抽取 Main.py 的 _submit_quick_generation 在独立命名空间执行：
    # 避免 import webui.Main（streamlit-tour 组件在测试环境未注册）。
    import ast
    import types

    source = WEBUI_MAIN.read_text(encoding="utf-8")
    tree = ast.parse(source)
    func_node = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_submit_quick_generation"
    )
    module_globals = {
        "VideoParams": __import__(
            "app.models.schema", fromlist=["VideoParams"]
        ).VideoParams,
        "st": FakeST,
        "tr": lambda key: key,
        "llm": llm,
        "script_compliance": __import__(
            "app.services.script_compliance", fromlist=["script_compliance"]
        ),
        "tm": __import__("app.services.task", fromlist=["task"]),
        "webui_task": types.SimpleNamespace(submit_generation=fake_submit),
        "packaging_templates": __import__(
            "app.services.packaging_templates",
            fromlist=["packaging_templates"],
        ),
        "output_templates": __import__(
            "app.services.output_templates", fromlist=["output_templates"]
        ),
        "task_failure": __import__(
            "app.services.task_failure", fromlist=["task_failure"]
        ),
        "config": config,
        "logger": __import__("loguru", fromlist=["logger"]).logger,
        "uuid4": __import__("uuid", fromlist=["uuid4"]).uuid4,
        "localized_widget_key": lambda key: key,
        "MaterialInfo": __import__(
            "app.models.schema", fromlist=["MaterialInfo"]
        ).MaterialInfo,
        "_selected_merchant_profile": lambda: None,
        # 口气预设（v3 第②步）：此测试不关心语气，给空片段。
        "_quick_tone_prompt": lambda: "",
        "_selected_creation_asset_paths": lambda: [],
        "_available_creation_assets": lambda: [],
        "_collect_generation_blockers": (
            lambda params, has_local_materials=False: []
        ),
        "_add_active_generation_task": lambda task_id, subject=None: None,
        "_remove_active_generation_task": lambda task_id: None,
        "_degrade_quick_local_source": lambda params, materials: "",
        "_toast_quick_submission_feedback": lambda: None,
        "QUICK_CREATE_MAX_LOCAL_MATERIALS": 12,
        "quick_publish": __import__(
            "app.services.quick_publish", fromlist=["quick_publish"]
        ),
    }
    namespace = {}
    exec(
        compile(
            ast.Module(body=[func_node], type_ignores=[]),
            str(WEBUI_MAIN),
            "exec",
        ),
        module_globals,
        namespace,
    )

    task_id, blockers = namespace["_submit_quick_generation"](
        "subject text", decision, script="Script body."
    )

    assert task_id and not blockers
    params = captured["params"]
    assert params.video_script == "Script body."
    assert params.polish_script is False
    assert params.video_subject == "subject text"
    assert params.viral_reference == ""
