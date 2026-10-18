# -*- coding: utf-8 -*-
# 12 课 v3.2 标本级重做：沿用 v3.2 生成器（几何图标/渐变字效/封面分栏/轨道90°均分）。
# 封面中心 robot（数字人具象）；P03 步骤页用 anchor 配平右侧留白（深色页橙色系 cube）。
WHT = ((255, 255, 255), (205, 210, 230))
ORG = ((255, 220, 190), (255, 107, 53))
INK = (27, 33, 84)
INKG = ((60, 70, 130), (27, 33, 84))
ORGG = ((255, 150, 100), (230, 80, 30))
COURSE = "12 · 数字人智能体"
PAGES = [
    # 01 封面：严格分栏，轨道4节点90°均分，中心 robot 图标（数字人）
    {"type": "cover", "dark": True, "badge": "第 12 课",
     "segs": [("数字人", WHT), ("智能体", ORG)],
     "sub": "60 分钟，一个会说话的数字人演示视频",
     "desc": "形象＋声音＋文案，三件套。\n只用虚构形象，这是红线。",
     "chips": ["虚构形象", "口播文案", "合成视频"],
     "visual": "orbit", "center": "robot",
     "nodes": [("形象", ""), ("声音", ""), ("文案", ""), ("合成", "")],
     "foot_l": "12 · 数字人", "foot_r": "更新免费 · 助教答疑 · 配套文档",
     "note": "开场：这节课做数字人演示视频。只用虚构形象，真人形象是红线。"},
    # 02 三件套金句
    {"type": "hero", "dark": False, "badge": "三件套",
     "segs": [("三件套", INKG), ("缺一不可", ORGG)],
     "sub": "形象（长啥样）＋声音（谁说话）＋文案（说啥）",
     "note": "步骤 1：形象定第一印象，文案定有没有用。形象只用虚构的。"},
    # 03 合成四步（anchor 配平右侧，cube=成品文件，橙色系 65%）
    {"type": "steps", "dark": True, "badge": "合成四步",
     "segs": [("合成", WHT), ("四步", ORG)],
     "steps": ["选虚构形象", "写 220 字文案", "选声音", "合成检查"],
     "anchor": {"icon": "cube", "alpha": 0.65},
     "note": "步骤 2–7：选形象→写文案→选声音→合成→三查。60 秒约 220 字。"},
    # 04 对比：虚构 vs 真人
    {"type": "compare", "dark": False, "badge": "红线",
     "segs": [("虚构", INKG), ("真人", ORGG)],
     "sides": [
         {"icon": "bulb", "title": "虚构形象",
          "lines": ["AI 生成", "卡通形象"],
          "conclusion": "随便用"},
         {"icon": "robot", "title": "真人形象",
          "lines": ["你的照片", "名人"],
          "conclusion": "碰都别碰"}],
     "note": "步骤 2：检查不像任何真人，尤其不像名人。真人照片涉及肖像权。"},
    # 05 检查三样
    {"type": "cards", "dark": True, "badge": "检查三样",
     "segs": [("检查", WHT), ("三样", ORG)],
     "cards": [
         {"icon": "eye", "title": "口型", "lines": ["对得上吗", "差太多换形象"],
          "example": "三查"},
         {"icon": "bubble", "title": "声音", "lines": ["清楚吗", "有杂音吗"],
          "example": "三查"},
         {"icon": "book", "title": "文案", "lines": ["有错别字吗", "看字幕"],
          "example": "三查"}],
     "note": "步骤 7：口型、声音、文案三查。三查全过，或知道哪项是版本边界。"},
    # 06 大数字：220 字 60 秒
    {"type": "bignum", "dark": False, "badge": "文案标准",
     "segs": [("220字", INKG), ("60秒", ORGG)],
     "num_text": "220",
     "sub": "60 秒约 220 字，圈出 3 个重音词",
     "note": "步骤 3–4：数多少字，圈 3 个重音词。控制在 200–240 字。"},
    # 07 三个常见坑
    {"type": "cards", "dark": True, "badge": "提前避坑",
     "segs": [("三个", WHT), ("常见坑", ORG)],
     "cards": [
         {"icon": "robot", "title": "用自己照片", "lines": ["肖像权", "训练营不用"],
          "example": "红线"},
         {"icon": "cube", "title": "口型对不上", "lines": ["换形象", "短文案重试"],
          "example": "版本边界"},
         {"icon": "bubble", "title": "想克隆声音", "lines": ["声纹红线", "用自带声音"],
          "example": "只用虚构"}],
     "note": "FAQ 预演：真人照片不用；口型差太多换形象；声音克隆不教。"},
    # 08 对比：调一版 vs 将就
    {"type": "compare", "dark": True, "badge": "迭代",
     "segs": [("调一版", WHT), ("将就", ORG)],
     "sides": [
         {"icon": "eye", "title": "调一版",
          "lines": ["只调 1 处", "调完对比"],
          "conclusion": "第二版更好"},
         {"icon": "cube", "title": "将就用",
          "lines": ["第一版", "不调"],
          "conclusion": "够用就行"}],
     "note": "步骤 8：文案拗口改文案，声音不搭换声音。只调 1 处。"},
    # 09 收尾三件事
    {"type": "cards", "dark": False, "badge": "收尾",
     "segs": [("收尾", INKG), ("三件事", ORGG)],
     "cards": [
         {"icon": "cube", "title": "导出 MP4", "lines": ["1080p", "完整看一遍"],
          "example": "数字人-虚构-日期"},
         {"icon": "book", "title": "写说明", "lines": ["3 行", "虚构示例"],
          "example": "非真人"},
         {"icon": "eye", "title": "标 AI 生成", "lines": ["别冒充真人", "看平台规则"],
          "example": "标注"}],
     "note": "步骤 9–10：导出 MP4，写 3 行说明，注明示例演示非真人。"},
    # 10 封底
    {"type": "cover", "dark": True, "badge": "本节成品",
     "segs": [("数字人", WHT), ("演示视频", ORG)],
     "sub": "下一节：13 故事板短视频",
     "desc": "虚构形象，音画同步，有 AI 生成标注。\n下节课，故事板短视频。",
     "chips": ["MP4 演示", "使用说明", "AI 生成标注"],
     "foot_l": "12 · 数字人", "foot_r": "下节：13 故事板短视频",
     "note": "收尾：交文件夹（MP4＋说明）。下节做故事板短视频。"},
]
