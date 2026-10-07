"""素材回显网格组件：做视频主页面「这条片子会用到哪些画面」。

显示上限、首格添加入口、就地移除/预览都在这里；封面渲染与回调由调用方注入，
因此本模块不依赖 Main（见 docs/ARCHITECTURE.md §10）。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

# 主页面素材回显的显示上限（超出部分进选材弹窗管理，见 PRD 4.2.1）。
ECHO_MAX_CARDS = 10
ECHO_COLUMNS = 5


def render_echo_grid(
    st,
    tr: Callable[[str], str],
    *,
    assets: Sequence,
    max_cards: int = ECHO_MAX_CARDS,
    on_add: Callable[[], None],
    on_remove: Callable[[str], None],
    on_preview: Callable[[str], None],
    cover_html: Callable[[object], str],
    add_tile: bool = True,
) -> None:
    """素材回显网格：第一格「添加素材」入口 + 已选素材封面卡（上限 max_cards）。

    ``on_add`` 打开选材弹窗（复用既有弹窗与逻辑），选好后调用方刷新页面即
    可回显；超出上限的数量以提示文案告知，管理动作一律进弹窗。
    """
    total = len(assets)
    if total == 0 and not add_tile:
        st.caption(tr("No Materials Selected Hint"))
        return
    if total > max_cards:
        st.caption(
            tr("Materials More In Dialog").format(count=total - max_cards)
        )
    cells = []
    if add_tile:
        # 第一格固定为「添加素材」入口：核心控件必须在视线焦点上（PRD 4.2.1）。
        cells.append(("add", None))
    cells.extend(("asset", asset) for asset in assets[:max_cards])
    rows = [cells[i : i + ECHO_COLUMNS] for i in range(0, len(cells), ECHO_COLUMNS)]
    for row in rows:
        columns = st.columns(ECHO_COLUMNS, gap="small")
        for column, (kind, payload) in zip(columns, row):
            with column:
                if kind == "add":
                    with st.container(key="material_echo_add_tile"):
                        st.markdown(
                            f'<div class="inzir-echo-add">'
                            f'<span class="inzir-echo-add-plus">＋</span>'
                            f'<span class="inzir-echo-add-label">{tr("Add Materials")}</span>'
                            f"</div>",
                            unsafe_allow_html=True,
                        )
                        st.button(
                            " ",
                            key="material_echo_add_hit",
                            on_click=on_add,
                        )
                    continue
                asset = payload
                with st.container(border=True, key=f"material_echo_{asset.id}"):
                    st.markdown(cover_html(asset), unsafe_allow_html=True)
                    st.markdown(
                        f'<div class="inzir-pick-name">{asset.name}</div>',
                        unsafe_allow_html=True,
                    )
                    action_cols = st.columns(2, gap="small")
                    with action_cols[0]:
                        st.button(
                            tr("Remove Material"),
                            key=f"material_echo_remove_{asset.id}",
                            on_click=on_remove,
                            args=(asset.id,),
                            use_container_width=True,
                        )
                    with action_cols[1]:
                        if st.button(
                            tr("Material Preview"),
                            key=f"material_echo_preview_{asset.id}",
                            use_container_width=True,
                        ):
                            on_preview(asset.id)


def render_pick_grid(
    st,
    tr: Callable[[str], str],
    *,
    assets: Sequence,
    selected_ids: Sequence[str],
    on_toggle: Callable[[str], None],
    on_add: Callable[[], None],
    cover_html: Callable[[object, bool], str],
    max_cards: int = ECHO_MAX_CARDS,
    total: int = 0,
    key_prefix: str = "quick_material",
) -> None:
    """原型形态的素材点选网格（v3）：第一格「添加素材」+ 整卡可点选的封面卡。

    点整卡即选中/取消——透明覆盖按钮铺满整卡（inset:0，点击面就是卡片本体，
    不靠魔法数字对齐）；选中态写进容器键（`{key}_card_{id}_{sel|off}`），
    CSS 给整卡蓝框 + 对勾角标，选中反馈一眼可见。``max_cards`` 是主页面
    显示上限，超出的进选材弹窗管理（PRD 4.2.1）。
    """
    selected_set = set(selected_ids)
    visible = [a for a in assets if a.id in selected_set][:max_cards]
    slots = max(0, max_cards - len(visible))
    for asset in assets:
        if slots <= 0:
            break
        if asset.id not in selected_set:
            visible.append(asset)
            slots -= 1
    hidden = max(0, total - len(visible))
    if hidden:
        st.caption(tr("Materials More In Dialog").format(count=hidden))

    cells = [("add", None)]
    cells.extend(("asset", asset) for asset in visible)
    rows = [cells[i : i + ECHO_COLUMNS] for i in range(0, len(cells), ECHO_COLUMNS)]
    for row in rows:
        columns = st.columns(ECHO_COLUMNS, gap="small")
        for column, (kind, payload) in zip(columns, row):
            with column:
                if kind == "add":
                    with st.container(key=f"{key_prefix}_add_tile"):
                        st.markdown(
                            f'<div class="inzir-echo-add">'
                            f'<span class="inzir-echo-add-plus">＋</span>'
                            f'<span class="inzir-echo-add-label">{tr("Add Materials")}</span>'
                            f'<span class="inzir-echo-add-sub">{tr("Materials Drag Hint")}</span>'
                            f"</div>",
                            unsafe_allow_html=True,
                        )
                        st.button(
                            " ",
                            key=f"{key_prefix}_add_hit",
                            on_click=on_add,
                        )
                    continue
                asset = payload
                selected = asset.id in selected_set
                # 稳定容器键（原因见 create_wizard 注释）：选中态由封面 HTML 的
                # .sel 内层类呈现，不进键名。
                with st.container(border=True, key=f"{key_prefix}_card_{asset.id}"):
                    st.markdown(cover_html(asset, selected), unsafe_allow_html=True)
                    st.button(
                        " ",
                        key=f"{key_prefix}_hit_{asset.id}",
                        on_click=on_toggle,
                        args=(asset.id,),
                        disabled=not asset.is_available,
                    )
