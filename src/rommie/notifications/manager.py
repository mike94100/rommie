"""Notification manager for sending notifications via Apprise."""

from typing import Any
from uuid import UUID

from rommie.config import get_settings
from rommie.tasks.notifications import (
    send_notification_task,
    send_request_notification,
)


class NotificationManager:
    """High-level notification manager."""
    
    def __init__(self):
        self.settings = get_settings()
    
    async def notify_request_created(self, request_id: UUID, user_id: UUID) -> None:
        """Notify admins of new request."""
        send_notification_task.delay(
            event_type="request_created",
            user_id=str(user_id),
            metadata={"request_id": str(request_id)},
        )
    
    async def notify_request_approved(self, request_id: UUID, user_id: UUID) -> None:
        """Notify user that request was approved."""
        send_request_notification.delay(
            event_type="request_approved",
            request_id=str(request_id),
            user_id=str(user_id),
        )
    
    async def notify_request_denied(self, request_id: UUID, user_id: UUID) -> None:
        """Notify user that request was denied."""
        send_request_notification.delay(
            event_type="request_denied",
            request_id=str(request_id),
            user_id=str(user_id),
        )
    
    async def notify_download_started(self, request_id: UUID, user_id: UUID) -> None:
        """Notify user that download started."""
        send_request_notification.delay(
            event_type="download_started",
            request_id=str(request_id),
            user_id=str(user_id),
        )
    
    async def notify_download_completed(self, request_id: UUID, user_id: UUID) -> None:
        """Notify user that download completed."""
        send_request_notification.delay(
            event_type="download_completed",
            request_id=str(request_id),
            user_id=str(user_id),
        )
    
    async def notify_download_failed(self, request_id: UUID, user_id: UUID) -> None:
        """Notify user that download failed."""
        send_request_notification.delay(
            event_type="download_failed",
            request_id=str(request_id),
            user_id=str(user_id),
        )
    
    async def notify_romm_sync_completed(
        self,
        games_added: int,
        games_updated: int,
    ) -> None:
        """Notify admins of RomM sync completion."""
        send_notification_task.delay(
            event_type="romm_sync_completed",
            title="RomM Sync Completed",
            body=f"Added: {games_added}, Updated: {games_updated}",
            notify_type="success",
        )
    
    async def notify_romm_sync_failed(self, error: str) -> None:
        """Notify admins of RomM sync failure."""
        send_notification_task.delay(
            event_type="romm_sync_failed",
            title="RomM Sync Failed",
            body=f"Error: {error}",
            notify_type="failure",
        )
    
    async def notify_source_degraded(self, source_id: str, error: str) -> None:
        """Notify admins of source degradation."""
        send_notification_task.delay(
            event_type="source_health_degraded",
            title=f"Source Degraded: {source_id}",
            body=f"Error: {error}",
            notify_type="warning",
        )