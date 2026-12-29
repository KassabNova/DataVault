# E0 Foundation — Requirements

## Introduction

E0 prepares the codebase for the later epics. It adds staff and customer accounts with roles, protects staff routes so the app can be public-facing (D7), stores money as integer cents (D2), adds a persistent job scheduler that the price sync (E4) and image mirror (E7) run on, adds a settings store, adds a test harness, and fixes Pokémon card import.

E0 does not introduce the SKU table (E1), store credit or points (E2), or the TCGCSV sync (E4).

Decisions referenced: D2, D5, D7 in `../DECISIONS.md`.

## Glossary

- **Staff account:** a store employee login with role `owner` or `employee`.
- **Customer account:** a shop customer login.
- **Login method:** a way to authenticate an account, e.g. `password` now, `google` later.
- **Set-password link:** a single-use, expiring link emailed to an account so its holder can set a password.
- **Public route:** an API route reachable from the internet (shop browsing, customer auth, customer orders).
- **Staff route:** every other API route.
- **Job:** a named unit of background work (e.g. `price_sync`). A **job run** is one execution; a **job item** is one tracked unit inside a run (e.g. one file).

## Requirements

### R1. Staff accounts and roles

**User story:** As the owner, I want each employee to log in with their own account, so that staff actions are protected and attributable.

1. WHEN the app starts with no staff accounts, THE system SHALL let the operator create the first owner account through a CLI command, and SHALL NOT expose any unauthenticated way to create staff accounts over the API.
2. WHEN an owner creates a staff account, THE system SHALL require name, email and role (`owner` or `employee`), and SHALL email a set-password link to that address.
3. WHEN a staff member logs in with a valid email and password, THE system SHALL issue a session token that identifies the account and its role.
4. IF a staff account is deactivated, THEN THE system SHALL reject its login and its existing tokens.
5. WHEN an employee calls an owner-only route (staff management, settings, game enable/disable), THE system SHALL respond 403.
6. WHEN any staff route changes data, THE system SHALL record the acting staff account in the audit log instead of the fixed string `staff`.

### R2. Customer accounts

**User story:** As a customer, I want to create my own account or have staff create one for me, so that I can order online and (later) collect points and credit.

1. WHEN a customer registers with name, email and password, THE system SHALL create the account and a `password` login method, and SHALL store an explicit marketing opt-in flag defaulting to false.
2. WHEN staff create a customer account with name and email (phone optional), THE system SHALL create the account without a usable password and SHALL email a set-password link.
3. WHEN a customer opens a valid set-password link and submits a new password, THE system SHALL set the password, mark the link used, and log the customer in.
4. IF a set-password link is expired (older than 48 hours), already used, or superseded by a newer link, THEN THE system SHALL reject it and allow staff or the customer to request a new one.
5. WHEN a customer requests a password reset for a registered email, THE system SHALL email a set-password link; WHEN the email is not registered, THE system SHALL return the same response so account existence is not revealed.
6. Existing `customer` rows are test data and are deleted at the E1 switch-over (owner decision 2026-12-12); no password migration is needed. If the accounts task runs first, it SHALL still move any `hashed_password` into a `login_method` row so nothing breaks in between.
7. THE account model SHALL allow adding a `google` login method later without changing the customer or staff tables.

### R3. Passwords and sessions

1. THE system SHALL hash passwords with bcrypt and SHALL require at least 10 characters.
2. THE token signing secret SHALL come from configuration (`TCG_SECRET_KEY`); IF it is unset or equals the old hardcoded default, THEN the app SHALL refuse to start outside development mode.
3. Staff and customer tokens SHALL be distinguishable, and a customer token SHALL NOT authorize any staff route.
4. Staff tokens SHALL expire after 12 hours; customer tokens after 30 days.
5. (Deferred 2026-12-29, owner decision: no two-step login for now.) THE account model SHALL leave room for a TOTP login method later.
6. ONE login endpoint SHALL serve staff and customers: it checks staff accounts first, then customers, and returns the role with the token (E8 R3).
7. WHEN Google sign-in is added later, an account SHALL be able to have both a `password` and a `google` login method; a Google login SHALL match an existing account only by a verified Google email, and staff accounts SHALL only be matched when the owner has allowed Google for staff.

### R4. Route protection for public exposure

**User story:** As the owner, I want only the shop and customer pages reachable from the internet, so that exposing the domain doesn't expose inventory, sales or settings.

1. THE system SHALL classify every API route as public or staff, and every staff route SHALL require a valid staff token.
2. Public routes SHALL be limited to: health, shop browsing, events, ludoteca, login/reset/set-password, customer `me`, and the customer's own orders. Owner-only routes SHALL live under `/api/v1/admin/`.
3. A test SHALL fail if any registered route is not classified, so new routes can't be added unprotected by accident.
4. WHEN more than 5 failed logins come from one IP or for one email within 15 minutes, THE system SHALL respond 429 for that IP or email until the window passes.
5. CORS allowed origins SHALL come from configuration (the frontend and API are served from the same host by default).
6. THE deployment documentation SHALL describe exposing the whole app through the Cloudflare Tunnel, store devices using the local address, and that protection comes from role checks, two-step login for the owner and rate limiting (D8).
7. Every staff login, failed login and sensitive action SHALL be recorded in the audit log with the staff user and the client IP (from `CF-Connecting-IP` when tunnelled).

### R5. Money in integer cents

**User story:** As the owner, I want totals to be exact, so that POS and reports never drift by a centavo.

1. THE system SHALL store every money column of inventory, products, sales, orders, trade-ins and tournaments as integer cents.
2. THE migration SHALL convert existing values by rounding to the nearest cent, and SHALL be tested on a copy of the real database.
3. THE API SHALL send and accept money as integer cents in fields named `*_cents`.
4. THE frontend SHALL format cents for display in MXN through one shared helper.
5. Market price records (`price_record`) are out of scope; E4 replaces them.

### R6. Background jobs and scheduler

**User story:** As the owner, I want background syncs to run on a schedule, survive restarts and tell me exactly what failed.

1. THE system SHALL persist jobs, job runs and job items in the database, including status, start and end time, counts and error messages.
2. A job SHALL be schedulable at a daily UTC time or a fixed interval, and SHALL be startable manually by an owner.
3. THE scheduler SHALL NOT start a run of a job while another run of the same job is in progress.
4. IF the app restarts while a run is in progress, THEN on startup the run SHALL be marked `interrupted`, and a resumable job SHALL continue with only the items not yet completed.
5. WHEN a job item fails, THE system SHALL retry it with exponential backoff up to a configured attempt limit, and SHALL then mark it `failed` with its last error.
6. WHEN a run finishes with failed items, THE system SHALL show a staff dashboard alert naming the job and the failed items, with an action to retry only those items.
7. THE existing in-memory price sync loop SHALL be replaced by a scheduled job using this mechanism, keeping its current behavior until E4 changes it.

### R7. Settings store

1. THE system SHALL store business settings (e.g. currency, USD→MXN rate, binder thresholds, cash bonus rate) in a typed settings table, each with a default value.
2. WHEN an owner changes a setting, THE system SHALL validate its type and range and record the change in the audit log.
3. Secrets (signing key, email credentials, API keys) SHALL stay in environment configuration and SHALL NOT be stored in or returned by the settings API.

### R8. Email sending

1. THE system SHALL send email through one interface with an SMTP backend and a development backend that writes messages to a local folder.
2. Set-password and reset emails SHALL be sent in the account's locale (ES default, EN).
3. IF sending fails, THEN THE system SHALL record the failure, and staff SHALL be able to resend the link from the account page.

### R9. Test harness

1. THE backend SHALL have a pytest suite that runs against a temporary SQLite database with FTS5, created from the Alembic migrations.
2. Tests SHALL cover R1–R8 acceptance criteria.
3. A GitHub Actions workflow SHALL run the backend tests and the frontend build on every push.

### R10. Pokémon card import

1. WHEN Pokémon sync runs, THE system SHALL import the full English card list and sets.
2. THE adapter SHALL send the pokemontcg.io API key from configuration when set, page through results, and retry rate-limited or failed requests with backoff.
3. THE Pokémon sync SHALL run as a resumable job (R6), so a failure resumes from the last completed page.
4. AFTER a successful sync, Pokémon cards SHALL be searchable in the catalog.

### R11. Database reliability

1. THE SQLite database SHALL run in WAL mode with a busy timeout, so background jobs and API requests don't fail with "database is locked".
2. THE migration tooling SHALL create a backup copy of the database file before applying any migration.

## Out of scope

SKU table and POS changes (E1); store credit, points and marketing emails (E2); TCGCSV sync and the game enable page (E4); image mirror (E7); Google sign-in; production backup automation (E6).
