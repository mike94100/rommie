"""Notification Celery tasks using Apprise."""

import asyncio
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

import apprise
from sqlalchemy import select

from rommie.celery_app import celery_app
from rommie.config import get_settings
from rommie.database import db
from rommie.models.download import DownloadRequest
from rommie.models.notification import NotificationLog
from rommie.utils.logging import get_logger

logger = get_logger(__name__)


def _redact_apprise_urls(urls: list[str] | None) -> list[str]:
    """Scheme-only form for storage: Apprise URLs embed credentials
    (webhook tokens, passwords, userinfo) and must never be persisted."""
    redacted: list[str] = []
    for url in urls or []:
        scheme = urlparse(url).scheme
        redacted.append(f"{scheme}://***" if scheme else "***")
    return redacted


# Event type configurations
NOTIFICATION_EVENTS = {
    "request_created": {"title": "New ROM Request", "type": "info"},
    "request_approved": {"title": "Request Approved", "type": "success"},
    "request_denied": {"title": "Request Denied", "type": "failure"},
    "download_started": {"title": "Download Started", "type": "info"},
    "download_completed": {"title": "Download Complete", "type": "success"},
    "download_failed": {"title": "Download Failed", "type": "failure"},
    "romm_sync_completed": {"title": "RomM Sync Complete", "type": "success"},
    "romm_sync_failed": {"title": "RomM Sync Failed", "type": "failure"},
    "source_health_degraded": {"title": "Source Degraded", "type": "warning"},
}


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def send_notification_task(
    self: Any,
    event_type: str,
    user_id: str | None = None,
    title: str | None = None,
    body: str | None = None,
    notify_type: str = "info",
    apprise_urls: list[str] | None = None,
    metadata: dict | None = None,
) -> dict:
    """Send notification via Apprise."""
    return asyncio.run(
        _send_notification_async(
            event_type, user_id, title, body, notify_type, apprise_urls, metadata, self
        )
    )


async def _send_notification_async(
    event_type: str,
    user_id: str | None,
    title: str | None,
    body: str | None,
    notify_type: str,
    apprise_urls: list[str] | None,
    metadata: dict | None,
    task_self: Any = None,
) -> dict:
    db.initialize()
    settings = get_settings()

    # Get default Apprise URLs for event type
    if apprise_urls is None:
        apprise_config = settings.apprise
        if event_type in NOTIFICATION_EVENTS:
            event_config = getattr(apprise_config, event_type, [])
            apprise_urls = event_config if event_config else apprise_config.urls
        else:
            apprise_urls = apprise_config.urls

    if not apprise_urls:
        return {"success": False, "error": "No Apprise URLs configured"}

    # Use defaults if not provided
    event_config = NOTIFICATION_EVENTS.get(event_type, {})
    title = title or event_config.get("title", "Rommie Notification")
    body = body or f"Event: {event_type}"
    notify_type = notify_type or event_config.get("type", "info")

    # Create notification log entry
    async with db.session() as session:
        notification = NotificationLog(
            event_type=event_type,
            user_id=UUID(user_id) if user_id else None,
            title=title,
            body=body,
            notify_type=notify_type,
            apprise_urls=_redact_apprise_urls(apprise_urls),
            status="pending",
        )
        session.add(notification)
        await session.commit()
        await session.refresh(notification)

    # Send via Apprise
    apobj = apprise.Apprise()
    for url in apprise_urls:
        apobj.add(url)

    try:
        success = apobj.notify(
            title=title,
            body=body,
            notify_type=notify_type,
        )

        # Update notification log
        async with db.session() as session:
            from sqlalchemy import select

            result = await session.execute(
                select(NotificationLog).where(NotificationLog.id == notification.id)
            )
            notif = result.scalar_one_or_none()
            if notif:
                notif.status = "sent" if success else "failed"
                if not success:
                    notif.error_message = "Apprise notify returned False"
                await session.commit()

        logger.info("Notification sent", event_type=event_type, success=success)
        return {"success": success}

    except Exception as e:
        logger.exception("Notification failed", event_type=event_type, error=str(e))

        async with db.session() as session:
            from sqlalchemy import select

            result = await session.execute(
                select(NotificationLog).where(NotificationLog.id == notification.id)
            )
            notif = result.scalar_one_or_none()
            if notif:
                notif.status = "failed"
                notif.error_message = str(e)
                await session.commit()

        # Retry logic
        if task_self is not None and task_self.request.retries < task_self.max_retries:
            raise task_self.retry(exc=e) from e

        return {"success": False, "error": str(e)}


@celery_app.task
def send_request_notification(
    event_type: str,
    request_id: str,
    user_id: str,
) -> dict:
    """Send notification for request events."""

    return asyncio.run(_send_request_notification_async(event_type, request_id, user_id))


async def _send_request_notification_async(
    event_type: str,
    request_id: str,
    user_id: str,
) -> dict:
    db.initialize()

    async with db.session() as session:
        result = await session.execute(
            select(DownloadRequest).where(DownloadRequest.id == request_id)
        )
        request = result.scalar_one_or_none()

        if not request:
            return {"success": False, "error": "Request not found"}

        titles = {
            "request_approved": "ROM Request Approved",
            "request_denied": "ROM Request Denied",
            "download_completed": "Download Complete",
            "download_failed": "Download Failed",
        }

        title = titles.get(event_type, "ROM Request Update")
        body = f"Game: {request.game_name} ({request.game_console})\nStatus: {request.status}"

        if request.error_message:
            body += f"\nError: {request.error_message}"

    return await _send_notification_async(
        event_type=event_type,
        user_id=user_id,
        title=title,
        body=body,
        notify_type=(
            "success"
            if event_type.endswith("_approved") or event_type.endswith("_completed")
            else "failure"
        ),
        apprise_urls=None,
        metadata={"request_id": request_id},
    )
