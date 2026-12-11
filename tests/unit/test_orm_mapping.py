"""ORM mapping must configure cleanly (ambiguous-FK class of bugs fail fast here)."""

from sqlalchemy.orm import configure_mappers


def test_all_mappers_configure():
    import rommie.models  # noqa: F401  (imports every model module)

    configure_mappers()  # raises on ambiguous FKs / bad back_populates


def test_database_initialize_in_test_env(monkeypatch):
    """Test env uses NullPool, which rejects pool_size/max_overflow kwargs."""
    import asyncio

    from sqlalchemy.pool import NullPool

    monkeypatch.setenv("ROMMIE_CONFIG_PATH", "/dev/null")
    monkeypatch.setenv("ROMMIE_APP__ENV", "test")
    monkeypatch.setenv(
        "ROMMIE_DATABASE__URL", "postgresql+asyncpg://rommie:pass@localhost:5432/rommie"
    )

    from rommie.config import get_settings
    from rommie.database import Database

    get_settings.cache_clear()
    try:
        database = Database()
        database.initialize()  # must not raise TypeError on pool kwargs
        assert isinstance(database.engine.pool, NullPool)
        asyncio.run(database.close())
    finally:
        get_settings.cache_clear()


def test_database_initialize_is_idempotent(monkeypatch):
    """Repeated initialize() (every Celery task calls it) must not leak engines."""
    import asyncio

    monkeypatch.setenv("ROMMIE_CONFIG_PATH", "/dev/null")
    monkeypatch.setenv("ROMMIE_APP__ENV", "test")
    monkeypatch.setenv(
        "ROMMIE_DATABASE__URL", "postgresql+asyncpg://rommie:pass@localhost:5432/rommie"
    )

    from rommie.config import get_settings
    from rommie.database import Database

    get_settings.cache_clear()
    try:
        database = Database()
        database.initialize()
        first_engine = database.engine
        database.initialize()
        assert database.engine is first_engine
        asyncio.run(database.close())
    finally:
        get_settings.cache_clear()


def test_download_request_relationships_resolve():
    from rommie.models.download import DownloadRequest

    mapper = DownloadRequest.__mapper__
    for rel in ("user", "approver", "game", "source", "download_jobs"):
        assert rel in mapper.relationships, rel
