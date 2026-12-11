"""Rommie - Self-hosted ROM Management Application.

A FastAPI application for managing game ROM files with RomM integration,
external search APIs, and download sources.
"""

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest
from prometheus_fastapi_instrumentator import Instrumentator
from starlette.middleware.sessions import SessionMiddleware

from rommie.api.v1 import (
    admin,
    auth,
    downloads,
    health,
    library,
    public,
    search,
    sources,
)
from rommie.api.v1 import (
    requests as requests_router,
)
from rommie.auth.middleware import require_admin
from rommie.config import get_settings
from rommie.database import db
from rommie.utils.logging import install_log_buffer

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
install_log_buffer()

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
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
        try:
            from rommie.celery_app import celery_app

            celery_app.send_task(
                "rommie.tasks.romm_sync.romm_full_sync_task",
                args=["startup"],
                queue="romm_sync",
            )
        except Exception as e:
            # Broker may not be reachable yet; the API must still come up and
            # the scheduled beat sync will retry on its next run.
            logger.warning("Could not queue startup RomM sync", error=str(e))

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

    # Fail closed in production: a missing/short session secret would let
    # anyone forge signed session cookies (the fallback below is ephemeral
    # per-process and dev/test only — never a public constant).
    session_secret = settings.auth.session.secret
    if settings.app.env == "production":
        if len(session_secret) < 32:
            raise RuntimeError(
                "ROMMIE_AUTH__SESSION__SECRET must be set to at least 32 characters in production"
            )
        if settings.auth.mode == "single" and not settings.auth.admin_api_key:
            raise RuntimeError(
                "ROMMIE_AUTH__ADMIN_API_KEY must be set in single-user mode in production"
            )
    elif not session_secret:
        logger.warning(
            "auth.session.secret not set; using an ephemeral per-process secret (dev/test only)"
        )
        session_secret = secrets.token_urlsafe(32)

    # Session middleware (required by the OIDC login/callback handlers,
    # which read/write request.session for PKCE state)
    app.add_middleware(
        SessionMiddleware,
        secret_key=session_secret,
        session_cookie=settings.auth.session.cookie_name,
        max_age=settings.auth.session.ttl_days * 86400,
        same_site="lax",
        https_only=settings.app.env == "production",
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.app.base_url] if settings.app.env == "production" else ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Prometheus metrics (admin-only scrape endpoint — never unauthenticated)
    Instrumentator().instrument(app)

    @app.get("/api/metrics", include_in_schema=False, dependencies=[Depends(require_admin)])
    async def metrics() -> Response:
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

    # Global exception handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception", path=request.url.path, error=str(exc))
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    # Manually include router routes (workaround for FastAPI 0.162.5 include_router bug)
    from fastapi.routing import APIRoute

    routers_to_include = [
        (health.router, "/api"),
        (public.router, "/api"),
        (auth.router, "/auth"),
        (search.router, "/api"),
        (library.router, "/api"),
        (requests_router.router, "/api"),
        (downloads.router, "/api"),
        (sources.router, "/api"),
        (admin.router, "/api"),
    ]

    for router, prefix in routers_to_include:
        for route in router.routes:
            if isinstance(route, APIRoute):
                # Create new route with prefixed path instead of modifying in place
                new_path = prefix + route.path
                new_route = APIRoute(
                    path=new_path,
                    endpoint=route.endpoint,
                    methods=route.methods,
                    name=route.name,
                    response_model=route.response_model,
                    status_code=route.status_code,
                    tags=route.tags,
                    dependencies=route.dependencies,
                    summary=route.summary,
                    description=route.description,
                    response_description=route.response_description,
                    responses=route.responses,
                    deprecated=route.deprecated,
                    operation_id=route.operation_id,
                    include_in_schema=route.include_in_schema,
                    callbacks=route.callbacks,
                    openapi_extra=route.openapi_extra,
                )
                app.router.routes.append(new_route)

    # SPA serving: in production the unified image ships the built web app at
    # web/dist (see docker/Dockerfile) and the API serves it, so :8000 is the
    # whole app. Disabled in test env (API-only tests get plain 404s) and when
    # no build output exists (local backend-only development).
    frontend_dist = Path(__file__).resolve().parents[2] / "web" / "dist"
    if settings.app.env != "test" and (frontend_dist / "index.html").is_file():

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str) -> FileResponse:
            if full_path == "api" or full_path.startswith(("api/", "auth/", "docs", "redoc")):
                raise HTTPException(status_code=404, detail="Not found")
            candidate = (frontend_dist / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and candidate.is_relative_to(frontend_dist.resolve())
            ):
                return FileResponse(candidate)
            return FileResponse(frontend_dist / "index.html")

    return app


# Create app instance
app = create_app()


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "rommie.main:app",
        host="127.0.0.1",  # local dev only; Docker runs uvicorn directly
        port=8000,
        reload=settings.app.env == "development",
        log_config=None,  # Use structlog
    )
