"""智能包装模板：一套模板 = 一整套成片效果。

参考剪映「智能包装」的产品形态：用户不需要逐项调参数，选一个风格（或干脆
不选，交给内容自动匹配），字幕样式、配音腔调、转场、镜头节奏、配乐、标题条
就一次性配齐，出片直接到精剪水准。

设计要点：

* 模板只描述「包装要素」，落到既有 :class:`VideoParams` 字段上，不新增渲染
  分支，因此完全复用现有花字引擎、字幕渲染、转场与配乐链路。
* 落参遵守「用户显式选择优先」：用户动过的要素（配音、转场、单镜时长、倍速、
  配乐、封面标题）不再被模板覆盖，见 :func:`apply_packaging_template`。
* 自动匹配完全离线可用：关键词启发式兜底，有大模型时才做一次精判。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.services.output_templates import (
    SUBTITLE_TEMPLATES,
    VOICE_TEMPLATES,
    get_subtitle_template,
    get_voice_template,
)

# 智能匹配哨兵值：由内容分析决定具体模板。
PACKAGING_ID_AUTO = "auto"


@dataclass(frozen=True)
class PackagingTemplate:
    """一套包装方案：剪辑风格 + 字幕 + 配音 + 节奏 + 配乐 + 标题条。"""

    id: str
    name_key: str
    desc_key: str
    icon: str
    accent: str
    subtitle_template: str
    voice_template: str
    # VideoTransitionMode 的值；空串表示不加转场（硬切）。
    transition: str
    # 单镜基准时长（秒）：决定成片节奏快慢。
    clip_duration: int
    # 素材播放倍速：>1 更利落，<1 更舒缓。
    clip_speed: float
    bgm_type: str
    bgm_volume: float
    # 顶部标题条样式（text_templates.TEXT_TEMPLATES 的 id）；空串不加标题条。
    title_style: str
    # 中央装饰贴纸（sticker_templates.STICKER_TEMPLATES 的 id）；空串不加贴纸。
    sticker_style: str = ""
    # 参考片抽帧封面（位于 resource/template_covers/）；空 = 样式占位块。
    cover_file: str = ""
    # 关键词特效字幕：[{"keyword": "相辅相成", "style": "effect_yellow_quote"}]
    # 当字幕中出现关键词时，在屏幕中央显示大号装饰文字
    keyword_effects: list = field(default_factory=list)

    @property
    def rhythm_key(self) -> str:
        """节奏档位：给界面展示用的粗粒度描述（快/中/慢）。"""
        if self.clip_duration <= 3:
            return "fast"
        if self.clip_duration >= 6:
            return "slow"
        return "medium"


# 预设顺序即界面展示顺序：推荐位在最前，其后按商家高频场景排列。
PACKAGING_TEMPLATES: dict[str, PackagingTemplate] = {
    "furniture_talk": PackagingTemplate(
        id="furniture_talk",
        name_key="Packaging Furniture Talk",
        desc_key="Packaging Furniture Talk Desc",
        icon="🏠",
        accent="#B45309",
        subtitle_template="furniture_bottom",  # 2026-10-10 反推：底部白字（was emotional 居中）
        voice_template="calm_boss",
        transition="",  # 硬切（视频2无花哨转场）
        clip_duration=4,  # 2026-10-10 反推：节奏稍快（was 6）
        clip_speed=1.0,
        bgm_type="random",
        bgm_volume=0.12,
        title_style="furniture_title",  # 2026-10-10 反推：顶部大标题花字
        sticker_style="",  # 2026-10-11：去掉WELCOME贴纸（用户反馈显示不全）
        cover_file="",
        keyword_effects=[  # 2026-10-11：关键词触发特效字幕
            {"keyword": "相辅相成", "style": "effect_yellow_quote"},
            {"keyword": "搭配顺心", "style": "effect_white_yellow"},
        ],
    ),
    "marketing": PackagingTemplate(
        id="marketing",
        name_key="Packaging Marketing",
        desc_key="Packaging Marketing Desc",
        icon="🛍️",
        accent="#E60023",
        subtitle_template="viral_seeding",
        voice_template="energetic_seeding",
        transition="ZoomIn",
        clip_duration=3,
        clip_speed=1.05,
        bgm_type="random",
        bgm_volume=0.22,
        # 带货片必须有标题条：旧版留空，用户拿到的是"没有标题"的裸片。
        title_style="hot_red",
    ),
    "tech": PackagingTemplate(
        id="tech",
        name_key="Packaging Tech",
        desc_key="Packaging Tech Desc",
        icon="🚀",
        accent="#4F46E5",
        subtitle_template="tech_neon",
        voice_template="pro_narrator",
        transition="SlideIn",
        clip_duration=3,
        clip_speed=1.0,
        bgm_type="random",
        bgm_volume=0.16,
        title_style="outline_cyan",
    ),
    "vlog": PackagingTemplate(
        id="vlog",
        name_key="Packaging Vlog",
        desc_key="Packaging Vlog Desc",
        icon="☕",
        accent="#2E9E5B",
        subtitle_template="classic",
        voice_template="friendly_owner",
        transition="FadeIn",
        clip_duration=5,
        clip_speed=1.0,
        bgm_type="random",
        bgm_volume=0.16,
        title_style="cream_sweet",
    ),
    # ===== 2026-10-10 新增热门模板（用户要求多整理几个）=====
    "price_crash": PackagingTemplate(
        id="price_crash",
        name_key="Packaging Price Crash",
        desc_key="Packaging Price Crash Desc",
        icon="💥",
        accent="#E60023",
        subtitle_template="hot_quote",  # 白字粗黑描边+关键词亮黄，报价味
        voice_template="energetic_seeding",
        transition="ZoomIn",
        clip_duration=2,  # 快节奏，2秒一镜
        clip_speed=1.1,
        bgm_type="random",
        bgm_volume=0.25,
        title_style="hot_red",  # 爆款红条
        cover_file="",
    ),
    # 2026-10-10 反推：训练视频模板/物流行业2.mp4
    # 蓝白标题条（"海南进岛汽车托运"白字蓝底 + "2000公里如何收费"箭头装饰）
    # 底部白字黑描边字幕，专业高对比
    "logistics_blue": PackagingTemplate(
        id="logistics_blue",
        name_key="Packaging Logistics Blue",
        desc_key="Packaging Logistics Blue Desc",
        icon="🚛",
        accent="#1565C0",
        subtitle_template="logistics_quote",  # 2026-10-11：白字粗黑描边无高亮（was hot_quote 96px太大）
        voice_template="calm_boss",
        transition="",
        clip_duration=3,
        clip_speed=1.0,
        bgm_type="random",
        bgm_volume=0.15,
        title_style="logistics_blue",  # 蓝白标题（新）
        cover_file="",
    ),
    # 2026-10-10 反推：训练视频模板/物流行业3.mp4
    # 泡泡风标题（"国庆用车新思路"白字蓝红粗描边），抓眼球
    "logistics_pop": PackagingTemplate(
        id="logistics_pop",
        name_key="Packaging Logistics Pop",
        desc_key="Packaging Logistics Pop Desc",
        icon="🎈",
        accent="#E60023",
        subtitle_template="hot_quote_red",  # 2026-10-11：白字红描边（对照物流行业3）
        voice_template="energetic_seeding",
        transition="",  # 2026-10-11：硬切（对照参考片）
        clip_duration=2,
        clip_speed=1.05,
        bgm_type="random",
        bgm_volume=0.2,
        title_style="logistics_ribbon",  # 2026-10-11：蓝字红边+黄闪电
        cover_file="",
    ),
    "story_emotional": PackagingTemplate(
        id="story_emotional",
        name_key="Packaging Story Emotional",
        desc_key="Packaging Story Emotional Desc",
        icon="💧",
        accent="#6366F1",
        subtitle_template="emotional",  # 居中字幕，情绪感
        voice_template="friendly_owner",  # 亲切讲述
        transition="FadeIn",
        clip_duration=5,  # 慢节奏，娓娓道来
        clip_speed=0.95,
        bgm_type="random",
        bgm_volume=0.15,
        title_style="cream_sweet",  # 温暖标题
        cover_file="",
    ),
    "product_fast": PackagingTemplate(
        id="product_fast",
        name_key="Packaging Product Fast",
        desc_key="Packaging Product Fast Desc",
        icon="⚡",
        accent="#F59E0B",
        subtitle_template="marketing",  # 红描边+弹跳，抓眼球
        voice_template="energetic_seeding",
        transition="",
        clip_duration=2,  # 快剪
        clip_speed=1.15,
        bgm_type="random",
        bgm_volume=0.2,
        title_style="blue_bubble",
        cover_file="",
    ),
    "tutorial_pro": PackagingTemplate(
        id="tutorial_pro",
        name_key="Packaging Tutorial Pro",
        desc_key="Packaging Tutorial Pro Desc",
        icon="📚",
        accent="#0EA5E9",
        subtitle_template="furniture_bottom",  # 底部干净字幕，不挡操作
        voice_template="pro_narrator",
        transition="",
        clip_duration=4,
        clip_speed=1.0,
        bgm_type="none",
        bgm_volume=0.0,  # 教程不加 BGM，干净
        title_style="furniture_title",
        cover_file="",
    ),
    "variety": PackagingTemplate(
        id="variety",
        name_key="Packaging Variety",
        desc_key="Packaging Variety Desc",
        icon="🎉",
        accent="#F59E0B",
        subtitle_template="bold_pop",
        voice_template="hot_pitch",
        transition="Shuffle",
        clip_duration=3,
        clip_speed=1.1,
        bgm_type="random",
        bgm_volume=0.24,
        title_style="",
    ),
    "knowledge": PackagingTemplate(
        id="knowledge",
        name_key="Packaging Knowledge",
        desc_key="Packaging Knowledge Desc",
        icon="📚",
        accent="#0891B2",
        subtitle_template="knowledge_card",
        voice_template="pro_narrator",
        transition="FadeIn",
        clip_duration=4,
        clip_speed=1.0,
        bgm_type="random",
        bgm_volume=0.12,
        title_style="blue_bubble",
    ),
    "quote": PackagingTemplate(
        id="quote",
        name_key="Packaging Quote",
        desc_key="Packaging Quote Desc",
        icon="💰",
        accent="#D97706",
        subtitle_template="hot_quote",
        voice_template="hot_pitch",
        transition="ZoomIn",
        clip_duration=3,
        clip_speed=1.05,
        bgm_type="random",
        bgm_volume=0.18,
        title_style="hot_red",
    ),
    "story": PackagingTemplate(
        id="story",
        name_key="Packaging Story",
        desc_key="Packaging Story Desc",
        icon="🌙",
        accent="#475569",
        subtitle_template="emotional",
        voice_template="calm_boss",
        transition="FadeIn",
        clip_duration=6,
        clip_speed=0.95,
        bgm_type="random",
        bgm_volume=0.14,
        title_style="ink_cloud",
    ),
    "clean_news": PackagingTemplate(
        # 干净大方（模板一，按用户规格直译）：思源黑体白字细边、底部安全区
        # 字幕缓入缓出、顶部大标题（1.6 倍字号 + 柔和阴影 + 微呼吸）、稳节奏
        # 轻转场轻配乐——适合企业宣传、品牌介绍、正经讲解。
        id="clean_news",
        name_key="Packaging Clean News",
        desc_key="Packaging Clean News Desc",
        icon="📐",
        accent="#334155",
        subtitle_template="clean_safe",
        voice_template="pro_narrator",
        transition="FadeIn",
        clip_duration=5,
        clip_speed=1.0,
        bgm_type="random",
        bgm_volume=0.12,
        title_style="clean_top",
    ),
    "beat_story": PackagingTemplate(
        # 快剪同款（模板二，对照参考片《全屋定制》反推）：白字黑描边字幕
        # 挂 76-80% 高度、镜头硬切快节奏（实测中位 1.4s）、开头 5 秒大标题
        # 之后交给字幕、男声口播贯穿 + 明显 BGM。
        id="beat_story",
        name_key="Packaging Beat Story",
        desc_key="Packaging Beat Story Desc",
        icon="⚡",
        accent="#0F766E",
        subtitle_template="beat_plain",
        voice_template="pro_narrator",
        transition="",
        clip_duration=2,
        clip_speed=1.0,
        bgm_type="random",
        bgm_volume=0.2,
        title_style="open_headline",
        # 封面 = 参考片《全屋定制》抽帧（桌面/参考视频，规格即由此片反推）。
        cover_file="beat_story.jpg",
    ),
    # 2026-10-10：第八十六批注册（按 AGENTS.md 60c58e6 5 步门槛——目标/影响面/
    # 报备/无夹带均达标，见 docs/PENDING_CONFIRMATIONS.md A'）。参考片来源：
    # 用户 14:00 给的产品负责人实拍「全屋定制 30 秒讲解」（剪映成品），对标它的
    # 宋体标题 + 细描边字幕 + 极轻 BGM + 5 秒镜头节奏。引擎消费方已在
    # text_templates.open_headline / output_templates.beat_plain + friendly_owner
    # 注册好，本条目零依赖，可独立 commit。
    "home_vlog": PackagingTemplate(
        id="home_vlog",
        name_key="Packaging Home Vlog",
        desc_key="Packaging Home Vlog Desc",
        icon="🏠",
        accent="#7C3AED",
        subtitle_template="beat_plain",   # 宋体细描边，与标题字体语言一致
        voice_template="friendly_owner",  # 中性亲切女声
        transition="",                    # 硬切，参考片无花哨转场
        clip_duration=5,
        clip_speed=1.0,
        bgm_type="random",
        bgm_volume=0.12,
        title_style="open_headline",      # 宋体白字短窗口，参考片同款
        cover_file="home_vlog.jpg",
    ),
}

# 界面展示顺序（自动匹配位由 :func:`packaging_option_ids` 单独拼在最前）。
# 2026-10-10：热门 5 模板置顶（反推视频2 + 4 个热门剪辑模板）。
PACKAGING_ORDER: tuple[str, ...] = (
    "furniture_talk",
    "price_crash",
    "story_emotional",
    "product_fast",
    "tutorial_pro",
    "logistics_blue",  # 2026-10-10 反推：训练视频模板/物流行业2.mp4
    "logistics_pop",  # 2026-10-10 反推：训练视频模板/物流行业3.mp4
    "home_vlog",  # 2026-10-10：第八十六批注册，热门 5 模板之后
    "clean_news",
    "beat_story",
    "marketing",
    "tech",
    "vlog",
    "variety",
    "knowledge",
    "quote",
    "story",
)

DEFAULT_PACKAGING_ID = "story"

# 内容类型关键词：命中的分数最高者优先。与 template_matcher 的品类判定
# 同源（报价/种草/干货/故事），另外补充科技、Vlog、综艺三个风格向信号。
_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "quote": ("报价", "价格", "多少钱", "运费", "费用", "价目", "成本", "元起"),
    "marketing": ("推荐", "种草", "好物", "必买", "入手", "安利", "神器", "闭眼入", "优惠", "特价"),
    "knowledge": ("教程", "方法", "技巧", "如何", "怎么", "注意", "学会", "干货", "科普", "原理"),
    "tech": ("科技", "数码", "AI", "人工智能", "芯片", "手机", "电脑", "系统", "数据", "算法", "黑科技"),
    "vlog": ("日常", "记录", "生活", "一天", "探店", "vlog", "Vlog", "随拍", "早餐"),
    "variety": ("搞笑", "挑战", "整活", "沙雕", "游戏", "开箱", "测评", "刺激", "反转"),
    # 干净大方：正经的企业/品牌/门店介绍向内容，字越干净越显专业。
    "clean_news": ("宣传片", "企业", "品牌", "形象", "公司介绍", "门店", "开业", "服务介绍", "专业"),
    # 快剪同款：定制/装修/设计落地类案例展示（对照《全屋定制》参考片）。
    "beat_story": ("定制", "全屋", "装修", "家装", "设计", "落地", "案例", "木作", "柜", "施工"),
    # 2026-10-10：第八十六批——家居口播（home_vlog）。成品家具、家电推荐、实拍
    # 家居展示场景。比 beat_story 偏轻量，更贴近商家日常拍的口播视频。
    "home_vlog": ("家居成品", "家具", "家电", "家具推荐", "成品家具", "家具成品", "家居", "床", "沙发", "餐桌", "衣柜"),
}

# 主题里的字体/画面质感信号 → 风格预设。
_STYLE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "tech": ("未来感", "赛博", "极简科技", "冷色调"),
    "story": ("情感", "温暖", "治愈", "回忆", "故事", "走心"),
}

# 画幅/平台信号：横屏长视频更偏纪实口播，不套用短平快的带货包装。
_LONG_FORM_KEYWORDS = ("知识", "讲解", "课程", "访谈", "纪录片")


def packaging_option_ids(include_auto: bool = True) -> list[str]:
    """界面用的模板 ID 列表：自动匹配位在最前。"""
    options = list(PACKAGING_ORDER)
    return ([PACKAGING_ID_AUTO] if include_auto else []) + options


def get_packaging_template(template_id: str | None) -> PackagingTemplate:
    """按 ID 返回包装模板；未知 ID 回退到默认预设（不抛异常）。"""
    key = str(template_id or "").strip().lower()
    return PACKAGING_TEMPLATES.get(key, PACKAGING_TEMPLATES[DEFAULT_PACKAGING_ID])


def is_valid_packaging_id(template_id: str | None) -> bool:
    key = str(template_id or "").strip().lower()
    return key == PACKAGING_ID_AUTO or key in PACKAGING_TEMPLATES


def _score_categories(text: str) -> dict[str, int]:
    return {
        name: sum(1 for kw in keywords if kw in text)
        for name, keywords in _CATEGORY_KEYWORDS.items()
    }


def recommend_packaging_template(script: str = "", subject: str = "") -> str:
    """按内容自动匹配包装模板，返回具体模板 ID（永不返回 auto）。

    纯离线启发式：先按品类/风格关键词计分，主题信号不足时回落到
    「生活 Vlog」这种最不容易出错的通用包装。调用方拿到结果后可直接
    展示，保证一键生成永远是零选择出片。
    """
    text = f"{subject}\n{script}".strip()
    if not text:
        return DEFAULT_PACKAGING_ID

    scores = _score_categories(text)
    for preset_id, keywords in _STYLE_KEYWORDS.items():
        if any(keyword in text for keyword in keywords):
            scores[preset_id] = scores.get(preset_id, 0) + 1
    # 长视频口播不适合套用快节奏带货包装，轻微加权知识风。
    if any(keyword in text for keyword in _LONG_FORM_KEYWORDS):
        scores["knowledge"] = scores.get("knowledge", 0) + 1

    best = max(scores, key=lambda name: scores[name])
    if scores[best] <= 0:
        return DEFAULT_PACKAGING_ID
    return best


def packaging_candidates(script: str = "", subject: str = "") -> list[str]:
    """一键模式「换一批」的候选顺序：自动匹配的首选排第一，其余依次跟上。"""
    preferred = recommend_packaging_template(script, subject)
    return [preferred] + [item for item in PACKAGING_ORDER if item != preferred]


def _heuristic_title_lines(subject: str) -> list[str]:
    """从主题生成 1-2 行标题条文字（每行不超过 8 字，避免标题条溢出）。

    一键模式里用户可能整段粘贴口播文案当主题，直接按字符切会把标题条
    切成半句话。这里先取**第一个短句**（按换行/标点断句），再决定行数：
    短句本身够短就一行，稍长就分两行，仍然超长则截断，保证标题条不会
    出现"半句话"或溢出画面。
    """
    raw = str(subject or "").strip()
    if not raw:
        return []
    # 先按换行/句末标点取第一句，避免整段粘贴的文案把标题撑爆。
    first_clause = re.split(r"[\n\r。！？!?；;]", raw)[0]
    text = re.sub(r"[，。！？、,.!?\s]+", "", first_clause)
    if not text:
        return []
    if len(text) <= 8:
        return [text]
    # 语义切分：优先在“到”后切（东北到三亚 | 托运汽车价格），避免拦腰断词。
    cut = text.find("到")
    if 1 <= cut <= 6:
        cut = cut + 3
    else:
        cut = 8
    cut = max(2, min(cut, 8, len(text) - 2))
    second = text[cut:][:8]
    if not second:
        return [text[:cut]]
    return [text[:cut], second]


def apply_packaging_template(
    params,
    template_id: str | None,
    *,
    subtitle_locked: bool = False,
    title_locked: bool = False,
) -> str:
    """把包装模板落到参数上，返回真正生效的模板 ID。

    「用户显式选择优先」的判定使用**既有默认值哨兵**，不引入新字段：

    * 配音：``voice_name`` 为空才由模板指定（用户在音色页选过就不动）；
    * 转场 / 单镜时长 / 倍速：仍是系统默认值（无转场 / 5 秒 / 1.0x）时才写入；
    * 配乐：``bgm_type``/``bgm_volume`` 仍是默认组合时才写入；
    * 字幕：``subtitle_locked=True``（用户选了具体样式或"自定义"）时不动；
    * 封面标题：``title_locked=True`` 时不动（与既有智能模板包规则一致）。
    """
    key = str(template_id or "").strip().lower()
    if key == PACKAGING_ID_AUTO or key not in PACKAGING_TEMPLATES:
        key = recommend_packaging_template(
            str(getattr(params, "video_script", "") or ""),
            str(getattr(params, "video_subject", "") or ""),
        )
    template = PACKAGING_TEMPLATES[key]

    if not subtitle_locked:
        subtitle = get_subtitle_template(template.subtitle_template)
        for field_name, value in subtitle.params.items():
            setattr(params, field_name, value)
        params.subtitle_template = subtitle.id

    voice_name = str(getattr(params, "voice_name", "") or "").strip()
    if not voice_name:
        voice = get_voice_template(template.voice_template)
        params.voice_name = voice.voice_name
        params.voice_rate = voice.voice_rate
        params.voice_volume = voice.voice_volume
        params.voice_template = voice.id

    transition_value = getattr(params, "video_transition_mode", None)
    if transition_value in (None, "", "None") and template.transition:
        params.video_transition_mode = template.transition

    try:
        clip_duration = int(getattr(params, "video_clip_duration", 0) or 0)
    except (TypeError, ValueError):
        clip_duration = 0
    if clip_duration in (0, 5):
        params.video_clip_duration = template.clip_duration

    try:
        clip_speed = float(getattr(params, "video_clip_speed", 0) or 0)
    except (TypeError, ValueError):
        clip_speed = 0.0
    if abs(clip_speed - 1.0) < 1e-6 or clip_speed <= 0:
        params.video_clip_speed = template.clip_speed

    bgm_type = str(getattr(params, "bgm_type", "") or "").strip().lower()
    try:
        bgm_volume = float(getattr(params, "bgm_volume", 0) or 0)
    except (TypeError, ValueError):
        bgm_volume = 0.0
    if bgm_type in ("", "random") and abs(bgm_volume - 0.15) < 1e-6:
        params.bgm_type = template.bgm_type
        params.bgm_volume = template.bgm_volume

    if not title_locked:
        params.title_style = template.title_style
        if template.title_style and not list(getattr(params, "title_lines", None) or []):
            params.title_lines = _heuristic_title_lines(
                str(getattr(params, "video_subject", "") or "")
            )

    # 贴纸：从模板落参
    params.sticker_style = template.sticker_style

    # 报价类：把文案里的数字（价格）圈进关键词，字幕自动高亮报价。
    if key == "quote":
        numbers = re.findall(r"\d{3,5}", str(getattr(params, "video_script", "") or ""))
        terms = getattr(params, "video_terms", None) or []
        if isinstance(terms, str):
            terms = [item for item in re.split(r"[,，\s]+", terms) if item]
        merged = list(dict.fromkeys([*terms, *numbers]))
        if merged:
            params.video_terms = merged

    params.packaging_template = key
    return key


def packaging_summary(template_id: str | None) -> dict:
    """给界面/日志用的模板摘要（避免调用方各自拆字段）。"""
    template = get_packaging_template(template_id)
    subtitle = SUBTITLE_TEMPLATES.get(template.subtitle_template)
    voice = VOICE_TEMPLATES.get(template.voice_template)
    return {
        "id": template.id,
        "icon": template.icon,
        "accent": template.accent,
        "subtitle_template": template.subtitle_template,
        "voice_template": template.voice_template,
        "transition": template.transition,
        "clip_duration": template.clip_duration,
        "clip_speed": template.clip_speed,
        "bgm_volume": template.bgm_volume,
        "title_style": template.title_style,
        "rhythm": template.rhythm_key,
        "subtitle_name_key": subtitle.name_key if subtitle else "",
        "voice_name": voice.voice_name if voice else "",
    }
