"""Authentication package."""

from rommie.auth.middleware import get_current_user, optional_auth, require_admin, require_auth
from rommie.auth.oidc import OIDCClient
from rommie.auth.session import (
    cleanup_expired_sessions,
    create_session,
    delete_session,
    get_session,
)

__all__ = [
    "OIDCClient",
    "create_session",
    "get_session",
    "delete_session",
    "cleanup_expired_sessions",
    "get_current_user",
    "require_auth",
    "require_admin",
    "optional_auth",
]
