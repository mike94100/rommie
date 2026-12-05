"""Session management."""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from itsdangerous import TimestampSigner, BadSignature, SignatureExpired

from rommie.config import get_settings
from rommie.models.user import User, Session


class SessionManager:
    """Session management with signed cookies."""
    
    def __init__(self):
        self.settings = get_settings()
        self.signer = TimestampSigner(self.settings.auth.session.secret)
    
    def create_session_id(self) -> str:
        """Create a new session ID."""
        return secrets.token_urlsafe(32)
    
    def sign_session_id(self, session_id: str) -> str:
        """Sign session ID for cookie."""
        return self.signer.sign(session_id.encode()).decode()
    
    def unsign_session_id(self, signed: str, max_age: int | None = None) -> str:
        """Unsign and verify session ID."""
        max_age = max_age or (self.settings.auth.session.ttl_days * 86400)
        return self.signer.unsign(signed.encode(), max_age=max_age).decode()
    
    async def create_session(
        self,
        user: User,
        role: str,
        request: Any,
        session: AsyncSession,
    ) -> str:
        """Create a new session."""
        session_id = self.create_session_id()
        expires_at = datetime.now(timezone.utc) + timedelta(days=self.settings.auth.session.ttl_days)
        
        db_session = Session(
            id=session_id,
            user_id=user.id,
            role=role,
            ip_address=request.client.host if request.client else "unknown",
            user_agent=request.headers.get("user-agent", "unknown"),
            expires_at=expires_at,
        )
        
        session.add(db_session)
        await session.commit()
        
        return self.sign_session_id(session_id)
    
    async def get_session(
        self,
        signed_session_id: str,
        session: AsyncSession,
    ) -> Session | None:
        """Get session by signed ID."""
        try:
            session_id = self.unsign_session_id(signed_session_id)
        except (BadSignature, SignatureExpired):
            return None
        
        result = await session.execute(
            select(Session).where(Session.id == session_id)
        )
        return result.scalar_one_or_none()
    
    async def delete_session(self, session_id: str, session: AsyncSession) -> bool:
        """Delete a session."""
        result = await session.execute(
            delete(Session).where(Session.id == session_id)
        )
        await session.commit()
        return result.rowcount > 0
    
    async def cleanup_expired(self, session: AsyncSession) -> int:
        """Clean up expired sessions."""
        result = await session.execute(
            delete(Session).where(Session.expires_at < datetime.now(timezone.utc))
        )
        await session.commit()
        return result.rowcount


# Global session manager
session_manager = SessionManager()


async def create_session(
    user: User,
    role: str,
    request: Any,
    db_session: AsyncSession,
) -> str:
    """Create a new session for user."""
    return await session_manager.create_session(user, role, request, db_session)


async def get_session(
    signed_session_id: str,
    db_session: AsyncSession,
) -> Session | None:
    """Get session by signed ID."""
    return await session_manager.get_session(signed_session_id, db_session)


async def delete_session(
    session_id: str,
    db_session: AsyncSession,
) -> bool:
    """Delete a session."""
    return await session_manager.delete_session(session_id, db_session)


async def cleanup_expired_sessions(db_session: AsyncSession) -> int:
    """Clean up expired sessions."""
    return await session_manager.cleanup_expired(db_session)