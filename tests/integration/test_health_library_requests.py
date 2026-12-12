"""Integration tests against a real PostgreSQL (migrations applied in fixture)."""

import pytest

pytestmark = pytest.mark.integration


async def test_health_endpoints(app_client):
    health = await app_client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    live = await app_client.get("/api/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "alive"


async def test_library_requires_auth_and_returns_seeded_game(app_client):
    from rommie.database import db
    from rommie.models.romm_game import RomMGame

    async with db.session() as session:
        session.add(
            RomMGame(
                id="game-1",
                name="Super Mario Bros.",
                console="NES",
                region="USA",
                genre=["Platformer"],
                file_size=12345,
                file_path="Super Mario Bros. (USA).nes",
            )
        )
        await session.commit()

    unauthenticated = await app_client.get(
        "/api/library", headers={"Authorization": "Bearer wrong-key"}
    )
    assert unauthenticated.status_code == 401

    library = await app_client.get("/api/library")
    assert library.status_code == 200
    body = library.json()
    assert body["total"] == 1
    assert body["games"][0]["id"] == "game-1"
    assert body["games"][0]["name"] == "Super Mario Bros."

    consoles = await app_client.get("/api/library/consoles")
    assert consoles.status_code == 200
    assert consoles.json() == ["NES"]

    detail = await app_client.get("/api/games/game-1")
    assert detail.status_code == 200
    assert detail.json()["name"] == "Super Mario Bros."
    assert detail.json()["last_synced"]  # serialized datetime, not a crash


async def test_request_lifecycle(app_client):
    created = await app_client.post(
        "/api/requests",
        json={
            "game_name": "Super Mario Bros.",
            "game_console": "NES",
            "game_hashes": {"crc32": "12345678"},
            "priority": 5,
        },
    )
    assert created.status_code == 201
    request_body = created.json()
    assert request_body["status"] == "PENDING"
    assert request_body["game_name"] == "Super Mario Bros."

    approved = await app_client.patch(
        f"/api/requests/{request_body['id']}", json={"status": "APPROVED"}
    )
    assert approved.status_code == 200
    approved_body = approved.json()
    assert approved_body["status"] == "APPROVED"
    assert approved_body["approved_at"]
    assert approved_body["approved_by"]

    listing = await app_client.get("/api/requests")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    # Approval must wire up a download job. With no sources configured in
    # the test DB it fails fast (recorded FAILED job), never silently no-ops.
    jobs = await app_client.get("/api/downloads")
    assert jobs.status_code == 200
    job_list = jobs.json()
    assert len(job_list) == 1
    assert job_list[0]["request_id"] == request_body["id"]
    assert job_list[0]["status"] == "FAILED"
    assert job_list[0]["error_message"]


async def test_progress_sse_terminates_on_terminal_job(app_client):
    import asyncio
    from uuid import UUID

    created = await app_client.post(
        "/api/requests",
        json={"game_name": "Sonic", "game_console": "MD", "game_hashes": {"md5": "abc"}},
    )
    assert created.status_code == 201
    await app_client.patch(f"/api/requests/{created.json()['id']}", json={"status": "APPROVED"})
    jobs = await app_client.get("/api/downloads")
    job_id = jobs.json()[0]["id"]

    async def read_stream() -> str:
        chunks: list[str] = []
        async with app_client.stream("GET", f"/api/downloads/{job_id}/progress") as resp:
            assert resp.status_code == 200
            async for chunk in resp.aiter_text():
                chunks.append(chunk)
        return "".join(chunks)

    # FAILED job (no source configured): stream must emit then terminate.
    body = await asyncio.wait_for(read_stream(), timeout=15)
    assert '"FAILED"' in body

    # Late subscriber to an already-COMPLETED job: emit final state, then end
    # (regression: in-process tracker hung forever here).
    from rommie.database import db
    from rommie.models.download import DownloadJob

    async with db.session() as session:
        job = await session.get(DownloadJob, UUID(job_id))
        assert job is not None
        job.status = "COMPLETED"
        job.progress = 100
        await session.commit()

    body = await asyncio.wait_for(read_stream(), timeout=15)
    assert '"COMPLETED"' in body
    assert '"progress": 100' in body


async def test_auth_login_redirects_browsers_to_spa_login(app_client):
    # Direct browser navigation (Accept: text/html) -> SPA /login, not JSON.
    resp = await app_client.get(
        "/auth/login", headers={"Accept": "text/html"}, follow_redirects=False
    )
    assert resp.status_code in (302, 307)
    assert resp.headers["location"] == "/login"

    # API callers still get backend behavior (single-mode test env -> 400).
    api_resp = await app_client.get(
        "/auth/login", headers={"Accept": "application/json"}, follow_redirects=False
    )
    assert api_resp.status_code == 400


async def test_single_mode_admin_provisioning_is_race_safe(app_client):
    import asyncio

    # Fresh truncated DB: admin@rommie.local does not exist yet. Concurrent
    # first requests must all succeed (loser rolls back + re-selects).
    responses = await asyncio.gather(*[app_client.get("/api/library") for _ in range(5)])
    assert all(resp.status_code == 200 for resp in responses)


async def test_public_surface_requires_auth(app_client):
    from rommie.database import db
    from rommie.models.romm_game import RomMGame

    async with db.session() as session:
        session.add(
            RomMGame(
                id="game-art",
                name="Art Game",
                console="NES",
                file_size=1,
                file_path="art.nes",
                media=[{"type": "cover", "url": "http://127.0.0.1:9/cover.png"}],
            )
        )
        await session.commit()

    wrong = {"Authorization": "Bearer wrong-key"}
    for path in (
        "/api/games/game-art",
        "/api/games/game-art/art",
        "/api/search?q=test",
        "/api/search/providers",
        "/api/metrics",
    ):
        resp = await app_client.get(path, headers=wrong)
        assert resp.status_code == 401, path

    # Authenticated metrics scrape works (admin in single mode).
    metrics = await app_client.get("/api/metrics")
    assert metrics.status_code == 200
    assert "python_info" in metrics.text or "# HELP" in metrics.text

    # Authenticated search works (providers unconfigured in test env).
    search = await app_client.get("/api/search?q=test")
    assert search.status_code == 200

    # Art proxy refuses loopback targets even for authenticated users.
    art = await app_client.get("/api/games/game-art/art")
    assert art.status_code == 502


async def test_admin_settings_patch_persists_and_locks_env(app_client, monkeypatch, tmp_path):
    from rommie.config import get_settings

    cfg = tmp_path / "config.toml"
    cfg.write_text('[app]\nname = "Before"\n', encoding="utf-8")
    monkeypatch.setenv("ROMMIE_CONFIG_PATH", str(cfg))
    monkeypatch.setenv("ROMMIE_ROMM__URL", "http://locked.example:8080")
    get_settings.cache_clear()
    try:
        view = await app_client.get("/api/admin/settings")
        assert view.status_code == 200
        fields = view.json()["fields"]
        assert fields["app.name"]["value"] == "Before"
        assert fields["app.name"]["locked"] is False
        assert fields["romm.url"]["locked"] is True
        assert fields["auth.session.secret"]["value"] is None
        assert fields["auth.session.secret"]["secret"] is True

        patched = await app_client.patch(
            "/api/admin/settings", json={"updates": {"app.name": "After"}}
        )
        assert patched.status_code == 200
        assert patched.json()["fields"]["app.name"]["value"] == "After"
        assert "After" in cfg.read_text(encoding="utf-8")

        locked = await app_client.patch(
            "/api/admin/settings", json={"updates": {"romm.url": "http://evil.example"}}
        )
        assert locked.status_code == 422

        secret = await app_client.patch(
            "/api/admin/settings", json={"updates": {"auth.admin_api_key": "pwned"}}
        )
        assert secret.status_code == 422
    finally:
        get_settings.cache_clear()


async def test_seed_attempt_lifecycle_gates(app_client):
    missing = await app_client.post("/api/admin/seed-attempts", json={"game_id": "nope"})
    assert missing.status_code == 404

    from rommie.database import db
    from rommie.models.romm_game import RomMGame

    async with db.session() as session:
        session.add(
            RomMGame(
                id="seed-game-1",
                name="Seed Game",
                console="NES",
                file_size=100,
                file_path="seed-game.nes",
                sha1="abc123",
            )
        )
        await session.commit()

    started = await app_client.post("/api/admin/seed-attempts", json={"game_id": "seed-game-1"})
    assert started.status_code == 202
    attempt = started.json()
    assert attempt["game_id"] == "seed-game-1"
    assert attempt["state"] in ("checking", "failed")  # failed only if broker down
    assert attempt["expected_hashes"] == {"sha1": "abc123"}

    listed = await app_client.get("/api/admin/seed-attempts")
    assert listed.status_code == 200
    assert any(a["id"] == attempt["id"] for a in listed.json())

    # Confirm is only valid from the mismatched (manual-review) state.
    confirm = await app_client.post(
        f"/api/admin/seed-attempts/{attempt['id']}/confirm", json={"action": "replace"}
    )
    assert confirm.status_code == 409


async def test_source_registry_refreshes_and_health_updates(app_client):
    from rommie.database import db
    from rommie.models.download import DownloadSource
    from rommie.sources.registry import SourceRegistry
    from rommie.tasks.source_health import _check_all_sources_async

    registry = SourceRegistry()
    async with db.session() as session:
        await registry.initialize(session)
        assert registry.get_source("lolroms") is None

        session.add(
            DownloadSource(
                id="lolroms",
                name="LOLROMs",
                type="http",
                enabled=True,
                priority=1,
                config={"base_url": "http://127.0.0.1:9"},
            )
        )
        await session.commit()

        # Reload must see the new row (previously latched after first init).
        await registry.initialize(session)
        assert registry.get_source("lolroms") is not None

    # Bulk health check must run the async impl (not the sync Celery wrapper)
    # and persist status/last_checked even when the source is unreachable.
    results = await _check_all_sources_async()
    assert results["lolroms"]["success"] is False

    async with db.session() as session:
        row = await session.get(DownloadSource, "lolroms")
        assert row is not None
        assert row.last_checked is not None
        assert row.health_status in ("degraded", "down")
