"""字幕样式与配音风格模板。

把专业参数打包成用户可理解的效果选择（如“醒目大字”“专业解说”），解决
默认字幕观感平淡的问题。模板映射到统一 VideoParams 的既有字段，选择后
仍可在高级设置微调；模板 ID 作为辅助创建元数据随参数快照保存并支持恢复。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SubtitleTemplate:
    id: str
    name_key: str
    params: dict = field(default_factory=dict)  # VideoParams 字幕相关字段


@dataclass(frozen=True)
class VoiceTemplate:
    id: str
    name_key: str
    voice_name: str
    voice_rate: float
    voice_volume: float
    tts_server: str = "azure-tts-v1"


SUBTITLE_TEMPLATES: dict[str, SubtitleTemplate] = {
    "logistics_yellow_caption": SubtitleTemplate(
        id="logistics_yellow_caption",
        name_key="Subtitle Template Logistics Yellow Caption",
        params={
            "subtitle_enabled": True,
            "font_name": "SourceHanSansCN-Bold.otf",
            "subtitle_position": "custom",
            "custom_position": 82,
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "none",
            "subtitle_emphasis_grading": False,
            "text_fore_color": "#FFFFFF",
            "font_size": 72,
            "stroke_color": "#E5241F",
            "stroke_width": 5,
            "text_background_color": False,
            "rounded_subtitle_background": False,
        },
    ),
    "logistics_route_caption": SubtitleTemplate(
        id="logistics_route_caption",
        name_key="Subtitle Template Logistics Route Caption",
        params={
            "subtitle_enabled": True,
            "font_name": "SourceHanSansCN-Bold.otf",
            "subtitle_position": "custom",
            "custom_position": 82,
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "none",
            "subtitle_emphasis_grading": False,
            "text_fore_color": "#FFFFFF",
            "font_size": 82,
            "stroke_color": "#000000",
            "stroke_width": 6,
            "text_background_color": False,
            "rounded_subtitle_background": False,
        },
    ),
    "viral_seeding": SubtitleTemplate(
        id="viral_seeding",
        name_key="Subtitle Template Viral Seeding",
        params={
            # 爆款种草：红块花字大字报 + 弹跳（高级模板 A，P1 花字引擎）
            "subtitle_enabled": True,
            "font_name": "MicrosoftYaHeiBold.ttc",
            "subtitle_position": "two_thirds_bottom",
            # 必须整句出字幕：旧版用 word_by_word，Edge 的逐词时间轴会把文案切成
            # 79 条 1~2 字、中位 0.29 秒的碎条，既看不清也无法命中关键词高亮，
            # 观感等同"没有字幕"。花字引擎本来就是整句渲染 + 句内强调。
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "pop_spring",
            "text_fore_color": "#FFFFFF",
            "font_size": 54,
            "stroke_color": "#1A1A1A",
            "stroke_width": 2.0,
            "text_background_color": False,
            "rounded_subtitle_background": False,
            "subtitle_highlight_style": "block",
            "subtitle_keyword_color": "#FFFFFF",
            "subtitle_highlight_color": "#FF3B30",
        },
    ),
    "knowledge_card": SubtitleTemplate(
        id="knowledge_card",
        name_key="Subtitle Template Knowledge Card",
        params={
            # 知识干货：白色圆角卡片 + 荧光笔划重点（高级模板 C，P1 花字引擎）
            "subtitle_enabled": True,
            "font_name": "MicrosoftYaHeiNormal.ttc",
            "subtitle_position": "bottom",
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "none",
            "text_fore_color": "#17233B",
            "font_size": 42,
            "stroke_color": "#FFFFFF",
            "stroke_width": 0.0,
            "text_background_color": "#FFFFFF",
            "rounded_subtitle_background": True,
            "subtitle_highlight_style": "marker",
            "subtitle_keyword_color": "#2563EB",
            "subtitle_highlight_color": "#FFE066",
        },
    ),
    "classic": SubtitleTemplate(
        id="classic",
        name_key="Subtitle Template Classic",
        params={
            "subtitle_enabled": True,
            "font_name": "MicrosoftYaHeiNormal.ttc",
            "subtitle_position": "bottom",
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "none",
            "text_fore_color": "#FFFFFF",
            "font_size": 42,
            "stroke_color": "#000000",
            "stroke_width": 1.0,
            "text_background_color": False,
            "rounded_subtitle_background": False,
        },
    ),
    "bold_pop": SubtitleTemplate(
        id="bold_pop",
        name_key="Subtitle Template Bold Pop",
        params={
            "subtitle_enabled": True,
            "font_name": "MicrosoftYaHeiBold.ttc",
            "subtitle_position": "two_thirds_bottom",
            # 同 viral_seeding：逐词碎条不可读，统一按整句出字幕。
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "pop_spring",
            "text_fore_color": "#FFFFFF",
            "font_size": 52,
            "stroke_color": "#1A1A1A",
            "stroke_width": 2.0,
            "text_background_color": False,
            "rounded_subtitle_background": False,
        },
    ),
    "knowledge": SubtitleTemplate(
        id="knowledge",
        name_key="Subtitle Template Knowledge",
        params={
            "subtitle_enabled": True,
            "font_name": "MicrosoftYaHeiNormal.ttc",
            "subtitle_position": "bottom",
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "none",
            "text_fore_color": "#FFFFFF",
            "font_size": 44,
            "stroke_color": "#000000",
            "stroke_width": 0.5,
            "text_background_color": "#000000",
            "rounded_subtitle_background": True,
        },
    ),
    "emotional": SubtitleTemplate(
        id="emotional",
        name_key="Subtitle Template Emotional",
        params={
            "subtitle_enabled": True,
            "font_name": "STHeitiLight.ttc",
            "subtitle_position": "center",
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "none",
            "text_fore_color": "#F7F2E9",
            "font_size": 36,
            "stroke_color": "#000000",
            "stroke_width": 0.5,
            "text_background_color": False,
            "rounded_subtitle_background": False,
        },
    ),
    "marketing": SubtitleTemplate(
        id="marketing",
        name_key="Subtitle Template Marketing",
        params={
            "subtitle_enabled": True,
            "font_name": "MicrosoftYaHeiBold.ttc",
            "subtitle_position": "two_thirds_bottom",
            # 同上：整句出字幕，红色描边 + 弹跳保留。
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "pop_spring",
            "text_fore_color": "#FFFFFF",
            "font_size": 48,
            "stroke_color": "#E60023",
            "stroke_width": 1.5,
            "text_background_color": False,
            "rounded_subtitle_background": False,
        },
    ),
    "furniture_bottom": SubtitleTemplate(
        # 家居口播：底部白字（2026-10-11 图纸§3.1：字高3.9%/50px，字底距底7%）
        # - 字体：SourceHanSerifCN-Bold，粗衬线体
        # - 位置：custom 93%（图纸：字底距底7%）
        # - 颜色：白色 #FFFFFF，深灰1px晕影
        # - 字号：50（图纸3.9%×1280）
        # - 描边：1.0（图纸1px）
        # - 动画：none（用户要求硬切）
        id="furniture_bottom",
        name_key="Subtitle Template Furniture Bottom",
        params={
            "subtitle_enabled": True,
            "font_name": "SourceHanSerifCN-Bold.otf",
            "subtitle_position": "custom",
            "custom_position": 93,  # 图纸§3.1：字底距底7%
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "none",
            "text_fore_color": "#FFFFFF",
            "font_size": 50,  # 图纸§3.1：3.9%×1280≈50px
            "stroke_color": "#333333",  # 图纸：深灰晕影
            "stroke_width": 1.0,  # 图纸：1px
            "text_background_color": False,
            "rounded_subtitle_background": False,
        },
    ),
    "hot_quote": SubtitleTemplate(
        # 爆款报价：整句白字粗黑描边 + 关键词亮黄（对照 2026-09-29 参考片提取）
        id="hot_quote",
        name_key="Subtitle Template Hot Quote",
        params={
            "subtitle_enabled": True,
            "font_name": "MicrosoftYaHeiBold.ttc",
            "subtitle_position": "bottom",
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "pop_spring",
            "text_fore_color": "#FFFFFF",
            "stroke_color": "#000000",
            "text_background_color": False,
            "rounded_subtitle_background": False,
            "subtitle_highlight_style": "color",
            "subtitle_keyword_color": "#FFD400",
            "subtitle_highlight_color": "#FFD400",
            "font_size": 96,
            "stroke_width": 5,
        },
    ),
    "hot_quote_red": SubtitleTemplate(
        # 物流爆款：白字红描边（对照 训练视频模板/物流行业3.mp4）
        id="hot_quote_red",
        name_key="Subtitle Template Hot Quote Red",
        params={
            "subtitle_enabled": True,
            "font_name": "MicrosoftYaHeiBold.ttc",
            "subtitle_position": "custom",
            "custom_position": 78,
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "none",  # 2026-10-11：去掉动画（用户要求）
            "text_fore_color": "#FFFFFF",
            "stroke_color": "#FF0000",
            "text_background_color": False,
            "rounded_subtitle_background": False,
            "subtitle_highlight_style": "color",
            "subtitle_keyword_color": "#FFD400",
            "subtitle_highlight_color": "#FFD400",
            "font_size": 40,
            "stroke_width": 3,
        },
    ),
    "logistics_quote": SubtitleTemplate(
        # 物流蓝：白字粗黑描边无高亮（对照 训练视频模板/物流行业2.mp4）
        id="logistics_quote",
        name_key="Subtitle Template Logistics Quote",
        params={
            "subtitle_enabled": True,
            "font_name": "SourceHanSansCN-Bold.otf",  # 2026-10-11：换粗黑体（was MicrosoftYaHei）
            "subtitle_position": "custom",
            "custom_position": 79,
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "none",  # 2026-10-11：去掉动画（用户要求）
            "text_fore_color": "#FFFFFF",
            "stroke_color": "#000000",
            "text_background_color": False,
            "rounded_subtitle_background": False,
            "font_size": 48,  # 2026-10-11：放大（was 40太小）
            "stroke_width": 3.5,  # 2026-10-11：加粗描边（was 2.5太细）
        },
    ),
    "tech_neon": SubtitleTemplate(
        # 科技感：深色圆角底板 + 青蓝霓虹描边，关键词高亮同色，适合数码/科技题材
        id="tech_neon",
        name_key="Subtitle Template Tech Neon",
        params={
            "subtitle_enabled": True,
            "font_name": "MicrosoftYaHeiBold.ttc",
            "subtitle_position": "bottom",
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "none",
            "text_fore_color": "#EAF6FF",
            "font_size": 46,
            "stroke_color": "#22D3EE",
            "stroke_width": 1.5,
            "text_background_color": "#0B1220",
            "rounded_subtitle_background": True,
            "subtitle_highlight_style": "color",
            "subtitle_keyword_color": "#22D3EE",
            "subtitle_highlight_color": "#22D3EE",
        },
    ),
    "white_outline": SubtitleTemplate(
        # 白描边：深色粗字 + 纯白描边，无底色，任何画面上都清晰可读
        id="white_outline",
        name_key="Subtitle Template White Outline",
        params={
            "subtitle_enabled": True,
            "font_name": "MicrosoftYaHeiBold.ttc",
            "subtitle_position": "bottom",
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "none",
            "text_fore_color": "#17233B",
            "font_size": 46,
            "stroke_color": "#FFFFFF",
            "stroke_width": 3.0,
            "text_background_color": False,
            "rounded_subtitle_background": False,
        },
    ),
    "clean_safe": SubtitleTemplate(
        # 干净标准（智能包装「干净大方」模板）：思源黑体白字 + 低透明度黑
        # 细描边，底部安全区（距底边 10%）居中，字号按剪映刻度「15」校准
        # （≈ 6% 画面宽，1080 竖屏约 65px，不压主体也看得清），缓入缓出
        # 动画（0.4s 淡入 / 0.3s 淡出），无弹跳抖动。
        id="clean_safe",
        name_key="Subtitle Template Clean Safe",
        params={
            "subtitle_enabled": True,
            "font_name": "SourceHanSansCN-Medium.otf",
            "subtitle_position": "safe_bottom",
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "fade",
            "text_fore_color": "#FFFFFF",
            "font_size": 65,
            "stroke_color": "#262626",
            "stroke_width": 1.6,
            "text_background_color": False,
            "rounded_subtitle_background": False,
            # 规格要求「字幕主文字字号统一」：关闭钩子级分级。
            "subtitle_emphasis_grading": False,
        },
    ),
    "beat_plain": SubtitleTemplate(
        # 快剪同款（智能包装「快剪同款」模板，对照 2026-10-06 参考片
        # 《全屋定制》像素级反推）：宋体白字细黑边（参考片为衬线体，非黑
        # 体），字高实测 ≈6.3% 画面宽（720→46px，1080 基准约 68px），字幕
        # 带位于 76-80% 高度（底部安全区上沿，避开平台 UI），全片同字号、
        # 每条字幕中位停留 1.6s、随镜头切换。
        id="beat_plain",
        name_key="Subtitle Template Beat Plain",
        params={
            "subtitle_enabled": True,
            "font_name": "SourceHanSerifCN-Bold.otf",
            "subtitle_position": "custom",
            "custom_position": 79.0,
            "subtitle_display_mode": "sentence",
            "subtitle_animation": "fade",
            "text_fore_color": "#FFFFFF",
            "font_size": 68,
            "stroke_color": "#000000",
            "stroke_width": 2.0,
            "text_background_color": False,
            "rounded_subtitle_background": False,
            # 参考片实测全片同字号：关闭钩子级分级。
            "subtitle_emphasis_grading": False,
        },
    ),
}

VOICE_TEMPLATES: dict[str, VoiceTemplate] = {
    "friendly_owner": VoiceTemplate(
        id="friendly_owner",
        name_key="Voice Template Friendly Owner",
        voice_name="zh-CN-XiaoxiaoNeural-Female",
        voice_rate=1.1,
        voice_volume=1.0,
    ),
    "pro_narrator": VoiceTemplate(
        id="pro_narrator",
        name_key="Voice Template Pro Narrator",
        voice_name="zh-CN-YunyangNeural-Male",
        voice_rate=1.0,
        voice_volume=1.0,
    ),
    "energetic_seeding": VoiceTemplate(
        id="energetic_seeding",
        name_key="Voice Template Energetic",
        voice_name="zh-CN-XiaoyiNeural-Female",
        voice_rate=1.2,
        voice_volume=1.2,
    ),
    "calm_boss": VoiceTemplate(
        id="calm_boss",
        name_key="Voice Template Calm Boss",
        voice_name="zh-CN-YunjianNeural-Male",
        voice_rate=0.9,
        voice_volume=1.0,
    ),
}

VOICE_TEMPLATES["hot_pitch"] = VoiceTemplate(
    id="hot_pitch",
    name_key="Voice Template Hot Pitch",
    voice_name="zh-CN-YunxiNeural-Male",
    voice_rate=1.2,
    voice_volume=1.2,
)

# 模板包：AI 自动匹配的落点（文案类型 → 花字字幕 + 配音腔 + 标题条）
TEMPLATE_PACKAGES: dict[str, dict[str, str]] = {
    "quote": {"subtitle": "hot_quote", "voice": "hot_pitch", "title_style": "red_ribbon"},
    "seeding": {"subtitle": "viral_seeding", "voice": "energetic_seeding", "title_style": ""},
    "knowledge": {"subtitle": "knowledge_card", "voice": "pro_narrator", "title_style": ""},
    "story": {"subtitle": "classic", "voice": "calm_boss", "title_style": ""},
}

# 特效字幕模板（关键词触发，如"相辅相成"黄色大字+引号装饰）
# 2026-10-11：用户要求每个模板都要有，归类到字幕模板
EFFECT_SUBTITLE_TEMPLATES: dict[str, SubtitleTemplate] = {
    "effect_yellow_quote": SubtitleTemplate(
        id="effect_yellow_quote",
        name_key="Effect Subtitle Yellow Quote",
        params={
            "font_name": "DouyinSansBold.otf",  # 2026-10-11：换抖音体更粗（was SourceHanSansCN）
            "font_size": 120,
            "text_fore_color": "#FFD400",
            "stroke_color": "#000000",
            "stroke_width": 1.5,
            "position": "center",
            "y_ratio": 0.32,
            "decoration": "white_brackets",
            "animation": "pop_in",
            "is_effect": True,
        },
    ),
    "effect_white_yellow": SubtitleTemplate(
        # 任务书§2.1：观点小金句（白字+半透明浅衬底，左下角）
        # - 字高5-7%（70px），左6%，底12%
        # - 白字，半透明浅白衬底（圆角胶囊，25%透明）
        # - 入场：淡入+微放大，闪现约1秒
        id="effect_white_yellow",
        name_key="Effect Subtitle White Yellow",
        params={
            "font_name": "SourceHanSansCN-Bold.otf",
            "font_size": 70,
            "text_fore_color": "#FFFFFF",
            "stroke_color": "#000000",
            "stroke_width": 1.5,
            "position": "bottom_left",
            "x_ratio": 0.065,
            "y_ratio": 0.82,
            "bg_enabled": True,  # 任务书：半透明浅衬底
            "bg_color": "#FFFFFF",
            "bg_opacity": 0.25,  # 25%透明（图纸20-30%）
            "bg_radius": 20,  # 圆角胶囊
            "bg_pad_x": 25,  # 横向内边距
            "bg_pad_y": 15,  # 纵向内边距
            "animation": "fade_scale",
            "is_effect": True,
        },
    ),
}

DEFAULT_SUBTITLE_TEMPLATE_ID = "classic"
DEFAULT_VOICE_TEMPLATE_ID = "friendly_owner"


def get_subtitle_template(template_id: str | None) -> SubtitleTemplate:
    """按模板 ID 返回字幕模板；未知 ID 回退经典字幕。"""
    key = str(template_id or "").strip().lower()
    return SUBTITLE_TEMPLATES.get(key, SUBTITLE_TEMPLATES[DEFAULT_SUBTITLE_TEMPLATE_ID])


def get_voice_template(template_id: str | None) -> VoiceTemplate:
    """按模板 ID 返回配音模板；未知 ID 回退亲切店主。"""
    key = str(template_id or "").strip().lower()
    return VOICE_TEMPLATES.get(key, VOICE_TEMPLATES[DEFAULT_VOICE_TEMPLATE_ID])
