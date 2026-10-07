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
