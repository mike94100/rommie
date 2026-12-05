"""Schemas package."""
from rommie.schemas.public import *
from rommie.schemas.auth import *
from rommie.schemas.library import *
from rommie.schemas.requests import *
from rommie.schemas.downloads import *
from rommie.schemas.sources import *
from rommie.schemas.admin import *

__all__ = [
    # Public
    "PublicConfigResponse",
    "SearchResponse",
    "GameDetailResponse",
    # Auth
    "LoginResponse",
    "TokenResponse",
    "UserResponse",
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