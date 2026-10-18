# -*- coding: utf-8 -*-
# 11 课 v3.2 标本级重做：沿用 v3.2 生成器（几何图标/渐变字效/封面分栏/轨道90°均分）。
# 封面中心 gear（工具具象）；P03 步骤页用 anchor 配平右侧留白（深色页橙色系 cube）。
WHT = ((255, 255, 255), (205, 210, 230))
ORG = ((255, 220, 190), (255, 107, 53))
INK = (27, 33, 84)
INKG = ((60, 70, 130), (27, 33, 84))
ORGG = ((255, 150, 100), (230, 80, 30))
COURSE = "11 · 搭一个小程序工具"
PAGES = [
    # 01 封面：严格分栏，轨道4节点90°均分，中心 gear 图标（工具）
    {"type": "cover", "dark": True, "badge": "第 11 课",
     "segs": [("搭一个", WHT), ("小程序工具", ORG)],
     "sub": "60 分钟，一个能跑的考试倒计时小工具",
     "desc": "你负责说需求、点运行、改参数。\n代码看不懂没关系，会用就行。",
     "chips": ["说需求", "点运行", "改参数"],
     "visual": "orbit", "center": "gear",
     "nodes": [("界面", ""), ("逻辑", ""), ("数据", ""), ("运行", "")],
     "foot_l": "11 · 小工具", "foot_r": "更新免费 · 助教答疑 · 配套文档",
     "note": "开场：这节课搭考试倒计时小工具。代码由智能体生成，你只管用。"},
    # 02 三件套金句
    {"type": "hero", "dark": False, "badge": "三件套",
     "segs": [("三件套", INKG), ("缺一不可", ORGG)],
     "sub": "界面（长啥样）＋逻辑（点完干啥）＋数据（记啥）",
     "note": "步骤 1：说需求时三样都要说。缺一样，它就瞎猜。"},
    # 03 做工具四步（anchor 配平右侧，cube=html 文件，橙色系 65%）
    {"type": "steps", "dark": True, "badge": "做工具四步",
     "segs": [("做工具", WHT), ("四步", ORG)],
     "steps": ["说需求（3 件套齐）", "拿代码存 html", "双击运行", "改参数测试"],
     "anchor": {"icon": "cube", "alpha": 0.65},
     "note": "步骤 3–8：说需求→拿文件→运行→改→测。保存成 countdown.html 放桌面。"},
    # 04 对比：改参数 vs 瞎改
    {"type": "compare", "dark": False, "badge": "改代码",
     "segs": [("改参数", INKG), ("别瞎改", ORGG)],
     "sides": [
         {"icon": "eye", "title": "改参数",
          "lines": ["换日期", "换标题"],
          "conclusion": "改完测试"},
         {"icon": "robot", "title": "瞎改代码",
          "lines": ["看不懂就删", "改完不测"],
          "conclusion": "别动"}],
     "note": "步骤 5–7：换日期、换标题、加鼓励语。能跑就别动，改的每个字都要测。"},
    # 05 测试三招
    {"type": "cards", "dark": True, "badge": "测试三招",
     "segs": [("测试", WHT), ("三招", ORG)],
     "cards": [
         {"icon": "cube", "title": "输过去的日期", "lines": ["显示什么", "负数或 0"],
          "example": "边界"},
         {"icon": "eye", "title": "输很远的日期", "lines": ["数字对吗"],
          "example": "边界"},
         {"icon": "bubble", "title": "不输直接点", "lines": ["报错吗", "报得明白吗"],
          "example": "边界"}],
     "note": "步骤 8：3 种情况都知道它的表现。别让它在关键时刻掉链子。"},
    # 06 大数字：一个工具一件事
    {"type": "bignum", "dark": False, "badge": "拆小",
     "segs": [("一个工具", INKG), ("只干一件事", ORGG)],
     "num_text": "1",
     "sub": "复杂的拆成 3 个小工具，比 1 个大工具靠谱",
     "note": "Q3：需求太大做不出就拆小。一个工具只干一件事。"},
    # 07 三个常见坑
    {"type": "cards", "dark": True, "badge": "提前避坑",
     "segs": [("三个", WHT), ("常见坑", ORG)],
     "cards": [
         {"icon": "robot", "title": "怕代码", "lines": ["不讲原理", "只讲怎么用"],
          "example": "会用就行"},
         {"icon": "cube", "title": "打不开", "lines": ["确认 html 后缀", "换浏览器"],
          "example": "重生成"},
         {"icon": "bubble", "title": "功能做不出", "lines": ["拆小", "一次一件事"],
          "example": "别贪多"}],
     "note": "FAQ 预演：不讲代码原理；打不开换浏览器；做不出就拆小。"},
    # 08 对比：让它写 vs 自己写
    {"type": "compare", "dark": True, "badge": "分工",
     "segs": [("让它写", WHT), ("自己写", ORG)],
     "sides": [
         {"icon": "robot", "title": "让它写",
          "lines": ["说需求", "点运行改参数"],
          "conclusion": "会用就行"},
         {"icon": "book", "title": "自己写代码",
          "lines": ["学编程", "看原理"],
          "conclusion": "不用"}],
     "note": "分工：代码是智能体写的。你负责说需求、点运行、改参数。"},
    # 09 收尾三件事
    {"type": "cards", "dark": False, "badge": "收尾",
     "segs": [("收尾", INKG), ("三件事", ORGG)],
     "cards": [
         {"icon": "cube", "title": "存档", "lines": ["html 改名", "放文件夹"],
          "example": "倒计时-名字"},
         {"icon": "book", "title": "写说明", "lines": ["3 行", "干啥怎么用改哪"],
          "example": "别人看懂"},
         {"icon": "eye", "title": "想下一个", "lines": ["1 句需求", "3 件套齐"],
          "example": "举一反三"}],
     "note": "步骤 9–10：html＋3 行说明进文件夹。再想一个工具，写 1 句合格需求。"},
    # 10 封底
    {"type": "cover", "dark": True, "badge": "本节成品",
     "segs": [("倒计时", WHT), ("小工具", ORG)],
     "sub": "下一节：12 数字人智能体",
     "desc": "能跑，3 种情况测过，说明别人能看懂。\n下节课，数字人智能体。",
     "chips": ["html 工具", "3 行说明", "测过 3 种"],
     "foot_l": "11 · 小工具", "foot_r": "下节：12 数字人智能体",
     "note": "收尾：交文件夹（html＋说明）。下节做数字人智能体。"},
]
