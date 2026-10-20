"""AI 画面创作类型：从创作 skill 提炼的可执行导演规则。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CreativeMode:
    id: str
    name: str
    description: str
    skill_source: str
    style_pack_id: str
    direction: str
    shot_prompt: str


MODES = {
    mode.id: mode for mode in (
        CreativeMode(
            "smart", "智能渲染", "根据内容自动安排镜头", "general-video",
            "docu",
            "按主题和每句文案选择恰当的主体、动作和景别；相邻镜头有变化，"
            "只保留一条清楚的叙事主线，画面须能兑现口播。",
            "clear subject and action, varied shot size, visual proof of the spoken line",
        ),
        CreativeMode(
            "advertising", "广告宣传", "突出商品或服务的具体价值", "product-launch-video",
            "bright",
            "从具体需求或问题开场，尽早展示商品或服务；镜头按价值、动作证据、"
            "可见结果推进。无商家档案事实时不编品牌、价格、效果或真实客户证言。",
            "commercial product or service demonstration, visible action and result, no invented claims",
        ),
        CreativeMode(
            "story", "剧情短片", "用连续动作讲清一个小故事", "ai-video-story-production",
            "cinematic",
            "每镜服务一个因果事件；同一人物、服装、地点和物品在镜间保持连续。"
            "从冲突到动作再到结果，不凭空增加人物或改写锁定的台词。",
            "causal story beat, recurring character and location continuity, action leads to visible consequence",
        ),
        CreativeMode(
            "product_demo", "商品演示", "用动作和细节呈现卖点", "viral-short-video-commerce",
            "clean",
            "每个卖点安排可见的使用动作、细节或结果；先显示商品与真实场景，"
            "再展示动作和完成态。不得编造测试数据、功效或用户评价。",
            "product in use, concrete hand action, detail close-up and completed result, no fabricated proof",
        ),
    )
}

DEFAULT_MODE_ID = "smart"


def get_mode(mode_id: str | None) -> CreativeMode:
    return MODES.get(str(mode_id or "").strip(), MODES[DEFAULT_MODE_ID])
