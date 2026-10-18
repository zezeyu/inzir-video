# -*- coding: utf-8 -*-
# 14 课 v3.2 标本级重做：沿用 v3.2 生成器（几何图标/渐变字效/封面分栏/轨道90°均分）。
# 封面中心 eye（视觉特效具象）；P03 步骤页用 anchor 配平右侧留白（深色页橙色系 cube）。
WHT = ((255, 255, 255), (205, 210, 230))
ORG = ((255, 220, 190), (255, 107, 53))
INK = (27, 33, 84)
INKG = ((60, 70, 130), (27, 33, 84))
ORGG = ((255, 150, 100), (230, 80, 30))
COURSE = "14 · 特效剪辑进阶"
PAGES = [
    # 01 封面：严格分栏，轨道4节点90°均分，中心 eye 图标（视觉特效）
    {"type": "cover", "dark": True, "badge": "第 14 课",
     "segs": [("特效剪辑", WHT), ("进阶", ORG)],
     "sub": "60 分钟，一条 60 秒带特效的短片",
     "desc": "特效是调料，不是主菜。\n内容不行，特效越炫越尴尬。",
     "chips": ["5 处特效", "删抢戏", "观众不晕"],
     "visual": "orbit", "center": "eye",
     "nodes": [("转场", ""), ("文字", ""), ("调色", ""), ("节奏", "")],
     "foot_l": "14 · 特效", "foot_r": "更新免费 · 助教答疑 · 配套文档",
     "note": "开场：这节课给旧片加特效。记住：特效是调料，主菜是故事和节奏。"},
    # 02 调料论金句
    {"type": "hero", "dark": False, "badge": "原则",
     "segs": [("特效是调料", INKG), ("不是主菜", ORGG)],
     "sub": "内容不行，特效越炫越尴尬",
     "note": "步骤 1：特效为内容服务。定目标：给旧片加 5 处特效。"},
    # 03 加特效四步（anchor 配平右侧，cube=特效版成片，橙色系 65%）
    {"type": "steps", "dark": True, "badge": "加特效四步",
     "segs": [("加特效", WHT), ("四步", ORG)],
     "steps": ["标 5 个点位", "加 2 处转场", "加 2 处文字", "调 1 处色"],
     "anchor": {"icon": "cube", "alpha": 0.65},
     "note": "步骤 2–5：复制旧片别在原片改。转场≤0.5 秒，文字动效≤1 秒，调色强度调低。"},
    # 04 对比：调料 vs 主菜
    {"type": "compare", "dark": False, "badge": "原则",
     "segs": [("调料", INKG), ("主菜", ORGG)],
     "sides": [
         {"icon": "cube", "title": "特效调料",
          "lines": ["5 处", "为内容服务"],
          "conclusion": "别抢戏"},
         {"icon": "book", "title": "内容主菜",
          "lines": ["故事", "节奏"],
          "conclusion": "才是主菜"}],
     "note": "Q1：5 处是作业上限。调料盖过主菜，等于翻车。"},
    # 05 三类特效
    {"type": "cards", "dark": True, "badge": "三类特效",
     "segs": [("三类", WHT), ("特效", ORG)],
     "cards": [
         {"icon": "eye", "title": "转场", "lines": ["2 处", "≤0.5 秒"],
          "example": "硬切最稳"},
         {"icon": "bubble", "title": "文字", "lines": ["2 处", "动效≤1 秒"],
          "example": "大字弹出"},
         {"icon": "target", "title": "调色", "lines": ["1 处", "强度调低"],
          "example": "统一氛围"}],
     "note": "步骤 1：转场（格与格）、文字（标题动效）、调色（氛围）。硬切最稳。"},
    # 06 大数字：5 处上限
    {"type": "bignum", "dark": False, "badge": "上限",
     "segs": [("5处", INKG), ("是上限", ORGG)],
     "num_text": "5",
     "sub": "2 转场＋2 文字＋1 调色，多了就删",
     "note": "Q1：5 处是作业上限。多了=调料盖主菜。"},
    # 07 三个常见坑
    {"type": "cards", "dark": True, "badge": "提前避坑",
     "segs": [("三个", WHT), ("常见坑", ORG)],
     "cards": [
         {"icon": "robot", "title": "特效上头", "lines": ["加了 20 处", "调料盖主菜"],
          "example": "翻车"},
         {"icon": "cube", "title": "人脸发绿", "lines": ["滤镜太重", "强度调低"],
          "example": "失真返工"},
         {"icon": "bubble", "title": "观众说晕", "lines": ["特效过量", "删到不晕"],
          "example": "永远是特效的错"}],
     "note": "FAQ 预演：上头就翻车；调色失真返工；观众说晕删到不晕。"},
    # 08 对比：留 vs 删
    {"type": "compare", "dark": True, "badge": "取舍",
     "segs": [("留", WHT), ("删", ORG)],
     "sides": [
         {"icon": "eye", "title": "留",
          "lines": ["不抢戏", "为内容服务"],
          "conclusion": "留下"},
         {"icon": "cube", "title": "删",
          "lines": ["抢戏", "观众说晕"],
          "conclusion": "删掉"}],
     "note": "步骤 6–7：看 3 遍，删抢戏的。问 3 个人，不晕才算过。"},
    # 09 收尾三件事
    {"type": "cards", "dark": False, "badge": "收尾",
     "segs": [("收尾", INKG), ("三件事", ORGG)],
     "cards": [
         {"icon": "cube", "title": "导出", "lines": ["1080p", "2 个 MP4"],
          "example": "特效版-原片名"},
         {"icon": "book", "title": "写清单", "lines": ["5 处", "位置效果原因"],
          "example": "存 md"},
         {"icon": "eye", "title": "归档", "lines": ["3 个文件", "示例素材"],
          "example": "文件夹"}],
     "note": "步骤 8–10：原片＋特效版＋清单进文件夹。写一行示例素材。"},
    # 10 封底
    {"type": "cover", "dark": True, "badge": "本节成品",
     "segs": [("特效", WHT), ("短片", ORG)],
     "sub": "下一节：15 结营全案",
     "desc": "5 处特效，有删减记录，观众不晕。\n下节课，结营全案。",
     "chips": ["原片", "特效版", "特效清单"],
     "foot_l": "14 · 特效", "foot_r": "下节：15 结营全案",
     "note": "收尾：交文件夹（原片＋特效版＋清单）。下节结营全案。"},
]
