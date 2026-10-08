"""逐词目标时长（C 切片）守护：配音真句长 → 生成/筛选逐词时长。

产品语义（配音先行定句长）：生成类素材按真实句长出，不多生成一秒（按秒
计费）；库存类按句长筛选候选。对不齐就返回 None 走统一时长——不猜。
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services import material, task


def test_parse_srt_blocks_reads_standard_srt():
    srt = (
        "1\n00:00:00,500 --> 00:00:02,000\n三千多公里\n\n"
        "2\n00:00:02,000 --> 00:00:03,250\n你不会真的\n托运回去吧\n"
    )
    blocks = task._parse_srt_blocks(srt)
    assert blocks == [
        ("三千多公里", 0.5, 2.0),
        ("你不会真的 托运回去吧", 2.0, 3.25),
    ]


def test_sentence_durations_accumulate_blocks_per_sentence(tmp_path):
    plan = SimpleNamespace(
        sentences=[
            SimpleNamespace(text="三千多公里你不会真的托运回去吧？"),
            SimpleNamespace(text="每公里不到5毛钱"),
        ]
    )
    srt = (
        "1\n00:00:00,000 --> 00:00:01,000\n三千多公里\n\n"
        "2\n00:00:01,000 --> 00:00:02,500\n你不会真的托运回去吧\n\n"
        "3\n00:00:02,500 --> 00:00:03,700\n每公里不到5毛钱\n"
    )
    with patch.object(task.utils, "task_dir", return_value=str(tmp_path)):
        (tmp_path / "subtitle.srt").write_text(srt, encoding="utf-8")
        durations = task._sentence_durations_from_srt("task-1", plan)
    assert durations == [2.5, pytest.approx(1.2)]  # 前两块归句1，第三块归句2


def test_term_durations_only_when_plan_aligns():
    plan_data = {
        "sentences": [
            {"id": "s1", "text": "三千多公里"},
            {"id": "s2", "text": "每公里不到5毛钱"},
        ],
        "visuals": [
            {"sentence_id": "s2"},
            {"sentence_id": "s1"},
        ],
    }
    params = SimpleNamespace(director_plan=plan_data)
    with patch.object(task, "_sentence_durations_from_srt", return_value=[1.5, 2.5]):
        # 词序 = visual 顺序：s2 先、s1 后
        assert task._term_durations_for("t", params, ["a", "b"]) == [2.5, 1.5]
    # 词数对不齐：不猜
    with patch.object(task, "_sentence_durations_from_srt", return_value=[1.5, 2.5]):
        assert task._term_durations_for("t", params, ["a", "b", "c"]) is None
    # 无方案：不猜
    assert task._term_durations_for("t", SimpleNamespace(director_plan=None), ["a"]) is None


def test_term_duration_prefers_real_and_falls_back():
    assert material._term_duration([2.4, 0], 0, 5) == 2
    assert material._term_duration([2.4], 1, 5) == 5  # 越界回落
    assert material._term_duration(None, 0, 5) == 5
    assert material._term_duration([-1], 0, 5) == 5  # 非法回落
    assert material._term_duration([0.2], 0, 5) == 1  # 最短 1 秒


def test_script_order_search_uses_per_term_minimum(tmp_path):
    """脚本序匹配：每个词的候选下限 = 该句真句长（不再一律 5 秒）。"""
    seen = []

    def fake_search(search_term, minimum_duration, video_aspect):
        seen.append((search_term, minimum_duration))
        return []

    material._download_videos_by_script_order(
        task_id="t",
        search_terms=["s1", "s2"],
        search_videos=fake_search,
        video_aspect=MagicMock(),
        audio_duration=10.0,
        max_clip_duration=5,
        material_directory=str(tmp_path),
        term_durations=[2.0, 7.4],
    )
    assert seen == [("s1", 2), ("s2", 7)]
