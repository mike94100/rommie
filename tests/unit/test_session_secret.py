"""Production must fail closed without a real session secret."""

import os

# rommie.main builds the module-level app at import time; import it under a
# development env first (clearing any settings cached by earlier-collected
# test modules), then exercise create_app() under prod env per test.
os.environ.setdefault("ROMMIE_APP__ENV", "development")
os.environ.setdefault("ROMMIE_CONFIG_PATH", "/dev/null")

import pytest  # noqa: E402

from rommie.config import get_settings  # noqa: E402

get_settings.cache_clear()

from rommie.main import create_app  # noqa: E402


@pytest.fixture
def prod_settings(monkeypatch):
    from rommie.config import get_settings

    monkeypatch.setenv("ROMMIE_CONFIG_PATH", "/dev/null")
    monkeypatch.setenv("ROMMIE_APP__ENV", "production")
    get_settings.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()


def test_production_without_session_secret_refuses_to_start(prod_settings):
    from rommie.config import get_settings

    prod_settings.delenv("ROMMIE_AUTH__SESSION__SECRET", raising=False)
    prod_settings.setenv("ROMMIE_AUTH__MODE", "multi")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="SESSION__SECRET"):
        create_app()


def test_production_single_mode_without_admin_key_refuses(prod_settings):
    from rommie.config import get_settings

    prod_settings.setenv("ROMMIE_AUTH__SESSION__SECRET", "x" * 40)
    prod_settings.setenv("ROMMIE_AUTH__MODE", "single")
    prod_settings.delenv("ROMMIE_AUTH__ADMIN_API_KEY", raising=False)
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="ADMIN_API_KEY"):
        create_app()


def test_development_without_secret_still_starts(monkeypatch):
    from rommie.config import get_settings

    monkeypatch.setenv("ROMMIE_CONFIG_PATH", "/dev/null")
    monkeypatch.setenv("ROMMIE_APP__ENV", "development")
    monkeypatch.delenv("ROMMIE_AUTH__SESSION__SECRET", raising=False)
    get_settings.cache_clear()
    try:
        app = create_app()
        assert app is not None
    finally:
        get_settings.cache_clear()
