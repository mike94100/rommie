# AGENTS.md — backend (`src/rommie/`)

Read the repo-root `AGENTS.md` first; this file only adds backend-specific workflow. Mypy is strict here (`disallow_untyped_defs`, `warn_return_any`): every function in `src/rommie/` gets full annotations. Tests/alembic/scripts are excluded from mypy/bandit — don't rely on that to ship untyped code in `src/`.

## Layering (enforced by review, not by imports)

| Package | Owns | Never do |
|---|---|---|
| `models/` | SQLAlchemy tables (PG `UUID`, named enums, `selectin` relationships) | API/dev DTOs |
| `schemas/` | Pydantic request/response contracts | DB access; ORM types leaking into responses |
| `api/v1/` | Thin routes: `require_auth`/`require_admin` + `get_db_session` deps, then delegate | httpx calls, Celery plumbing, file IO |
| `romm/ search/ sources/ downloads/ dat_naming/ notifications/` | External clients + domain logic | FastAPI types |
| `tasks/` | Celery entry points (see below) | HTTP handling |
| `config.py database.py celery_app.py` | The three singletons: cached `Settings`, `db`, `celery_app` | Constructing fresh settings/engines per call |

- Auth deps return a **tuple** `(user, session_id_or_"admin-api-key", session_obj)` — unpack all three or discard explicitly; don't invent a user-only dep without updating callers.
- Sessions auto-commit (`database.py: Database.session`). Relationships are `lazy="selectin"` with `expire_on_commit=False`; lazy-loading inside async code raises `MissingGreenlet` — eager-load or query explicitly.
- External clients (`romm/client.py`, `search/playmatch.py`/`hasheous.py`, `sources/http/lolroms.py`, `sources/torrent/qbittorrent.py`) follow the lazy `httpx.AsyncClient` property pattern with timeouts and typed errors. New integrations copy that shape; route handlers never instantiate httpx clients.

## Adding a feature — recipe (in order)

1. **Model + migration:** add to `models/`, then `poetry run alembic revision --autogenerate -m "..."` against a real DB. Read the generated migration — autogenerate misses enum/rename changes and picks up unrelated drift; hand-edit or split as needed. Never edit an already-applied migration.
2. **Schema:** request/response in `schemas/<domain>.py`, re-export from `schemas/__init__.py` — keep this file truthful, a stale re-export breaks `import rommie.main` for the whole app.
3. **Domain logic** in the owning package; external calls behind the client classes above.
4. **Route** in `api/v1/<domain>.py` with the correct auth dep, then register it in `main.py`'s `routers_to_include` list.
5. **Async work?** Add a task (below). **New setting?** Follow the four-place checklist in root `AGENTS.md` (Configuration).
6. **Tests** in `tests/unit/` (see root Testing) and run `./scripts/lint.sh`.

### ⚠️ Router registration is manual

`main.py` does **not** use `app.include_router()` — it copies each `APIRoute` with a prefixed path (workaround for a FastAPI `include_router` bug). Consequences: a new router that isn't added to `routers_to_include` silently 404s; any new `APIRoute` parameter must be added to the copy constructor too. If you replace this workaround, do it as its own change with a route-inventory + OpenAPI regression test.

## Celery tasks

- Pattern, without exception: sync `@celery_app.task` wrapper → `asyncio.run(_<name>_async(...))`. Never `asyncio.run` from a running loop (API handlers), never await a task function directly from a route.
- Task **names are string contracts**: `rommie.tasks.downloads.download_http_task` etc. are referenced by `send_task()` in `downloads/queue.py` and by beat routes. Renaming a function silently breaks enqueueing.
- Adding a queue/task means updating `celery_app.py` (`task_routes`, `autodiscover_tasks`) and `docker/entrypoint.sh` (`--queues=...`); dev compose needs no worker edit (the entrypoint owns beat/worker in every environment, with `ROMMIE_DEV_RELOAD=1` only adding uvicorn reload). Beat entries are built by `_build_beat_schedule()` from `romm.sync_cron` + `celery.beat_schedule` config over the defaults.
- Defaults are conservative on purpose: `worker_prefetch_multiplier=1`, soft/hard time limits derived from `downloads.timeout_seconds` (default 3600 − 60). Raising concurrency (`DOWNLOAD_CONCURRENCY`, default 1) multiplies disk/bandwidth load on the RomM library bind mount — treat as an operational change, not a tuning tweak.
- Retry policy lives on the decorator (`max_retries`, `default_retry_delay`); download tasks also self-update progress via `downloads/ProgressTracker`. Keep DB writes in the async half, behind `db.session()`.

## Downloads & search invariants

- HTTP path: stream to staging (`downloads.staging_path`) → `verify_download()` (hashes) → DAT-name (`dat_naming/`) → `atomic_move()` into library. Torrent path: qBittorrent save path → verify → `safe_hardlink()`. **Verification precedes placement, always.**
- `atomic_move`/`safe_hardlink` are only atomic/free on the **same filesystem**. In prod compose, `downloads/` and the host RomM library (`/roms`) are different bind mounts, so expect the EXDEV fallback (full copy = 2× IO/disk) unless the operator co-locates them. Hardlinks additionally require qBittorrent's save path and the library on one filesystem. Don't "optimise" by copying unverified files.
- Every path through `utils/paths.validate_path()` (resolved, allowlisted) — DAT naming happens before validation of the final destination, sanitised filename only.
- Search: Playmatch is name-based, Hasheous is hash-based (`search/unified.py` merges); `search/cache.py` reads Valkey → falls back to PostgreSQL → restores Valkey. Cache TTL default 30 days (`search.cache_ttl_days`). Don't cache failures as empty results, and don't bypass the cache layer from routes.

## Known limits (implemented seams, honest edges)

- Incremental RomM sync upserts games changed since the last completed sync (by payload timestamp when present) but never infers deletions — full sync owns removals.
- Admin logs come from an in-memory ring buffer (`utils/logging.py`, installed in `main.py`): lost on restart and only sees this process's stdlib-propagated records.
- `sources/registry.py` imports concrete sources lazily inside `_create_source` — keep it that way; top-level imports there re-create the `sources/__init__ ↔ registry ↔ lolroms/minerva` cycle.
- `grep TODO src/rommie/` before extending adjacent code so new stubs stay visible.
