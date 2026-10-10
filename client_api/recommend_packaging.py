"""主题框 → 包装模板推荐（包装层 helper）。

为什么在包装层
--------------
引擎 `template_matcher._heuristic_category` 只识别 4 类（quote/seeding/knowledge/
story），home_vlog 是更细分的家居口播场景——它在 `app/services/packaging_templates.py`
注册完整，但 `_heuristic_category` 看不到它，所以 auto 模式**永远**不会自动选到
home_vlog。包装层这段就是补这个洞：当用户用「auto + 主题命中家居关键词」时，
直接落 home_vlog，让一键模式真的能"一键家居口播"。

不做的事
--------
- 不动引擎（AGENTS.md 60c58e6 放开后允许动，但 home_vlog 路由逻辑属于包装层职责，
  放这里耦合面更小）
- 不修改 home_vlog 的注册条目本身（`app/services/packaging_templates.py`）
- 不影响精细模式（用户在向导里手动选了 home_vlog，本 helper 是 noop）
"""

from __future__ import annotations

# 与 app/services/packaging_templates.py::_CATEGORY_KEYWORDS["home_vlog"] 同源。
# 引擎侧加了新关键词时，本列表也要同步；这里独立维护是因为包装层不准反向
# import 引擎未公开字段。
_HOME_VLOG_TOPIC_KEYWORDS: tuple[str, ...] = (
    "家居成品", "家具", "家电", "家具推荐", "成品家具",
    "家具成品", "家居", "床", "沙发", "餐桌", "衣柜",
    "茶几", "书桌", "橱柜", "收纳", "实木", "装修",
)

# 优先级：AUTO 模式下「明确命中 home_vlog 关键词」会优先生效；命中多个其它类
# 别（如 beat_story 全屋/定制）时，**不抢推荐**——让 user 精细模式有空间。
# 因此判定函数保守一点：必须含家居信号词（家具/床/沙发/餐桌 等具体物件词）。
_HOME_VLOG_REQUIRED_HITS: tuple[str, ...] = (
    "家具", "家居", "床", "沙发", "餐桌", "衣柜", "茶几", "书桌", "橱柜", "家电", "实木",
)


def is_home_vlog_topic(subject: str) -> bool:
    """主题框是否命中家居口播信号。"""
    text = str(subject or "").strip()
    if not text:
        return False
    return any(kw in text for kw in _HOME_VLOG_REQUIRED_HITS)


def recommend_packaging_for_subject(subject: str, requested: str) -> str:
    """包装层智能推荐入口：
    - ``requested`` 已是具体模板（含 home_vlog）→ 原样返回
    - ``requested == "auto"`` + 主题命中 home_vlog → 返回 "home_vlog"
    - 其它情况 → 原样返回（让引擎走 auto / 指定的模板）

    返回值是模板 ID，调用方直接写回 ``params.packaging_template``。
    """
    req = str(requested or "").strip().lower()
    if not req or req == "auto":
        if is_home_vlog_topic(subject):
            return "home_vlog"
    return req or "auto"
