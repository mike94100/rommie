# AGENTS.md — infrastructure (`docker/`, `scripts/`, `.github/workflows/`)

Read the repo-root `AGENTS.md` first. This file covers the deployment machinery.

## Source of truth (unified container)

- Production = **one** app image (`docker/Dockerfile`, multi-stage: Poetry `--only=main --no-root` builder + Node/pnpm web builder → slim runtime, non-root uid 1000) running API + Celery worker + Celery beat via `docker/entrypoint.sh`, plus `postgres` and `valkey` sidecars in `docker/docker-compose.yml`. RomM/qBittorrent are external. The built SPA (`web/dist` from the web-builder stage) is copied into the image and served by the API in non-test envs — :8000 is the whole app.
- The old per-process `Dockerfile.{api,worker,beat}` are deleted; CI (docker-build + release), `scripts/build.sh`, and dev compose all reference the unified `docker/Dockerfile` (single tag: `<registry>/<image>:<version|latest>`). Don't resurrect the split unless that is an explicit, reviewed decision.
- Dev override (`docker-compose.dev.yml`) adds no command override: the entrypoint runs migrations + beat + worker + API, with `ROMMIE_DEV_RELOAD=1` enabling uvicorn `--reload --reload-dir /app/src` over the bind-mounted `../src`. It also adds a separate Vite `frontend` service plus opt-in `tools` profile (pgAdmin :5050, Valkey Commander :8081, Mailhog :8025). Entrypoint changes therefore apply everywhere — don't re-inline a second copy of the boot sequence in compose.

## Entrypoint behaviour (`entrypoint.sh`) — know before you debug

0. If arguments were passed (`docker compose run rommie <cmd>`), `exec`s them directly and exits — that's how one-off commands like `python -m alembic upgrade head` run without booting the stack. (The runtime image has no Poetry/dev tools; test/lint run on the host.)
1. Waits for PostgreSQL/Valkey by parsing host:port out of `ROMMIE_DATABASE__URL` / `ROMMIE_VALKEY__URL` (30 × 2s, then exits).
2. Runs `alembic upgrade head` on **every** start. Deploys are therefore migrations-first: back up PG, keep migrations backward-compatible, never boot two replicas against one DB without a migration strategy (there is no leader election here).
3. Requires `ROMMIE_VALKEY__URL` (external sidecar Valkey; the former embedded-`valkey-server` fallback was removed — the binary isn't in the runtime image), then Celery beat (`PersistentScheduler`, `/data/celerybeat-schedule`), then the worker (`--pool=prefork`, queues `downloads,romm_sync,source_health,notifications,cleanup`, concurrency `ROMMIE_DOWNLOADS__MAX_CONCURRENT` with legacy `DOWNLOAD_CONCURRENCY` fallback, default **1**), then runs uvicorn (`--workers 1`; `--reload` only when `ROMMIE_DEV_RELOAD=1`) **in the background under the shell** — the shell stays PID 1 so its SIGTERM trap can forward shutdown to uvicorn + worker + beat (`exec` would orphan Celery). The shell supervises all three children with `wait -n`: if any exits, it shuts the rest down and exits non-zero so Docker restarts the container. Dockerfile/compose healthchecks hit `/api/health/ready` (DB + Valkey + broker), not just `/api/health`.
4. Consequences: API/worker/beat scale and restart together; adding a Celery queue requires editing this file and `celery_app.py` (see `src/rommie/AGENTS.md`).

## Volumes & environment — verify, don't assume

- Run `docker compose -f docker/docker-compose.yml config` before first `up` on any machine and eyeball the resolved `source:` paths: compose-relative `./data`, `./config`, `./downloads` resolve relative to the compose file's directory (`docker/`), while the dev override uses `../src` — confirm mounts point at the host directories you actually intend to persist/backup (gitignore assumes repo-root `data/`/`downloads/`).
- Key mounts: PG data, Valkey data (AOF + snapshots), `./config:/config:ro` (note: read-only — `Settings.save()` cannot persist in prod), host RomM library `${ROMM_LIBRARY_PATH:-/mnt/roms}:/roms:rw`, `./downloads:/downloads`. The library mount being RW and on a potentially different filesystem than `downloads/` is an operational property (hardlink/atomic-move behaviour, see backend file), not a detail.
- Compose consumes **short** host env names and maps them to `ROMMIE_*` inside the container (`POSTGRES_PASSWORD`, `SESSION_SECRET` → `ROMMIE_AUTH__SESSION__SECRET`, `ROMM_API_KEY`, `ADMIN_API_KEY`, `OIDC_*`, `LOLROMS_ENABLED`/`MINERVA_ENABLED` defaulting to `false`, `DOWNLOAD_CONCURRENCY`). Secrets mostly have **no defaults** — empty values pass `config` validation but fail at runtime; check they're set. Never bake secrets into the image or commit a filled `.env`.
- Adding/changing an env var or volume: update `docker-compose.yml` **and** the config four-place checklist in root `AGENTS.md`, plus `Dockerfile` ENV defaults only if a sane in-image default exists.

## Building & CI

- Local build: `docker build -f docker/Dockerfile .` from repo root (build context honours `.dockerignore` — keep secrets/`node_modules`/`data` out of it). `scripts/build.sh` (buildx multi-arch + optional push) builds the same unified image to `<registry>/<image>:<version|latest>`; version pins: Poetry 2.5.2 in the Dockerfile and CI must match the `poetry.lock` header.
- CI (`.github/workflows/ci.yml`) gates on: ruff + format-check + mypy + bandit + validate-pyproject → unit (sqlite; Valkey service present for import safety) → integration (PG18/Valkey9 service containers matching compose, migrations applied by the test fixture) → frontend (pnpm frozen lockfile; lint/typecheck/Vitest/build) → e2e (Playwright smoke against the API serving the built SPA on :8000; API-only, no Celery worker — smoke scope only) → docker build (single unified image) → release on push to `main` (tag from `pyproject.toml` version, push to GHCR).
- Hadolint + shellcheck run via pre-commit on `docker/` and `scripts/`; keep Dockerfiles/shell at that bar.
- Release discipline: version bumps are deliberate (`pyproject.toml` is the source CI reads), images are `:version` + `:latest`. Don't trigger release paths (pushes to `main`, workflow_dispatch) to "test" publishing.
