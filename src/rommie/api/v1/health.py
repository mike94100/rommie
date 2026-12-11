"""Health check endpoints."""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.celery_app import celery_app
from rommie.config import get_settings
from rommie.database import get_db_session

router = APIRouter(tags=["Health"])


@router.get("/health", summary="Health check")
async def health_check() -> dict[str, Any]:
    """Basic health check endpoint."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": "rommie",
        "version": "0.1.0",
        "environment": settings.app.env,
    }


@router.get("/health/ready", summary="Kubernetes readiness probe")
async def readiness_check(session: AsyncSession = Depends(get_db_session)) -> dict[str, Any]:
    """Readiness check - verifies all dependencies are available."""
    checks = {}
    all_healthy = True

    # Database check (failure detail trimmed: this endpoint is unauthenticated)
    try:
        await session.execute(text("SELECT 1"))
        checks["database"] = "healthy"
    except Exception:
        checks["database"] = "unhealthy"
        all_healthy = False

    # Valkey check
    import valkey.asyncio as valkey

    settings = get_settings()
    valkey_client = valkey.from_url(settings.valkey.url, socket_timeout=2.0)
    try:
        await valkey_client.ping()
        checks["valkey"] = "healthy"
    except Exception:
        checks["valkey"] = "unhealthy"
        all_healthy = False
    finally:
        await valkey_client.aclose()

    # Celery check (sync connect offloaded so it cannot block the event loop)
    def _celery_ping() -> None:
        with celery_app.connection() as conn:
            conn.connect()

    try:
        await asyncio.to_thread(_celery_ping)
        checks["celery"] = "healthy"
    except Exception:
        checks["celery"] = "unhealthy"
        all_healthy = False

    if not all_healthy:
        raise HTTPException(status_code=503, detail={"status": "not ready", "checks": checks})

    return {"status": "ready", "checks": checks}


@router.get("/health/live", summary="Kubernetes liveness probe")
async def liveness_check() -> dict[str, Any]:
    """Liveness check - verifies the application is running."""
    return {"status": "alive"}
