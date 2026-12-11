"""Configuration management for Rommie.

Supports config.toml file + environment variable overrides.
Environment variables use double underscore (__) for nesting.
Example: ROMMIE_AUTH__OIDC__ISSUER=https://auth.example.com
"""

from __future__ import annotations

import copy
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, get_args, get_origin

import tomli
import tomli_w
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppConfig(BaseModel):
    name: str = "Rommie"
    env: str = "production"
    base_url: str = "http://localhost:8000"
    data_dir: str = "/data"
    log_level: str = "INFO"
    log_format: str = "json"


class AuthConfig(BaseModel):
    mode: str = "multi"  # single | multi
    admin_api_key: str = ""


class OIDCConfig(BaseModel):
    issuer: str = ""
    client_id: str = ""
    client_secret: str = ""
    scopes: list[str] = Field(default_factory=lambda: ["openid", "profile", "email", "groups"])
    admin_groups: list[str] = Field(default_factory=lambda: ["rommie-admins", "administrators"])
    user_groups: list[str] = Field(default_factory=lambda: ["rommie-users", "users"])
    provider: str = "pocketid"  # pocketid | authentik | authelia | generic
    redirect_uri: str = ""


class SessionConfig(BaseModel):
    secret: str = ""
    ttl_days: int = 30
    cookie_name: str = "rommie_session"


class AuthSettings(BaseModel):
    mode: str = "multi"
    admin_api_key: str = ""
    oidc: OIDCConfig = Field(default_factory=OIDCConfig)
    session: SessionConfig = Field(default_factory=SessionConfig)


class RomMConfig(BaseModel):
    url: str = "http://romm:8080"
    api_key: str = ""
    library_path: str = "/roms"
    sync_on_startup: bool = True
    sync_cron: str = "0 3 * * *"  # Daily at 3am


class SearchConfig(BaseModel):
    playmatch_api_key: str = ""
    playmatch_api_url: str = "https://api.playmatch.io/v1"
    hasheous_api_key: str = ""
    hasheous_api_url: str = "https://api.hasheous.com/v1"
    cache_ttl_days: int = 30


class LOLROMsConfig(BaseModel):
    base_url: str = "https://lolroms.com"
    rate_limit: float = 0.5
    enabled: bool = False


class MinervaConfig(BaseModel):
    base_url: str = "https://minerva-archive.com"
    qbittorrent_url: str = "http://qbittorrent:8080"
    qbittorrent_user: str = "admin"
    qbittorrent_pass: str = "admin"
    qbittorrent_category: str = "rommie"
    qbittorrent_save_path: str = "/downloads/torrents"
    use_hardlinks: bool = True
    enabled: bool = False


class SourcesConfig(BaseModel):
    lolroms: LOLROMsConfig = Field(default_factory=LOLROMsConfig)
    minerva: MinervaConfig = Field(default_factory=MinervaConfig)


class DownloadsConfig(BaseModel):
    staging_path: str = "/downloads/staging"
    max_concurrent: int = 1
    chunk_size: int = 1048576  # 1MB
    timeout_seconds: int = 3600
    retry_attempts: int = 3
    retry_delay_seconds: int = 30


class ValkeyConfig(BaseModel):
    url: str = "valkey://valkey:6379"
    key_prefix: str = "rommie:"


class DatabaseConfig(BaseModel):
    url: str = "postgresql+asyncpg://rommie:password@postgres:5432/rommie"
    pool_size: int = 10
    max_overflow: int = 20


class CeleryConfig(BaseModel):
    broker_url: str = "redis://valkey:6379/1"  # kombu has no valkey transport
    result_backend: str = "redis://valkey:6379/2"
    task_serializer: str = "json"
    result_serializer: str = "json"
    timezone: str = "UTC"
    beat_schedule: dict[str, Any] = Field(default_factory=dict)


class AppriseConfig(BaseModel):
    urls: list[str] = Field(default_factory=list)
    # Per-event overrides
    request_created: list[str] = Field(default_factory=list)
    request_approved: list[str] = Field(default_factory=list)
    request_denied: list[str] = Field(default_factory=list)
    download_started: list[str] = Field(default_factory=list)
    download_completed: list[str] = Field(default_factory=list)
    download_failed: list[str] = Field(default_factory=list)
    romm_sync_completed: list[str] = Field(default_factory=list)
    romm_sync_failed: list[str] = Field(default_factory=list)
    source_health_degraded: list[str] = Field(default_factory=list)


class DATNamingConfig(BaseModel):
    enabled: bool = True
    default_source: str = "no-intro"  # no-intro | redump | tosec
    console_overrides: dict[str, str] = Field(default_factory=dict)


class BackupConfig(BaseModel):
    """Scheduled pg_dump backups to a bind-mounted directory."""

    enabled: bool = True
    cron: str = "0 1 * * *"  # daily at 01:00 (minute hour dom month dow)
    keep: int = 7  # newest N dumps retained
    directory: str = "/backups"  # container path (compose bind-mounts ./backups)


def _field_annotation(path: list[str]) -> Any:
    """Return the pydantic field annotation for a nested Settings path, or None."""
    model: type[BaseModel] | None = Settings
    annotation: Any = None
    for part in path:
        if model is None:
            return None
        field = model.model_fields.get(part)
        if field is None:
            return None
        annotation = field.annotation
        args = [a for a in get_args(annotation) if a is not type(None)]
        target = args[0] if len(args) == 1 else annotation
        model = target if isinstance(target, type) and issubclass(target, BaseModel) else None
    return annotation


def _coerce_env_value(value: str, path: list[str]) -> Any:
    """Coerce a ROMMIE_* env string to the shape its Settings field expects."""
    annotation = _field_annotation(path)
    origin = get_origin(annotation)
    text = value.strip()
    if origin is list or annotation is list:
        if text.startswith("["):
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                pass
        return [item.strip() for item in text.split(",") if item.strip()] if text else []
    if (origin is dict or annotation is dict) and text.startswith("{"):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
    return value


def _env_overrides() -> dict[str, Any]:
    """Collect ROMMIE_<SECTION>__<KEY> env vars as a nested override dict.

    pydantic-settings treats init kwargs (here: the TOML dict) as higher
    priority than env vars, so an explicit overlay is required for the
    documented behaviour that environment variables override config.toml.
    """
    overrides: dict[str, Any] = {}
    prefix = "ROMMIE_"
    for env_key, value in sorted(os.environ.items()):
        upper_key = env_key.upper()
        if not upper_key.startswith(prefix):
            continue
        parts = [part.lower() for part in upper_key[len(prefix) :].split("__") if part]
        if not parts or parts == ["config_path"]:
            continue
        node: dict[str, Any] = overrides
        for part in parts[:-1]:
            existing = node.get(part)
            if not isinstance(existing, dict):
                existing = {}
                node[part] = existing
            node = existing
        node[parts[-1]] = _coerce_env_value(value, parts)
    return overrides


def _validate_without_env(merged: dict[str, Any]) -> Settings:
    """Validate an already-merged dict without pydantic-settings re-reading ROMMIE_* env.

    ``model_validate`` on a ``BaseSettings`` subclass still consults the env
    source (and can fail parsing values we already overlaid correctly), so
    temporarily lift the ROMMIE_* variables for the validation call only.
    """
    saved = {
        key: os.environ.pop(key) for key in list(os.environ) if key.upper().startswith("ROMMIE_")
    }
    try:
        return Settings.model_validate(merged)
    finally:
        os.environ.update(saved)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Overlay ``override`` onto ``base`` recursively (override wins)."""
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


class Settings(BaseSettings):
    """Main settings class with config.toml + env var support."""

    model_config = SettingsConfigDict(
        env_prefix="ROMMIE_",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore",
    )

    app: AppConfig = Field(default_factory=AppConfig)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    romm: RomMConfig = Field(default_factory=RomMConfig)
    search: SearchConfig = Field(default_factory=SearchConfig)
    sources: SourcesConfig = Field(default_factory=SourcesConfig)
    downloads: DownloadsConfig = Field(default_factory=DownloadsConfig)
    valkey: ValkeyConfig = Field(default_factory=ValkeyConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    celery: CeleryConfig = Field(default_factory=CeleryConfig)
    apprise: AppriseConfig = Field(default_factory=AppriseConfig)
    dat_naming: DATNamingConfig = Field(default_factory=DATNamingConfig)
    backup: BackupConfig = Field(default_factory=BackupConfig)

    # Internal: path to config file
    _config_path: Path | None = None

    @field_validator("auth", mode="before")
    @classmethod
    def parse_auth(cls, v: Any) -> Any:
        if isinstance(v, dict):
            return AuthSettings(**v)
        return v

    @classmethod
    def from_toml(cls, config_path: Path | str) -> Settings:
        """Load settings from config.toml file, then apply env var overrides."""
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")

        with open(path, "rb") as f:
            toml_data = tomli.load(f)

        # Env vars (ROMMIE_*) override TOML values. pydantic-settings would
        # normally rank init kwargs (the TOML dict) above env vars, so
        # overlay the env values explicitly before validation.
        merged = _deep_merge(toml_data, _env_overrides())
        settings = _validate_without_env(merged)
        settings._config_path = path
        return settings

    def to_toml(self, config_path: Path | str | None = None) -> str:
        """Export current settings to TOML format."""
        path = Path(config_path) if config_path else self._config_path
        if not path:
            raise ValueError("No config path specified")

        # Convert to dict, excluding internal fields
        data = self.model_dump(exclude={"_config_path"})
        return tomli_w.dumps(data)

    def save(self, config_path: Path | str | None = None) -> None:
        """Save current settings to config.toml."""
        path = Path(config_path) if config_path else self._config_path
        if not path:
            raise ValueError("No config path specified")

        toml_str = self.to_toml(path)
        with open(path, "wb") as f:
            f.write(toml_str.encode())
        self._config_path = path


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance.

    Priority:
    1. Config file (if ROMMIE_CONFIG_PATH env var set)
    2. Default config.toml in /config/
    3. Environment variables only
    """
    config_path_env = os.getenv("ROMMIE_CONFIG_PATH")

    if config_path_env:
        config_path = Path(config_path_env)
        if not config_path.exists():
            raise FileNotFoundError(
                f"ROMMIE_CONFIG_PATH is set but does not exist: {config_path} "
                "(refusing to silently fall back to default locations)"
            )
        return Settings.from_toml(config_path)

    # Check default locations
    default_paths = [
        Path("/config/config.toml"),
        Path("./config.toml"),
        Path("./config/config.toml"),
    ]

    for path in default_paths:
        if path.exists():
            return Settings.from_toml(path)

    # No config file, use env vars only (through the same overlay path so
    # comma-separated list values etc. parse identically in both modes)
    overrides = _env_overrides()
    if overrides:
        return _validate_without_env(overrides)
    return Settings()


def reload_settings() -> Settings:
    """Force reload settings (clears cache)."""
    get_settings.cache_clear()
    return get_settings()
