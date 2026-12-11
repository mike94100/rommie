"""qBittorrent wire states (WebUI API v2): completion is progress-based."""

import pytest

from rommie.sources.torrent.qbittorrent import TorrentInfo, TorrentState


def _info(**overrides) -> TorrentInfo:
    base = {
        "hash": "abc123",
        "name": "Game (USA)",
        "state": TorrentState.DOWNLOADING,
        "progress": 0.5,
        "downloaded": 50,
        "uploaded": 0,
        "size": 100,
        "ratio": 0.0,
        "seeds": 1,
        "peers": 1,
        "download_speed": 10,
        "upload_speed": 0,
        "eta": 5,
        "category": "rommie",
        "save_path": "/downloads/torrents",
    }
    base.update(overrides)
    return TorrentInfo(**base)


@pytest.mark.parametrize(
    "wire,expected",
    [
        ("downloading", TorrentState.DOWNLOADING),
        ("stalledDL", TorrentState.STALLED_DL),
        ("metaDL", TorrentState.META_DL),
        ("checkingResumeData", TorrentState.CHECKING_RESUME_DATA),
        ("stalledUP", TorrentState.STALLED_UP),
        ("pausedUP", TorrentState.PAUSED_UP),
        ("missingFiles", TorrentState.MISSING_FILES),
        ("error", TorrentState.ERROR),
    ],
)
def test_from_str_known_states(wire, expected):
    assert TorrentState.from_str(wire) is expected


@pytest.mark.parametrize("wire", ["completed", "checking", "paused", "someNewState", ""])
def test_from_str_unknown_states_fall_back(wire):
    # "completed"/"checking"/"paused" are not wire values (wiki state list).
    assert TorrentState.from_str(wire) is TorrentState.UNKNOWN


def test_is_complete_uses_progress_not_state():
    assert _info(progress=1.0, state=TorrentState.STALLED_UP).is_complete is True
    assert _info(progress=1.0, state=TorrentState.UPLOADING).is_complete is True
    assert _info(progress=0.99, state=TorrentState.DOWNLOADING).is_complete is False


def test_completed_file_path_picks_largest_rom(tmp_path):
    from rommie.sources.torrent.minerva import MinervaSource

    torrent_dir = tmp_path / "Game (USA)"
    torrent_dir.mkdir()
    (torrent_dir / "readme.nfo").write_bytes(b"x" * 5000)
    (torrent_dir / "disc.bin").write_bytes(b"x" * 100)
    (torrent_dir / "game.nes").write_bytes(b"x" * 500)

    source = object.__new__(MinervaSource)
    result = source._get_completed_file_path(_info(name="Game (USA)", save_path=str(tmp_path)))
    assert result.endswith("game.nes")


def test_completed_file_path_rejects_escape(tmp_path):
    from rommie.sources.torrent.minerva import MinervaSource

    source = object.__new__(MinervaSource)
    with pytest.raises(ValueError):
        source._get_completed_file_path(_info(name="../escape", save_path=str(tmp_path)))
