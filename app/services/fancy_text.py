"""花字字幕渲染（高级模板 P1）。

把一行字幕渲染成带关键词强调的位图，替代纯 TextClip 的"整句白字"效果：

- ``block``  爆款种草：关键词压色块花字（红底白字、放大），抓眼球；
- ``marker`` 知识干货：荧光笔划重点（黄底标记 + 关键词变色）；
- ``color``  轻强调：只给关键词换色。

关键词按规则自动识别（价格/数字/折扣单位、促销情绪词、素材检索词），
不依赖大模型，离线可用；AI 剪辑导演（PRD 4.4.2）后续可直接覆盖识别结果。
纯 PIL 实现，不依赖 MoviePy，便于单元测试与视觉回归。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont

# 促销/转化情绪词：出现即强调（与价格数字同级优先）。
_BOOST_WORDS = (
    "什么价",
    "多少钱",
    "报价",
    "底价",
    "到手价",
    "价格",
    "买一送一",
    "免费",
    "免单",
    "仅限",
    "一口价",
    "全包",
    "立省",
    "限时",
    "爆款",
    "必看",
    "最后",
    "只要",
    "抢",
    "送",
)

# 数字 + 常见计价/数量单位，例如“199一平”“9.5折”“30天”。
_NUMBER_PATTERN = re.compile(
    r"[￥¥]?\d[\d,]*(?:\.\d+)?\s*"
    r"(?:%|％|折|元|万|亿|天|年|月|周|小时|分钟|秒|一平|一平米|平|平米|平方米|㎡|人|单|件|起|位)?"
)

_BOOST_PATTERN = re.compile("|".join(map(re.escape, _BOOST_WORDS)))


@dataclass(frozen=True)
class Span:
    """文本中的一段关键词强调区间，[start, end) 为字符下标。"""

    start: int
    end: int
    kind: str  # number / boost / term

    @property
    def length(self) -> int:
        return self.end - self.start


@dataclass(frozen=True)
class FancyTextStyle:
    """花字渲染样式。颜色使用 ``#RRGGBB``；None 取该风格默认值。"""

    highlight_style: str  # block / marker / color
    base_color: str = "#FFFFFF"
    keyword_color: str | None = None
    highlight_color: str | None = None
    stroke_color: str = "#000000"
    stroke_width: float = 0.0
    keyword_scale: float = 1.15

    def resolved_keyword_color(self) -> str:
        if self.keyword_color:
            return self.keyword_color
        return {
            "block": "#FFFFFF",
            "marker": "#2563EB",
            "color": "#FFD400",
        }.get(self.highlight_style, self.base_color)

    def resolved_highlight_color(self) -> str:
        if self.highlight_color:
            return self.highlight_color
        return {
            "block": "#FF3B30",
            "marker": "#FFE066",
        }.get(self.highlight_style, "#FFE066")


@dataclass(frozen=True)
class _Token:
    """渲染单元：一段普通文本或一个完整关键词 span（不跨行拆分）。"""

    text: str
    is_keyword: bool


def _merge_spans(spans: Iterable[Span]) -> list[Span]:
    """按起点排序并合并重叠区间（数字与情绪词可能命中同一段）。"""
    ordered = sorted(spans, key=lambda s: (s.start, s.end))
    merged: list[Span] = []
    for span in ordered:
        if span.start >= span.end:
            continue
        if merged and span.start < merged[-1].end:
            previous = merged[-1]
            merged[-1] = Span(
                start=previous.start,
                end=max(previous.end, span.end),
                kind=previous.kind,
            )
        else:
            merged.append(span)
    return merged


def detect_keyword_spans(
    text: str,
    extra_terms: Sequence[str] | None = None,
    max_spans: int = 3,
) -> list[Span]:
    """规则识别一行文本里的关键词区间。

    优先级：数字/价格 > 促销情绪词 > 检索词；同一句里出现数字时抑制情绪词
    （“只要199”强调“199”比两个都强调更有力）；单行最多返回 ``max_spans``
    段，避免满屏花字失去重点。返回的区间已按位置排序且互不重叠。
    """
    if not text:
        return []

    number_spans = [
        Span(match.start(), match.end(), "number")
        for match in _NUMBER_PATTERN.finditer(text)
    ]
    boost_spans = [] if number_spans else [
        Span(match.start(), match.end(), "boost")
        for match in _BOOST_PATTERN.finditer(text)
    ]
    term_spans: list[Span] = []
    for term in normalize_terms(extra_terms):
        start = 0
        while True:
            index = text.find(term, start)
            if index < 0:
                break
            term_spans.append(Span(index, index + len(term), "term"))
            start = index + len(term)

    selected: list[Span] = []
    for group in (number_spans, boost_spans, term_spans):
        for span in _merge_spans(group):
            if len(selected) >= max_spans:
                break
            if any(span.start < s.end and s.start < span.end for s in selected):
                continue
            selected.append(span)
    return sorted(selected, key=lambda s: s.start)


def normalize_terms(extra_terms: Sequence[str] | None) -> list[str]:
    """归一化检索词：去空白、去单字噪声、按长度降序（长词优先命中）。"""
    if not extra_terms:
        return []
    cleaned = {str(term).strip() for term in extra_terms}
    return sorted(
        (term for term in cleaned if len(term) >= 2),
        key=lambda term: (-len(term), term),
    )


def _parse_color(color: str) -> tuple[int, int, int]:
    value = str(color or "").strip().lstrip("#")
    if len(value) != 6:
        raise ValueError(f"unsupported color: {color!r}")
    try:
        return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError as exc:
        raise ValueError(f"unsupported color: {color!r}") from exc


def _tokenize(text: str, spans: Sequence[Span]) -> list[_Token]:
    tokens: list[_Token] = []
    cursor = 0
    for span in spans:
        if span.start > cursor:
            tokens.append(_Token(text[cursor : span.start], False))
        tokens.append(_Token(text[span.start : span.end], True))
        cursor = span.end
    if cursor < len(text):
        tokens.append(_Token(text[cursor:], False))
    return [token for token in tokens if token.text]


def _measure(token: _Token, fonts: dict[bool, ImageFont.FreeTypeFont]) -> int:
    font = fonts[token.is_keyword]
    return int(font.getlength(token.text)) + (
        2 if token.is_keyword else 0
    )  # 关键词留 2px 呼吸位，色块不贴字


def _wrap_tokens(
    tokens: Sequence[_Token],
    fonts: dict[bool, ImageFont.FreeTypeFont],
    max_width: int,
) -> list[list[_Token]]:
    """贪心换行；关键词 span 作为整体不跨行，超长文本按字符硬切。"""
    lines: list[list[_Token]] = []
    current: list[_Token] = []
    current_width = 0
    for token in tokens:
        width = _measure(token, fonts)
        pieces = [token]
        if width > max_width:
            # 单个 token 就超宽（长英文/长句）：按字符硬切，保证不溢出画布。
            piece_len = max(1, int(len(token.text) * max_width / max(width, 1)))
            pieces = [
                _Token(token.text[i : i + piece_len], token.is_keyword)
                for i in range(0, len(token.text), piece_len)
            ]
        for piece in pieces:
            piece_width = _measure(piece, fonts)
            if current and current_width + piece_width > max_width:
                lines.append(current)
                current = []
                current_width = 0
            current.append(piece)
            current_width += piece_width
    if current:
        lines.append(current)
    return lines or [[]]


def render_fancy_line(
    text: str,
    font_path: str,
    font_size: int,
    style: FancyTextStyle,
    max_width: int,
    extra_terms: Sequence[str] | None = None,
    interline_ratio: float = 0.25,
) -> Image.Image:
    """把一行字幕渲染为带关键词强调的 RGBA 位图。

    返回的图像宽度不超过 ``max_width + 安全边距``；关键词样式由
    ``style.highlight_style`` 决定（block 色块 / marker 荧光笔 / color 换色）。
    """
    phrase = str(text or "").strip()
    if not phrase:
        raise ValueError("empty subtitle text")
    if max_width <= 0:
        raise ValueError("max_width must be positive")
    if font_size <= 0:
        raise ValueError("font_size must be positive")

    spans = detect_keyword_spans(phrase, extra_terms=extra_terms)
    tokens = _tokenize(phrase, spans)
    fonts = {
        False: ImageFont.truetype(font_path, int(font_size)),
        True: ImageFont.truetype(
            font_path, max(1, int(font_size * style.keyword_scale))
        ),
    }
    lines = _wrap_tokens(tokens, fonts, max_width)

    stroke = max(0, int(round(style.stroke_width)))
    pad = stroke * 2 + max(2, int(font_size * 0.12))
    interline = int(font_size * interline_ratio)

    # 基线统一：关键词放大后仍与普通字对齐同一条基线，视觉更稳。
    def font_metrics(font: ImageFont.FreeTypeFont) -> tuple[int, int]:
        ascent, descent = font.getmetrics()
        return ascent, descent

    ascent, descent = font_metrics(fonts[False])
    kw_ascent, kw_descent = font_metrics(fonts[True])
    line_ascent = max(ascent, kw_ascent)
    line_descent = max(descent, kw_descent)
    line_height = line_ascent + line_descent + interline

    line_widths = [
        sum(_measure(token, fonts) for token in line) for line in lines
    ]
    content_width = max(line_widths, default=1)
    image_width = min(max_width, content_width) + 2 * pad
    image_height = line_height * max(1, len(lines)) + 2 * pad

    image = Image.new("RGBA", (image_width, image_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    base_rgb = _parse_color(style.base_color)
    keyword_rgb = _parse_color(style.resolved_keyword_color())
    highlight_rgb = _parse_color(style.resolved_highlight_color())
    stroke_rgb = _parse_color(style.stroke_color)

    y = pad
    for line, line_width in zip(lines, line_widths):
        x = pad + max(0, (image_width - 2 * pad - line_width) // 2)
        baseline = y + line_ascent
        for token in line:
            font = fonts[token.is_keyword]
            width = _measure(token, fonts)
            if token.is_keyword and style.highlight_style == "block":
                block_pad = max(2, int(font_size * 0.14))
                draw.rounded_rectangle(
                    [
                        x - block_pad,
                        baseline - kw_ascent - block_pad // 2,
                        x + width + block_pad,
                        baseline + kw_descent + block_pad // 2,
                    ],
                    radius=max(4, int(font_size * 0.18)),
                    fill=(*highlight_rgb, 255),
                )
            elif token.is_keyword and style.highlight_style == "marker":
                marker_top = baseline - int(kw_ascent * 0.55)
                marker_bottom = baseline + max(2, int(kw_descent * 0.5))
                draw.rectangle(
                    [x - 1, marker_top, x + width + 1, marker_bottom],
                    fill=(*highlight_rgb, 170),
                )
            draw.text(
                (x, baseline),
                token.text,
                font=font,
                fill=(*(keyword_rgb if token.is_keyword else base_rgb), 255),
                anchor="ls",
                stroke_width=stroke,
                stroke_fill=(*stroke_rgb, 255) if stroke else None,
            )
            x += width
        y += line_height

    return image
