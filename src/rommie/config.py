"""Configuration management for Rommie.

Supports config.toml file + environment variable overrides.
Environment variables use double underscore (__) for nesting.
Example: ROMMIE_AUTH__OIDC__ISSUER=https://auth.example.com
"""

import os
from pathlib import Path
from typing import Any
from functools import lru_cache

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
    broker_url: str = "valkey://valkey:6379/1"
    result_backend: str = "valkey://valkey:6379/2"
    task_serializer: str = "json"
    result_serializer: str = "json"
    timezone: str = "UTC"
    beat_schedule: dict = Field(default_factory=dict)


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
    
    # Internal: path to config file
    _config_path: Path | None = None
    
    @field_validator("auth", mode="before")
    @classmethod
    def parse_auth(cls, v: Any) -> Any:
        if isinstance(v, dict):
            return AuthSettings(**v)
        return v
    
    @classmethod
    def from_toml(cls, config_path: Path | str) -> "Settings":
        """Load settings from config.toml file, then apply env var overrides."""
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")
        
        with open(path, "rb") as f:
            toml_data = tomli.load(f)
        
        # Create instance with toml data, then env vars will be applied by pydantic-settings
        settings = cls(**toml_data)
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
        if config_path.exists():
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
    
    # No config file, use env vars only
    return Settings()


def reload_settings() -> Settings:
    """Force reload settings (clears cache)."""
    get_settings.cache_clear()
    return get_settings()