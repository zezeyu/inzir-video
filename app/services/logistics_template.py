"""物流长镜头模板的双层标题与画面标记。坐标来自物流行业设计图纸。"""

from __future__ import annotations

import math
import re
from PIL import Image, ImageDraw, ImageFont
import numpy as np
from moviepy import ImageClip

from app.utils import utils


def _font(size: int, filename: str = "SourceHanSansCN-Bold.otf") -> ImageFont.FreeTypeFont:
    from pathlib import Path

    path = Path(utils.font_dir()) / filename
    return ImageFont.truetype(str(path), size)


def _fit(draw: ImageDraw.ImageDraw, text: str, max_width: int, target: int,
         filename: str = "SourceHanSansCN-Bold.otf") -> ImageFont.FreeTypeFont:
    size = target
    while size > 8 and draw.textbbox((0, 0), text, font=_font(size, filename), stroke_width=0)[2] > max_width:
        size -= 2
    return _font(size, filename)


def _centered_text(draw: ImageDraw.ImageDraw, text: str, center_x: int, top: int,
                   font: ImageFont.FreeTypeFont, *, fill: str = "#FFFFFF",
                   stroke: str = "#000000", stroke_width: int = 0) -> None:
    bounds = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    x = center_x - (bounds[2] - bounds[0]) // 2 - bounds[0]
    y = top - bounds[1]
    draw.text((x, y), text, font=font, fill=fill,
              stroke_width=stroke_width, stroke_fill=stroke)


def title_image(lines: list[str], size: tuple[int, int]) -> Image.Image:
    """渲染参考片的红蓝斜切标题；只用调用方提供的两行文字。"""
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    first = (lines[0] if lines else "").strip()
    second = (lines[1] if len(lines) > 1 else "").strip()
    if not first and not second:
        return img

    x0, x1 = int(.11*w), int(.89*w)
    y0, y1 = int(.107*h), int(.187*h)
    slant = int(.04*w)
    offset = int(.012*w)
    draw.polygon([(x0+offset+slant,y0+offset), (x1+offset,y0+offset),
                  (x1-slant+offset,y1+offset), (x0+offset,y1+offset)], fill="#08A8E8")
    draw.polygon([(x0+slant,y0), (x1,y0), (x1-slant,y1), (x0,y1)], fill="#DE160C")
    tri_y = y0 + int(.002*h)
    for k in range(2):
        tx = x0 + k*int(.018*w)
        draw.polygon([(tx,tri_y), (tx,tri_y+int(.023*h)),
                      (tx+int(.02*w),tri_y+int(.0115*h))], fill="#08A8E8")
    font1 = _fit(draw, first, int(.69*w), int(.058*h))
    _centered_text(draw, first, w//2, int(.119*h), font1,
                   stroke="#8A0707", stroke_width=max(2,int(.002*w)))

    fy0, fy1 = int(.209*h), int(.284*h)
    draw.polygon([(int(.112*w),fy0), (int(.30*w),fy0),
                  (int(.29*w),fy1), (int(.14*w),int(.267*h))], fill="#BD0C18")
    draw.polygon([(int(.104*w),fy0-int(.005*h)), (int(.114*w),fy0+int(.024*h)),
                  (int(.114*w),fy1)], fill="#FFD000")
    font2 = _fit(draw, second, int(.73*w), int(.061*h))
    _centered_text(draw, second, w//2, int(.214*h), font2,
                   stroke="#C60000", stroke_width=max(3,int(.004*w)))
    star_x, star_y = int(.895*w), int(.263*h)
    draw.text((star_x,star_y), "★", font=_font(int(.021*h)), fill="#E52018")
    return img


def title_clip(lines: list[str], size: tuple[int, int], duration: float) -> ImageClip:
    return ImageClip(np.array(title_image(lines, size)), transparent=True).with_duration(duration)


def yellow_blue_title_image(lines: list[str], size: tuple[int, int]) -> Image.Image:
    """黄底蓝衬双行标题，文字完整保留并缩放进 8%-92% 横向安全区。"""
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    first = str(lines[0] if lines else "").strip()
    second = str(lines[1] if len(lines) > 1 else "").strip()
    if not first and not second:
        return img
    x0, x1 = int(.09 * w), int(.91 * w)
    y0, y1 = int(.135 * h), int(.235 * h)
    slant = int(.025 * w)
    draw.polygon(
        [(x0 + slant + int(.013*w), y0 + int(.007*h)),
         (x1 + int(.013*w), y0 + int(.007*h)),
         (x1 - slant + int(.013*w), y1 + int(.007*h)),
         (x0 + int(.013*w), y1 + int(.007*h))],
        fill="#168CFA",
    )
    draw.polygon(
        [(x0 + slant, y0), (x1, y0), (x1 - slant, y1), (x0, y1)],
        fill="#FFE000",
    )
    stroke_width = max(2, int(.006 * w))
    rows = []
    for line in (first, second):
        if line:
            font = _fit(draw, line, int(.76 * w) - 2 * stroke_width,
                        int(.04 * h), "DouyinSansBold.otf")
            bounds = draw.textbbox((0, 0), line, font=font, stroke_width=stroke_width)
            rows.append((line, font, bounds[3] - bounds[1]))
    gap = int(.006 * h) if len(rows) == 2 else 0
    total_height = sum(row[2] for row in rows) + gap
    top = (y0 + y1 - total_height) // 2
    for line, font, height in rows:
        _centered_text(draw, line, (x0 + x1) // 2, top, font,
                       stroke="#0874C8", stroke_width=stroke_width)
        top += height + gap
    return img


def yellow_blue_title_clip(lines: list[str], size: tuple[int, int], duration: float) -> ImageClip:
    return ImageClip(np.array(yellow_blue_title_image(lines, size)), transparent=True).with_duration(duration)


def split_caption_cues(cues: list[tuple[list[float], str]]) -> list[tuple[list[float], str]]:
    """把长口播字幕按短语顺序展示，保留原文和原始时间区间。"""
    result = []
    for timing, raw_text in cues:
        text = str(raw_text or "").replace("\r", "").replace("\n", " ")
        if not text.strip():
            continue
        phrases = []
        cursor = 0
        for match in re.finditer(r"[，。！？；、,.!?;]", text):
            phrases.append(text[cursor:match.end()])
            cursor = match.end()
        if cursor < len(text):
            phrases.append(text[cursor:])
        pieces = []
        for phrase in phrases:
            count = max(1, math.ceil(len(phrase) / 10))
            base, extra = divmod(len(phrase), count)
            offset = 0
            for index in range(count):
                length = base + (1 if index < extra else 0)
                pieces.append(phrase[offset:offset + length])
                offset += length
        if not pieces:
            continue
        start, end = float(timing[0]), float(timing[1])
        span = max(0.0, end - start)
        total = sum(len(piece) for piece in pieces)
        elapsed = 0
        for index, piece in enumerate(pieces):
            cue_start = start + span * elapsed / total
            elapsed += len(piece)
            cue_end = end if index == len(pieces) - 1 else start + span * elapsed / total
            result.append(([cue_start, cue_end], piece))
    return result


def unverified_business_claims(script: str, profile_id: str | None) -> list[str]:
    """拦截物流模板文案中档案未逐字收录的报价和电话号码。"""
    from app.services.local_library import LocalLibrary

    profile = None
    if profile_id:
        try:
            profile = LocalLibrary().get_merchant_profile(profile_id)
        except Exception:
            profile = None
    facts = "\n".join(
        str(value or "") for value in (
            getattr(profile, "name", ""), getattr(profile, "industry", ""),
            getattr(profile, "city", ""), getattr(profile, "main_business", ""),
            *(getattr(profile, "selling_points", []) or []),
            getattr(profile, "target_customer", ""),
            getattr(profile, "brand_tone", ""),
            getattr(profile, "default_cta", ""),
            getattr(profile, "contact", ""),
        )
    )
    price = r"(?:[¥￥]\s*\d+(?:\.\d+)?|[\d一二三四五六七八九十百千万两]+(?:\.\d+)?\s*(?:元|块钱|万元|折))"
    phone = r"(?<!\d)1[3-9]\d{9}(?!\d)"
    claims = re.findall(f"{price}|{phone}", script or "")
    return [claim for claim in claims if claim not in facts]


def should_reject_unverified_claims(
    script: str, profile_id: str | None, *, user_authored: bool
) -> bool:
    """数据纪律分流：AI 生成的文案必须档案可查才放行；用户手填=数据主人。

    2026-10-14 产品负责人拍板：商家自己写的文案/价格不再被"逐字入档"硬闸
    拦截（那条纪律管的是 AI 不许编数据，不是用户不许写自己的价）。
    """
    if user_authored:
        return False
    return bool(unverified_business_claims(script, profile_id))


def uses_ai_footage(params) -> bool:
    source = str(getattr(params, "video_source", "") or "").strip().lower()
    generated_sources = {
        "wavespeed", "loomloom", "volcengine_seedance", "ofox",
        "metaso_minimax", "muapi", "openai_image",
    }
    materials = getattr(params, "video_materials", None) or []
    material_is_ai = any(
        str(getattr(item, "provider", "") or "").strip().lower()
        in generated_sources | {"ai_generated"}
        for item in materials
    )
    return (bool(getattr(params, "ai_fill_missing", False))
            or source in generated_sources or material_is_ai)


def ai_badge_clip(size: tuple[int, int], duration: float) -> ImageClip:
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    x0, y0 = int(.76*w), int(.91*h)
    x1, y1 = int(.98*w), int(.965*h)
    draw.rounded_rectangle((x0,y0,x1,y1), radius=int(.015*w), fill=(0,0,0,210))
    _centered_text(draw, "AI 生成", (x0+x1)//2, y0+int(.009*h),
                   _fit(draw,"AI 生成",x1-x0-int(.02*w),int(.031*h)))
    return ImageClip(np.array(img),transparent=True).with_duration(duration)
