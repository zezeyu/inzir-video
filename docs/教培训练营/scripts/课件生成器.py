#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""训练营课件生成器 v2：同源输出 html / png(1920x1080) / pptx(16:9)。

新硬指标（任务书04 2.A）：
- 标题字效：PIL 标题带投影+光晕；pptx 标题加粗
- 图形锚点：bignum 大数字 / timeline 时间轴 / cards / compare / steps / quote / cover
- 讲师备注：每页 note → pptx 备注 + html 注释
- 小白能懂：标题=一句话结论（≤16字），专业词紧跟人话解释（页面数据里写好）

用法: python3 课件生成器.py <课程目录>
页面数据在 <课程目录>/课件/_页面.py 中定义（PAGES / FOOTER）。
"""
import sys, pathlib, html as htmllib
from PIL import Image, ImageDraw, ImageFont, ImageFilter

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


def text_w(draw, text, fnt):
    bb = draw.textbbox((0, 0), text, font=fnt)
    return bb[2] - bb[0]


def center_text(draw, y, text, fnt, fill):
    draw.text(((W - text_w(draw, text, fnt)) / 2, y), text, font=fnt, fill=fill)


def title_with_fx(img, draw, y, text, fnt, fill, glow):
    """标题字效：光晕层 + 投影 + 主字。"""
    x = (W - text_w(draw, text, fnt)) / 2
    halo = Image.new("RGBA", img.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.text((x, y), text, font=fnt, fill=glow + (90,))
    halo = halo.filter(ImageFilter.GaussianBlur(18))
    base = img.convert("RGBA")
    base.alpha_composite(halo)
    img.paste(base.convert("RGB"))
    draw = ImageDraw.Draw(img)
    draw.text((x + 4, y + 4), text, font=fnt, fill=(0, 0, 0, 110))
    draw.text((x, y), text, font=fnt, fill=fill)
    return ImageDraw.Draw(img)


def draw_page(dark, page):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    vgrad(d, DARK_TOP, DARK_BOT) if dark else vgrad(d, LIGHT_TOP, LIGHT_BOT)
    ink, acc = (WHITE, ORANGE) if dark else (INK, BLUE)
    glow = (255, 140, 80) if dark else (120, 150, 255)
    t = page["type"]

    if t == "cover":
        fb = font(FONT_BOLD, 36)
        badge = page.get("badge", "")
        bw = text_w(d, badge, fb) + 80
        d.rounded_rectangle([(W - bw) / 2, 180, (W + bw) / 2, 250], 35,
                            outline=acc, width=3)
        center_text(d, 190, badge, fb, acc)
        d = title_with_fx(img, d, 330, page["title"], font(FONT_BOLD, 110),
                          ink, glow)
        if page.get("sub"):
            center_text(d, 510, page["sub"], font(FONT_REG, 38), ink)
        center_text(d, 980, page.get("footer", ""), font(FONT_REG, 30),
                    (150, 150, 180) if dark else (120, 130, 170))

    elif t == "quote":
        lines = page["title"].split("\n")
        y = 360 - len(lines) * 55
        for ln in lines:
            d = title_with_fx(img, d, y, ln, font(FONT_BOLD, 84), ink, glow)
            y += 118
        if page.get("sub"):
            center_text(d, y + 30, page["sub"], font(FONT_REG, 38), acc)

    elif t == "bignum":
        d = title_with_fx(img, d, 90, page["title"], font(FONT_BOLD, 62),
                          ink, glow)
        fb = font(FONT_BOLD, 300)
        num = page["num_text"]
        center_text(d, 300, num, fb, acc)
        if page.get("sub"):
            center_text(d, 680, page["sub"], font(FONT_REG, 40), ink)
        if page.get("note2"):
            center_text(d, 760, page["note2"], font(FONT_REG, 32),
                        (140, 140, 170) if dark else (120, 130, 170))

    elif t == "timeline":
        d = title_with_fx(img, d, 90, page["title"], font(FONT_BOLD, 62),
                          ink, glow)
        items = page["items"]
        y0 = 540
        d.line([(180, y0), (W - 180, y0)], fill=acc, width=6)
        n = len(items)
        for i, (lab, sub) in enumerate(items):
            x = 180 + i * (W - 360) / max(n - 1, 1)
            d.ellipse([x - 28, y0 - 28, x + 28, y0 + 28], fill=acc)
            bb = d.textbbox((0, 0), lab, font=font(FONT_BOLD, 40))
            d.text((x - (bb[2] - bb[0]) / 2, y0 - 130), lab,
                   font=font(FONT_BOLD, 40), fill=ink)
            bb2 = d.textbbox((0, 0), sub, font=font(FONT_REG, 30))
            d.text((x - (bb2[2] - bb2[0]) / 2, y0 + 60), sub,
                   font=font(FONT_REG, 30), fill=ink)

    elif t == "cards":
        d = title_with_fx(img, d, 90, page["title"], font(FONT_BOLD, 62),
                          ink, glow)
        cards = page["cards"]
        n = len(cards)
        cw, gap = (W - 240 - (n - 1) * 40) / n, 40
        for i, c in enumerate(cards):
            x0 = 120 + i * (cw + gap)
            card_fill = (255, 255, 255) if not dark else (32, 38, 96)
            d.rounded_rectangle([x0, 260, x0 + cw, 900], 26, fill=card_fill)
            d.ellipse([x0 + 40, 300, x0 + 120, 380], fill=acc)
            num = str(i + 1)
            bb = d.textbbox((0, 0), num, font=font(FONT_BOLD, 44))
            d.text((x0 + 80 - (bb[2] - bb[0]) / 2, 308), num,
                   font=font(FONT_BOLD, 44), fill=WHITE)
            d.text((x0 + 40, 420), c[0], font=font(FONT_BOLD, 42), fill=ink)
            y = 500
            for seg in c[1].split("；"):
                d.text((x0 + 40, y), seg[:15], font=font(FONT_REG, 32), fill=ink)
                y += 50

    elif t == "compare":
        d = title_with_fx(img, d, 90, page["title"], font(FONT_BOLD, 62),
                          ink, glow)
        for i, side in enumerate(page["sides"]):
            x0 = 120 + i * 900
            card_fill = (255, 255, 255) if not dark else (32, 38, 96)
            d.rounded_rectangle([x0, 240, x0 + 820, 900], 26, fill=card_fill)
            d.text((x0 + 50, 300), side[0], font=font(FONT_BOLD, 46),
                   fill=acc if i == 0 else ink)
            y = 400
            for ln in side[1].split("；"):
                d.text((x0 + 50, y), ln[:17], font=font(FONT_REG, 34), fill=ink)
                y += 58

    elif t == "steps":
        d = title_with_fx(img, d, 90, page["title"], font(FONT_BOLD, 62),
                          ink, glow)
        steps = page["steps"]
        y = 260
        for i, s in enumerate(steps):
            d.ellipse([180, y, 260, y + 80], fill=acc)
            num = str(i + 1)
            bb = d.textbbox((0, 0), num, font=font(FONT_BOLD, 40))
            d.text((220 - (bb[2] - bb[0]) / 2, y + 8), num,
                   font=font(FONT_BOLD, 40), fill=WHITE)
            d.text((300, y + 10), s, font=font(FONT_BOLD, 42), fill=ink)
            y += 118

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
        body = '<div class="badge">' + htmllib.escape(page.get("badge", "")) + "</div>\n"
        body += "<h1 class=\"fx\">" + htmllib.escape(page["title"]) + "</h1>\n"
        body += "<p class=\"sub\">" + htmllib.escape(page.get("sub", "")) + "</p>"
    elif t == "quote":
        body = "<h1 class=\"fx quote\">" + htmllib.escape(page["title"]).replace("\n", "<br>") + "</h1>\n"
        body += "<p class=\"sub\">" + htmllib.escape(page.get("sub", "")) + "</p>"
    elif t == "bignum":
        body = "<h2 class=\"fx\">" + htmllib.escape(page["title"]) + "</h2>\n"
        body += "<div class=\"bignum\">" + htmllib.escape(page["num_text"]) + "</div>\n"
        body += "<p class=\"sub\">" + htmllib.escape(page.get("sub", "")) + "</p>"
    elif t == "timeline":
        items = "".join(
            "<div class=\"titem\"><div class=\"tdot\"></div><h4>" + htmllib.escape(a) +
            "</h4><p>" + htmllib.escape(b) + "</p></div>" for a, b in page["items"])
        body = "<h2 class=\"fx\">" + htmllib.escape(page["title"]) + "</h2>\n"
        body += "<div class=\"timeline\">" + items + "</div>"
    elif t == "cards":
        cards = "".join(
            "<div class=\"card\"><div class=\"num\">" + str(i + 1) + "</div><h3>" +
            htmllib.escape(c[0]) + "</h3><p>" + htmllib.escape(c[1]) + "</p></div>"
            for i, c in enumerate(page["cards"]))
        body = "<h2 class=\"fx\">" + htmllib.escape(page["title"]) + "</h2>\n"
        body += "<div class=\"cards\">" + cards + "</div>"
    elif t == "compare":
        sides = "".join(
            "<div class=\"side\"><h3>" + htmllib.escape(s[0]) + "</h3><p>" +
            "<br>".join(htmllib.escape(x) for x in s[1].split("；")) + "</p></div>"
            for s in page["sides"])
        body = "<h2 class=\"fx\">" + htmllib.escape(page["title"]) + "</h2>\n"
        body += "<div class=\"sides\">" + sides + "</div>"
    elif t == "steps":
        steps = "".join(
            "<div class=\"step\"><div class=\"num\">" + str(i + 1) + "</div><p>" +
            htmllib.escape(s) + "</p></div>"
            for i, s in enumerate(page["steps"]))
        body = "<h2 class=\"fx\">" + htmllib.escape(page["title"]) + "</h2>\n"
        body += "<div class=\"steps\">" + steps + "</div>"
    note = htmllib.escape(page.get("note", ""))
    return ("<!DOCTYPE html><html lang=\"zh\"><head><meta charset=\"UTF-8\">\n"
            "<title>" + htmllib.escape(page.get("title", "")[:16]) + "</title>\n"
            "<!-- 讲师备注：" + note + " --><style>\n"
            "body{margin:0;width:1920px;height:1080px;background:" + bg + ";color:" + ink + ";\n"
            "font-family:\"Noto Sans CJK SC\",\"PingFang SC\",sans-serif;display:flex;\n"
            "flex-direction:column;align-items:center;justify-content:center;}\n"
            ".fx{text-shadow:0 4px 24px rgba(0,0,0,.35),0 0 60px " + acc + "55;}\n"
            ".badge{border:3px solid " + acc + ";color:" + acc + ";border-radius:35px;"
            "padding:10px 40px;font-size:36px;}\n"
            "h1{font-size:110px;margin:40px 0;} h1.quote{font-size:84px;text-align:center;}\n"
            "h2{font-size:62px;} .sub{font-size:40px;} .bignum{font-size:300px;color:" + acc + ";font-weight:900;}\n"
            ".cards,.sides{display:flex;gap:40px;} .card,.side{background:#fff;color:#1b2154;\n"
            "border-radius:26px;padding:40px;width:380px;box-shadow:0 8px 30px rgba(37,99,235,.12);}\n"
            ".side{width:820px;} .num{width:80px;height:80px;border-radius:50%;background:" + acc + ";\n"
            "color:#fff;font-size:44px;display:flex;align-items:center;justify-content:center;}\n"
            ".step{display:flex;gap:30px;align-items:center;margin:15px;font-size:44px;}\n"
            ".timeline{display:flex;gap:60px;} .titem{text-align:center;}\n"
            ".tdot{width:56px;height:56px;border-radius:50%;background:" + acc + ";margin:0 auto 20px;}\n"
            ".footer{position:absolute;bottom:40px;font-size:26px;color:#8a8aaa;}\n"
            "</style></head><body>" + body +
            "<div class=\"footer\">" + htmllib.escape(footer) + "</div>\n</body></html>")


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

        def para(txt, size, bold=False, color=ink, align=PP_ALIGN.LEFT):
            p = tf.add_paragraph()
            p.alignment = align
            r = p.add_run()
            r.text = txt
            r.font.size = Pt(size)
            r.font.bold = bold
            r.font.color.rgb = color
            return p

        t = pg["type"]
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
        elif t == "bignum":
            para(pg["title"], 32, True, ink, PP_ALIGN.CENTER)
            para(pg["num_text"], 96, True, acc, PP_ALIGN.CENTER)
            if pg.get("sub"):
                para(pg["sub"], 22, False, ink, PP_ALIGN.CENTER)
        elif t == "timeline":
            para(pg["title"], 32, True, ink, PP_ALIGN.CENTER)
            for a, b in pg["items"]:
                para("● " + a + "：" + b, 20, True)
        elif t in ("cards", "compare", "steps"):
            para(pg["title"], 32, True, ink, PP_ALIGN.CENTER)
            if t == "cards":
                for i, c in enumerate(pg["cards"]):
                    para(str(i + 1) + ". " + c[0], 20, True, acc)
                    para(c[1], 16)
            elif t == "compare":
                for s in pg["sides"]:
                    para(s[0], 20, True, acc)
                    para(s[1].replace("；", "\n"), 16)
            else:
                for i, s in enumerate(pg["steps"]):
                    para(str(i + 1) + ". " + s, 20, True)
        para("", 12)
        para(footer, 12, False,
             RGBColor(0x8a, 0x8a, 0xaa) if dark else RGBColor(0x82, 0x8c, 0xb4))
        if pg.get("note"):
            sl.notes_slide.placeholders[1].text = "【讲师备注】" + pg["note"]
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
    print(course.name + ": " + str(len(pages)) + " 页 done")


if __name__ == "__main__":
    main()
