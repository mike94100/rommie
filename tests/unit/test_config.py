"""Tests for configuration system."""

import pytest

from rommie.config import AppConfig, OIDCConfig


def test_app_config_defaults():
    """Test default app configuration values."""
    config = AppConfig()
    assert config.name == "Rommie"
    assert config.env == "production"
    assert config.base_url == "http://localhost:8000"
    assert config.data_dir == "/data"
    assert config.log_level == "INFO"
    assert config.log_format == "json"


def test_auth_settings_defaults():
    """Test default auth settings values."""
    from rommie.config import AuthSettings, SessionConfig

    config = AuthSettings()
    assert config.mode == "multi"
    assert config.admin_api_key == ""
    assert isinstance(config.oidc, OIDCConfig)
    assert isinstance(config.session, SessionConfig)


def test_oidc_config_defaults():
    """Test default OIDC configuration values."""
    config = OIDCConfig()
    assert config.issuer == ""
    assert config.client_id == ""
    assert config.client_secret == ""
    assert config.scopes == ["openid", "profile", "email", "groups"]
    assert config.admin_groups == ["rommie-admins", "administrators"]
    assert config.user_groups == ["rommie-users", "users"]
    assert config.provider == "pocketid"
    assert config.redirect_uri == ""


def test_settings_from_env(monkeypatch):
    """Test settings loading from environment variables."""
    monkeypatch.setenv("ROMMIE_APP__NAME", "TestApp")
    monkeypatch.setenv("ROMMIE_AUTH__MODE", "single")
    monkeypatch.setenv("ROMMIE_AUTH__ADMIN_API_KEY", "test-key")
    monkeypatch.setenv("ROMMIE_ROMM__URL", "http://test:8080")
    monkeypatch.setenv("ROMMIE_DATABASE__URL", "sqlite+aiosqlite:///:memory:")

    # Need to clear the cache
    from rommie.config import get_settings

    get_settings.cache_clear()

    settings = get_settings()
    assert settings.app.name == "TestApp"
    assert settings.auth.mode == "single"
    assert settings.auth.admin_api_key == "test-key"
    assert settings.romm.url == "http://test:8080"
    assert settings.database.url == "sqlite+aiosqlite:///:memory:"


def test_explicit_missing_config_path_fails_fast(monkeypatch, tmp_path):
    """ROMMIE_CONFIG_PATH set-but-missing must raise, not silently fall back."""
    from rommie.config import get_settings

    monkeypatch.setenv("ROMMIE_CONFIG_PATH", str(tmp_path / "missing.toml"))
    get_settings.cache_clear()
    try:
        with pytest.raises(FileNotFoundError, match="ROMMIE_CONFIG_PATH"):
            get_settings()
    finally:
        get_settings.cache_clear()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
