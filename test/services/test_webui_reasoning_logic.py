"""推理逻辑回归测试（2026-10-01 审查专项）。

锁定三处审查发现并修复的推理缺陷：
1. 店铺卡片行业徽章：`classify_industry` 无缓存——关键词未命中时，
   每次页面重跑都会对每个档案触发一次大模型调用（成本与延迟问题）；
2. LLM 行业分类输出解析：只接受精确整词，模型输出带装饰
   （“行业：enterprise。”）时会错误回退 general；
3. AI 填档案：模型把「信息不足」占位话术包成 JSON 返回时会被原样
   写进表单污染档案。
"""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

WEBUI_MAIN = Path(__file__).resolve().parents[2] / "webui" / "Main.py"


def _with_app(tmp_path, body, language="zh"):
    """在与真实运行一致的配置补丁下启动 AppTest，把 app 交给 body。"""
    from app.config import config
    from app.services import voice

    test_app_config = dict(
        config.app,
        storage_path=str(tmp_path),
        video_source="pexels",
        match_materials_to_script=False,
    )
    test_ui_config = dict(
        config.ui,
        language=language,
        voice_mode="tts",
        tts_server="azure-tts-v1",
        voice_name="zh-CN-XiaoxiaoNeural-Female",
    )

    with (
        patch.object(config, "app", test_app_config),
        patch.object(config, "ui", test_ui_config),
        patch.object(config, "try_save_config", return_value=True),
        patch.object(voice, "get_all_azure_voices", return_value=[]),
    ):
        app = AppTest.from_file(str(WEBUI_MAIN), default_timeout=60)
        app.session_state["ui_language"] = language
        app.run()
        body(app)


def _isolate_library(tmp_path, monkeypatch):
    database_path = tmp_path / "library.db"
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(database_path))
    return database_path


def _create_profile(tmp_path, name, industry, main_business=""):
    from app.services.local_library import LocalLibrary

    library = LocalLibrary(tmp_path / "library.db")
    return library.create_merchant_profile(
        {
            "name": name,
            "industry": industry,
            "main_business": main_business,
        }
    )


def test_shop_card_industry_badge_classifies_once_across_reruns(
    tmp_path, monkeypatch
):
    """行业徽章跨重跑必须命中缓存：同一档案只允许分类一次。"""
    _isolate_library(tmp_path, monkeypatch)
    # 「美容美甲工作室」不含任何行业关键词 → 走 LLM 分类路径。
    _create_profile(tmp_path, "焕颜美容美甲工作室", "美容美甲")

    calls = {"count": 0}

    def counting_response(*args, **kwargs):
        calls["count"] += 1
        return "general"

    monkeypatch.setattr(
        "app.services.llm._generate_response", counting_response
    )

    def body(app):
        for _ in range(3):
            app.session_state["current_page"] = "shops"
            app.run()
            assert [str(item.value) for item in app.exception] == []

    _with_app(tmp_path, body)
    assert calls["count"] == 1, (
        f"同一档案 3 次渲染触发了 {calls['count']} 次 LLM 分类调用，缓存未生效"
    )


def test_profile_draft_discards_junk_placeholder_values(tmp_path, monkeypatch):
    """模型返回占位话术（信息不足等）时不得写入档案字段。"""
    monkeypatch.setenv(
        "INZIR_LOCAL_LIBRARY_PATH", str(tmp_path / "library.db")
    )

    # streamlit-tour 组件只能在 Streamlit 运行时注册：先经 AppTest 装载
    # webui.Main（进入 sys.modules），之后才能直接引用模块函数，
    # 否则 import 直接报组件声明错误。
    _with_app(tmp_path, lambda app: None)
    from webui import Main as webui_main

    # 全部字段都是占位话术：整体放弃，返回 None。
    monkeypatch.setattr(
        "app.services.llm._generate_response",
        lambda *a, **k: (
            '{"main_business":"信息不足","target_customer":"无法补全",'
            '"selling_points":"暂无","brand_tone":"未知","default_cta":"N/A"}'
        ),
    )
    assert (
        webui_main._generate_profile_draft("某店铺", "餐饮", "武汉") is None
    )

    # 部分字段是占位话术：只保留真实字段，占位字段置空。
    monkeypatch.setattr(
        "app.services.llm._generate_response",
        lambda *a, **k: (
            '{"main_business":"热干面、蛋酒等本地小吃",'
            '"target_customer":"信息不足","selling_points":"现磨芝麻酱/分量足",'
            '"brand_tone":"亲切接地气","default_cta":"来店尝一碗"}'
        ),
    )
    fields = webui_main._generate_profile_draft("老王热干面", "餐饮小吃", "武汉")
    assert fields is not None
    assert fields["business"] == "热干面、蛋酒等本地小吃"
    assert fields["customer"] == ""
    assert fields["points"] == "现磨芝麻酱\n分量足"
    assert fields["tone_custom"] == "亲切接地气"
    assert fields["cta_custom"] == "来店尝一碗"
