"""Integration fixtures: real PostgreSQL via ROMMIE_DATABASE__URL or testcontainers.

Skips automatically when neither an explicit database URL nor a Docker daemon
(for testcontainers) is available, so local unit runs stay hermetic.
"""

import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

TABLES = (
    "notification_log",
    "download_jobs",
    "download_requests",
    "search_cache",
    "romm_sync_log",
    "romm_games",
    "sessions",
    "users",
    "download_sources",
)


def _asyncpg_url(url: str) -> str:
    if url.startswith("postgresql+asyncpg://"):
        return url
    if url.startswith("postgresql://"):
        return "postgresql+asyncpg://" + url.removeprefix("postgresql://")
    if url.startswith("postgres://"):
        return "postgresql+asyncpg://" + url.removeprefix("postgres://")
    return url


@pytest.fixture(scope="module")
def integration_database_url() -> Iterator[str]:
    explicit = os.environ.get("ROMMIE_DATABASE__URL")
    if explicit:
        yield _asyncpg_url(explicit)
        return

    try:
        from testcontainers.postgres import PostgresContainer

        container = PostgresContainer(
            "postgres:18-alpine",
            username="rommie",
            password="testpass",
            dbname="rommie",
        )
        container.start()
    except Exception as e:  # noqa: BLE001 - any docker/testcontainers failure means "skip"
        pytest.skip(f"No ROMMIE_DATABASE__URL set and testcontainers unavailable: {e}")

    try:
        yield _asyncpg_url(container.get_connection_url())
    finally:
        container.stop()


def _run_migrations(database_url: str) -> None:
    env = {
        **os.environ,
        "PYTHONPATH": str(SRC),
        "ROMMIE_CONFIG_PATH": "/dev/null",
        "ROMMIE_APP__ENV": "test",
        "ROMMIE_DATABASE__URL": database_url,
    }
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, f"alembic upgrade head failed:\n{result.stdout}\n{result.stderr}"


@pytest_asyncio.fixture
async def app_client(
    integration_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[object]:
    """FastAPI app wired to the integration DB with single-mode auth."""
    import httpx
    from sqlalchemy import text

    monkeypatch.setenv("ROMMIE_CONFIG_PATH", "/dev/null")
    monkeypatch.setenv("ROMMIE_APP__ENV", "test")
    monkeypatch.setenv("ROMMIE_DATABASE__URL", integration_database_url)
    monkeypatch.setenv("ROMMIE_AUTH__MODE", "single")
    monkeypatch.setenv("ROMMIE_AUTH__ADMIN_API_KEY", "integration-test-key")
    monkeypatch.setenv("ROMMIE_VALKEY__URL", "valkey://localhost:6379/0")
    monkeypatch.setenv("ROMMIE_CELERY__BROKER_URL", "redis://localhost:6379/1")
    monkeypatch.setenv("ROMMIE_CELERY__RESULT_BACKEND", "redis://localhost:6379/2")

    _run_migrations(integration_database_url)

    from rommie.config import get_settings

    get_settings.cache_clear()
    from rommie.database import db
    from rommie.main import app

    db.initialize()
    try:
        async with db.session() as session:
            await session.execute(
                text("TRUNCATE " + ", ".join(TABLES) + " RESTART IDENTITY CASCADE")
            )
            await session.commit()

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
            headers={"Authorization": "Bearer integration-test-key"},
        ) as client:
            yield client
    finally:
        await db.close()
        get_settings.cache_clear()
