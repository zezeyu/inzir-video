"""做视频四步向导的纯渲染组件（WebUI 组件化第一刀）。

设计约束（docs/ARCHITECTURE.md §10）：

- 不 import webui.Main——Main.py 末尾的 ``_render_application()`` 裸调用会让
  import 变成递归执行；共享能力由调用方注入；
- Streamlit 的 ``st`` 与翻译函数 ``tr`` 作为参数传入：守护测试用假 st 执行
  渲染函数，注入式签名让测试与生产共用同一份代码；
- 只做渲染与控件排布，业务决策（用什么素材、怎么提交）留在 Main 编排层。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

# 四步向导步骤名的文案键；调用方 tr() 翻译后传给 step_bar。
WIZARD_STEP_LABEL_KEYS = (
    "Wizard Step Materials",
    "Wizard Step Script",
    "Wizard Step Packaging",
    "Wizard Step Export",
)

WIZARD_TOTAL_STEPS = len(WIZARD_STEP_LABEL_KEYS)

# 素材来源二选一的取值（quick_material_pickup 会话键的值域）。
SOURCE_MINE = "mine"
SOURCE_AI = "ai"
# 全 AI 广告档（PRD 4.2.2）：画面全由 AI 按台词逐句生成，按用量报价。
SOURCE_AI_GENERATE = "ai_generate"

_SOURCE_OPTIONS = (
    (SOURCE_MINE, "Wizard Source Mine", "Wizard Source Mine Hint"),
    (SOURCE_AI, "Wizard Source AI", "Wizard Source AI Hint"),
    (SOURCE_AI_GENERATE, "Wizard Source AI Generate", "Wizard Source AI Generate Hint"),
)


def step_bar(st, labels: Sequence[str], current: int) -> None:
    """步骤条（v3 原型视觉）：序号圆点在上、名称在下、连接线相连。

    当前步 = 蓝色实心圆 + 高亮文字；走过的步 = 绿色对勾 + 弱化文字；
    未到的步 = 灰圈灰字。点步骤条不做跳转（步进由卡内按钮负责）。
    """
    total = len(labels)
    cells = []
    for index in range(1, total + 1):
        if index == current:
            state = "now"
        elif index < current:
            state = "done"
        else:
            state = ""
        label = labels[index - 1] if index - 1 < len(labels) else ""
        badge = "✓" if index < current else str(index)
        connector = '<span class="inzir-wiz-conn"></span>' if index > 1 else ""
        cells.append(
            f"{connector}"
            f'<div class="inzir-wiz-step {state}">'
            f'<span class="inzir-wiz-step-num">{badge}</span>'
            f'<span class="inzir-wiz-step-lbl">{label}</span>'
            f"</div>"
        )
    st.markdown(
        f'<div class="inzir-wiz-steps">{"".join(cells)}</div>',
        unsafe_allow_html=True,
    )


def summary_strip(st, items: Sequence[str]) -> None:
    """已选摘要条：这条视频当前配了什么，一行看全。"""
    chips = "".join(
        f'<span class="inzir-wiz-chip">{item}</span>' for item in items if item
    )
    if not chips:
        return
    st.markdown(
        f'<div class="inzir-wiz-summary">{chips}</div>',
        unsafe_allow_html=True,
    )


def question(st, title: str, hint: str = "") -> None:
    """步骤问题标题：一屏一个问题，说明最多一行。"""
    hint_html = f'<p class="inzir-wiz-hint">{hint}</p>' if hint else ""
    st.markdown(
        f'<div class="inzir-wiz-q">{title}</div>{hint_html}',
        unsafe_allow_html=True,
    )


def step_card(st, step_index: int, current: int, key_prefix: str = "quick_wizard"):
    """分步卡片容器：当前步展开，其余步 CSS 隐藏但保留 DOM（回归测试兼容）。"""
    state = "open" if step_index == current else "hidden"
    return st.container(key=f"{key_prefix}_step_card_{step_index}_{state}")


def source_choice(
    st,
    tr: Callable[[str], str],
    *,
    current: str,
    key_prefix: str = "wizard_source",
    on_select: Callable[[str], None],
) -> None:
    """素材来源二选一（v3 原型的大选择卡）：点整张卡即切换来源。

    覆盖按钮沿用素材点选卡的透明按钮手法（键名定位 + CSS 绝对定位盖满卡片），
    卡片视觉与选中态由 HTML 提供。
    """
    columns = st.columns([1] * len(_SOURCE_OPTIONS), gap="medium")
    for column, (value, title_key, hint_key) in zip(columns, _SOURCE_OPTIONS):
        selected = current == value
        state_class = "inzir-wiz-source-on" if selected else "inzir-wiz-source-off"
        # 选中态画在卡内（稳定容器键——键名随状态变会让元素在两次 run 间漂移，
        # 引发僵尸控件键崩溃）：整卡蓝框 + 底色 + 实心圆点，反馈一眼可见（v3）。
        radio = (
            '<span class="inzir-wiz-radio inzir-wiz-radio-on"></span>'
            if selected
            else '<span class="inzir-wiz-radio"></span>'
        )
        with column:
            with st.container(key=f"{key_prefix}_{value}"):
                st.markdown(
                    f'<div class="inzir-wiz-source {state_class}">{radio}'
                    f'<div class="inzir-wiz-source-body">'
                    f'<div class="inzir-wiz-source-title">{tr(title_key)}</div>'
                    f'<div class="inzir-wiz-source-hint">{tr(hint_key)}</div>'
                    f"</div></div>",
                    unsafe_allow_html=True,
                )
                st.button(
                    " ",
                    key=f"{key_prefix}_hit_{value}",
                    on_click=on_select,
                    args=(value,),
                )
