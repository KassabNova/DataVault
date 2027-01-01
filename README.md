# Sector Seven · TCG Store Management System

Multi-TCG store inventory, pricing, POS, and card scanning system. Supports Magic: The Gathering, Pokémon, Lorcana, Flesh and Blood, and Riftbound.

## Design

The online shop and staff app follow the Sector Seven look (dark, purple, cyberpunk). Read [docs/DESIGN.md](docs/DESIGN.md) before changing the UI.

## Prerequisites

- Python 3.11+
- Node.js 18+
- SQLite 3.24+ (bundled via pysqlite3-binary)

## Setup

### Backend

```bash
cd backend
python3 -m venv .venv

# Activate virtual environment
source .venv/bin/activate        # bash/zsh
source .venv/bin/activate.fish   # fish

pip install -r requirements-dev.txt   # app + test dependencies
```

### Database

```bash
cd backend
alembic upgrade head   # backs up data/store.db to data/backups/ first when there are migrations to apply
python -m seed
```

`alembic upgrade head` creates or updates `backend/data/store.db`. Before an upgrade with pending migrations, or any downgrade, it saves a copy to `backend/data/backups/` (newest 10 kept). `seed` adds the game list and skips if it already exists.

### Frontend

```bash
cd frontend
npm install
```

## Deploying to the store server

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) (go-live checklist at the end) and [docs/NEXT.md](docs/NEXT.md) (what is left to do): production `backend/.env`, one-worker rule, first owner, moving DNS from Squarespace to Cloudflare, the Cloudflare Tunnel (`docker compose --profile tunnel up -d`), Brevo domain, updates, backups and a go-live checklist.

## Running

### Docker (recommended for new machines)

```bash
cd tcg-store
docker compose up --build
```

That's it. Open http://localhost — frontend on port 80, API on port 8000.

Scanner files go in `./scans/` folder on your host (mounted into the container).

To stop: `docker compose down`

To back up your database, see [Backup](#backup).

### Development (two terminals)

**Terminal 1 — Backend:**
```bash
cd backend
source .venv/bin/activate.fish  # or activate for bash
uvicorn app.main:app --reload
```

**Terminal 2 — Frontend:**
```bash
cd frontend
npm run dev
```

Open http://localhost:5173

## Running the tests

```bash
cd backend
source .venv/bin/activate.fish   # or activate for bash
python -m pytest -q                       # whole suite
python -m pytest -q tests/test_migrations.py   # one file
python -m pytest -q -k games              # tests whose name matches
python -m pytest -x -vv                   # stop at the first failure, verbose
```

Tests build a temporary database from the migrations and never touch `data/store.db`. CI (`.github/workflows/ci.yml`) runs the same suite plus the frontend build on every push.

### Sync Card Catalogs

After first startup, populate the card database:

```bash
# Sync all games (run each in sequence, MTG takes ~2 min)
curl -X POST "http://localhost:8000/api/v1/sync/cards?game_id=mtg"
curl -X POST "http://localhost:8000/api/v1/sync/cards?game_id=pokemon"
curl -X POST "http://localhost:8000/api/v1/sync/cards?game_id=lorcana"
curl -X POST "http://localhost:8000/api/v1/sync/cards?game_id=fab"

# Riftbound catalog, sealed products and prices from TCGCSV (about 1 minute).
# Runs by itself daily at 21:00 UTC while the backend is up; this runs it now.
cd backend && python -m scripts.tcgcsv_sync --game riftbound
# Docker: docker compose exec backend python -m scripts.tcgcsv_sync --game riftbound

# Build search index (after syncs complete)
curl -X POST "http://localhost:8000/api/v1/cards/search/rebuild-index"

# Sync prices now (jobs also run on their own schedule; see Settings → Tareas programadas)
curl -X POST "http://localhost:8000/api/v1/prices/sync?job=tcgcsv_sync"
curl -X POST "http://localhost:8000/api/v1/prices/sync?job=price_sync"   # legacy Scryfall/TCGTracking

# Build card scanning hash index (run multiple times for more coverage)
curl -X POST "http://localhost:8000/api/v1/scan/build-index?batch_size=500"
```

## Project Structure

```
tcg-store/
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI app
│   │   ├── config.py          # Settings (env: TCG_*)
│   │   ├── database.py        # SQLite async engine
│   │   ├── models/            # SQLAlchemy models
│   │   ├── schemas/           # Pydantic schemas
│   │   ├── routers/           # API endpoints
│   │   ├── services/          # Business logic (pricing, search, scanner)
│   │   ├── adapters/          # Game API integrations
│   │   └── workers/           # Background tasks (price sync)
│   ├── alembic/               # DB migrations
│   ├── data/                  # SQLite database file
│   ├── requirements.txt
│   └── seed.py
├── frontend/
│   ├── src/
│   │   ├── pages/             # Dashboard, Inventory, Scanner, Sales, Catalog
│   │   ├── components/        # AddCardModal, LangSwitcher
│   │   ├── services/          # API client
│   │   └── i18n/              # ES/EN locale files
│   └── vite.config.ts
└── docs/                      # Design documents
```

## API Endpoints

| Path | Description |
|------|-------------|
| `GET /health` | Health check |
| `GET /api/v1/dashboard` | Dashboard stats |
| `GET /api/v1/games` | List supported games |
| `POST /api/v1/sync/cards?game_id=` | Trigger card sync |
| `GET /api/v1/cards/search?q=` | Search cards (FTS5) |
| `POST /api/v1/cards/import` | CSV import |
| `GET/POST/PATCH /api/v1/skus` | Products and singles (stock, prices, receive, adjust) |
| `GET /api/v1/admin/reports/sales` (+ `.csv`) | Sales report (owner) |
| `GET /api/v1/prices/{card_id}` | Card prices (market + store) |
| `POST /api/v1/prices/sync` | Trigger price sync |
| `GET/POST/DELETE /api/v1/pricing/rules` | Store pricing rules |
| `POST /api/v1/sales` | Create sale |
| `GET /api/v1/sales/reports/daily` | Daily sales report |
| `GET /api/v1/buylist/quote/{card_id}` | Buy price quote |
| `POST /api/v1/trade-ins` | Record trade-in |
| `POST /api/v1/scan/match` | Card image matching |
| `POST /api/v1/scan/build-index` | Build pHash index |

## Configuration

Environment variables (prefix `TCG_`):

| Variable | Default | Description |
|----------|---------|-------------|
| `TCG_DATABASE_URL` | `sqlite+aiosqlite:///./data/store.db` | Database path |
| `TCG_DEFAULT_LOCALE` | `es` | Default language |
| `TCG_CURRENCY` | `MXN` | Display currency |
| `TCG_USD_TO_MXN` | `17.5` | Exchange rate |
| `TCG_SYNC_SCHEDULE_HOURS` | `6` | Price sync interval |

## Backup

Nightly backups go to a second disk at 04:00 Mexico City time; set-up, retention and restore are in [docs/DEPLOYMENT.md §8](docs/DEPLOYMENT.md#8-backups). Restore in short:
```bash
docker compose stop backend
docker compose run --rm backend python -m scripts.restore_db --list
docker compose run --rm backend python -m scripts.restore_db store-YYYYMMDD.db.gz --yes
docker compose start backend
```

The database runs in WAL mode, so don't copy `store.db` with `cp`. For a manual copy, use the script (safe while the app runs):
```bash
cd backend && python -m scripts.backup_db     # writes data/backups/store-manual-<timestamp>.db
docker compose exec backend python -m scripts.backup_db   # from the Docker stack
```

## Accounts

Create the first owner on the server (prints a one-time set-password link; add `--password` to set it directly):
```bash
cd backend && python -m app.cli create-owner --name "Tu nombre" --email tu@correo.com
# Docker: docker compose exec backend python -m app.cli create-owner --name "..." --email ...
```
Then log in at `/entrar` and add staff under Usuarios. `reset-staff-password --email ...` recovers a locked-out owner.

Emails (set-password links) are written to `backend/data/outbox/` until SMTP is configured (`TCG_EMAIL_BACKEND=smtp`, `TCG_SMTP_HOST`, `TCG_SMTP_USER`, `TCG_SMTP_PASSWORD`, `TCG_EMAIL_FROM`, `TCG_PUBLIC_BASE_URL`). In production set `TCG_ENV=production` and a long random `TCG_SECRET_KEY`; the app refuses to start without it.

## Database checks

```bash
cd backend
python -m scripts.report_orphans   # rows whose foreign keys point at missing records
```
Foreign key enforcement stays off until this report is clean.
