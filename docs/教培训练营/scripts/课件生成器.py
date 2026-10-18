#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""训练营课件生成器 v3.2（标本级+）：00 课复评通过版 = 产线基准。
- 几何图标库（禁 emoji 做锚点）：brain/gear/eye/cube/bubble/robot/target/book
  + bulb（灯泡·推理）+ download（下载·安装类封面中心）
- 标题渐变字效 + 强光晕
- 封面严格分栏（文字区/图形区零越界）、轨道节点 90° 均分、
  轨道半径收紧（最左环线 x>1120）、中心图标可配（默认 brain）
- 对比页图形锚点（对话气泡/机器人）、玻璃高光
- numpy 平滑对角渐变（无硬边）
"""
import sys, pathlib, html as htmllib
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1920, 1080
FB = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FR = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

DEEP = [(11, 16, 48), (22, 27, 77), (43, 26, 107)]
LIGHT = [(238, 242, 255), (228, 234, 255), (246, 248, 255)]
ORANGE, ORANGE_LT, ORANGE_DK = (255, 107, 53), (255, 176, 136), (168, 60, 23)
BLUE, BLUE_LT = (79, 107, 255), (126, 162, 255)
INK = (27, 33, 84)
PAD_X = 96
TEXT_R = 980      # 文字区右边界（封面）
GFX_L = 1020      # 图形区左边界（封面）


def font(path, size):
    return ImageFont.truetype(path, size)


def diag_gradient(deep=True):
    """numpy 平滑 135° 三段渐变，无硬边。"""
    stops = np.array(DEEP if deep else LIGHT, dtype=np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    t = (xx + yy) / (W + H)
    t = np.clip(t * 1.15 - 0.075, 0, 1)
    c = np.zeros((H, W, 3), dtype=np.float32)
    m1 = t < 0.5
    k = np.clip(t * 2, 0, 1)[..., None]
    c = np.where(m1[..., None], stops[0] + (stops[1] - stops[0]) * k,
                 stops[1] + (stops[2] - stops[1]) * np.clip((t - 0.5) * 2, 0, 1)[..., None])
    # 轻微噪点破 banding
    noise = np.random.default_rng(7).normal(0, 1.2, (H, W, 1)).astype(np.float32)
    c = np.clip(c + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(c, "RGB").convert("RGBA")


def add_blobs(img, deep=True):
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


def overlay(img, fn):
    """在透明层上绘制再合成（PIL 直接画 RGBA 是替换不混合）。"""
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    fn(ImageDraw.Draw(ov))
    img2 = Image.alpha_composite(img, ov)
    img.paste(img2)
    return img


# ============ 几何图标库（无 emoji） ============

def _glow_dot(img, x, y, r, color):
    def fn(d):
        d.ellipse([x - r * 2, y - r * 2, x + r * 2, y + r * 2], fill=color + (60,))
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    fn(ImageDraw.Draw(ov))
    ov = ov.filter(ImageFilter.GaussianBlur(r))
    img2 = Image.alpha_composite(img, ov)
    img.paste(img2)
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([x - r, y - r, x + r, y + r], fill=color + (255,))
    return img


def icon_brain(img, x, y, s=72):
    """大脑：发光球体 + 神经节点连线。"""
    cx, cy, r = x + s // 2, y + s // 2, s // 2 - 4
    def fn(d):
        for rr, a in [(r + 26, 40), (r + 12, 80)]:
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=ORANGE + (a,))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ORANGE + (255,))
        d.ellipse([cx - r, cy - r, cx + r, cy], fill=(255, 255, 255, 70))
        # 神经节点
        pts = [(cx - r * .45, cy - r * .2), (cx + r * .1, cy - r * .5),
               (cx + r * .5, cy + r * .1), (cx - r * .1, cy + r * .45),
               (cx - r * .55, cy + r * .35)]
        for i in range(len(pts) - 1):
            d.line([pts[i], pts[i + 1]], fill=(255, 255, 255, 200), width=3)
        for px, py in pts:
            d.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(255, 255, 255, 255))
    return overlay(img, fn)


def icon_gear(img, x, y, s=72):
    """手脚/工具：齿轮。"""
    cx, cy, r = x + s // 2, y + s // 2, s // 2 - 8
    def fn(d):
        for a in range(0, 360, 45):
            import math
            rad = math.radians(a)
            x1, y1 = cx + math.cos(rad) * r, cy + math.sin(rad) * r
            x2, y2 = cx + math.cos(rad) * (r + 12), cy + math.sin(rad) * (r + 12)
            d.line([(x1, y1), (x2, y2)], fill=BLUE_LT + (255,), width=10)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BLUE + (255,))
        d.ellipse([cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2],
                  fill=(20, 24, 60, 255))
    return overlay(img, fn)


def icon_eye(img, x, y, s=72):
    """眼睛：椭圆 + 瞳孔 + 高光。"""
    cx, cy = x + s // 2, y + s // 2
    def fn(d):
        d.ellipse([cx - 34, cy - 22, cx + 34, cy + 22], fill=(255, 255, 255, 255),
                  outline=BLUE + (255,), width=4)
        d.ellipse([cx - 13, cy - 13, cx + 13, cy + 13], fill=BLUE + (255,))
        d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(10, 12, 30, 255))
        d.ellipse([cx + 2, cy - 9, cx + 10, cy - 1], fill=(255, 255, 255, 255))
    return overlay(img, fn)


def icon_cube(img, x, y, s=72):
    """记忆：等距立方体。"""
    cx, cy = x + s // 2, y + s // 2
    w, h, dh = s * 26 / 72, s * 22 / 72, s * 14 / 72
    def fn(d):
        # 顶面
        d.polygon([(cx - w, cy - dh), (cx, cy - dh - h // 2),
                   (cx + w, cy - dh), (cx, cy - dh + h // 2)],
                  fill=ORANGE_LT + (255,))
        # 左面
        d.polygon([(cx - w, cy - dh), (cx, cy - dh + h // 2),
                   (cx, cy + h - dh + h // 2), (cx - w, cy + h - dh)],
                  fill=ORANGE + (255,))
        # 右面
        d.polygon([(cx + w, cy - dh), (cx, cy - dh + h // 2),
                   (cx, cy + h - dh + h // 2), (cx + w, cy + h - dh)],
                  fill=ORANGE_DK + (255,))
    return overlay(img, fn)


def icon_bubble(img, x, y, s=72):
    """对话气泡。"""
    def fn(d):
        d.rounded_rectangle([x + 4, y + 6, x + s - 4, y + s - 22], 16,
                            fill=(255, 255, 255, 255), outline=BLUE + (255,), width=4)
        d.polygon([(x + 20, y + s - 22), (x + 34, y + s - 2), (x + 44, y + s - 22)],
                  fill=(255, 255, 255, 255))
        for lx in [x + 18, x + 18, x + 18]:
            pass
        d.line([(x + 18, y + 24), (x + s - 18, y + 24)], fill=BLUE + (255,), width=5)
        d.line([(x + 18, y + 40), (x + s - 28, y + 40)], fill=BLUE_LT + (255,), width=5)
    return overlay(img, fn)


def icon_robot(img, x, y, s=72):
    """机器人头。"""
    cx = x + s // 2
    def fn(d):
        d.line([(cx, y + 2), (cx, y + 14)], fill=ORANGE + (255,), width=5)
        d.ellipse([cx - 7, y - 4, cx + 7, y + 10], fill=ORANGE + (255,))
        d.rounded_rectangle([x + 8, y + 14, x + s - 8, y + s - 6], 18,
                            fill=BLUE + (255,))
        d.ellipse([cx - 20, y + 32, cx - 6, y + 46], fill=(255, 255, 255, 255))
        d.ellipse([cx + 6, y + 32, cx + 20, y + 46], fill=(255, 255, 255, 255))
        d.ellipse([cx - 16, y + 36, cx - 10, y + 42], fill=(10, 12, 30, 255))
        d.ellipse([cx + 10, y + 36, cx + 16, y + 42], fill=(10, 12, 30, 255))
        d.arc([cx - 12, y + 48, cx + 12, y + 62], 20, 160, fill=(255, 255, 255, 255), width=4)
    return overlay(img, fn)


def icon_target(img, x, y, s=72):
    """目标：同心圆靶。"""
    cx, cy = x + s // 2, y + s // 2
    # 修复记录（2026-10-17 夜）：半径原硬编码 32/22/12，不随 s 缩放，
    # 220px 锚点下缩成小圆点；现按 72 基准等比缩放。
    def fn(d):
        for r, c in [(s * 32 / 72, ORANGE + (255,)), (s * 22 / 72, (255, 255, 255, 255)),
                     (s * 12 / 72, ORANGE + (255,))]:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
    return overlay(img, fn)


def icon_book(img, x, y, s=72):
    """书本。"""
    def fn(d):
        d.rounded_rectangle([x + 10, y + 8, x + s - 10, y + s - 8], 8,
                            fill=BLUE + (255,))
        d.line([(x + s // 2, y + 8), (x + s // 2, y + s - 8)],
               fill=(255, 255, 255, 160), width=3)
        d.line([(x + 18, y + 24), (x + s // 2 - 8, y + 24)], fill=(255, 255, 255, 220), width=4)
        d.line([(x + 18, y + 38), (x + s // 2 - 8, y + 38)], fill=(255, 255, 255, 220), width=4)
    return overlay(img, fn)


def icon_bulb(img, x, y, s=72):
    """灯泡：玻璃罩 + 灯丝 + 底座 + 光芒线（推理/现场想，直观版）。"""
    import math
    cx, cy, r = x + s // 2, y + s // 2 - 6, 24
    def fn(d):
        # 光芒线
        for a in (-60, -30, 0, 30, 60):
            rad = math.radians(a - 90)
            x1, y1 = cx + math.cos(rad) * (r + 6), cy + math.sin(rad) * (r + 6)
            x2, y2 = cx + math.cos(rad) * (r + 16), cy + math.sin(rad) * (r + 16)
            d.line([(x1, y1), (x2, y2)], fill=ORANGE + (255,), width=5)
        # 玻璃罩
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 90),
                  outline=ORANGE + (255,), width=5)
        d.ellipse([cx - r, cy - r, cx + r, cy], fill=(255, 255, 255, 70))
        # 灯丝
        d.line([(cx - 8, cy + 12), (cx - 4, cy + 2), (cx + 4, cy + 12),
                (cx + 8, cy + 2)], fill=ORANGE_DK + (255,), width=4)
        # 底座
        d.rounded_rectangle([cx - 12, cy + r - 2, cx + 12, cy + r + 16], 5,
                            fill=BLUE + (255,))
        d.line([(cx - 12, cy + r + 6), (cx + 12, cy + r + 6)],
               fill=(255, 255, 255, 160), width=3)
    return overlay(img, fn)


def icon_download(img, x, y, s=72):
    """下载：向下箭头 + 托盘（安装/下载场景，封面中心具象用）。
    全比例写法，64px 封面中心到 84px 卡片锚点都不变形。"""
    cx = x + s // 2
    def fn(d):
        ay0, ay1 = y + s * 0.10, y + s * 0.52
        d.line([(cx, ay0), (cx, ay1)], fill=ORANGE + (255,),
               width=max(6, s // 7))
        ah, aw = s * 0.22, s * 0.24
        d.polygon([(cx - aw, ay1 - ah), (cx + aw, ay1 - ah),
                   (cx, ay1 + s * 0.06)], fill=ORANGE + (255,))
        ty0, ty1 = y + s * 0.70, y + s * 0.94
        tx0, tx1 = x + s * 0.14, x + s * 0.86
        d.line([(tx0, ty0), (tx0, ty1), (tx1, ty1), (tx1, ty0)],
               fill=BLUE + (255,), width=max(5, s // 9), joint="curve")
    return overlay(img, fn)


ICONS = {"brain": icon_brain, "gear": icon_gear, "eye": icon_eye,
         "cube": icon_cube, "bubble": icon_bubble, "robot": icon_robot,
         "target": icon_target, "book": icon_book,
         "bulb": icon_bulb, "download": icon_download}


# ============ 基础组件 ============

def glass_card(d, box, deep=True):
    x0, y0, x1, y1 = box
    if deep:
        d.rounded_rectangle(box, 26, fill=(255, 255, 255, 18),
                            outline=(255, 255, 255, 41), width=2)
        # 玻璃高光：顶部一笔
        d.rounded_rectangle([x0 + 2, y0 + 2, x1 - 2, y0 + 60], 24,
                            fill=(255, 255, 255, 26))
    else:
        d.rounded_rectangle(box, 26, fill=(255, 255, 255, 209),
                            outline=(37, 99, 235, 41), width=2)
        d.rounded_rectangle([x0 + 2, y0 + 2, x1 - 2, y0 + 60], 24,
                            fill=(255, 255, 255, 180))


def grad_bar(d, box, horizontal=True):
    """渐变高光条（卡片顶部）。"""
    x0, y0, x1, y1 = box
    n = max(int(x1 - x0), 1)
    for i in range(n):
        k = i / n
        # 橙→蓝渐变
        c = (int(255 + (79 - 255) * k), int(107 + (107 - 107) * k),
             int(53 + (255 - 53) * k), 255)
        d.line([(x0 + i, y0), (x0 + i, y1)], fill=c)


def draw_badge(img, x, y, text, blue=False):
    d = ImageDraw.Draw(img, "RGBA")
    f = font(FB, 30)
    bb = d.textbbox((0, 0), text, font=f)
    bw, bh = bb[2] - bb[0] + 60, 58
    col = (37, 99, 235) if blue else (255, 107, 53)
    # 光晕（单独模糊）
    def glow_fn(od):
        od.rounded_rectangle([x, y, x + bw, y + bh], 29, fill=col + (255,))
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    glow_fn(ImageDraw.Draw(ov))
    ov = ov.filter(ImageFilter.GaussianBlur(16))
    # 降低光晕不透明度
    ov.putalpha(ov.split()[3].point(lambda a: int(a * 0.45)))
    img2 = Image.alpha_composite(img, ov)
    img.paste(img2)
    # 主体（锐利，不模糊）
    def body_fn(od):
        od.rounded_rectangle([x, y, x + bw, y + bh], 29, fill=col + (255,))
    overlay(img, body_fn)
    # 顶部高光线（细，不盖住主体）
    def hl_fn(od):
        od.rounded_rectangle([x + 8, y + 6, x + bw - 8, y + 20], 7,
                             fill=(255, 255, 255, 60))
    overlay(img, hl_fn)
    d = ImageDraw.Draw(img, "RGBA")
    d.text((x + 30, y + 10), text, font=f, fill=(255, 255, 255, 255))
    return img, bw


def draw_title_grad(img, x, y, text, size, c_top, c_bot, glow_color=None):
    """渐变字效标题：上浅下深 + 光晕 + 投影。"""
    f = font(FB, size)
    d = ImageDraw.Draw(img, "RGBA")
    bb = d.textbbox((0, 0), text, font=f)
    tw, th = bb[2] - bb[0] + 40, bb[3] - bb[1] + 40
    ox, oy = 20 - bb[0], 20 - bb[1]  # mask 内文字偏移
    # 文字蒙版
    mask = Image.new("L", (tw, th), 0)
    ImageDraw.Draw(mask).text((ox, oy), text, font=f, fill=255)
    px, py = int(x - 20 + bb[0]), int(y - 20 + bb[1])  # mask 在整图的左上
    # 渐变层
    grad = Image.new("L", (1, th))
    for yy in range(th):
        k = yy / max(th - 1, 1)
        v = int(255 * (1 - k * 0.25))
        grad.putpixel((0, yy), v)
    # 用 mask 逐像素合成：颜色 = lerp(c_top, c_bot)
    import numpy as _np
    m = _np.array(mask, dtype=_np.float32) / 255.0
    yy = (_np.arange(th, dtype=_np.float32) / max(th - 1, 1))[:, None, None]
    yy = _np.broadcast_to(yy, (th, tw, 1))
    ct = _np.array(c_top, dtype=_np.float32).reshape(1, 1, 3)
    cb = _np.array(c_bot, dtype=_np.float32).reshape(1, 1, 3)
    rgb = (ct * (1 - yy) + cb * yy).astype(_np.uint8)
    rgba = _np.dstack([rgb, (m * 255).astype(_np.uint8)[..., None]])
    txt_layer = Image.fromarray(rgba, "RGBA")
    # 光晕
    if glow_color:
        gm = mask.filter(ImageFilter.GaussianBlur(16))
        glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        glow.paste(Image.new("RGBA", (tw, th), glow_color + (90,)), (px, py), gm)
        img.paste(Image.alpha_composite(img, glow))
    # 投影
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh.paste(Image.new("RGBA", (tw, th), (0, 0, 0, 110)), (px + 3, py + 4), mask)
    img.paste(Image.alpha_composite(img, sh))
    # 主字
    main = Image.new("RGBA", img.size, (0, 0, 0, 0))
    main.paste(txt_layer, (px, py), txt_layer)
    img.paste(Image.alpha_composite(img, main))
    return tw - 40


def draw_title_segs(img, x, y, segs, size, deep=True):
    """混合色标题，每段可渐变。segs=[(text, (c_top, c_bot) 或 color), ...]"""
    cx = x
    for text, col in segs:
        if isinstance(col, tuple) and len(col) == 2 and isinstance(col[0], tuple):
            w = draw_title_grad(img, cx, y, text, size, col[0], col[1],
                                glow_color=(255, 107, 53))
        else:
            c = col if isinstance(col, tuple) else (255, 255, 255)
            w = draw_title_grad(img, cx, y, text, size, c, c,
                                glow_color=(255, 107, 53))
        d = ImageDraw.Draw(img, "RGBA")
        f = font(FB, size)
        cx += d.textbbox((0, 0), text, font=f)[2] + 8
    return cx - x


def draw_hl(img, x, y, w, h):
    def fn(od):
        od.rounded_rectangle([x, y + h * 0.58, x + w, y + h], 6,
                             fill=(255, 107, 53, 97))
    return overlay(img, fn)


def draw_chip(img, x, y, text):
    d = ImageDraw.Draw(img, "RGBA")
    f = font(FB, 28)
    bb = d.textbbox((0, 0), text, font=f)
    bw = bb[2] - bb[0] + 48
    def fn(od):
        od.rounded_rectangle([x, y, x + bw, y + 56], 28,
                             fill=(255, 255, 255, 31),
                             outline=(255, 255, 255, 56), width=2)
    overlay(img, fn)
    d = ImageDraw.Draw(img, "RGBA")
    d.text((x + 24, y + 10), text, font=f, fill=(255, 255, 255, 255))
    return bw


def footer(img, left, right, deep=True):
    d = ImageDraw.Draw(img, "RGBA")
    f = font(FR, 26)
    col = (255, 255, 255, 174) if deep else (27, 33, 84, 174)
    d.text((PAD_X, H - 78), left, font=f, fill=col)
    bb = d.textbbox((0, 0), right, font=f)
    d.text((W - PAD_X - (bb[2] - bb[0]), H - 78), right, font=f, fill=col)


def draw_orbit(img, cx, cy, nodes, center="brain"):
    """封面轨道：同心环 + 发光球 + 4 节点 90° 均分 + 连线 + 标签。
    半径收紧，确保最左环线 x>1120，不压文字区。
    center：中心图标名（默认 brain；安装类封面可用 download 更具象）。"""
    import math
    d = ImageDraw.Draw(img, "RGBA")
    def rings(od):
        for r, w, col, a in [(300, 2, (255, 255, 255), 26),
                             (230, 2, (255, 255, 255), 41),
                             (170, 3, (255, 140, 90), 89)]:
            od.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col + (a,), width=w)
    overlay(img, rings)
    # 中心发光球（大脑几何图标）
    def ball(od):
        for rr, a in [(130, 35), (100, 70), (76, 120)]:
            od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=ORANGE + (a,))
        od.ellipse([cx - 60, cy - 60, cx + 60, cy + 60], fill=ORANGE + (255,))
    overlay(img, ball)
    # 顶部高光必须单独一层：同一 overlay 内半透明画在不透明图形上会被直接
    # 替换（PIL ImageDraw 不混色），导致高光变灰蓝叠影。分层合成才是真高光。
    def hi(od):
        od.ellipse([cx - 60, cy - 60, cx + 60, cy], fill=(255, 255, 255, 60))
    overlay(img, hi)
    img = ICONS[center](img, cx - 32, cy - 32, 64)
    # 4 节点 90° 均分
    d = ImageDraw.Draw(img, "RGBA")
    R = 230
    for i, (label, sub) in enumerate(nodes):
        ang = math.radians(i * 90 - 90)
        nx, ny = cx + R * math.cos(ang), cy + R * math.sin(ang)
        # 连线
        def ln(od, _nx=nx, _ny=ny):
            od.line([(cx, cy), (_nx, _ny)], fill=(255, 255, 255, 60), width=2)
        overlay(img, ln)
        img = _glow_dot(img, nx, ny, 11, ORANGE_LT)
        # 标签 chip（放在节点外侧，钳制在图形区内不越界）
        d_tmp = ImageDraw.Draw(img, "RGBA")
        f_tmp = font(FB, 28)
        bb_tmp = d_tmp.textbbox((0, 0), label, font=f_tmp)
        chip_w = bb_tmp[2] - bb_tmp[0] + 48
        lx = nx + (70 if math.cos(ang) >= 0 else -chip_w - 70)
        ly = ny - 28
        lx = max(min(lx, W - chip_w - 30), GFX_L)
        w = draw_chip(img, lx, ly, label)
    return img


# ============ 页面渲染 ============

def render(deep, page, course_name):
    img = diag_gradient(deep)
    img = add_blobs(img, deep)
    ink = (255, 255, 255) if deep else INK
    t = page["type"]
    y0 = 72
    ORG = ((255, 255, 255), (255, 176, 136))  # 橙渐变
    WHT = ((255, 255, 255), (210, 215, 235))  # 白渐变

    if t == "cover":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""))
        segs = page.get("segs") or [(page["title"], (ink, ink))]
        # 标题限宽在文字区
        draw_title_segs(img, PAD_X, y0 + 90, segs, 112, deep)
        d = ImageDraw.Draw(img, "RGBA")
        if page.get("sub"):
            draw_title_grad(img, PAD_X, y0 + 240, page["sub"], 56,
                            (255, 255, 255), (200, 205, 225),
                            glow_color=(79, 107, 255))
        if page.get("desc"):
            for j, ln in enumerate(page["desc"].split("\n")):
                d.text((PAD_X, y0 + 350 + j * 56), ln, font=font(FR, 36),
                       fill=(255, 255, 255, 200) if deep else INK + (200,))
        if page.get("chips"):
            cx = PAD_X
            cy = y0 + 500
            for ch in page["chips"]:
                w = draw_chip(img, cx, cy, ch)
                cx += w + 18
                if cx > TEXT_R:
                    break
        if page.get("visual") == "orbit":
            img = draw_orbit(img, 1470, 550, page.get("nodes", []),
                             page.get("center", "brain"))
        footer(img, page.get("foot_l", "AI 智能体实战训练营"),
               page.get("foot_r", course_name), deep)

    elif t == "hero":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""), blue=not deep)
        segs = page.get("segs") or [(page["title"], (ink, ink))]
        f = font(FB, 92)
        d = ImageDraw.Draw(img, "RGBA")
        total_w = sum(d.textbbox((0, 0), s[0], font=f)[2] + 8 for s in segs)
        draw_title_segs(img, (W - total_w) / 2, 340, segs, 92, deep)
        if page.get("sub"):
            f2 = font(FR, 38)
            bb = d.textbbox((0, 0), page["sub"], font=f2)
            d.text(((W - (bb[2] - bb[0])) / 2, 560), page["sub"], font=f2,
                   fill=(255, 255, 255, 200) if deep else INK + (200,))
        footer(img, "AI 智能体实战训练营", course_name, deep)

    elif t == "compare":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""), blue=not deep)
        segs = page.get("segs") or [(page["title"], (ink, ink))]
        draw_title_segs(img, PAD_X, y0 + 90, segs, 76, deep)
        d = ImageDraw.Draw(img, "RGBA")
        if page.get("sub"):
            d.text((PAD_X, y0 + 210), page["sub"], font=font(FR, 36),
                   fill=(255, 255, 255, 200) if deep else INK + (200,))
        for i, side in enumerate(page["sides"]):
            x0 = PAD_X + i * 880
            box = (x0, 400, x0 + 832, 920)
            def card_fn(od, _box=box):
                glass_card(od, _box, deep)
            overlay(img, card_fn)
            # 顶部渐变高光条
            def bar_fn(od, _x0=x0):
                grad_bar(od, (_x0 + 26, 400, _x0 + 806, 408))
            overlay(img, bar_fn)
            # 图形锚点
            if side.get("icon"):
                img = ICONS[side["icon"]](img, x0 + 48, 440, 84)
                ty = 550
            else:
                ty = 460
            d = ImageDraw.Draw(img, "RGBA")
            tcol = ORANGE_LT if deep else ORANGE
            d.text((x0 + 160 if side.get("icon") else x0 + 48, 460),
                   side["title"], font=font(FB, 46), fill=tcol + (255,))
            # 内容行
            y = 570
            for ln in side["lines"]:
                d.text((x0 + 76, y), ln, font=font(FR, 32),
                       fill=(255, 255, 255, 230) if deep else INK + (230,))
                y += 58
            if side.get("conclusion"):
                f3 = font(FB, 34)
                cw = d.textbbox((0, 0), side["conclusion"], font=f3)[2]
                img = draw_hl(img, x0 + 48, 810, cw + 12, 44)
                d = ImageDraw.Draw(img, "RGBA")
                d.text((x0 + 54, 812), side["conclusion"], font=f3,
                       fill=(255, 255, 255, 255) if deep else INK + (255,))
        footer(img, "AI 智能体实战训练营", course_name, deep)

    elif t == "cards":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""), blue=not deep)
        segs = page.get("segs") or [(page["title"], (ink, ink))]
        draw_title_segs(img, PAD_X, y0 + 90, segs, 76, deep)
        d = ImageDraw.Draw(img, "RGBA")
        if page.get("sub"):
            d.text((PAD_X, y0 + 210), page["sub"], font=font(FR, 36),
                   fill=(255, 255, 255, 200) if deep else INK + (200,))
        cards = page["cards"]
        n = len(cards)
        cw = (W - PAD_X * 2 - (n - 1) * 36) / n
        for i, c in enumerate(cards):
            x0 = PAD_X + i * (cw + 36)
            box = (x0, 400, x0 + cw, 920)
            def card_fn(od, _box=box):
                glass_card(od, _box, deep)
            overlay(img, card_fn)
            def bar_fn(od, _x0=x0, _cw=cw):
                grad_bar(od, (_x0 + 26, 400, _x0 + _cw - 26, 408))
            overlay(img, bar_fn)
            # 几何图标
            img = ICONS[c.get("icon", "target")](img, int(x0 + 40), 440, 76)
            d = ImageDraw.Draw(img, "RGBA")
            d.text((x0 + 40, 540), c["title"], font=font(FB, 42), fill=ink + (255,))
            y = 620
            for ln in c["lines"]:
                d.text((x0 + 40, y), ln, font=font(FR, 30),
                       fill=(255, 255, 255, 210) if deep else INK + (210,))
                y += 52
            if c.get("example"):
                d.text((x0 + 40, y + 8), "例：" + c["example"], font=font(FR, 28),
                       fill=ORANGE_LT + (255,) if deep else ORANGE + (255,))
        footer(img, "AI 智能体实战训练营", course_name, deep)

    elif t == "bignum":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""), blue=not deep)
        segs = page.get("segs") or [(page["title"], (ink, ink))]
        draw_title_segs(img, PAD_X, y0 + 90, segs, 76, deep)
        num = page["num_text"]
        d = ImageDraw.Draw(img, "RGBA")
        f5 = font(FB, 340)
        bb = d.textbbox((0, 0), num, font=f5)
        nx = (W - (bb[2] - bb[0])) / 2
        draw_title_grad(img, nx, 300, num, 340, (255, 200, 160), ORANGE,
                        glow_color=ORANGE)
        if page.get("sub"):
            f6 = font(FR, 40)
            bb2 = d.textbbox((0, 0), page["sub"], font=f6)
            d.text(((W - (bb2[2] - bb2[0])) / 2, 780), page["sub"], font=f6,
                   fill=(255, 255, 255, 210) if deep else INK + (210,))
        footer(img, "AI 智能体实战训练营", course_name, deep)

    elif t == "timeline":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""), blue=not deep)
        segs = page.get("segs") or [(page["title"], (ink, ink))]
        draw_title_segs(img, PAD_X, y0 + 90, segs, 76, deep)
        items = page["items"]
        n = len(items)
        y_line = 560
        line_col = ORANGE if deep else BLUE
        def ln0(od):
            od.line([(180, y_line), (W - 180, y_line)], fill=line_col + (255,), width=6)
        overlay(img, ln0)
        d = ImageDraw.Draw(img, "RGBA")
        for i, (lab, sub) in enumerate(items):
            x = 180 + i * (W - 360) / max(n - 1, 1)
            img = _glow_dot(img, x, y_line, 26, line_col)
            d = ImageDraw.Draw(img, "RGBA")
            d.ellipse([x - 10, y_line - 10, x + 10, y_line + 10],
                      fill=(255, 255, 255, 255))
            f7 = font(FB, 44)
            bb = d.textbbox((0, 0), lab, font=f7)
            d.text((x - (bb[2] - bb[0]) / 2, y_line - 140), lab, font=f7, fill=ink + (255,))
            f8 = font(FR, 32)
            bb2 = d.textbbox((0, 0), sub, font=f8)
            d.text((x - (bb2[2] - bb2[0]) / 2, y_line + 70), sub, font=f8,
                   fill=(255, 255, 255, 200) if deep else INK + (200,))
        footer(img, "AI 智能体实战训练营", course_name, deep)

    elif t == "steps":
        img, _ = draw_badge(img, PAD_X, y0, page.get("badge", ""), blue=not deep)
        segs = page.get("segs") or [(page["title"], (ink, ink))]
        draw_title_segs(img, PAD_X, y0 + 90, segs, 76, deep)
        steps = page["steps"]
        y = 380
        d = ImageDraw.Draw(img, "RGBA")
        for i, s in enumerate(steps):
            img = _glow_dot(img, 185, y + 37, 37, ORANGE)
            d = ImageDraw.Draw(img, "RGBA")
            num = str(i + 1)
            f9 = font(FB, 36)
            bb = d.textbbox((0, 0), num, font=f9)
            d.text((185 - (bb[2] - bb[0]) / 2, y + 12), num, font=f9,
                   fill=(255, 255, 255, 255))
            if i < len(steps) - 1:
                def cl(od, _y=y):
                    od.line([(185, _y + 74), (185, _y + 118)], fill=ORANGE + (120,), width=4)
                overlay(img, cl)
            d.text((260, y + 8), s, font=font(FB, 46), fill=ink + (255,))
            y += 128
        # 右侧锚点（配平步骤页留白，可选；不填则与旧版一致）
        # 配色铁律：深色 steps 页用橙色系图标（target/cube/bulb），浅色页用蓝色系
        # （gear/eye/book）——蓝色齿轮在深底上会糊成一片（2026-10-17 07 课教训）。
        # 220px/50% 实测：结构型图标清晰；纯色块图标（靶心/立方体）在 50% 下偏灰，
        # 可按页把 alpha 调到 0.6~0.7
        if page.get("anchor"):
            n = len(page.get("steps", []))
            size, alpha, icon = 220, 0.5, page["anchor"]
            if isinstance(icon, dict):  # {"icon": "target", "alpha": 0.65}
                alpha = icon.get("alpha", alpha)
                size = icon.get("size", size)
                icon = icon["icon"]
            ax = W - 530
            ay = int(380 + n * 128 / 2 - size / 2)
            alayer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            alayer = ICONS[icon](alayer, ax, ay, size)
            a = alayer.split()[3].point(lambda v: int(v * alpha))
            alayer.putalpha(a)
            img = Image.alpha_composite(img, alayer)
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
    (outdir / "html").mkdir(exist_ok=True)
    for i, pg in enumerate(pages, 1):
        (outdir / "html" / f"{i:02d}-{pg['type']}.html").write_text(
            "<!-- 标本级页面由 PIL 直绘，HTML 为占位源文件\n讲师备注："
            + htmllib.escape(pg.get("note", "")) + " -->\n",
            encoding="utf-8")
    print(course.name + ": " + str(len(pages)) + " 页 done")


if __name__ == "__main__":
    main()
