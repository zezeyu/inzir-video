"""音色与语言的友好展示名：界面上不出现技术标识。

用户在界面里应该看到「晓晓 · 中文（简体，中国）· 女声」，而不是
``zh-CN-XiaoxiaoNeural-Female``。`zh-CN`、`XiaoyiNeural` 这类标识是
Provider 的内部编码，任何语言的用户都读不懂，因此统一在这里翻译成
「语言名 + 音色昵称 + 性别」。

映射只维护中文和英文两份，其它界面语言回退英文——与 i18n 里 Provider
长说明（``ENGLISH_FALLBACK_KEYS``）保持同一策略，避免把同一批专有名词
复制成十几份、后续只更新其中几种语言。

性别词例外：它短、且每种界面语言都有对应说法，由调用方通过
``gender_labels`` 传入 ``tr()`` 结果，保证韩语、越南语等界面同样是本地
语言，而不是英语兜底。
"""

from typing import Mapping, NamedTuple

ZH = "zh"
EN = "en"
FALLBACK_LANGUAGE = EN

_NEURAL_SUFFIX = "Neural"
_MULTILINGUAL_SUFFIX = "Multilingual"
_VERSION_SUFFIX = "-V2"
_GENDER_SUFFIXES = ("Female", "Male")

# 语言代码 → 语言名。区域名单独维护，组合成「英语（美国）」这种
# 「语言 + 使用地区」的写法，避免为 140 个 locale 各写一条。
_LANGUAGE_NAMES = {
    "af": ("南非荷兰语", "Afrikaans"),
    "am": ("阿姆哈拉语", "Amharic"),
    "ar": ("阿拉伯语", "Arabic"),
    "az": ("阿塞拜疆语", "Azerbaijani"),
    "bg": ("保加利亚语", "Bulgarian"),
    "bn": ("孟加拉语", "Bengali"),
    "bs": ("波斯尼亚语", "Bosnian"),
    "ca": ("加泰罗尼亚语", "Catalan"),
    "cs": ("捷克语", "Czech"),
    "cy": ("威尔士语", "Welsh"),
    "da": ("丹麦语", "Danish"),
    "de": ("德语", "German"),
    "el": ("希腊语", "Greek"),
    "en": ("英语", "English"),
    "es": ("西班牙语", "Spanish"),
    "et": ("爱沙尼亚语", "Estonian"),
    "fa": ("波斯语", "Persian"),
    "fi": ("芬兰语", "Finnish"),
    "fil": ("菲律宾语", "Filipino"),
    "fr": ("法语", "French"),
    "ga": ("爱尔兰语", "Irish"),
    "gl": ("加利西亚语", "Galician"),
    "gu": ("古吉拉特语", "Gujarati"),
    "he": ("希伯来语", "Hebrew"),
    "hi": ("印地语", "Hindi"),
    "hr": ("克罗地亚语", "Croatian"),
    "hu": ("匈牙利语", "Hungarian"),
    "id": ("印度尼西亚语", "Indonesian"),
    "is": ("冰岛语", "Icelandic"),
    "it": ("意大利语", "Italian"),
    "iu": ("因纽特语", "Inuktitut"),
    "ja": ("日语", "Japanese"),
    "jv": ("爪哇语", "Javanese"),
    "ka": ("格鲁吉亚语", "Georgian"),
    "kk": ("哈萨克语", "Kazakh"),
    "km": ("高棉语", "Khmer"),
    "kn": ("卡纳达语", "Kannada"),
    "ko": ("韩语", "Korean"),
    "lo": ("老挝语", "Lao"),
    "lt": ("立陶宛语", "Lithuanian"),
    "lv": ("拉脱维亚语", "Latvian"),
    "mk": ("马其顿语", "Macedonian"),
    "ml": ("马拉雅拉姆语", "Malayalam"),
    "mn": ("蒙古语", "Mongolian"),
    "mr": ("马拉地语", "Marathi"),
    "ms": ("马来语", "Malay"),
    "mt": ("马耳他语", "Maltese"),
    "my": ("缅甸语", "Burmese"),
    "nb": ("挪威语", "Norwegian"),
    "ne": ("尼泊尔语", "Nepali"),
    "nl": ("荷兰语", "Dutch"),
    "pl": ("波兰语", "Polish"),
    "ps": ("普什图语", "Pashto"),
    "pt": ("葡萄牙语", "Portuguese"),
    "ro": ("罗马尼亚语", "Romanian"),
    "ru": ("俄语", "Russian"),
    "si": ("僧伽罗语", "Sinhala"),
    "sk": ("斯洛伐克语", "Slovak"),
    "sl": ("斯洛文尼亚语", "Slovenian"),
    "so": ("索马里语", "Somali"),
    "sq": ("阿尔巴尼亚语", "Albanian"),
    "sr": ("塞尔维亚语", "Serbian"),
    "su": ("巽他语", "Sundanese"),
    "sv": ("瑞典语", "Swedish"),
    "sw": ("斯瓦希里语", "Swahili"),
    "ta": ("泰米尔语", "Tamil"),
    "te": ("泰卢固语", "Telugu"),
    "th": ("泰语", "Thai"),
    "tr": ("土耳其语", "Turkish"),
    "uk": ("乌克兰语", "Ukrainian"),
    "ur": ("乌尔都语", "Urdu"),
    "uz": ("乌兹别克语", "Uzbek"),
    "vi": ("越南语", "Vietnamese"),
    "zh": ("中文", "Chinese"),
    "zu": ("祖鲁语", "Zulu"),
}

# 区域代码 → 地区名。港澳台按中国整体表述，不出现把地区当成国家的写法。
_REGION_NAMES = {
    "AE": ("阿联酋", "United Arab Emirates"),
    "AF": ("阿富汗", "Afghanistan"),
    "AL": ("阿尔巴尼亚", "Albania"),
    "AR": ("阿根廷", "Argentina"),
    "AT": ("奥地利", "Austria"),
    "AU": ("澳大利亚", "Australia"),
    "AZ": ("阿塞拜疆", "Azerbaijan"),
    "BA": ("波斯尼亚和黑塞哥维那", "Bosnia and Herzegovina"),
    "BD": ("孟加拉国", "Bangladesh"),
    "BE": ("比利时", "Belgium"),
    "BG": ("保加利亚", "Bulgaria"),
    "BH": ("巴林", "Bahrain"),
    "BO": ("玻利维亚", "Bolivia"),
    "BR": ("巴西", "Brazil"),
    "CA": ("加拿大", "Canada"),
    "CH": ("瑞士", "Switzerland"),
    "CL": ("智利", "Chile"),
    "CN": ("中国", "China"),
    "CO": ("哥伦比亚", "Colombia"),
    "CR": ("哥斯达黎加", "Costa Rica"),
    "CU": ("古巴", "Cuba"),
    "CZ": ("捷克", "Czechia"),
    "DE": ("德国", "Germany"),
    "DK": ("丹麦", "Denmark"),
    "DO": ("多米尼加", "Dominican Republic"),
    "DZ": ("阿尔及利亚", "Algeria"),
    "EC": ("厄瓜多尔", "Ecuador"),
    "EE": ("爱沙尼亚", "Estonia"),
    "EG": ("埃及", "Egypt"),
    "ES": ("西班牙", "Spain"),
    "ET": ("埃塞俄比亚", "Ethiopia"),
    "FI": ("芬兰", "Finland"),
    "FR": ("法国", "France"),
    "GB": ("英国", "United Kingdom"),
    "GE": ("格鲁吉亚", "Georgia"),
    "GL": ("格陵兰", "Greenland"),
    "GQ": ("赤道几内亚", "Equatorial Guinea"),
    "GR": ("希腊", "Greece"),
    "GT": ("危地马拉", "Guatemala"),
    "GU": ("关岛", "Guam"),
    "HK": ("中国香港", "Hong Kong, China"),
    "HN": ("洪都拉斯", "Honduras"),
    "HR": ("克罗地亚", "Croatia"),
    "HU": ("匈牙利", "Hungary"),
    "ID": ("印度尼西亚", "Indonesia"),
    "IE": ("爱尔兰", "Ireland"),
    "IL": ("以色列", "Israel"),
    "IN": ("印度", "India"),
    "IQ": ("伊拉克", "Iraq"),
    "IR": ("伊朗", "Iran"),
    "IS": ("冰岛", "Iceland"),
    "IT": ("意大利", "Italy"),
    "JO": ("约旦", "Jordan"),
    "JP": ("日本", "Japan"),
    "KE": ("肯尼亚", "Kenya"),
    "KH": ("柬埔寨", "Cambodia"),
    "KR": ("韩国", "South Korea"),
    "KW": ("科威特", "Kuwait"),
    "KZ": ("哈萨克斯坦", "Kazakhstan"),
    "LA": ("老挝", "Laos"),
    "LB": ("黎巴嫩", "Lebanon"),
    "LK": ("斯里兰卡", "Sri Lanka"),
    "LT": ("立陶宛", "Lithuania"),
    "LV": ("拉脱维亚", "Latvia"),
    "LY": ("利比亚", "Libya"),
    "MA": ("摩洛哥", "Morocco"),
    "MK": ("北马其顿", "North Macedonia"),
    "MM": ("缅甸", "Myanmar"),
    "MN": ("蒙古", "Mongolia"),
    "MT": ("马耳他", "Malta"),
    "MX": ("墨西哥", "Mexico"),
    "MY": ("马来西亚", "Malaysia"),
    "NG": ("尼日利亚", "Nigeria"),
    "NI": ("尼加拉瓜", "Nicaragua"),
    "NL": ("荷兰", "Netherlands"),
    "NO": ("挪威", "Norway"),
    "NP": ("尼泊尔", "Nepal"),
    "NZ": ("新西兰", "New Zealand"),
    "OM": ("阿曼", "Oman"),
    "PA": ("巴拿马", "Panama"),
    "PE": ("秘鲁", "Peru"),
    "PH": ("菲律宾", "Philippines"),
    "PK": ("巴基斯坦", "Pakistan"),
    "PL": ("波兰", "Poland"),
    "PR": ("波多黎各", "Puerto Rico"),
    "PT": ("葡萄牙", "Portugal"),
    "PY": ("巴拉圭", "Paraguay"),
    "QA": ("卡塔尔", "Qatar"),
    "RO": ("罗马尼亚", "Romania"),
    "RS": ("塞尔维亚", "Serbia"),
    "RU": ("俄罗斯", "Russia"),
    "SA": ("沙特阿拉伯", "Saudi Arabia"),
    "SE": ("瑞典", "Sweden"),
    "SG": ("新加坡", "Singapore"),
    "SI": ("斯洛文尼亚", "Slovenia"),
    "SK": ("斯洛伐克", "Slovakia"),
    "SO": ("索马里", "Somalia"),
    "SV": ("萨尔瓦多", "El Salvador"),
    "SY": ("叙利亚", "Syria"),
    "TH": ("泰国", "Thailand"),
    "TN": ("突尼斯", "Tunisia"),
    "TR": ("土耳其", "Türkiye"),
    "TW": ("中国台湾", "Taiwan, China"),
    "TZ": ("坦桑尼亚", "Tanzania"),
    "UA": ("乌克兰", "Ukraine"),
    "US": ("美国", "United States"),
    "UY": ("乌拉圭", "Uruguay"),
    "UZ": ("乌兹别克斯坦", "Uzbekistan"),
    "VE": ("委内瑞拉", "Venezuela"),
    "VN": ("越南", "Vietnam"),
    "YE": ("也门", "Yemen"),
    "ZA": ("南非", "South Africa"),
}

# 通用规则表达不了的 locale 直接写整名。中文的三个地区要区分简繁，
# 因纽特语要区分文字体系，单靠区域名拼不出来。
_SPECIAL_LOCALES = {
    "zh-CN": ("中文（简体，中国）", "Chinese (Simplified, China)"),
    "zh-HK": ("中文（繁体，中国香港）", "Chinese (Traditional, Hong Kong, China)"),
    "zh-TW": ("中文（繁体，中国台湾）", "Chinese (Traditional, Taiwan, China)"),
    "zh-SG": ("中文（简体，新加坡）", "Chinese (Simplified, Singapore)"),
    "iu-Cans": ("因纽特语（音节文字）", "Inuktitut (Syllabics)"),
    "iu-Latn": ("因纽特语（拉丁字母）", "Inuktitut (Latin)"),
}

# Azure 音色昵称。只收录中文音色：其它语种的人名（Adri、Ava）本身就是
# 专有名词，音译反而让用户对不上 Provider 官方文档。键是去掉性别后缀的
# 完整音色标识。
AZURE_VOICE_NICKNAMES = {
    "zh-CN-XiaoxiaoNeural": "晓晓",
    "zh-CN-XiaoyiNeural": "晓伊",
    "zh-CN-YunjianNeural": "云健",
    "zh-CN-YunxiNeural": "云希",
    "zh-CN-YunxiaNeural": "云夏",
    "zh-CN-YunyangNeural": "云扬",
    "zh-CN-liaoning-XiaobeiNeural": "晓北",
    "zh-CN-shaanxi-XiaoniNeural": "晓妮",
    "zh-CN-XiaoxiaoMultilingualNeural-V2": "晓晓",
    "zh-HK-HiuGaaiNeural": "曉佳",
    "zh-HK-HiuMaanNeural": "曉曼",
    "zh-HK-WanLungNeural": "雲龍",
    "zh-TW-HsiaoChenNeural": "曉臻",
    "zh-TW-HsiaoYuNeural": "曉雨",
    "zh-TW-YunJheNeural": "雲哲",
}

# Azure 音色的方言/能力变体与版本标签。
_VARIANT_LABELS = {
    "liaoning": ("辽宁话", "Liaoning dialect"),
    "shaanxi": ("陕西话", "Shaanxi dialect"),
    "multilingual": ("多语言", "Multilingual"),
}
_VERSION_LABELS = {"V2": ("高清", "HD")}

# Gemini TTS 官方音色的风格词。风格是产品定义的一部分，中文界面同样要
# 让用户看懂「Zephyr 是明亮」，而不是显示 Bright。
GEMINI_STYLE_NAMES = {
    "Bright": ("明亮", "Bright"),
    "Upbeat": ("轻快", "Upbeat"),
    "Informative": ("沉稳播报", "Informative"),
    "Firm": ("坚定", "Firm"),
    "Excitable": ("兴奋", "Excitable"),
    "Youthful": ("青春", "Youthful"),
    "Breezy": ("轻松", "Breezy"),
    "Easy-going": ("随和", "Easy-going"),
    "Breathy": ("气声", "Breathy"),
    "Clear": ("清澈", "Clear"),
    "Smooth": ("圆润", "Smooth"),
    "Gravelly": ("沙哑", "Gravelly"),
    "Soft": ("柔和", "Soft"),
    "Even": ("平稳", "Even"),
    "Mature": ("成熟", "Mature"),
    "Forward": ("外向", "Forward"),
    "Friendly": ("亲切", "Friendly"),
    "Casual": ("随意", "Casual"),
    "Gentle": ("温柔", "Gentle"),
    "Lively": ("活泼", "Lively"),
    "Knowledgeable": ("博学", "Knowledgeable"),
    "Warm": ("温暖", "Warm"),
}

# 非预置音色 Provider 的卡片说明。
_PROVIDER_SUBTITLES = {
    "elevenlabs": ("ElevenLabs 音色库", "ElevenLabs library"),
    "minimax": ("MiniMax 音色", "MiniMax voice"),
    "chatterbox": ("Chatterbox 自建服务", "Chatterbox self-hosted"),
    "kokoro": ("Kokoro 自建服务", "Kokoro self-hosted"),
    "voxcpm": ("VoxCPM 克隆音色", "VoxCPM cloned voice"),
    "mimo": ("小米 MiMo 音色", "Xiaomi MiMo voice"),
    "fish_audio": ("Fish Audio 音色", "Fish Audio voice"),
    "fish_audio_default": ("Fish Audio 默认音色", "Fish Audio default voice"),
}
_GEMINI_SUBTITLE = ("谷歌 Gemini 预置音色", "Google Gemini preset voice")
_SILICONFLOW_BRAND = ("硅基流动", "SiliconFlow")
_GENDER_FALLBACK = {"Female": ("女声", "Female voice"), "Male": ("男声", "Male voice")}
# 自建/克隆服务的默认音色标识（default、mimo_default）翻译成用户看得懂的说法。
_DEFAULT_VOICE_NAME = ("默认音色", "Default voice")


class VoiceDisplay(NamedTuple):
    """一个音色的展示信息。

    - ``name``：音色名（昵称优先），卡片标题与「当前音色」提示使用；
    - ``subtitle``：语言或来源说明，卡片第二行使用；
    - ``gender``：性别标签，卡片标签与下拉框使用，未标注性别时为空串；
    - ``label``：单行组合名，供下拉框、toast 这类只有一行的位置使用。
    """

    name: str
    subtitle: str
    gender: str
    label: str


def resolve_language(ui_language: str | None) -> str:
    """把界面语言收敛到本模块支持的两种：中文，或英文兜底。"""
    value = str(ui_language or "").strip().lower()
    return ZH if value.startswith(ZH) else FALLBACK_LANGUAGE


def _pick(entry, language: str, fallback: str = "") -> str:
    """从 ``(中文, 英文)`` 二元组里取当前界面语言的文案。"""
    if not entry:
        return fallback
    index = 1 if language == EN else 0
    return entry[index] or entry[0] or fallback


def _drop_gender_suffix(value: str) -> tuple[str, str]:
    """拆出结尾的性别标记，返回 (去掉性别的名字, 性别)。"""
    for candidate in _GENDER_SUFFIXES:
        if value.endswith(f"-{candidate}"):
            return value[: -(len(candidate) + 1)].strip(), candidate
    return value, ""


def _split_display_name(value: str) -> tuple[str, str]:
    """拆解 Provider 的自定义展示名，例如 ``Clear Female``。

    Fish Audio 这类 Provider 的音色名本身就把性别写在名字里，展示时
    要把性别词拿出去，避免卡片同时出现「Clear Female」和「女声」。
    """
    name, gender = _drop_gender_suffix(value)
    for candidate in _GENDER_SUFFIXES:
        if name.endswith(f" {candidate}"):
            name = name[: -(len(candidate) + 1)].strip()
            gender = gender or candidate
            break
    return name, gender


def locale_name(locale_code: str, language: str = ZH) -> str:
    """把 ``zh-CN`` / ``en-US`` 转成「中文（简体，中国）」这类语言名。

    未收录的 locale 返回空串，调用方据此决定是否退回原标识，避免凭空
    编造语言名。
    """
    code = str(locale_code or "").strip()
    if not code:
        return ""
    if code in _SPECIAL_LOCALES:
        return _pick(_SPECIAL_LOCALES[code], language)

    parts = code.split("-")
    if len(parts) < 2:
        return _pick(_LANGUAGE_NAMES.get(code.lower()), language)
    language_text = _pick(_LANGUAGE_NAMES.get(parts[0].lower()), language)
    region_text = _pick(_REGION_NAMES.get(parts[1].upper()), language)
    if not language_text:
        return region_text
    if not region_text:
        return language_text
    template = "{language} ({region})" if language == EN else "{language}（{region}）"
    return template.format(language=language_text, region=region_text)


def parse_azure_voice(voice_value: str) -> dict:
    """拆解 Azure 音色标识：语言 / 人名 / 变体 / 性别 / 版本。

    例：``zh-CN-liaoning-XiaobeiNeural-Female`` → locale=zh-CN、
    persona=Xiaobei、variant=liaoning、gender=Female。

    标识由 Provider 决定，可能带方言中缀、``Multilingual`` 能力和 ``-V2``
    版本后缀，因此解析保持保守：拿不准的部分原样保留，不猜。
    """
    raw = str(voice_value or "").strip()
    # 昵称表按「去掉性别后缀的完整标识」索引，版本后缀要保留在键里：
    # zh-CN-XiaoxiaoMultilingualNeural-V2 与普通 晓晓 是两条不同记录。
    name_key, gender = _drop_gender_suffix(raw)
    body = name_key

    version = ""
    if body.endswith(_VERSION_SUFFIX):
        version = _VERSION_SUFFIX.lstrip("-")
        body = body[: -len(_VERSION_SUFFIX)]

    tokens = [token for token in body.split("-") if token]
    if len(tokens) < 3:
        return {
            "locale": "",
            "persona": body,
            "variant": "",
            "gender": gender,
            "version": version,
            "name_key": name_key,
        }

    locale = "-".join(tokens[:2])
    persona = tokens[-1]
    variant = "-".join(tokens[2:-1])
    if persona.endswith(_NEURAL_SUFFIX):
        persona = persona[: -len(_NEURAL_SUFFIX)]
    if persona.endswith(_MULTILINGUAL_SUFFIX):
        persona = persona[: -len(_MULTILINGUAL_SUFFIX)]
        variant = f"{variant}-multilingual" if variant else "multilingual"

    return {
        "locale": locale,
        "persona": persona,
        "variant": variant,
        "gender": gender,
        "version": version,
        "name_key": name_key,
    }


def _gender_label(gender: str, gender_labels: Mapping[str, str] | None, language: str) -> str:
    """性别词优先用界面语言的翻译（``tr()`` 结果），缺翻译时回退内建词。"""
    if not gender:
        return ""
    mapped = (gender_labels or {}).get(gender)
    if mapped:
        return str(mapped)
    return _pick(_GENDER_FALLBACK.get(gender), language)


def _join(*parts: str) -> str:
    return " · ".join(part for part in parts if part)


def _build(
    name: str,
    subtitle: str,
    gender: str,
    label_extra: str | None = None,
) -> VoiceDisplay:
    """组装展示信息。

    ``label_extra`` 是单行名里除名称与性别之外要补的信息。Azure 目录混着
    140 种语言，而下拉框只有一行，必须带上语言；其它 Provider 的列表本来
    就属于同一个服务，再重复「Kokoro 自建服务」这类来源说明只会让下拉框
    变吵，因此传空串。
    """
    extra = subtitle if label_extra is None else label_extra
    return VoiceDisplay(
        name=name,
        subtitle=subtitle,
        gender=gender,
        label=_join(name, extra, gender),
    )


def describe(
    voice_value: str,
    language: str = ZH,
    gender_labels: Mapping[str, str] | None = None,
    minimax_voice_labels: Mapping[str, str] | None = None,
) -> VoiceDisplay:
    """把一个音色标识翻译成用户看得懂的展示信息。

    ``gender_labels`` 由调用方传入 ``tr("Voice Label Female")`` 之类的结果，
    让性别词跟随界面语言；``minimax_voice_labels`` 是 MiniMax 账号目录里的
    音色名映射。两个参数都只影响展示，不改变音色标识本身。
    """
    raw = str(voice_value or "").strip()
    language = resolve_language(language)
    if not raw:
        return _build("", "", "")

    if raw.startswith("gemini:"):
        body = raw.split(":", 1)[1]
        persona, _, style = body.partition("-")
        style_name = _pick(GEMINI_STYLE_NAMES.get(style), language) if style else ""
        name = f"{persona}（{style_name}）" if style_name else persona
        return _build(name, _pick(_GEMINI_SUBTITLE, language), "", label_extra="")

    if raw.startswith("siliconflow:"):
        parts = raw.split(":")
        model = parts[1] if len(parts) >= 2 else ""
        persona_with_gender = parts[2] if len(parts) >= 3 else ""
        persona, gender = _drop_gender_suffix(persona_with_gender)
        # 硅基流动的音色名是小写单词（alex、bella），首字母大写即可读。
        name = persona[:1].upper() + persona[1:] if persona else raw
        model_name = model.split("/")[-1] if model else ""
        subtitle = _join(_pick(_SILICONFLOW_BRAND, language), model_name)
        return _build(
            name,
            subtitle,
            _gender_label(gender, gender_labels, language),
            label_extra="",
        )

    if raw.startswith("fish_audio:"):
        parts = raw.split(":", 2)
        reference_id = parts[1] if len(parts) >= 2 else ""
        display_name = parts[2] if len(parts) >= 3 else ""
        persona, gender = _split_display_name(display_name)
        if not persona:
            # 没有展示名时用参考音频 ID 兜底；default 是服务商自带音色。
            persona = (
                _pick(_PROVIDER_SUBTITLES["fish_audio_default"], language)
                if reference_id == "default"
                else reference_id[:8]
            )
        return _build(
            persona,
            _pick(_PROVIDER_SUBTITLES["fish_audio"], language),
            _gender_label(gender, gender_labels, language),
            label_extra="",
        )

    if raw.startswith("minimax:"):
        voice_id = raw.split(":", 1)[1]
        name = (minimax_voice_labels or {}).get(raw) or voice_id
        return _build(
            name, _pick(_PROVIDER_SUBTITLES["minimax"], language), "", label_extra=""
        )

    if raw.startswith("elevenlabs:"):
        parts = raw.split(":", 2)
        name = parts[2] if len(parts) >= 3 else raw
        return _build(
            name, _pick(_PROVIDER_SUBTITLES["elevenlabs"], language), "", label_extra=""
        )

    for prefix, key in (
        ("chatterbox:", "chatterbox"),
        ("kokoro:", "kokoro"),
        ("voxcpm:", "voxcpm"),
        ("mimo:", "mimo"),
    ):
        if not raw.startswith(prefix):
            continue
        persona, gender = _drop_gender_suffix(raw.split(":", 1)[1])
        if persona.lower() in {"default", "mimo_default"}:
            persona = _pick(_DEFAULT_VOICE_NAME, language)
        return _build(
            persona or raw,
            _pick(_PROVIDER_SUBTITLES[key], language),
            _gender_label(gender, gender_labels, language),
            label_extra="",
        )

    return _describe_azure(raw, language, gender_labels)


def _describe_azure(voice_value: str, language: str, gender_labels=None) -> VoiceDisplay:
    """Azure 预置音色：昵称 + 语言 + 变体 + 性别。"""
    parsed = parse_azure_voice(voice_value)
    locale = parsed["locale"]
    if not locale:
        return _build(str(voice_value or ""), "", "")

    name = AZURE_VOICE_NICKNAMES.get(parsed["name_key"]) or parsed["persona"]

    subtitle_parts = [locale_name(locale, language) or locale]
    for variant in str(parsed["variant"] or "").split("-"):
        variant_label = _pick(_VARIANT_LABELS.get(variant), language)
        if variant_label:
            subtitle_parts.append(variant_label)
    if parsed["version"]:
        version_label = _pick(_VERSION_LABELS.get(parsed["version"]), language)
        if version_label:
            subtitle_parts.append(version_label)

    return _build(
        name=name,
        subtitle=_join(*subtitle_parts),
        gender=_gender_label(parsed["gender"], gender_labels, language),
    )


def voice_label(
    voice_value: str,
    language: str = ZH,
    gender_labels: Mapping[str, str] | None = None,
    minimax_voice_labels: Mapping[str, str] | None = None,
) -> str:
    """单行展示名：下拉框、提示语、toast 使用。"""
    return describe(
        voice_value,
        language=language,
        gender_labels=gender_labels,
        minimax_voice_labels=minimax_voice_labels,
    ).label
