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
    assert only.metadata["rom_id"] == 2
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


ROM_DATA_HTML = """
<html><head><title>Super Mario Bros. (USA)</title></head><body>
<script id="rom-data" type="application/json">{"md5": "ABCDEF0123456789ABCDEF0123456789",
"sha1": "0123456789ABCDEF0123456789ABCDEF01234567",
"sha256": "AAAABBBBCCCCDDDDEEEEFFFF0000111122223333444455556666777788889999",
"crc32": "DEADBEEF", "size": 40976, "file_name": "Super Mario Bros. (USA).nes",
"region": "USA", "console": "NES", "hasheous_id": 9}</script>
</body></html>
"""


async def test_get_rom_details_parses_rom_data_script_and_caches():
    source = _source()
    source.base_url = "https://minerva-archive.org"
    source._rom_details_cache = {}
    get_mock = AsyncMock(
        return_value=SimpleNamespace(
            status_code=200, text=ROM_DATA_HTML, raise_for_status=lambda: None
        )
    )
    source._client = SimpleNamespace(get=get_mock)

    details = await source.get_rom_details(42)

    assert details is not None
    assert details["md5"] == "ABCDEF0123456789ABCDEF0123456789"
    assert details["sha1"] == "0123456789ABCDEF0123456789ABCDEF01234567"
    assert details["crc32"] == "DEADBEEF"
    assert details["size"] == 40976
    assert details["region"] == "USA"
    assert get_mock.await_count == 1
    called_url = get_mock.await_args.args[0]
    assert called_url == "https://minerva-archive.org/rom"
    assert get_mock.await_args.kwargs["params"] == {"id": 42}
    assert get_mock.await_args.kwargs["timeout"] == 10.0

    # Cached per instance: no refetch.
    again = await source.get_rom_details(42)
    assert again == details
    assert get_mock.await_count == 1


async def test_get_rom_details_missing_script_returns_none():
    source = _source()
    source.base_url = "https://minerva-archive.org"
    source._rom_details_cache = {}
    source._client = SimpleNamespace(
        get=AsyncMock(
            return_value=SimpleNamespace(
                status_code=200,
                text="<html><body>no data here</body></html>",
                raise_for_status=lambda: None,
            )
        )
    )

    assert await source.get_rom_details(7) is None


async def test_get_rom_details_failure_returns_none():
    source = _source()
    source.base_url = "https://minerva-archive.org"
    source._rom_details_cache = {}

    async def boom(url):
        raise RuntimeError("connection reset")

    source._client = SimpleNamespace(get=AsyncMock(side_effect=boom))

    assert await source.get_rom_details(7) is None


async def test_enrich_candidate_hashes_sets_hashes_size_and_metadata():
    source = _source()
    source.base_url = "https://minerva-archive.org"
    source._rom_details_cache = {}
    results = source._parse_search_results(ITEMS, "Super Mario Bros.", "")
    assert all(r.hashes == {} for r in results)

    async def fake_details(rom_id):
        if rom_id == 2:
            return {
                "md5": "ABCDEF0123456789ABCDEF0123456789",
                "sha1": "0123456789ABCDEF0123456789ABCDEF01234567",
                "crc32": "DEADBEEF",
                "size": 40976,
                "file_name": "Super Mario Bros. (USA).nes",
                "region": "USA",
                "console": "NES",
            }
        return None  # failures leave hashes={}

    source.get_rom_details = fake_details  # type: ignore[method-assign]
    enriched = await source.enrich_candidate_hashes(results, limit=10)

    by_rom_id = {r.metadata["rom_id"]: r for r in enriched}
    hit = by_rom_id[2]
    assert hit.hashes == {
        "md5": "abcdef0123456789abcdef0123456789",
        "sha1": "0123456789abcdef0123456789abcdef01234567",
        "crc32": "deadbeef",
    }
    assert hit.file_size == 40976
    assert hit.metadata["region"] == "USA"
    assert hit.metadata["file_name"] == "Super Mario Bros. (USA).nes"
    # Pre-existing search metadata is not overwritten.
    assert hit.metadata["so_id"] == 42
    assert hit.metadata["infohash"] == "0123456789abcdef0123456789abcdef01234567"
    assert hit.metadata["path"].endswith("Super Mario Bros. (USA).zip")
    # Detail fetch failed for the others: hashes stay empty.
    assert by_rom_id[1].hashes == {}
    assert by_rom_id[3].hashes == {}


async def test_enrich_candidate_hashes_respects_limit():
    source = _source()
    source.base_url = "https://minerva-archive.org"
    source._rom_details_cache = {}
    results = source._parse_search_results(ITEMS, "Super Mario Bros.", "")
    fetched: list = []

    async def fake_details(rom_id):
        fetched.append(rom_id)
        return {"md5": "abc", "size": 10}

    source.get_rom_details = fake_details  # type: ignore[method-assign]
    await source.enrich_candidate_hashes(results, limit=1)

    assert len(fetched) == 1
    assert sum(1 for r in results if r.hashes) == 1


def _details_source(html: str) -> MinervaSource:
    source = _source()
    source.base_url = "https://minerva-archive.org"
    source._rom_details_cache = {}
    source._client = SimpleNamespace(
        get=AsyncMock(
            return_value=SimpleNamespace(status_code=200, text=html, raise_for_status=lambda: None)
        )
    )
    return source


async def test_get_rom_details_preceding_empty_script_and_attr_variants():
    # A preceding empty script must not be mistaken for rom-data; also cover
    # type-attr-first, single-quoted id, and spaces around '='.
    html = (
        '<script src="app.js"></script>'
        "<script type=\"application/json\" id = 'rom-data' >"
        '{"md5": "abc", "size": 5}</script>'
    )
    details = await _details_source(html).get_rom_details(3)
    assert details == {"md5": "abc", "size": 5}


async def test_get_rom_details_case_insensitive_tag_and_id():
    html = '<SCRIPT ID="ROM-DATA" TYPE="application/json">{"md5": "xyz"}</SCRIPT>'
    details = await _details_source(html).get_rom_details(3)
    assert details == {"md5": "xyz"}


async def test_get_rom_details_malformed_json_returns_none():
    html = '<script id="rom-data" type="application/json">{not json</script>'
    assert await _details_source(html).get_rom_details(3) is None


async def test_get_rom_details_non_dict_json_returns_none():
    html = '<script id="rom-data" type="application/json">[1, 2, 3]</script>'
    assert await _details_source(html).get_rom_details(3) is None


async def test_get_rom_details_503_retries_once_then_succeeds():
    source = _source()
    source.base_url = "https://minerva-archive.org"
    source._rom_details_cache = {}
    busy = SimpleNamespace(status_code=503, text="", raise_for_status=lambda: None)
    ok = SimpleNamespace(
        status_code=200,
        text='<script id="rom-data">{"md5": "abc"}</script>',
        raise_for_status=lambda: None,
    )
    get_mock = AsyncMock(side_effect=[busy, ok])
    source._client = SimpleNamespace(get=get_mock)

    details = await source.get_rom_details(9)

    assert details == {"md5": "abc"}
    assert get_mock.await_count == 2


async def test_get_rom_details_failure_not_cached():
    source = _source()
    source.base_url = "https://minerva-archive.org"
    source._rom_details_cache = {}
    get_mock = AsyncMock(
        return_value=SimpleNamespace(
            status_code=200, text="<html></html>", raise_for_status=lambda: None
        )
    )
    source._client = SimpleNamespace(get=get_mock)

    assert await source.get_rom_details(9) is None
    assert await source.get_rom_details(9) is None
    assert get_mock.await_count == 2  # failures are not cached
