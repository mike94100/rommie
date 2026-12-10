"""Download verification utilities."""

from dataclasses import dataclass

from rommie.utils.crypto import calculate_hashes, verify_hashes


class HashMismatchError(Exception):
    """Raised when hash verification fails."""

    def __init__(self, mismatches: dict[str, dict[str, str]]) -> None:
        self.mismatches = mismatches
        msg = "Hash verification failed:\n"
        for algo, hashes in mismatches.items():
            msg += f"  {algo}: expected={hashes['expected']}, actual={hashes['actual']}\n"
        super().__init__(msg)


@dataclass
class VerificationResult:
    """Result of hash verification."""

    verified: bool
    expected_hashes: dict[str, str]
    actual_hashes: dict[str, str]
    mismatches: dict[str, dict[str, str]] | None = None


def _verify_download_sync(
    file_path: str,
    expected_hashes: dict[str, str],
    algorithms: list[str] | None = None,
) -> VerificationResult:
    """Verify downloaded file against expected hashes.

    Args:
        file_path: Path to downloaded file
        expected_hashes: Dictionary of algorithm -> expected hash
        algorithms: Algorithms to verify (default: all in expected_hashes)

    Returns:
        VerificationResult

    Raises:
        HashMismatchError: If any hash doesn't match
    """
    # Verify hashes
    results = verify_hashes(file_path, expected_hashes, algorithms)

    actual_hashes = calculate_hashes(file_path, algorithms or list(expected_hashes.keys()))

    mismatches = {}
    for algo, verified in results.items():
        if not verified:
            expected = expected_hashes.get(algo, "").lower()
            actual = actual_hashes.get(algo, "").lower()
            if expected:
                mismatches[algo] = {"expected": expected, "actual": actual}

    if mismatches:
        raise HashMismatchError(mismatches)

    return VerificationResult(
        verified=True,
        expected_hashes=expected_hashes,
        actual_hashes=actual_hashes,
    )


async def verify_download(
    file_path: str,
    expected_hashes: dict[str, str],
    algorithms: list[str] | None = None,
) -> VerificationResult:
    """Async wrapper: hashing is CPU/IO-bound, so it runs in a thread."""
    import asyncio

    return await asyncio.to_thread(_verify_download_sync, file_path, expected_hashes, algorithms)


# Backwards-compatible alias
verify_download_async = verify_download
