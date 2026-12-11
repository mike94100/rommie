# AGENTS.md — frontend (`web/`)

Read the repo-root `AGENTS.md` first; this file adds only frontend-specific workflow. Stack as installed: React 18 + Vite + TypeScript `strict`/`noUnusedLocals`, Tailwind, TanStack Query, axios, Zustand, lucide-react icons. There is **no shadcn/ui** in the tree — `components/ui/` contains only `LoadingSpinner`; don't import `@/components/ui/*` primitives that don't exist.

## Commands (from `web/`)

```bash
pnpm install
pnpm run dev          # Vite :5173, proxies /api and /auth → localhost:8000
pnpm run lint && pnpm run typecheck && pnpm run build
pnpm run test:unit    # Vitest (node env, src/**/*.test.{ts,tsx})
pnpm run test:e2e     # Playwright smoke (web/tests/e2e/), needs a running app
```

- pnpm is canonical (CI, `Dockerfile.dev`, Node 24). `pnpm-lock.yaml` is committed and the version is pinned via `packageManager` in `package.json` (pnpm 10.x) — regenerate the lockfile with that major only, so `pnpm install --frozen-lockfile` keeps working in Docker/CI. Don't churn in a second lockfile.
- ESLint is the legacy `.eslintrc.json` (`eslint src --ext ts,tsx`); typecheck is `tsc --noEmit`. Both are CI gates.
- Playwright browsers are not vendored: `pnpm exec playwright install chromium` once per machine/CI job. `playwright.config.ts` takes `PLAYWRIGHT_BASE_URL` (default Vite dev :5173; CI points it at the API on :8000, which serves the built SPA).

## API clients — two bases, on purpose

All HTTP goes through `src/lib/api.ts`, which exports two axios instances sharing credentials handling:

- `api` — base `VITE_API_URL || '/api'`, for everything mounted under `/api/*` (pages call relative paths like `api.get('/search')`).
- `authApi` — base derived by stripping any trailing `/api` (`deriveOriginBase`), for the backend's origin-mounted `/auth/*` routes (`/auth/login`, `/auth/me`, `/auth/logout`). Using `api` for those silently produces `/api/auth/...` 404s.

The 401 response interceptor lives **only** on `api`: it clears the persisted auth store and redirects to the frontend `/login` route (except when already there). Note the split: `/auth/*` is backend-API-only; the SPA login page is `/login`, and browser navigations to `/auth/login` 302 there. Auth probes (`checkAuth`) go through `authApi` and fail soft to the logged-out state — never add a redirecting interceptor to `authApi`, or startup probes loop through login.

`generate:api` (`openapi-typescript ../src/rommie/api/openapi.json -o src/lib/api-types.ts`) emits types to a **separate** module — it must never overwrite the hand-written `lib/api.ts` client. The input JSON is gitignored and only served when the backend runs with `ROMMIE_APP__ENV != production`: run the API in development mode, save `GET /api/openapi.json` to `src/rommie/api/openapi.json`, then run the script. Treat regeneration as deliberate.

## Auth flow shape

- Login: `LoginPage` calls `authApi.get('/auth/login')` for the provider authorization URL and redirects the browser. The OIDC `redirect_uri` points at the **backend** `GET /auth/callback`, which completes login server-side (its own session cookie + PKCE state) and redirects to `/`. There is intentionally no SPA `/auth/callback` route — a frontend route there would shadow the backend handler (dev Vite proxy forwards `/auth` to the API; prod API routes win over the SPA fallback).
- Auth state is the single Zustand store `useAuth` (`src/hooks/useAuth.ts`, persisted under `rommie-auth`, `checkAuth()` runs on load). `PrivateRoute`/`adminOnly` in `App.tsx` are UX only — the backend enforces authZ.

## State & structure conventions

- **Server state → TanStack Query. Client/auth state → Zustand.** Don't add stores for fetched data or cache server data in `localStorage` (the 401 interceptor owns clearing `rommie-auth`).
- Pages (`src/pages/`) own data fetching via hooks/query; shared presentational pieces go in `src/components/` (see `GameCard`, `MetadataProviderLinks`).
- Path alias `@/* → src/*` (in both `vite.config.ts` and `tsconfig.json`); keep the two in sync if it ever changes.
- Unit tests run in the node environment (no DOM): keep them to pure logic (`utils`, base-URL derivation). DOM/component tests would need a jsdom environment added deliberately.
- `vite.config.ts` sets `sourcemap: true` — fine for self-hosting, but don't commit `dist/` (gitignored) and note sourcemaps disclose source if the build is served publicly.

## When wiring a new page/endpoint

1. Backend schema/route first (root AGENTS.md recipe) — confirm the exact prefixed path (`/api/...` vs `/auth/...`) and response shape against the running API.
2. Query via TanStack Query + the correct client from `lib/api.ts`; let the interceptor own 401 handling (don't add per-page redirects).
3. `pnpm run lint && pnpm run typecheck && pnpm run test:unit && pnpm run build`, plus a click-through against `pnpm run dev` (or the prod-served SPA). Screenshot the result for the PR.
