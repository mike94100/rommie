# AGENTS.md — Rommie

Canonical instructions for any coding agent (OpenCode, Codex, Cursor, Copilot…). Keep it current: if you change a workflow below, update this file in the same PR. Nested files load for their subtree — read them before working there:

- `src/rommie/AGENTS.md` — backend layering, feature/Celery/download recipes
- `web/AGENTS.md` — frontend API client, auth state, test reality
- `docker/AGENTS.md` — unified container, entrypoint, volumes/env

`opencode.jsonc` defines OpenCode subagents (`backend`/`frontend`/`devops`/`qa`/`general`), their models and edit/shell permissions. This file defines *how* to work; that file defines *who may touch what*. Do not duplicate agent definitions here.

## Project overview

Rommie is a self-hosted ROM request/download layer in front of an existing [RomM](https://romm.app) library: users search/request → admin approves → a download source fetches → hashes are verified → the file is placed in the RomM library under DAT (No-Intro/Redump/TOSEC) naming → notifications fire. It is **not** a ROM manager or scanner; RomM owns the library.

Non-obvious decisions that shape most tasks:

- **Unified runtime:** production is *one* app container running API + Celery worker + Celery beat (`docker/entrypoint.sh`), plus PostgreSQL and Valkey sidecars. RomM and qBittorrent are external. The image builds the web SPA (`web/`) and the API serves it from `web/dist` in non-test envs, so :8000 is the whole app; dev compose additionally runs Vite on :5173 with hot reload.
- **Dual auth, mutually exclusive:** `single` (Bearer admin API key, auto-provisioned local admin) vs `multi` (OIDC session cookie; PocketID/Authentik/Authelia/generic). Config default is `multi`; both compose files default to `single`.
- **Dual search:** Playmatch (name-based) + Hasheous (hash-based), cached in Valkey with PostgreSQL as fallback/restore.
- **Dual downloads:** LOLROMs over HTTP (atomic move) and Minerva torrents via qBittorrent (hardlink). Both sources ship **disabled** (`enabled=false`).
- **Config is layered:** `config.toml` *and* `ROMMIE_<SECTION>__<KEY>` env vars, with defaults in `src/rommie/config.py`. See gotchas under Configuration.

## Current state — verify before trusting docs/scripts/CI

- `git status` first. Preserve unrelated WIP — do not stash, revert, or commit it as part of your task. Run the smoke check under Commands before assuming a runnable baseline.
- Unified container is the single truth: `docker/Dockerfile` + `docker/entrypoint.sh` + `docker/docker-compose.yml` (the old per-process `Dockerfile.{api,worker,beat}` are gone; CI/scripts/dev-compose all point at the unified file).
- Lockfiles are committed: `poetry.lock` (Poetry 2.5.2; `pyproject.toml` is PEP-621, so installs use `--extras dev`, not `--with dev`) and `web/pnpm-lock.yaml` (pinned via `packageManager` in `web/package.json`). Regenerate deliberately with the pinned tool versions and commit the result.
- Test suites: `tests/unit/` (hermetic), `tests/integration/` (real PostgreSQL via `ROMMIE_DATABASE__URL` env or testcontainers; skips cleanly without either), `web/src/**/*.test.ts` (Vitest), `web/tests/e2e/` (Playwright smoke). `.secrets.baseline` exists for the detect-secrets hook.
- Known remaining limits: admin logs are an in-memory ring buffer (lost on restart, single-process only); RomM incremental sync upserts changed games but never infers deletions (full sync's job).

## Build & test commands

Canonical tooling is Poetry (Python 3.12) + pnpm (Node 24). Full flag lists live in `pyproject.toml` / `web/package.json` / `.github/workflows/ci.yml` — this section only adds what those don't tell you.

```bash
# Backend setup (once)
poetry install --extras dev && poetry run pre-commit install

# Smoke check — do this first on any unfamiliar tree
PYTHONPATH=src poetry run python -c "import rommie.main; print(len(rommie.main.app.routes))"

# Unit tests (fast, hermetic; integration tests live in tests/integration/)
poetry run pytest tests/unit -v

# Lint / type / security gate (same commands CI runs)
./scripts/lint.sh            # ruff check + format --check + mypy src/rommie + bandit
poetry run ruff format src/ tests/   # apply formatting

# Migrations (needs a reachable DB via config/env; see docker/AGENTS.md)
poetry run alembic upgrade head
poetry run alembic revision --autogenerate -m "describe change"

# Frontend (from web/)
pnpm install && pnpm run lint && pnpm run typecheck && pnpm run build

# Production stack
docker compose -f docker/docker-compose.yml config --quiet   # validate first
docker compose -f docker/docker-compose.yml up -d
```

- If Poetry/pnpm aren't installed, host Python + `PYTHONPATH=src python -m pytest tests/unit` works for unit tests, but target-version drift (3.12) is a real risk — say so in the PR instead of silently testing on another version.
- `pnpm run test:unit` (Vitest, node env) and `test:e2e` (Playwright smoke in `web/tests/e2e/`, needs a running app at `PLAYWRIGHT_BASE_URL` and browser binaries via `pnpm exec playwright install`) both exist — report their real output, don't invent passing results.
- `./scripts/dev.sh` wraps compose for dev but inherits the drift above — check its compose files before relying on it.

## Code style & layering (the parts linters don't enforce)

- `pyproject.toml` (ruff line-length 100, mypy `disallow_untyped_defs`) and `web/tsconfig.json` (`strict`, `noUnusedLocals`) are the style gate. Beyond that: async end-to-end in `src/rommie/` (API, services, httpx clients); Celery tasks are sync wrappers around `asyncio.run(_*_async())` — never call either style from the wrong context.
- Layers: `models/` (SQLAlchemy, PostgreSQL types) → `schemas/` (Pydantic API contracts, never reuse models as schemas) → `api/v1/` (thin routes: auth dep + session dep + service call) → domain packages (`romm/`, `search/`, `sources/`, `downloads/`, `dat_naming/`, `notifications/`) → `tasks/` (Celery). Routes don't call httpx or qBittorrent directly.
- **DB sessions auto-commit:** `get_db_session`/`db.session()` commits on success, rolls back on exception. Don't add manual commits except for deliberate intermediate flush/commit points (auth's single-mode user provisioning is the existing example).
- **Routers are registered manually** in `main.py` (`APIRoute` copy loop — a workaround for an `include_router` bug). Adding `app.include_router(...)` is a refactor requiring its own route/OpenAPI regression check. See backend file.
- Frontend: server state via TanStack Query + the single axios instance in `web/src/lib/api.ts`; Zustand only for auth/client state (`useAuth`). Pages stay thin; reusable UI in `web/src/components/`.

## Testing instructions

- **Hermetic or it didn't happen:** unit tests must not touch live RomM, Playmatch, Hasheous, qBittorrent, OIDC, SMTP/Apprise, or a developer's real `config.toml`/`data/`/`downloads/`. Mock at the httpx/client boundary (httpx MockTransport or monkeypatched clients), Valkey, and DB session.
- Isolate config per test: `ROMMIE_CONFIG_PATH=/dev/null`, `ROMMIE_APP__ENV=test`, sqlite in-memory URL (as CI's unit job does), and `get_settings.cache_clear()` — settings are `lru_cached`, so env changes leak between tests without it.
- Models use PostgreSQL `UUID`/`Enum` types and `lazy="selectin"` relationships. SQLite test DBs prove logic, not migrations or PG-specific behaviour; migration-shaped behaviour belongs in `tests/integration/` (real PostgreSQL via `ROMMIE_DATABASE__URL` or testcontainers, migrations applied by the fixture, clean skip when neither is available).
- Path/download tests: `utils/paths.validate_path` only allows `/roms` and `/downloads` by default, so `tmp_path` fixtures fail unless you pass `allowed_bases`. Test the EXDEV (cross-filesystem) fallback, not just the happy-path rename/hardlink.
- AAA pattern; crypto/hash code gets known-answer vectors (see `tests/unit/test_crypto.py` — "hello world" digests), not round-trip-only assertions.
- Before declaring done, run the narrowest relevant suite plus `./scripts/lint.sh` (backend) or `pnpm run lint && pnpm run typecheck` (frontend), and report exactly what you ran.

## Security considerations

- **Secrets:** never commit or log `config.toml`, `.env*`, API keys, session secrets, OIDC client secrets, qBittorrent passwords, or Apprise URLs (webhook tokens are embedded in them). Edit `config.toml.example`/`.env.example` instead. If a secret was pasted into a prompt/PR, treat it as compromised and rotate.
- **Auth defaults:** every new endpoint gets `require_auth` or `require_admin` (`src/rommie/auth/middleware.py`) unless it is deliberately public (only health and public config are unauthenticated; game detail/art and search require auth, metrics/cache-admin require admin). Frontend route guards are UX only — the server enforces. Single-mode compares the API key with `hmac.compare_digest` and fails closed when no key is configured.
- **Paths:** all filesystem placement (downloads, DAT naming, RomM library) goes through `validate_path` with resolved paths. Never join unsanitised game/user filenames into library paths. `/roms` is mounted **read-write** in prod compose (placement requires it) — protect the host path accordingly.
- **Integrity before placement:** verify hashes (`downloads/verification.py`) *before* atomic move/hardlink into the library; on mismatch, quarantine/delete staging and surface failure — never place partial/unverified files.
- **Exposure:** prod disables `/docs` and OpenAPI; `/api/metrics` (Prometheus) is admin-authenticated — don't expose the port publicly without a reverse proxy providing TLS + auth. CORS is `*` outside production.
- Sources stay disabled by default; enabling one is a deliberate config change, not a code default.

## Configuration gotchas

- Precedence (fixed in `config.py`): `ROMMIE_*` env vars override `config.toml`. `_env_overrides()` overlays env values onto the TOML dict before validation (pydantic-settings alone would rank init kwargs above env), and `_validate_without_env` prevents the env source re-parsing the merged dict. List-valued env vars accept comma-separated or JSON. No file found → env-only through the same path.
- Adding a setting means touching **all** of: `src/rommie/config.py` (model + default), `config.toml.example`, `.env.example`, and the pass-through env in `docker/docker-compose.yml` (using compose's short var names, see Deployment). Miss one and the setting silently doesn't exist in that deployment mode.
- Scheduling/concurrency wiring: `romm.sync_cron` and `celery.beat_schedule` config entries are honoured by `_build_beat_schedule()` in `celery_app.py` (invalid cron falls back to daily 03:00). Worker concurrency is `downloads.max_concurrent` (`ROMMIE_DOWNLOADS__MAX_CONCURRENT`); the entrypoint/compose host name `DOWNLOAD_CONCURRENCY` remains as a legacy alias.
- Admin settings (`GET/PATCH /api/admin/settings` + Settings page): only file-backed, allowlisted keys are editable and persist to `config.toml` (`./config` mount is writable — host file must be writable by uid 1000). Keys set via `ROMMIE_*` env are **locked** (shown disabled), secret keys are never returned or editable, and untouched file values/secrets are preserved verbatim on write.
- `app.env == "development"` auto-creates tables on startup (`create_tables`) — handy locally, but it masks missing migrations. Never rely on it to validate a migration; run `alembic upgrade head` against a clean DB.

## Commits & pull requests

- **Conventional commits** (enforced by pre-commit `commit-msg`): `feat|fix|docs|style|refactor|test|chore|perf|ci|build|revert(scope): subject`, imperative, subject ≤ ~72 chars; body explains *why*. Install hooks with `poetry run pre-commit install`.
- One PR = one vertical slice (model/migration + schema + API + UI + tests), kept small enough to review. Interface first: backend lands schemas/OpenAPI before frontend consumes them.
- OpenCode workflow (`opencode.jsonc`): `/commit [hint]` and `/pr [hint]` run under the read-only-code `gitops` agent (gates first, explicit-path staging, never pushes/merges unasked); `/review [PR#|branch]` runs the read-only `reviewer` subagent (findings only); `/address-reviews <PR#>` fixes comments in small conventional commits; `/merge <PR#>` merges only green+approved PRs (squash + delete branch by default). Shell permissions mirror this: read-only git/gh is allowed, every mutation asks, plain force-push/`reset --hard`/`clean` are denied.
- PR description must state: what/why, commands actually run and their results, migration/config impact, and screenshots for UI changes. Call out known-drift fixes vs. workarounds explicitly.
- Never commit: `config.toml`, `.env*`, `data/`, `downloads/`, ROMs, `coverage.xml`, generated `src/rommie/api/openapi.json`. Lockfiles are the exception — when you generate `poetry.lock`/`pnpm-lock.yaml`, commit them deliberately and note it.
- Release is CI-driven from `main` using the `pyproject.toml` version (single unified image to GHCR). Don't bump version or touch release workflows casually.

## Deployment

1. `cp config.toml.example config.toml`, fill secrets; or provide host env vars. Compose consumes **short** names (`POSTGRES_PASSWORD`, `SESSION_SECRET`, `ROMM_API_KEY`, `ADMIN_API_KEY`, `OIDC_*`, `ROMM_LIBRARY_PATH`, `LOLROMS_ENABLED`, …) and maps them to `ROMMIE_*` inside the container — set the short names in your shell/`.env` next to the compose file, not `ROMMIE_*`.
2. `docker compose -f docker/docker-compose.yml config` — verify resolved volumes/env (paths in compose are relative to `docker/`; confirm they point where you expect before first `up`) and that required secrets are non-empty.
3. `up -d`. The entrypoint waits for PostgreSQL/Valkey, runs `alembic upgrade head` automatically, then starts beat + worker + API. Back up PostgreSQL before upgrades; keep migrations backward-compatible for one release.
4. Health: `GET /api/health` on :8000. The container is a single process group — restarting it restarts API, worker, and beat together; there is no independent scaling (see `docker/AGENTS.md`).
