"""Admin API endpoints."""

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID

from rommie.database import get_db_session
from rommie.auth.middleware import require_admin
from rommie.models.user import User
from rommie.models.download import DownloadRequest, DownloadJob
from rommie.models.romm_game import RomMGame
from rommie.schemas.admin import UserListResponse, UserUpdate, StatsResponse

router = APIRouter(tags=["Admin"])


@router.get("/users", response_model=list[UserListResponse], summary="List users")
async def list_users(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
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
):
    """Get user details."""
    result = await session.execute(
        select(User).where(User.id == user_id)
    )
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
):
    """Update user (admin only)."""
    result = await session.execute(
        select(User).where(User.id == user_id)
    )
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
):
    """Deactivate user (soft delete)."""
    current_user = user_data[0]
    
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate yourself")
    
    result = await session.execute(
        select(User).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.is_active = False
    await session.commit()


@router.get("/stats", response_model=StatsResponse, summary="Get system statistics")
async def get_stats(
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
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
    total_download_size = await session.scalar(
        select(func.sum(DownloadJob.total_bytes)).where(DownloadJob.status == "COMPLETED")
    ) or 0
    
    return StatsResponse(
        total_users=total_users,
        active_users=active_users,
        total_games=total_games,
        total_requests=total_requests,
        pending_requests=pending_requests,
        completed_downloads=completed_downloads,
        failed_downloads=failed_downloads,
        total_download_size=total_download_size,
        disk_usage={},  # TODO: Implement
        database_size=0,  # TODO: Implement
        cache_size=0,  # TODO: Implement
    )


@router.get("/logs", summary="Get recent logs")
async def get_logs(
    lines: int = Query(100, ge=1, le=1000),
    user_data: tuple = Depends(require_admin),
):
    """Get recent application logs."""
    # TODO: Implement log retrieval
    raise HTTPException(status_code=501, detail="Not implemented")