# -*- coding: utf-8 -*-
# 04 课 v3.2 标本级重做：沿用 v3.2 生成器（几何图标/渐变字效/封面分栏/轨道90°均分）。
# 封面中心 book（文档具象）；P05 步骤页用 anchor 配平右侧留白。
WHT = ((255, 255, 255), (205, 210, 230))
ORG = ((255, 220, 190), (255, 107, 53))
INK = (27, 33, 84)
INKG = ((60, 70, 130), (27, 33, 84))
ORGG = ((255, 150, 100), (230, 80, 30))
COURSE = "04 · 一键生成可编辑 PPT"
PAGES = [
    # 01 封面：严格分栏，轨道4节点90°均分，中心 book 图标
    {"type": "cover", "dark": True, "badge": "第 04 课",
     "segs": [("一键生成", WHT), ("可编辑PPT", ORG)],
     "sub": "60 分钟，10 页汇报 PPT",
     "desc": "先出大纲，再一键生成，改成你的话。\n今天交一份 10 页可编辑 PPT。",
     "chips": ["10 页大纲", "可编辑", "你的数字"],
     "visual": "orbit", "center": "book",
     "nodes": [("列大纲", ""), ("一键生成", ""), ("改文字", ""), ("调排版", "")],
     "foot_l": "04 · PPT", "foot_r": "更新免费 · 助教答疑 · 配套文档",
     "note": "开场：这节课做一份能改的 PPT。顺序只有一条：先大纲，后 PPT。"},
    # 02 关键顺序
    {"type": "hero", "dark": False, "badge": "关键顺序",
     "segs": [("先大纲", INKG), ("后 PPT", ORGG)],
     "sub": "不直接出 PPT，大纲先过你点头",
     "note": "大纲是草稿：哪页多余、哪页缺东西，直接跟它说，改到页页有用。"},
    # 03 四个关键动作
    {"type": "cards", "dark": True, "badge": "四个动作",
     "segs": [("四个", WHT), ("关键动作", ORG)],
     "cards": [
         {"icon": "book", "title": "列大纲", "lines": ["10 页标题＋要点", "任务模式"],
          "example": "素材粘贴进去"},
         {"icon": "gear", "title": "一键生成", "lines": ["风格简洁商务", "等 1–3 分钟"],
          "example": "下载 pptx"},
         {"icon": "bubble", "title": "改文字", "lines": ["套话换数字", "重点改首尾"],
          "example": "圈出正确的废话"},
         {"icon": "eye", "title": "调排版", "lines": ["统一字号配色", "不超 3 种颜色"],
          "example": "浏览视图看一套"}],
     "note": "四个动作环环相扣：大纲→生成→改文字→调排版，跳过任何一步都会返工。"},
    # 04 对比：套话 vs 你的话
    {"type": "compare", "dark": False, "badge": "改文字",
     "segs": [("套话", INKG), ("你的话", ORGG)],
     "sides": [
         {"icon": "robot", "title": "AI 套话",
          "lines": ["取得了显著成效", "正确的废话"],
          "conclusion": "圈出来"},
         {"icon": "book", "title": "你的话",
          "lines": ["本月退货 12 单", "环比降 20%"],
          "conclusion": "换上去"}],
     "note": "Q2：AI 的套话来自你的笼统。数字越具体，它越不敢套话。"},
    # 05 五步流程（anchor 配平右侧）
    {"type": "steps", "dark": True, "badge": "五步流程",
     "segs": [("五步", WHT), ("出 PPT", ORG)],
     "steps": ["备素材想听众", "列 10 页大纲", "一键生成下载", "改文字换图", "调排版导出"],
     "anchor": "book",
     "note": "五步一次走完：备素材→列大纲→生成→改→导出。每步都有“怎么算做对了”。"},
    # 06 大数字：1 分钟 1 页
    {"type": "bignum", "dark": False, "badge": "页数口诀",
     "segs": [("一分钟", INKG), ("讲一页", ORGG)],
     "num_text": "1",
     "sub": "5 分钟汇报就别做 10 页，压缩到 6 页",
     "note": "Q6：页数和时长匹配。1 分钟讲 1 页，5 分钟→6 页，保留核心数字。"},
    # 07 三个常见坑
    {"type": "cards", "dark": True, "badge": "提前避坑",
     "segs": [("三个", WHT), ("常见坑", ORG)],
     "cards": [
         {"icon": "bubble", "title": "页数不够", "lines": ["只生成 5 页", "指令没说死"],
          "example": "明确说“10 页”"},
         {"icon": "robot", "title": "全是套话", "lines": ["每页显著成效", "没给数字"],
          "example": "把数字喂给它"},
         {"icon": "cube", "title": "占位图丑", "lines": ["AI 配图边界", "不能直接用"],
          "example": "右键替换"}],
     "note": "FAQ 预演：页数不够→说死页数；套话→喂数字；占位图→自己换。"},
    # 08 对比：原文件 vs 终版
    {"type": "compare", "dark": True, "badge": "导出",
     "segs": [("原文件", WHT), ("终版", ORG)],
     "sides": [
         {"icon": "book", "title": "PPTX 原文件",
          "lines": ["留着以后改", "每页可编辑"],
          "conclusion": "自己留"},
         {"icon": "download", "title": "PDF 终版",
          "lines": ["发给别人看", "字体不乱码"],
          "conclusion": "发出去"}],
     "note": "步骤 10：PPTX 原文件自己留着改，另存 PDF 发给别人。文件名：汇报-名字-日期。"},
    # 09 自检四项
    {"type": "cards", "dark": False, "badge": "上台前检查",
     "segs": [("自检", INKG), ("四项", ORGG)],
     "cards": [
         {"icon": "eye", "title": "错别字", "lines": ["通读一遍"],
          "example": "重点看标题"},
         {"icon": "target", "title": "数字", "lines": ["和示例数据对"],
          "example": "12 单/20% 别写错"},
         {"icon": "book", "title": "页码", "lines": ["首封面尾谢谢"],
          "example": "第 1 页是封面"},
         {"icon": "bubble", "title": "放映", "lines": ["动画别太花", "F5 走一遍"],
          "example": "按 F5 看"}],
     "note": "步骤 9：错别字、数字、页码、放映，4 项全过再交。"},
    # 10 封底
    {"type": "cover", "dark": True, "badge": "本节成品",
     "segs": [("十页", WHT), ("PPT", ORG)],
     "sub": "下一节：05 数据整理与分析",
     "desc": "10 页可编辑，无乱码，数字与示例一致。\n下节课，数据整理与分析。",
     "chips": ["10 页 PPT", "改法说明", "数字一致"],
     "foot_l": "04 · PPT", "foot_r": "下节：05 数据整理与分析",
     "note": "收尾：交 10 页 pptx＋1 页改法说明。下节做数据整理。"},
]
