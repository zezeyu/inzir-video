# -*- coding: utf-8 -*-
# 13 课 v3.2 标本级重做：沿用 v3.2 生成器（几何图标/渐变字效/封面分栏/轨道90°均分）。
# 封面中心 book（故事/分镜表具象）；P03 步骤页用 anchor 配平右侧留白（深色页橙色系 cube）。
WHT = ((255, 255, 255), (205, 210, 230))
ORG = ((255, 220, 190), (255, 107, 53))
INK = (27, 33, 84)
INKG = ((60, 70, 130), (27, 33, 84))
ORGG = ((255, 150, 100), (230, 80, 30))
COURSE = "13 · 故事板短视频"
PAGES = [
    # 01 封面：严格分栏，轨道4节点90°均分，中心 book 图标（故事/分镜表）
    {"type": "cover", "dark": True, "badge": "第 13 课",
     "segs": [("故事板", WHT), ("短视频", ORG)],
     "sub": "60 分钟，一条 90 秒故事板分镜短片",
     "desc": "分镜是地图，没地图就开拍=瞎拍。\n分镜图自制或 AI 生成，标示例素材。",
     "chips": ["6 格分镜", "90 秒成片", "分镜表"],
     "visual": "orbit", "center": "book",
     "nodes": [("故事", ""), ("分镜", ""), ("画面", ""), ("旁白", "")],
     "foot_l": "13 · 故事板", "foot_r": "更新免费 · 助教答疑 · 配套文档",
     "note": "开场：这节课做 90 秒故事板短片。分镜是地图，先有地图再开拍。"},
    # 02 四件套金句
    {"type": "hero", "dark": False, "badge": "四件套",
     "segs": [("四件套", INKG), ("缺一不可", ORGG)],
     "sub": "故事（讲啥）＋分镜（几格）＋画面（长啥样）＋旁白（说啥）",
     "note": "步骤 1：看 90 秒短片数镜头。每个镜头定格：画面＋旁白对上吗？"},
    # 03 分镜四步（anchor 配平右侧，cube=分镜图，橙色系 65%）
    {"type": "steps", "dark": True, "badge": "分镜四步",
     "segs": [("分镜", WHT), ("四步", ORG)],
     "steps": ["读故事圈情节点", "拆 6 格分镜", "画分镜图", "配旁白组装"],
     "anchor": {"icon": "cube", "alpha": 0.65},
     "note": "步骤 2–7：读故事→拆 6 格→改分镜→画图→配旁白→组装。每格 15 秒。"},
    # 04 对比：有地图 vs 瞎拍
    {"type": "compare", "dark": False, "badge": "分镜",
     "segs": [("有地图", INKG), ("瞎拍", ORGG)],
     "sides": [
         {"icon": "book", "title": "有分镜",
          "lines": ["6 格地图", "按格拍"],
          "conclusion": "不瞎"},
         {"icon": "robot", "title": "没分镜",
          "lines": ["直接开拍", "想到哪拍哪"],
          "conclusion": "瞎拍"}],
     "note": "分镜是地图。没地图就开拍=瞎拍。6 格每格都要有看点。"},
    # 05 分镜三查
    {"type": "cards", "dark": True, "badge": "分镜三查",
     "segs": [("分镜", WHT), ("三查", ORG)],
     "cards": [
         {"icon": "eye", "title": "画面对吗", "lines": ["图和描述对上", "标示例素材"],
          "example": "分镜图"},
         {"icon": "bubble", "title": "旁白对吗", "lines": ["330 字", "90 秒"],
          "example": "配音"},
         {"icon": "book", "title": "分镜通吗", "lines": ["6 格连贯", "情节点在"],
          "example": "分镜表"}],
     "note": "步骤 3/5/6：6 格连起来故事通吗？图和画面描述对上吗？旁白 330 字？"},
    # 06 大数字：6 格 90 秒
    {"type": "bignum", "dark": False, "badge": "分镜标准",
     "segs": [("6格", INKG), ("90秒", ORGG)],
     "num_text": "6",
     "sub": "1 格约 15 秒，故事长就 8 格，短就 4 格",
     "note": "Q3：90 秒 6 格是参考。格数弹性，自己算 1 格 15 秒。"},
    # 07 三个常见坑
    {"type": "cards", "dark": True, "badge": "提前避坑",
     "segs": [("三个", WHT), ("常见坑", ORG)],
     "cards": [
         {"icon": "robot", "title": "没故事", "lines": ["用示例练", "改编身边事"],
          "example": "结构"},
         {"icon": "cube", "title": "图太丑", "lines": ["火柴人也行", "地图非海报"],
          "example": "看懂就行"},
         {"icon": "bubble", "title": "音画错位", "lines": ["拖音频对齐", "别偷懒"],
          "example": "基本功"}],
     "note": "FAQ 预演：故事板练的是结构不是文采；分镜图是地图不是海报。"},
    # 08 对比：07 带货 vs 13 故事
    {"type": "compare", "dark": True, "badge": "区别",
     "segs": [("卖货", WHT), ("讲故事", ORG)],
     "sides": [
         {"icon": "eye", "title": "07 带货",
          "lines": ["钩子+卖点", "卖货"],
          "conclusion": "结构不同"},
         {"icon": "book", "title": "13 故事",
          "lines": ["起承转合", "讲故事"],
          "conclusion": "方法通用"}],
     "note": "Q6：07 是卖货，13 是讲故事。结构不同，方法通用。"},
    # 09 收尾三件事
    {"type": "cards", "dark": False, "badge": "收尾",
     "segs": [("收尾", INKG), ("三件事", ORGG)],
     "cards": [
         {"icon": "cube", "title": "导出 MP4", "lines": ["1080p", "90 秒"],
          "example": "故事板-日期"},
         {"icon": "book", "title": "存分镜表", "lines": ["md", "3 行说明"],
          "example": "归档"},
         {"icon": "eye", "title": "看一遍", "lines": ["节奏顺吗", "不跳戏"],
          "example": "成片"}],
     "note": "步骤 9–10：导出 MP4，分镜表存 md，写 3 行说明。完整看一遍。"},
    # 10 封底
    {"type": "cover", "dark": True, "badge": "本节成品",
     "segs": [("故事板", WHT), ("短片", ORG)],
     "sub": "下一节：14 特效剪辑进阶",
     "desc": "故事通顺，音画对齐，分镜图标注示例素材。\n下节课，特效剪辑进阶。",
     "chips": ["分镜表", "6 张分镜图", "90 秒 MP4"],
     "foot_l": "13 · 故事板", "foot_r": "下节：14 特效剪辑进阶",
     "note": "收尾：交文件夹（分镜表＋分镜图＋MP4）。下节特效剪辑进阶。"},
]
