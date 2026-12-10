"""Admin API endpoints."""

import shutil
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.auth.middleware import require_admin
from rommie.config import get_settings
from rommie.database import get_db_session
from rommie.models.download import DownloadJob, DownloadRequest
from rommie.models.romm_game import RomMGame
from rommie.models.user import User
from rommie.schemas.admin import StatsResponse, UserListResponse, UserUpdate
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
        select(func.count(DownloadRequest.id)).where(DownloadRequest.status == "PENDING")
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


@router.get("/logs", summary="Get recent logs")
async def get_logs(
    lines: int = Query(100, ge=1, le=1000),
    user_data: tuple = Depends(require_admin),
) -> list[dict[str, Any]]:
    """Get recent application logs (in-memory ring buffer, oldest first)."""
    return get_recent_logs(lines)
