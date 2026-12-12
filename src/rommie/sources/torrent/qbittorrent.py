"""qBittorrent Web API client."""

from dataclasses import dataclass
from enum import StrEnum
from types import TracebackType
from typing import Any, cast

import httpx


class TorrentState(StrEnum):
    """qBittorrent torrent states (WebUI API v2 `state` values).

    Note there is no "completed" state value: finished torrents report an
    UP-family state with progress == 1.0. Use TorrentInfo.is_complete.
    """

    ERROR = "error"
    MISSING_FILES = "missingFiles"
    UPLOADING = "uploading"
    PAUSED_UP = "pausedUP"
    QUEUED_UP = "queuedUP"
    STALLED_UP = "stalledUP"
    CHECKING_UP = "checkingUP"
    FORCED_UP = "forcedUP"
    ALLOCATING = "allocating"
    DOWNLOADING = "downloading"
    META_DL = "metaDL"
    PAUSED_DL = "pausedDL"
    QUEUED_DL = "queuedDL"
    STALLED_DL = "stalledDL"
    CHECKING_DL = "checkingDL"
    FORCED_DL = "forcedDL"
    CHECKING_RESUME_DATA = "checkingResumeData"
    MOVING = "moving"
    UNKNOWN = "unknown"

    @classmethod
    def from_str(cls, value: str) -> "TorrentState":
        """Parse a wire state, mapping unrecognised values to UNKNOWN."""
        try:
            return cls(value)
        except ValueError:
            return cls.UNKNOWN


@dataclass
class TorrentInfo:
    """Torrent information from qBittorrent."""

    hash: str
    name: str
    state: TorrentState
    progress: float  # 0.0 to 1.0
    downloaded: int
    uploaded: int
    size: int
    ratio: float
    seeds: int
    peers: int
    download_speed: int
    upload_speed: int
    eta: int
    category: str
    save_path: str
    completion_on: int | None = None

    @property
    def is_complete(self) -> bool:
        """Download finished (any UP/checkingUP state at full progress)."""
        return self.progress >= 1.0


@dataclass
class TorrentFile:
    """Single file inside a torrent (WebUI API /torrents/files)."""

    name: str
    size: int
    progress: float
    priority: int
    index: int  # position in the files list = id for setFilePrio


class QBittorrentClient:
    """qBittorrent Web API v2 client."""

    def __init__(
        self,
        base_url: str = "http://localhost:8080",
        username: str = "admin",
        password: str = "admin",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self._client: httpx.AsyncClient | None = None
        self._sid: str | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
            )
        return self._client

    async def login(self) -> bool:
        """Login to qBittorrent Web UI."""
        if self._sid:
            return True

        response = await self.client.post(
            f"{self.base_url}/api/v2/auth/login",
            data={"username": self.username, "password": self.password},
            headers={"Referer": self.base_url},
        )

        if response.status_code == 200 and response.text == "Ok.":
            # Get session cookie
            self._sid = response.cookies.get("SID")
            return True

        return False

    async def _request(self, method: str, endpoint: str, **kwargs: Any) -> httpx.Response:
        """Make authenticated request."""
        await self.login()

        cookies = {"SID": self._sid} if self._sid else None
        response = await self.client.request(
            method,
            f"{self.base_url}{endpoint}",
            cookies=cookies,
            **kwargs,
        )

        # Handle session expiry
        if response.status_code == 403:
            self._sid = None
            await self.login()
            cookies = {"SID": self._sid} if self._sid else None
            response = await self.client.request(
                method,
                f"{self.base_url}{endpoint}",
                cookies=cookies,
                **kwargs,
            )

        response.raise_for_status()
        return response

    async def add_torrent(
        self,
        magnet_or_url: str,
        category: str = "rommie",
        save_path: str | None = None,
        tags: list[str] | None = None,
        paused: bool = False,
        use_auto_torrent_management: bool = True,
    ) -> str:
        """Add torrent by magnet link or URL.

        Returns:
            Torrent hash (infohash)
        """
        data = {
            "urls": magnet_or_url,
            "category": category,
            "paused": str(paused).lower(),
            "autoTMM": str(use_auto_torrent_management).lower(),
        }

        if save_path:
            data["savepath"] = save_path
        if tags:
            data["tags"] = ",".join(tags)

        response = await self._request("POST", "/api/v2/torrents/add", data=data)

        # Response is "Ok." on success, hash not returned directly
        # We need to find the torrent by name/category
        return response.text

    async def add_torrent_file(
        self,
        torrent_file: bytes,
        category: str = "rommie",
        save_path: str | None = None,
        tags: list[str] | None = None,
        paused: bool = False,
    ) -> str:
        """Add torrent from .torrent file."""
        files = {"torrents": ("torrent.torrent", torrent_file, "application/x-bittorrent")}

        data = {
            "category": category,
            "paused": str(paused).lower(),
        }

        if save_path:
            data["savepath"] = save_path
        if tags:
            data["tags"] = ",".join(tags)

        response = await self._request(
            "POST",
            "/api/v2/torrents/add",
            data=data,
            files=files,
        )

        return response.text

    async def get_torrents(
        self,
        category: str | None = None,
        filter: str | None = None,
    ) -> list[TorrentInfo]:
        """Get list of torrents."""
        params = {}
        if category:
            params["category"] = category
        if filter:
            params["filter"] = filter

        response = await self._request("GET", "/api/v2/torrents/info", params=params)
        torrents_data = response.json()

        return [
            TorrentInfo(
                hash=t["hash"],
                name=t["name"],
                state=TorrentState.from_str(t["state"]),
                progress=t["progress"],
                downloaded=t["downloaded"],
                uploaded=t["uploaded"],
                size=t["size"],
                ratio=t["ratio"],
                seeds=t["num_seeds"],
                peers=t["num_leechs"],
                download_speed=t["dlspeed"],
                upload_speed=t["upspeed"],
                eta=t["eta"],
                category=t["category"],
                save_path=t["save_path"],
                completion_on=t.get("completion_on"),
            )
            for t in torrents_data
        ]

    async def get_torrent(self, torrent_hash: str) -> TorrentInfo | None:
        """Get specific torrent info."""
        torrents = await self.get_torrents()
        for t in torrents:
            if t.hash == torrent_hash:
                return t
        return None

    async def get_torrent_files(self, torrent_hash: str) -> list[TorrentFile]:
        """List files inside a torrent (empty until metadata resolves)."""
        response = await self._request(
            "GET", "/api/v2/torrents/files", params={"hash": torrent_hash}
        )
        return [
            TorrentFile(
                name=str(item.get("name", "")),
                size=int(item.get("size", 0)),
                progress=float(item.get("progress", 0.0)),
                priority=int(item.get("priority", 0)),
                index=index,
            )
            for index, item in enumerate(response.json())
        ]

    async def set_file_priority(
        self, torrent_hash: str, file_ids: list[int], priority: int
    ) -> bool:
        """Set download priority for torrent files (0 = skip, 1 = normal)."""
        response = await self._request(
            "POST",
            "/api/v2/torrents/setFilePrio",
            data={
                "hash": torrent_hash,
                "id": "|".join(str(file_id) for file_id in file_ids),
                "priority": str(priority),
            },
        )
        return response.text == "Ok."

    async def pause_torrent(self, torrent_hash: str) -> bool:
        """Pause torrent."""
        response = await self._request(
            "POST",
            "/api/v2/torrents/pause",
            data={"hashes": torrent_hash},
        )
        return response.text == "Ok."

    async def recheck_torrent(self, torrent_hash: str) -> bool:
        """Force a hash recheck of the torrent's files (paused-safe: read-only)."""
        response = await self._request(
            "POST",
            "/api/v2/torrents/recheck",
            data={"hashes": torrent_hash},
        )
        return response.text == "Ok."

    async def resume_torrent(self, torrent_hash: str) -> bool:
        """Resume torrent."""
        response = await self._request(
            "POST",
            "/api/v2/torrents/resume",
            data={"hashes": torrent_hash},
        )
        return response.text == "Ok."

    async def delete_torrent(self, torrent_hash: str, delete_files: bool = False) -> bool:
        """Delete torrent."""
        response = await self._request(
            "POST",
            "/api/v2/torrents/delete",
            data={"hashes": torrent_hash, "deleteFiles": str(delete_files).lower()},
        )
        return response.text == "Ok."

    async def reannounce_torrent(self, torrent_hash: str) -> bool:
        """Force reannounce to trackers."""
        response = await self._request(
            "POST",
            "/api/v2/torrents/reannounce",
            data={"hashes": torrent_hash},
        )
        return response.text == "Ok."

    async def set_category(self, torrent_hash: str, category: str) -> bool:
        """Set torrent category."""
        response = await self._request(
            "POST",
            "/api/v2/torrents/setCategory",
            data={"hashes": torrent_hash, "category": category},
        )
        return response.text == "Ok."

    async def set_location(self, torrent_hash: str, location: str) -> bool:
        """Set torrent save location."""
        response = await self._request(
            "POST",
            "/api/v2/torrents/setLocation",
            data={"hashes": torrent_hash, "location": location},
        )
        return response.text == "Ok."

    async def get_app_version(self) -> str:
        """Get qBittorrent version."""
        response = await self._request("GET", "/api/v2/app/version")
        return response.text

    async def get_app_preferences(self) -> dict:
        """Get application preferences."""
        response = await self._request("GET", "/api/v2/app/preferences")
        return cast("dict[Any, Any]", response.json())

    async def close(self) -> None:
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self) -> "QBittorrentClient":
        await self.login()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.close()
