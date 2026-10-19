"""一键追爆款：AI 找同行爆款参照 → 改写成这家店自己的文案。

数据链路说明（产品负责人 2026-10-07 需求）：
- 默认走已配置的大模型产出「最近 30 天该行业同业短视频跑得最好的文案参照」。
  供应商有联网能力时会带回真实热文，没有的给出代表性参照；界面明确标注
  「AI 整理」，不冒充实时爬取结果。
- 真实网页搜索接入点已预留（``fetch_trending_posts`` 的来源扩展位）：
  接博查/搜索类 API 即可换成真抓取，但需要新的外部 Key——按阻塞项规则
  抛回产品负责人，不在本批落地。

与 ``viral_reference``（做视频页粘贴单条参照）的关系：那条链路是「用户自己
带来参照」，本模块是「AI 帮用户找参照」；改写阶段共用同一套合规边界——
只学手法（钩子/节奏/结构/情绪），不抄原句、原数字、原品牌名。
"""
from __future__ import annotations

import json
import re
from time import perf_counter
from typing import Any

from loguru import logger

from app.services import llm

DEFAULT_POST_COUNT = 8
MIN_POST_COUNT = 3
MAX_POST_COUNT = 12
MAX_KEYWORD_LENGTH = 60
MAX_BUSINESS_CONTEXT_LENGTH = 1200
MAX_REFERENCE_POSTS = 5
MAX_POST_TEXT_LENGTH = 600

# 卡片字段（WebUI 与测试共用的稳定契约）：
# id: 稳定序号 t1..tn；title/platform/hook/reason: 展示元信息；
# content: 文案全文；source: "ai"（预留 "web" 真实搜索来源）。
_POST_FIELDS = ("title", "content", "platform", "hook", "reason")


def _clamp_count(count: int) -> int:
    try:
        value = int(count)
    except (TypeError, ValueError):
        return DEFAULT_POST_COUNT
    return max(MIN_POST_COUNT, min(MAX_POST_COUNT, value))


def _clean_text(value, max_length: int) -> str:
    text = str(value or "").strip()
    # 卡片文案里不允许出现 markdown 装饰，避免渲染层当 HTML 解析。
    text = text.replace("*", "").replace("#", "")
    return text[:max_length]


def build_trending_posts_prompt(
    keyword: str,
    business_context: str = "",
    count: int = DEFAULT_POST_COUNT,
    language: str = "",
) -> str:
    """组装「找同行爆款参照」的提示词：JSON 数组输出，字段固定。"""
    keyword = _clean_text(keyword, MAX_KEYWORD_LENGTH)
    count = _clamp_count(count)
    business_context = _clean_text(
        business_context, MAX_BUSINESS_CONTEXT_LENGTH
    )
    language_line = ""
    if language:
        language_line = f"\n- 输出语言：{language}"

    return f"""
# Role: 同行爆款内容研究员

## Goals:
围绕「{keyword}」这个方向，找出最近 30 天里同行业短视频账号跑得最好的 {count} 条文案，
整理成参照卡片供商家借鉴。

## Constrains:
1. 只输出一个 json 数组，别的什么都不要输出（不要解释、不要 markdown 代码块）。
2. 每个元素是一个对象，字段固定为：
   {{"title": "视频标题", "content": "完整口播文案", "platform": "平台名", "account": "发布账号昵称", "hook": "开头钩子类型", "reason": "一句话说明它为什么火"}}
3. content 必须是完整可读的口播文案（不是摘要），每条 60~150 字。
4. {count} 条覆盖不同的钩子手法和内容角度，不要同质化；title 不重复。
5. hook 用短语概括开头 3 秒的抓人手法（如：反常识提问、价格冲突、场景代入）。
6. reason 讲清这条为什么跑得动（钩子/情绪/利益点），不超过 30 字。
7. 只整理真实存在的常见爆款形态，不虚构夸张数据。
{language_line}

## Context:
### 同行关键词
{keyword}

### 我这家店的情况（改写阶段要用，找参照时优先覆盖同业态）
{business_context or "（未提供，按关键词行业通用爆款找）"}
""".strip()


def parse_trending_posts(response: str) -> list[dict[str, Any]]:
    """解析模型返回的 JSON 数组为卡片列表；解析失败返回空列表。

    容错两级：先按标准 JSON 解析；失败再从文本里抽取最外层 ``[...]``。
    """
    if not response or response.startswith("Error: "):
        return []
    text = llm._strip_code_fence(response.strip())
    raw_posts: Any = None
    try:
        raw_posts = json.loads(text)
    except Exception:
        match = re.search(r"\[.*]", text, re.DOTALL)
        if match:
            try:
                raw_posts = json.loads(match.group())
            except Exception as exc:
                logger.warning(f"trending posts fallback parse failed: {exc}")
    if not isinstance(raw_posts, list):
        return []

    posts: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for raw in raw_posts:
        if not isinstance(raw, dict):
            continue
        title = _clean_text(raw.get("title"), 80)
        content = _clean_text(raw.get("content"), MAX_POST_TEXT_LENGTH)
        if not title or not content:
            continue
        if title in seen_titles:
            continue
        seen_titles.add(title)
        posts.append(
            {
                "id": f"t{len(posts) + 1}",
                "title": title,
                "content": content,
                "platform": _clean_text(raw.get("platform"), 20) or "短视频",
                "account": _clean_text(raw.get("account"), 30) or "未知账号",
                "hook": _clean_text(raw.get("hook"), 40),
                "reason": _clean_text(raw.get("reason"), 60),
                "source": "ai",
            }
        )
    return posts


def fetch_trending_posts(
    keyword: str,
    business_context: str = "",
    count: int = DEFAULT_POST_COUNT,
    language: str = "",
    app_config=None,
) -> list[dict[str, Any]]:
    """抓取同行爆款参照卡片。失败返回空列表，由界面层提示重试。"""
    keyword = _clean_text(keyword, MAX_KEYWORD_LENGTH)
    if not keyword:
        return []
    prompt = build_trending_posts_prompt(
        keyword=keyword,
        business_context=business_context,
        count=count,
        language=language,
    )
    count = _clamp_count(count)
    posts: list[dict[str, Any]] = []
    started = perf_counter()
    for attempt in range(llm._max_retries):
        try:
            response = llm._generate_response(
                prompt,
                app_config=app_config,
                model_override=llm.fast_model_override(app_config),
            )
            posts = parse_trending_posts(response)
            if posts:
                break
            if response and response.startswith("Error: "):
                break  # 服务顺序已在 llm 内完整尝试，别把整串再跑一遍。
            logger.warning(
                f"trending posts unparsable on attempt {attempt + 1}"
            )
        except Exception as exc:
            logger.warning(f"fetch trending posts failed: {exc}")
        if attempt < llm._max_retries - 1:
            logger.warning(f"retrying trending posts fetch: {attempt + 1}")
    if len(posts) > count:
        posts = posts[:count]
    logger.info(f"trending posts fetched: count={len(posts)} elapsed={perf_counter() - started:.2f}s")
    return posts


def build_rewrite_prompt(
    posts: list[dict[str, Any]],
    keyword: str,
    business_context: str = "",
    language: str = "",
) -> str:
    """组装「把挑中的爆款改写成我的文案」的提示词。"""
    keyword = _clean_text(keyword, MAX_KEYWORD_LENGTH)
    business_context = _clean_text(
        business_context, MAX_BUSINESS_CONTEXT_LENGTH
    )
    references = []
    for post in (posts or [])[:MAX_REFERENCE_POSTS]:
        title = _clean_text(post.get("title"), 80)
        content = _clean_text(post.get("content"), MAX_POST_TEXT_LENGTH)
        if title or content:
            references.append(f"- 标题：{title}\n  文案：{content}")
    reference_block = "\n".join(references)
    language_line = ""
    if language:
        language_line = f"\n- 输出语言：{language}"

    return f"""
# Role: 短视频文案改写师

## Goals:
下面是商家从同行爆款里挑中的参照。学它们的手法，写一条**这家店自己的**
口播文案，可以直接拿去逐字配音出片。

## Constrains:
1. 只输出改写后的文案正文，不要标题、解释或任何格式符号。
2. **只学手法，不抄内容**：参照的开头钩子方式、句子节奏、情绪推进可以学；
   原句、原数字、原品牌名、原活动一律不许出现在输出里。
3. 内容必须换成这家店的真实业务：卖点、客群、行动召唤都以「我的店」为准。
4. 总长 60~130 字，3~5 个短句，每句一口气能读完。
5. 第一句必须是钩子：陌生观众刷到 3 秒内想继续听。
6. 最后一句给一个明确的下一步动作（到店/私信/点击等，用店里已有的行动召唤）。
7. 删掉所有不带信息的空话（“品质有保障”“值得信赖”）。
8. 连续两句结构不许雷同，长短句交错。
{language_line}

## Context:
### 我这家店
{business_context or "（未提供，围绕关键词写得通用一些）"}

### 同行关键词
{keyword}

### 挑中的爆款参照（只学手法）
{reference_block or "（无）"}
""".strip()


def rewrite_trending_posts(
    posts: list[dict[str, Any]],
    keyword: str,
    business_context: str = "",
    language: str = "",
    app_config=None,
) -> str:
    """把挑中的爆款参照改写成这家店自己的文案。失败返回空字符串。"""
    references = [p for p in (posts or []) if isinstance(p, dict)]
    if not references:
        return ""
    keyword = _clean_text(keyword, MAX_KEYWORD_LENGTH)
    if not keyword:
        return ""
    prompt = build_rewrite_prompt(
        posts=references,
        keyword=keyword,
        business_context=business_context,
        language=language,
    )
    script = ""
    started = perf_counter()
    for attempt in range(llm._max_retries):
        try:
            response = llm._generate_response(
                prompt,
                app_config=app_config,
                model_override=llm.fast_model_override(app_config),
            )
            if response and not response.startswith("Error: "):
                script = _clean_text(response, 2000)
                if script:
                    break
            if response and response.startswith("Error: "):
                break
        except Exception as exc:
            logger.warning(f"rewrite trending posts failed: {exc}")
        if attempt < llm._max_retries - 1:
            logger.warning(f"retrying trending rewrite: {attempt + 1}")
    if script:
        logger.success(f"trending rewrite completed: elapsed={perf_counter() - started:.2f}s")
    return script
