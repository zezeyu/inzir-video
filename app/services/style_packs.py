"""成片风格包：全 AI 广告的「模板」——画面风格从模板转移到提示词。

风格包不是包装模板（字幕 / 转场 / 配乐留给后期三件套），而是灌进每一个
镜头提示词的风格锚点（画风 / 运镜 / 调色词），保证一条片子里所有镜头是
同一个「导演」拍的。产品决策见 docs/PENDING_CONFIRMATIONS.md §十一。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StylePack:
    """一个风格包：展示文案键 + 提示词风格锚点。"""

    id: str
    name_key: str
    desc_key: str
    anchor: str


STYLE_PACKS: dict[str, StylePack] = {
    pack.id: pack
    for pack in (
        StylePack(
            id="cinematic",
            name_key="Style Pack Cinematic",
            desc_key="Style Pack Cinematic Desc",
            anchor=(
                "cinematic film still, dramatic lighting, shallow depth of field, "
                "rich filmic color grade, slow deliberate camera movement, "
                "high detail, realistic textures"
            ),
        ),
        StylePack(
            id="docu",
            name_key="Style Pack Docu",
            desc_key="Style Pack Docu Desc",
            anchor=(
                "documentary realism, natural available light, handheld camera, "
                "authentic everyday scene, true-to-life colors, candid framing"
            ),
        ),
        StylePack(
            id="bright",
            name_key="Style Pack Bright",
            desc_key="Style Pack Bright Desc",
            anchor=(
                "bright commercial lifestyle footage, soft daylight, airy colors, "
                "gentle push-in camera, clean modern interior, cheerful mood"
            ),
        ),
        StylePack(
            id="clean",
            name_key="Style Pack Clean",
            desc_key="Style Pack Clean Desc",
            anchor=(
                "clean corporate commercial shot, even studio lighting, crisp focus, "
                "neutral color palette, steady smooth camera, minimal background"
            ),
        ),
    )
}

DEFAULT_STYLE_PACK_ID = "cinematic"


def style_pack_option_ids() -> tuple[str, ...]:
    """风格包选项顺序（展示顺序即此）。"""
    return tuple(STYLE_PACKS)


def get_style_pack(pack_id: str | None) -> StylePack:
    """按 id 取风格包；未知 / 空值回落默认，不抛错（历史任务安全）。"""
    return STYLE_PACKS.get(str(pack_id or ""), STYLE_PACKS[DEFAULT_STYLE_PACK_ID])


def anchor_for(pack_id: str | None) -> str:
    """风格锚点（进镜头提示词）。"""
    return get_style_pack(pack_id).anchor
