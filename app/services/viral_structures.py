"""爆款结构库（P1）：人工拆解的同行爆款结构规律，生成时抽一条做参照。

设计边界（见 docs/RESEARCH_copy_and_templates_20261006.md）：
- 库里存的是**结构规律**（钩子手法 + 骨架 + 演示例句），不是可抄的原文。
  例句只演示「这种结构落地长什么样」，提示词里明确要求换成用户店铺的
  内容——规避洗稿与版权风险。
- 条目按行业归档，行业 ID 与 industry_inference 的模板 ID 对齐
  （general / renovation / knowledge / enterprise），额外用关键词匹配
  兜底（餐饮、美业等不在模板 ID 里的行业走关键词）。
- 生成时只抽一条注入，避免提示词膨胀和结构打架；用户粘贴了「追爆款」
  参照时跳过本库（参照优先级更高）。
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class ViralStructure:
    id: str
    hook_name: str  # 对齐 llm.SCRIPT_HOOK_STYLES 的钩子名（「：」前的部分）
    skeleton: str  # 结构骨架（一句话讲清每一段做什么）
    example: str  # 演示例句：只演示手法，不提供可抄内容
    industries: tuple[str, ...] = ()  # industry 模板 ID；空 = 通用
    keywords: tuple[str, ...] = ()  # 行业关键词兜底匹配


# ---------------------------------------------------------------------------
# 结构条目。例句均为人工编写的「手法演示」，禁止照抄真实账号文案。
# ---------------------------------------------------------------------------
VIRAL_STRUCTURES: tuple[ViralStructure, ...] = (
    # ---- 通用（任意行业可用） ----
    ViralStructure(
        id="general-price-anchor",
        industries=("general",),
        hook_name="价格冲击式",
        skeleton="第一句甩最有冲击力的数字 → 一句话点明这个数字买到什么 → 讲一个"
        "大家平时被坑的对比 → 报保障 → 让观众评论区问价",
        example="（演示）「九块九，全包。你没听错——之前我在别家光上门费就花了八十。」",
    ),
    ViralStructure(
        id="general-question-open",
        industries=("general",),
        hook_name="提问式",
        skeleton="开头抛观众最关心的问题 → 先给一个反直觉的短答案 → 展开讲两个"
        "原因 → 结尾把问题抛回评论区",
        example="（演示）「装修到底先选风格还是先定预算？我劝你先定预算，这是我踩了三次坑才懂的。」",
    ),
    ViralStructure(
        id="general-mistake-contrast",
        industries=("general",),
        hook_name="反差式",
        skeleton="第一句点破大家常踩的坑 → 紧接着亮正确做法 → 用「为什么」解释 → "
        "给一个可复制的判断标准",
        example="（演示）「别再直接把原图发打印店了，先做这一步，能省一半钱。」",
    ),
    ViralStructure(
        id="general-scene-drop",
        industries=("general",),
        hook_name="场景代入式",
        skeleton="把观众放进一个具体时刻（时间+地点+动作）→ 点出那个时刻的糟心事 → "
        "给出这家店的解法 → 行动引导",
        example="（演示）「周五晚上八点，你站在店门口，前面还有二十桌。其实你可以不排。」",
    ),
    ViralStructure(
        id="general-suspense-half",
        industries=("general",),
        hook_name="悬念式",
        skeleton="先给一个反常识的半截结论 → 「但大多数人不知道的是」接第二层信息 → "
        "落到具体做法 → 收尾引导",
        example="（演示）「这家店我劝你别急着去，因为去之前少做一步，等于白跑。」",
    ),
    ViralStructure(
        id="general-before-after",
        industries=("general",),
        hook_name="反差式",
        skeleton="「之前…现在…」的前后对比开场 → 用具体细节讲改变过程 → 点出关键"
        "一步是谁帮的 → 引导观众",
        example="（演示）「三个月前这间铺子月亏两万，上个月它开始排队——中间就改了一件事。」",
    ),
    ViralStructure(
        id="general-insider-secret",
        industries=("general",),
        hook_name="悬念式",
        skeleton="以「干了 X 年，我只说一次」的口吻开场 → 讲一个行业内才知道的细节 → "
        "教观众怎么避坑 → 顺带给出自己店的解法",
        example="（演示）「干这行八年，今天说个同行不爱听的大实话。」",
    ),
    ViralStructure(
        id="general-three-reasons",
        industries=("general",),
        hook_name="提问式",
        skeleton="抛问题 → 「就三个原因」的清单式展开（每条带具体例子）→ 最后一条"
        "留最狠的 → 引导",
        example="（演示）「为什么你家孩子学不会？我看了上百个案例，就三个原因。」",
    ),
    # ---- 装修 / 家装（renovation） ----
    ViralStructure(
        id="renovation-budget-trap",
        industries=("renovation",),
        keywords=("装修", "家装", "翻新", "旧房"),
        hook_name="价格冲击式",
        skeleton="第一句报「同样户型，别人花 X 你可能花 2X」→ 拆报价单里最容易加钱的"
        "三项 → 教一个核对动作 → 引导私信看报价",
        example="（演示）「同样 89 平，有人花 12 万，有人花 21 万——差的不是材料，是这三行报价。」",
    ),
    ViralStructure(
        id="renovation-site-story",
        industries=("renovation",),
        keywords=("工地", "施工", "巡检"),
        hook_name="场景代入式",
        skeleton="还原一个工地现场的细节瞬间 → 指出普通人看不出的毛病 → 讲规范的"
        "做法长什么样 → 落到「我们每一步都这样查」",
        example="（演示）「蹲下来看这根水管，90% 的业主都会漏掉这个细节。」",
    ),
    ViralStructure(
        id="renovation-order-steps",
        industries=("renovation",),
        keywords=("装修", "工序", "流程"),
        hook_name="反差式",
        skeleton="点破「工序做反了全白费」→ 按顺序报关键工序 → 每步一句为什么 → "
        "结尾给一张「照着排」的顺序清单引导",
        example="（演示）「先装门还是先刷漆？装反了，返工的钱够再买一扇门。」",
    ),
    # ---- 知识 / 教育培训（knowledge） ----
    ViralStructure(
        id="knowledge-parent-pain",
        industries=("knowledge",),
        keywords=("孩子", "家长", "成绩", "辅导"),
        hook_name="场景代入式",
        skeleton="还原家长辅导作业崩溃的瞬间 → 共情一句 → 给一个马上能用的小方法 → "
        "用学生真实变化收尾 → 引导咨询",
        example="（演示）「晚上十点，第三次讲同一道题，你声音已经压不住了。」",
    ),
    ViralStructure(
        id="knowledge-myth-bust",
        industries=("knowledge",),
        keywords=("培训", "课程", "学习", "机构"),
        hook_name="反差式",
        skeleton="点破一个家长普遍信的错误说法 → 讲背后真正起作用的机制 → 教一个"
        "识别好课/好老师标准 → 引导",
        example="（演示）「「多刷题就能提分」这句话，害了大多数中等生。」",
    ),
    ViralStructure(
        id="knowledge-case-reveal",
        industries=("knowledge",),
        keywords=("学员", "案例", "提升"),
        hook_name="悬念式",
        skeleton="「这个学生刚来的时候…」半截案例开场 → 卖关子 → 讲转折点做对了什么 → "
        "报结果数字 → 引导体验",
        example="（演示）「这孩子刚来的时候，卷子只写选择题——三个月后他主动要加课。」",
    ),
    # ---- 企业服务 / 物流托运（enterprise） ----
    ViralStructure(
        id="enterprise-price-lines",
        industries=("enterprise",),
        keywords=("托运", "物流", "运输", "专线"),
        hook_name="价格冲击式",
        skeleton="第一句直接报最有冲击力的线路价 → 紧跟两条真实线路报价（城市+价格）→ "
        "点一句时效或保障 → 「想查你那条线，评论区打出来」",
        example="（演示）「三亚到广州，八百。这价格很多同行都不敢报。」",
    ),
    ViralStructure(
        id="enterprise-scenario-pain",
        industries=("enterprise",),
        keywords=("托运", "退货", "异地", "搬家"),
        hook_name="场景代入式",
        skeleton="还原一个「车/货必须异地出现」的具体时刻 → 点出自己开过去的隐性成本 "
        "（时间+路费+精力）→ 一句「其实可以人不到场」→ 引导询价",
        example="（演示）「人在深圳，车在三亚，下周三亚要用车——你飞过去开？」",
    ),
    ViralStructure(
        id="enterprise-trust-guarantee",
        industries=("enterprise",),
        keywords=("保障", "保险", "公司", "企业"),
        hook_name="提问式",
        skeleton="抛「怎么保证不出事」的疑虑 → 讲三个看得见的保障动作（不是形容词）→ "
        "报一个真实处理过的案例 → 引导",
        example="（演示）「把车交给陌生人运两千公里，你第一反应是不是怕磕了？」",
    ),
    # ---- 餐饮（关键词归档） ----
    ViralStructure(
        id="food-queue-proof",
        keywords=("餐厅", "饭店", "餐饮", "火锅", "烧烤", "奶茶", "店"),
        hook_name="反差式",
        skeleton="「这条街最不起眼的门面，晚上七点要排队」开场 → 讲一个招牌菜的具体"
        "细节（做法/食材）→ 报价格 → 引导到店",
        example="（演示）「这店我路过了三年没进去，上周进去一次，现在天天想着那口锅。」",
    ),
    ViralStructure(
        id="food-dish-closeup",
        keywords=("招牌", "菜品", "美食", "好吃"),
        hook_name="场景代入式",
        skeleton="用五感描述一个吃招牌菜的瞬间 → 讲这道菜凭什么（食材/工序细节）→ "
        "报价格 → 「来的时候说看过这条视频」引导",
        example="（演示）「先别急着咽——这口汤在嘴里多含两秒，你能喝出三种鲜。」",
    ),
    # ---- 美业 / 健康（关键词归档） ----
    ViralStructure(
        id="beauty-mistake-warn",
        keywords=("美发", "美容", "皮肤", "美甲", "养生", "按摩"),
        hook_name="反差式",
        skeleton="点破一个大家都在做的伤害动作 → 讲正确的判断方法 → 展示店里怎么做的"
        "细节 → 引导到店检测/体验",
        example="（演示）「洗完脸拿毛巾使劲擦的姐妹，你的角质层在替你扛这一切。」",
    ),
    ViralStructure(
        id="beauty-change-reveal",
        keywords=("变美", "理发", "烫发", "护肤", "瘦"),
        hook_name="悬念式",
        skeleton="「她进店的时候说随便剪剪」半截开场 → 卖关子讲脸型判断逻辑 → 改造后"
        "的一句反差描写 → 引导预约",
        example="（演示）「她说「随便剪剪」，我看了一眼她的发际线，没敢随便。」",
    ),
    # ---- 零售 / 门店（关键词归档） ----
    ViralStructure(
        id="retail-deal-tease",
        keywords=("门店", "超市", "便利店", "服装", "家具", "建材", "优惠", "活动"),
        hook_name="价格冲击式",
        skeleton="第一句报活动里最狠的一件（原价→现价）→ 只挑 2~3 件讲透 → 报活动"
        "截止时间 → 引导到店/评论区",
        example="（演示）「原价三百九的外套，今天一百二——但我只推你拿这三样。」",
    ),
    ViralStructure(
        id="retail-selection-logic",
        keywords=("选购", "怎么挑", "测评", "对比"),
        hook_name="提问式",
        skeleton="抛「到底怎么挑」的问题 → 给一个外行不知道的挑选标准 → 用店里真实"
        "商品演示一遍 → 引导",
        example="（演示）「买床垫别先躺，先掀开看这一层——九成的人第一步就错了。」",
    ),
    # ---- 通用兜底（行业没匹配到时也能抽到好结构） ----
    ViralStructure(
        id="general-customer-voice",
        industries=("general",),
        hook_name="场景代入式",
        skeleton="转述一位真实顾客的原话开场（一句话）→ 讲他之前的问题 → 讲这次怎么"
        "解决的 → 一句「下个就是你」引导",
        example="（演示）「「早知道有你们，我上个月那冤枉钱就不用花了。」这是一个客户昨天说的。」",
    ),
)


def pick_structure(
    industry_template_id: str = "",
    *,
    extra_text: str = "",
    exclude_hook_names: tuple[str, ...] | list[str] = (),
    rng: random.Random | None = None,
) -> ViralStructure | None:
    """按行业抽一条爆款结构。

    匹配优先级：行业模板 ID > 关键词（extra_text 里扫到）> 通用条目。
    ``exclude_hook_names`` 排除这家店最近用过的钩子手法对应的结构（历史
    去重）；过滤后为空时退回原池——去重失败不阻断生成。
    全库为空时返回 None（调用方应视为「不注入」而不是报错）。
    """
    if not VIRAL_STRUCTURES:
        return None
    rng = rng or random
    template_id = str(industry_template_id or "").strip().lower()

    pool = [s for s in VIRAL_STRUCTURES if template_id and template_id in s.industries]
    if not pool:
        text = str(extra_text or "")
        pool = [
            s
            for s in VIRAL_STRUCTURES
            if s.keywords and any(kw in text for kw in s.keywords)
        ]
    if not pool:
        # 通用兜底池：行业不认识、关键词也没命中时，给「通用」标记的结构，
        # 而不是掉进全库随机——否则未知行业会随机抽到装修/餐饮等行业结构，
        # 文案结构跟行业错位，且这一步是 1/N 概率的随机测试炸弹。
        pool = [s for s in VIRAL_STRUCTURES if "general" in s.industries]
    if not pool:
        pool = list(VIRAL_STRUCTURES)

    excluded = {str(name).strip() for name in exclude_hook_names if str(name).strip()}
    if excluded:
        filtered = [s for s in pool if s.hook_name not in excluded]
        if filtered:
            pool = filtered
    return rng.choice(pool)


def format_structure_reference(structure: ViralStructure) -> str:
    """把结构条目格式化为注入提示词的参照段。

    例句标注「只演示手法」，与追爆款同一套合规边界：学结构，不抄内容。
    """
    return (
        f"# 爆款结构参照（只学结构，不抄内容）：\n"
        f"- 开头钩子手法：{structure.hook_name}\n"
        f"- 结构骨架：{structure.skeleton}\n"
        f"- 手法演示（禁止照抄，全部换成视频主题这家店的内容）：{structure.example}\n"
        f"\n"
        f"参照要求：按上面的结构骨架写，节奏照着走；演示例句只展示这种结构"
        f"「长什么样」，句子里的事实、数字、店铺信息必须全部替换成视频主题"
        f"这家店的。"
    )
