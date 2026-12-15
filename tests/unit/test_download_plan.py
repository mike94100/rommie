"""Download-plan construction for approved requests (C1 wiring)."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from rommie.config import Settings
from rommie.downloads.queue import build_download_plan
from rommie.sources.registry import SearchResult


def _settings(**dat_overrides):
    payload: dict = {
        "romm": {"library_path": "/roms"},
        "downloads": {"staging_path": "/downloads/staging"},
    }
    if dat_overrides:
        payload["dat_naming"] = dat_overrides
    return Settings.model_validate(payload)


def _request(**overrides):
    base = {
        "id": uuid4(),
        "game_name": "Super Mario Bros.",
        "game_console": "NES",
        "game_hashes": {"sha1": "requesthash"},
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _result(**overrides):
    base = {
        "source_id": "lolroms",
        "game_name": "Super Mario Bros.",
        "game_console": "NES",
        "download_url": "https://example.com/roms/smb.nes?token=1",
        "hashes": {"SHA1": "ABC123"},
        "metadata": {"region": "USA"},
    }
    base.update(overrides)
    return SearchResult(**base)


def test_plan_uses_result_hashes_and_dat_destination():
    plan = build_download_plan(_request(), _result(), "http", settings=_settings())

    assert plan.source_type == "http"
    assert plan.expected_hashes == {"sha1": "abc123"}  # normalized, result preferred
    assert plan.url == "https://example.com/roms/smb.nes?token=1"
    assert plan.destination_path.endswith("NES/Super Mario Bros. (USA).nes")
    assert plan.staging_path.startswith("/downloads/staging/")


def test_plan_falls_back_to_request_hashes():
    plan = build_download_plan(
        _request(game_hashes={"MD5": "REQHASH"}),
        _result(hashes={}),
        "torrent",
        settings=_settings(),
    )
    assert plan.source_type == "torrent"
    assert plan.expected_hashes == {"md5": "reqhash"}


def test_plan_refuses_without_any_hashes():
    with pytest.raises(ValueError, match="No expected hashes"):
        build_download_plan(
            _request(game_hashes={"sha1": ""}),
            _result(hashes={}),
            "http",
            settings=_settings(),
        )


def test_plan_without_dat_naming_still_lands_under_console():
    plan = build_download_plan(_request(), _result(), "http", settings=_settings(enabled=False))
    assert "/NES/" in plan.destination_path
    assert plan.destination_path.endswith(".nes")


def test_plan_expected_hashes_override_merges_request_and_candidate():
    plan = build_download_plan(
        _request(game_hashes={"md5": "REQMD5", "sha1": "same"}),
        _result(hashes={"sha1": "SAME", "crc32": "CANDCRC"}),
        "http",
        settings=_settings(),
        expected_hashes_override={"md5": "REQMD5", "sha1": "same", "crc32": "CANDCRC"},
    )
    assert plan.expected_hashes == {"md5": "reqmd5", "sha1": "same", "crc32": "candcrc"}


def test_plan_override_empty_still_fails_closed():
    with pytest.raises(ValueError, match="No expected hashes"):
        build_download_plan(
            _request(),
            _result(),
            "http",
            settings=_settings(),
            expected_hashes_override={},
        )
