"""Admin API endpoints."""

import os
import shutil
from pathlib import Path
from typing import Any
from uuid import UUID

import tomli
import tomli_w
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.auth.middleware import require_admin
from rommie.celery_app import celery_app
from rommie.config import _env_overrides, _validate_without_env, get_settings, reload_settings
from rommie.database import get_db_session
from rommie.models.download import DownloadJob, DownloadRequest
from rommie.models.romm_game import RomMGame
from rommie.models.seed_attempt import SeedAttempt
from rommie.models.user import User
from rommie.schemas.admin import (
    AdminSettingsResponse,
    SeedAttemptConfirm,
    SeedAttemptCreate,
    SeedAttemptResponse,
    SettingsFieldResponse,
    SettingsUpdateRequest,
    StatsResponse,
    UserListResponse,
    UserUpdate,
)
from rommie.tasks.seed import _expected_hashes, resolve_seed_attempt
from rommie.utils.logging import get_recent_logs

router = APIRouter(prefix="/admin", tags=["Admin"])


def _disk_usage() -> dict[str, Any]:
    """Disk totals for the data, downloads and RomM library paths that exist."""
    settings = get_settings()
    usage: dict[str, Any] = {}
    for label, raw_path in (
        ("data", settings.app.data_dir),
        ("downloads", settings.downloads.staging_path),
        ("romm_library", settings.romm.library_path),
    ):
        path = Path(raw_path)
        if not path.exists():
            continue
        try:
            total, used, free = shutil.disk_usage(path)
        except OSError:
            continue
        usage[label] = {"path": str(path), "total": total, "used": used, "free": free}
    return usage


async def _database_size(session: AsyncSession) -> int:
    """Database size in bytes (PostgreSQL); 0 when unavailable (e.g. sqlite tests)."""
    try:
        result = await session.execute(text("SELECT pg_database_size(current_database())"))
        size = result.scalar_one_or_none()
        return int(size) if size is not None else 0
    except Exception:
        return 0


async def _cache_size() -> int:
    """Valkey used memory in bytes; 0 when unreachable so stats never fail on cache."""
    import valkey.asyncio as valkey

    settings = get_settings()
    client = valkey.from_url(settings.valkey.url, socket_timeout=2.0)
    try:
        info = await client.info("memory")
        return int(info.get("used_memory", 0))
    except Exception:
        return 0
    finally:
        await client.aclose()


@router.get("/users", response_model=list[UserListResponse], summary="List users")
async def list_users(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> list[UserListResponse]:
    """List all users (admin only)."""
    result = await session.execute(
        select(User).order_by(User.created_at.desc()).offset(offset).limit(limit)
    )
    users = result.scalars().all()

    return [UserListResponse.model_validate(u) for u in users]


@router.get("/users/{user_id}", response_model=UserListResponse, summary="Get user")
async def get_user(
    user_id: UUID,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> UserListResponse:
    """Get user details."""
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return UserListResponse.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserListResponse, summary="Update user")
async def update_user(
    user_id: UUID,
    user_update: UserUpdate,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> UserListResponse:
    """Update user (admin only)."""
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Prevent self-demotion
    current_user = user_data[0]
    if user.id == current_user.id and user_update.role == "user":
        raise HTTPException(status_code=400, detail="Cannot demote yourself")

    update_data = user_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)

    await session.commit()
    await session.refresh(user)

    return UserListResponse.model_validate(user)


@router.delete("/users/{user_id}", status_code=204, summary="Deactivate user")
async def deactivate_user(
    user_id: UUID,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    """Deactivate user (soft delete)."""
    current_user = user_data[0]

    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate yourself")

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_active = False
    await session.commit()


@router.get("/stats", response_model=StatsResponse, summary="Get system statistics")
async def get_stats(
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> StatsResponse:
    """Get system statistics (admin only)."""
    # Users
    total_users = await session.scalar(select(func.count(User.id)))
    active_users = await session.scalar(select(func.count(User.id)).where(User.is_active))

    # Games
    total_games = await session.scalar(select(func.count(RomMGame.id)))

    # Requests
    total_requests = await session.scalar(select(func.count(DownloadRequest.id)))
    pending_requests = await session.scalar(
        select(func.count(DownloadRequest.id)).where(
            DownloadRequest.status.in_(["PENDING", "AWAITING_SELECTION"])
        )
    )

    # Downloads
    completed_downloads = await session.scalar(
        select(func.count(DownloadJob.id)).where(DownloadJob.status == "COMPLETED")
    )
    failed_downloads = await session.scalar(
        select(func.count(DownloadJob.id)).where(DownloadJob.status == "FAILED")
    )
    total_download_size = (
        await session.scalar(
            select(func.sum(DownloadJob.total_bytes)).where(DownloadJob.status == "COMPLETED")
        )
        or 0
    )

    return StatsResponse(
        total_users=int(total_users or 0),
        active_users=int(active_users or 0),
        total_games=int(total_games or 0),
        total_requests=int(total_requests or 0),
        pending_requests=int(pending_requests or 0),
        completed_downloads=int(completed_downloads or 0),
        failed_downloads=int(failed_downloads or 0),
        total_download_size=total_download_size,
        disk_usage=_disk_usage(),
        database_size=await _database_size(session),
        cache_size=await _cache_size(),
    )


# --- Admin settings (env-locked keys are read-only; file-backed keys persist) ---

_SECRET_PATHS = {
    "auth.admin_api_key",
    "auth.oidc.client_secret",
    "auth.session.secret",
    "romm.api_key",
    "search.playmatch_api_key",
    "search.hasheous_api_key",
    "sources.minerva.qbittorrent_pass",
    "database.url",
    "valkey.url",
    "celery.broker_url",
    "celery.result_backend",
    "apprise.urls",
    "apprise.request_created",
    "apprise.request_approved",
    "apprise.request_denied",
    "apprise.download_started",
    "apprise.download_completed",
    "apprise.download_failed",
    "apprise.romm_sync_completed",
    "apprise.romm_sync_failed",
    "apprise.source_health_degraded",
}

_EDITABLE_PATHS = {
    "app.name",
    "app.base_url",
    "app.log_level",
    "app.log_format",
    "romm.url",
    "romm.library_path",
    "romm.sync_on_startup",
    "romm.sync_cron",
    "search.cache_ttl_days",
    "sources.lolroms.enabled",
    "sources.lolroms.base_url",
    "sources.lolroms.rate_limit",
    "sources.minerva.enabled",
    "sources.minerva.base_url",
    "sources.minerva.qbittorrent_url",
    "sources.minerva.qbittorrent_category",
    "sources.minerva.qbittorrent_save_path",
    "sources.minerva.use_hardlinks",
    "downloads.staging_path",
    "downloads.max_concurrent",
    "downloads.chunk_size",
    "downloads.timeout_seconds",
    "downloads.retry_attempts",
    "downloads.retry_delay_seconds",
    "dat_naming.enabled",
    "dat_naming.default_source",
    "dat_naming.console_overrides",
    "backup.enabled",
    "backup.cron",
    "backup.keep",
    "backup.directory",
}


def _flatten(data: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            flat.update(_flatten(value, path))
        else:
            flat[path] = value
    return flat


def _env_locked_paths() -> set[str]:
    return set(_flatten(_env_overrides()))


def _settings_view() -> AdminSettingsResponse:
    settings = get_settings()
    locked = _env_locked_paths()
    fields: dict[str, SettingsFieldResponse] = {}
    for path, value in _flatten(settings.model_dump()).items():
        secret = path in _SECRET_PATHS
        fields[path] = SettingsFieldResponse(
            value=None if secret else value,
            locked=secret or path in locked or path not in _EDITABLE_PATHS,
            secret=secret,
        )
    config_path = getattr(settings, "_config_path", None)
    writable = config_path is not None and os.access(config_path, os.W_OK)
    return AdminSettingsResponse(
        fields=fields,
        config_path=str(config_path) if config_path else None,
        writable=writable,
    )


def _apply_updates(merged: dict[str, Any], updates: dict[str, Any]) -> None:
    for dotted, value in updates.items():
        parts = dotted.split(".")
        node = merged
        for part in parts[:-1]:
            existing = node.get(part)
            if not isinstance(existing, dict):
                existing = {}
                node[part] = existing
            node = existing
        node[parts[-1]] = value


@router.get("/settings", response_model=AdminSettingsResponse, summary="Get settings")
async def get_admin_settings(
    user_data: tuple = Depends(require_admin),
) -> AdminSettingsResponse:
    """Current settings with per-key lock/secret flags (admin only)."""
    return _settings_view()


@router.patch("/settings", response_model=AdminSettingsResponse, summary="Update settings")
async def update_admin_settings(
    payload: SettingsUpdateRequest,
    user_data: tuple = Depends(require_admin),
) -> AdminSettingsResponse:
    """Update file-backed settings and persist them to config.toml (admin only).

    Keys set via ROMMIE_* environment variables are locked; secret keys are
    never editable through this API. Untouched file values (including any
    secrets already in the file) are preserved verbatim.
    """
    settings = get_settings()
    config_path = getattr(settings, "_config_path", None)
    if config_path is None:
        raise HTTPException(
            status_code=409,
            detail="No config file is loaded; settings are env-only and cannot be persisted",
        )

    locked = _env_locked_paths()
    for path in payload.updates:
        if path in _SECRET_PATHS or path not in _EDITABLE_PATHS or path in locked:
            reason = "locked by environment" if path in locked else "not editable"
            raise HTTPException(status_code=422, detail=f"Setting {path} is {reason}")

    path_obj = Path(config_path)
    raw: dict[str, Any] = (
        tomli.loads(path_obj.read_text(encoding="utf-8")) if path_obj.exists() else {}
    )
    merged: dict[str, Any] = {**raw}
    _apply_updates(merged, payload.updates)

    try:
        _validate_without_env(merged)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=f"Invalid settings: {e}") from e

    tmp_path = path_obj.with_suffix(".toml.tmp")
    tmp_path.write_text(tomli_w.dumps(merged), encoding="utf-8")
    os.replace(tmp_path, path_obj)

    reload_settings()
    return _settings_view()


# --- Seed-from-library attempts (match existing ROMs to Minerva torrents) ---


@router.post(
    "/seed-attempts",
    response_model=SeedAttemptResponse,
    status_code=202,
    summary="Start seed attempt",
)
async def start_seed_attempt(
    payload: SeedAttemptCreate,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> SeedAttempt:
    """Start matching a library ROM to a Minerva torrent for seeding (admin)."""
    game = await session.get(RomMGame, payload.game_id)
    if game is None:
        raise HTTPException(status_code=404, detail="Game not found in RomM mirror")

    settings = get_settings()
    library_path = (
        str(Path(settings.romm.library_path) / game.file_path) if game.file_path else None
    )
    attempt = SeedAttempt(
        game_id=payload.game_id,
        state="checking",
        library_path=library_path,
        expected_hashes=_expected_hashes(game),
    )
    session.add(attempt)
    await session.commit()
    await session.refresh(attempt)

    try:
        celery_app.send_task(
            "rommie.tasks.seed.seed_attempt_task",
            args=[str(attempt.id)],
            queue="cleanup",
        )
    except Exception as e:
        attempt.state = "failed"
        attempt.error_message = f"Failed to enqueue seed attempt: {e}"
        await session.commit()
        await session.refresh(attempt)

    return attempt


@router.get(
    "/seed-attempts", response_model=list[SeedAttemptResponse], summary="List seed attempts"
)
async def list_seed_attempts(
    limit: int = Query(50, ge=1, le=200),
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> list[SeedAttempt]:
    """List recent seed attempts (admin only)."""
    result = await session.execute(
        select(SeedAttempt).order_by(SeedAttempt.created_at.desc()).limit(limit)
    )
    return list(result.scalars().all())


@router.get(
    "/seed-attempts/{attempt_id}",
    response_model=SeedAttemptResponse,
    summary="Get seed attempt",
)
async def get_seed_attempt(
    attempt_id: UUID,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> SeedAttempt:
    """Get one seed attempt (admin only)."""
    attempt = await session.get(SeedAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Seed attempt not found")
    return attempt


@router.post(
    "/seed-attempts/{attempt_id}/confirm",
    response_model=SeedAttemptResponse,
    summary="Resolve mismatched seed attempt",
)
async def confirm_seed_attempt(
    attempt_id: UUID,
    payload: SeedAttemptConfirm,
    user_data: tuple = Depends(require_admin),
) -> SeedAttempt:
    """Apply the admin decision for a mismatched attempt (admin only).

    ``replace`` overwrites the library ROM with the verified torrent file
    and hardlinks them; ``separate`` seeds from the torrent dir only;
    ``abort`` deletes the torrent and its data. The library is never
    modified by the automatic matching task on a mismatch.
    """
    try:
        return await resolve_seed_attempt(attempt_id, payload.action)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e


@router.get("/logs", summary="Get recent logs")
async def get_logs(
    lines: int = Query(100, ge=1, le=1000),
    user_data: tuple = Depends(require_admin),
) -> list[dict[str, Any]]:
    """Get recent application logs (in-memory ring buffer, oldest first)."""
    return get_recent_logs(lines)
