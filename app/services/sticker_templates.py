"""贴纸模板：视频中央/角落的装饰性文字/图形。

参考 训练视频模板/装修行业.mp4 的 "WELCOME TO MY HOME" faint 英文贴纸。
热门贴纸覆盖：装饰英文、中文强调、符号图形三类。
"""

from dataclasses import dataclass


@dataclass
class StickerTemplate:
    id: str
    name_key: str
    # 贴纸内容：文字或符号
    text: str
    # 字体：resource/fonts 下的文件名
    font: str = "SourceHanSansCN-Medium.otf"
    # 位置：center / top / bottom
    position: str = "center"
    # 透明度 0-1：1=不透明，0.2=很淡
    opacity: float = 0.3
    # 字号（像素，720p基准）
    font_size: int = 28
    # 颜色
    text_color: str = "#FFFFFF"
    # 是否描边
    stroke_width: float = 0.5
    stroke_color: str = "#000000"


STICKER_TEMPLATES: dict[str, StickerTemplate] = {
    # === 装饰英文（参考片同款） ===
    "welcome_home": StickerTemplate(
        id="welcome_home",
        name_key="Sticker Welcome Home",
        text="WELCOME TO MY HOME",
        font="SourceHanSansCN-Medium.otf",
        position="center",
        opacity=0.2,  # 图纸§3.5：15-25%（was 0.5太深）
        font_size=32,  # 图纸§3.5：3-4%（38-51px），实际32px fit宽度
        text_color="#FFFFFF",
        stroke_width=0,  # 图纸：无描边（was 0.5）
        stroke_color="#000000",
    ),
    "hello_life": StickerTemplate(
        id="hello_life",
        name_key="Sticker Hello Life",
        text="HELLO LIFE",
        font="BeVietnamPro-Medium.ttf",
        position="center",
        opacity=0.25,
        font_size=28,
        text_color="#FFFFFF",
    ),
    "good_day": StickerTemplate(
        id="good_day",
        name_key="Sticker Good Day",
        text="HAVE A GOOD DAY",
        font="BeVietnamPro-Medium.ttf",
        position="center",
        opacity=0.25,
        font_size=24,
        text_color="#FFFFFF",
    ),
    # === 中文强调 ===
    "hot_sale": StickerTemplate(
        id="hot_sale",
        name_key="Sticker Hot Sale",
        text="爆款推荐",
        font="AlimamaDongFangDaKai-Regular.otf",
        position="center",
        opacity=0.9,
        font_size=48,
        text_color="#FFD246",
        stroke_width=1.0,
    ),
    "must_see": StickerTemplate(
        id="must_see",
        name_key="Sticker Must See",
        text="必看",
        font="AlimamaDongFangDaKai-Regular.otf",
        position="center",
        opacity=0.9,
        font_size=64,
        text_color="#FF3B30",
        stroke_width=1.5,
        stroke_color="#FFFFFF",
    ),
    "new_arrival": StickerTemplate(
        id="new_arrival",
        name_key="Sticker New Arrival",
        text="新品上市",
        font="SourceHanSansCN-Bold.otf",
        position="top",
        opacity=0.95,
        font_size=36,
        text_color="#FFFFFF",
        stroke_width=1.0,
    ),
    # === 符号图形 ===
    "star_deco": StickerTemplate(
        id="star_deco",
        name_key="Sticker Star Deco",
        text="✦ ✦ ✦",
        font="SourceHanSansCN-Medium.otf",
        position="center",
        opacity=0.5,
        font_size=32,
        text_color="#FFD246",
    ),
    "arrow_deco": StickerTemplate(
        id="arrow_deco",
        name_key="Sticker Arrow Deco",
        text="➤ ➤ ➤",
        font="SourceHanSansCN-Medium.otf",
        position="bottom",
        opacity=0.7,
        font_size=28,
        text_color="#42A5F5",
    ),
}


def get_sticker_template(sticker_id: str) -> StickerTemplate | None:
    return STICKER_TEMPLATES.get(sticker_id)


def list_sticker_templates() -> list[StickerTemplate]:
    return list(STICKER_TEMPLATES.values())
