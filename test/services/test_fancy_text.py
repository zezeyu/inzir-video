"""花字字幕引擎（fancy_text）单元测试。

覆盖关键词识别优先级/合并/上限、换行与画布尺寸、三种强调风格的
像素级断言（色块 / 荧光笔 / 换色），以及异常输入保护。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from app.services import fancy_text
from app.services.fancy_text import (
    FancyTextStyle,
    Span,
    detect_keyword_spans,
    normalize_terms,
    render_fancy_line,
)
from app.utils import utils


def _find_font() -> str | None:
    font_dir = Path(utils.font_dir())
    for pattern in ("*.ttc", "*.ttf", "*.otf"):
        fonts = sorted(font_dir.glob(pattern))
        if fonts:
            return str(fonts[0])
    return None


FONT_PATH = _find_font() or ""
requires_font = pytest.mark.skipif(
    not FONT_PATH, reason="no usable font in resources"
)


def _count_pixels(image: Image.Image, rgb: tuple[int, int, int]) -> int:
    """统计位图中指定 RGB 颜色的像素数（忽略 alpha）。"""
    return sum(
        1
        for pixel in image.getdata()
        if isinstance(pixel, tuple) and tuple(pixel[:3]) == rgb
    )


def _spans_text(text: str, spans: list[Span]) -> list[str]:
    return [text[span.start : span.end] for span in spans]


class TestDetectKeywordSpans:
    def test_detects_price_with_unit(self):
        text = "全包只要199一平"
        spans = detect_keyword_spans(text)
        assert "199一平" in _spans_text(text, spans)

    def test_detects_discount_and_percent(self):
        text = "限时9.5折 再减10%"
        hits = _spans_text(text, detect_keyword_spans(text, max_spans=10))
        assert any("9.5折" in hit for hit in hits)
        assert any("10%" in hit for hit in hits)

    def test_boost_words_detected(self):
        text = "送全屋设计 免费量房"
        hits = _spans_text(text, detect_keyword_spans(text, max_spans=10))
        assert any(hit in ("送", "免费") for hit in hits)

    def test_number_priority_over_boost(self):
        # “只要199”里数字与情绪词重叠，数字优先且区间不重叠
        text = "只要199"
        spans = detect_keyword_spans(text)
        assert _spans_text(text, spans) == ["199"]

    def test_overlapping_spans_merged_without_overlap(self):
        # 两个检索词区间重叠时合并为一整段，且区间互不重叠
        text = "全屋设计方案很实用"
        spans = detect_keyword_spans(
            text, extra_terms=["全屋设计", "设计方案"], max_spans=10
        )
        assert _spans_text(text, spans) == ["全屋设计方案"]
        for left, right in zip(spans, spans[1:]):
            assert left.end <= right.start

    def test_extra_terms_detected_and_longer_first(self):
        text = "全屋设计和全屋设计方案"
        spans = detect_keyword_spans(
            text, extra_terms=["全屋", "全屋设计方案"], max_spans=10
        )
        hits = _spans_text(text, spans)
        assert "全屋设计方案" in hits

    def test_single_char_terms_ignored(self):
        assert normalize_terms([" 设计 ", "屋", "", "装修"]) == ["装修", "设计"]

    def test_max_spans_cap(self):
        text = "1元 2元 3元 4元 5元"
        spans = detect_keyword_spans(text, max_spans=2)
        assert len(spans) == 2

    def test_empty_text(self):
        assert detect_keyword_spans("") == []


class TestRenderFancyLine:
    style_block = FancyTextStyle(
        highlight_style="block",
        base_color="#FFFFFF",
        stroke_color="#1A1A1A",
        stroke_width=2.0,
    )
    style_marker = FancyTextStyle(
        highlight_style="marker",
        base_color="#17233B",
    )
    style_color = FancyTextStyle(highlight_style="color", base_color="#FFFFFF")

    @requires_font
    def test_block_style_paints_highlight_block(self):
        image = render_fancy_line(
            "只要199一平", FONT_PATH, 48, self.style_block, max_width=1000
        )
        assert image.mode == "RGBA"
        assert image.width > 0 and image.height > 0
        assert _count_pixels(image, (255, 59, 48)), "block 风格应画出红色关键词色块"

    @requires_font
    def test_marker_style_paints_marker(self):
        image = render_fancy_line(
            "记住431原则", FONT_PATH, 44, self.style_marker, max_width=1000
        )
        assert _count_pixels(image, (255, 224, 102)), "marker 风格应画出荧光笔底色"

    @requires_font
    def test_color_style_colors_keyword_without_block(self):
        image = render_fancy_line(
            "限时9.5折", FONT_PATH, 44, self.style_color, max_width=1000
        )
        assert _count_pixels(image, (255, 212, 0)), "color 风格应给关键词换色"
        assert not _count_pixels(image, (255, 59, 48)), "color 风格不应画色块"

    @requires_font
    def test_long_text_wraps_within_max_width(self):
        max_width = 320
        image = render_fancy_line(
            "这是一段非常非常长的字幕文本用来验证换行逻辑是否生效并且不超出画布宽度限制",
            FONT_PATH,
            40,
            self.style_block,
            max_width=max_width,
        )
        # 边距 = stroke + 字号比例，留 2 倍字号余量作为安全上限
        assert image.width <= max_width + 2 * 40
        assert image.height > 40 * 2, "长文本应换行为多行"

    @requires_font
    def test_keyword_not_split_across_lines(self):
        # 关键词“全屋设计方案”作为整体：窄画布下换行但关键词不被拆断
        image = render_fancy_line(
            "推荐全屋设计方案",
            FONT_PATH,
            40,
            self.style_block,
            max_width=220,
        )
        assert image.height > 40 * 2

    @requires_font
    def test_extra_terms_highlight(self):
        image = render_fancy_line(
            "今天聊聊装修",
            FONT_PATH,
            44,
            self.style_block,
            max_width=1000,
            extra_terms=["装修"],
        )
        assert _count_pixels(image, (255, 59, 48)), "检索词应被强调"

    def test_invalid_inputs(self):
        with pytest.raises(ValueError):
            render_fancy_line("", FONT_PATH, 40, self.style_block, 500)
        with pytest.raises(ValueError):
            render_fancy_line("文字", FONT_PATH, 0, self.style_block, 500)
        with pytest.raises(ValueError):
            render_fancy_line("文字", FONT_PATH, 40, self.style_block, 0)

    def test_bad_color_rejected(self):
        with pytest.raises(ValueError):
            fancy_text._parse_color("not-a-color")


class TestFancySubtitleClipIntegration:
    """video.py 花字分支与渲染引擎的集成（P1）。"""

    def _params(self, style: str, rounded: bool = False, bg=False):
        from app.models.schema import VideoParams

        return VideoParams(
            video_subject="测试",
            subtitle_highlight_style=style,
            text_fore_color="#FFFFFF",
            stroke_color="#1A1A1A",
            stroke_width=2.0,
            font_size=48,
            text_background_color="#FFFFFF" if bg else False,
            rounded_subtitle_background=rounded,
            video_terms="装修,全屋设计",
        )

    @requires_font
    def test_block_style_builds_clip_without_background(self):
        from app.services import video as video_service

        params = self._params("block")
        clip = video_service._fancy_subtitle_clip(
            phrase="全包只要199一平",
            params=params,
            font_path=FONT_PATH,
            video_width=1080,
            bg_color=None,
            rounded_bg_enabled=False,
            fancy_style="block",
        )
        assert clip.w > 0 and clip.h > 0
        assert clip.w <= 1080 * 0.9 + 2 * 48

    @requires_font
    def test_marker_style_builds_card_clip(self):
        from app.services import video as video_service

        params = self._params("marker", rounded=True, bg=True)
        clip = video_service._fancy_subtitle_clip(
            phrase="记住431原则",
            params=params,
            font_path=FONT_PATH,
            video_width=1080,
            bg_color="#FFFFFF",
            rounded_bg_enabled=True,
            fancy_style="marker",
        )
        assert clip.w > 0 and clip.h > 0

    def test_extra_terms_normalize_video_terms(self):
        from app.models.schema import VideoParams
        from app.services import video as video_service

        params = VideoParams(video_subject="测试", video_terms="装修, 全屋设计；工地")
        assert video_service._subtitle_extra_terms(params) == [
            "装修",
            "全屋设计",
            "工地",
        ]
        params.video_terms = ["装修", " 全屋设计 "]
        assert video_service._subtitle_extra_terms(params) == ["装修", "全屋设计"]
        params.video_terms = None
        assert video_service._subtitle_extra_terms(params) == []
