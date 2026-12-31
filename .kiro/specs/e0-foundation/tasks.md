# E0 Foundation — Tasks

Each task leaves the backend tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`.

- [x] 1. Test harness and CI
  - Add `pytest`, `pytest-asyncio` to a `requirements-dev.txt`; `backend/tests/conftest.py` with a temp-database fixture that runs `alembic upgrade head` and overrides `get_db`; an `httpx.AsyncClient` fixture.
  - First test: `/health` and one existing route (e.g. games list) through the fixture.
  - `.github/workflows/ci.yml`: backend tests + frontend build.
  - Notes: per-test isolation copies a migrated template DB; `TCG_DATABASE_URL` is set before importing `app`, so tests never touch `data/store.db`. Verified on a clean checkout with a fresh venv from `requirements-dev.txt` (4 passed). FTS5 isn't created by migrations (the app creates it at runtime), so search tests will need a fixture that creates it.
  - _R9.1, R9.3_

- [x] 2. Database reliability
  - Connection pragmas (WAL, busy timeout) via an SQLAlchemy connect event.
  - Backup before migrations in `alembic/env.py` (SQLite online backup API to `data/backups/`).
  - `scripts/report_orphans.py` listing rows that break foreign keys. Turning on `foreign_keys=ON` waits until the report is clean (owner decision).
  - Tests: pragmas applied; backup file created on upgrade.
  - Notes: pragmas are WAL, busy_timeout 5000, synchronous NORMAL. Backup runs on upgrade only when migrations are pending, and always on downgrade; newest 10 kept. `scripts/backup_db.py` replaces `cp` (unsafe with WAL). Orphan report on the real DB: 595 rows. 3 `inventory_item` and 592 `price_record` rows use old Riftbound IDs (`riftbound:ogn:160`) after the adapter switched to `riftbound:origins:160/298`. Needs a remap migration before `foreign_keys=ON`.
  - _R11_

- [x] 3. Settings store
  - `setting` table migration, `app/settings_registry.py`, typed `get_setting()`; register `currency`, `usd_to_mxn`, `default_locale`; replace direct uses of `settings.usd_to_mxn` / `settings.currency`.
  - `GET/PATCH /api/v1/settings` (owner-only wiring comes in task 7; until then mounted with the existing open routers).
  - Tests: defaults, override, type and range validation, secrets not exposed.
  - Notes: also added `app/money.py` (from task 4) and a Settings page in the staff UI with the exchange rate (E4 R5.3). `updated_by` is `staff` until accounts exist (task 6). Settings routes get owner-only protection in task 7.
  - _R7_

- [x] 4. Money in integer cents
  - Scope note (2026-12-12): the E1 migration rebuilds inventory, product, sale, order and trade-in tables in cents, so this task only needs `tournament.entry_fee` and `pricing_rule` multipliers (to basis points). `app/money.py` already exists.
  - `app/money.py` with tests (half-up rounding, rate application).
  - One Alembic migration converting the 15 money columns (design table) with `batch_alter_table`.
  - Update models, schemas and routers to `*_cents` fields; pricing service returns cents.
  - Frontend `src/services/money.ts`; switch every page that shows or edits money.
  - `scripts/check_migration.py` (copy of real DB: row counts and money sums before/after); run it on `data/store.db` copy and record the result in the task notes.
  - Tests: API round-trip in cents for inventory, sale, order, trade-in, tournament.
  - Notes (2026-12-29): revision `a1c4e7f2b388` converts `tournament.entry_fee` → `entry_fee_cents` and `pricing_rule.sell_multiplier`/`buy_multiplier` → `*_bp` (half-up). Uses plain `ALTER TABLE ADD/DROP COLUMN`: the real DB's hand-made tournament table has `DEFAULT "registration"`, which a batch rebuild rejects ("default value is not constant"). Real DB: rule 1 went 1.15/0.55 → 11500/5500; 0 tournaments. APIs and the Tournaments page now use `entry_fee_cents` and `*_multiplier_bp`. A test fails if any money-named REAL column remains outside `price_record` (dropped by E4 task 11). Other items in this task were covered by E0 task 3 (`app/money.py`) and the E1 switch-over (SKU, sale, order, trade-in tables in cents).
  - _R5_

- [x] 5. Email sending
  - `app/email/` with `FileSender`, `SmtpSender`, locale templates (ES/EN) for `set_password` and `reset_password`; `email_outbox` table.
  - Tests: file backend writes the message; failure recorded in the outbox.
  - _R8_

- [x] 6. Accounts, login methods and set-password links
  - Migration: `staff_user`, `login_method`, `password_token`; customer columns (`locale`, `marketing_opt_in`, `token_version`, `email_verified_at`); move each existing `customer.hashed_password` into a `login_method` row, then drop the column.
  - `app/security/` modules: passwords, tokens (`typ`, `role`, `ver`), set-password tokens, deps.
  - `TCG_SECRET_KEY` required outside development.
  - `app/cli.py create-owner` and `reset-staff-password`.
  - Endpoints: staff login/me/set-password; owner staff-user management (create, deactivate, resend link); customer register/login/me/request-reset/set-password; staff "create customer" (`POST /api/v1/customers`) that emails a set-password link.
  - Audit log stores `staff_user_id`.
  - Tests: every R1–R3 criterion, including migrated customer password still works, token rejected after deactivation, expired/used/superseded links rejected, reset response identical for unknown email.
  - _R1, R2, R3, R8.2_

- [x] 6b. Login page and staff users page
  - Unified `POST /auth/login` (staff first, then customer) returning the role; `/entrar` and set-password pages; session token attached by the API client; owner "Usuarios" page (create, deactivate, resend link); audit log with staff user and IP.
  - _R1, R3.6, R4.7_
  - Notes (2026-12-29, tasks 5–6b): `app/email` (FileSender to `data/outbox`, SmtpSender, es/en templates, `email_outbox`); revision `b2d5f8a1c499` (`staff_user`, `login_method`, `password_token`, `email_outbox`, customer columns, password moved to `login_method`, `audit_log.staff_user_id`/`ip`); `app/security` (bcrypt, JWT with typ/role/ver, links stored as SHA-256, deps, CF-Connecting-IP only from trusted proxies); `app/services/accounts.py`; one `POST /auth/login` (staff first, staff 12 h or 7 days with "mantener", customers 30 days), register, request-reset (same response), set-password (ends other sessions), `/me`; owner `/api/v1/admin/staff-users` (create, role, deactivate revokes tokens, last owner protected, resend link); staff `POST /api/v1/customers`; `python -m app.cli create-owner|reset-staff-password`; settings record their author. Frontend: session (`s7_token`, migrates `customer_token`), `/entrar`, `/contrasena/:token`, owner Usuarios page, role-aware shop header (Caja, Tienda, Salir) and sidebar. Staff routes are still open until task 7. 16 new tests (219 total). Real DB and Docker migrated.

- [ ] 6c. Google sign-in (later)
  - `google` login method via Google Identity Services (ID token verified server-side against Google's keys and the client id), link to an existing account by verified email, "Entrar con Google" button on `/entrar`; owner setting to allow Google for staff.
  - _R2.7, R3.7_

- [x] 7. Route split and protection
  - Owner routes under `/api/v1/admin/`; staff token in an HttpOnly SameSite=Strict cookie.
  - Note (2026-12-29): E8 replaces the separate staff and customer login pages with one `/entrar` page and one `POST /auth/login` that returns the role; staff pages move under `/tienda/` in the same app (D8). The API split below still applies.
  - Move public routes under `/api/v1/public/` (shop, catalog search and price lookup, games list, customer auth, customer orders). Customer order-by-id checks ownership.
  - Mount every other router with `require_staff`; owner-only on staff users, settings and card sync.
  - Scan-intake WebSocket ticket endpoint and check.
  - Login rate limiter with trusted-proxy client IP; `TCG_CORS_ORIGINS`.
  - Route classification test.
  - Frontend: `staffApi` / `publicApi`, staff login page and auth guard, set-password page, staff users page; shop, kiosk and scan intake switched to the new paths.
  - Tests: anonymous and customer tokens get 401/403 on a sample of staff routes; employee gets 403 on owner routes; 429 after 5 failed logins; another customer's order returns 404.
  - Notes (2026-12-29): public routers under `/api/v1/public/` (auth, shop, customer orders, catalog: games/search/price lookup); every other router mounted with `require_staff`; owner routers under `/api/v1/admin/` (settings, games, staff-users) plus owner-only sync, job run/retry, pricing rules, price sync, tax/SKU category edits. Session in an HttpOnly SameSite=Strict cookie `s7_session` (Secure in production); header tokens still accepted for API clients and tests; `POST /public/auth/logout`. Scan-intake WebSocket checks the staff cookie itself (instead of the planned ticket: browsers send same-origin cookies on WebSockets) and goes through nginx/Vite instead of :8000. Login limiter: 5 failures per IP or email in 15 min → 429 with Retry-After. `TCG_CORS_ORIGINS`; `TCG_TRUSTED_PROXIES` accepts CIDR, X-Real-IP from nginx (Docker sets 172.16.0.0/12). Route classification test plus 401/403/429/ownership tests (244 total). Frontend: no token in localStorage, staff layout redirects guests to `/entrar?from=`, 401 on a staff call sends to login, kiosk/shop on public paths. `/shop` customer order create moved to `/api/v1/public/orders`.
  - _R4, R1.5, R3.3_

- [x] 8. Jobs and scheduler
  - Migration: `job`, `job_run`, `job_item`.
  - `app/jobs/`: handler base, registry, runner (retries with backoff, concurrency limit), scheduler loop in the lifespan, startup interrupt-and-resume, `HostThrottle`.
  - Endpoints: list jobs and runs, run now (owner), alerts, retry failed items, dismiss alert.
  - Replace `price_sync_loop` with a `price_sync` handler (one item per game, every 6 h); remove the in-memory status dict and point `/prices/sync-status` at the job tables.
  - Frontend: job alert banner on the dashboard.
  - Tests with a fake handler and frozen clock: daily and interval scheduling, no overlapping runs, retry then fail, interrupted run resumes only unfinished items, alert lists failed keys, retry-failed run contains only those keys.
  - Notes: built ahead of tasks 4–7 because E4 task 6 needs it. Items run sequentially (no concurrency option yet). `HostThrottle` is deferred to E7; the TCGCSV client paces itself. A job that never ran counts its first interval from registration, so a fresh install doesn't start the 500 MB Scryfall download at boot. The legacy `price_sync` skips games whose catalog comes from TCGCSV and is not resumed after a restart. Endpoints are open until task 7.
  - _R6_

- [x] 9. Pokémon import fix
  - Adapter: API key header, pagination, backoff via `HostThrottle`.
  - `pokemon_catalog_sync` resumable job, one item per set; rebuild search index at the end.
  - Run it against the real API on the local DB and record the card count in the task notes.
  - Tests: adapter against recorded HTTP fixtures (pagination, 429 retry); job resumes after a failed set.
  - _R10_
  - Replaced 2026-12-30 by D13: Pokémon's catalog comes from TCGCSV (category 3) instead of pokemontcg.io. Migration d4e5f6a7b800 sets `catalog_source = tcgcsv` and drops the adapter's empty sets; `tcgcsv_apply` strips " - 007/165" from names, maps Reverse Holofoil to a new `reverse` finish (SKUs, labels, POS), stores HP/stage/attacks in `metadata.ext`; code reader looks up "007/165". First full download on the live store 2026-12-30 (run 116, 222 groups, no failures): 30,132 cards, 3,016 sealed products, 47,205 prices; search finds them (e.g. Squirtle) with TCGCSV prices.

- [x] 10. Deployment documentation
  - README: single-worker requirement, required environment variables, first-owner CLI, Cloudflare Tunnel forwarding the whole app on one host, store devices on the local address, (superseded: hosted static frontend and CORS.
  - `docker-compose.yml`: pass the new env vars; pin one uvicorn worker.
  - _R4.6_
  - Notes (2026-12-29): `docs/DEPLOYMENT.md` (server, production `.env`, owner CLI, Squarespace → Cloudflare DNS, tunnel as the `cloudflared` Compose profile with `TUNNEL_TOKEN`, Brevo domain, updates, backups, recovery, go-live checklist). Backend pinned to `--workers 1`; API port bound to 127.0.0.1; session cookie `Secure` only when the visit is HTTPS (direct or `X-Forwarded-Proto` from Cloudflare) so store devices can log in on `http://<server-ip>` offline.

## Order and dependencies

1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10. Task 8 only needs 1–2 and could move earlier. Task 9 needs 8; task 7 needs 6.
