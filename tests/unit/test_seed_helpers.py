"""Seed-from-library safety helpers: match gates and atomic replace+link."""

from pathlib import Path

from rommie.sources.torrent.qbittorrent import TorrentFile
from rommie.tasks.seed import _hashes_match, _link_eligible, _replace_library_with_torrent_file


def test_hashes_match_any_algorithm():
    assert _hashes_match({"md5": "abc"}, {"md5": "abc"}) is True
    assert _hashes_match({"md5": "abc", "sha1": "x"}, {"sha1": "x"}) is True
    assert _hashes_match({"md5": "abc"}, {"md5": "def"}) is False
    assert _hashes_match({"md5": "abc"}, {}) is False  # fail closed


def test_link_eligible_requires_same_name_and_size(tmp_path):
    library = tmp_path / "Game (USA).zip"
    library.write_bytes(b"zip-bytes")
    exact = TorrentFile(name="Game (USA).zip", size=9, progress=0.0, priority=1, index=0)
    bigger = TorrentFile(name="Game (USA).zip", size=10, progress=0.0, priority=1, index=0)
    renamed = TorrentFile(name="Game (Europe).zip", size=9, progress=0.0, priority=1, index=0)

    assert _link_eligible(library, exact) is True
    assert _link_eligible(library, bigger) is False
    assert _link_eligible(library, renamed) is False


def test_replace_library_links_torrent_zip_and_removes_loose(tmp_path):
    library_dir = tmp_path / "nes"
    library_dir.mkdir()
    loose = library_dir / "Game (USA).gba"
    loose.write_bytes(b"loose rom")
    torrent_zip = tmp_path / "torrents" / "Game (USA).zip"
    torrent_zip.parent.mkdir()
    torrent_zip.write_bytes(b"PK fake zip")

    desired = _replace_library_with_torrent_file(loose, torrent_zip)

    assert desired == library_dir / "Game (USA).zip"
    assert desired.read_bytes() == b"PK fake zip"
    assert not loose.exists()
    # Same inode: library path and torrent path are hardlinks to one file.
    assert desired.stat().st_ino == torrent_zip.stat().st_ino
    assert isinstance(desired, Path)
