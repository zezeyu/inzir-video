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

