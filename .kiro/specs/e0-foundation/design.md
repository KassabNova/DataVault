# E0 Foundation — Design

Implements `requirements.md`. Decisions: D2, D5, D7 in `../DECISIONS.md`.

## Current state (verified in code)

| Area | Today | Problem |
|---|---|---|
| Auth | `customer` table with `hashed_password`; JWT signed with a hardcoded secret in `app/services/auth.py` | No staff accounts; secret in source; password stored on the identity row |
| Route protection | Only `POST /orders` and `GET /orders/my` require a customer token | Every staff route is open. `GET /orders/{id}` returns any customer's order to anyone |
| Money | 15 `Float` money columns across 9 tables (plus 4 USD market-price and 2 multiplier floats) | Rounding drift in totals |
| Background work | `price_sync_loop` in `app/workers/price_sync.py`; status in a module-level dict | Lost on restart; no per-item failures; no retry |
| Settings | `pydantic-settings` env only (`TCG_*`) | Business settings need a restart to change |
| Tests | `backend/tests/` empty; pytest not installed | — |
| Pokémon | 0 cards in DB; adapter calls pokemontcg.io without a key or retry | Rate limited |
| Frontend | One axios instance, `baseURL: /api/v1`; shop stores `customer_token` in localStorage | No staff login |

## Architecture

```mermaid
flowchart LR
  subgraph Internet
    C[Customer browser]
    SF[Hosted static frontend]
  end
  subgraph Store network
    S[Staff browser / POS]
    N[nginx]
    API[FastAPI<br/>public routers + staff routers]
    SCH[Scheduler task]
    DB[(SQLite WAL)]
    FS[(data/: outbox, backups)]
  end
  CF[Cloudflare Tunnel<br/>whole app, same host]
  C --> SF
  C --> CF --> N
  S --> N --> API
  API --> DB
  SCH --> DB
  API --> FS
```

Access is gated by user, not by network (D8):
1. **Every route has a role.** Public routers are under `/api/v1/public/`, staff routers are mounted with `require_staff`, owner routers live under `/api/v1/admin/` with `require_owner`. A test fails if a route isn't classified.
2. **Login safeguards:** 12-hour staff sessions, rate limiting, audit log with staff user and IP (two-step login deferred; Google sign-in later, task 6c).
3. **Room for an edge lock later:** because owner routes share the `/api/v1/admin/` prefix (and the pages `/tienda/admin/`), an edge login such as Cloudflare Access can be put in front of them with no code change. Not used for now.

The app runs as **one uvicorn worker**. The scheduler, the login rate limiter and the WebSocket intake session state rely on a single process. This is documented in the README and enforced in `docker-compose.yml`.

## Data model

```mermaid
erDiagram
  staff_user ||--o{ login_method : has
  customer ||--o{ login_method : has
  staff_user ||--o{ password_token : has
  customer ||--o{ password_token : has
  job ||--o{ job_run : has
  job_run ||--o{ job_item : has
```

### Accounts

**`staff_user`** (new)

| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| email | str unique | lowercased |
| name | str | |
| role | str | `owner` \| `employee` |
| is_active | bool | |
| locale | str | `es` \| `en` |
| token_version | int | incremented on deactivation or password change; revokes old tokens |
| last_login_at | datetime null | |
| created_at | datetime | |

**`customer`** (changed): drop `hashed_password`; add `locale`, `marketing_opt_in` (bool, default false), `token_version`, `email_verified_at` (set when a set-password link is used).

**`login_method`** (new). One row per way an account can log in.

| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| staff_user_id | FK null | exactly one of `staff_user_id` / `customer_id` is set (CHECK constraint) |
| customer_id | FK null | |
| provider | str | `password` now; `google` later |
| secret_hash | str null | bcrypt hash for `password` |
| provider_subject | str null | e.g. Google `sub`, later |
| created_at, last_used_at | datetime | |

Unique: (`staff_user_id`, `provider`), (`customer_id`, `provider`), (`provider`, `provider_subject`).

Two nullable foreign keys with a CHECK constraint, instead of a generic `account_type` + `account_id`, so SQLite enforces both foreign keys. Adding Google later means inserting a `login_method` row; no table changes (R2.7).

**`password_token`** (new). Set-password and reset links.

| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| staff_user_id / customer_id | FK null | same CHECK as above |
| token_hash | str unique | SHA-256 of the random token; the token itself is only in the email |
| purpose | str | `set` \| `reset` |
| expires_at | datetime | created + 48 h |
| used_at | datetime null | |
| created_by_staff_id | FK null | who triggered it, for audit |

Creating a new token for an account marks earlier unused tokens as used (R2.4 "superseded").

### Jobs

**`job`**: `name` PK, `schedule_kind` (`daily_utc` \| `interval` \| `manual`), `schedule_value` (`"21:00"` or seconds), `enabled`, `max_attempts`, `resumable`, `last_run_id`.

**`job_run`**: `id`, `job_name`, `trigger` (`schedule` \| `manual` \| `retry`), `retry_of_run_id`, `status` (`running` \| `succeeded` \| `partial` \| `failed` \| `interrupted`), `started_at`, `finished_at`, `items_total`, `items_ok`, `items_failed`, `error`, `acknowledged_at` (dashboard alert dismissed).

**`job_item`**: `id`, `run_id`, `key` (unique per run, e.g. a file name or set code), `status` (`pending` \| `running` \| `ok` \| `failed` \| `skipped`), `attempts`, `next_attempt_at`, `last_error`, `payload` JSON, `result` JSON.

### Settings, email, audit

**`setting`**: `key` PK, `value` (JSON text), `updated_at`, `updated_by_staff_id`. Valid keys, types, ranges and defaults live in code (`app/settings_registry.py`); the table only stores overrides. E0 registers `currency`, `usd_to_mxn` (decimal string), `default_locale`. Later epics register their own keys (binder thresholds, cash bonus).

**`email_outbox`**: `id`, `to_address`, `template`, `locale`, `status` (`sent` \| `failed`), `error`, `created_at`, `sent_at`. The token is never stored here.

**`audit_log`** (changed): replace `user` string with `staff_user_id` FK (null for system jobs); keep `entity_type`, `entity_id`, `action`, `changes`.

### Money columns (R5)

| Table | Columns → new name |
|---|---|
| inventory_item | purchase_price → purchase_price_cents, listed_price → listed_price_cents |
| product | msrp → msrp_cents, listed_price → listed_price_cents |
| sale | subtotal, discount, tax, total → `*_cents` |
| sale_item | unit_price → unit_price_cents |
| order | subtotal, total → `*_cents` |
| order_item | unit_price → unit_price_cents |
| trade_in | total_payout → total_payout_cents |
| trade_in_item | offered_price → offered_price_cents |
| tournament | entry_fee → entry_fee_cents |

`price_record` (market prices in USD) is left as is because E4 replaces it. `pricing_rule` multipliers are not money and stay as they are until E4.

Migration per table (SQLite needs a table rebuild via Alembic `batch_alter_table`): add `*_cents INTEGER`, `UPDATE ... SET x_cents = CAST(ROUND(x * 100) AS INTEGER)`, drop the float column. `ROUND` on the float may differ from exact decimal rounding by one cent for values exactly on a half cent; that's accepted and checked in the migration test.

## Backend modules

| Module | Responsibility |
|---|---|
| `app/money.py` | `Cents = int` type alias, `to_cents(Decimal\|str)`, `from_cents()`, `apply_rate(cents, Decimal)` with half-up rounding |
| `app/security/passwords.py` | bcrypt hash/verify, password policy |
| `app/security/tokens.py` | JWT encode/decode. Claims: `sub`, `typ` (`staff` \| `customer`), `role`, `ver` (token_version), `exp` |
| `app/security/deps.py` | `get_current_customer`, `require_customer`, `require_staff`, `require_owner` |
| `app/security/rate_limit.py` | In-memory sliding window keyed by IP and by email. Client IP from `CF-Connecting-IP` only when the request comes from a trusted proxy address (config) |
| `app/security/set_password.py` | Create, validate and consume `password_token` rows |
| `app/email/` | `EmailSender` protocol; `SmtpSender` (stdlib `smtplib` in `asyncio.to_thread`); `FileSender` (writes `.eml` to `data/outbox/`); templates per locale |
| `app/jobs/` | `JobHandler` base class, registry, runner, scheduler loop, `HostThrottle` (token bucket per host, used by E4 and E7) |
| `app/settings_registry.py` | Setting definitions and typed `get_setting()` |
| `app/cli.py` | `create-owner`, `reset-staff-password`, `run-job <name>` |
| `app/routers/public/` | `shop`, `customer_auth`, `customer_orders`, `catalog` (read-only search and price lookup) |
| `app/routers/staff/` | Every existing staff router, plus `staff_auth`, `staff_users`, `jobs`, `settings` |

### Route layout

| Prefix | Router | Auth |
|---|---|---|
| `/health` | system | none |
| `/api/v1/public/shop/*` | shop browsing | none |
| `/api/v1/public/catalog/*` | card search, price lookup, games list (shop and kiosk) | none |
| `/api/v1/public/auth/*` | customer register, login, request reset, set password, `me` | none / customer |
| `/api/v1/public/orders/*` | create order, my orders, my order by id (only if it belongs to the customer) | customer |
| `/api/v1/staff/auth/*` | staff login, set password, `me` | none / staff |
| `/api/v1/*` (everything else) | inventory, sales, products, orders admin, buylist, scan, scan-intake, tournaments, prices, pricing rules, sync, dashboard, jobs, settings | staff (owner for staff users, settings, game sync) |

The scan-intake WebSocket can't send an `Authorization` header from the browser. It takes a short-lived (60 s) single-use ticket from `POST /api/v1/scan-intake/ws-ticket` (staff auth) as a query parameter.

**Route classification test (R4.3):** iterates `app.routes`; every `APIRoute` and `APIWebSocketRoute` must either sit under `/api/v1/public/`, be `/health`, or have `require_staff` in its dependency chain. Unclassified routes fail the test.

### Authentication flows

```mermaid
sequenceDiagram
  participant St as Staff (POS)
  participant API
  participant DB
  participant M as Email
  participant Cu as Customer
  St->>API: POST /api/v1/customers {name, email, phone}
  API->>DB: insert customer (no login_method yet)
  API->>DB: insert password_token(purpose=set, 48h)
  API->>M: send "set your password" link
  M-->>Cu: email with /set-password?token=...
  Cu->>API: POST /api/v1/public/auth/set-password {token, password}
  API->>DB: verify hash, unused, not expired
  API->>DB: insert login_method(password), mark token used, set email_verified_at
  API-->>Cu: customer token
```

Staff account creation is the same flow against `staff_user`. Password reset is the same flow with `purpose=reset`, started by the account holder.

### Jobs runner

```mermaid
stateDiagram-v2
  [*] --> running: due / manual / retry
  running --> succeeded: all items ok
  running --> partial: some items failed
  running --> failed: plan() raised or all items failed
  running --> interrupted: app restarted mid-run
  interrupted --> running: resume (resumable jobs)
```

- **Scheduler loop:** one asyncio task started in the FastAPI lifespan. Every 30 s it checks enabled jobs for a due time, skipping any with a `running` run (R6.3).
- **`JobHandler`:** a subclass implements `plan(ctx) -> list[ItemSpec]`, `process(ctx, item) -> result`, and optionally `finalize(ctx, run)`. The runner owns persistence, retries and status. E4's TCGCSV sync and E7's image mirror are handlers; nothing about them is in E0.
- **Retries:** a failed item gets `next_attempt_at = now + 30 s × 2^attempts` (capped at 15 min) until `max_attempts`, then `failed`. Items run sequentially by default; a handler can set a concurrency limit.
- **Resume (R6.4):** on startup, `running` runs become `interrupted`; for resumable jobs a new run is created with `trigger=retry` containing only items that weren't `ok`.
- **Alerts (R6.6):** `GET /api/v1/jobs/alerts` returns unacknowledged `partial`/`failed` runs with their failed item keys and errors. The dashboard shows a banner with "Retry failed items" (`POST /api/v1/jobs/runs/{id}/retry-failed`) and "Dismiss".
- **Price sync (R6.7):** `price_sync` becomes a handler with one item per game, interval 6 h, so a failing game shows up by name.

### Database connection

On connect: `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`, `PRAGMA foreign_keys=ON`. Foreign keys have never been enforced, so the migration first reports orphan rows; enforcement is turned on only after orphans are fixed or deleted with owner approval.

Before any `alembic upgrade`, `alembic/env.py` copies the database with SQLite's online backup API to `data/backups/store-<revision>-<UTC timestamp>.db` (R11.2).

## Frontend

| Change | Files |
|---|---|
| `formatMXN(cents)` and `parseMXN(input) -> cents` helpers; all price displays and inputs use them | `src/services/money.ts`, every page showing money |
| Two axios instances: `staffApi` (`/api/v1`, staff token) and `publicApi` (`/api/v1/public`, customer token). Interceptor attaches the token and redirects to the right login on 401 | `src/services/api.ts` |
| Staff login page and auth context; all staff routes behind it | `src/pages/StaffLogin.tsx`, `App.tsx` |
| Set-password page used by staff and customers | `src/pages/SetPassword.tsx` |
| Staff users page (owner only): create, deactivate, resend link | `src/pages/StaffUsers.tsx` |
| Job alert banner on the dashboard | `src/components/JobAlerts.tsx` |
| Shop and kiosk switched to `publicApi` paths | `src/pages/shop/*`, `src/pages/Kiosk.tsx` |
| Scan intake uses the WebSocket ticket | `src/pages/ScanIntake.tsx` |

Tokens stay in localStorage for now. Since the frontend and API are now served from the same host, moving staff tokens to an HttpOnly, SameSite=Strict cookie is straightforward and is preferred for staff now that staff pages are reachable from outside; do it in task 7.

## Pokémon import

- Send `X-Api-Key` from `TCG_POKEMONTCG_API_KEY` when set.
- Run as a resumable job `pokemon_catalog_sync` with one item per set (about 170): fetch `GET /v2/cards?q=set.id:<id>&pageSize=250`, all pages, upsert cards and names.
- Retry 429 and 5xx with backoff, through `HostThrottle` (default 2 requests per second without a key).
- Rebuild the search index for Pokémon at the end.

## Configuration (environment)

| Variable | Purpose |
|---|---|
| `TCG_ENV` | `development` \| `production` |
| `TCG_SECRET_KEY` | JWT signing key (required in production) |
| `TCG_CORS_ORIGINS` | comma-separated allowed origins |
| `TCG_PUBLIC_BASE_URL` | base URL used in emailed links |
| `TCG_TRUSTED_PROXIES` | addresses allowed to set `CF-Connecting-IP` |
| `TCG_EMAIL_BACKEND` | `file` \| `smtp` |
| `TCG_SMTP_HOST`, `_PORT`, `_USER`, `_PASSWORD`, `_FROM` | SMTP settings (Brevo: `smtp-relay.brevo.com`, `587`, account login, SMTP key, verified sender) |
| `TCG_POKEMONTCG_API_KEY` | optional |

## Testing

- `pytest`, `pytest-asyncio`, `httpx.AsyncClient` with `ASGITransport`.
- Fixture: temporary database file, `alembic upgrade head`, `get_db` overridden; `FileSender` pointed at a temp folder so tests read sent emails and extract links.
- Tests per requirement: account flows, token revocation, route classification, rate limiting, money conversion and API fields, jobs (scheduling, retry, resume, alerts) with a fake handler and frozen clock, settings validation, Pokémon adapter against recorded HTTP fixtures.
- **Migration test on real data:** `scripts/check_migration.py` copies `data/store.db`, runs the migrations, and compares row counts and money sums before and after. Run by hand because the database isn't in git.
- CI: `.github/workflows/ci.yml` runs backend tests and `npm run build`.

## Risks

| Risk | Mitigation |
|---|---|
| Money migration corrupts values | Backup before migrating, migration test on a copy, sum comparison |
| Moving public routes breaks the shop | Shop paths change in the same task as the backend routes; route test plus a manual shop check |
| Enabling foreign keys fails on orphan rows | Report orphans first; enable only after cleanup |
| Single-process assumption broken by adding workers later | Documented; `docker-compose.yml` pins one worker |
| Lockout of the only owner | `cli.py reset-staff-password` works on the server without the API |

## Resolved questions

1. **Kiosk:** card search and price lookup are public, so the in-store kiosk needs no login. (Agreed 2026-12-12.)
2. **Email provider:** Brevo free tier (300 emails/day) through its SMTP relay (`smtp-relay.brevo.com`, port 587, STARTTLS, SMTP key as password). The app only knows the `EmailSender` interface and the generic `SmtpSender`, so swapping providers is a configuration change; a provider-specific HTTP API sender can be added behind the same interface later. Brevo requires a verified sender address or domain (SPF/DKIM) before mail is delivered. (Agreed 2026-12-12.)
