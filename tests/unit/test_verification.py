"""Fail-closed hash verification: no expected hashes must never pass."""

import hashlib

import pytest

from rommie.downloads.verification import HashMismatchError, verify_download


@pytest.fixture
def sample_file(tmp_path):
    path = tmp_path / "hello.txt"
    path.write_bytes(b"hello world")
    return str(path)


async def test_correct_hash_verifies(sample_file):
    expected = hashlib.md5(b"hello world", usedforsecurity=False).hexdigest()
    result = await verify_download(sample_file, {"md5": expected})
    assert result.verified is True
    assert result.expected_hashes == {"md5": expected}


async def test_empty_expected_hashes_fails_closed(sample_file):
    with pytest.raises(HashMismatchError) as exc_info:
        await verify_download(sample_file, {})
    assert exc_info.value.mismatches["expected_hashes"]["actual"] == "none provided"


async def test_blank_expected_hashes_fail_closed(sample_file):
    with pytest.raises(HashMismatchError):
        await verify_download(sample_file, {"md5": "", "sha1": "   ", "crc32": None})


async def test_mismatched_hash_still_raises(sample_file):
    with pytest.raises(HashMismatchError) as exc_info:
        await verify_download(sample_file, {"md5": "0" * 32})
    assert "md5" in exc_info.value.mismatches
