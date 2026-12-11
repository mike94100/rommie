"""Search cache round-trip: dataclasses must survive JSON serialization."""

import json

from rommie.search.unified import (
    GameMetadata,
    MatchConfidence,
    MatchMethod,
    SearchResult,
    search_result_from_dict,
    search_result_to_dict,
)


def _sample_result() -> SearchResult:
    game = GameMetadata(
        name="Super Mario Bros.",
        console="NES",
        region="USA",
        developer="Nintendo",
        publisher="Nintendo",
        release_date="1985-09-13",
        genre=["Platformer"],
        players=2,
        description="Classic platformer.",
        hashes={"sha1": "abc123"},
        file_size=40976,
        cover_url="https://example.com/cover.png",
        screenshots=["https://example.com/shot.png"],
        metadata_providers={"igdb": "123"},
        dat_name="Super Mario Bros. (USA).nes",
        dat_source="no-intro",
    )
    return SearchResult(
        source="hasheous",
        confidence=MatchConfidence.EXACT,
        game=game,
        matched_by=MatchMethod.HASH,
        metadata_providers={"igdb": "123"},
    )


def test_round_trip_through_json():
    original = _sample_result()
    payload = json.dumps([search_result_to_dict(original)])  # must not raise
    restored = search_result_from_dict(json.loads(payload)[0])

    assert restored.source == original.source
    assert restored.confidence is MatchConfidence.EXACT
    assert restored.matched_by is MatchMethod.HASH
    assert restored.game.name == original.game.name
    assert restored.game.hashes == original.game.hashes
    assert restored.game.genre == ["Platformer"]
    assert restored.metadata_providers == {"igdb": "123"}


def test_cache_key_scoped_by_limit(monkeypatch):
    monkeypatch.setenv("ROMMIE_CONFIG_PATH", "/dev/null")
    from rommie.config import get_settings

    get_settings.cache_clear()
    try:
        from rommie.search.cache import SearchCacheManager

        cache = SearchCacheManager()
        assert cache._make_key("unified", "zelda", "NES", limit=20) != cache._make_key(
            "unified", "zelda", "NES", limit=50
        )
        assert cache._make_key("unified", "zelda", "NES", limit=20) == cache._make_key(
            "unified", "zelda", "NES", limit=20
        )
    finally:
        get_settings.cache_clear()


async def test_provider_failure_recorded_not_swallowed(monkeypatch):
    from types import SimpleNamespace

    from rommie.search.unified import UnifiedSearch

    async def _boom(*args, **kwargs):
        raise RuntimeError("provider down")

    unified = UnifiedSearch()
    unified.playmatch = SimpleNamespace(search=_boom)  # type: ignore[assignment]
    results = await unified.search_by_name("zelda")
    assert results == []
    assert any("playmatch" in err for err in unified.last_errors)


def test_from_dict_tolerates_missing_optional_fields():
    restored = search_result_from_dict(
        {
            "source": "playmatch",
            "confidence": "high",
            "matched_by": "name+console",
            "game": {"name": "Sonic", "console": "MD"},
            "metadata_providers": {},
        }
    )
    assert restored.confidence is MatchConfidence.HIGH
    assert restored.game.name == "Sonic"
    assert restored.game.genre == []
    assert restored.game.hashes == {}
