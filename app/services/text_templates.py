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
    banner: str        # 背景形状：slant_bar / capsule / glow_box / outline / ink / plain
    bg_start: str      # 背景渐变起色
    bg_end: str        # 背景渐变止色
    text_color: str
    stroke_color: str
    stroke_width: float
    accent: str        # 装饰件颜色（星星/边角）
    decorations: tuple = ("star",)
    animation: str = "slide_in"  # slide_in / pop_in / bounce_in / wipe_in / breathe / fade_in
    # plain 专用：字号相对画面短边的比例（如 1.6×正文字号 ≈ 0.104）。
    # None = 沿用按行宽自适应的兜底逻辑。
    relative_size: float | None = None
    # plain 专用：标题带距画面顶部的比例（规格 15-22%）。0 = 默认 18%。
    y_ratio: float = 0.0
    # plain 专用：标题块左缘距画面左的比例（图纸§3.2：20%偏左上）。0 = 居中。
    x_ratio: float = 0.0
    # plain 专用：标题只显示该秒数（开头大标题，参考片约 5.5s）。
    # None = 全片显示。
    display_seconds: float | None = None


TEXT_TEMPLATES: dict[str, TextTemplate] = {
    "logistics_yellow_blue": TextTemplate(
        id="logistics_yellow_blue",
        name_key="Text Template Logistics Yellow Blue",
        font="DouyinSansBold.otf",
        banner="logistics_double",
        bg_start="#FFE000",
        bg_end="#FFE000",
        text_color="#FFFFFF",
        stroke_color="#0874C8",
        stroke_width=3,
        accent="#168CFA",
        decorations=(),
        animation="none",
    ),
    "logistics_red_blue": TextTemplate(
        id="logistics_red_blue",
        name_key="Text Template Logistics Red Blue",
        font="SourceHanSansCN-Bold.otf",
        banner="logistics_double",
        bg_start="#DE160C",
        bg_end="#B91016",
        text_color="#FFFFFF",
        stroke_color="#A10B0B",
        stroke_width=2,
        accent="#08A8E8",
        decorations=("blue_chevrons", "red_flag", "star"),
        animation="none",
    ),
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
    "logistics_blue": TextTemplate(
        # 物流蓝白：反推 训练视频模板/物流行业2.mp4
        # 第一行白字蓝底条，第二行白字+蓝色箭头装饰
        id="logistics_blue",
        name_key="Text Template Logistics Blue",
        font="SourceHanSansCN-Bold.otf",
        banner="blue_bar",
        bg_start="#2196F3",  # 2026-10-11：提亮（was #1565C0太暗）
        bg_end="#1976D2",  # 2026-10-11：提亮（was #0D47A1太暗）
        text_color="#FFFFFF",
        stroke_color="#0B2E6F",
        stroke_width=1.5,  # 2026-10-11：加粗（was 1.0）
        accent="#42A5F5",
        decorations=("chevron_sides",),  # 2026-10-11：第二行》...《蓝箭头夹心
        animation="fade_in",
        relative_size=0.075,  # 2026-10-11：0.09太大吓人，调回适中（was 0.07）
        y_ratio=0.08,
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
    "logistics_ribbon": TextTemplate(
        # 物流缎带：蓝字红描边+黄闪电（对照 训练视频模板/物流行业3.mp4）
        id="logistics_ribbon",
        name_key="Text Template Logistics Ribbon",
        font="DouyinSansBold.otf",
        banner="plain",
        bg_start="#00000000",
        bg_end="#00000000",
        text_color="#0066FF",
        stroke_color="#FF0000",
        stroke_width=2.0,
        accent="#FFD400",
        decorations=("lightning",),
        animation="pop_in",
        relative_size=0.08,
        y_ratio=0.08,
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
    "furniture_title": TextTemplate(
        # 家居大标题：图纸§3.2（2026-10-11 对齐设计图纸）
        # - 字体：DouyinSansBold（Heavy级）
        # - 字高：图纸12%→实际按86px（5字+»需 fit 720宽）
        # - 位置：顶12%，左20%（偏左上，非居中）
        # - 颜色：白字+细黑描边
        # - 装饰：黄色»（#FFC53D），高≈字高，左置
        # - 时长：闪现1s
        id="furniture_title",
        name_key="Text Template Furniture Title",
        font="DouyinSansBold.otf",
        banner="plain",
        bg_start="#00000000",
        bg_end="#00000000",
        text_color="#FFFFFFFF",
        stroke_color="#000000",
        stroke_width=0.5,
        accent="#FFC53D",  # 图纸：扁平黄（was #FFD246）
        decorations=("yellow_dquote",),  # 图纸：»（was yellow_arrow ▶▶）
        animation="pop_in",
        display_seconds=1.0,  # 图纸：闪现约1s（was None跟文案走）
        relative_size=0.12,  # 实际：86px fit宽度（图纸0.215太大放不下）
        y_ratio=0.12,  # 图纸：顶12%（was 0.20）
        x_ratio=0.20,  # 图纸：左20%（新增）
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
    "clean_top": TextTemplate(
        # 干净标准标题（智能包装「干净大方」模板）：白色加粗思源黑 +
        # 75% 黑柔和外阴影，无底板无描边，距顶 18% 居中，字号 = 正文的
        # 1.6 倍（相对短边 0.104），入场后保持轻微缓慢的呼吸（±1.2%）。
        id="clean_top",
        name_key="Text Template Clean Top",
        font="SourceHanSansCN-Bold.otf",
        banner="plain",
        bg_start="#000000",
        bg_end="#000000",
        text_color="#FFFFFF",
        stroke_color="#000000",
        stroke_width=0,
        accent="#000000",
        decorations=(),
        animation="breathe",
        relative_size=0.104,
        y_ratio=0.18,
    ),
    "open_headline": TextTemplate(
        # 开头大标题（智能包装「快剪同款」模板，对照 2026-10-06 参考片
        # 《全屋定制》反推）：宋体白字细边、居中、距顶 17%、字号约为正文
        # 2.2 倍，只在开头显示约 5.5 秒后淡出让位给底部字幕。
        id="open_headline",
        name_key="Text Template Open Headline",
        font="SourceHanSerifCN-Bold.otf",
        banner="plain",
        bg_start="#000000",
        bg_end="#000000",
        text_color="#FFFFFF",
        stroke_color="#000000",
        stroke_width=2,
        accent="#000000",
        decorations=(),
        animation="fade_in",
        relative_size=0.146,
        y_ratio=0.17,
        display_seconds=5.5,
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
