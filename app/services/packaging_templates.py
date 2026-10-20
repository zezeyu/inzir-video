"""智能包装模板：一套模板 = 一整套成片效果。

参考剪映「智能包装」的产品形态：用户不需要逐项调参数，选一个风格（或干脆
不选，交给内容自动匹配），字幕样式、配音腔调、转场、镜头节奏、配乐、标题条
就一次性配齐，出片直接到精剪水准。

设计要点：

* 模板优先复用既有字幕、转场与配乐链路；有图纸约束的物流双层标题
  使用专用绘制层，仍由统一合成入口叠加。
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
    # 只用于有参考片逐镜实测节奏的模板；普通模板仍按字幕分句。
    shot_durations: tuple[float, ...] = ()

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
    # 2026-10-10 反推：训练视频模板/物流行业3.mp4
    # 泡泡风标题（"国庆用车新思路"白字蓝红粗描边），抓眼球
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
    "logistics_route": PackagingTemplate(
        id="logistics_route",
        name_key="Packaging Logistics Route",
        desc_key="Packaging Logistics Route Desc",
        icon="🚚",
        accent="#DE160C",
        subtitle_template="logistics_route_caption",
        voice_template="pro_narrator",
        transition="",
        clip_duration=22,
        clip_speed=1.0,
        bgm_type="random",
        bgm_volume=0.12,
        title_style="logistics_red_blue",
        cover_file="logistics_route.jpg",
        shot_durations=(5.4, 21.5, 4.3, 3.8, 9.2, 3.3),
    ),
    "logistics_yellow_blue": PackagingTemplate(
        id="logistics_yellow_blue",
        name_key="Packaging Logistics Yellow Blue",
        desc_key="Packaging Logistics Yellow Blue Desc",
        icon="🚛",
        accent="#FFE000",
        subtitle_template="logistics_yellow_caption",
        voice_template="pro_narrator",
        transition="",
        clip_duration=3,
        clip_speed=1.0,
        bgm_type="random",
        bgm_volume=0.12,
        title_style="logistics_yellow_blue",
        cover_file="logistics_yellow_blue.jpg",
    ),
}

# 界面展示顺序（自动匹配位由 :func:`packaging_option_ids` 单独拼在最前）。
# 2026-10-10：热门 5 模板置顶（反推视频2 + 4 个热门剪辑模板）。
PACKAGING_ORDER: tuple[str, ...] = (
    "price_crash",
    "home_vlog",  # 2026-10-10：第八十六批注册，热门 5 模板之后
    "clean_news",
    "beat_story",
    "knowledge",
    "logistics_route",
    "logistics_yellow_blue",
)

# 2026-10-13：下线 9 模板后默认指针悬空（原默认 "story" 已砍），改指
# 「干净大方」——最通用、最不容易出错的幸存款。
DEFAULT_PACKAGING_ID = "clean_news"

# 内容类型关键词：命中的分数最高者优先。与 template_matcher 的品类判定
# 同源（报价/种草/干货/故事），另外补充科技、Vlog、综艺三个风格向信号。
# 2026-10-13：下线模板的关键词并入幸存模板；键必须是 PACKAGING_TEMPLATES
# 中存在的 ID（recommend 直接返回键，键失效会导致 apply 崩溃）。
_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "logistics_route": ("汽车托运", "轿车托运", "物流运输", "汽车运输", "托运汽车", "运车"),
    # 价格直降：报价/价格/促销类（原 quote 模板关键词；另从 marketing 并入优惠/特价）。
    "price_crash": ("报价", "价格", "多少钱", "运费", "费用", "价目", "成本", "元起",
                    "优惠", "特价", "降价", "直降", "促销"),
    # 快剪同款：定制/装修/设计落地 + 种草推荐 + 综艺娱乐快节奏内容
    # （原 marketing/variety 模板关键词并入）。
    "beat_story": ("定制", "全屋", "装修", "家装", "设计", "落地", "案例", "木作", "柜", "施工",
                   "推荐", "种草", "好物", "必买", "入手", "安利", "神器", "闭眼入",
                   "搞笑", "挑战", "整活", "沙雕", "游戏", "开箱", "测评", "刺激", "反转"),
    "knowledge": ("教程", "方法", "技巧", "如何", "怎么", "注意", "学会", "干货", "科普", "原理"),
    # 干净大方：企业/品牌/门店介绍 + 科技数码（原 tech 模板关键词并入）。
    "clean_news": ("宣传片", "企业", "品牌", "形象", "公司介绍", "门店", "开业", "服务介绍", "专业",
                   "科技", "数码", "AI", "人工智能", "芯片", "手机", "电脑", "系统", "数据", "算法", "黑科技"),
    # 家居Vlog：家居成品 + 日常生活记录（原 vlog 模板关键词并入）。
    "home_vlog": ("家居成品", "家具", "家电", "家具推荐", "成品家具", "家具成品", "家居", "床", "沙发", "餐桌", "衣柜",
                  "日常", "记录", "生活", "一天", "探店", "vlog", "Vlog", "随拍", "早餐"),
}

# 主题里的字体/画面质感信号 → 风格预设。
# 2026-10-13：键必须为幸存模板 ID（原 tech/story 已下线）。
_STYLE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "clean_news": ("未来感", "赛博", "极简科技", "冷色调"),
    "home_vlog": ("情感", "温暖", "治愈", "回忆", "故事", "走心"),
}

# 画幅/平台信号：横屏长视频更偏纪实口播，不套用短平快的带货包装。
_LONG_FORM_KEYWORDS = ("知识", "讲解", "课程", "访谈", "纪录片")

# 2026-10-13：下线 9 模板后，关键词组名与幸存模板 ID 不再一一对应。
# 命中已砍风格时就近映射到幸存模板，绝不返回已下线 ID。
_CATEGORY_TO_TEMPLATE: dict[str, str] = {
    "logistics_route": "logistics_route",
    "quote": "price_crash",
    "price_crash": "price_crash",
    "marketing": "home_vlog",
    "knowledge": "knowledge",
    "tech": "knowledge",
    "vlog": "home_vlog",
    "variety": "beat_story",
    "story": "beat_story",
    "clean_news": "clean_news",
    "beat_story": "beat_story",
    "home_vlog": "home_vlog",
}


def packaging_option_ids(include_auto: bool = True) -> list[str]:
    """界面用的模板 ID 列表：自动匹配位在最前。"""
    options = list(PACKAGING_ORDER)
    return ([PACKAGING_ID_AUTO] if include_auto else []) + options


def get_packaging_template(template_id: str | None) -> PackagingTemplate:
    """按 ID 返回包装模板；未知 ID 回退到默认预设（不抛异常）。

    2026-10-13：已下线模板的旧 ID 兼容映射（历史任务参数/旧值可继续解析），
    解析结果一律是幸存模板。
    """
    key = str(template_id or "").strip().lower()
    key = _CATEGORY_TO_TEMPLATE.get(key, key)
    return (
        PACKAGING_TEMPLATES.get(key)
        or PACKAGING_TEMPLATES.get(DEFAULT_PACKAGING_ID)
        or next(iter(PACKAGING_TEMPLATES.values()))
    )


def is_valid_packaging_id(template_id: str | None) -> bool:
    key = str(template_id or "").strip().lower()
    return (
        key == PACKAGING_ID_AUTO
        or key in PACKAGING_TEMPLATES
        or key in _CATEGORY_TO_TEMPLATE  # 已下线旧 ID 兼容（历史任务参数）
    )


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

    # 运车报价仍优先走报价模板；物流实拍只承接服务介绍类内容。
    if scores.get("logistics_route", 0) and scores.get("price_crash", 0):
        return "price_crash"

    best = max(scores, key=lambda name: scores[name])
    if scores[best] <= 0:
        return DEFAULT_PACKAGING_ID
    return _CATEGORY_TO_TEMPLATE.get(best, DEFAULT_PACKAGING_ID)


def packaging_candidates(script: str = "", subject: str = "") -> list[str]:
    """一键模式「换一批」的候选顺序：自动匹配的首选排第一，其余依次跟上。"""
    preferred = recommend_packaging_template(script, subject)
    return [preferred] + [item for item in PACKAGING_ORDER if item != preferred]


def _heuristic_title_lines(subject: str) -> list[str]:
    """从主题生成完整的 1-2 行标题；宽度交给渲染层自适应。

    一键模式里用户可能整段粘贴口播文案当主题，直接按字符切会把标题条
    切成半句话。这里先取**第一个短句**（按换行/标点断句），再决定行数：
    短句本身够短就一行，稍长就分两行，不截断任何文字。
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
    # 优先从问句和逗号处分行；没有明显停顿就按视觉宽度均分。
    raw_breaks = [match.end() for match in re.finditer(r"[，,：:]", first_clause)]
    clean_text = re.sub(r"[，,：:]", "", first_clause).strip()
    if raw_breaks:
        left = re.sub(r"[，,：:]", "", first_clause[:raw_breaks[0]]).strip()
        right = re.sub(r"[，,：:]", "", first_clause[raw_breaks[0]:]).strip()
        if left and right:
            return [left, right]
    cut = len(clean_text) // 2
    return [clean_text[:cut], clean_text[cut:]]


def _director_title_source(params) -> str:
    """只采纳与已确认主题/文案数字一致的导演标题。"""
    plan = getattr(params, "director_plan", None) or {}
    if not isinstance(plan, dict):
        return ""
    candidate = str(plan.get("title_text") or "").strip()
    if not candidate:
        return ""
    source = " ".join((
        str(getattr(params, "video_subject", "") or ""),
        str(getattr(params, "video_script", "") or ""),
        str(plan.get("script") or ""),
        " ".join(str(item.get("text") or "") for item in plan.get("sentences", []) if isinstance(item, dict)),
    ))
    if any(number not in source for number in re.findall(r"\d+(?:[.,]\d+)?", candidate)):
        return ""
    return candidate


def _safe_logistics_title(params, candidate: str, *, user_authored: bool = False) -> bool:
    """物流标题里的商家报价、电话和具体路线必须有档案依据。

    user_authored=True 时跳过档案核验（数据主人自担），其余安全检查照旧。
    """
    from app.services.logistics_template import unverified_business_claims

    profile_id = getattr(params, "merchant_profile_id", None)
    if not user_authored:
        if unverified_business_claims(candidate, profile_id):
            return False
        route_pattern = r"[\u4e00-\u9fff]{2,6}到(?!底|达)[\u4e00-\u9fff]{2,6}"
        if re.search(route_pattern, candidate):
            if not profile_id:
                return False
            from app.services.local_library import LocalLibrary

            profile = LocalLibrary().get_merchant_profile(profile_id)
            facts = " ".join(str(value or "") for value in (
                getattr(profile, "name", ""), getattr(profile, "main_business", ""),
                *(getattr(profile, "selling_points", []) or []),
            ))
            route = re.search(route_pattern, candidate)
            if route and route.group() not in facts:
                return False
    return True


_EMPTY_TITLE_PHRASES = {"主题亮点", "重点呈现"}


def _is_placeholder_title(lines: list[str]) -> bool:
    return (not lines or any(line in _EMPTY_TITLE_PHRASES for line in lines)
            or "".join(lines) == "汽车托运运输方式讲解")


def review_packaging_title(params, final_script: str, *, user_authored: bool = False) -> bool:
    """终稿确定后审标题；没有真实且安全的标题就拒绝出片。

    user_authored=True（用户手填文案）时，商家数据核验放宽为用户自担
    （2026-10-14 数据纪律分流），但占位标题和违规话术照拦。
    """
    key = str(getattr(params, "packaging_template", "") or "").strip().lower()
    style = str(getattr(params, "title_style", "") or "").strip().lower()
    if key not in ("logistics_route", "logistics_yellow_blue") and style not in (
        "logistics_red_blue", "logistics_yellow_blue"
    ):
        return True
    if getattr(params, "cover_title_locked", False):
        lines = [str(line).strip() for line in (getattr(params, "title_lines", None) or [])]
        return (not _is_placeholder_title(lines)
                and _safe_logistics_title(params, "".join(lines), user_authored=user_authored))

    candidates = []
    director_title = _director_title_source(params)
    if director_title and all(
        number in final_script for number in re.findall(r"\d+(?:[.,]\d+)?", director_title)
    ):
        candidates.append(director_title)
    candidates.extend(re.split(r"[。！？!?；;\n]+", final_script or ""))
    candidates.append(str(getattr(params, "video_subject", "") or ""))
    for candidate in candidates:
        candidate = str(candidate or "").strip()
        if not 6 <= len(re.sub(r"\W", "", candidate)) <= 32:
            continue
        if any(word in candidate for word in ("私信", "加微信", "点赞", "关注", "收藏")):
            continue
        lines = _heuristic_title_lines(candidate)
        if (not _is_placeholder_title(lines)
                and _safe_logistics_title(params, "".join(lines), user_authored=user_authored)):
            params.title_lines = lines
            return True
    params.title_lines = []
    return False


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
    # 2026-10-13：已下线旧 ID 先映射到幸存模板，显式选择的意图不丢。
    key = _CATEGORY_TO_TEMPLATE.get(key, key)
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

    if key in ("logistics_route", "logistics_yellow_blue") and not title_locked:
        # 物流双标题：优先用导演方案的 title_text（内容相关、12-20字钩子），
        # 按语义切成两行。导演没给才用主题启发式，兜底通用标题。
        # 禁止硬编码"汽车托运服务介绍"这种与内容脱节的傻标题。
        params.title_style = template.title_style
        title_text = _director_title_source(params)
        if title_text and not _safe_logistics_title(params, title_text):
            title_text = ""
        if title_text:
            # 导演标题切两行：优先按语义断句，每行≤8字
            params.title_lines = _heuristic_title_lines(title_text)
        else:
            subject = str(getattr(params, "video_subject", "") or "").strip()
            script = str(getattr(params, "video_script", "") or "").strip()
            title_source = subject or script[:50]
            if title_source and _safe_logistics_title(params, title_source):
                params.title_lines = _heuristic_title_lines(title_source)
        if not params.title_lines:
            params.title_lines = []  # 终稿后再审；绝不把模板占位词送进成片。
    elif not title_locked:
        params.title_style = template.title_style
        if template.title_style and not list(getattr(params, "title_lines", None) or []):
            params.title_lines = _heuristic_title_lines(
                _director_title_source(params)
                or str(getattr(params, "video_subject", "") or "")
            )

    # 贴纸：从模板落参
    params.sticker_style = template.sticker_style

    # 报价类：把文案里的数字（价格）圈进关键词，字幕自动高亮报价。
    # 2026-10-13：原 quote 模板已下线，由幸存的价格直降模板 price_crash 承接。
    if key == "price_crash":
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
