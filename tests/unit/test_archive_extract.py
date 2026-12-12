"""Archive extraction: zip always; 7z when the binary is available."""

import hashlib
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from rommie.downloads.archive import destination_for_extracted, maybe_extract_rom

ROM_BYTES = b"fake nes rom contents" * 100
ROM_MD5 = hashlib.md5(ROM_BYTES, usedforsecurity=False).hexdigest()


def _make_zip(path: Path, members: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return path


async def test_non_archive_passthrough(tmp_path):
    plain = tmp_path / "game.nes"
    plain.write_bytes(ROM_BYTES)
    result = await maybe_extract_rom(plain, tmp_path / "out", {"md5": ROM_MD5})
    assert result == plain


async def test_zip_single_file_extracts(tmp_path):
    archive = _make_zip(tmp_path / "game.zip", {"Super Mario Bros. (USA).nes": ROM_BYTES})
    result = await maybe_extract_rom(archive, tmp_path / "out", {"md5": ROM_MD5})
    assert result.name == "Super Mario Bros. (USA).nes"
    assert result.read_bytes() == ROM_BYTES


async def test_zip_multi_file_selects_by_hash(tmp_path):
    archive = _make_zip(
        tmp_path / "pack.zip",
        {"wrong.bin": b"nope", "right.nes": ROM_BYTES},
    )
    result = await maybe_extract_rom(archive, tmp_path / "out", {"md5": ROM_MD5})
    assert result.name == "right.nes"
    # Non-matching extracted candidates are cleaned up.
    assert not (tmp_path / "out" / "wrong.bin").exists()


async def test_zip_multi_file_no_hash_match_raises(tmp_path):
    archive = _make_zip(tmp_path / "pack.zip", {"a.bin": b"a", "b.bin": b"b"})
    with pytest.raises(ValueError, match="matches the expected hashes"):
        await maybe_extract_rom(archive, tmp_path / "out", {"md5": ROM_MD5})


@pytest.mark.skipif(shutil.which("7z") is None, reason="7z binary not available")
async def test_7z_extracts(tmp_path):
    inner = tmp_path / "game.nes"
    inner.write_bytes(ROM_BYTES)
    archive = tmp_path / "game.7z"
    subprocess.run(
        ["7z", "a", "-t7z", str(archive), "game.nes"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        timeout=60,
    )
    result = await maybe_extract_rom(archive, tmp_path / "out", {"md5": ROM_MD5})
    assert result.name == "game.nes"
    assert result.read_bytes() == ROM_BYTES


def test_destination_for_extracted_swaps_extension(tmp_path):
    extracted = tmp_path / "game.nes"
    assert (
        destination_for_extracted("/roms/nes/Game (USA).7z", extracted)
        == "/roms/nes/Game (USA).nes"
    )
    no_ext = tmp_path / "game"
    assert destination_for_extracted("/roms/nes/Game (USA).7z", no_ext) == (
        "/roms/nes/Game (USA).7z"
    )
