# -*- coding: utf-8 -*-
# 10 课 v3.2 标本级重做：沿用 v3.2 生成器（几何图标/渐变字效/封面分栏/轨道90°均分）。
# 封面中心 book（办公文档具象）；P03 步骤页用 anchor 配平右侧留白（深色页橙色系 target）。
WHT = ((255, 255, 255), (205, 210, 230))
ORG = ((255, 220, 190), (255, 107, 53))
INK = (27, 33, 84)
INKG = ((60, 70, 130), (27, 33, 84))
ORGG = ((255, 150, 100), (230, 80, 30))
COURSE = "10 · 接入办公文档"
PAGES = [
    # 01 封面：严格分栏，轨道4节点90°均分，中心 book 图标（文档）
    {"type": "cover", "dark": True, "badge": "第 10 课",
     "segs": [("接入", WHT), ("办公文档", ORG)],
     "sub": "55 分钟，会议纪要＋待办清单自动产出",
     "desc": "转写→纪要→待办，一条工作流。\n没说的别编，标待确认。",
     "chips": ["结构化纪要", "待办清单", "工作流"],
     "visual": "orbit", "center": "book",
     "nodes": [("转写", ""), ("纪要", ""), ("待办", ""), ("模板", "")],
     "foot_l": "10 · 办公文档", "foot_r": "更新免费 · 助教答疑 · 配套文档",
     "note": "开场：这节课把“转写→纪要→待办”串成工作流。示例转写稿，示例素材。"},
    # 02 工作流三段
    {"type": "hero", "dark": False, "badge": "工作流",
     "segs": [("三段", INKG), ("一次串完", ORGG)],
     "sub": "输入（转写稿）→加工（纪要）→输出（待办清单）",
     "note": "步骤 1：记住三段。目标：以后开完会，10 分钟出纪要＋待办。"},
    # 03 出纪要四步（anchor 配平右侧，target=核对，橙色系 65%）
    {"type": "steps", "dark": True, "badge": "出纪要四步",
     "segs": [("出纪要", WHT), ("四步", ORG)],
     "steps": ["粘贴转写稿", "生成四部分纪要", "提取待办清单", "核对防编造"],
     "anchor": {"icon": "target", "alpha": 0.65},
     "note": "步骤 2–5：粘贴→纪要→待办→核对。每条待办回原文找源头。"},
    # 04 对比：编 vs 待确认
    {"type": "compare", "dark": False, "badge": "红线",
     "segs": [("编", INKG), ("待确认", ORGG)],
     "sides": [
         {"icon": "robot", "title": "编造",
          "lines": ["编负责人", "编日期"],
          "conclusion": "替别人答应"},
         {"icon": "book", "title": "待确认",
          "lines": ["原文没提", "标待确认"],
          "conclusion": "不编"}],
     "note": "步骤 4–5：负责人和时间，原文里没有就标“待确认”，不编名字不编日期。"},
    # 05 纪要四部分
    {"type": "cards", "dark": True, "badge": "纪要四部分",
     "segs": [("纪要", WHT), ("四部分", ORG)],
     "cards": [
         {"icon": "book", "title": "时间地点人物", "lines": ["谁开的会"],
          "example": "基本信息"},
         {"icon": "bubble", "title": "讨论事项", "lines": ["讨论了啥"],
          "example": "过程"},
         {"icon": "target", "title": "决定事项", "lines": ["定了啥"],
          "example": "结论"},
         {"icon": "cube", "title": "待办事项", "lines": ["谁来做"],
          "example": "行动"}],
     "note": "步骤 3：整理成四部分纪要。决定事项和你圈的一样吗？"},
    # 06 大数字：10 分钟
    {"type": "bignum", "dark": False, "badge": "效率",
     "segs": [("十分钟", INKG), ("出纪要", ORGG)],
     "num_text": "10",
     "sub": "开完会，10 分钟出纪要＋待办",
     "note": "目标：模板存进技能包后，以后就是 3 步：粘贴、说指令、拿结果。"},
    # 07 三个常见坑
    {"type": "cards", "dark": True, "badge": "提前避坑",
     "segs": [("三个", WHT), ("常见坑", ORG)],
     "cards": [
         {"icon": "cube", "title": "转写稿太长", "lines": ["分段处理", "别硬塞"],
          "example": "常规操作"},
         {"icon": "robot", "title": "编出待办", "lines": ["逐条核对", "编的删掉"],
          "example": "红线习惯"},
         {"icon": "bubble", "title": "口水话多", "lines": ["去掉口头禅", "保留原意"],
          "example": "不是复读机"}],
     "note": "FAQ 预演：太长就分段；编的删掉标待确认；纪要是给人看的。"},
    # 08 对比：串起来 vs 分步
    {"type": "compare", "dark": True, "badge": "复用",
     "segs": [("串起来", WHT), ("分步", ORG)],
     "sides": [
         {"icon": "gear", "title": "串成工作流",
          "lines": ["一次出两样", "不用分两步"],
          "conclusion": "3 步拿结果"},
         {"icon": "book", "title": "分步做",
          "lines": ["先纪要", "再待办"],
          "conclusion": "10 步练手"}],
     "note": "步骤 7：新开对话，按模板一次输出纪要＋待办。步骤 8：换一份转写稿验证通用。"},
    # 09 收尾三件事
    {"type": "cards", "dark": False, "badge": "收尾",
     "segs": [("收尾", INKG), ("三件事", ORGG)],
     "cards": [
         {"icon": "book", "title": "存进技能包", "lines": ["会议纪要模板", "以后 3 步"],
          "example": "复用"},
         {"icon": "cube", "title": "导出存档", "lines": ["纪要存 md", "待办存 txt"],
          "example": "会议纪要-日期"},
         {"icon": "eye", "title": "写说明", "lines": ["5 行写清", "教给同事"],
          "example": "别人能跑"}],
     "note": "步骤 6/9/10：模板存技能包，导出存档，写 5 行工作流说明。"},
    # 10 封底
    {"type": "cover", "dark": True, "badge": "本节成品",
     "segs": [("办公", WHT), ("自动化", ORG)],
     "sub": "下一节：11 搭一个小程序工具",
     "desc": "纪要四部分齐，待办无编造，说明别人能照着跑。\n下节课，搭一个小程序工具。",
     "chips": ["会议纪要", "待办清单", "工作流说明"],
     "foot_l": "10 · 办公文档", "foot_r": "下节：11 搭一个小程序工具",
     "note": "收尾：交文件夹（转写稿＋纪要＋待办＋说明）。下节搭小程序工具。"},
]
