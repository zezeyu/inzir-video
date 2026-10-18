"""导演节奏与实拍运镜的回归守护。"""

from pathlib import Path

import numpy as np
from moviepy import ImageClip

from app.services import video


def test_srt_cuts_include_pauses_and_keep_short_tail(tmp_path: Path):
    srt = tmp_path / "subtitle.srt"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:01,500\n第一句\n\n"
        "2\n00:00:01,800 --> 00:00:03,700\n第二句\n\n"
        "3\n00:00:04,100 --> 00:00:05,600\n第三句\n\n"
        "4\n00:00:05,900 --> 00:00:07,100\n第四句\n",
        encoding="utf-8",
    )
    durations = video.phrase_durations_from_srt(str(srt))
    assert durations == [3.7, 3.4]
    assert sum(durations) == 7.1


def test_long_caption_is_split_without_losing_audio_tail(tmp_path: Path):
    srt = tmp_path / "long.srt"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:13,000\n一个很长的完整句子\n",
        encoding="utf-8",
    )
    assert video.phrase_durations_from_srt(str(srt)) == [6.5, 6.5]


def test_static_camera_intent_does_not_add_motion():
    frame = np.full((64, 64, 3), 120, dtype=np.uint8)
    clip = ImageClip(frame).with_duration(3)
    assert video._footage_is_static(clip)
    assert video._apply_ken_burns(clip, camera="static") is clip
    moved = video._apply_ken_burns(clip, camera="push_in")
    assert moved is not clip
    assert moved.duration == clip.duration
    for at in (0, 1.5, 2.9):
        frame = moved.get_frame(at)
        assert frame.shape[:2] == (64, 64)
        assert frame.min() > 0  # 画面四周不露黑边
    moved.close()
    clip.close()


def test_moving_footage_keeps_its_original_camera_motion():
    class MovingClip:
        duration = 3

        def get_frame(self, t):
            return np.full((64, 64, 3), 30 if t == 0 else 180, dtype=np.uint8)

    clip = MovingClip()
    assert not video._footage_is_static(clip)
    assert video._apply_ken_burns(clip, camera="push_in") is clip
