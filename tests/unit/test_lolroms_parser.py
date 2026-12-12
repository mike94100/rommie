"""LOLROMs HTML search parser (fixture rows mirror the live site structure)."""

from rommie.sources.http.lolroms import LOLROMsSource


def _row(href: str, name: str, meta: str) -> str:
    return (
        f'<div class="row"><a href="{href}">{name}</a><span class="file-meta">{meta}</span></div>'
    )


HTML = (
    "<html><body>"
    + "".join(
        [
            _row(
                "/Nintendo/DS/Decrypted/New%20Super%20Mario%20Bros.%20(USA)%20(Demo)%20(Kiosk).7z",
                "New Super Mario Bros. (USA) (Demo) (Kiosk).7z",
                "2026-12-08 • 8.5 MB",
            ),
            _row(
                "/Nintendo/Nintendo%20Entertainment%20System/NES2.0/"
                "Super%20Mario%20Bros.%20(USA).7z",
                "Super Mario Bros. (USA).7z",
                "2026-07-29 • 29 KB",
            ),
            _row(
                "/Nintendo/Nintendo%20Entertainment%20System/NES2.0/"
                "Super%20Mario%20Bros.%20(Europe).7z",
                "Super Mario Bros. (Europe).7z",
                "2026-07-29 • 29 KB",
            ),
            _row(
                "/Nintendo/Game%20Boy%20Advance/Super%20Mario%20Bros.%20(USA).7z",
                "Super Mario Bros. (USA).7z",
                "2026-05-24 • 63 KB",
            ),
            _row(
                "/Nintendo/Wii/CDN/Super%20Mario%20Bros.%20(USA)%20(NES)%20(Virtual%20Console).7z",
                "Super Mario Bros. (USA) (NES) (Virtual Console).7z",
                "2026-09-10 • 11.5 MB",
            ),
        ]
    )
    + "</body></html>"
)


def test_parser_filters_console_and_ranks_retail_first():
    results = LOLROMsSource._parse_search_results(HTML, "Super Mario Bros.", "nes")

    # Only NES-path results survive the console filter.
    assert [r.game_name for r in results] == [
        "Super Mario Bros. (USA)",
        "Super Mario Bros. (Europe)",
    ]
    first = results[0]
    assert first.source_id == "lolroms"
    assert first.download_url == (
        "https://lolroms.com/Nintendo/Nintendo%20Entertainment%20System/"
        "NES2.0/Super%20Mario%20Bros.%20(USA).7z"
    )
    assert first.file_size == 29 * 1024
    assert first.hashes == {}


def test_parser_without_console_keeps_all_ranked():
    results = LOLROMsSource._parse_search_results(HTML, "Super Mario Bros.", "")
    assert len(results) == 5
    # Exact-name USA retail beats demo/VC/other-region rows.
    assert results[0].game_name == "Super Mario Bros. (USA)"


def test_parser_no_matches():
    assert LOLROMsSource._parse_search_results("<html></html>", "x", "nes") == []
