"""Authentication schemas."""

from typing import Any
from pydantic import BaseModel, ConfigDict
from uuid import UUID


class LoginResponse(BaseModel):
    """OIDC login initiation response."""
    model_config = ConfigDict(from_attributes=True)
    
    authorization_url: str
    state: str
    code_verifier: str  # For PKCE, returned to client for callback


class CallbackRequest(BaseModel):
    """OIDC callback request."""
    code: str
    state: str
    code_verifier: str


class TokenResponse(BaseModel):
    """Token response."""
    model_config = ConfigDict(from_attributes=True)
    
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str | None = None


class UserResponse(BaseModel):
    """User information."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    email: str
    name: str | None
    avatar_url: str | None
    role: str
    is_active: bool
    created_at: str
    last_login_at: str | None


class MeResponse(BaseModel):
    """Current user response."""
    model_config = ConfigDict(from_attributes=True)
    
    user: UserResponse
    session_id: str
    expires_at: str