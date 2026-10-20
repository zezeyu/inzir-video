"""剪辑指导方案（导演方案）——大模型 × 引擎能力的内部合同。

产品定位（2026-10-08 拍板）：JSON 只给机器看，用户只看文案和成片。
大模型从引擎的**有限能力菜单**里"点菜"（标题样式/字幕样式/转场/运镜/
强调词），不允许发明菜——方案字段全是封闭词表，生成后逐项校验，坏值
回落默认；整体校验不过则降级为"只出文案 + 包装模板"老路径，永不出坏片。

风格纪律：**包装模板是风格基调，导演只做基调内的逐句微调**（防"情感字幕
配快切"式混搭）。配音先行：句长时间轴 TTS 后回填，方案里不写死每句几秒。

降级链：方案(校验通过) → 只出文案(方案解析失败) → 现有管线(无方案)。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from dataclasses import asdict, dataclass, field

from loguru import logger

# 引擎能力菜单（封闭词表）：与 app/services/output_templates、
# app/services/text_templates、app/services/packaging_templates 的注册 id
# 对齐；generate_director_plan 的提示词从这里取，校验器也从这里拒。
CAMERA_MOVES: tuple[str, ...] = ("static", "push_in", "pull_out", "pan")
SENTENCE_ROLES: tuple[str, ...] = ("hook", "point", "proof", "cta")
VISUAL_SOURCES: tuple[str, ...] = ("local", "stock", "ai")

DEFAULT_SUBTITLE_STYLE = "hot_quote"
DEFAULT_TRANSITION = "ZoomIn"
DEFAULT_TITLE_STYLE = "open_headline"

_TITLE_WINDOW_MAX_END_SEC = 5.0


@dataclass
class SentencePlan:
    """一句口播的处理方式。id 供 visuals 对位；实际时间轴 TTS 后回填。"""

    id: str
    text: str
    role: str = "point"
    emphasis: list[str] = field(default_factory=list)
    pause_after_sec: float = 0.4


@dataclass
class VisualPlan:
    """一句话配什么画面。source=ai 时 hint 进提示词导演；local/stock 是挑选意象。

    ``hint_en`` 是英文搜索词（库存素材搜索用，LLM 直出）；缺失时回落中文
    hint（搜不准总比不搜好），再缺整句回落老路径。
    """

    sentence_id: str
    source: str = "stock"
    hint: str = ""
    hint_en: str = ""
    camera: str = "static"


@dataclass
class DirectorPlan:
    """整条片的拍摄剪辑方案（内部合同）。缺省字段走包装模板。"""

    title_text: str = ""
    title_style_id: str = ""
    title_start_sec: float = 0.0
    title_end_sec: float = 3.0
    # 分段标题卡：[{"start_sec": 12.0, "lines": ["项目名", "风格"], "duration": 3.0}]
    title_segments: list[dict] = field(default_factory=list)
    # 贴纸分段时间：[{"start_sec": 12.0, "end_sec": 35.0}]
    sticker_segments: list[dict] = field(default_factory=list)
    # 关键词特效字幕：[{"keyword": "相辅相成", "style": "effect_yellow_quote"}]
    # 2026-10-11：AI从文案中提取重要关键词，触发大号装饰文字特效
    keyword_effects: list[dict] = field(default_factory=list)
    sentences: list[SentencePlan] = field(default_factory=list)
    visuals: list[VisualPlan] = field(default_factory=list)
    subtitle_style_id: str = ""
    transition: str = ""
    voice_template_id: str = ""
    packaging_id: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "DirectorPlan":
        sentences = [
            SentencePlan(
                id=str(item.get("id") or f"s{index + 1}"),
                text=str(item.get("text") or "").strip(),
                role=_clamp(item.get("role"), SENTENCE_ROLES, "point"),
                emphasis=[str(word) for word in (item.get("emphasis") or []) if word],
                pause_after_sec=_clamp_float(item.get("pause_after_sec"), 0.0, 2.0, 0.4),
            )
            for index, item in enumerate(data.get("sentences") or [])
            if str(item.get("text") or "").strip()
        ]
        visuals = [
            VisualPlan(
                sentence_id=str(item.get("sentence_id") or ""),
                source=_clamp(item.get("source"), VISUAL_SOURCES, "stock"),
                hint=str(item.get("hint") or "").strip(),
                hint_en=str(item.get("hint_en") or "").strip(),
                camera=_clamp(item.get("camera"), CAMERA_MOVES, "static"),
            )
            for item in data.get("visuals") or []
        ]
        title_start = _clamp_float(data.get("title_start_sec"), 0.0, 10.0, 0.0)
        title_end = _clamp_float(data.get("title_end_sec"), 1.0, 30.0, 3.0)
        if title_end <= title_start:
            title_end = min(title_start + 3.0, _TITLE_WINDOW_MAX_END_SEC + 10.0)
        return cls(
            title_text=str(data.get("title_text") or "").strip(),
            title_style_id=str(data.get("title_style_id") or "").strip(),
            title_start_sec=title_start,
            title_end_sec=title_end,
            title_segments=list(data.get("title_segments") or []),
            sticker_segments=list(data.get("sticker_segments") or []),
            sentences=sentences,
            visuals=visuals,
            subtitle_style_id=str(data.get("subtitle_style_id") or "").strip(),
            transition=str(data.get("transition") or "").strip(),
            voice_template_id=str(data.get("voice_template_id") or "").strip(),
            packaging_id=str(data.get("packaging_id") or "").strip(),
            keyword_effects=list(data.get("keyword_effects") or []),
        )


def _clamp(value, allowed: tuple[str, ...], default: str) -> str:
    text = str(value or "").strip()
    return text if text in allowed else default


def _clamp_float(value, low: float, high: float, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return min(max(number, low), high)


def plan_to_script(plan: DirectorPlan) -> str:
    """方案 → 口播全文（TTS 输入）：句间按 pause_after_sec 插停顿标记。"""
    parts: list[str] = []
    for sentence in plan.sentences:
        text = sentence.text.strip()
        if not text:
            continue
        parts.append(text)
        if sentence.pause_after_sec > 0:
            parts.append(f"[pause: {sentence.pause_after_sec:.1f}s]")
    return "".join(parts).replace("[pause: 0.0s]", "").strip()


def plan_to_visual_hints(plan: DirectorPlan) -> list[str]:
    """方案 → 逐句画面意象（按叙述顺序），供素材匹配/搜索词消费。"""
    hints: list[str] = []
    for visual in plan.visuals:
        hint = visual.hint.strip()
        if hint and hint not in hints:
            hints.append(hint)
    return hints


def plan_to_search_terms(plan: DirectorPlan) -> list[str]:
    """方案 → 逐句搜索词（按叙述顺序，库存素材搜索用）。

    每句一个词：优先英文 ``hint_en``（Pexels 等只认英文），缺了回落中文
    hint；整句都没有就跳过——调用方词数不足时回落老路径。
    """
    terms: list[str] = []
    for visual in plan.visuals:
        term = visual.hint_en.strip() or visual.hint.strip()
        if term:
            terms.append(term)
    return terms


def plan_visual_guides(plan: DirectorPlan) -> list[tuple[str, str] | None]:
    """方案 → 逐句（画面意象, 运镜）指导，按 sentences 顺序对位。

    供提示词导演逐句出镜头用：hint 参与画面描述、camera 替换运镜轮换。
    没有 visual 的句子给 None（导演走原轮换）。
    """
    by_id = {visual.sentence_id: visual for visual in plan.visuals}
    guides: list[tuple[str, str] | None] = []
    for sentence in plan.sentences:
        visual = by_id.get(sentence.id)
        if visual is None:
            guides.append(None)
            continue
        guides.append((visual.hint.strip(), visual.camera.strip() or "static"))
    return guides


def plan_sentence_hints(plan: DirectorPlan) -> list[str]:
    """按 sentences 顺序给每句的画面意象（没 visual 的句子空串）。"""
    by_id = {visual.sentence_id: visual for visual in plan.visuals}
    hints: list[str] = []
    for sentence in plan.sentences:
        visual = by_id.get(sentence.id)
        hints.append(visual.hint.strip() if visual is not None else "")
    return hints


def _label_of(material) -> str:
    """素材的可匹配标签：文件名业务词（存储名/UUID 名没有业务信号，空串）。"""
    stem = Path(str(getattr(material, "url", "") or "")).stem
    if re.fullmatch(r"(material-)?[0-9a-f]{16,}", stem or ""):
        return ""
    return re.sub(r"[_\-\s]+", "", stem or "")


def _hint_grams(hint: str) -> set[str]:
    text = re.sub(r"[\s，。！？、；：,.!?;:]+", "", str(hint or ""))
    if not text:
        return set()
    if len(text) == 1:
        return {text}
    return {text[index : index + 2] for index in range(len(text) - 1)}


def order_local_materials(materials, plan: DirectorPlan | None):
    """本地素材按句意内容对位（"门不对题"的最终解）：句意 ↔ 文件名业务词。

    逐句（方案顺序）挑最匹配的素材（2-gram 重合计分）；没有内容信号的
    句子按原顺序拿下一个素材，多余素材补尾。无方案/零命中时原样返回
    ——历史任务与用户手排顺序零破坏。
    """
    items = list(materials or [])
    if not items or plan is None:
        return items
    hints = plan_sentence_hints(plan)
    if not any(hints):
        return items
    labels = [_label_of(item) for item in items]
    used = [False] * len(items)
    ordered = []
    for hint in hints:
        grams = _hint_grams(hint)
        best, best_score = -1, 0
        if grams:
            for index, label in enumerate(labels):
                if used[index] or not label:
                    continue
                score = sum(1 for gram in grams if gram in label)
                if score > best_score:
                    best, best_score = index, score
        if best >= 0:
            used[best] = True
            ordered.append(items[best])
            continue
        for index in range(len(items)):
            if not used[index]:
                used[index] = True
                ordered.append(items[index])
                break
    for index, item in enumerate(items):
        if not used[index]:
            ordered.append(item)
    return ordered


def sync_plan_sentences(plan: DirectorPlan, edited_text: str) -> DirectorPlan:
    """用户在确认页改过文案后，把方案的 sentences 同步成改后的句子。

    句数对得上就原位替换（保住逐句 visual/role 指导）；对不上按句号重建
    （visual 按顺序对位，多退少补不发明）。emphasis 清空——改过的句子
    里哪些词该强调已经不是模型当时看的那句了。
    """
    edited = [
        part.strip()
        for part in re.split(r"[。！？!?\n]+", edited_text or "")
        if part.strip()
    ]
    if not edited:
        return plan
    if len(edited) == len(plan.sentences):
        for sentence, text in zip(plan.sentences, edited):
            sentence.text = text
            sentence.emphasis = []
        return plan
    plan.sentences = [
        SentencePlan(id=f"s{index + 1}", text=text) for index, text in enumerate(edited)
    ]
    for index, visual in enumerate(plan.visuals):
        visual.sentence_id = f"s{index + 1}" if index < len(edited) else ""
    plan.visuals = [
        visual for visual in plan.visuals if visual.sentence_id
    ]
    return plan


_DIRECTOR_SYSTEM_PROMPT = """# Role：短视频导演
给一条商家短视频出「拍摄剪辑方案」，只输出 JSON（不要解释、不要 markdown）。

## 纪律
1. 所有样式/手法字段只能从给出的菜单里选，不许发明。
2. 口播文案口语化、像真人说话：4~6 句，第一句是钩子，结尾自然收束。
3. emphasis 是句子里真正要强调的词（0~2 个，必须是句中原文）。
4. visuals.hint 是这句的画面意象（6~12 字，中文）；有实拍素材可选时偏 local。
5. 整条片一个感觉：字幕/转场服从包装模板的基调。
5a. 像真人剪辑师先听口播再下刀：每句只承担一个作用，钩子提出具体问题，
    随后给事实、过程或对比，最后自然落句；句子长短有变化，不把四句写成同一节奏。
5b. visuals 要与相邻句形成画面变化：全景交代场景、中景看动作、特写看证据；
    连续两句不要重复同一意象和同一运镜。实拍已有运动时选 static，
    只有稳定空镜才考虑轻推或横移，绝不每镜都加动画。
5c. pause_after_sec 依据语义停顿选择 0.2~0.7 秒；提问后的停顿可略长，
    证据和结论间留一点呼吸。转场以硬切为主，仅在叙事段落转换时使用模板允许的转场。
5d. 不为生动而编造人物、场景、评价或数据；素材看不到的行为不写成已发生事实。
6. 分段标题：长视频（>20秒）可按内容分段，每段开头给标题卡。
7. 贴纸时段：B-roll空镜时显示贴纸，人物口播时不显示。
8. 关键词特效：从文案中提取2~4个核心关键词（如"相辅相成""搭配顺心"），
   为每个关键词指定特效样式（effect_yellow_quote=黄字引号，effect_white_yellow=白黄字）。
   这些关键词出现时，屏幕中央会显示大号装饰文字特效。

## 输出 JSON 结构
{
  "title_text": "标题（12~20 字钩子）",
  "title_style_id": "<菜单>",
  "title_start_sec": 0, "title_end_sec": 3,
  "title_segments": [{"start_sec": 12, "lines": ["项目名", "风格"], "duration": 3}],
  "sticker_segments": [{"start_sec": 12, "end_sec": 35}],
  "keyword_effects": [{"keyword": "相辅相成", "style": "effect_yellow_quote"},
                      {"keyword": "搭配顺心", "style": "effect_white_yellow"}],
  "sentences": [{"id": "s1", "text": "…", "role": "hook|point|proof|cta",
                 "emphasis": ["…"], "pause_after_sec": 0.5}],
  "visuals": [{"sentence_id": "s1", "source": "local|stock|ai",
               "hint": "画面意象（中文 6~12 字）",
               "hint_en": "English search words (2~4 words)",
               "camera": "<菜单>"}],
  "subtitle_style_id": "<菜单>", "transition": "<菜单>",
  "voice_template_id": "", "packaging_id": ""
}
"""


def _build_director_prompt(
    subject: str,
    script_text: str,
    merchant_text: str,
    tone: str,
    packaging_id: str,
    packaging_desc: str,
    has_local_materials: bool,
    title_styles: tuple[str, ...],
    subtitle_styles: tuple[str, ...],
    transitions: tuple[str, ...],
    creative_mode_id: str = "",
) -> str:
    from app.services.creative_modes import get_mode

    creative_rule = ""
    if creative_mode_id:
        mode = get_mode(creative_mode_id)
        creative_rule = f"- 创作类型：{mode.name}；导演规则：{mode.direction}\n"
    source_hint = (
        "商家有实拍素材，visuals 优先 source=local。"
        if has_local_materials
        else "没有实拍素材，visuals 用 stock 或 ai。"
    )
    logistics_rules = ""
    if packaging_id in ("logistics_route", "logistics_yellow_blue"):
        color = "黄蓝" if packaging_id == "logistics_yellow_blue" else "红蓝"
        industry_note = (
            "这是一款通用撞色风格，不限定物流行业；画面意象和文案内容须按用户主题与已确认口播确定。"
            if packaging_id == "logistics_yellow_blue" else
            "这是物流实拍风格，画面与文案围绕真实运输服务。"
        )
        logistics_rules = (
            "## 双排撞色标题模板\n"
            f"{industry_note}"
            f"画面上方已有持续显示的两排{color}标题，不再安排 title_segments、"
            "sticker_segments 或 keyword_effects，三者输出空数组。"
            "口播一小句只讲一个意思，建议每句 6~10 个汉字，最长 16 个；"
            "用逗号、句号按自然停顿断句，不写一口气读完的长段。"
            "字幕通常一排，最多两排；不要让文字遮住上方两排标题。"
            "路线、报价、店名、电话只可逐字使用商家档案中已有的信息，"
            "档案没有就不写；不写点赞、关注、收藏、私信等引导。\n"
            "## 紧扣主题（跑题零容忍）\n"
            "用户给的主题是什么，口播就讲什么，一句都不许跑题。"
            "若主题是三种做法，就讲清三种做法与差异，不带入无关卖点。"
            "title_text 必须从主题与口播提炼具体钩子（12~20字），"
            "不许写放之四海皆准的空泛标题。\n"
        )
    system_prompt = _DIRECTOR_SYSTEM_PROMPT
    return (
        f"{system_prompt}\n"
        f"{logistics_rules}"
        f"## 输入\n"
        f"- 主题：{subject}\n"
        f"- 已确认口播全文：{script_text or '尚未提供，请在本次方案里写完整口播'}\n"
        "- 标题必须概括主题与已确认口播，意思完整、不能半句截断；"
        "不得新造店名、路线、价格、电话或承诺。\n"
        f"- 这家店：{merchant_text or '通用'}\n"
        f"- 口气：{tone or '不限'}\n"
        f"- 风格基调（包装模板）：{packaging_desc or '不限'}\n"
        f"- {source_hint}\n"
        f"{creative_rule}"
        f"## 菜单\n"
        f"- title_style_id：{', '.join(title_styles)}\n"
        f"- subtitle_style_id：{', '.join(subtitle_styles)}\n"
        f"- transition：{', '.join(transitions)}\n"
        f"- camera：{', '.join(CAMERA_MOVES)}\n"
    )


def _extract_json(raw: str) -> dict:
    """从模型回复里抠出 JSON 对象（容忍 ```json 围栏与前后废话）。"""
    text = str(raw or "").strip()
    if not text:
        return {}
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            return {}
        text = text[start : end + 1]
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def generate_director_plan(
    subject: str,
    *,
    script_text: str = "",
    merchant_text: str = "",
    tone: str = "",
    packaging_id: str = "",
    packaging_desc: str = "",
    has_local_materials: bool = False,
    title_styles: tuple[str, ...] = (DEFAULT_TITLE_STYLE,),
    subtitle_styles: tuple[str, ...] = (DEFAULT_SUBTITLE_STYLE,),
    transitions: tuple[str, ...] = (DEFAULT_TRANSITION,),
    creative_mode_id: str = "",
    llm_fn=None,
    max_attempts: int = 2,
) -> DirectorPlan | None:
    """生成剪辑指导方案；失败返回 None（调用方降级为"只出文案"老路径）。

    ``llm_fn(prompt) -> str`` 便于测试注入；默认走 llm._generate_response。
    至多尝试 max_attempts 次，坏 JSON / 空文案算失败。
    """
    prompt = _build_director_prompt(
        subject=subject,
        script_text=script_text,
        merchant_text=merchant_text,
        tone=tone,
        packaging_id=packaging_id,
        packaging_desc=packaging_desc,
        has_local_materials=has_local_materials,
        title_styles=title_styles,
        subtitle_styles=subtitle_styles,
        transitions=transitions,
        creative_mode_id=creative_mode_id,
    )
    if llm_fn is None:
        from app.services import llm as llm_module

        _fast = llm_module.fast_model_override()
        llm_fn = lambda prompt: llm_module._generate_response(  # noqa: E731
            prompt, model_override=_fast
        )
    for attempt in range(max_attempts):
        try:
            raw = llm_fn(prompt)
        except Exception as exc:  # noqa: BLE001 - 方案失败不挡出片
            logger.warning(f"director plan call failed (attempt {attempt + 1}): {exc}")
            continue
        data = _extract_json(raw)
        if not data:
            logger.warning(f"director plan returned no JSON (attempt {attempt + 1})")
            continue
        plan = DirectorPlan.from_dict(data)
        if not plan.sentences:
            logger.warning(f"director plan has no sentences (attempt {attempt + 1})")
            continue
        plan.packaging_id = str(packaging_id or "").strip()
        if plan.packaging_id in ("logistics_route", "logistics_yellow_blue"):
            if any(
                len(sentence.text) > 16
                or re.search(r"点赞|关注|收藏|私信|加微信|限时", sentence.text)
                for sentence in plan.sentences
            ):
                logger.warning(
                    f"logistics director script needs short compliant sentences "
                    f"(attempt {attempt + 1})"
                )
                continue
            # 双排标题是模板的固定视觉结构，不允许导演方案再叠加文字卡。
            plan.title_segments = []
            plan.sticker_segments = []
            plan.keyword_effects = []
        return plan
    return None
