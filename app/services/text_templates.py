"""文字模板引擎：背景形状 + 配色 + 字效 + 入场特效（对标剪映"文字模板"）。

每个模板 = 字体 + 背景形状 + 渐变配色 + 描边字效 + 装饰件 + 入场动画。
AI 自动匹配按文案类型挑模板；用户也可手动指定。
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class TextTemplate:
    id: str
    name_key: str
    font: str          # resource/fonts 下的字体文件名
    banner: str        # 背景形状：slant_bar / capsule / glow_box / outline / ink
    bg_start: str      # 背景渐变起色
    bg_end: str        # 背景渐变止色
    text_color: str
    stroke_color: str
    stroke_width: float
    accent: str        # 装饰件颜色（星星/边角）
    decorations: tuple = ("star",)
    animation: str = "slide_in"  # slide_in / pop_in / bounce_in / wipe_in


TEXT_TEMPLATES: dict[str, TextTemplate] = {
    "hot_red": TextTemplate(
        # 爆款红条：报价/促销的招牌款（对照参考片）
        id="hot_red",
        name_key="Text Template Hot Red",
        font="SmileySans-Oblique.otf",
        banner="slant_bar",
        bg_start="#FF6A5C",
        bg_end="#A81208",
        text_color="#FFFFFF",
        stroke_color="#7A120C",
        stroke_width=2,
        accent="#FFD246",
        decorations=("star", "blue_edge"),
        animation="slide_in",
    ),
    "blue_bubble": TextTemplate(
        # 蓝气泡卡：种草/推荐的清爽款
        id="blue_bubble",
        name_key="Text Template Blue Bubble",
        font="DouyinSansBold.otf",
        banner="capsule",
        bg_start="#3B82F6",
        bg_end="#1D4FD7",
        text_color="#FFFFFF",
        stroke_color="#0B2E6F",
        stroke_width=1.5,
        accent="#8CC8FF",
        decorations=("star",),
        animation="pop_in",
    ),
    "black_gold": TextTemplate(
        # 黑金奢华：高端/品质感
        id="black_gold",
        name_key="Text Template Black Gold",
        font="AlimamaDongFangDaKai-Regular.otf",
        banner="glow_box",
        bg_start="#1A1A1A",
        bg_end="#000000",
        text_color="#FFD97A",
        stroke_color="#5A4310",
        stroke_width=1.2,
        accent="#FFE9AE",
        decorations=(),
        animation="wipe_in",
    ),
    "cream_sweet": TextTemplate(
        # 奶油甜：生活方式/暖内容
        id="cream_sweet",
        name_key="Text Template Cream Sweet",
        font="ZCOOLQingKeHuangYou-Regular.ttf",
        banner="capsule",
        bg_start="#FFF3DC",
        bg_end="#FFE3B3",
        text_color="#7A4A21",
        stroke_color="#FFFFFF",
        stroke_width=2.5,
        accent="#FF9F68",
        decorations=("star",),
        animation="bounce_in",
    ),
    "ink_cloud": TextTemplate(
        # 云雾书法：故事/文化感
        id="ink_cloud",
        name_key="Text Template Ink Cloud",
        font="YunFengFeiYun.ttf",
        banner="ink",
        bg_start="#000000",
        bg_end="#000000",
        text_color="#FFFFFF",
        stroke_color="#2B2B2B",
        stroke_width=0.8,
        accent="#B8B8B8",
        decorations=(),
        animation="slide_in",
    ),
    "outline_cyan": TextTemplate(
        # 霓虹描边：科技/网感
        id="outline_cyan",
        name_key="Text Template Outline Cyan",
        font="MaokenAssortedSans.otf",
        banner="outline",
        bg_start="#0B1026",
        bg_end="#0B1026",
        text_color="#62F6FF",
        stroke_color="#FF4FD8",
        stroke_width=3,
        accent="#62F6FF",
        decorations=("star",),
        animation="pop_in",
    ),
}

DEFAULT_TEXT_TEMPLATE_ID = "hot_red"

# 旧 ID 兼容（红条 = 爆款红）
_LEGACY_ALIASES = {"red_ribbon": "hot_red"}

# AI 分类 → 文字模板
CATEGORY_TEXT_TEMPLATE = {
    "quote": "hot_red",
    "seeding": "blue_bubble",
    "knowledge": "outline_cyan",
    "story": "ink_cloud",
}


def get_text_template(template_id: str | None) -> TextTemplate:
    tid = _LEGACY_ALIASES.get(str(template_id or ""), template_id)
    return TEXT_TEMPLATES.get(str(tid or ""), TEXT_TEMPLATES[DEFAULT_TEXT_TEMPLATE_ID])
