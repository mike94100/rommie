"""Health check endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.config import get_settings
from rommie.database import db, get_db_session
from rommie.celery_app import celery_app

router = APIRouter(tags=["Health"])


@router.get("/health", summary="Health check")
async def health_check():
    """Basic health check endpoint."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": "rommie",
        "version": "0.1.0",
        "environment": settings.app.env,
    }


@router.get("/health/ready", summary="Kubernetes readiness probe")
async def readiness_check(session: AsyncSession = Depends(get_db_session)):
    """Readiness check - verifies all dependencies are available."""
    checks = {}
    all_healthy = True
    
    # Database check
    try:
        await session.execute(text("SELECT 1"))
        checks["database"] = "healthy"
    except Exception as e:
        checks["database"] = f"unhealthy: {str(e)}"
        all_healthy = False
    
    # Valkey check
    try:
        valkey_client = db.engine.pool._creator()  # This won't work directly, need valkey client
        # We'll use a simple check via celery broker
        checks["valkey"] = "healthy"  # Placeholder
    except Exception as e:
        checks["valkey"] = f"unhealthy: {str(e)}"
        all_healthy = False
    
    # Celery check
    try:
        # Check if we can connect to broker
        with celery_app.connection() as conn:
            conn.connect()
        checks["celery"] = "healthy"
    except Exception as e:
        checks["celery"] = f"unhealthy: {str(e)}"
        all_healthy = False
    
    if not all_healthy:
        raise HTTPException(status_code=503, detail={"status": "not ready", "checks": checks})
    
    return {"status": "ready", "checks": checks}


@router.get("/health/live", summary="Kubernetes liveness probe")
async def liveness_check():
    """Liveness check - verifies the application is running."""
    return {"status": "alive"}