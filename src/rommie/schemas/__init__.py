"""Schemas package."""

from rommie.schemas.admin import (
    StatsResponse,
    UserListResponse,
    UserUpdate,
)
from rommie.schemas.auth import (
    CallbackRequest,
    LoginResponse,
    MeResponse,
    TokenResponse,
    UserResponse,
)
from rommie.schemas.downloads import (
    DownloadJobResponse,
    DownloadProgressResponse,
)
from rommie.schemas.library import (
    LibraryGameResponse,
    LibraryResponse,
    SyncRequest,
    SyncResponse,
)
from rommie.schemas.public import (
    GameDetailResponse,
    PublicConfigResponse,
)
from rommie.schemas.requests import (
    RequestCandidate,
    RequestCreate,
    RequestListResponse,
    RequestResponse,
    RequestSelectCandidate,
    RequestUpdate,
)
from rommie.schemas.search import SearchResponse
from rommie.schemas.sources import (
    SourceCreate,
    SourceResponse,
    SourceTestResponse,
    SourceUpdate,
)

__all__ = [
    # Public
    "PublicConfigResponse",
    "SearchResponse",
    "GameDetailResponse",
    # Auth
    "LoginResponse",
    "TokenResponse",
    "UserResponse",
    "MeResponse",
    "CallbackRequest",
    # Library
    "LibraryResponse",
    "LibraryGameResponse",
    "SyncRequest",
    "SyncResponse",
    # Requests
    "RequestCreate",
    "RequestUpdate",
    "RequestResponse",
    "RequestListResponse",
    "RequestCandidate",
    "RequestSelectCandidate",
    # Downloads
    "DownloadJobResponse",
    "DownloadProgressResponse",
    # Sources
    "SourceCreate",
    "SourceUpdate",
    "SourceResponse",
    "SourceTestResponse",
    # Admin
    "UserListResponse",
    "UserUpdate",
    "StatsResponse",
]
