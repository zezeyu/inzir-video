# -*- coding: utf-8 -*-
# 15 课 v3.2 标本级重做（11 页）：沿用 v3.2 生成器（几何图标/渐变字效/封面分栏/轨道90°均分）。
# 封面中心 gear（工作流水线具象）；P03 步骤页用 anchor 配平右侧留白（深色页橙色系 cube）。
WHT = ((255, 255, 255), (205, 210, 230))
ORG = ((255, 220, 190), (255, 107, 53))
INK = (27, 33, 84)
INKG = ((60, 70, 130), (27, 33, 84))
ORGG = ((255, 150, 100), (230, 80, 30))
COURSE = "15 · 结营全案"
PAGES = [
    # 01 封面：严格分栏，轨道4节点90°均分，中心 gear 图标（工作流水线）
    {"type": "cover", "dark": True, "badge": "第 15 课",
     "segs": [("结营", WHT), ("全案", ORG)],
     "sub": "90 分钟，你自己的个人自动化工作流＋成果展示",
     "desc": "不讲新功能，只讲串法。\n工具会变，方法论不变。",
     "chips": ["工作流图", "3 分钟展示", "进阶指引"],
     "visual": "orbit", "center": "gear",
     "nodes": [("输入", ""), ("加工", ""), ("输出", ""), ("展示", "")],
     "foot_l": "15 · 结营", "foot_r": "更新免费 · 助教答疑 · 配套文档",
     "note": "开场：最后一课，不讲新功能。把 00~14 的产出串成你的流水线。"},
    # 02 串法论金句
    {"type": "hero", "dark": False, "badge": "串法",
     "segs": [("不讲新功能", INKG), ("只讲串法", ORGG)],
     "sub": "把 00~14 的产出串成一条工作流水线",
     "note": "步骤 1–2：摆出 15 件产出，找你的高频工作，选 1 件最痛的当主线。"},
    # 03 串四步（anchor 配平右侧，cube=全案成果，橙色系 65%）
    {"type": "steps", "dark": True, "badge": "串四步",
     "segs": [("串", WHT), ("四步", ORG)],
     "steps": ["摆 15 件产出", "画工作流图", "跑一遍修断点", "3 分钟展示"],
     "anchor": {"icon": "cube", "alpha": 0.65},
     "note": "步骤 1/3/5/8：摆产出→画图→跑通→展示。缺的以后补，先串有的。"},
    # 04 对比：串起来 vs 散着
    {"type": "compare", "dark": False, "badge": "串法",
     "segs": [("串起来", INKG), ("散着", ORGG)],
     "sides": [
         {"icon": "gear", "title": "串起来",
          "lines": ["输入→加工→输出", "一条流水线"],
          "conclusion": "转起来"},
         {"icon": "robot", "title": "没串",
          "lines": ["15 件散着", "各用各的"],
          "conclusion": "散"}],
     "note": "Q1：结营看的是串起来，不是全做完。先把有的串成线。"},
    # 05 工作流三框
    {"type": "cards", "dark": True, "badge": "工作流图",
     "segs": [("工作流", WHT), ("三框", ORG)],
     "cards": [
         {"icon": "cube", "title": "输入", "lines": ["转写稿？", "真实输入"],
          "example": "脱敏"},
         {"icon": "gear", "title": "加工", "lines": ["10 纪要+04 PPT", "标课号"],
          "example": "用哪课"},
         {"icon": "eye", "title": "输出", "lines": ["纪要+PPT", "计时对比"],
          "example": "快多少"}],
     "note": "步骤 3–4：画 3 个框，箭头连起来。每个框下标用第几课。串技能包+知识库。"},
    # 06 大数字：3 分钟
    {"type": "bignum", "dark": False, "badge": "展示",
     "segs": [("3分钟", INKG), ("讲清", ORGG)],
     "num_text": "3",
     "sub": "我是谁→我的痛→我的流水线→效果，掐表练 2 遍",
     "note": "步骤 8：3 页 PPT，04 课的方法。只讲痛→流水线→效果三段。"},
    # 07 三个常见坑
    {"type": "cards", "dark": True, "badge": "提前避坑",
     "segs": [("三个", WHT), ("常见坑", ORG)],
     "cards": [
         {"icon": "robot", "title": "没做全", "lines": ["缺几节", "先串有的"],
          "example": "串起来"},
         {"icon": "cube", "title": "跑一半卡住", "lines": ["修断点", "先转起来"],
          "example": "转起来比完美重要"},
         {"icon": "bubble", "title": "3 分钟讲不完", "lines": ["砍", "只讲三段"],
          "example": "3 分钟是纪律"}],
     "note": "FAQ 预演：没做全也能结营；卡住就绕过去；讲不完就砍。"},
    # 08 对比：转起来 vs 等完美
    {"type": "compare", "dark": True, "badge": "心态",
     "segs": [("转起来", WHT), ("等完美", ORG)],
     "sides": [
         {"icon": "gear", "title": "转起来",
          "lines": ["先跑通", "再优化"],
          "conclusion": "先转"},
         {"icon": "cube", "title": "等完美",
          "lines": ["修不好", "不动"],
          "conclusion": "别等"}],
     "note": "Q2：修不好就绕过去。先让流水线转起来，再优化。"},
    # 09 收尾三件事
    {"type": "cards", "dark": False, "badge": "收尾",
     "segs": [("收尾", INKG), ("三件事", ORGG)],
     "cards": [
         {"icon": "cube", "title": "工作流图", "lines": ["3 个框", "标课号"],
          "example": "输入→输出"},
         {"icon": "book", "title": "写说明", "lines": ["5 分钟教会", "配图"],
          "example": "同事能跑"},
         {"icon": "eye", "title": "展示", "lines": ["3 分钟", "收 3 条反馈"],
          "example": "记 1 个改点"}],
     "note": "步骤 7/9：写说明配工作流图。展示完收 3 条反馈，记 1 个要改的点。"},
    # 10 进阶指引（深色 hero）
    {"type": "hero", "dark": True, "badge": "下一步",
     "segs": [("工具会变", WHT), ("方法论不变", ORG)],
     "sub": "想深→学提示词工程，想广→试新工具，想专→把流水线做到极致",
     "note": "步骤 10：选 1 个方向，写 1 句计划。进阶指引只给方向，不推销。"},
    # 11 封底（结营，无下节预告）
    {"type": "cover", "dark": True, "badge": "结营",
     "segs": [("你的", WHT), ("流水线", ORG)],
     "sub": "工具会变，方法论不变",
     "desc": "15 件产出，一条流水线。\n有问题随时问，别自己憋。",
     "chips": ["工作流图", "说明文档", "展示 PPT"],
     "foot_l": "15 · 结营", "foot_r": "助教答疑 · 文档更新 · 配套文档",
     "note": "收尾：交文件夹（工作流图＋说明＋PPT）。结营快乐，流水线转起来。"},
]
