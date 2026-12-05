"""Download Source API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.database import get_db_session
from rommie.auth.middleware import require_admin
from rommie.models.download import DownloadSource
from rommie.schemas.sources import (
    SourceCreate,
    SourceUpdate,
    SourceResponse,
    SourceTestResponse,
)

router = APIRouter(tags=["Sources"])


@router.get("", response_model=list[SourceResponse], summary="List download sources")
async def list_sources(
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """List all download sources (admin only)."""
    result = await session.execute(
        select(DownloadSource).order_by(DownloadSource.priority)
    )
    sources = result.scalars().all()
    
    return [SourceResponse.model_validate(s) for s in sources]


@router.post("", response_model=SourceResponse, status_code=status.HTTP_201_CREATED, summary="Create download source")
async def create_source(
    source_data: SourceCreate,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Create a new download source."""
    # Check if ID already exists
    result = await session.execute(
        select(DownloadSource).where(DownloadSource.id == source_data.id)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Source ID already exists")
    
    source = DownloadSource(**source_data.model_dump())
    session.add(source)
    await session.commit()
    await session.refresh(source)
    
    return SourceResponse.model_validate(source)


@router.get("/{source_id}", response_model=SourceResponse, summary="Get source details")
async def get_source(
    source_id: str,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Get download source details."""
    result = await session.execute(
        select(DownloadSource).where(DownloadSource.id == source_id)
    )
    source = result.scalar_one_or_none()
    
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    
    return SourceResponse.model_validate(source)


@router.patch("/{source_id}", response_model=SourceResponse, summary="Update source")
async def update_source(
    source_id: str,
    source_update: SourceUpdate,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Update download source."""
    result = await session.execute(
        select(DownloadSource).where(DownloadSource.id == source_id)
    )
    source = result.scalar_one_or_none()
    
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    
    # Update fields
    update_data = source_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(source, field, value)
    
    await session.commit()
    await session.refresh(source)
    
    return SourceResponse.model_validate(source)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete source")
async def delete_source(
    source_id: str,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Delete download source."""
    result = await session.execute(
        select(DownloadSource).where(DownloadSource.id == source_id)
    )
    source = result.scalar_one_or_none()
    
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    
    await session.delete(source)
    await session.commit()


@router.post("/{source_id}/test", response_model=SourceTestResponse, summary="Test source connectivity")
async def test_source(
    source_id: str,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Test source connectivity."""
    result = await session.execute(
        select(DownloadSource).where(DownloadSource.id == source_id)
    )
    source = result.scalar_one_or_none()
    
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    
    # TODO: Implement actual source testing
    # For now, return mock response
    return SourceTestResponse(
        success=True,
        message="Source test not implemented yet",
        latency_ms=None,
    )