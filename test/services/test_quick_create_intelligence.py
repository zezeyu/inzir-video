"""快速通道智能决策（P2）WebUI 层测试。

用 AST 抽取 Main.py 中的纯决策函数执行：风格推断缓存、画幅平台
建议、素材源降级。不启动 Streamlit 运行时。
"""

import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.models.schema import VideoAspect
from app.services import quick_publish, style_inference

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


class _FakeSessionState(dict):
    """模拟 st.session_state：dict 本身即可。"""


def _fake_st(session=None):
    st = MagicMock()
    st.session_state = session if session is not None else _FakeSessionState()
    return st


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
    namespace = {
        "st": _fake_st(session),
        "industry_inference": SimpleNamespace(
            infer_industry_template=lambda text: "general"
        ),
        "quick_publish": quick_publish,
        "style_inference": style_inference,
        "VideoAspect": VideoAspect,
        "_available_creation_assets": lambda: [],
        "_quick_mode_stock_source": lambda: "pexels",
        "_selected_merchant_profile": lambda: None,
        "_default_free_voice_for_language": lambda: "zh-female",
        "_infer_quick_creation_style": lambda subject: "cinematic",
    }
    _exec_webui_function("_quick_mode_decision", namespace)
    decision = namespace["_quick_mode_decision"]()

    assert decision["video_aspect"] == VideoAspect.landscape.value
    assert decision["aspect_hint"] == "landscape"
    assert decision["platform_hint"] == ""
    assert decision["creation_style"] == "cinematic"


def test_quick_mode_decision_portrait_hint_with_platform():
    session = _FakeSessionState({"quick_create_subject": "抖音装修案例视频"})
    namespace = {
        "st": _fake_st(session),
        "industry_inference": SimpleNamespace(
            infer_industry_template=lambda text: "renovation"
        ),
        "quick_publish": quick_publish,
        "style_inference": style_inference,
        "VideoAspect": VideoAspect,
        "_available_creation_assets": lambda: [],
        "_quick_mode_stock_source": lambda: "",
        "_selected_merchant_profile": lambda: None,
        "_default_free_voice_for_language": lambda: "zh-female",
        "_infer_quick_creation_style": lambda subject: "professional",
    }
    _exec_webui_function("_quick_mode_decision", namespace)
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
