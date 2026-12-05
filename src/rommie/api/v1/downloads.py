"""Download Job API endpoints."""

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID

from rommie.database import get_db_session
from rommie.auth.middleware import require_auth, require_admin
from rommie.models.download import DownloadJob
from rommie.schemas.downloads import DownloadJobResponse, DownloadProgressResponse

router = APIRouter(tags=["Downloads"])


@router.get("", response_model=list[DownloadJobResponse], summary="List download jobs")
async def list_downloads(
    status: str | None = Query(None, description="Filter by status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """List download jobs (admin only)."""
    query = select(DownloadJob)
    
    if status:
        query = query.where(DownloadJob.status == status)
    
    query = query.order_by(DownloadJob.started_at.desc().nullslast())
    query = query.offset(offset).limit(limit)
    
    result = await session.execute(query)
    jobs = result.scalars().all()
    
    return [DownloadJobResponse.model_validate(j) for j in jobs]


@router.get("/{job_id}", response_model=DownloadJobResponse, summary="Get download job")
async def get_download(
    job_id: UUID,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Get download job details."""
    result = await session.execute(
        select(DownloadJob).where(DownloadJob.id == job_id)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Download job not found")
    
    return DownloadJobResponse.model_validate(job)


@router.get("/{job_id}/progress", summary="Get download progress (SSE)")
async def download_progress(
    job_id: UUID,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Get real-time download progress via Server-Sent Events."""
    # TODO: Implement SSE endpoint
    raise HTTPException(status_code=501, detail="SSE not implemented yet")