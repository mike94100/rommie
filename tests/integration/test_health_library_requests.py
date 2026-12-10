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
