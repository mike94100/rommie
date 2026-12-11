"""Authentication middleware and dependencies."""

import hmac
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.auth.session import get_session
from rommie.config import get_settings
from rommie.database import get_db_session
from rommie.models.user import User

# API key header for single-user mode
api_key_header = APIKeyHeader(name="Authorization", auto_error=False)


async def get_current_user(
    request: Request,
    db_session: AsyncSession = Depends(get_db_session),
) -> tuple[User, str, Any]:
    """Get current authenticated user from session or API key."""
    settings = get_settings()

    # Single-user mode: check API key
    if settings.auth.mode == "single":
        api_key = request.headers.get("Authorization", "").removeprefix("Bearer ")
        # Empty configured key must never authenticate (fail closed).
        if not settings.auth.admin_api_key or not hmac.compare_digest(
            api_key, settings.auth.admin_api_key
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key",
            )

        # Create or get admin user (race-safe: on unique-email conflict from
        # a concurrent first request, roll back and re-select the winner)
        from sqlalchemy import select
        from sqlalchemy.exc import IntegrityError

        result = await db_session.execute(select(User).where(User.email == "admin@rommie.local"))
        user = result.scalar_one_or_none()

        if not user:
            user = User(
                email="admin@rommie.local",
                name="Administrator",
                role="admin",
                is_active=True,
            )
            db_session.add(user)
            try:
                await db_session.commit()
            except IntegrityError:
                await db_session.rollback()
                result = await db_session.execute(
                    select(User).where(User.email == "admin@rommie.local")
                )
                user = result.scalar_one_or_none()
            if user is None:  # pragma: no cover - conflict winner must exist
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to provision admin user",
                )
            await db_session.refresh(user)

        # Create a dummy session object
        class DummySession:
            expires_at = datetime.now(UTC) + timedelta(days=365)

        return user, "admin-api-key", DummySession()

    # Multi-user mode: check session cookie
    session_cookie = request.cookies.get(settings.auth.session.cookie_name)
    if not session_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    session_obj = await get_session(session_cookie, db_session)
    if not session_obj or session_obj.is_expired:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid",
        )

    # Get user
    from sqlalchemy import select

    result = await db_session.execute(select(User).where(User.id == session_obj.user_id))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    return user, session_cookie, session_obj


async def require_auth(
    user_data: tuple = Depends(get_current_user),
) -> tuple:
    """Require authentication (raises 401 if not authenticated)."""
    return user_data


async def require_admin(
    user_data: tuple = Depends(get_current_user),
) -> tuple:
    """Require admin role (raises 403 if not admin)."""
    user, session_id, session_obj = user_data

    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )

    return user_data


async def optional_auth(
    request: Request,
    db_session: AsyncSession = Depends(get_db_session),
) -> tuple | None:
    """Optional authentication - returns user if authenticated, None otherwise."""
    try:
        return await get_current_user(request, db_session)
    except HTTPException:
        return None
