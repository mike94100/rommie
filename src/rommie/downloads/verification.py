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
        HashMismatchError: If any hash doesn't match, or if no non-empty
            expected hash was provided (fail closed: never let an unverified
            file pass verification merely because nothing was expected)
    """
    # Normalize: lowercase algorithm names, drop empty/blank expected values,
    # and honour an explicit algorithms filter.
    normalized = {
        str(algo).lower(): str(value).strip().lower()
        for algo, value in expected_hashes.items()
        if value and str(value).strip()
    }
    if algorithms:
        wanted = {algo.lower() for algo in algorithms}
        normalized = {algo: value for algo, value in normalized.items() if algo in wanted}

    if not normalized:
        raise HashMismatchError(
            {
                "expected_hashes": {
                    "expected": "at least one non-empty hash",
                    "actual": "none provided",
                }
            }
        )

    # Verify hashes
    results = verify_hashes(file_path, normalized, list(normalized.keys()))

    actual_hashes = calculate_hashes(file_path, list(normalized.keys()))

    mismatches = {}
    for algo, verified in results.items():
        if not verified:
            expected = normalized.get(algo, "")
            actual = actual_hashes.get(algo, "").lower()
            if expected:
                mismatches[algo] = {"expected": expected, "actual": actual}

    if mismatches:
        raise HashMismatchError(mismatches)

    return VerificationResult(
        verified=True,
        expected_hashes=normalized,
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
