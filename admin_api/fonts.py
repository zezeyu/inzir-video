"""网页字体：子集化 + 授权替换映射。

背景：模板样式卡片必须按模板真实字体渲染（PRD 5.4 硬性要求），但
``resource/fonts`` 里的微软雅黑/华文黑体是系统字体，云端再分发不在商用
授权范围内 —— 按产品负责人确认，字幕主力字替换为思源黑体（OFL 免费商用），
标题条字体多为厂商免费商用字体，先原样使用（授权清单见
docs/PENDING_CONFIRMATIONS.md）。

每个字体子集化到固定示例文案所需字形（卡片文案是固定的），产出 woff2
（几 KB 级），启动时按需重建。
"""

from __future__ import annotations

from pathlib import Path

from admin_api import config

SOURCE_DIR = Path(__file__).resolve().parent.parent / "resource" / "fonts"
OUT_DIR = config.FONTS_SERVE_DIR

# 桌面字体文件 → 替换后的源字体（授权安全）
SUBSTITUTIONS = {
    "MicrosoftYaHeiBold.ttc": "SourceHanSansCN-Bold.otf",
    "MicrosoftYaHeiNormal.ttc": "SourceHanSansCN-Medium.otf",
    "STHeitiLight.ttc": "SourceHanSansCN-Medium.otf",
    "STHeitiMedium.ttc": "SourceHanSansCN-Bold.otf",
}

# 参与网页渲染的字体（源文件 → CSS font-family）
WEB_FONTS: dict[str, str] = {
    "SourceHanSansCN-Bold.otf": "InzirCardSansBold",
    "SourceHanSansCN-Medium.otf": "InzirCardSansMedium",
    "SourceHanSerifCN-Bold.otf": "InzirCardSerifBold",
    "SmileySans-Oblique.otf": "SmileySans",
    "DouyinSansBold.otf": "DouyinSansBold",
    "AlimamaDongFangDaKai-Regular.otf": "AlimamaDongFangDaKai",
    "ZCOOLQingKeHuangYou-Regular.ttf": "ZCOOLQingKeHuangYou",
    "YunFengFeiYun.ttf": "YunFengFeiYun",
    "MaokenAssortedSans.otf": "MaokenAssortedSans",
}

# 固定示例文案（PRD 5.4/附录 A）+ ASCII + 常用中文标点，子集字符集
SAMPLE_CHARS = (
    "今日推荐这款好物"
    "新店开业全场折"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    " ，。！？：；、·…—～×%()+-=[]{}<>/\\|~‘’“”「」（）："
)


def resolve_source(font_name: str) -> Path | None:
    """桌面字体文件名 → 实际参与网页渲染的字体文件（含替换）。"""
    if not font_name:
        return None
    effective = SUBSTITUTIONS.get(font_name, font_name)
    path = SOURCE_DIR / effective
    return path if path.is_file() else None


def web_font_family(font_name: str) -> str:
    """枚举字典用：网页 font-family；未知字体返回空串（前端用默认字族）。"""
    path = resolve_source(font_name)
    if path is None:
        return ""
    return WEB_FONTS.get(path.name, "")


def _subset(source: Path, dest: Path) -> None:
    from fontTools import subset

    options = subset.Options()
    options.flavor = "woff2"  # type: ignore[assignment]
    options.layout_features = ["*"]  # type: ignore[assignment]
    options.name_IDs = ["*"]  # type: ignore[list-item]
    options.notdef_outline = True
    font = subset.load_font(str(source), options, lazy=False)
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(text=SAMPLE_CHARS)
    subsetter.subset(font)
    dest.parent.mkdir(parents=True, exist_ok=True)
    subset.save_font(font, str(dest), options)


def ensure_web_fonts() -> list[str]:
    """生成缺失/过期的字体子集，返回产出的文件名列表。"""
    config.ensure_dirs()
    built: list[str] = []
    for source_name, family in WEB_FONTS.items():
        source = SOURCE_DIR / source_name
        if not source.is_file():
            continue
        dest = OUT_DIR / f"{source_name}.woff2"
        if dest.is_file() and dest.stat().st_mtime >= source.stat().st_mtime:
            continue
        try:
            _subset(source, dest)
            built.append(dest.name)
        except Exception as exc:  # 字体失败不能拖垮启动，卡片降级系统字族
            import logging

            logging.getLogger("admin_api.fonts").warning(
                "font subset failed: %s -> %s", source_name, exc
            )
    return built


def web_fonts_payload() -> list[dict]:
    """{family, url} 列表，前端据此注册 @font-face。"""
    ensure_web_fonts()
    items = []
    for source_name, family in WEB_FONTS.items():
        dest = OUT_DIR / f"{source_name}.woff2"
        if dest.is_file():
            items.append({"family": family, "url": f"/fonts/{dest.name}"})
    return items
