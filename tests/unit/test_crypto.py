"""Tests for crypto utilities."""

import os
import tempfile

import pytest

from rommie.downloads.verification import HashMismatchError
from rommie.utils.crypto import (
    calculate_crc32,
    calculate_hashes,
    calculate_md5,
    calculate_sha1,
    calculate_sha256,
    hashes_exactly_match,
    normalized_hashes,
    verify_hashes,
)


def test_calculate_crc32():
    """Test CRC32 calculation."""
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"hello world")
        f.flush()
        result = calculate_crc32(f.name)
        assert result == "0d4a1185"  # Known CRC32 of "hello world"
    os.unlink(f.name)


def test_calculate_md5():
    """Test MD5 calculation."""
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"hello world")
        f.flush()
        result = calculate_md5(f.name)
        assert result == "5eb63bbbe01eeed093cb22bb8f5acdc3"
    os.unlink(f.name)


def test_calculate_sha1():
    """Test SHA1 calculation."""
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"hello world")
        f.flush()
        result = calculate_sha1(f.name)
        assert result == "2aae6c35c94fcfb415dbe95f408b9ce91ee846ed"
    os.unlink(f.name)


def test_calculate_sha256():
    """Test SHA256 calculation."""
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"hello world")
        f.flush()
        result = calculate_sha256(f.name)
        assert result == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"
    os.unlink(f.name)


def test_calculate_hashes():
    """Test calculating multiple hashes in one pass."""
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"hello world")
        f.flush()
        result = calculate_hashes(f.name, ["crc32", "md5", "sha1", "sha256"])
        assert result["crc32"] == "0d4a1185"
        assert result["md5"] == "5eb63bbbe01eeed093cb22bb8f5acdc3"
        assert result["sha1"] == "2aae6c35c94fcfb415dbe95f408b9ce91ee846ed"
        assert (
            result["sha256"] == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"
        )
    os.unlink(f.name)


def test_verify_hashes():
    """Test hash verification."""
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"hello world")
        f.flush()

        # Correct hashes
        expected = {
            "md5": "5eb63bbbe01eeed093cb22bb8f5acdc3",
            "sha1": "2aae6c35c94fcfb415dbe95f408b9ce91ee846ed",
        }
        result = verify_hashes(f.name, expected)
        assert result["md5"] is True
        assert result["sha1"] is True

        # Wrong hash
        expected_wrong = {"md5": "wronghash"}
        result_wrong = verify_hashes(f.name, expected_wrong)
        assert result_wrong["md5"] is False
    os.unlink(f.name)


def test_hash_mismatch_error():
    """Test HashMismatchError is raised correctly."""
    import asyncio

    from rommie.downloads.verification import verify_download

    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"hello world")
        f.flush()

        expected = {"md5": "wronghash"}
        with pytest.raises(HashMismatchError) as exc_info:
            asyncio.run(verify_download(f.name, expected))

        assert "Hash verification failed" in str(exc_info.value)
        assert "md5" in exc_info.value.mismatches
    os.unlink(f.name)


def test_normalized_hashes_lowercases_strips_drops_empties():
    assert normalized_hashes({" MD5 ": " ABC ", "sha1": " ", "crc32": ""}) == {"md5": "abc"}
    assert normalized_hashes(None) == {}
    assert normalized_hashes({}) == {}


def test_hashes_exactly_match_exact():
    cand = {
        "md5": "5eb63bbbe01eeed093cb22bb8f5acdc3",
        "sha1": "2aae6c35c94fcfb415dbe95f408b9ce91ee846ed",
    }
    assert hashes_exactly_match(cand, dict(cand)) is True
    # Superset on either side: all shared algos agree -> True.
    assert hashes_exactly_match(cand, {"md5": cand["md5"]}) is True
    assert hashes_exactly_match({"md5": cand["md5"]}, cand) is True


def test_hashes_exactly_match_conflict_on_one_algo():
    assert (
        hashes_exactly_match({"md5": "aaa", "sha1": "bbb"}, {"md5": "aaa", "sha1": "CCC"}) is False
    )


def test_hashes_exactly_match_disjoint_or_empty():
    assert hashes_exactly_match({"md5": "aaa"}, {"sha1": "aaa"}) is False
    assert hashes_exactly_match({}, {"md5": "aaa"}) is False
    assert hashes_exactly_match({"md5": "aaa"}, {}) is False
    assert hashes_exactly_match({}, {}) is False


def test_hashes_exactly_match_case_insensitive():
    assert hashes_exactly_match({"MD5": "ABCDEF"}, {"md5": "abcdef"}) is True
    assert hashes_exactly_match({" Sha1 ": " XYZ "}, {"SHA1": "xyz"}) is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
