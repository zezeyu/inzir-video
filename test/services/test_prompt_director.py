"""提示词导演与风格包守护测试（PRD 4.2.2 全 AI 广告）。

核心不变量：① 风格锚点必须进每一个镜头提示词（画面风格从模板转移到提示词）；
② 句长由配音结果优先（配音先行定句长）；③ 风格包只改写文生视频源的提示词，
库存源与缺省参数走旧路径（历史任务与 API 零破坏）。
"""

from app.models.schema import VideoParams
from app.services import creative_modes, prompt_director, style_packs, task


def test_style_packs_have_anchors_and_safe_fallback():
    assert set(style_packs.style_pack_option_ids()) == {
        "cinematic",
        "docu",
        "bright",
        "clean",
    }
    for pack_id in style_packs.style_pack_option_ids():
        pack = style_packs.get_style_pack(pack_id)
        assert pack.anchor.strip()
        assert pack.name_key and pack.desc_key
    # 未知 / 空值回落默认，不抛错（历史任务安全）
    assert style_packs.get_style_pack("bogus").id == style_packs.DEFAULT_STYLE_PACK_ID
    assert style_packs.get_style_pack(None).id == style_packs.DEFAULT_STYLE_PACK_ID


def test_split_sentences_handles_chinese_and_english_punctuation():
    assert prompt_director.split_sentences("你好。今天做活动！真的吗？Yes.\n好") == [
        "你好",
        "今天做活动",
        "真的吗",
        "Yes",
        "好",
    ]
    assert prompt_director.split_sentences("") == []


def test_build_scene_shots_prompts_carry_anchor_and_bounds():
    shots = prompt_director.build_scene_shots(
        "工地巡检很严格。安全第一。欢迎来参观。",
        subject="向远物流",
        style_pack_id="docu",
    )
    assert [shot.index for shot in shots] == [1, 2, 3]
    anchor = style_packs.anchor_for("docu")
    for shot in shots:
        assert anchor in shot.prompt
        assert shot.sentence in shot.prompt
        assert 3 <= shot.seconds <= 15


def test_creative_modes_change_shot_prompt_without_changing_shot_count():
    script = "打开盒子。拿出商品。"
    prompts = {}
    for mode in creative_modes.MODES.values():
        shots = prompt_director.build_scene_shots(
            script, style_pack_id=mode.style_pack_id, creative_mode_id=mode.id,
        )
        assert len(shots) == 2
        assert all(mode.shot_prompt in shot.prompt for shot in shots)
        prompts[mode.id] = shots[0].prompt
    assert len(set(prompts.values())) == len(creative_modes.MODES)


def test_sentence_seconds_from_voiceover_win_over_estimates():
    shots = prompt_director.build_scene_shots(
        "短。这是一句比较长的台词，需要更久的画面。",
        style_pack_id="cinematic",
        sentence_seconds=[2, 9],
        clip_bounds=(1, 15),
    )
    assert shots[0].seconds == 2
    assert shots[1].seconds == 9


def test_clip_bounds_clamp_and_llm_director_wins():
    shots = prompt_director.build_scene_shots(
        "短句。",
        style_pack_id="cinematic",
        sentence_seconds=[99],
        clip_bounds=(3, 6),
    )
    assert shots[0].seconds == 6

    shots = prompt_director.build_scene_shots(
        "一句话。",
        subject="店",
        style_pack_id="clean",
        llm_fn=lambda subject, sentence, anchor: f"导演写的镜头，{anchor}",
    )
    assert shots[0].prompt.startswith("导演写的镜头")
    assert style_packs.anchor_for("clean") in shots[0].prompt


def test_task_generate_terms_applies_director_only_for_generative_sources():
    """风格包只改写文生视频源的提示词；库存源与缺省参数走旧路径。"""
    params = VideoParams(
        video_subject="工地巡检",
        video_terms=["clip a", "clip b"],
        video_source="volcengine_seedance",
        style_pack_id="bright",
    )
    terms = task.generate_terms("t1", params, "安全第一。规范施工。")
    assert terms is not None
    anchor = style_packs.anchor_for("bright")
    assert len(terms) == 2
    assert all(anchor in term for term in terms)
    assert all("工地巡检" in term for term in terms)

    # 库存源：搜索词原样（塞风格词反而搜不准）
    params.video_source = "pexels"
    assert task.generate_terms("t1", params, "安全第一。规范施工。") == [
        "clip a",
        "clip b",
    ]

    # 缺省 style_pack_id：旧路径
    params.video_source = "volcengine_seedance"
    params.style_pack_id = None
    assert task.generate_terms("t1", params, "安全第一。规范施工。") == [
        "clip a",
        "clip b",
    ]


def test_scene_shots_fuse_visual_guides():
    """方案逐句指导：hint 进画面描述、camera 替换运镜轮换；None 走原轮换。"""
    from app.services import prompt_director as pd

    shots = pd.build_scene_shots(
        "第一句台词。第二句台词。",
        subject="汽车托运",
        visual_guides=[("运车板车高速行驶", "push_in"), None],
    )
    assert "运车板车高速行驶" in shots[0].prompt
    assert "slow push-in" in shots[0].prompt
    # 第二句没指导：hint 不掺、运镜走轮换第一位之后（index 1）
    assert "运车板车高速行驶" not in shots[1].prompt
    assert "static wide establishing shot" in shots[1].prompt
