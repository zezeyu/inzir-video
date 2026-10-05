"""音色与语言友好展示名的回归测试。

用户界面上不允许出现 `zh-CN`、`zh-CN-XiaoxiaoNeural-Female` 这类技术标识，
这里覆盖各 Provider 的翻译结果、语言名覆盖率和英文界面兜底。
"""

import json
import re
from pathlib import Path

import pytest

from app.services import voice_display

AZURE_VOICES_FILE = (
    Path(__file__).parent.parent.parent / "app" / "services" / "data" / "azure_voices.json"
)

GENDER_LABELS = {"Female": "女声", "Male": "男声"}


def _azure_voice_values():
    data = json.loads(AZURE_VOICES_FILE.read_text(encoding="utf-8"))
    return [f"{item['name']}-{item['gender']}" for item in data]


def _azure_locales():
    return sorted({"-".join(value.split("-")[:2]) for value in _azure_voice_values()})


def test_every_azure_locale_has_a_chinese_and_english_name():
    """Azure 目录里的每个 locale 都要能翻译，否则会退回显示 zh-CN。"""
    locales = _azure_locales()
    assert len(locales) > 100

    for locale in locales:
        chinese = voice_display.locale_name(locale, voice_display.ZH)
        english = voice_display.locale_name(locale, voice_display.EN)
        assert chinese, locale
        assert english, locale
        # 语言名里不能再出现原始 locale 代码。
        assert locale not in chinese, chinese
        assert "-" not in chinese, chinese


def test_chinese_voice_uses_nickname_language_and_gender():
    display = voice_display.describe(
        "zh-CN-XiaoyiNeural-Female", voice_display.ZH, GENDER_LABELS
    )

    assert display.name == "晓伊"
    assert display.subtitle == "中文（简体，中国）"
    assert display.gender == "女声"
    assert display.label == "晓伊 · 中文（简体，中国） · 女声"


def test_dialect_and_multilingual_variants_are_explained():
    dialect = voice_display.describe(
        "zh-CN-liaoning-XiaobeiNeural-Female", voice_display.ZH, GENDER_LABELS
    )
    multilingual = voice_display.describe(
        "zh-CN-XiaoxiaoMultilingualNeural-V2-Female", voice_display.ZH, GENDER_LABELS
    )

    assert dialect.name == "晓北"
    assert dialect.subtitle == "中文（简体，中国） · 辽宁话"
    # 多语言音色与普通「晓晓」是两条记录，靠副标题区分。
    assert multilingual.name == "晓晓"
    assert "多语言" in multilingual.subtitle
    assert "高清" in multilingual.subtitle


def test_traditional_chinese_voices_keep_official_names():
    hong_kong = voice_display.describe("zh-HK-HiuMaanNeural-Female", voice_display.ZH)
    taiwan = voice_display.describe("zh-TW-HsiaoYuNeural-Female", voice_display.ZH)

    assert hong_kong.name == "曉曼"
    assert hong_kong.subtitle == "中文（繁体，中国香港）"
    assert taiwan.name == "曉雨"
    assert taiwan.subtitle == "中文（繁体，中国台湾）"


def test_azure_voice_without_nickname_keeps_provider_persona():
    """没有昵称的音色保留原文人名，但不暴露 Neural 等技术后缀。"""
    display = voice_display.describe("en-US-AvaMultilingualNeural-Female", voice_display.ZH)

    assert display.name == "Ava"
    assert "英语（美国）" in display.subtitle
    assert "多语言" in display.subtitle


def test_gender_label_follows_interface_language():
    korean = voice_display.describe(
        "en-US-GuyNeural-Male",
        voice_display.EN,
        {"Female": "여성 음성", "Male": "남성 음성"},
    )

    assert korean.gender == "남성 음성"
    # 没有翻译时回退模块内建词，而不是留下空标签。
    assert (
        voice_display.describe("en-US-GuyNeural-Male", voice_display.ZH).gender == "男声"
    )


def test_gemini_style_is_translated():
    display = voice_display.describe("gemini:Zephyr-Bright", voice_display.ZH)

    assert display.name == "Zephyr（明亮）"
    assert "Gemini" in display.subtitle


def test_siliconflow_and_fish_audio_are_readable():
    siliconflow = voice_display.describe(
        "siliconflow:FunAudioLLM/CosyVoice2-0.5B:alex-Male", voice_display.ZH, GENDER_LABELS
    )
    fish_audio = voice_display.describe(
        "fish_audio:2324c907b9a94c64ab4afb941e5b3408:Clear Female-Female",
        voice_display.ZH,
        GENDER_LABELS,
    )

    assert siliconflow.name == "Alex"
    assert "CosyVoice2-0.5B" in siliconflow.subtitle
    assert fish_audio.name == "Clear"
    assert fish_audio.gender == "女声"


def test_minimax_uses_account_voice_name():
    display = voice_display.describe(
        "minimax:female-shaonv",
        voice_display.ZH,
        minimax_voice_labels={"minimax:female-shaonv": "少女音色"},
    )

    assert display.name == "少女音色"
    assert display.label.startswith("少女音色")


def test_english_interface_uses_english_language_names():
    display = voice_display.describe("zh-CN-XiaoxiaoNeural-Female", voice_display.EN)

    assert display.name == "晓晓"
    assert display.subtitle == "Chinese (Simplified, China)"


def test_resolve_language_falls_back_to_english():
    assert voice_display.resolve_language("zh-CN") == voice_display.ZH
    assert voice_display.resolve_language("zh") == voice_display.ZH
    assert voice_display.resolve_language("ko") == voice_display.EN
    assert voice_display.resolve_language("") == voice_display.EN


def test_parse_azure_voice_handles_version_and_gender_suffixes():
    parsed = voice_display.parse_azure_voice("zh-CN-XiaoxiaoMultilingualNeural-V2-Female")

    assert parsed["locale"] == "zh-CN"
    assert parsed["persona"] == "Xiaoxiao"
    assert parsed["variant"] == "multilingual"
    assert parsed["gender"] == "Female"
    assert parsed["version"] == "V2"
    assert parsed["name_key"] == "zh-CN-XiaoxiaoMultilingualNeural-V2"


@pytest.mark.parametrize("language", [voice_display.ZH, voice_display.EN])
def test_no_technical_identifiers_leak_into_azure_labels(language):
    """整个 Azure 目录逐个过一遍：展示名里不许留下任何内部编码。"""
    for value in _azure_voice_values():
        display = voice_display.describe(value, language, GENDER_LABELS)
        assert display.name, value
        assert display.subtitle, value
        assert value not in display.label, display.label
        assert "Neural" not in display.label, (value, display.label)
        if language == voice_display.ZH:
            # 中文界面还要求语言与能力说明也翻译过，不能留英文原词
            # （Multilingual 在英文界面是正常单词，所以只在中文界面断言）。
            for marker in ("zh-CN", "en-US", "Multilingual"):
                assert marker not in display.label, (value, display.label)
