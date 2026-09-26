"""首发演示项目内容。

用途（产品需求 3.1 交互验收）：首次进入创建页可直接加载演示内容，避免
用户面对空白表单；也是直播演示的起点。演示文案为公开可用的示例内容，
真实行业素材（视频/图片/Logo）由产品负责人提供后替换进素材中心。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DemoContent:
    subject: str
    script: str
    search_terms: list[str] = field(default_factory=list)


DEMO_CONTENT: dict[str, DemoContent] = {
    "general": DemoContent(
        subject="小店开张，怎么让周边客户刷到你",
        script=(
            "新店开业，最怕发了几条视频却没人看。"
            "记住三个动作：先把招牌和位置说清楚，再把开业活动讲明白，"
            "最后留一个让客户到店的理由。"
            "坚持拍上两周，周边客户自然会刷到你。"
        ),
        search_terms=["开业活动", "门店推广", "短视频获客"],
    ),
    "renovation": DemoContent(
        subject="老房焕新记：30 天改造前后对比",
        script=(
            "这套二十年的旧房，采光差、收纳少、墙面老化。"
            "改造从拆改布局开始：打通客餐厅、重做水电、定制整墙收纳。"
            "三十天后，同样的面积住出了完全不同的体验。"
            "想看同款改造方案，评论区留下你的房型。"
        ),
        search_terms=["旧房改造", "装修前后对比", "装修案例"],
    ),
    "enterprise": DemoContent(
        subject="一分钟认识我们：团队、服务与承诺",
        script=(
            "我们是一家扎根本地多年的专业服务团队。"
            "从需求沟通、方案设计到交付落地，每个环节都有专人负责、"
            "进度透明可查。选择我们，就是选择省心和放心。"
            "需要了解服务详情，欢迎私信联系我们。"
        ),
        search_terms=["企业宣传", "公司介绍", "服务优势"],
    ),
    "knowledge": DemoContent(
        subject="新手最容易踩的三个坑，一次讲清",
        script=(
            "很多人刚开始都踩过这三个坑：一是准备不足就动手，"
            "二是只看价格不看匹配度，三是出了问题才补救。"
            "避开它们其实很简单：先做功课、按需选择、定期复盘。"
            "觉得有用就收藏，分享给身边需要的朋友。"
        ),
        search_terms=["知识科普", "避坑指南", "干货分享"],
    ),
}


def get_demo_content(template_id: str | None) -> DemoContent:
    """按行业模板返回演示内容；未知模板回退到通用演示。"""
    key = str(template_id or "").strip().lower()
    return DEMO_CONTENT.get(key, DEMO_CONTENT["general"])
