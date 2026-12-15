"""C1 candidate election/parking + select-candidate endpoint (real PostgreSQL).

Rommie imports are deferred into helpers/tests (like the sibling integration
module): importing rommie at collection time would build the Celery app
before the app_client fixture sets broker env vars.
"""

from functools import lru_cache
from types import SimpleNamespace
from uuid import uuid4

import pytest

pytestmark = pytest.mark.integration

EXPECTED_SHA1 = "2aae6c35c94fcfb415dbe95f408b9ce91ee846ed"  # sha1("hello world")


@lru_cache(maxsize=1)
def _fake_source_cls():
    from rommie.sources.registry import HTTPSource

    class FakeSource(HTTPSource):
        """HTTP source returning canned results (hashes as given)."""

        def __init__(self, source_id: str, results: list, *, priority: int = 1):
            self.model = SimpleNamespace(
                id=source_id, name=source_id, enabled=True, priority=priority, config={}
            )
            self.config = {}
            self._results = results

        async def search(self, game_name, game_console, game_hashes):
            return list(self._results)

    return FakeSource


class FakeRegistry:
    def __init__(self, sources):
        self._sources = {s.source_id: s for s in sources}

    async def initialize(self, session):
        return None

    def get_source(self, source_id):
        return self._sources.get(source_id)

    def get_enabled_sources(self, source_type=None):
        sources = [s for s in self._sources.values() if s.enabled]
        if source_type:
            sources = [s for s in sources if s.source_type == source_type]
        return sorted(sources, key=lambda s: s.priority)


def _result(source_id, name, url, hashes=None, **kw):
    from rommie.sources.registry import SearchResult

    return SearchResult(
        source_id=source_id,
        game_name=name,
        game_console=kw.pop("game_console", "NES"),
        download_url=url,
        hashes=hashes or {},
        file_size=kw.pop("file_size", None),
        metadata=kw.pop("metadata", {}),
    )


async def _install(monkeypatch, sources):
    from rommie.database import db
    from rommie.downloads.queue import DownloadQueue
    from rommie.models.download import DownloadSource

    # FK rows so request.source_id assignments validate against real constraints.
    async with db.session() as session:
        for source in sources:
            session.add(
                DownloadSource(
                    id=source.source_id,
                    name=source.source_id,
                    type="http",
                    enabled=True,
                    priority=source.priority,
                    config={},
                )
            )
        await session.commit()

    registry = FakeRegistry(sources)
    monkeypatch.setattr("rommie.downloads.queue.get_source_registry", lambda: registry)
    monkeypatch.setattr("rommie.api.v1.requests.get_source_registry", lambda: registry)
    monkeypatch.setattr(
        DownloadQueue, "enqueue_http_download", lambda self, job_data: "fake-http-task"
    )
    monkeypatch.setattr(
        DownloadQueue, "enqueue_torrent_download", lambda self, job_data: "fake-torrent-task"
    )
    return registry


def _fake_source(source_id, results, *, priority=1):
    return _fake_source_cls()(source_id, results, priority=priority)


async def _create_request(app_client, hashes=None):
    created = await app_client.post(
        "/api/requests",
        json={
            "game_name": "Super Mario Bros.",
            "game_console": "NES",
            "game_hashes": hashes if hashes is not None else {"sha1": EXPECTED_SHA1},
            "priority": 5,
        },
    )
    assert created.status_code == 201
    return created.json()


async def _approve(app_client, request_id):
    resp = await app_client.patch(f"/api/requests/{request_id}", json={"status": "APPROVED"})
    assert resp.status_code == 200
    return resp.json()


async def _jobs(app_client):
    resp = await app_client.get("/api/downloads")
    assert resp.status_code == 200
    return resp.json()


async def test_exact_match_second_result_auto_enqueues(app_client, monkeypatch):
    results = [
        _result("fake1", "Wrong Region", "https://example.com/wrong.nes", {"sha1": "nope"}),
        _result(
            "fake1",
            "Right One",
            "https://example.com/right.nes",
            {"SHA1": EXPECTED_SHA1.upper()},
        ),
    ]
    await _install(monkeypatch, [_fake_source("fake1", results)])
    body = await _create_request(app_client)

    approved = await _approve(app_client, body["id"])

    assert approved["status"] == "APPROVED"
    assert approved["candidates"] == []
    assert approved["celery_task_id"] == "fake-http-task"
    jobs = await _jobs(app_client)
    assert len(jobs) == 1
    assert jobs[0]["status"] == "QUEUED"
    assert jobs[0]["url"] == "https://example.com/right.nes"


async def test_no_exact_match_parks_with_capped_candidates(app_client, monkeypatch):
    sources = []
    for idx in range(3):
        results = [
            _result(
                f"fake{idx}",
                f"Game {idx}-{n}",
                f"https://example.com/{idx}-{n}.nes",
                {"sha1": f"wrong{idx}{n}"},
                file_size=100 + n,
                metadata={"region": "USA", "path": "some/path.zip", "junk": {"x": 1}},
            )
            for n in range(5)
        ]
        sources.append(_fake_source(f"fake{idx}", results, priority=idx + 1))
    await _install(monkeypatch, sources)
    body = await _create_request(app_client)

    approved = await _approve(app_client, body["id"])

    assert approved["status"] == "AWAITING_SELECTION"
    assert len(approved["candidates"]) == 10  # capped at 10 of 15 collected
    first = approved["candidates"][0]
    assert first["source_id"] == "fake0"
    assert first["source_type"] == "http"
    assert first["download_url"] == "https://example.com/0-0.nes"
    assert first["hashes"] == {"sha1": "wrong00"}
    assert first["file_size"] == 100
    assert first["metadata"]["region"] == "USA"
    assert first["metadata"]["path"] == "some/path.zip"
    assert "junk" not in first["metadata"]
    # No job created/enqueued while parked.
    assert await _jobs(app_client) == []


async def test_no_candidates_at_all_creates_failed_job(app_client, monkeypatch):
    await _install(monkeypatch, [_fake_source("fake1", [])])
    body = await _create_request(app_client)

    approved = await _approve(app_client, body["id"])

    assert approved["status"] == "APPROVED"
    jobs = await _jobs(app_client)
    assert len(jobs) == 1
    assert jobs[0]["status"] == "FAILED"
    assert "no downloadable result" in jobs[0]["error_message"]


async def test_preselected_bypasses_election_without_exact_match(app_client, monkeypatch):
    # Source returns nothing on search; preselected carries non-matching hashes.
    await _install(monkeypatch, [_fake_source("fake1", [])])
    body = await _create_request(app_client)

    from rommie.database import db
    from rommie.downloads.queue import enqueue_approved_request
    from rommie.models.download import DownloadRequest

    preselected = _result(
        "fake1", "Chosen One", "https://example.com/chosen.nes", {"md5": "chosenhash"}
    )
    async with db.session() as session:
        request = await session.get(DownloadRequest, body["id"])
        assert request is not None
        job = await enqueue_approved_request(session, request, preselected=preselected)

    assert job is not None
    assert job.status == "QUEUED"
    assert job.url == "https://example.com/chosen.nes"
    assert job.expected_hashes == {"md5": "chosenhash"}


async def _parked_request(app_client, monkeypatch, *, request_hashes=None, candidate_hashes=None):
    results = [
        _result(
            "fake1",
            "Candidate Game",
            "https://example.com/candidate.nes",
            candidate_hashes if candidate_hashes is not None else {"sha1": "different"},
        )
    ]
    await _install(monkeypatch, [_fake_source("fake1", results)])
    body = await _create_request(app_client, hashes=request_hashes)
    approved = await _approve(app_client, body["id"])
    assert approved["status"] == "AWAITING_SELECTION"
    return body


async def test_select_candidate_happy_path(app_client, monkeypatch):
    body = await _parked_request(app_client, monkeypatch, candidate_hashes={"md5": "candidatehash"})

    resp = await app_client.post(
        f"/api/requests/{body['id']}/select-candidate", json={"candidate_index": 0}
    )

    assert resp.status_code == 200
    selected = resp.json()
    assert selected["status"] == "APPROVED"
    assert selected["candidates"] == []
    assert selected["source_id"] == "fake1"
    assert selected["celery_task_id"] == "fake-http-task"
    jobs = await _jobs(app_client)
    assert len(jobs) == 1
    assert jobs[0]["status"] == "QUEUED"
    assert jobs[0]["url"] == "https://example.com/candidate.nes"
    assert jobs[0]["expected_hashes"] == {"md5": "candidatehash"}


async def test_select_candidate_wrong_state_and_bad_index_and_404(app_client, monkeypatch):
    body = await _parked_request(app_client, monkeypatch)

    bad_index = await app_client.post(
        f"/api/requests/{body['id']}/select-candidate", json={"candidate_index": 99}
    )
    assert bad_index.status_code == 409

    missing = await app_client.post(
        f"/api/requests/{uuid4()}/select-candidate", json={"candidate_index": 0}
    )
    assert missing.status_code == 404

    # Fresh PENDING request is not awaiting selection.
    pending = await _create_request(app_client)
    wrong_state = await app_client.post(
        f"/api/requests/{pending['id']}/select-candidate", json={"candidate_index": 0}
    )
    assert wrong_state.status_code == 409


async def test_select_candidate_hashless_everywhere_conflicts(app_client, monkeypatch):
    body = await _parked_request(app_client, monkeypatch, request_hashes={}, candidate_hashes={})

    resp = await app_client.post(
        f"/api/requests/{body['id']}/select-candidate", json={"candidate_index": 0}
    )

    assert resp.status_code == 409
    assert "no verification hashes" in resp.json()["detail"]


async def _get_request(app_client, request_id):
    resp = await app_client.get(f"/api/requests/{request_id}")
    assert resp.status_code == 200
    return resp.json()


async def _parked_with_source(
    app_client, monkeypatch, *, candidate_hashes=None, request_hashes=None
):
    results = [
        _result(
            "fake1",
            "Candidate Game",
            "https://example.com/candidate.nes",
            candidate_hashes if candidate_hashes is not None else {"sha1": "different"},
        )
    ]
    source = _fake_source("fake1", results)
    await _install(monkeypatch, [source])
    body = await _create_request(app_client, hashes=request_hashes)
    approved = await _approve(app_client, body["id"])
    assert approved["status"] == "AWAITING_SELECTION"
    return body, source, results


async def test_exact_first_resolution_fails_second_succeeds(app_client, monkeypatch):
    results = [
        _result("fake1", "First Exact", "https://example.com/first.nes", {"sha1": EXPECTED_SHA1}),
        _result("fake1", "Second Exact", "https://example.com/second.nes", {"sha1": EXPECTED_SHA1}),
    ]
    source = _fake_source("fake1", results)

    async def flaky(result):
        if "first" in result.download_url:
            raise RuntimeError("boom-resolution")
        return result.download_url

    source.get_download_url = flaky
    await _install(monkeypatch, [source])
    body = await _create_request(app_client)

    approved = await _approve(app_client, body["id"])

    assert approved["status"] == "APPROVED"
    jobs = await _jobs(app_client)
    assert len(jobs) == 1
    assert jobs[0]["status"] == "QUEUED"
    assert jobs[0]["url"] == "https://example.com/second.nes"


async def test_all_exact_fail_parks_with_failed_job(app_client, monkeypatch):
    results = [
        _result("fake1", "Exact One", "https://example.com/one.nes", {"sha1": EXPECTED_SHA1}),
        _result("fake1", "Exact Two", "https://example.com/two.nes", {"sha1": EXPECTED_SHA1}),
    ]
    source = _fake_source("fake1", results)

    async def always_fail(result):
        raise RuntimeError("boom-resolution")

    source.get_download_url = always_fail
    await _install(monkeypatch, [source])
    body = await _create_request(app_client)

    approved = await _approve(app_client, body["id"])

    assert approved["status"] == "AWAITING_SELECTION"
    assert len(approved["candidates"]) == 2
    jobs = await _jobs(app_client)
    assert len(jobs) == 1
    assert jobs[0]["status"] == "FAILED"
    assert "boom-resolution" in jobs[0]["error_message"]


async def test_hashless_candidate_manual_select_uses_request_hashes(app_client, monkeypatch):
    # LOLRoms flow: candidate exposes no hashes; request hashes verify it.
    body, _source, _results = await _parked_with_source(
        app_client, monkeypatch, candidate_hashes={}
    )

    resp = await app_client.post(
        f"/api/requests/{body['id']}/select-candidate", json={"candidate_index": 0}
    )

    assert resp.status_code == 200
    assert resp.json()["status"] == "APPROVED"
    jobs = await _jobs(app_client)
    assert len(jobs) == 1
    assert jobs[0]["status"] == "QUEUED"
    assert jobs[0]["expected_hashes"] == {"sha1": EXPECTED_SHA1}


async def test_select_disabled_source_409_state_unchanged(app_client, monkeypatch):
    body, source, _results = await _parked_with_source(app_client, monkeypatch)
    before = await _get_request(app_client, body["id"])
    assert before["status"] == "AWAITING_SELECTION"
    assert len(before["candidates"]) == 1

    source.model.enabled = False
    resp = await app_client.post(
        f"/api/requests/{body['id']}/select-candidate", json={"candidate_index": 0}
    )

    assert resp.status_code == 409
    after = await _get_request(app_client, body["id"])
    assert after["status"] == "AWAITING_SELECTION"
    assert after["candidates"] == before["candidates"]
    assert await _jobs(app_client) == []


async def test_select_hashless_everywhere_409_state_unchanged(app_client, monkeypatch):
    body = await _parked_request(app_client, monkeypatch, request_hashes={}, candidate_hashes={})
    before = await _get_request(app_client, body["id"])

    resp = await app_client.post(
        f"/api/requests/{body['id']}/select-candidate", json={"candidate_index": 0}
    )

    assert resp.status_code == 409
    after = await _get_request(app_client, body["id"])
    assert after["status"] == "AWAITING_SELECTION"
    assert after["candidates"] == before["candidates"]


async def test_broker_failure_on_select_502_restores_parked_state(app_client, monkeypatch):
    body, _source, _results = await _parked_with_source(app_client, monkeypatch)
    before = await _get_request(app_client, body["id"])

    from rommie.downloads.queue import DownloadQueue

    def broker_down(self, job_data):
        raise RuntimeError("broker down")

    monkeypatch.setattr(DownloadQueue, "enqueue_http_download", broker_down)

    resp = await app_client.post(
        f"/api/requests/{body['id']}/select-candidate", json={"candidate_index": 0}
    )

    assert resp.status_code == 502
    assert "broker down" in resp.json()["detail"]
    after = await _get_request(app_client, body["id"])
    assert after["status"] == "AWAITING_SELECTION"
    assert after["candidates"] == before["candidates"]


async def test_deny_from_awaiting_clears_candidates(app_client, monkeypatch):
    body = await _parked_request(app_client, monkeypatch)
    assert (await _get_request(app_client, body["id"]))["candidates"]

    denied = await app_client.patch(f"/api/requests/{body['id']}", json={"status": "DENIED"})

    assert denied.status_code == 200
    assert denied.json()["status"] == "DENIED"
    assert denied.json()["candidates"] == []


async def test_reapprove_from_awaiting_reparks_without_job(app_client, monkeypatch):
    body = await _parked_request(app_client, monkeypatch)

    again = await _approve(app_client, body["id"])

    assert again["status"] == "AWAITING_SELECTION"
    assert len(again["candidates"]) == 1
    assert await _jobs(app_client) == []


async def test_double_select_second_conflicts(app_client, monkeypatch):
    body = await _parked_request(app_client, monkeypatch, candidate_hashes={"md5": "candidatehash"})

    first = await app_client.post(
        f"/api/requests/{body['id']}/select-candidate", json={"candidate_index": 0}
    )
    assert first.status_code == 200

    second = await app_client.post(
        f"/api/requests/{body['id']}/select-candidate", json={"candidate_index": 0}
    )
    assert second.status_code == 409
    assert len(await _jobs(app_client)) == 1


async def test_concurrent_double_select_only_one_wins(app_client, monkeypatch):
    import asyncio

    body = await _parked_request(app_client, monkeypatch, candidate_hashes={"md5": "candidatehash"})

    async def select():
        return await app_client.post(
            f"/api/requests/{body['id']}/select-candidate", json={"candidate_index": 0}
        )

    responses = await asyncio.gather(select(), select())

    assert sorted(r.status_code for r in responses) == [200, 409]
    assert len(await _jobs(app_client)) == 1
