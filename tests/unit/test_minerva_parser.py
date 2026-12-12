"""Minerva API parser + torrent file selection (fixtures mirror live API shape)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from rommie.sources.torrent.minerva import MinervaSource
from rommie.sources.torrent.qbittorrent import TorrentFile, TorrentInfo, TorrentState

ITEMS = [
    {
        "id": 1,
        "full_path": "./TOSEC/Sharp/X68000/Games/[DIM]/Super Mario Bros. (19xx)(-)[p].zip",
        "magnet": "magnet:?xt=urn:btih:abd7d98e099453439be78ed2ef183ba267b52012&dn=Minerva_Myrient",
        "so_id": 3489,
    },
    {
        "id": 2,
        "full_path": (
            "./No-Intro/Nintendo - Nintendo Entertainment System/Super Mario Bros. (USA).zip"
        ),
        "magnet": "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567&dn=Minerva_Myrient",
        "so_id": 42,
    },
    {
        "id": 3,
        "full_path": "./No-Intro/Nintendo - Game Boy Advance/Super Mario Bros. (USA).zip",
        "magnet": "magnet:?xt=urn:btih:89abcdef0123456789abcdef0123456789abcdef&dn=Minerva_Myrient",
        "so_id": 7,
    },
]


def _source() -> MinervaSource:
    return object.__new__(MinervaSource)


def test_parse_filters_console_and_maps_fields():
    results = _source()._parse_search_results(ITEMS, "Super Mario Bros.", "nes")

    assert [r.game_name for r in results] == ["Super Mario Bros. (USA)"]
    only = results[0]
    assert only.source_id == "minerva"
    assert only.download_url.startswith("magnet:?xt=urn:btih:")
    assert only.metadata["infohash"] == "0123456789abcdef0123456789abcdef01234567"
    assert only.metadata["so_id"] == 42
    assert only.hashes == {}


def test_parse_without_console_keeps_all_ranked():
    results = _source()._parse_search_results(ITEMS, "Super Mario Bros.", "")
    assert len(results) == 3
    # Exact-start USA retail ranks ahead of the X68000 homebrew-adjacent item.
    assert results[0].game_name == "Super Mario Bros. (USA)"


async def test_resolve_console_name_via_filters():
    source = _source()
    source.base_url = "https://minerva-archive.org"
    source._consoles_cache = None
    get_mock = AsyncMock(
        return_value=SimpleNamespace(
            json=lambda: {
                "groups": ["No-Intro"],
                "consoles": ["Nintendo Entertainment System", "Game Boy Advance"],
            },
            raise_for_status=lambda: None,
        )
    )
    source._client = SimpleNamespace(get=get_mock)

    assert await source._resolve_console_name("nes") == "Nintendo Entertainment System"
    assert await source._resolve_console_name("gba") == "Game Boy Advance"
    assert await source._resolve_console_name("unknownconsole") is None
    # Filters fetched once, then cached on the instance.
    assert get_mock.await_count == 1


def _file(name: str, size: int, index: int) -> TorrentFile:
    return TorrentFile(name=name, size=size, progress=0.0, priority=0, index=index)


def test_select_torrent_file_prefers_exact_stem_then_largest():
    files = [
        _file("readme.txt", 5000, 0),
        _file("Super Mario Bros. (USA) (Demo).zip", 99999, 1),
        _file("Super Mario Bros. (USA).zip", 100, 2),
    ]
    chosen = MinervaSource._select_torrent_file(files, "Super Mario Bros. (USA)")
    assert chosen is not None and chosen.index == 2


def test_select_torrent_file_none_when_no_rom():
    files = [_file("readme.txt", 10, 0), _file("cover.png", 10, 1)]
    assert MinervaSource._select_torrent_file(files, "Game") is None


async def test_add_to_qbittorrent_selects_single_file():
    source = _source()
    source.category = "rommie"
    source.save_path = "/downloads/torrents"
    source.qbittorrent = SimpleNamespace(
        add_torrent=AsyncMock(return_value="Ok."),
        get_torrents=AsyncMock(
            return_value=[
                TorrentInfo(
                    hash="deadbeef",
                    name="Super Mario Bros. (USA)",
                    state=TorrentState.META_DL,
                    progress=0.0,
                    downloaded=0,
                    uploaded=0,
                    size=0,
                    ratio=0.0,
                    seeds=0,
                    peers=0,
                    download_speed=0,
                    upload_speed=0,
                    eta=0,
                    category="rommie",
                    save_path="/downloads/torrents",
                )
            ]
        ),
        get_torrent_files=AsyncMock(
            return_value=[
                _file("readme.txt", 5000, 0),
                _file("Super Mario Bros. (USA).zip", 100, 1),
                _file("Super Mario Bros. (Europe).zip", 100, 2),
            ]
        ),
        set_file_priority=AsyncMock(return_value=True),
    )

    torrent_hash = await source.add_to_qbittorrent(
        "magnet:?xt=urn:btih:deadbeef", "Super Mario Bros. (USA)"
    )

    assert torrent_hash == "deadbeef"
    calls = source.qbittorrent.set_file_priority.await_args_list
    assert len(calls) == 2
    assert calls[0].args[1:] == ([0, 2], 0)  # everything else off first
    assert calls[1].args[1:] == ([1], 1)  # then the ROM on
