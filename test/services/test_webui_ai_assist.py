"""AI 辅助入口回归测试：商家档案一键填写 + 平台发布文案。

对应 2026-09-30 的两个真实反馈：

1. 点「AI 帮我填好整个档案」没有任何反应（档案没被填写）。两个叠加原因：
   - `st.form` 里的控件值只在「提交」时才回传服务端，AI 填写读不到用户刚敲
     进去的店铺名/行业，模型只能回「信息不全」；
   - 写入 session_state 后又立刻 `st.rerun(scope="app")`，重跑时浏览器把旧的
     （空）控件值回传上来，把刚写入的 AI 内容覆盖掉。
2. 点「AI 帮写发布文案」文案不变化：同源的「写入 + 整页重跑被覆盖」；
   并且文案不分平台、不守各平台标题/正文/话题限制。

这里锁住修复后的行为：写入即生效（不靠重跑）、按平台生成并按平台限额裁剪、
平台按钮复制的是该平台自己那份文案。
"""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

WEBUI_MAIN = Path(__file__).resolve().parents[2] / "webui" / "Main.py"

FAKE_PROFILE_JSON = (
    '{"main_business":"武汉热干面、蛋皮、蛋酒，早餐宵夜都有",'
    '"target_customer":"附近上班族和街坊",'
    '"selling_points":"现磨芝麻酱/热干面管够/十分钟出餐",'
    '"brand_tone":"像武汉街坊说话，爽快热络",'
    '"default_cta":"评论区扣位置，我给你发定位"}'
)

FAKE_SOCIAL_METADATA = {
    "title": "旧房焕新 30 天踩坑记录",
    "caption": "采光差、收纳少的老房怎么改？看这一条就够了。",
    "hashtags": ["#旧房改造", "#装修前后对比"],
}


def _widget_by_key(collection, key):
    for widget in collection:
        if str(getattr(widget, "key", "")) == key:
            return widget
    raise AssertionError(f"missing widget with key={key}")


def _with_app(tmp_path, body, language="zh", library_path=None, monkeypatch=None):
    """在与真实运行一致的配置补丁下启动 AppTest，把 app 交给 body。

    LocalLibrary 读 INZIR_LOCAL_LIBRARY_PATH 环境变量而不是
    config.app.storage_path；不隔离时会落到开发者真实 storage，测试写入
    会污染本地数据（2026-09-30 事故：曾把测试档案写进开发库导致 5 个
    测试连锁失败）。因此这里默认把库指到 tmp_path，需要预置数据的用
    library_path 指定同一个库文件。
    """
    from app.config import config
    from app.services import voice

    if monkeypatch is not None:
        monkeypatch.setenv(
            "INZIR_LOCAL_LIBRARY_PATH",
            str(library_path or (tmp_path / "library.db")),
        )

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


def _open_shops_page(app):
    app.session_state["current_page"] = "shops"
    app.session_state["merchant_profile_expand"] = True
    app.run()
    assert [str(item.value) for item in app.exception] == []


def _form_values(app):
    return {widget.key: widget.value for widget in app.text_area}


def test_ai_fill_profile_writes_values_into_the_form(tmp_path, monkeypatch):
    """点「AI 帮我填好整个档案」后，AI 文案必须立刻出现在表单控件里。"""
    prompts = []

    def fake_generate_response(prompt, app_config=None):
        prompts.append(prompt)
        return FAKE_PROFILE_JSON

    def body(app):
        _open_shops_page(app)
        # 店铺名/行业在表单外：AI 填写必须能读到用户刚敲进去的内容。
        _widget_by_key(app.text_input, "merchant_profile_name_new").set_value(
            "武汉热干面老王"
        ).run()
        _widget_by_key(app.text_input, "merchant_profile_industry_new").set_value(
            "餐饮小吃"
        ).run()

        with patch(
            "app.services.llm._generate_response", fake_generate_response
        ):
            _widget_by_key(app.button, "merchant_profile_ai_fill_new").click().run()

        assert [str(item.value) for item in app.exception] == []
        assert len(prompts) == 1
        assert "武汉热干面老王" in prompts[0]
        assert "餐饮小吃" in prompts[0]

        values = _form_values(app)
        assert values["merchant_profile_business_new"] == "武汉热干面、蛋皮、蛋酒，早餐宵夜都有"
        assert values["merchant_profile_customer_new"] == "附近上班族和街坊"
        # 卖点按行保存：模型给的「/」分隔要换成换行，否则会存成一条。
        assert values["merchant_profile_points_new"] == "现磨芝麻酱\n热干面管够\n十分钟出餐"
        # 语气/结尾话术切到「自定义」，并把 AI 文案写进自定义输入框。
        assert app.session_state["merchant_profile_tone_new"] == "自定义（自己写）"
        assert app.session_state["merchant_profile_cta_new"] == "自定义（自己写）"
        custom_inputs = {
            widget.key: widget.value for widget in app.text_input
        }
        assert custom_inputs["merchant_profile_tone_custom_new"] == "像武汉街坊说话，爽快热络"
        assert custom_inputs["merchant_profile_cta_custom_new"] == "评论区扣位置，我给你发定位"

    _with_app(tmp_path, body, monkeypatch=monkeypatch)


def test_ai_fill_profile_asks_for_shop_info_without_calling_llm(tmp_path, monkeypatch):
    """店铺名和行业都空着时给明确提示，不调用大模型、不写占位话术。"""
    calls = []

    def fake_generate_response(prompt, app_config=None):
        calls.append(prompt)
        return FAKE_PROFILE_JSON

    def body(app):
        _open_shops_page(app)
        with patch(
            "app.services.llm._generate_response", fake_generate_response
        ):
            _widget_by_key(app.button, "merchant_profile_ai_fill_new").click().run()

        assert [str(item.value) for item in app.exception] == []
        assert calls == []
        assert all(value == "" for value in _form_values(app).values())

    _with_app(tmp_path, body, monkeypatch=monkeypatch)


def test_ai_fill_profile_keeps_fields_when_model_output_is_unusable(tmp_path, monkeypatch):
    """模型返回不可解析内容时不写坏档案，也不抛异常。"""
    def body(app):
        _open_shops_page(app)
        _widget_by_key(app.text_input, "merchant_profile_name_new").set_value(
            "武汉热干面老王"
        ).run()

        with patch(
            "app.services.llm._generate_response",
            return_value="店铺信息不足，我补不了。",
        ):
            _widget_by_key(app.button, "merchant_profile_ai_fill_new").click().run()

        assert [str(item.value) for item in app.exception] == []
        values = _form_values(app)
        assert values["merchant_profile_business_new"] == ""
        assert values["merchant_profile_customer_new"] == ""
        assert values["merchant_profile_points_new"] == ""

    _with_app(tmp_path, body, monkeypatch=monkeypatch)


def _record_work(tmp_path, monkeypatch, *, title, script):
    from app.models.schema import VideoParams
    from app.services.local_library import LocalLibrary, record_generated_works

    database_path = tmp_path / "library.db"
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(database_path))
    library = LocalLibrary(database_path)
    video_path = tmp_path / "final-1.mp4"
    video_path.write_bytes(b"fake-mp4-content")
    works = record_generated_works(
        task_id="ai-assist-publish-task",
        params=VideoParams(
            video_subject=title,
            video_script=script,
            video_terms=["装修", "旧房改造"],
        ),
        script=script,
        video_versions=[{"index": 1, "state": "complete", "video": str(video_path)}],
        library=library,
    )
    assert len(works) == 1
    return works[0]


def _open_publish_page(app, work_id):
    app.session_state["current_page"] = "works"
    app.session_state["works_publish_target_id"] = work_id
    app.run()
    assert [str(item.value) for item in app.exception] == []


LONG_TITLE = "老房子住了二十年终于翻新完整改造记录分享给大家看看效果"
LONG_SCRIPT = "这条视频讲的是旧房改造的全过程，从拆旧到完工都拍下来了。"


def test_publish_text_is_generated_per_platform_within_limits(tmp_path, monkeypatch):
    """AI 发布文案按所选平台生成并按平台限额裁剪（标题/正文/话题）。"""
    from app.services import quick_publish

    work = _record_work(tmp_path, monkeypatch, title=LONG_TITLE, script=LONG_SCRIPT)

    def body(app):
        _open_publish_page(app, work.id)

        # 默认停在抖音：默认文案的标题按抖音 50 字上限裁剪、话题按 5 个上限。
        douyin = quick_publish.platform_spec("douyin")
        douyin_key = f"publish_text_{work.id}_douyin"
        douyin_text = app.session_state[douyin_key]
        assert douyin_text.split("\n")[0] == LONG_TITLE[: douyin["title_max"]]
        assert douyin_text.count("#") == 2  # 该作品只有 2 个检索词

        # 平台选择器用平台名（抖音/视频号/小红书/快手），动作文案留给跳转按钮。
        assert [option for option in app.radio[0].options] == [
            "抖音",
            "视频号",
            "小红书",
            "快手",
        ]
        # 切到小红书：标题上限 20 字，默认文案跟着换一份。
        _widget_by_key(
            app.radio, f"publish_platform_{work.id}_zh"
        ).set_value("小红书").run()
        assert [str(item.value) for item in app.exception] == []
        xhs = quick_publish.platform_spec("xiaohongshu")
        assert xhs["title_max"] == 20
        xhs_key = f"publish_text_{work.id}_xiaohongshu"
        assert app.session_state[xhs_key].split("\n")[0] == LONG_TITLE[:20]
        assert _widget_by_key(app.text_area, xhs_key).value == app.session_state[xhs_key]

        # AI 生成：写入当前平台那份文案，界面立刻读到新值（不靠重跑）。
        with patch(
            "app.services.llm.generate_social_metadata",
            return_value=dict(FAKE_SOCIAL_METADATA),
        ):
            _widget_by_key(
                app.button, f"generate_publish_text_{work.id}_xiaohongshu"
            ).click().run()

        assert [str(item.value) for item in app.exception] == []
        generated = app.session_state[xhs_key]
        assert "旧房焕新 30 天踩坑记录" in generated
        assert "看这一条就够了" in generated
        assert "#旧房改造" in generated
        assert _widget_by_key(app.text_area, xhs_key).value == generated

    _with_app(tmp_path, body, monkeypatch=monkeypatch)


def test_publish_platform_buttons_copy_their_own_platform_copy(tmp_path, monkeypatch):
    """点小红书发布按钮复制的必须是小红书那份文案，不是当前显示的那份。"""
    from app.services import quick_publish

    work = _record_work(tmp_path, monkeypatch, title=LONG_TITLE, script=LONG_SCRIPT)
    copied = []

    def fake_copy(text):
        copied.append(text)
        return True

    def body(app):
        _open_publish_page(app, work.id)
        # 首屏停在抖音，但点小红书按钮要复制小红书文案。
        with (
            patch.object(quick_publish, "copy_text_to_clipboard", fake_copy),
            patch("webbrowser.open", lambda url: True),
        ):
            _widget_by_key(
                app.button, f"publish_xiaohongshu_{work.id}"
            ).click().run()

        assert [str(item.value) for item in app.exception] == []
        assert copied == [app.session_state[f"publish_text_{work.id}_xiaohongshu"]]
        assert copied[0] != app.session_state[f"publish_text_{work.id}_douyin"]

    _with_app(tmp_path, body, monkeypatch=monkeypatch)
