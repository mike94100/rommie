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
