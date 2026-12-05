"""Path validation and file operations utilities."""

import os
import shutil
import errno
from pathlib import Path
from typing import Union


# Allowed base paths for security
ALLOWED_BASE_PATHS = [
    Path("/roms"),
    Path("/downloads"),
]


def validate_path(path: Union[str, Path], allowed_bases: list[Path] | None = None) -> Path:
    """Validate that a path is within allowed base directories.
    
    Args:
        path: Path to validate
        allowed_bases: List of allowed base paths (default: ALLOWED_BASE_PATHS)
    
    Returns:
        Resolved absolute path
    
    Raises:
        ValueError: If path is outside allowed bases
    """
    if allowed_bases is None:
        allowed_bases = ALLOWED_BASE_PATHS
    
    resolved = Path(path).resolve()
    
    # Check if path is within any allowed base
    for base in allowed_bases:
        try:
            resolved.relative_to(base.resolve())
            return resolved
        except ValueError:
            continue
    
    raise ValueError(f"Path {path} is outside allowed directories: {allowed_bases}")


def ensure_directory(path: Union[str, Path], mode: int = 0o755) -> Path:
    """Ensure directory exists, create if needed.
    
    Args:
        path: Directory path
        mode: Directory permissions
    
    Returns:
        Path object for the directory
    """
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True, mode=mode)
    return directory


def atomic_move(src: Union[str, Path], dst: Union[str, Path]) -> None:
    """Atomically move a file to destination.
    
    Uses os.rename() which is atomic on same filesystem.
    Falls back to copy+remove for cross-device moves.
    
    Args:
        src: Source file path
        dst: Destination file path
    
    Raises:
        OSError: If move fails
    """
    src_path = Path(src)
    dst_path = Path(dst)
    
    # Ensure destination directory exists
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    
    try:
        # Try atomic rename first (same filesystem)
        os.rename(src_path, dst_path)
    except OSError as e:
        if e.errno == errno.EXDEV:
            # Cross-device: copy then remove
            shutil.copy2(src_path, dst_path)
            src_path.unlink()
        else:
            raise


def safe_hardlink(src: Union[str, Path], dst: Union[str, Path]) -> bool:
    """Create a hardlink, fallback to copy if not possible.
    
    Args:
        src: Source file path
        dst: Destination file path
    
    Returns:
        True if hardlink created, False if copied
    
    Raises:
        OSError: If both hardlink and copy fail
    """
    src_path = Path(src)
    dst_path = Path(dst)
    
    # Ensure destination directory exists
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    
    try:
        os.link(src_path, dst_path)
        return True
    except OSError as e:
        if e.errno in (errno.EXDEV, errno.EPERM, errno.EMLINK):
            # Cross-device, permission denied, or too many links: copy instead
            shutil.copy2(src_path, dst_path)
            return False
        raise


def get_file_size(path: Union[str, Path]) -> int:
    """Get file size in bytes."""
    return Path(path).stat().st_size


def get_relative_path(path: Union[str, Path], base: Union[str, Path]) -> str:
    """Get relative path from base directory."""
    return str(Path(path).resolve().relative_to(Path(base).resolve()))


def sanitize_filename(filename: str) -> str:
    """Sanitize filename for safe filesystem usage."""
    # Remove or replace problematic characters
    invalid_chars = '<>:"/\\|?*\x00-\x1f'
    for char in invalid_chars:
        filename = filename.replace(char, "_")
    
    # Remove leading/trailing spaces and dots
    filename = filename.strip(" .")
    
    # Limit length
    if len(filename) > 255:
        name, ext = os.path.splitext(filename)
        filename = name[:255 - len(ext)] + ext
    
    return filename


def ensure_unique_path(path: Union[str, Path]) -> Path:
    """Ensure path is unique by appending number if needed."""
    path = Path(path)
    if not path.exists():
        return path
    
    stem = path.stem
    suffix = path.suffix
    parent = path.parent
    counter = 1
    
    while True:
        new_name = f"{stem} ({counter}){suffix}"
        new_path = parent / new_name
        if not new_path.exists():
            return new_path
        counter += 1