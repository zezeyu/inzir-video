#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""训练营课件生成器：同源输出 html / png(1920x1080) / pptx(16:9)。

用法: python3 课件生成器.py <课程目录>
页面数据在 <课程目录>/课件/_页面.py 中定义（PAGE 列表）。
"""
import sys, pathlib, html as htmllib
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

DARK_TOP, DARK_BOT = (11, 16, 48), (43, 26, 107)
LIGHT_TOP, LIGHT_BOT = (238, 242, 255), (246, 248, 255)
ORANGE, BLUE, INK, WHITE = (255, 107, 53), (37, 99, 235), (27, 33, 84), (255, 255, 255)


def font(path, size):
    return ImageFont.truetype(path, size)


def vgrad(draw, top, bot):
    for y in range(H):
        t = y / H
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (W, y)], fill=c)


def center_text(draw, y, text, fnt, fill, w=W):
    bb = draw.textbbox((0, 0), text, font=fnt)
    draw.text(((w - (bb[2] - bb[0])) / 2, y), text, font=fnt, fill=fill)


def draw_page(dark, page):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    vgrad(d, DARK_TOP, DARK_BOT) if dark else vgrad(d, LIGHT_TOP, LIGHT_BOT)
    ink, acc = (WHITE, ORANGE) if dark else (INK, BLUE)
    t = page["type"]

    if t == "cover":
        # badge 胶囊
        fb, fs = font(FONT_BOLD, 36), font(FONT_REG, 36)
        badge = page.get("badge", "")
        bb = d.textbbox((0, 0), badge, font=fb)
        bw = bb[2] - bb[0] + 80
        d.rounded_rectangle([(W - bw) / 2, 180, (W + bw) / 2, 250], 35,
                            outline=acc, width=3)
        center_text(d, 190, badge, fb, acc)
        center_text(d, 330, page["title"], font(FONT_BOLD, 110), ink)
        if page.get("sub"):
            center_text(d, 500, page["sub"], fs, ink)
        center_text(d, 980, page.get("footer", ""), font(FONT_REG, 30),
                    (150, 150, 180) if dark else (120, 130, 170))

    elif t == "quote":
        fb = font(FONT_BOLD, 88)
        lines = page["title"].split("\n")
        y = 380 - len(lines) * 55
        for ln in lines:
            center_text(d, y, ln, fb, ink)
            y += 120
        if page.get("sub"):
            center_text(d, y + 40, page["sub"], font(FONT_REG, 40), acc)

    elif t == "cards":
        fb, fs = font(FONT_BOLD, 64), font(FONT_REG, 34)
        center_text(d, 90, page["title"], fb, ink)
        cards = page["cards"]
        n = len(cards)
        cw, gap = (W - 240 - (n - 1) * 40) / n, 40
        for i, c in enumerate(cards):
            x0 = 120 + i * (cw + gap)
            d.rounded_rectangle([x0, 260, x0 + cw, 900], 26,
                                fill=(255, 255, 255, 255) if not dark
                                else (30, 36, 90))
            # 编号圆徽
            d.ellipse([x0 + 40, 300, x0 + 120, 380], fill=acc)
            num = str(i + 1)
            bb = d.textbbox((0, 0), num, font=font(FONT_BOLD, 44))
            d.text((x0 + 80 - (bb[2] - bb[0]) / 2, 308), num,
                   font=font(FONT_BOLD, 44), fill=WHITE)
            # 卡标题
            d.text((x0 + 40, 420), c[0], font=font(FONT_BOLD, 44), fill=ink)
            # 卡正文（简单换行）
            y = 500
            for seg in c[1].split("；"):
                d.text((x0 + 40, y), seg[:14], font=fs, fill=ink)
                y += 52

    elif t == "compare":
        fb = font(FONT_BOLD, 64)
        center_text(d, 90, page["title"], fb, ink)
        for i, side in enumerate(page["sides"]):
            x0 = 120 + i * 900
            d.rounded_rectangle([x0, 240, x0 + 820, 900], 26,
                                fill=(255, 255, 255) if not dark else (30, 36, 90))
            d.text((x0 + 50, 300), side[0], font=font(FONT_BOLD, 48),
                   fill=acc if i == 0 else ink)
            y = 400
            for ln in side[1].split("；"):
                d.text((x0 + 50, y), ln[:16], font=font(FONT_REG, 36), fill=ink)
                y += 60

    elif t == "steps":
        fb = font(FONT_BOLD, 64)
        center_text(d, 90, page["title"], fb, ink)
        steps = page["steps"]
        y = 250
        for i, s in enumerate(steps):
            d.ellipse([180, y, 260, y + 80], fill=acc)
            num = str(i + 1)
            bb = d.textbbox((0, 0), num, font=font(FONT_BOLD, 40))
            d.text((220 - (bb[2] - bb[0]) / 2, y + 8), num,
                   font=font(FONT_BOLD, 40), fill=WHITE)
            d.text((300, y + 12), s, font=font(FONT_BOLD, 44), fill=ink)
            y += 120

    # 页脚
    if t != "cover":
        d.text((60, 1020), page.get("footer", ""), font=font(FONT_REG, 26),
               fill=(140, 140, 170) if dark else (130, 140, 180))
        d.text((W - 120, 1020), f"{page.get('num', '')}", font=font(FONT_REG, 26),
               fill=(140, 140, 170) if dark else (130, 140, 180))
    return img


def page_html(dark, page, footer):
    bg = "linear-gradient(180deg,#0b1030,#2b1a6b)" if dark \
        else "linear-gradient(180deg,#eef2ff,#f6f8ff)"
    ink = "#fff" if dark else "#1b2154"
    acc = "#FF6B35" if dark else "#2563EB"
    t = page["type"]
    body = ""
    if t == "cover":
        body = f"""<div class="badge">{htmllib.escape(page.get('badge',''))}</div>
<h1>{htmllib.escape(page['title'])}</h1>
<p class="sub">{htmllib.escape(page.get('sub',''))}</p>"""
    elif t == "quote":
        body = f"""<h1 class="quote">{htmllib.escape(page['title']).replace(chr(10),'<br>')}</h1>
<p class="sub">{htmllib.escape(page.get('sub',''))}</p>"""
    elif t == "cards":
        cards = "".join(
            f'<div class="card"><div class="num">{i+1}</div>'
            f'<h3>{htmllib.escape(c[0])}</h3><p>{htmllib.escape(c[1])}</p></div>'
            for i, c in enumerate(page["cards"]))
        body = f"<h2>{htmllib.escape(page['title'])}</h2><div class='cards'>{cards}</div>"
    elif t == "compare":
        sides = "".join(
            f'<div class="side"><h3>{htmllib.escape(s[0])}</h3>'
            f'<p>{"<br>".join(htmllib.escape(x) for x in s[1].split("；"))}</p></div>'
            for s in page["sides"])
        body = f"<h2>{htmllib.escape(page['title'])}</h2><div class='sides'>{sides}</div>"
    elif t == "steps":
        steps = "".join(
            f'<div class="step"><div class="num">{i+1}</div><p>{htmllib.escape(s)}</p></div>'
            for i, s in enumerate(page["steps"]))
        body = f"<h2>{htmllib.escape(page['title'])}</h2><div class='steps'>{steps}</div>"
    return f"""<!DOCTYPE html><html lang="zh"><head><meta charset="UTF-8">
<title>{htmllib.escape(page.get('title','')[:16])}</title><style>
body{{margin:0;width:1920px;height:1080px;background:{bg};color:{ink};
font-family:"Noto Sans CJK SC",sans-serif;display:flex;flex-direction:column;
align-items:center;justify-content:center;}}
.badge{{border:3px solid {acc};color:{acc};border-radius:35px;padding:10px 40px;font-size:36px;}}
h1{{font-size:110px;margin:40px 0;}} h1.quote{{font-size:88px;text-align:center;}}
h2{{font-size:64px;}} .sub{{font-size:40px;}}
.cards,.sides{{display:flex;gap:40px;}} .card,.side{{background:#fff;color:#1b2154;
border-radius:26px;padding:40px;width:380px;}} .side{{width:820px;}}
.num{{width:80px;height:80px;border-radius:50%;background:{acc};color:#fff;
font-size:44px;display:flex;align-items:center;justify-content:center;}}
.step{{display:flex;gap:30px;align-items:center;margin:15px;font-size:44px;}}
.footer{{position:absolute;bottom:40px;font-size:26px;color:#8a8aaa;}}
</style></head><body>{body}<div class="footer">{htmllib.escape(footer)}</div>
</body></html>"""


def make_pptx(pages, footer, out):
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    for pg in pages:
        dark = pg.get("dark", False)
        sl = prs.slides.add_slide(prs.slide_layouts[6])
        bg = sl.background.fill
        bg.solid()
        bg.fore_color.rgb = RGBColor(0x0b, 0x10, 0x30) if dark else RGBColor(0xee, 0xf2, 0xff)
        ink = RGBColor(0xff, 0xff, 0xff) if dark else RGBColor(0x1b, 0x21, 0x54)
        acc = RGBColor(0xff, 0x6b, 0x35) if dark else RGBColor(0x25, 0x63, 0xeb)
        tx = sl.shapes.add_textbox(Inches(0.8), Inches(0.8), Inches(11.7), Inches(5.5))
        tf = tx.text_frame
        tf.word_wrap = True
        t = pg["type"]
        def para(txt, size, bold=False, color=ink, align=PP_ALIGN.LEFT):
            p = tf.add_paragraph()
            p.alignment = align
            r = p.add_run()
            r.text = txt
            r.font.size = Pt(size)
            r.font.bold = bold
            r.font.color.rgb = color
            return p
        if t == "cover":
            para(pg.get("badge", ""), 20, True, acc, PP_ALIGN.CENTER)
            para(pg["title"], 54, True, ink, PP_ALIGN.CENTER)
            if pg.get("sub"):
                para(pg["sub"], 24, False, ink, PP_ALIGN.CENTER)
        elif t == "quote":
            for ln in pg["title"].split("\n"):
                para(ln, 40, True, ink, PP_ALIGN.CENTER)
            if pg.get("sub"):
                para(pg["sub"], 22, False, acc, PP_ALIGN.CENTER)
        elif t in ("cards", "compare", "steps"):
            para(pg["title"], 36, True, ink, PP_ALIGN.CENTER)
            if t == "cards":
                for i, c in enumerate(pg["cards"]):
                    para(f"{i+1}. {c[0]}", 22, True, acc)
                    para(c[1], 18)
            elif t == "compare":
                for s in pg["sides"]:
                    para(s[0], 22, True, acc)
                    para(s[1].replace("；", "\n"), 18)
            else:
                for i, s in enumerate(pg["steps"]):
                    para(f"{i+1}. {s}", 22, True)
        para("", 12)
        para(footer, 12, False,
             RGBColor(0x8a, 0x8a, 0xaa) if dark else RGBColor(0x82, 0x8c, 0xb4))
    prs.save(out)


def main():
    course = pathlib.Path(sys.argv[1])
    ns = {}
    exec((course / "课件" / "_页面.py").read_text(encoding="utf-8"), ns)
    pages, footer = ns["PAGES"], ns["FOOTER"]
    outdir = course / "课件"
    (outdir / "png").mkdir(exist_ok=True)
    (outdir / "html").mkdir(exist_ok=True)
    for i, pg in enumerate(pages, 1):
        pg["num"] = i
        dark = pg.get("dark", False)
        img = draw_page(dark, pg)
        img.save(outdir / "png" / f"{i:02d}.png")
        (outdir / "html" / f"{i:02d}-{pg['type']}.html").write_text(
            page_html(dark, pg, footer), encoding="utf-8")
    make_pptx(pages, footer, outdir / "课件.pptx")
    print(f"{course.name}: {len(pages)} 页 done")


if __name__ == "__main__":
    main()
