"""Atomic file operations for downloads."""

import errno
import os
import shutil
from pathlib import Path

from rommie.utils.paths import (
    ensure_directory,
    ensure_unique_path,
    sanitize_filename,
    validate_path,
)


# Re-export with download-specific context
async def atomic_move(
    src: str | Path,
    dst: str | Path,
    allowed_bases: list[Path] | None = None,
) -> None:
    """Atomically move downloaded file to final destination.

    Uses os.rename() for atomicity on same filesystem.
    Falls back to copy+remove for cross-device moves.

    Args:
        src: Source file (staging area)
        dst: Destination file (RomM library)
        allowed_bases: Allowed base directories for security
    """
    src_path = Path(src)
    dst_path = Path(dst)

    # Validate paths
    validate_path(src_path, allowed_bases)
    validate_path(dst_path, allowed_bases)

    # Ensure destination directory exists
    ensure_directory(dst_path.parent)

    try:
        os.rename(src_path, dst_path)
    except OSError as e:
        if e.errno == errno.EXDEV:
            # Cross-device: copy then remove
            shutil.copy2(src_path, dst_path)
            src_path.unlink()
        else:
            raise


async def safe_hardlink(
    src: str | Path,
    dst: str | Path,
    allowed_bases: list[Path] | None = None,
) -> bool:
    """Create hardlink for torrent download, fallback to copy.

    Args:
        src: Source file (qBittorrent download)
        dst: Destination file (RomM library)
        allowed_bases: Allowed base directories for security

    Returns:
        True if hardlink created, False if copied
    """
    src_path = Path(src)
    dst_path = Path(dst)

    # Validate paths
    validate_path(src_path, allowed_bases)
    validate_path(dst_path, allowed_bases)

    # Ensure destination directory exists
    ensure_directory(dst_path.parent)

    try:
        os.link(src_path, dst_path)
        return True
    except OSError as e:
        if e.errno in (errno.EXDEV, errno.EPERM, errno.EMLINK):
            # Cross-device, permission denied, or too many links: copy instead
            shutil.copy2(src_path, dst_path)
            return False
        raise


async def stage_download(
    url: str,
    staging_dir: str | Path,
    filename: str | None = None,
) -> Path:
    """Download file to staging area.

    Args:
        url: Download URL
        staging_dir: Staging directory
        filename: Optional filename (derived from URL if not provided)

    Returns:
        Path to staged file
    """
    from urllib.parse import urlparse

    import httpx

    staging_path = ensure_directory(staging_dir)

    if not filename:
        parsed = urlparse(url)
        filename = Path(parsed.path).name or "download"

    # Sanitize filename
    filename = sanitize_filename(filename)

    file_path = staging_path / filename

    # Ensure unique path
    file_path = ensure_unique_path(file_path)

    # Download with streaming
    async with (
        httpx.AsyncClient(timeout=3600.0, follow_redirects=True) as client,
        client.stream("GET", url) as response,
    ):
        response.raise_for_status()

        with open(file_path, "wb") as f:
            async for chunk in response.aiter_bytes(chunk_size=1024 * 1024):
                f.write(chunk)

    return file_path


async def cleanup_staging(staging_path: str | Path) -> None:
    """Clean up staging file/directory."""
    path = Path(staging_path)
    if path.exists():
        if path.is_file():
            path.unlink()
        else:
            shutil.rmtree(path)
