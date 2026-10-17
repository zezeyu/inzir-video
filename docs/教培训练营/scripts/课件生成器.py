#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""训练营课件生成器 v3（标本级）：复刻 _style_reference/第一章PPT标本 视觉。
HTML(概念) -> PIL 直绘 PNG(1920x1080) -> pptx(16:9)。
核心：斜向渐变+光晕 blob、玻璃卡片、实心徽章、混合色标题、emoji 图标、标注高光。
"""
import sys, pathlib, html as htmllib
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1920, 1080
FB = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FR = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
EMOJI = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"

# 标本色板
DEEP = [(11, 16, 48), (22, 27, 77), (43, 26, 107)]      # 135deg 三段
LIGHT = [(238, 242, 255), (228, 234, 255), (246, 248, 255)]
ORANGE, ORANGE_LT = (255, 107, 53), (255, 176, 136)
BLUE = (79, 107, 255)
INK, INK_LT = (27, 33, 84), (255, 255, 255)
PAD_X = 96


def font(path, size):
    return ImageFont.truetype(path, size)


def diag_gradient(deep=True):
    """135deg 斜向三段渐变。"""
    stops = DEEP if deep else LIGHT
    S = 2400
    base = Image.new("RGB", (S, S))
    d = ImageDraw.Draw(base)
    for y in range(S):
        t = y / S
        if t < 0.5:
            k = t * 2
            c = tuple(int(stops[0][i] + (stops[1][i] - stops[0][i]) * k) for i in range(3))
        else:
            k = (t - 0.5) * 2
            c = tuple(int(stops[1][i] + (stops[2][i] - stops[1][i]) * k) for i in range(3))
        d.line([(0, y), (S, y)], fill=c)
    base = base.rotate(45, expand=False, resample=Image.BICUBIC)
    x = (S - W) // 2
    y = (S - H) // 2
    return base.crop((x, y, x + W, y + H)).convert("RGBA")


def add_blobs(img, deep=True):
    """光晕 blob：右上橙、左下蓝。"""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if deep:
        d.ellipse([W - 480, -380, W + 160, 260], fill=(255, 107, 53, 82))
        d.ellipse([-520, H - 420, 200, H + 300], fill=(79, 107, 255, 102))
    else:
        d.ellipse([W - 380, -400, W + 180, 160], fill=(255, 107, 53, 46))
        d.ellipse([-420, H - 360, 220, H + 280], fill=(37, 99, 235, 36))
    layer = layer.filter(ImageFilter.GaussianBlur(90))
    return Image.alpha_composite(img, layer)


def emoji_img(ch, size):
    """渲染单个 emoji，缩放到目标尺寸。"""
    f = font(EMOJI, 109)
    tmp = Image.new("RGBA", (140, 140), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    d.text((15, 10), ch, font=f, embedded_color=True)
    return tmp.resize((size, size), Image.LANCZOS)


def glass_card(d, box, deep=True):
    """玻璃卡片：半透明 + 细描边。"""
    x0, y0, x1, y1 = box
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    if deep:
        od.rounded_rectangle(box, 26, fill=(255, 255, 255, 18),
                             outline=(255, 255, 255, 41), width=2)
    else:
        od.rounded_rectangle(box, 26, fill=(255, 255, 255, 209),
                             outline=(37, 99, 235, 41), width=2)
    return overlay


def draw_badge(img, x, y, text, blue=False):
    d = ImageDraw.Draw(img, "RGBA")
    f = font(FB, 30)
    bb = d.textbbox((0, 0), text, font=f)
    tw = bb[2] - bb[0]
    bw, bh = tw + 60, 58
    # 光晕
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    col = (37, 99, 235) if blue else (255, 107, 53)
    gd.rounded_rectangle([x, y, x + bw, y + bh], 29, fill=col + (255,))
    glow = glow.filter(ImageFilter.GaussianBlur(24))
    img2 = Image.alpha_composite(img, glow)
    hl = Image.new("RGBA", img2.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    # 渐变 pill（用两段近似）
    hd.rounded_rectangle([x, y, x + bw, y + bh], 29, fill=col + (255,))
    hd.rounded_rectangle([x, y, x + bw, y + bh // 2 + 14], 29, fill=(255, 255, 255, 30))
    img2 = Image.alpha_composite(img2, hl)
    d = ImageDraw.Draw(img2, "RGBA")
    d.text((x + 30, y + 10), text, font=f, fill=(255, 255, 255, 255))
    return img2, bw


def draw_title_segs(img, x, y, segs, size, deep=True, max_w=None):
    """混合色标题：segs=[(text,color),...]，返回总宽。"""
    d = ImageDraw.Draw(img, "RGBA")
    f = font(FB, size)
    # 阴影层
    cx = x
    for text, color in segs:
        w = d.textbbox((0, 0), text, font=f)[2]
        d.text((cx + 3, y + 4), text, font=f, fill=(0, 0, 0, 90))
        cx += w
    # 主字
    cx = x
    for text, color in segs:
        w = d.textbbox((0, 0), text, font=f)[2]
        d.text((cx, y), text, font=f, fill=color + (255,))
        cx += w
    return cx - x


def draw_hl(img, x, y, w, h):
    """标注高光（marker）：橙色半透明。"""
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.rounded_rectangle([x, y + h * 0.58, x + w, y + h], 6,
                         fill=(255, 107, 53, 97))
    img2 = Image.alpha_composite(img, ov)
    img.paste(img2)


def draw_orbit(img, cx, cy):
    """封面轨道视觉：同心圆环 + 发光球体 + 卫星芯片。"""
    d = ImageDraw.Draw(img, "RGBA")
    # 光环
    for r, w, col in [(360, 2, (255, 255, 255, 26)),
                      (280, 2, (255, 255, 255, 41)),
                      (210, 3, (255, 140, 90, 89))]:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=w)
    # 发光球体（径向渐变近似：多层圆）
    for r, a in [(160, 30), (130, 60), (100, 110), (70, 180)]:
        d.ellipse([cx - r, cy - r, cx + r, cy + r],
                  fill=(255, 122, 69, a))
    d.ellipse([cx - 62, cy - 62, cx + 62, cy + 62], fill=(255, 140, 90, 255))
    # 脑 emoji
    em = emoji_img("🧠", 110)
    img.alpha_composite(em, (cx - 55, cy - 55))
    # 卫星光点
    for (sx, sy, col) in [(cx - 300, cy - 190, (255, 176, 136)),
                          (cx + 310, cy - 80, (126, 162, 255)),
                          (cx + 210, cy + 260, (255, 255, 255))]:
        glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse([sx - 13, sy - 13, sx + 13, sy + 13], fill=col + (255,))
        glow = glow.filter(ImageFilter.GaussianBlur(12))
        img.alpha_composite(glow)
        d = ImageDraw.Draw(img, "RGBA")
        d.ellipse([sx - 9, sy - 9, sx + 9, sy + 9], fill=col + (255,))
    return img


def draw_chip(img, x, y, text):
    d = ImageDraw.Draw(img, "RGBA")
    f = font(FB, 28)
    bb = d.textbbox((0, 0), text, font=f)
    bw = bb[2] - bb[0] + 48
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.rounded_rectangle([x, y, x + bw, y + 56], 28,
                         fill=(255, 255, 255, 31),
                         outline=(255, 255, 255, 56), width=2)
    img2 = Image.alpha_composite(img, ov)
    d = ImageDraw.Draw(img2, "RGBA")
    d.text((x + 24, y + 10), text, font=f, fill=(255, 255, 255, 255))
    # 原地写回
    img.paste(img2)
    return bw


def footer(img, left, right, deep=True):
    d = ImageDraw.Draw(img, "RGBA")
    f = font(FR, 26)
    col = (255, 255, 255, 174) if deep else (27, 33, 84, 174)
    d.text((PAD_X, H - 78), left, font=f, fill=col)
    bb = d.textbbox((0, 0), right, font=f)
    d.text((W - PAD_X - (bb[2] - bb[0]), H - 78), right, font=f, fill=col)


# ---------------- 页面渲染 ----------------

def render(deep, page, course_name):
    img = diag_gradient(deep)
    img = add_blobs(img, deep)
    d = ImageDraw.Draw(img, "RGBA")
    ink = (255, 255, 255) if deep else (27, 33, 84)
    t = page["type"]
    y0 = 72

    if t == "cover":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""))
        # 主标题（支持混合色）
        segs = page.get("segs") or [(page["title"], ink)]
        draw_title_segs(img, PAD_X, y0 + 90, segs, 118, deep)
        if page.get("sub"):
            d = ImageDraw.Draw(img, "RGBA")
            d.text((PAD_X, y0 + 250), page["sub"], font=font(FB, 60),
                   fill=(255, 255, 255, 235) if deep else (27, 33, 84, 235))
        # 描述
        if page.get("desc"):
            d.text((PAD_X, y0 + 360), page["desc"], font=font(FR, 36),
                   fill=(255, 255, 255, 200) if deep else (27, 33, 84, 200))
        # chips
        if page.get("chips"):
            cx = PAD_X
            cy = y0 + 480
            for ch in page["chips"]:
                w = draw_chip(img, cx, cy, ch)
                cx += w + 18
        # 轨道视觉
        if page.get("visual") == "orbit":
            img = draw_orbit(img, 1330, 540)
            # 卫星 chips
            d = ImageDraw.Draw(img, "RGBA")
            for (sx, sy, txt) in [(1010, 250, "手脚"), (1560, 330, "眼睛"),
                                  (1060, 760, "记忆"), (1540, 620, "大脑")]:
                draw_chip(img, sx, sy, txt)
        footer(img, page.get("foot_l", "AI 智能体实战训练营"),
               page.get("foot_r", course_name), deep)

    elif t == "hero":
        # 大标题页（金句/结论）
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""),
                            blue=not deep)
        segs = page.get("segs") or [(page["title"], ink)]
        # 居中
        f = font(FB, 96)
        total_w = sum(d.textbbox((0, 0), s[0], font=f)[2] for s in segs)
        draw_title_segs(img, (W - total_w) / 2, 330, segs, 96, deep)
        if page.get("sub"):
            d = ImageDraw.Draw(img, "RGBA")
            f2 = font(FR, 38)
            bb = d.textbbox((0, 0), page["sub"], font=f2)
            d.text(((W - (bb[2] - bb[0])) / 2, 560), page["sub"], font=f2,
                   fill=(255, 255, 255, 200) if deep else (27, 33, 84, 200))
        footer(img, "AI 智能体实战训练营", course_name, deep)

    elif t == "compare":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""),
                            blue=not deep)
        segs = page.get("segs") or [(page["title"], ink)]
        draw_title_segs(img, PAD_X, y0 + 90, segs, 78, deep)
        if page.get("sub"):
            d = ImageDraw.Draw(img, "RGBA")
            d.text((PAD_X, y0 + 210), page["sub"], font=font(FR, 36),
                   fill=(255, 255, 255, 200) if deep else (27, 33, 84, 200))
        # 双栏玻璃卡
        for i, side in enumerate(page["sides"]):
            x0 = PAD_X + i * 880
            box = (x0, 420, x0 + 832, 920)
            img.alpha_composite(glass_card(d, box, deep))
            d = ImageDraw.Draw(img, "RGBA")
            # 栏目标题
            tcol = ORANGE_LT if (deep and i == 1) else (ORANGE if i == 1 else ink)
            if not deep and i == 1:
                tcol = ORANGE
            d.text((x0 + 48, 470), side["title"], font=font(FB, 48),
                   fill=tcol + (255,))
            # 内容卡
            d.rounded_rectangle([x0 + 48, 560, x0 + 784, 780], 20,
                                fill=(255, 255, 255, 26) if deep
                                else (37, 99, 235, 18))
            y = 590
            for ln in side["lines"]:
                d.text((x0 + 76, y), ln, font=font(FR, 32),
                       fill=(255, 255, 255, 230) if deep else (27, 33, 84, 230))
                y += 58
            # 结论行（带高光）
            if side.get("conclusion"):
                f3 = font(FB, 34)
                cw = d.textbbox((0, 0), side["conclusion"], font=f3)[2]
                draw_hl(img, x0 + 48, 810, cw + 12, 44)
                d = ImageDraw.Draw(img, "RGBA")
                d.text((x0 + 54, 812), side["conclusion"], font=f3,
                       fill=(255, 255, 255, 255) if deep else (27, 33, 84, 255))
        footer(img, "AI 智能体实战训练营", course_name, deep)

    elif t == "cards":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""),
                            blue=not deep)
        segs = page.get("segs") or [(page["title"], ink)]
        draw_title_segs(img, PAD_X, y0 + 90, segs, 78, deep)
        if page.get("sub"):
            d = ImageDraw.Draw(img, "RGBA")
            d.text((PAD_X, y0 + 210), page["sub"], font=font(FR, 36),
                   fill=(255, 255, 255, 200) if deep else (27, 33, 84, 200))
        cards = page["cards"]
        n = len(cards)
        cw = (W - PAD_X * 2 - (n - 1) * 36) / n
        for i, c in enumerate(cards):
            x0 = PAD_X + i * (cw + 36)
            box = (x0, 400, x0 + cw, 920)
            img.alpha_composite(glass_card(d, box, deep))
            # 顶部色条
            d = ImageDraw.Draw(img, "RGBA")
            bar_col = (37, 99, 235) if (not deep and i % 2 == 0) else ORANGE
            if deep:
                bar_col = ORANGE if i % 2 == 0 else BLUE
            d.rounded_rectangle([x0, 400, x0 + cw, 412], 6, fill=bar_col + (255,))
            # emoji 图标
            if c.get("icon"):
                em = emoji_img(c["icon"], 72)
                img.alpha_composite(em, (int(x0 + 40), 440))
                ty = 540
            else:
                # 编号圆徽
                d.ellipse([x0 + 40, 440, x0 + 114, 514], fill=ORANGE + (255,))
                num = str(i + 1)
                f4 = font(FB, 36)
                bb = d.textbbox((0, 0), num, font=f4)
                d.text((x0 + 77 - (bb[2] - bb[0]) / 2, 448), num, font=f4,
                       fill=(255, 255, 255, 255))
                ty = 540
            d.text((x0 + 40, ty), c["title"], font=font(FB, 44),
                   fill=ink + (255,))
            y = ty + 80
            for ln in c["lines"]:
                d.text((x0 + 40, y), ln, font=font(FR, 32),
                       fill=(255, 255, 255, 210) if deep else (27, 33, 84, 210))
                y += 54
        footer(img, "AI 智能体实战训练营", course_name, deep)

    elif t == "bignum":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""),
                            blue=not deep)
        segs = page.get("segs") or [(page["title"], ink)]
        draw_title_segs(img, PAD_X, y0 + 90, segs, 78, deep)
        # 巨型数字（带光晕）
        num = page["num_text"]
        f5 = font(FB, 340)
        d = ImageDraw.Draw(img, "RGBA")
        bb = d.textbbox((0, 0), num, font=f5)
        nx = (W - (bb[2] - bb[0])) / 2
        # 光晕
        glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.text((nx, 330), num, font=f5, fill=ORANGE + (80,))
        glow = glow.filter(ImageFilter.GaussianBlur(40))
        img = Image.alpha_composite(img, glow)
        d = ImageDraw.Draw(img, "RGBA")
        d.text((nx + 4, 334), num, font=f5, fill=(0, 0, 0, 80))
        d.text((nx, 330), num, font=f5, fill=ORANGE + (255,))
        if page.get("sub"):
            f6 = font(FR, 40)
            bb2 = d.textbbox((0, 0), page["sub"], font=f6)
            d.text(((W - (bb2[2] - bb2[0])) / 2, 760), page["sub"], font=f6,
                   fill=(255, 255, 255, 210) if deep else (27, 33, 84, 210))
        footer(img, "AI 智能体实战训练营", course_name, deep)

    elif t == "timeline":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""),
                            blue=not deep)
        segs = page.get("segs") or [(page["title"], ink)]
        draw_title_segs(img, PAD_X, y0 + 90, segs, 78, deep)
        items = page["items"]
        n = len(items)
        y_line = 560
        d = ImageDraw.Draw(img, "RGBA")
        line_col = ORANGE if deep else BLUE
        d.line([(180, y_line), (W - 180, y_line)], fill=line_col + (255,), width=6)
        for i, (lab, sub) in enumerate(items):
            x = 180 + i * (W - 360) / max(n - 1, 1)
            # 节点（发光）
            glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gd.ellipse([x - 30, y_line - 30, x + 30, y_line + 30],
                       fill=line_col + (120,))
            glow = glow.filter(ImageFilter.GaussianBlur(16))
            img.alpha_composite(glow)
            d = ImageDraw.Draw(img, "RGBA")
            d.ellipse([x - 26, y_line - 26, x + 26, y_line + 26],
                      fill=line_col + (255,))
            d.ellipse([x - 10, y_line - 10, x + 10, y_line + 10],
                      fill=(255, 255, 255, 255))
            # 标签
            f7 = font(FB, 44)
            bb = d.textbbox((0, 0), lab, font=f7)
            d.text((x - (bb[2] - bb[0]) / 2, y_line - 140), lab, font=f7,
                   fill=ink + (255,))
            f8 = font(FR, 32)
            bb2 = d.textbbox((0, 0), sub, font=f8)
            d.text((x - (bb2[2] - bb2[0]) / 2, y_line + 70), sub, font=f8,
                   fill=(255, 255, 255, 200) if deep else (27, 33, 84, 200))
        footer(img, "AI 智能体实战训练营", course_name, deep)

    elif t == "steps":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""),
                            blue=not deep)
        segs = page.get("segs") or [(page["title"], ink)]
        draw_title_segs(img, PAD_X, y0 + 90, segs, 78, deep)
        steps = page["steps"]
        y = 380
        d = ImageDraw.Draw(img, "RGBA")
        for i, s in enumerate(steps):
            # 编号圆徽（渐变近似+光晕）
            glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gd.ellipse([140, y - 8, 214, y + 66], fill=ORANGE + (110,))
            glow = glow.filter(ImageFilter.GaussianBlur(14))
            img.alpha_composite(glow)
            d = ImageDraw.Draw(img, "RGBA")
            d.ellipse([148, y, 222, y + 74], fill=ORANGE + (255,))
            num = str(i + 1)
            f9 = font(FB, 36)
            bb = d.textbbox((0, 0), num, font=f9)
            d.text((185 - (bb[2] - bb[0]) / 2, y + 12), num, font=f9,
                   fill=(255, 255, 255, 255))
            # 连接线
            if i < len(steps) - 1:
                d.line([(185, y + 74), (185, y + 118)], fill=ORANGE + (120,), width=4)
            d.text((260, y + 8), s, font=font(FB, 46), fill=ink + (255,))
            y += 128
        footer(img, "AI 智能体实战训练营", course_name, deep)

    bg = Image.new("RGBA", img.size, (11, 16, 48, 255))
    return Image.alpha_composite(bg, img).convert("RGB")


def main():
    course = pathlib.Path(sys.argv[1])
    ns = {}
    exec((course / "课件" / "_页面.py").read_text(encoding="utf-8"), ns)
    pages, cname = ns["PAGES"], ns.get("COURSE", course.name)
    outdir = course / "课件"
    (outdir / "png").mkdir(exist_ok=True)
    for i, pg in enumerate(pages, 1):
        img = render(pg.get("dark", True), pg, cname)
        img.save(outdir / "png" / f"{i:02d}.png")
    # pptx：用 PNG 全出血（标本管线：HTML->PNG->pptx 全出血）
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    for i, pg in enumerate(pages, 1):
        sl = prs.slides.add_slide(prs.slide_layouts[6])
        sl.shapes.add_picture(str(outdir / "png" / f"{i:02d}.png"),
                              Inches(0), Inches(0),
                              width=Inches(13.333), height=Inches(7.5))
        if pg.get("note"):
            sl.notes_slide.placeholders[1].text = "【讲师备注】" + pg["note"]
    prs.save(outdir / "课件.pptx")
    # html：占位源文件（标本管线用 playwright，本环境改走 PIL 直绘）
    (outdir / "html").mkdir(exist_ok=True)
    for i, pg in enumerate(pages, 1):
        (outdir / "html" / f"{i:02d}-{pg['type']}.html").write_text(
            "<!-- 标本级页面由 PIL 直绘，HTML 为占位源文件\n讲师备注："
            + htmllib.escape(pg.get("note", "")) + " -->\n",
            encoding="utf-8")
    print(course.name + ": " + str(len(pages)) + " 页 done")


if __name__ == "__main__":
    main()
