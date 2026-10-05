import json
from pathlib import Path

from app.config import config


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_default_branding_is_inzir_video():
    assert config.project_name == "引知智影"
    assert config.project_description
    assert config.project_url == "https://inzir.com"
    assert config.support_url == "https://inzir.com"
    assert config.page_icon == "🎬"
    assert config.show_upstream_updates is False


def test_webui_reads_branding_from_shared_config():
    source = (PROJECT_ROOT / "webui/Main.py").read_text(encoding="utf-8")

    assert "page_title=config.project_name" in source
    assert "page_icon=config.page_icon" in source
    assert "html.escape(str(config.project_name))" in source
    assert "html.escape(str(config.project_url), quote=True)" in source
    assert 'mpt-brand__name">MoneyPrinterTurbo' not in source


def test_customer_build_does_not_offer_unverified_upstream_updates():
    source = (PROJECT_ROOT / "webui/Main.py").read_text(encoding="utf-8")

    assert "if not config.show_upstream_updates:" in source


def _locale_values():
    """遍历所有语言包的用户可见文案（key, 文案 对）。"""
    for locale_file in sorted((PROJECT_ROOT / "webui" / "i18n").glob("*.json")):
        translations = json.loads(locale_file.read_text(encoding="utf-8"))[
            "Translation"
        ]
        for key, value in translations.items():
            if isinstance(value, str):
                yield locale_file.stem, key, value


def test_locales_have_no_upstream_promo_or_referral_traces():
    """界面文案不得再出现上游项目的推广口径与返利参数。

    引知智影是自有商业产品，任何指向 MoneyPrinterTurbo 的专属注册链接、
    「新用户充值赠送」等文案都会把用户引导到别人的产品上。
    """
    offenders = [
        (locale, key, value)
        for locale, key, value in _locale_values()
        if "moneyprinterturbo" in value.lower() or "s=mpt" in value.lower()
    ]

    assert offenders == [], offenders


def test_llm_provider_links_carry_no_upstream_affiliate_params():
    """各 Provider 的申请入口只能是官方链接，不能带上游返利参数。"""
    from app.models.llm_provider import LLM_PROVIDER_REGISTRY

    for provider in LLM_PROVIDER_REGISTRY:
        urls = [
            provider.effective_api_key_url(),
            provider.default_base_url,
            *(endpoint.api_key_url or "" for endpoint in provider.service_endpoints),
            *(endpoint.model_docs_url or "" for endpoint in provider.service_endpoints),
        ]
        for url in filter(None, urls):
            lowered = url.lower()
            assert "moneyprinterturbo" not in lowered, (provider.provider_id, url)
            assert "gh-moneyprinterturbo" not in lowered, (provider.provider_id, url)
            assert "aff=" not in lowered, (provider.provider_id, url)
            assert "promo=" not in lowered, (provider.provider_id, url)


def test_kimi_tips_keep_functional_advice_but_drop_signup_promos():
    """Kimi 说明保留功能与推荐理由，但不再出现充值赠送类活动文案。"""
    translations = json.loads(
        (PROJECT_ROOT / "webui" / "i18n" / "zh.json").read_text(encoding="utf-8")
    )["Translation"]
    tips = translations["llm_provider_tips.moonshot"]

    assert "推荐理由" in tips
    assert "视频创作链路匹配" in tips
    for promo in ("专属链接", "充值", "优惠", "赠送"):
        assert promo not in tips, promo

