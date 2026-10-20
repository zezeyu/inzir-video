"""剪辑指导方案（director）守护：封闭词表、降级链、文案同步。

产品定位：JSON 是引擎与大模型的内部合同，用户只看文案。方案必须可降级
（解析失败 → None → 调用方退回只出文案老路径），永不挡出片。
"""

import json

from app.services import creative_modes, director


def _plan_payload() -> dict:
    return {
        "title_text": "汽车托运三千公里，到底怎么收费？",
        "title_style_id": "open_headline",
        "title_start_sec": 0,
        "title_end_sec": 3,
        "sentences": [
            {
                "id": "s1",
                "text": "三千多公里你不会真的托运回去吧？",
                "role": "hook",
                "emphasis": ["三千多公里"],
                "pause_after_sec": 0.5,
            },
            {
                "id": "s2",
                "text": "现在汽车托运每公里不到5毛钱，比油费还划算",
                "role": "point",
                "emphasis": ["不到5毛钱"],
            },
        ],
        "visuals": [
            {
                "sentence_id": "s1",
                "source": "local",
                "hint": "运车板车在高速上行驶",
                "camera": "push_in",
            }
        ],
        "subtitle_style_id": "hot_quote",
        "transition": "ZoomIn",
    }


def test_generate_plan_parses_fenced_json():
    raw = "好的，方案如下：\n```json\n" + json.dumps(_plan_payload(), ensure_ascii=False) + "\n```"
    plan = director.generate_director_plan(
        "汽车托运价格", llm_fn=lambda prompt: raw
    )
    assert plan is not None
    assert plan.title_text.startswith("汽车托运")
    assert plan.sentences[0].role == "hook"
    assert plan.visuals[0].camera == "push_in"
    assert plan.packaging_id == ""


def test_yellow_blue_director_prompt_is_not_logistics_only():
    prompts = []

    def respond(prompt):
        prompts.append(prompt)
        return json.dumps(_plan_payload(), ensure_ascii=False)

    director.generate_director_plan(
        "室内装修设计亮点", script_text="空间更通透", packaging_id="logistics_yellow_blue",
        llm_fn=respond,
    )
    assert "不限定物流行业" in prompts[0]
    assert "室内装修设计亮点" in prompts[0]


def test_ai_creative_mode_injects_skill_rules_into_director_prompt():
    prompts = []

    def respond(prompt):
        prompts.append(prompt)
        return json.dumps(_plan_payload(), ensure_ascii=False)

    director.generate_director_plan(
        "商品展示", script_text="打开盒子。拿出商品。",
        creative_mode_id="product_demo", llm_fn=respond,
    )
    assert creative_modes.get_mode("product_demo").direction in prompts[0]


def test_generate_plan_rejects_garbage_and_returns_none():
    assert director.generate_director_plan("x", llm_fn=lambda p: "Error: no key") is None
    assert director.generate_director_plan("x", llm_fn=lambda p: '{"sentences": []}') is None


def test_plan_clamps_unknown_values_to_engine_menu():
    """LLM 发明菜要被拒：坏词表值回落默认，不进引擎。"""
    payload = _plan_payload()
    payload["sentences"][0]["role"] = "cinematic_magic"
    payload["visuals"][0]["camera"] = "dolly_zoom_9000"
    payload["visuals"][0]["source"] = "hologram"
    plan = director.DirectorPlan.from_dict(payload)
    assert plan.sentences[0].role == "point"
    assert plan.visuals[0].camera == "static"
    assert plan.visuals[0].source == "stock"


def test_plan_to_script_keeps_pause_markers():
    plan = director.DirectorPlan.from_dict(_plan_payload())
    script = director.plan_to_script(plan)
    assert script.startswith("三千多公里")
    assert "[pause: 0.5s]" in script
    assert "[pause: 0.4s]" in script  # 第二句默认停顿


def test_sync_plan_sentences_same_count_keeps_guides():
    plan = director.DirectorPlan.from_dict(_plan_payload())
    director.sync_plan_sentences(plan, "第一句改了。第二句也改了。")
    assert [s.text for s in plan.sentences] == ["第一句改了", "第二句也改了"]
    assert plan.visuals[0].sentence_id == "s1"  # 逐句指导保留
    assert plan.sentences[0].emphasis == []  # 改过的句子不再背旧强调词


def test_sync_plan_sentences_rebuilds_on_count_change():
    plan = director.DirectorPlan.from_dict(_plan_payload())
    director.sync_plan_sentences(plan, "只留一句。")
    assert len(plan.sentences) == 1
    assert plan.visuals[0].sentence_id == "s1"


def test_plan_search_terms_prefer_english_and_fall_back():
    payload = _plan_payload()
    payload["visuals"][0]["hint_en"] = "car carrier highway"
    payload["visuals"].append(
        {"sentence_id": "s2", "source": "stock", "hint": "省钱画面", "camera": "static"}
    )
    plan = director.DirectorPlan.from_dict(payload)
    terms = director.plan_to_search_terms(plan)
    assert terms == ["car carrier highway", "省钱画面"]  # 英文优先，中文兜底


def test_plan_visual_guides_align_by_sentence():
    payload = _plan_payload()
    payload["visuals"] = [
        {"sentence_id": "s2", "source": "ai", "hint": "数钱画面", "camera": "pan"}
    ]
    plan = director.DirectorPlan.from_dict(payload)
    guides = director.plan_visual_guides(plan)
    assert guides == [None, ("数钱画面", "pan")]  # s1 没指导走轮换，s2 对位


def test_plan_sentence_hints_align_to_sentences():
    payload = _plan_payload()
    payload["visuals"] = [{"sentence_id": "s2", "hint": "数钱画面"}]
    plan = director.DirectorPlan.from_dict(payload)
    assert director.plan_sentence_hints(plan) == ["", "数钱画面"]


def test_order_local_materials_matches_hints_to_names():
    """本地素材内容对位：句意 ↔ 文件名业务词；没信号按原顺序兜底。"""
    from types import SimpleNamespace

    payload = _plan_payload()
    payload["visuals"] = [
        {"sentence_id": "s1", "hint": "运车板车高速行驶"},
        {"sentence_id": "s2", "hint": ""},
    ]
    plan = director.DirectorPlan.from_dict(payload)
    mats = [
        SimpleNamespace(url="x/水电改造.mp4"),
        SimpleNamespace(url="x/运车板车高速实拍.mp4"),
    ]
    ordered = director.order_local_materials(mats, plan)
    assert ordered[0] is mats[1]  # 句1 hint 命中"运车板车高速实拍"
    assert ordered[1] is mats[0]  # 句2 无信号按原顺序兜底


def test_order_local_materials_no_signal_keeps_order():
    from types import SimpleNamespace

    plan = director.DirectorPlan.from_dict(_plan_payload())
    mats = [
        SimpleNamespace(url="x/material-a4601ce1db6345a0981418405cfe2fda.mov"),
        SimpleNamespace(url="x/IMG_6948.MOV"),
    ]
    # 存储名无业务信号、IMG 名与句意零重合：原样返回（用户手排零破坏）
    assert director.order_local_materials(mats, plan) == mats
    assert director.order_local_materials(mats, None) == mats
