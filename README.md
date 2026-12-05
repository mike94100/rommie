# Rommie

Self-hosted ROM management application with RomM integration, external search APIs (Playmatch, Hasheous), and download sources (LOLROMs, Minerva-archive via qBittorrent).

## Features

- **RomM Integration**: Sync library metadata, hashes, and media from RomM
- **Dual Search**: Playmatch (name-based) + Hasheous (hash-based) with Valkey caching
- **Request/Download System**: Role-based access (Admin/User/Single-user) with approval workflow
- **Toggleable Sources**: LOLROMs (HTTP) + Minerva (torrents via qBittorrent), priority-based fallback
- **Atomic File Operations**: HTTP → atomic move, Torrents → hardlinks, with hash verification
- **DAT Naming Enforcement**: No-Intro/Redump/TOSEC naming conventions
- **Metadata Provider Links**: IGDB, TheGamesDB, ScreenScraper, MobyGames integration
- **Notifications**: Apprise (70+ services: Discord, Email, Webhook, Gotify, Ntfy, Telegram, etc.)
- **Two Auth Modes**: Single-user (API key) or Multi-user (OIDC with PocketID/Authentik/Authelia)
- **Containerized**: Docker + Docker Compose with PostgreSQL, Valkey, qBittorrent

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      Docker Network                              │
├─────────────┬─────────────┬─────────────┬───────────┬───────────┤
│   rommie    │   valkey    │  postgres   │ qbittorrent│  romm    │
│  (api)      │  (cache/    │  (primary)  │ (optional) │ (ext)    │
│             │   broker)   │             │            │ (API)    │
├─────────────┼─────────────┼─────────────┼───────────┼───────────┤
│  rommie     │             │             │            │          │
│  (worker)   │             │             │            │          │
│             │             │             │            │          │
├─────────────┼─────────────┼─────────────┼───────────┼───────────┤
│  rommie     │             │             │            │          │
│  (beat)     │             │             │            │          │
│             │             │             │            │          │
└─────────────┴─────────────┴─────────────┴───────────┴───────────┘
       │
       ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Mounted Volumes                               │
├─────────────────────────────────────────────────────────────────┤
│  /data/postgres         - PostgreSQL data                        │
│  /data/valkey           - Valkey persistence                     │
│  /roms                  - RomM library (read-only)               │
│  /downloads             - Staging area for downloads             │
│  /config                - Configuration files (config.toml)      │
└─────────────────────────────────────────────────────────────────┘
```

## Quick Start

### Prerequisites

- Docker 24+ and Docker Compose v2
- RomM instance running (for library integration)
- qBittorrent (for Minerva torrent downloads)
- OIDC provider (PocketID, Authentik, Authelia) for multi-user mode

### Configuration

1. Copy example config:
```bash
cp config.toml.example config.toml
```

2. Edit `config.toml` with your settings:
```toml
# Required settings
[auth]
mode = "multi"  # or "single"
# For single mode:
admin_api_key = "your-secure-api-key"

# For multi mode (OIDC):
[auth.oidc]
issuer = "https://your-pocketid.example.com"
client_id = "rommie"
client_secret = "your-client-secret"
provider = "pocketid"

[romm]
url = "http://romm:8080"
api_key = "your-romm-api-key"
library_path = "/mnt/roms"

# Database (Docker Compose handles this)
[database]
url = "postgresql+asyncpg://rommie:password@postgres:5432/rommie"

# Valkey (Docker Compose handles this)
[valkey]
url = "valkey://valkey:6379"

# Apprise notifications (optional)
[apprise]
urls = ["discord://webhook_id/webhook_token"]
```

3. Set required environment variables (or use config.toml):
```bash
export POSTGRES_PASSWORD="secure-password"
export SESSION_SECRET="$(openssl rand -hex 32)"
export ROMM_API_KEY="your-romm-api-key"
export OIDC_CLIENT_SECRET="your-oidc-secret"
```

### Start with Docker Compose

```bash
# Production
docker compose -f docker/docker-compose.yml up -d

# Development (with hot reload, pgAdmin, Valkey Commander)
docker compose -f docker/docker-compose.yml -f docker/docker-compose.dev.yml up -d
```

### Access

- **API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs
- **Frontend (dev)**: http://localhost:5173
- **qBittorrent**: http://localhost:8080
- **pgAdmin (dev)**: http://localhost:5050
- **Valkey Commander (dev)**: http://localhost:8081
- **Mailhog (dev)**: http://localhost:8025

## Configuration Reference

All settings can be configured via `config.toml` or environment variables with prefix `ROMMIE_` and double underscore for nesting:

```bash
# Example: ROMMIE_AUTH__MODE=single
# Example: ROMMIE_ROMM__SYNC_CRON="0 */6 * * *"
```

See `config.toml.example` for all available options.

## Development

### Setup

```bash
# Install Poetry
pip install poetry

# Install dependencies
poetry install --with dev

# Install pre-commit hooks
poetry run pre-commit install

# Run database migrations
poetry run alembic upgrade head
```

### Running Tests

```bash
# Unit tests
poetry run pytest tests/unit -v

# Integration tests (requires Docker)
poetry run pytest tests/integration -v

# All tests with coverage
poetry run pytest --cov=src/rommie
```

### Code Quality

```bash
# Format code
poetry run ruff format src/ tests/

# Lint
poetry run ruff check src/ tests/

# Type check
poetry run mypy src/rommie

# Security check
poetry run bandit -r src/rommie
```

### Database Migrations

```bash
# Create new migration
poetry run alembic revision --autogenerate -m "Description"

# Apply migrations
poetry run alembic upgrade head

# Downgrade
poetry run alembic downgrade -1
```

## API Endpoints

### Public
- `GET /api/health` - Health check
- `GET /api/config/public` - Public configuration
- `GET /api/search?q=...&console=...` - Search games
- `GET /api/games/{id}` - Game details
- `GET /api/games/{id}/art` - Cover art proxy

### Authenticated
- `GET /api/library` - RomM library (paginated, filtered)
- `POST /api/library/sync` - Trigger RomM sync (admin)
- `GET /api/requests` - List requests
- `POST /api/requests` - Create request
- `GET /api/requests/{id}` - Request details
- `PATCH /api/requests/{id}` - Update request (admin)
- `GET /api/downloads` - Download jobs (admin)
- `GET /api/sources` - Sources (admin)
- `PATCH /api/sources/{id}` - Toggle/configure source (admin)

### Auth (OIDC)
- `GET /auth/login` - Initiate OIDC login
- `GET /auth/callback` - OIDC callback
- `POST /auth/logout` - Logout
- `GET /auth/me` - Current user

## Download Sources

### LOLROMs (HTTP)
- Direct HTTP downloads
- Rate limited (configurable)
- Hash verification after download

### Minerva Archive (Torrents)
- Magnet links / .torrent files
- qBittorrent Web API v2 integration
- Hardlink from qBittorrent save path to RomM library
- No automatic seeding limits (configure in qBittorrent)

## DAT Naming Conventions

Rommie enforces DAT naming conventions when placing files in the RomM library:

| Source | Format | Example |
|--------|--------|---------|
| No-Intro | `Game Name (Region) (Rev X).ext` | `Super Mario Bros. (USA).nes` |
| Redump | `Game Name (Region) (Disc X).ext` | `Final Fantasy VII (USA) (Disc 1).iso` |
| TOSEC | `Game Name (Year)(Publisher)[Flags].ext` | `Elite (1984)(Acornsoft)[!].ssd` |

Console-to-source mapping is configurable in `config.toml` under `[dat_naming.console_overrides]`.

## Notifications (Apprise)

Configure notification URLs in `config.toml`:

```toml
[apprise]
# Global URLs (used for all events)
urls = [
    "discord://webhook_id/webhook_token",
    "mailto://user:pass@smtp.gmail.com?to=admin@example.com",
    "gotify://host/token",
    "ntfy://host/topic",
]

# Per-event overrides (optional)
request_approved = ["discord://webhook_id/webhook_token"]
download_completed = ["mailto://user:pass@smtp.gmail.com?to=admin@example.com"]
```

Supported services: Discord, Email (SMTP), Gotify, Ntfy, Pushover, Telegram, Matrix, Webhook, and 60+ more.

## License

MIT License - see LICENSE file for details.