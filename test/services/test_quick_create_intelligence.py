"""快速通道智能决策（P2）WebUI 层测试。

用 AST 抽取 Main.py 中的纯决策函数执行：风格推断缓存、画幅平台
建议、素材源降级、模式 Tab 切换与「换一批」轮换。不启动 Streamlit 运行时。
"""

import ast
import builtins
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.models.schema import VideoAspect
from app.services import llm, output_templates, packaging_templates, quick_publish, style_inference
from webui.components import create_wizard

ROOT_DIR = Path(__file__).parent.parent.parent
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"


def _exec_webui_function(name: str, namespace: dict):
    """按名称从 Main.py 抽取单个函数并在给定命名空间里执行。"""
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == name
    )
    module = ast.fix_missing_locations(
        ast.Module(body=[function], type_ignores=[])
    )
    exec(compile(module, str(WEBUI_MAIN), "exec"), namespace)


def _exec_webui_functions(names, namespace: dict):
    """一次抽取多个函数：带内部依赖的函数组（决策 + 轮换辅助）一起执行。"""
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    wanted = set(names)
    functions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in wanted
    ]
    assert {fn.name for fn in functions} == wanted, "Main.py 里的函数被重命名了"
    module = ast.fix_missing_locations(
        ast.Module(body=functions, type_ignores=[])
    )
    exec(compile(module, str(WEBUI_MAIN), "exec"), namespace)


def _webui_module_constant(name: str):
    """读取 Main.py 顶层的简单常量赋值（字典/字符串/元组）。"""
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name
            for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"Main.py 顶层常量不存在：{name}")


class _FakeSessionState(dict):
    """模拟 st.session_state：dict 本身即可。"""


def _fake_st(session=None):
    st = MagicMock()
    st.session_state = session if session is not None else _FakeSessionState()
    return st


def _fake_quick_decision(**overrides):
    """快速通道决策的最小可用替身（字段与 _quick_mode_decision 对齐）。"""
    decision = {
        "industry_template": "general",
        "creation_style": "professional",
        "packaging_template": "marketing",
        "packaging_name_key": "Packaging Marketing",
        "voice_name": "zh-female",
        "video_source": "local",
        "local_asset_count": 3,
        "aspect_hint": "",
        "platform_hint": "",
    }
    decision.update(overrides)
    return decision


def _decision_namespace(
    session,
    stock_sources=(),
    voices=("zh-female",),
    industry="general",
    style="professional",
):
    """构造决策函数的执行命名空间（外部依赖全部替换为可控桩）。"""
    namespace = {
        "st": _fake_st(session),
        "industry_inference": SimpleNamespace(
            infer_industry_template=lambda text: industry
        ),
        "quick_publish": quick_publish,
        "style_inference": style_inference,
        "packaging_templates": packaging_templates,
        "output_templates": output_templates,
        "VideoAspect": VideoAspect,
        "config": SimpleNamespace(app={}, ui={}),
        "voice": SimpleNamespace(get_all_azure_voices=lambda: list(voices)),
        "FREE_TTS_FALLBACK_VOICE": "zh-free-fallback",
        "_available_creation_assets": lambda: [],
        "_selected_merchant_profile": lambda: None,
        "_default_free_voice_for_language": lambda: "zh-female",
        "_infer_quick_creation_style": lambda subject: style,
        "_quick_mode_stock_sources": lambda: list(stock_sources),
        # 全 AI 广告档（PRD 4.2.2）：AI 生成源探测桩 + 组件常量。
        "create_wizard": create_wizard,
        "_configured_ai_video_source": lambda: "",
    }
    _exec_webui_functions(
        (
            "_quick_mode_decision",
            "_quick_decision_rotation",
            "_rotate_quick_choice",
            "_quick_packaging_voice",
            # 一键决策会读用户显式选过的包装模板（非 auto 时不参与轮换）。
            "_current_packaging_template",
        ),
        namespace,
    )
    return namespace


def test_infer_quick_creation_style_prefers_keyword_hits(monkeypatch):
    monkeypatch.setattr(
        style_inference, "classify_creation_style", lambda text: "cinematic"
    )
    namespace = {"st": _fake_st(), "style_inference": style_inference}
    _exec_webui_function("_infer_quick_creation_style", namespace)

    # 促销关键词命中：零成本返回，不碰 LLM 精判。
    assert namespace["_infer_quick_creation_style"]("开业大促销") == "energetic"


def test_infer_quick_creation_style_caches_llm_result(monkeypatch):
    calls = []

    def _fake_classify(text):
        calls.append(text)
        return "warm"

    monkeypatch.setattr(style_inference, "classify_creation_style", _fake_classify)
    session = _FakeSessionState()
    namespace = {"st": _fake_st(session), "style_inference": style_inference}
    _exec_webui_function("_infer_quick_creation_style", namespace)
    infer = namespace["_infer_quick_creation_style"]

    assert infer("塑造可信赖的专家形象") == "warm"
    assert infer("塑造可信赖的专家形象") == "warm"
    assert calls == ["塑造可信赖的专家形象"]  # 第二次命中缓存
    assert session["quick_style_inference_cache"]["塑造可信赖的专家形象"] == "warm"


def test_infer_quick_creation_style_empty_subject_falls_back_to_ui_choice():
    session = _FakeSessionState({"creation_style": "cinematic"})
    namespace = {"st": _fake_st(session), "style_inference": style_inference}
    _exec_webui_function("_infer_quick_creation_style", namespace)
    assert namespace["_infer_quick_creation_style"]("") == "cinematic"
    assert namespace["_infer_quick_creation_style"](None) == "cinematic"


def test_quick_mode_decision_follows_landscape_hint():
    session = _FakeSessionState(
        {"quick_create_subject": "做一条横屏品牌宣传片", "creation_style": "cinematic"}
    )
    namespace = _decision_namespace(
        session, stock_sources=("pexels",), style="cinematic"
    )
    decision = namespace["_quick_mode_decision"]()

    assert decision["video_aspect"] == VideoAspect.landscape.value
    assert decision["aspect_hint"] == "landscape"
    assert decision["platform_hint"] == ""
    assert decision["creation_style"] == "cinematic"


def test_quick_mode_decision_portrait_hint_with_platform():
    session = _FakeSessionState({"quick_create_subject": "抖音装修案例视频"})
    namespace = _decision_namespace(
        session, stock_sources=(), industry="renovation"
    )
    decision = namespace["_quick_mode_decision"]()

    assert decision["video_aspect"] == VideoAspect.portrait.value
    assert decision["aspect_hint"] == "portrait"
    assert decision["platform_hint"] == "douyin"
    assert decision["video_source"] == ""  # 无本地素材且无库存 Key


def test_degrade_quick_local_source_switches_to_stock():
    params = SimpleNamespace(video_source="local", video_materials=["a.mp4"])
    namespace = {
        "_quick_mode_stock_source": lambda: "pixabay",
    }
    _exec_webui_function("_degrade_quick_local_source", namespace)

    assert namespace["_degrade_quick_local_source"](params, []) == "pixabay"
    assert params.video_source == "pixabay"
    assert params.video_materials == []


def test_degrade_quick_local_source_keeps_local_when_materials_exist():
    params = SimpleNamespace(video_source="local", video_materials=["a.mp4"])
    namespace = {
        "_quick_mode_stock_source": lambda: "pixabay",
    }
    _exec_webui_function("_degrade_quick_local_source", namespace)

    assert namespace["_degrade_quick_local_source"](params, ["a.mp4"]) == ""
    assert params.video_source == "local"


def test_degrade_quick_local_source_no_stock_available():
    params = SimpleNamespace(video_source="local", video_materials=[])
    namespace = {
        "_quick_mode_stock_source": lambda: "",
    }
    _exec_webui_function("_degrade_quick_local_source", namespace)

    # 没有可降级的免费库存源时保持 local，交由 blockers 提示用户。
    assert namespace["_degrade_quick_local_source"](params, []) == ""
    assert params.video_source == "local"


def test_degrade_quick_local_source_ignores_non_local_sources():
    params = SimpleNamespace(video_source="pexels", video_materials=[])
    namespace = {
        "_quick_mode_stock_source": lambda: "pixabay",
    }
    _exec_webui_function("_degrade_quick_local_source", namespace)

    assert namespace["_degrade_quick_local_source"](params, []) == ""
    assert params.video_source == "pexels"


# ---------------------------------------------------------------------------
# 「换一批」轮换：点击后展示内容必须真的换一组（原实现只 rerun，等于没反应）
# ---------------------------------------------------------------------------


def test_decision_keeps_auto_pick_at_rotation_zero():
    """轮换序号为 0 时全部取自动推断的首选，不能被轮换逻辑带偏。"""
    session = _FakeSessionState(
        {
            "quick_create_subject": "开业促销活动",
            "voice_name": "",  # 未显式选音色 → 用包装模板自带的腔调
            "ui_language": "zh-CN",
        }
    )
    namespace = _decision_namespace(
        session,
        stock_sources=("pexels", "pixabay"),
        voices=("zh-A", "zh-B", "zh-C"),
        style="energetic",
    )
    decision = namespace["_quick_mode_decision"]()

    # 无任何关键词命中时回落到通用包装，音色由该包装决定（中文界面直接用）
    expected_packaging = packaging_templates.recommend_packaging_template(
        subject="开业促销活动"
    )
    expected_voice = output_templates.get_voice_template(
        packaging_templates.get_packaging_template(
            expected_packaging
        ).voice_template
    ).voice_name
    assert decision["packaging_template"] == expected_packaging
    assert decision["voice_name"] == expected_voice
    assert decision["creation_style"] == "energetic"
    assert decision["video_source"] == "pexels"


def test_decision_rotation_switches_packaging_style_and_source():
    """rotation=1 时包装/风格/素材源都要换到下一个候选。

    「换一批」换的是整套包装（字幕、配音、转场、节奏、配乐一起变），
    因此音色必须跟着包装走，而不是只换一个展示标签。
    """
    session = _FakeSessionState(
        {
            "quick_create_subject": "开业促销活动",
            "voice_name": "",
            "ui_language": "zh-CN",
        }
    )
    namespace = _decision_namespace(
        session,
        stock_sources=("pexels", "pixabay"),
        voices=("zh-A", "zh-B", "zh-C"),
        style="energetic",
    )
    candidates = packaging_templates.packaging_candidates(subject="开业促销活动")
    session["quick_decision_rotation"] = 1
    decision = namespace["_quick_mode_decision"]()

    assert decision["packaging_template"] == candidates[1]
    assert decision["packaging_template"] != candidates[0]
    assert decision["creation_style"] != "energetic"
    assert decision["creation_style"] in style_inference.STYLE_IDS
    assert decision["video_source"] == "pixabay"


def test_decision_rotation_keeps_explicit_voice_choice():
    """用户在音色页显式选过声音时，「换一批」不擅自改他的音色。"""
    session = _FakeSessionState(
        {
            "quick_create_subject": "开业促销",
            "voice_name": "my-voice",
            "ui_language": "zh-CN",
        }
    )
    namespace = _decision_namespace(
        session, stock_sources=("pexels",), voices=("zh-A", "zh-B")
    )
    session["quick_decision_rotation"] = 1
    assert namespace["_quick_mode_decision"]()["voice_name"] == "my-voice"


def test_packaging_voice_falls_back_to_language_default_for_non_chinese():
    """模板音色是中文腔调，非中文界面必须回落到该语言的免费默认音色。"""
    session = _FakeSessionState({"ui_language": "en-US"})
    namespace = _decision_namespace(session)
    assert namespace["_quick_packaging_voice"]("variety") == "zh-female"  # 桩返回值
    assert namespace["_quick_packaging_voice"]("variety") != output_templates.get_voice_template(
        packaging_templates.PACKAGING_TEMPLATES["variety"].voice_template
    ).voice_name


def test_packaging_voice_uses_template_voice_for_chinese():
    session = _FakeSessionState({"ui_language": "zh-CN"})
    namespace = _decision_namespace(session)
    expected = output_templates.get_voice_template(
        packaging_templates.PACKAGING_TEMPLATES["variety"].voice_template
    ).voice_name
    assert namespace["_quick_packaging_voice"]("variety") == expected


def test_rotate_quick_choice_handles_empty_and_bad_rotation():
    namespace = {}
    _exec_webui_function("_rotate_quick_choice", namespace)
    rotate = namespace["_rotate_quick_choice"]

    assert rotate([], 3) == ""
    assert rotate([None, ""], 3) == ""
    assert rotate(["only"], 5) == "only"
    assert rotate(["a", "b"], "bad") == "a"


def test_reroll_quick_decision_bumps_rotation_and_clears_style_cache():
    """「换一批」回调：推进轮换序号，并清掉当前主题的风格精判缓存。"""
    session = _FakeSessionState(
        {
            "quick_create_subject": "主题A",
            "quick_style_inference_cache": {"主题A": "warm", "主题B": "cinematic"},
        }
    )
    namespace = {"st": _fake_st(session), "logger": MagicMock()}
    _exec_webui_functions(
        ("_reroll_quick_decision", "_quick_decision_rotation"), namespace
    )
    namespace["_reroll_quick_decision"]()

    assert session["quick_decision_rotation"] == 1
    assert session["quick_style_inference_cache"] == {"主题B": "cinematic"}

    namespace["_reroll_quick_decision"]()
    assert session["quick_decision_rotation"] == 2


# ---------------------------------------------------------------------------
# 「调整」：把一句话带进精细模式，并把页面切到精细模式 Tab
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# 画面包装画廊：选卡片要把字幕预设一起同步，否则出片与卡片预览不符
# ---------------------------------------------------------------------------


def _packaging_namespace(session):
    calls = []
    namespace = {
        "st": _fake_st(session),
        "logger": MagicMock(),
        "config": SimpleNamespace(ui={}),
        "packaging_templates": packaging_templates,
        "output_templates": output_templates,
        "_set_runtime_config": lambda section, key, value: calls.append(
            (section, key, value)
        ),
        "_select_subtitle_template": lambda template_id: calls.append(
            ("subtitle", template_id)
        ),
    }
    _exec_webui_functions(
        ("_select_packaging_template", "_current_packaging_template"),
        namespace,
    )
    namespace["calls"] = calls
    return namespace


def test_select_packaging_template_syncs_subtitle_preset():
    session = _FakeSessionState()
    namespace = _packaging_namespace(session)
    namespace["_select_packaging_template"]("variety")

    preset = packaging_templates.PACKAGING_TEMPLATES["variety"]
    assert session["packaging_template"] == "variety"
    assert ("ui", "packaging_template", "variety") in namespace["calls"]
    # 字幕预设必须跟着包装走，否则用户看到的是综艺卡片 + 经典字幕
    assert ("subtitle", preset.subtitle_template) in namespace["calls"]


def test_select_packaging_auto_hands_subtitle_back_to_matching():
    session = _FakeSessionState()
    namespace = _packaging_namespace(session)
    namespace["_select_packaging_template"](packaging_templates.PACKAGING_ID_AUTO)

    assert session["packaging_template"] == "auto"
    assert ("subtitle", "auto") in namespace["calls"]


def test_current_packaging_template_normalizes_bad_state():
    session = _FakeSessionState({"packaging_template": "bogus"})
    namespace = _packaging_namespace(session)
    assert namespace["_current_packaging_template"]() == (
        packaging_templates.PACKAGING_ID_AUTO
    )

    session["packaging_template"] = "tech"
    assert namespace["_current_packaging_template"]() == "tech"


def test_switch_quick_card_to_fine_mode_sets_subject_step_and_mode(monkeypatch):
    session = _FakeSessionState()
    namespace = {
        "st": _fake_st(session),
        "localized_widget_key": lambda name: f"{name}_zh",
        "CREATE_MODE_TAB_KEY": _webui_module_constant("CREATE_MODE_TAB_KEY"),
        "CREATE_MODE_FINE": _webui_module_constant("CREATE_MODE_FINE"),
        # 追爆款文案交接（有预填时的行为由 AppTest 用例覆盖）。
        "_current_quick_prefill_script": lambda: "",
    }
    monkeypatch.setattr(
        "streamlit.session_state", session, raising=False
    )
    _exec_webui_function("_switch_quick_card_to_fine_mode", namespace)
    namespace["_switch_quick_card_to_fine_mode"]("  装修公司工地巡检  ")

    assert session["video_subject"] == "装修公司工地巡检"
    assert session["create_step"] == 1
    assert session["create_mode"] == "fine"


def test_switch_quick_card_to_fine_mode_ignores_blank_subject():
    session = _FakeSessionState({"video_subject": "原有主题"})
    namespace = {
        "st": _fake_st(session),
        "localized_widget_key": lambda name: f"{name}_zh",
        "CREATE_MODE_TAB_KEY": _webui_module_constant("CREATE_MODE_TAB_KEY"),
        "CREATE_MODE_FINE": _webui_module_constant("CREATE_MODE_FINE"),
        # 追爆款文案交接（有预填时的行为由 AppTest 用例覆盖）。
        "_current_quick_prefill_script": lambda: "",
    }
    _exec_webui_function("_switch_quick_card_to_fine_mode", namespace)
    namespace["_switch_quick_card_to_fine_mode"]("   ")

    assert session["video_subject"] == "原有主题"
    assert session["create_mode"] == "fine"


# ---------------------------------------------------------------------------
# 模式 Tab：不用 st.tabs（服务端无法切换），改为面板 + 隐藏样式
# ---------------------------------------------------------------------------


def test_hide_inactive_create_mode_collapses_without_removing_from_layout():
    """未激活面板必须「折叠但仍在布局里」。

    回归：用 display:none 隐藏时列宽会被测成 0，切回该 Tab 时旧 DOM 先以
    0 宽露出来（文字竖排、整页炸开），几秒后才恢复。
    """
    namespace = {
        "st": _fake_st(),
        "CREATE_MODE_QUICK": _webui_module_constant("CREATE_MODE_QUICK"),
        "CREATE_MODE_FINE": _webui_module_constant("CREATE_MODE_FINE"),
    }
    _exec_webui_function("_hide_inactive_create_mode", namespace)

    namespace["_hide_inactive_create_mode"](namespace["CREATE_MODE_QUICK"])
    html = namespace["st"].markdown.call_args.args[0]
    assert "st-key-create_mode_panel_fine" in html
    assert "flex:0 0 0" in html
    assert "height:0" in html
    assert "visibility:hidden" in html
    assert "display:none" not in html

    namespace["st"].markdown.reset_mock()
    namespace["_hide_inactive_create_mode"](namespace["CREATE_MODE_FINE"])
    html = namespace["st"].markdown.call_args.args[0]
    assert "st-key-create_mode_panel_quick" in html
    assert "st-key-create_mode_panel_fine" not in html


# ---------------------------------------------------------------------------
# 页面渲染：决策行 HTML 不能被 Markdown 判成代码块而漏出 </div> 文本
# ---------------------------------------------------------------------------


class _FakeContainer:
    def __init__(self, st):
        self._st = st

    def __enter__(self):
        return self._st

    def __exit__(self, *exc):
        return False


def _markdown_html_blocks(fake_st):
    return [
        call.args[0]
        for call in fake_st.markdown.call_args_list
        if call.args and isinstance(call.args[0], str) and "<div" in call.args[0]
    ]


def _looks_like_markdown_codeblock(html: str) -> bool:
    """HTML 里出现"空行 + 缩进的闭合标签"时，Markdown 会把它当代码块显示。"""
    lines = html.splitlines()
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "" and lines[index - 1].strip() == "":
            continue
        if line.startswith("    ") and line.strip().startswith("</"):
            return True
    return False


def test_quick_card_markdown_has_no_stray_div_or_codeblock_risk():
    """回归：决策行曾因多行缩进 + 空行，把 </div> 当文本显示在页面上。"""
    fake_st = MagicMock()
    fake_st.session_state = _FakeSessionState(
        {"last_generation_mode": "quick"}  # 快速任务在前台时才渲染进度
    )
    fake_st.container = lambda **kwargs: _FakeContainer(fake_st)
    fake_st.text_area.return_value = ""
    fake_st.columns = lambda spec: [_FakeContainer(fake_st) for _ in spec]
    fake_st.button.return_value = False

    namespace = {
        "st": fake_st,
        "tr": lambda key: key,
        "logger": MagicMock(),
        "_active_create_mode": lambda: "quick",
        "_quick_mode_decision": lambda: _fake_quick_decision(),
        "_friendly_voice_label": lambda name: name,
        "_QUICK_CREATE_INDUSTRY_LABELS": _webui_module_constant(
            "_QUICK_CREATE_INDUSTRY_LABELS"
        ),
        "_QUICK_CREATE_STYLE_LABELS": _webui_module_constant(
            "_QUICK_CREATE_STYLE_LABELS"
        ),
        "quick_publish": quick_publish,
        "packaging_templates": packaging_templates,
        "llm": llm,
        "_submit_quick_generation": MagicMock(),
        "_toast_quick_submission_feedback": MagicMock(),
        "_render_current_generation_task": MagicMock(),
        "_switch_quick_card_to_fine_mode": MagicMock(),
        "_reroll_quick_decision": MagicMock(),
        # 决策行下方的包装模板下拉（一键模式显式选模板入口）。
        "_render_quick_packaging_picker": MagicMock(),
        # 四步流程第一步：选画面素材（面板交互另有 AppTest 用例覆盖）。
        "_render_quick_material_step": MagicMock(),
        # 文案确认区（第五十四批）：pending 中转 / 方案草稿 / 清空走桩。
        "_apply_pending_quick_script": MagicMock(),
        "_quick_generate_plan_draft": MagicMock(),
        "_clear_quick_script_draft": MagicMock(),
        "QUICK_PREFILL_SCRIPT_KEY": "quick_prefill_script",
        "QUICK_PREFILL_SCRIPT_EDITOR_KEY": "quick_prefill_script_editor",
        # 四步向导外壳（v3）：步骤条/摘要/分步卡走真实组件，HTML 平衡性照测。
        "create_wizard": create_wizard,
        "_quick_wizard_step": None,
        "_quick_wizard_summary_items": None,
        "_quick_wizard_footer": None,
        # 第②④步（v3 补齐）：主题/口气胶囊与版本数的常量与回调。
        "time": __import__("time"),
        "QUICK_SUBJECT_CHIPS": _webui_module_constant("QUICK_SUBJECT_CHIPS"),
        "QUICK_TONE_PRESETS": _webui_module_constant("QUICK_TONE_PRESETS"),
        "_set_quick_subject": MagicMock(),
        "_set_quick_tone_preset": MagicMock(),
        "_set_quick_video_count": MagicMock(),
        "_quick_tone_prompt": lambda: "",
        # 「开始制作」忙碌态：无任务在跑（按钮恢复常态）。
        "_processing_generation_task_id": lambda: None,
        # 追爆款文案交接：无预填时保持原行为（预填路径由 AppTest 覆盖）。
        "_current_quick_prefill_script": lambda: "",
    }
    for fn_name in (
        "_quick_wizard_step",
        "_quick_wizard_summary_items",
        "_quick_wizard_footer",
        "_render_quick_create_card",
    ):
        _exec_webui_function(fn_name, namespace)
    namespace["_render_quick_create_card"]()

    blocks = _markdown_html_blocks(fake_st)
    assert blocks, "快速通道卡片没有渲染任何 HTML"
    for html in blocks:
        assert html.count("<div") == html.count("</div>"), html
        assert not _looks_like_markdown_codeblock(html), html
    decision = next(html for html in blocks if "inzir-wiz-rows" in html)
    assert decision.count("<span") == decision.count("</span>")


# ---------------------------------------------------------------------------
# 同一任务的进度全页只能渲染一处：两个模式面板都会渲染（未激活的仅被样式
# 隐藏），任一面板无条件渲染都会触发 StreamlitDuplicateElementKey 崩页。
# ---------------------------------------------------------------------------


def _card_namespace(session, current_task_renderer):
    fake_st = MagicMock()
    fake_st.session_state = session
    fake_st.container = lambda **kwargs: _FakeContainer(fake_st)
    fake_st.text_area.return_value = ""
    fake_st.columns = lambda spec: [_FakeContainer(fake_st) for _ in spec]
    fake_st.button.return_value = False
    return {
        "st": fake_st,
        "tr": lambda key: key,
        "logger": MagicMock(),
        "_quick_mode_decision": lambda: _fake_quick_decision(),
        "_friendly_voice_label": lambda name: name,
        "_QUICK_CREATE_INDUSTRY_LABELS": _webui_module_constant(
            "_QUICK_CREATE_INDUSTRY_LABELS"
        ),
        "_QUICK_CREATE_STYLE_LABELS": _webui_module_constant(
            "_QUICK_CREATE_STYLE_LABELS"
        ),
        "quick_publish": quick_publish,
        "packaging_templates": packaging_templates,
        "llm": llm,
        "_submit_quick_generation": MagicMock(),
        "_toast_quick_submission_feedback": MagicMock(),
        "_render_current_generation_task": current_task_renderer,
        "_switch_quick_card_to_fine_mode": MagicMock(),
        "_reroll_quick_decision": MagicMock(),
        "_render_quick_packaging_picker": MagicMock(),
        # 四步流程第一步：选画面素材（面板交互另有 AppTest 用例覆盖）。
        "_render_quick_material_step": MagicMock(),
        # 文案确认区（第五十四批）：pending 中转 / 方案草稿 / 清空走桩。
        "_apply_pending_quick_script": MagicMock(),
        "_quick_generate_plan_draft": MagicMock(),
        "_clear_quick_script_draft": MagicMock(),
        "QUICK_PREFILL_SCRIPT_KEY": "quick_prefill_script",
        "QUICK_PREFILL_SCRIPT_EDITOR_KEY": "quick_prefill_script_editor",
        # 四步向导外壳（v3）：步骤条/摘要/分步卡走真实组件，HTML 平衡性照测。
        "create_wizard": create_wizard,
        "_quick_wizard_step": None,
        "_quick_wizard_summary_items": None,
        "_quick_wizard_footer": None,
        # 第②④步（v3 补齐）：主题/口气胶囊与版本数的常量与回调。
        "time": __import__("time"),
        "QUICK_SUBJECT_CHIPS": _webui_module_constant("QUICK_SUBJECT_CHIPS"),
        "QUICK_TONE_PRESETS": _webui_module_constant("QUICK_TONE_PRESETS"),
        "_set_quick_subject": MagicMock(),
        "_set_quick_tone_preset": MagicMock(),
        "_set_quick_video_count": MagicMock(),
        "_quick_tone_prompt": lambda: "",
        # 「开始制作」忙碌态：无任务在跑（按钮恢复常态）。
        "_processing_generation_task_id": lambda: None,
        # 追爆款文案交接：无预填时保持原行为（预填路径由 AppTest 覆盖）。
        "_current_quick_prefill_script": lambda: "",
    }


def test_quick_card_renders_task_progress_only_while_quick_tab_is_active():
    renderer = MagicMock()
    session = _FakeSessionState(
        {"last_generation_mode": "quick", "current_generation_task_id": "task-1"}
    )
    namespace = _card_namespace(session, renderer)
    namespace["_active_create_mode"] = lambda: "fine"
    for fn_name in (
        "_quick_wizard_step",
        "_quick_wizard_summary_items",
        "_quick_wizard_footer",
        "_render_quick_create_card",
    ):
        _exec_webui_function(fn_name, namespace)
    namespace["_render_quick_create_card"]()
    renderer.assert_not_called()

    namespace["_active_create_mode"] = lambda: "quick"
    namespace["_render_quick_create_card"]()
    renderer.assert_called_once()


def test_active_create_mode_defaults_to_quick_and_reads_mode_state():
    session = _FakeSessionState({"ui_language": "zh-CN"})
    namespace = {
        "st": _fake_st(session),
        "localized_widget_key": lambda name: f"{name}_zh-CN",
        "CREATE_MODE_QUICK": _webui_module_constant("CREATE_MODE_QUICK"),
        "CREATE_MODE_FINE": _webui_module_constant("CREATE_MODE_FINE"),
        "CREATE_MODE_TAB_KEY": _webui_module_constant("CREATE_MODE_TAB_KEY"),
    }
    _exec_webui_function("_active_create_mode", namespace)

    assert namespace["_active_create_mode"]() == "quick"
    session["create_mode"] = "fine"
    assert namespace["_active_create_mode"]() == "fine"
    session["create_mode"] = "bogus"
    assert namespace["_active_create_mode"]() == "quick"


# ---------------------------------------------------------------------------
# R3 默认值贯通：精细模式初值来自自动决策，用户选择优先
# ---------------------------------------------------------------------------


def _creation_style_presets_stub():
    """与 Main.py 的 CREATION_STYLE_PRESETS 同构的字面量版本（AST 抽取不了枚举）。"""
    from app.models.schema import VideoTransitionMode

    return {
        "professional": {
            "transition": VideoTransitionMode.fade_in.value,
            "aspect": VideoAspect.portrait.value,
            "clip_duration": 4,
        },
        "energetic": {
            "transition": VideoTransitionMode.shuffle.value,
            "aspect": VideoAspect.portrait.value,
            "clip_duration": 2,
        },
        "warm": {
            "transition": VideoTransitionMode.fade_in.value,
            "aspect": VideoAspect.portrait.value,
            "clip_duration": 5,
        },
        "cinematic": {
            "transition": VideoTransitionMode.zoom_in.value,
            "aspect": VideoAspect.landscape.value,
            "clip_duration": 5,
        },
    }


def _seed_namespace(session, config_ui=None, config_app=None, style="professional"):
    """构造 R3 种子函数的执行命名空间（外部依赖全部替换为可控桩）。"""
    recorded_config = []
    namespace = {
        "st": _fake_st(session),
        "config": SimpleNamespace(
            ui=dict(config_ui or {}), app=dict(config_app or {})
        ),
        "quick_publish": quick_publish,
        "VideoAspect": VideoAspect,
        "CREATION_STYLE_PRESETS": _creation_style_presets_stub(),
        "localized_widget_key": lambda name, *parts: "_".join([name, *parts]),
        "_infer_quick_creation_style": lambda subject: style,
        "_set_runtime_config": lambda section, key, value: recorded_config.append(
            (section, key, value)
        )
        or True,
    }
    _exec_webui_functions(
        (
            "_write_creation_style_presets",
            "_apply_creation_style",
            "_mark_fine_aspect_manual",
            "_seed_fine_aspect_hint",
            "_seed_fine_mode_defaults",
        ),
        namespace,
    )
    namespace["_recorded_config"] = recorded_config
    return namespace


def test_seed_fine_mode_defaults_infers_style_only_and_leaves_pro_controls_alone():
    """无历史选择时只写风格 chips 值；转场/节奏等专业控件保持原样。

    自动种子只负责「风格初值 + 画幅建议」两件事：把风格 preset 的转场/节奏
    一起写进控件，会覆盖用户在设置里存过的值（这正是 R3 中途改设计的原因）。
    转场/节奏交给智能包装在提交期用「默认值哨兵」接管。
    """
    session = _FakeSessionState({"video_subject": "开业大促销"})
    namespace = _seed_namespace(session, style="energetic")
    namespace["_seed_fine_mode_defaults"]()

    assert session["creation_style"] == "energetic"
    assert session["fine_defaults_seed"]["style"] == "inferred"
    assert "video_transition_mode_select_en" not in session
    assert "video_clip_duration_select_en" not in session


def test_seed_fine_mode_defaults_platform_hint_overrides_style_preset():
    """平台竖屏信号胜过风格 preset 的画幅（与快速通道口径一致）。"""
    session = _FakeSessionState({"video_subject": "发抖音的开业大促销"})
    namespace = _seed_namespace(session, style="cinematic")
    namespace["_seed_fine_mode_defaults"]()

    assert session["video_aspect_for_pexels"] == VideoAspect.portrait.value


def test_seed_fine_mode_defaults_landscape_hint_writes_landscape():
    session = _FakeSessionState({"video_subject": "做一条横屏品牌宣传片"})
    namespace = _seed_namespace(session, style="professional")
    namespace["_seed_fine_mode_defaults"]()

    assert session["video_aspect_for_pexels"] == VideoAspect.landscape.value


def test_seed_fine_mode_defaults_respects_saved_style_choice():
    """ui.creation_style 有历史保存值 = 用户上次的选择，推断不再接管。"""
    session = _FakeSessionState(
        {"video_subject": "开业大促销", "creation_style": "warm"}
    )
    namespace = _seed_namespace(
        session, style="energetic", config_ui={"creation_style": "warm"}
    )
    namespace["_seed_fine_mode_defaults"]()

    assert session["creation_style"] == "warm"
    assert session["fine_defaults_seed"]["style"] == "manual"
    # manual 时连 preset 联动都不做，避免覆盖用户已调过的专业控件
    assert "video_clip_duration_select_en" not in session


def test_seed_fine_mode_defaults_skips_same_subject_and_reseeds_on_change():
    session = _FakeSessionState({"video_subject": "主题一"})
    namespace = _seed_namespace(session, style="warm")
    seed_defaults = namespace["_seed_fine_mode_defaults"]
    seed_defaults()
    assert session["creation_style"] == "warm"

    # 同一主题重复调用不重算：换推断桩也不生效
    namespace["_infer_quick_creation_style"] = lambda subject: "cinematic"
    seed_defaults()
    assert session["creation_style"] == "warm"

    # 主题变化后重新推断
    session["video_subject"] = "主题二"
    seed_defaults()
    assert session["creation_style"] == "cinematic"


def test_seed_fine_aspect_hint_skips_portrait_for_coverr():
    """coverr 素材库几乎全是 16:9，竖屏建议不落地，横屏建议照常。"""
    session = _FakeSessionState({"video_source_select": "coverr"})
    namespace = _seed_namespace(session)
    namespace["_seed_fine_aspect_hint"]("发抖音的促销视频")
    assert "video_aspect_for_coverr" not in session

    namespace["_seed_fine_aspect_hint"]("做一条横屏品牌宣传片")
    assert session["video_aspect_for_coverr"] == VideoAspect.landscape.value


def test_seed_fine_mode_defaults_respects_manual_aspect():
    session = _FakeSessionState(
        {"video_subject": "发抖音的促销", "fine_defaults_seed": {"aspect": "manual"}}
    )
    namespace = _seed_namespace(session)
    namespace["_seed_fine_mode_defaults"]()

    assert "video_aspect_for_pexels" not in session


def test_apply_creation_style_marks_manual_and_persists_choice():
    """用户手动切风格：写推荐值、持久化 ui.creation_style、标记 manual。"""
    session = _FakeSessionState(
        {"creation_style": "warm", "fine_defaults_seed": {"subject": "x", "style": "inferred"}}
    )
    namespace = _seed_namespace(session)
    namespace["_apply_creation_style"]()

    assert session["fine_defaults_seed"]["style"] == "manual"
    assert ("ui", "creation_style", "warm") in namespace["_recorded_config"]
    assert session["video_clip_duration_select_en"] == 5


def test_mark_fine_aspect_manual_blocks_future_hints():
    session = _FakeSessionState({"video_subject": "主题一"})
    namespace = _seed_namespace(session)
    namespace["_mark_fine_aspect_manual"]()
    namespace["_seed_fine_mode_defaults"]()

    assert session["fine_defaults_seed"]["aspect"] == "manual"
    session["video_subject"] = "发抖音的促销"
    namespace["_seed_fine_mode_defaults"]()
    assert "video_aspect_for_pexels" not in session


def test_quick_mode_decision_accepts_subject_and_script_override():
    """改文案重做：决策随被重做任务的主题与修改后文案走，不读一键输入框。"""
    session = _FakeSessionState({"quick_create_subject": "完全无关的日常 vlog"})
    namespace = _decision_namespace(session, style="professional")
    decision = namespace["_quick_mode_decision"](
        subject_override="做一条横屏品牌宣传片",
        script_override="全套价格只要 99 元，报价从速",
    )

    assert decision["video_aspect"] == VideoAspect.landscape.value
    assert decision["packaging_template"] == "quote"


def test_quick_mode_decision_without_override_keeps_old_behavior():
    session = _FakeSessionState({"quick_create_subject": "记录我的日常 vlog"})
    namespace = _decision_namespace(session, style="professional")
    decision = namespace["_quick_mode_decision"]()

    assert decision["packaging_template"] == "vlog"


# ---------------------------------------------------------------------------
# R3 任务恢复：恢复即用户上次的选择，自动推断让位
# ---------------------------------------------------------------------------


def _exec_webui_functions_autostub(names, namespace: dict):
    """执行 Main.py 函数，未显式提供的全局依赖一律用 MagicMock 兜底。

    `_apply_restored_params` 引用了三十来个模块常量与辅助函数，逐个打桩噪音
    太大；这里按 AST 静态收集函数体实际引用到的名字，缺什么补什么。真实依赖
    仍由调用方显式传入，显式传入的优先。

    注意内置名（`str`/`bool`/`min`…）在 AST 里同样是 Name 节点，绝不能打桩，
    否则会把 `str(x)` 换成 MagicMock，断言全变成假象。
    """
    tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
    wanted = set(names)
    functions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in wanted
    ]
    assert {fn.name for fn in functions} == wanted, "Main.py 里的函数被重命名了"
    referenced = {
        node.id for fn in functions for node in ast.walk(fn) if isinstance(node, ast.Name)
    }
    for name in referenced - set(namespace) - set(dir(builtins)):
        namespace[name] = MagicMock()
    module = ast.fix_missing_locations(ast.Module(body=functions, type_ignores=[]))
    exec(compile(module, str(WEBUI_MAIN), "exec"), namespace)


def _restore_namespace(session):
    """构造恢复函数的执行命名空间：真实模块 + 其余自动打桩。"""
    namespace = {
        "st": _fake_st(session),
        "os": os,
        "packaging_templates": packaging_templates,
        "llm": llm,
        "output_templates": output_templates,
        "VideoAspect": VideoAspect,
        "CREATION_STYLE_PRESETS": _creation_style_presets_stub(),
    }
    _exec_webui_functions_autostub(
        (
            "_apply_restored_params",
            "_seed_fine_mode_defaults",
            "_seed_fine_aspect_hint",
        ),
        namespace,
    )
    return namespace


def test_apply_restored_params_restores_packaging_and_marks_seed_manual():
    """恢复历史任务：包装模板写回（画廊卡片亮起），种子标记 manual。"""
    session = _FakeSessionState({"creation_style": "warm"})
    namespace = _restore_namespace(session)

    assert (
        namespace["_apply_restored_params"](
            {
                "video_subject": "拖车救援宣传",
                "creation_style": "energetic",
                "packaging_template": "quote",
            }
        )
        is True
    )

    assert session["creation_style"] == "energetic"
    assert session["packaging_template"] == "quote"
    assert session["fine_defaults_seed"] == {
        "subject": "拖车救援宣传",
        "style": "manual",
        "aspect": "manual",
    }


def test_apply_restored_params_ignores_unknown_packaging_id():
    session = _FakeSessionState()
    namespace = _restore_namespace(session)
    namespace["_apply_restored_params"](
        {"video_subject": "x", "packaging_template": "不存在的包装"}
    )

    assert "packaging_template" not in session


def test_restored_task_keeps_style_and_aspect_when_subject_edited():
    """恢复后编辑主题：推断不再接管，恢复回来的风格/画幅原样保留。"""
    session = _FakeSessionState()
    namespace = _restore_namespace(session)
    namespace["_apply_restored_params"](
        {
            "video_subject": "旧主题",
            "creation_style": "cinematic",
            "video_aspect": VideoAspect.landscape.value,
        }
    )

    session["video_subject"] = "发抖音的拖车救援"
    namespace["_seed_fine_mode_defaults"]()

    assert session["creation_style"] == "cinematic"
    assert "video_aspect_for_pexels" not in session
    assert session["fine_defaults_seed"]["subject"] == "发抖音的拖车救援"
