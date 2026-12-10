"""Download Request API endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.auth.middleware import require_admin, require_auth
from rommie.database import get_db_session
from rommie.downloads.queue import enqueue_approved_request
from rommie.models.download import DownloadRequest
from rommie.notifications.manager import NotificationManager
from rommie.schemas.requests import (
    RequestCreate,
    RequestListResponse,
    RequestResponse,
    RequestUpdate,
)
from rommie.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/requests", tags=["Requests"])


@router.get("", response_model=RequestListResponse, summary="List download requests")
async def list_requests(
    status: str | None = Query(None, description="Filter by status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_data: tuple = Depends(require_auth),
    session: AsyncSession = Depends(get_db_session),
) -> RequestListResponse:
    """List download requests (user sees own, admin sees all)."""
    user, _, _ = user_data

    query = select(DownloadRequest)

    # Filter by user unless admin
    if user.role != "admin":
        query = query.where(DownloadRequest.user_id == user.id)

    if status:
        query = query.where(DownloadRequest.status == status)

    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await session.scalar(count_query) or 0

    # Order by requested_at desc
    query = query.order_by(DownloadRequest.requested_at.desc())
    query = query.offset(offset).limit(limit)

    result = await session.execute(query)
    requests = result.scalars().all()

    return RequestListResponse(
        total=total,
        limit=limit,
        offset=offset,
        requests=[RequestResponse.model_validate(r) for r in requests],
    )


@router.post(
    "",
    response_model=RequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create download request",
)
async def create_request(
    request_data: RequestCreate,
    user_data: tuple = Depends(require_auth),
    session: AsyncSession = Depends(get_db_session),
) -> RequestResponse:
    """Create a new download request."""
    user, _, _ = user_data

    # Check if game exists in RomM
    if request_data.game_id:
        from rommie.models.romm_game import RomMGame

        result = await session.execute(select(RomMGame).where(RomMGame.id == request_data.game_id))
        game = result.scalar_one_or_none()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found in RomM library")

    # Create request
    download_request = DownloadRequest(
        user_id=user.id,
        game_id=request_data.game_id,
        game_name=request_data.game_name,
        game_console=request_data.game_console,
        game_hashes=request_data.game_hashes,
        source_id=request_data.source_id,
        priority=request_data.priority,
    )

    session.add(download_request)
    await session.commit()
    await session.refresh(download_request)

    # Notify admins; a broker/outage failure must not fail the created request.
    try:
        await NotificationManager().notify_request_created(download_request.id, user.id)
    except Exception as e:
        logger.warning("Failed to queue request-created notification", error=str(e))

    return RequestResponse.model_validate(download_request)


@router.get("/{request_id}", response_model=RequestResponse, summary="Get request details")
async def get_request(
    request_id: UUID,
    user_data: tuple = Depends(require_auth),
    session: AsyncSession = Depends(get_db_session),
) -> RequestResponse:
    """Get download request details."""
    user, _, _ = user_data

    result = await session.execute(select(DownloadRequest).where(DownloadRequest.id == request_id))
    download_request = result.scalar_one_or_none()

    if not download_request:
        raise HTTPException(status_code=404, detail="Request not found")

    # Check permissions
    if user.role != "admin" and download_request.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    return RequestResponse.model_validate(download_request)


@router.patch("/{request_id}", response_model=RequestResponse, summary="Update request (admin)")
async def update_request(
    request_id: UUID,
    request_update: RequestUpdate,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> RequestResponse:
    """Update download request (admin only)."""
    result = await session.execute(select(DownloadRequest).where(DownloadRequest.id == request_id))
    download_request = result.scalar_one_or_none()

    if not download_request:
        raise HTTPException(status_code=404, detail="Request not found")

    previous_status = download_request.status

    # Update fields
    if request_update.status:
        download_request.status = request_update.status
        if request_update.status == "APPROVED" or request_update.status == "DENIED":
            download_request.approved_at = func.now()
            download_request.approved_by = user_data[0].id

    if request_update.priority:
        download_request.priority = request_update.priority

    await session.commit()
    await session.refresh(download_request)

    # Notify the requester of the decision (best-effort, as on create).
    try:
        manager = NotificationManager()
        if request_update.status == "APPROVED":
            await manager.notify_request_approved(download_request.id, download_request.user_id)
        elif request_update.status == "DENIED":
            await manager.notify_request_denied(download_request.id, download_request.user_id)
    except Exception as e:
        logger.warning("Failed to queue request-decision notification", error=str(e))

    # Approval transition: create the download job and enqueue it. Failures
    # are recorded as a FAILED job (see enqueue_approved_request) and must
    # not fail the admin's update.
    if request_update.status == "APPROVED" and previous_status != "APPROVED":
        try:
            await enqueue_approved_request(session, download_request)
            await session.refresh(download_request)
        except Exception as e:
            logger.warning(
                "Failed to enqueue download for approved request",
                request_id=str(download_request.id),
                error=str(e),
            )

    return RequestResponse.model_validate(download_request)
