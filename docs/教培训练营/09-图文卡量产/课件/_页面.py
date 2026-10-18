# -*- coding: utf-8 -*-
# 09 课 v3.2 标本级重做：沿用 v3.2 生成器（几何图标/渐变字效/封面分栏/轨道90°均分）。
# 封面中心 gear（量产具象）；P03 浅色步骤页用 gear 锚点（蓝色系，浅底清晰）。
WHT = ((255, 255, 255), (205, 210, 230))
ORG = ((255, 220, 190), (255, 107, 53))
INK = (27, 33, 84)
INKG = ((60, 70, 130), (27, 33, 84))
ORGG = ((255, 150, 100), (230, 80, 30))
COURSE = "09 · 图文卡量产"
PAGES = [
    # 01 封面：严格分栏，轨道4节点90°均分，中心 gear 图标（量产）
    {"type": "cover", "dark": True, "badge": "第 09 课",
     "segs": [("图文卡", WHT), ("量产", ORG)],
     "sub": "55 分钟，一组 5 张图文卡＋配套文案",
     "desc": "先定样板，再批量复制。\n文案禁违规话术，数据不编造。",
     "chips": ["5 张图文卡", "统一模板", "红线检查"],
     "visual": "orbit", "center": "gear",
     "nodes": [("样板", ""), ("文案", ""), ("批量", ""), ("检查", "")],
     "foot_l": "09 · 图文卡", "foot_r": "更新免费 · 助教答疑 · 配套文档",
     "note": "开场：这节课批量做 5 张图文卡。示例主题“开学季收纳”，示例素材。"},
    # 02 三要素金句
    {"type": "hero", "dark": False, "badge": "三要素",
     "segs": [("三要素", INKG), ("缺一不可", ORGG)],
     "sub": "图＋标题＋正文：图抓眼、标题留人、正文给干货",
     "note": "步骤 1：看 3 张图文卡，指出哪是图、哪是标题、哪是正文。"},
    # 03 量产四步（浅色页，gear 锚点蓝色系 50%）
    {"type": "steps", "dark": False, "badge": "量产四步",
     "segs": [("量产", INKG), ("四步", ORGG)],
     "steps": ["定 1 张样板", "批量出 5 份文案", "复制模板做 5 张", "三查再导出"],
     "anchor": "gear",
     "note": "步骤 3–8：先定样板，模板定死再批量。模具定了，批量才像。"},
    # 04 对比：违规 vs 合规
    {"type": "compare", "dark": True, "badge": "红线",
     "segs": [("违规", WHT), ("合规", ORG)],
     "sides": [
         {"icon": "robot", "title": "违规话术",
          "lines": ["私信我", "限时限量"],
          "conclusion": "见一个改一个"},
         {"icon": "book", "title": "合规文案",
          "lines": ["不写违规词", "不编数据"],
          "conclusion": "红线检查"}],
     "note": "步骤 5：搜违规词，有就删；每个数字回主题说明找源头。"},
    # 05 模板三定
    {"type": "cards", "dark": False, "badge": "模板三定",
     "segs": [("模板", INKG), ("三定", ORGG)],
     "cards": [
         {"icon": "book", "title": "定版式", "lines": ["竖版标题上", "图中文案下"],
          "example": "示例模板"},
         {"icon": "eye", "title": "定配色", "lines": ["不超 3 种", "字体两种"],
          "example": "标题正文各一"},
         {"icon": "cube", "title": "定样板", "lines": ["先做 1 张", "顺眼再批量"],
          "example": "模板定死"}],
     "note": "步骤 3：定模板三件（版式/配色/字体），先做 1 张样板。"},
    # 06 大数字：5 张一组
    {"type": "bignum", "dark": False, "badge": "一组标准",
     "segs": [("五张", INKG), ("一组", ORGG)],
     "num_text": "5",
     "sub": "5 张风格统一，5 份文案无违规无编造",
     "note": "成品标准：5 张 PNG＋1 个文案 txt，风格像一套。"},
    # 07 三个常见坑
    {"type": "cards", "dark": True, "badge": "提前避坑",
     "segs": [("三个", WHT), ("常见坑", ORG)],
     "cards": [
         {"icon": "bubble", "title": "写违规话术", "lines": ["指令里加禁令", "出来再查"],
          "example": "红线"},
         {"icon": "robot", "title": "风格跑偏", "lines": ["回去定样板", "模板是模具"],
          "example": "模具定了才像"},
         {"icon": "cube", "title": "想扒图", "lines": ["自制或 AI 生成", "不扒"],
          "example": "确认版权"}],
     "note": "FAQ 预演：违规词是红线；风格跑偏回去定样板；图不扒。"},
    # 08 对比：先 1 张 vs 再 5 张
    {"type": "compare", "dark": False, "badge": "批量",
     "segs": [("先1张", INKG), ("再5张", ORGG)],
     "sides": [
         {"icon": "eye", "title": "第 1 张",
          "lines": ["套模板", "检查字图配吗"],
          "conclusion": "样板"},
         {"icon": "cube", "title": "剩下 4 张",
          "lines": ["复制模板", "对照样板看"],
          "conclusion": "批量"}],
     "note": "步骤 6–7：第 1 张是样板，剩下 4 张复制模板逐张换文案和图。"},
    # 09 导出三件
    {"type": "cards", "dark": True, "badge": "导出归档",
     "segs": [("导出", WHT), ("归档", ORG)],
     "cards": [
         {"icon": "cube", "title": "5 张 PNG", "lines": ["中文命名", "图文卡 01–05"],
          "example": "清晰"},
         {"icon": "book", "title": "文案 txt", "lines": ["5 份放一起"],
          "example": "另存一份"},
         {"icon": "eye", "title": "归档", "lines": ["7 个文件", "写示例素材"],
          "example": "文件夹"}],
     "note": "步骤 9–10：导出 PNG＋文案 txt，7 个文件进文件夹。"},
    # 10 封底
    {"type": "cover", "dark": True, "badge": "本节成品",
     "segs": [("五张", WHT), ("图文卡", ORG)],
     "sub": "下一节：10 接入办公文档",
     "desc": "5 张风格统一，文案无违规无编造。\n下节课，接入办公文档。",
     "chips": ["5 张图文卡", "文案 txt", "统一模板"],
     "foot_l": "09 · 图文卡", "foot_r": "下节：10 接入办公文档",
     "note": "收尾：交文件夹（5 张卡＋文案 txt）。下节接入办公文档。"},
]
