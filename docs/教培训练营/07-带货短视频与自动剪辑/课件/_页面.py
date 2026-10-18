# -*- coding: utf-8 -*-
# 07 课 v3.2 标本级重做：沿用 v3.2 生成器（几何图标/渐变字效/封面分栏/轨道90°均分）。
# 封面中心 eye（3 秒钩子具象）；P03 步骤页用 anchor 配平右侧留白（结构型图标 50%）。
WHT = ((255, 255, 255), (205, 210, 230))
ORG = ((255, 220, 190), (255, 107, 53))
INK = (27, 33, 84)
INKG = ((60, 70, 130), (27, 33, 84))
ORGG = ((255, 150, 100), (230, 80, 30))
COURSE = "07 · 带货短视频与自动剪辑"
PAGES = [
    # 01 封面：严格分栏，轨道4节点90°均分，中心 eye 图标（钩子）
    {"type": "cover", "dark": True, "badge": "第 07 课",
     "segs": [("带货", WHT), ("短视频", ORG)],
     "sub": "60 分钟，一条 60 秒带货短视频",
     "desc": "钩子＋卖点＋行动，自动剪辑成片。\n只讲国产，不教绕路。",
     "chips": ["60 秒脚本", "自动剪辑", "字幕＋配乐"],
     "visual": "orbit", "center": "eye",
     "nodes": [("钩子", ""), ("卖点", ""), ("行动", ""), ("剪辑", "")],
     "foot_l": "07 · 带货视频", "foot_r": "更新免费 · 助教答疑 · 配套文档",
     "note": "开场：这节课做一条 60 秒带货视频。虚构商品，只讲国内平台，不承诺效果。"},
    # 02 大数字：前 3 秒定生死
    {"type": "bignum", "dark": False, "badge": "钩子原则",
     "segs": [("前三秒", INKG), ("定生死", ORGG)],
     "num_text": "3",
     "sub": "钩子 0–3 秒，卖点 3–45 秒，行动 45–60 秒",
     "note": "60 秒结构：钩子 3 秒留人，卖点 3 个各 10 秒，行动最后 15 秒。"},
    # 03 自动剪辑四步（anchor 配平右侧，gear 结构型 50%）
    {"type": "steps", "dark": True, "badge": "自动剪辑",
     "segs": [("自动", WHT), ("剪辑四步", ORG)],
     "steps": ["导入脚本＋素材", "配字幕", "配乐调节奏", "导出成片"],
     "anchor": {"icon": "cube", "alpha": 0.65},
     "note": "步骤 6–9：导入→字幕→配乐→导出。时间轴有东西了再往下走。"},
    # 04 对比：好钩子 vs 坏钩子
    {"type": "compare", "dark": False, "badge": "钩子",
     "segs": [("好钩子", INKG), ("坏钩子", ORGG)],
     "sides": [
         {"icon": "eye", "title": "好钩子",
          "lines": ["3 秒留人", "说人话"],
          "conclusion": "打磨 3 版选最狠"},
         {"icon": "robot", "title": "坏钩子",
          "lines": ["大家好我是××", "今天给大家介绍"],
          "conclusion": "直接划走"}],
     "note": "步骤 4：钩子打磨 3 版，选最狠的一版。示例：“这件 T 恤，我穿了 30 天没洗”。"},
    # 05 字幕三要
    {"type": "cards", "dark": True, "badge": "字幕三要",
     "segs": [("字幕", WHT), ("三要", ORG)],
     "cards": [
         {"icon": "bubble", "title": "自动字幕", "lines": ["点一下生成", "全片覆盖"],
          "example": "标配"},
         {"icon": "book", "title": "改错别字", "lines": ["逐字检查", "断句别太碎"],
          "example": "读一遍"},
         {"icon": "eye", "title": "字号调大", "lines": ["手机看得清", "别挡画面"],
          "example": "预览检查"}],
     "note": "步骤 7：没有字幕的带货视频少一半完播。错别字改掉，断句别太碎。"},
    # 06 音质铁律
    {"type": "hero", "dark": False, "badge": "录音",
     "segs": [("音质", INKG), ("比画质重要", ORGG)],
     "sub": "找安静房间录，杂音大就重录",
     "note": "Q3：被子蒙头录都行。音质比画质重要，杂音大的重录。"},
    # 07 三个常见坑
    {"type": "cards", "dark": True, "badge": "提前避坑",
     "segs": [("三个", WHT), ("常见坑", ORG)],
     "cards": [
         {"icon": "bubble", "title": "不想出镜", "lines": ["图文口播也行", "详情图＋音频"],
          "example": "不依赖出镜"},
         {"icon": "robot", "title": "剪出来很丑", "lines": ["换模板", "先保钩子字幕"],
          "example": "美化是下一步"},
         {"icon": "book", "title": "60 秒讲不完", "lines": ["砍到 2 个卖点", "宁可少讲"],
          "example": "超时 10 秒完播掉一半"}],
     "note": "FAQ 预演：不出镜也能做；模板不搭就换；超时 10 秒完播掉一半。"},
    # 08 对比：做片 vs 发布
    {"type": "compare", "dark": True, "badge": "边界",
     "segs": [("做片", WHT), ("发布", ORG)],
     "sides": [
         {"icon": "eye", "title": "本节只做片",
          "lines": ["脚本＋剪辑", "60 秒成片"],
          "conclusion": "交 MP4＋脚本"},
         {"icon": "bubble", "title": "发布另学",
          "lines": ["只讲国内平台", "不承诺效果"],
          "conclusion": "不教运营"}],
     "note": "红线：只讲国内平台；不承诺“发了就爆”。发布和运营是另一门学问。"},
    # 09 自检四项
    {"type": "cards", "dark": False, "badge": "自检",
     "segs": [("自检", INKG), ("四项", ORGG)],
     "cards": [
         {"icon": "eye", "title": "钩子", "lines": ["前 3 秒留人吗"],
          "example": "能留人"},
         {"icon": "bubble", "title": "字幕", "lines": ["无错别字"],
          "example": "逐字查"},
         {"icon": "target", "title": "数据", "lines": ["文案有源头"],
          "example": "不编数据"},
         {"icon": "book", "title": "时长", "lines": ["60 秒左右"],
          "example": "别拖沓"}],
     "note": "步骤 10：4 项全过再交。钩子/字幕/数据/时长，一个一个过。"},
    # 10 封底
    {"type": "cover", "dark": True, "badge": "本节成品",
     "segs": [("六十秒", WHT), ("带货视频", ORG)],
     "sub": "下一节：08 个人知识库",
     "desc": "60 秒左右，有字幕，无错别字，文案无编造。\n下节课，个人知识库。",
     "chips": ["口播脚本", "MP4 成片", "虚构商品"],
     "foot_l": "07 · 带货视频", "foot_r": "下节：08 个人知识库",
     "note": "收尾：交 MP4＋口播脚本。下节做个人知识库。"},
]
