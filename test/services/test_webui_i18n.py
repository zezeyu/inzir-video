import ast
import json
import re
import unittest
from pathlib import Path

from app.models.llm_provider import get_llm_provider
from app.utils import utils


ROOT_DIR = Path(__file__).parent.parent.parent
WEBUI_MAIN = ROOT_DIR / "webui" / "Main.py"
I18N_DIR = ROOT_DIR / "webui" / "i18n"
LLM_PROVIDER_TIPS_PREFIX = "llm_provider_tips."
TTS_PROVIDER_TIPS_PREFIX = "tts_provider_tips."
SECONDARY_LOCALES = ("az", "de", "es", "fr", "id", "it", "ko", "pt", "ru", "tr", "vi")
PROVIDER_TIPS_PREFIXES = (
    LLM_PROVIDER_TIPS_PREFIX,
    TTS_PROVIDER_TIPS_PREFIX,
)
# 合作 Provider 的品牌名和长说明只维护中英文。次要 locale 统一回退英文，
# 避免把完全相同的品牌名复制十份，也避免长说明后续只更新部分语言。
ENGLISH_FALLBACK_KEYS = frozenset(
    {
        "Style Pack Bright",
        "Style Pack Bright Desc",
        "Style Pack Cinematic",
        "Style Pack Cinematic Desc",
        "Style Pack Clean",
        "Style Pack Clean Desc",
        "Style Pack Docu",
        "Style Pack Docu Desc",
        "Wizard AI Provider Missing",
        "Wizard Fill Missing Only",
        "Wizard Fill Missing Only Help",
        "Wizard Quote Billing Note",
        "Wizard Quote Detail",
        "Wizard Quote Title",
        "Wizard Source AI Generate",
        "Wizard Source AI Generate Caption",
        "Wizard Source AI Generate Hint",
        "Wizard Style Hint",
        "Wizard Style Question",
        "Wizard Summary Materials AI",
        "Home Quick Trending",
        "Home Quick Trending Hint",
        "Materials Drag Hint",
        "Sidebar Group Assets",
        "Sidebar Group Create",
        "Sidebar Group Prefs",
        "Wizard Duration Rough",
        "Wizard Export Footer Hint",
        "Wizard Manual Packaging",
        "Wizard Materials Empty Header",
        "Wizard Materials Header",
        "Wizard Row Duration",
        "Wizard Row Materials",
        "Wizard Row Packaging",
        "Wizard Row Subject",
        "Wizard Row Voice",
        "Wizard Upload From Computer",
        "Wizard Script Draft Button",
        "Wizard Script Draft Done",
        "Wizard Script Draft Failed",
        "Wizard Script Draft Notice",
        "Wizard Script Draft Working",
        "Wizard Subject Chip Case Study",
        "Wizard Subject Chip Holiday",
        "Wizard Subject Chip Knowledge",
        "Wizard Subject Chip New Arrival",
        "Wizard Subject Chip Price Quote",
        "Wizard Subject Chip Store Event",
        "Wizard Subject Chips Title",
        "Wizard Tone Advisor",
        "Wizard Tone Boss",
        "Wizard Tone Custom",
        "Wizard Tone Custom Placeholder",
        "Wizard Tone Neighbor",
        "Wizard Tone Teacher",
        "Wizard Tone Title",
        "Wizard Version One",
        "Wizard Version Three",
        "Wizard Versions Title",
        "Wizard Summary Materials None",
        "Back To Quick Mode",
        "Materials More In Dialog",
        "Wizard Export Hint",
        "Wizard Export Question",
        "Wizard Material Hint",
        "Wizard Material Question",
        "Wizard Packaging Hint",
        "Wizard Packaging Question",
        "Wizard Script Hint",
        "Wizard Script Question",
        "Wizard Source AI",
        "Wizard Source AI Caption",
        "Wizard Source AI Hint",
        "Wizard Source Mine",
        "Wizard Source Mine Hint",
        "Wizard Step Export",
        "Wizard Step Materials",
        "Wizard Step Packaging",
        "Wizard Step Script",
        "Wizard Summary Materials Auto",
        "Wizard Summary Materials Count",
        "Wizard Summary Packaging",
        "Wizard Summary Subject",
        "Wizard Summary Voice",
        "Merchant Profile",
        "No Merchant Profile",
        "Merchant Profile Help",
        "Manage Merchant Profile",
        "Create New Merchant Profile",
        "Merchant Name",
        "Merchant Industry",
        "Merchant City",
        "Merchant Main Business",
        "Merchant Target Customer",
        "Merchant Selling Points",
        "Merchant Selling Points Help",
        "Merchant Brand Tone",
        "Merchant Default CTA",
        "Merchant Contact",
        "Save Merchant Profile",
        "Merchant Name Required",
        "Merchant Profile Saved",
        "Select Saved Materials",
        "Select Saved Materials Help",
        "No Saved Materials",
        "Material Preview",
        "Material Preview Help",
        "Selected Materials Count",
        "Clear Selected Materials",
        "Materials Preparing",
        "Materials Library Empty",
        "Materials Library Empty Hint",
        "Add Materials",
        "Material Picker Title",
        "Material Picker Confirm",
        "Material Picker Cancel",
        "Remove Material",
        "No Materials Selected Hint",
        "Material Center",
        "Public Materials",
        "Import Materials",
        "Choose Material Files",
        "Assign To Merchant",
        "Material Tags",
        "Material Tags Help",
        "Material License Note",
        "Material License Note Help",
        "Import To Material Center",
        "Choose At Least One Material",
        "Materials Imported",
        "No Materials Imported",
        "Material Type",
        "All Material Types",
        "Video Materials",
        "Image Materials",
        "Merchant Filter",
        "All Merchants",
        "Search Materials",
        "Material Count",
        "No Matching Materials",
        "Material File Missing",
        "Material Access Warning",
        "Remove Material Index Help",
        "Remove From Material Center",
        "Material Index Removed",
        "Video Version Label",
        "Version Status Queued",
        "Version Status Processing",
        "Version Status Complete",
        "Version Status Failed",
        "Batch Video Failed Warning",
        "How Many Video Versions",
        "How Many Video Versions Help",
        "Video Version Count Option",
        "AI Video Quote Required",
        "AI Video Quote Retained For Retry",
        "AI Video Quote Estimate Incomplete",
        "AI Video Quote Summary",
        "AI Video Quote Summary Singular",
        "AI Video Model",
        "AI Video Model Reference Price",
        "AI Video Model List Load Failed",
        "AI Video Duration Basis Actual",
        "AI Video Duration Basis Estimated",
        "AI Video Material Coverage",
        "AI Video Scene Count",
        "Confirm AI Video Charge",
        "Confirm AI Video Charge Help",
        "Confirm AI Video Charge Required",
        "Custom API Endpoint",
        "API Platform",
        "llm_provider_endpoint_selector.moonshot",
        "llm_provider_endpoint_selector_help.moonshot",
        "llm_provider_endpoint.moonshot.china",
        "llm_provider_endpoint.moonshot.global",
        "llm_provider_authentication_error.moonshot",
        "Local LLM Script Generation",
        "llm_provider_label.apimart",
        "llm_provider_label.openrouter",
        "llm_provider_label.api_route",
        "llm_provider_label.fluxionai",
        "llm_provider_label.shengsuanyun",
        "LoomLoom Poll Retry Pending",
        "LoomLoom Poll Retry Warning",
        "Resume LoomLoom Status Check",
        "Refresh AI Video Models",
        "Retry AI Video Quote",
        "LoomLoom Quote Summary Singular",
        "LoomLoom Video Terms Reuse Help",
        "Metaso MiniMax H3",
        "Metaso MiniMax H3 Help",
        "Metaso MiniMax API Key",
        "Metaso MiniMax API Key Help",
        "Metaso MiniMax Base URL",
        "Metaso MiniMax Resolution",
        "Metaso MiniMax Resolution Help",
        "Metaso MiniMax Invalid Resolution",
        "Select Metaso MiniMax Resolution",
        "Please Enter the Metaso MiniMax API Key",
        "Metaso MiniMax Billing Notice",
        "Metaso MiniMax Billing Notice Uploaded Audio",
        "Metaso MiniMax Billing Notice Without Script",
        "Confirm Metaso MiniMax Charge",
        "Confirm Metaso MiniMax Charge Help",
        "Confirm Metaso MiniMax Charge Required",
        "MuAPI AI Video",
        "MuAPI AI Video Help",
        "MuAPI API Key",
        "MuAPI API Key Help",
        "MuAPI Base URL",
        "MuAPI Base URL Help",
        "MuAPI Video Endpoint",
        "MuAPI Video Endpoint Help",
        "MuAPI Resolution",
        "MuAPI Resolution Help",
        "Please Enter the MuAPI API Key",
        "MuAPI Billing Notice",
        "MuAPI Billing Notice Without Script",
        "Confirm MuAPI Charge",
        "Confirm MuAPI Charge Help",
        "Confirm MuAPI Charge Required",
        "Script Generation Method",
        "Script Generation Method Help",
        "Shengsuan Cloud AI Video",
        "Shengsuan Cloud AI Video Help",
        "Shengsuan Cloud API Key",
        "Shengsuan Cloud API Key Help",
        "Shengsuan Cloud API Key Link",
        "Shengsuan Cloud API Key Placeholder",
        "Shengsuan Cloud API Key Required",
        "Shengsuan Cloud API Key Reused",
        "Shengsuan Cloud Batch Script Generation",
        "Selected AI Video Model Unavailable",
        "Selected AI Video Ratio Unavailable",
        "Stop Tracking LoomLoom Run",
        "Stop Tracking LoomLoom Run Help",
        "Unavailable AI Video Model",
        "VoxCPM Speed Not Supported",
        "VoxCPM Reference Audio",
        "VoxCPM Reference Audio Help",
        "VoxCPM Reference Audio Notice",
        "VoxCPM Reference Audio Empty",
        "VoxCPM Reference Audio Upload Too Large",
        "Validating VoxCPM Reference Audio",
        "VoxCPM Reference Audio Invalid",
        "VoxCPM High Fidelity Delivery",
        "VoxCPM High Fidelity Delivery Help",
        "VoxCPM Separate Prompt Audio",
        "VoxCPM Separate Prompt Audio Help",
        "VoxCPM Prompt Audio",
        "VoxCPM Prompt Audio Help",
        "VoxCPM Prompt Text",
        "VoxCPM Prompt Text Help",
        "Transcribe VoxCPM Prompt Audio",
        "Transcribe VoxCPM Prompt Audio Help",
        "Transcribing VoxCPM Prompt Audio",
        "VoxCPM Prompt Audio Transcribed",
        "VoxCPM Prompt Audio Transcription Failed",
        "VoxCPM Prompt Transcript Review",
        "VoxCPM Prompt Audio Empty",
        "VoxCPM Prompt Audio Upload Too Large",
        "Validating VoxCPM Prompt Audio",
        "VoxCPM Prompt Text Required",
        "VoxCPM Prompt Pair Required",
        "VoxCPM Prompt Invalid",
        "None (Animation)",
        "Works Library",
        "Import Works From History",
        "Import Works From History Help",
        "Import Works",
        "Works Imported",
        "No Works Imported",
        "Works Count",
        "Search Works",
        "No Matching Works",
        "Work File Missing",
        "Work Original Task",
        "Regenerate From Work",
        "Regenerate From Work Help",
        "Work Restore Failed",
        "Refresh Works",
        "Refreshing Works",
        "Remove Work Index Help",
        "Remove From Works Library",
        "Work Index Removed",
        "Rename Work",
        "Work Title",
        "Save Work Title",
        "Work Title Required",
        "Work Title Updated",
        "Work Rename Target Missing",
        "Failure Guidance Script",
        "Failure Guidance Terms",
        "Failure Guidance Audio",
        "Failure Guidance Materials",
        "Failure Guidance Video",
        "Failure Guidance Pipeline",
        "Failure Guidance Worker",
        "Failure Guidance Scheduling",
        "Failure Guidance Unknown",
        "Task Error Detail",
        "Retry Task",
        "Retry Task Started",
        "Retry Blocked Paid Source",
        "Retry Blocked Custom Audio",
        "Quick Publish",
        "Publish Notice",
        "Publish Text",
        "Publish Text Help",
        "Publish Copy Hint",
        "Publish Platform Douyin",
        "Publish Platform Channels",
        "Publish Platform Xiaohongshu",
        "Publish Open Fallback",
        "Diagnostics Tab",
        "Diagnostics Intro",
        "Diagnostics FFmpeg Ready",
        "Diagnostics FFmpeg Missing",
        "Diagnostics Disk Status",
        "Diagnostics Disk Low Warning",
        "Diagnostics Key Status",
        "Diagnostics Task Stats",
        "Diagnostics Export",
        "Diagnostics Download",
        "Diagnostics Export Help",
        "Diagnostics Privacy Note",
        "Demo Content Hint",
        "Load Demo Content",
        "Import From Folder",
        "Import From Folder Help",
        "Folder Path",
        "Folder Import Recursive",
        "Start Folder Import",
        "Folder Import Result",
        "Folder Import Failed",
        "Generate Publish Text",
        "Generating Publish Text",
        "Publish Text Generation Failed",
        "Generate Button In Progress",
        "Generate Busy Hint",
        "Subtitle Style Template",
        "Subtitle Style Template Help",
        "Voice Style Template",
        "Voice Style Template Help",
        "Subtitle Template Classic",
        "Subtitle Template Bold Pop",
        "Subtitle Template Knowledge",
        "Subtitle Template Emotional",
        "Subtitle Template Viral Seeding",
        "Subtitle Template Knowledge Card",
        "Subtitle Template Marketing",
        "Voice Template Friendly Owner",
        "Voice Template Pro Narrator",
        "Voice Template Energetic",
        "Voice Template Calm Boss",
        "Creation Step 1 Profile",
        "Industry Auto Matched",
        "Nav Home",
        "Nav Create",
        "Nav My Shops",
        "Home Hero Sub",
        "Voice & Subtitle Section",
    }
)
FORMAT_PLACEHOLDER_PATTERN = re.compile(r"(?<!\{)\{([a-zA-Z_][a-zA-Z0-9_]*)\}(?!\})")
MARKDOWN_URL_PATTERN = re.compile(r"\[[^\]]+\]\((https?://[^)]+)\)")


class _TrKeyVisitor(ast.NodeVisitor):
    def __init__(self):
        self.keys = set()

    def visit_Call(self, node):
        if (
            isinstance(node.func, ast.Name)
            and node.func.id == "tr"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            self.keys.add(node.args[0].value)
        self.generic_visit(node)


def _load_translation(locale):
    data = json.loads((I18N_DIR / f"{locale}.json").read_text(encoding="utf-8"))
    return data.get("Translation", {})


def _duplicate_translation_keys(path):
    """返回 locale 原始文本中重复定义的键，JSON 解析只保留最后一个。"""
    duplicates = []

    def collect(pairs):
        seen = set()
        for key, _ in pairs:
            if key in seen:
                duplicates.append(key)
            seen.add(key)
        return dict(pairs)

    json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=collect)
    return duplicates


def _required_translation_keys(translations):
    """返回二级语言必须维护的 key，Provider 长说明统一回退英文。"""
    return {
        key
        for key in translations
        if key not in ENGLISH_FALLBACK_KEYS
        and not key.startswith(PROVIDER_TIPS_PREFIXES)
    }


def _format_placeholders(value):
    """提取运行时格式化变量，防止翻译遗漏或误改变量名。"""
    return set(FORMAT_PLACEHOLDER_PATTERN.findall(value))


def _markdown_urls(value):
    """提取 Markdown 链接目标，允许翻译链接文字但不允许改坏地址。"""
    return set(MARKDOWN_URL_PATTERN.findall(value))


class TestWebuiI18n(unittest.TestCase):
    def test_saved_ui_language_takes_priority_over_browser_locale(self):
        language = utils.resolve_ui_language(
            saved_language="de",
            browser_locale="zh-CN",
            supported_languages=["zh", "en", "de"],
        )

        self.assertEqual(language, "de")

    def test_browser_locale_is_normalized_to_supported_base_language(self):
        self.assertEqual(
            utils.resolve_ui_language("", "zh-CN", ["zh", "en"]),
            "zh",
        )
        self.assertEqual(
            utils.resolve_ui_language(None, "pt_BR", ["en", "pt"]),
            "pt",
        )

    def test_unsupported_browser_locale_falls_back_to_english(self):
        language = utils.resolve_ui_language(
            saved_language="",
            browser_locale="fr-FR",
            supported_languages=["zh", "en"],
        )

        self.assertEqual(language, "en")

    def test_english_locale_covers_static_webui_labels(self):
        tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
        visitor = _TrKeyVisitor()
        visitor.visit(tree)

        en_keys = set(_load_translation("en"))

        self.assertEqual(sorted(visitor.keys - en_keys), [])

    def test_shengsuanyun_provider_tips_use_official_links_only(self):
        """自有商业产品只保留官方入口与模型目录，不带上游返利参数。"""
        expected_urls = {
            "https://www.shengsuanyun.com/",
            "https://global.modelmesh.info/model",
        }

        for locale in ("zh", "en"):
            with self.subTest(locale=locale):
                tips = _load_translation(locale)["llm_provider_tips.shengsuanyun"]
                provider = get_llm_provider("shengsuanyun")
                rendered = tips.format(
                    api_key_url=provider.effective_api_key_url(),
                    default_base_url=provider.effective_default_base_url,
                    default_model=provider.default_model,
                )
                self.assertEqual(_markdown_urls(rendered), expected_urls)
                self.assertNotIn("from=", rendered)

    def test_metaso_api_key_label_drops_referral_tracking(self):
        """秘塔 Key 入口改用官方地址，不再携带上游的 MPT 追踪参数。"""
        expected_url = "https://metaso.cn/minimax-h3/"

        for locale in ("zh", "en"):
            with self.subTest(locale=locale):
                label = _load_translation(locale)["Metaso MiniMax API Key"]
                self.assertEqual(_markdown_urls(label), {expected_url})
                self.assertNotIn("s=MPT", label)

    @unittest.skip("2026-10-09 拍板：产品只卖中文市场，中英双语维护（zh 主 / en 兜底），次要语种文件冻结不再随行翻译")
    def test_secondary_locales_cover_english_locale(self):
        en_translations = _load_translation("en")
        required_en_keys = _required_translation_keys(en_translations)

        for locale in SECONDARY_LOCALES:
            with self.subTest(locale=locale):
                locale_keys = set(_load_translation(locale))
                self.assertEqual(sorted(required_en_keys - locale_keys), [])

    def test_secondary_locales_do_not_duplicate_provider_tips(self):
        # Provider 配置长说明只维护中英文，其它语言运行时回退英文。
        # 禁止复制这些 key，避免出现不会持续维护的半翻译内容。
        for locale in SECONDARY_LOCALES:
            with self.subTest(locale=locale):
                locale_keys = set(_load_translation(locale))
                duplicated_keys = sorted(
                    key for key in locale_keys if key.startswith(PROVIDER_TIPS_PREFIXES)
                )
                self.assertEqual(duplicated_keys, [])

    def test_secondary_locales_do_not_duplicate_english_fallback_keys(self):
        for locale in SECONDARY_LOCALES:
            with self.subTest(locale=locale):
                locale_keys = set(_load_translation(locale))
                self.assertEqual(sorted(ENGLISH_FALLBACK_KEYS & locale_keys), [])

    @unittest.skip("2026-10-09 拍板：产品只卖中文市场，中英双语维护（zh 主 / en 兜底），次要语种文件冻结不再随行翻译")
    def test_secondary_locales_cover_static_webui_labels(self):
        tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
        visitor = _TrKeyVisitor()
        visitor.visit(tree)

        for locale in SECONDARY_LOCALES:
            with self.subTest(locale=locale):
                locale_keys = set(_load_translation(locale))
                self.assertEqual(
                    sorted(visitor.keys - locale_keys - ENGLISH_FALLBACK_KEYS),
                    [],
                )

    def test_secondary_locales_preserve_format_placeholders(self):
        en_translations = _load_translation("en")

        for locale in SECONDARY_LOCALES:
            locale_translations = _load_translation(locale)
            for key in _required_translation_keys(en_translations):
                with self.subTest(locale=locale, key=key):
                    self.assertEqual(
                        _format_placeholders(locale_translations[key]),
                        _format_placeholders(en_translations[key]),
                    )

    def test_secondary_locales_preserve_markdown_urls(self):
        en_translations = _load_translation("en")

        for locale in SECONDARY_LOCALES:
            locale_translations = _load_translation(locale)
            for key in _required_translation_keys(en_translations):
                with self.subTest(locale=locale, key=key):
                    self.assertEqual(
                        _markdown_urls(locale_translations[key]),
                        _markdown_urls(en_translations[key]),
                    )

    def test_script_language_options_include_russian(self):
        tree = ast.parse(WEBUI_MAIN.read_text(encoding="utf-8"))
        support_locales = None

        for node in tree.body:
            if not isinstance(node, ast.Assign):
                continue
            if any(
                isinstance(target, ast.Name) and target.id == "support_locales"
                for target in node.targets
            ):
                support_locales = ast.literal_eval(node.value)
                break

        self.assertIsNotNone(support_locales)
        self.assertIn("ru-RU", support_locales)

    def test_locale_files_do_not_redefine_a_translation_key(self):
        """
        同一 JSON 对象里出现重复键时，解析只保留最后一个，前一个被静默丢弃。
        视频转场与字幕动画曾共用 "None" 键，中文转场下拉因此显示成「无动画」。
        这里直接检查原始 locale 文本，避免同类覆盖再次逃过 tr() 键覆盖测试。
        """

        for path in sorted(I18N_DIR.glob("*.json")):
            with self.subTest(locale=path.stem):
                self.assertEqual(_duplicate_translation_keys(path), [])
