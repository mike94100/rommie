"""Rommie - Self-hosted ROM Management Application.

A FastAPI application for managing game ROM files with RomM integration,
external search APIs, and download sources.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
import structlog

from rommie.config import get_settings, reload_settings
from rommie.database import db, get_db_session
from rommie.api.v1 import (
    health,
    auth,
    public,
    search,
    library,
    requests as requests_router,
    downloads,
    sources,
    admin,
)


# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer(),
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    settings = get_settings()
    
    logger.info("Starting Rommie", version="0.1.0", env=settings.app.env)
    
    # Initialize database
    db.initialize()
    logger.info("Database initialized")
    
    # Create tables if needed (dev only)
    if settings.app.env == "development":
        await db.create_tables()
        logger.info("Database tables created")
    
    # Startup tasks
    if settings.romm.sync_on_startup:
        logger.info("RomM sync on startup enabled")
        # TODO: Trigger initial sync via Celery
    
    yield
    
    # Shutdown
    logger.info("Shutting down Rommie")
    await db.close()
    logger.info("Database connections closed")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    
    app = FastAPI(
        title="Rommie",
        description="Self-hosted ROM Management Application",
        version="0.1.0",
        docs_url="/docs" if settings.app.env != "production" else None,
        redoc_url="/redoc" if settings.app.env != "production" else None,
        openapi_url="/api/openapi.json" if settings.app.env != "production" else None,
        lifespan=lifespan,
    )
    
    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.app.base_url] if settings.app.env == "production" else ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Prometheus metrics
    Instrumentator().instrument(app).expose(app, endpoint="/api/metrics")
    
    # Global exception handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled exception", path=request.url.path, error=str(exc))
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )
    
    # Include routers
    app.include_router(health.router, prefix="/api", tags=["Health"])
    app.include_router(public.router, prefix="/api", tags=["Public"])
    app.include_router(auth.router, prefix="/auth", tags=["Authentication"])
    app.include_router(search.router, prefix="/api", tags=["Search"])
    app.include_router(library.router, prefix="/api", tags=["Library"])
    app.include_router(requests_router.router, prefix="/api", tags=["Requests"])
    app.include_router(downloads.router, prefix="/api", tags=["Downloads"])
    app.include_router(sources.router, prefix="/api", tags=["Sources"])
    app.include_router(admin.router, prefix="/api", tags=["Admin"])
    
    return app


# Create app instance
app = create_app()


if __name__ == "__main__":
    import uvicorn
    
    settings = get_settings()
    uvicorn.run(
        "rommie.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.app.env == "development",
        log_config=None,  # Use structlog
    )