"""Cryptographic hash utilities."""

import binascii
import hashlib
from pathlib import Path
from typing import Any

import xxhash


def calculate_crc32(file_path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    """Calculate CRC32 hash of a file."""
    crc = 0
    with open(file_path, "rb") as f:
        while chunk := f.read(chunk_size):
            crc = binascii.crc32(chunk, crc)
    return format(crc & 0xFFFFFFFF, "08x")


def calculate_md5(file_path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    """Calculate MD5 hash of a file."""
    hash_obj = hashlib.md5(usedforsecurity=False)  # ROM identification hash, not security
    with open(file_path, "rb") as f:
        while chunk := f.read(chunk_size):
            hash_obj.update(chunk)
    return hash_obj.hexdigest()


def calculate_sha1(file_path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    """Calculate SHA1 hash of a file."""
    hash_obj = hashlib.sha1(usedforsecurity=False)  # ROM identification hash, not security
    with open(file_path, "rb") as f:
        while chunk := f.read(chunk_size):
            hash_obj.update(chunk)
    return hash_obj.hexdigest()


def calculate_sha256(file_path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    """Calculate SHA256 hash of a file."""
    hash_obj = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(chunk_size):
            hash_obj.update(chunk)
    return hash_obj.hexdigest()


def calculate_xxhash64(file_path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    """Calculate XXH64 hash of a file (fast)."""
    hash_obj = xxhash.xxh64()
    with open(file_path, "rb") as f:
        while chunk := f.read(chunk_size):
            hash_obj.update(chunk)
    return hash_obj.hexdigest()


def calculate_hashes(
    file_path: str | Path,
    algorithms: list[str] | None = None,
    chunk_size: int = 1024 * 1024,
) -> dict[str, str]:
    """Calculate multiple hashes for a file in a single pass.

    Args:
        file_path: Path to the file
        algorithms: List of algorithms to calculate.
                    Supported: crc32, md5, sha1, sha256, xxh64
                    Default: all
        chunk_size: Read chunk size in bytes

    Returns:
        Dictionary of algorithm -> hash
    """
    if algorithms is None:
        algorithms = ["crc32", "md5", "sha1", "sha256"]

    # Initialize hash objects (md5/sha1 are ROM identifiers, not security)
    hash_objects: dict[str, Any] = {}
    for algo in algorithms:
        if algo == "crc32":
            hash_objects[algo] = 0  # CRC32 uses integer
        elif algo == "md5":
            hash_objects[algo] = hashlib.md5(usedforsecurity=False)
        elif algo == "sha1":
            hash_objects[algo] = hashlib.sha1(
                usedforsecurity=False
            )  # ROM identification hash, not security
        elif algo == "sha256":
            hash_objects[algo] = hashlib.sha256()
        elif algo == "xxh64":
            hash_objects[algo] = xxhash.xxh64()
        else:
            raise ValueError(f"Unsupported algorithm: {algo}")

    # Single pass through file
    with open(file_path, "rb") as f:
        while chunk := f.read(chunk_size):
            for algo, obj in hash_objects.items():
                if algo == "crc32":
                    hash_objects[algo] = binascii.crc32(chunk, obj)
                else:
                    obj.update(chunk)

    # Finalize hashes
    results = {}
    for algo, obj in hash_objects.items():
        if algo == "crc32":
            results[algo] = format(obj & 0xFFFFFFFF, "08x")
        else:
            results[algo] = obj.hexdigest()

    return results


def normalized_hashes(hashes: dict[str, str] | None) -> dict[str, str]:
    """Lowercase algorithm + value, strip whitespace, drop empty values."""
    return {
        str(algo).strip().lower(): str(value).strip().lower()
        for algo, value in (hashes or {}).items()
        if value is not None and str(value).strip() and str(algo).strip()
    }


def hashes_exactly_match(candidate: dict[str, str], expected: dict[str, str]) -> bool:
    """True iff both sides non-empty, share ≥1 algorithm, and ALL shared algos agree.

    "Exactly" is over the shared algorithms only: a candidate/expected pair
    with disjoint algorithm sets never matches (no shared proof), and any
    conflict on a shared algorithm rejects the candidate.
    """
    cand = normalized_hashes(candidate)
    exp = normalized_hashes(expected)
    if not cand or not exp:
        return False
    shared = set(cand) & set(exp)
    if not shared:
        return False
    return all(cand[algo] == exp[algo] for algo in shared)


def verify_hashes(
    file_path: str | Path,
    expected_hashes: dict[str, str],
    algorithms: list[str] | None = None,
) -> dict[str, bool]:
    """Verify file hashes against expected values.

    Args:
        file_path: Path to the file
        expected_hashes: Dictionary of algorithm -> expected hash
        algorithms: Algorithms to verify (default: all in expected_hashes)

    Returns:
        Dictionary of algorithm -> verification result (True/False)
    """
    if algorithms is None:
        algorithms = list(expected_hashes.keys())

    actual_hashes = calculate_hashes(file_path, algorithms)

    results = {}
    for algo in algorithms:
        expected = expected_hashes.get(algo, "").lower()
        actual = actual_hashes.get(algo, "").lower()
        results[algo] = expected == actual if expected else False

    return results


async def calculate_hashes_async(
    file_path: str | Path,
    algorithms: list[str] | None = None,
    chunk_size: int = 1024 * 1024,
) -> dict[str, str]:
    """Async version of calculate_hashes."""
    import asyncio

    return await asyncio.to_thread(calculate_hashes, file_path, algorithms, chunk_size)


async def verify_hashes_async(
    file_path: str | Path,
    expected_hashes: dict[str, str],
    algorithms: list[str] | None = None,
) -> dict[str, bool]:
    """Async version of verify_hashes."""
    import asyncio

    return await asyncio.to_thread(verify_hashes, file_path, expected_hashes, algorithms)
