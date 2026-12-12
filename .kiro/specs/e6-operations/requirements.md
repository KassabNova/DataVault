# E6 Remaining Staff UI and Operations — Requirements

## Introduction

E6 finishes the staff side and makes the store server safe to run unattended: the online orders page, the full buylist and trade-in screen, CSV inventory import, stock counts, nightly backups to a second disk, auto-start on boot, and a health page. Pages that earlier epics already cover (Settings, Products, Customers, Tournaments) are not repeated here.

Decisions referenced: D1, D4, D5, D7 in `../DECISIONS.md`.

## Dependencies

| Needs | From |
|---|---|
| SKUs, inventory service, orders on SKUs, POS | E1 |
| Customers, credit ledger, trade-in credit | E2 |
| Effective prices, pricing rules | E4 |
| Jobs, settings, staff auth, backups before migrations | E0 |
| Image manifest for backups | E7 |

## Current state (verified 2026-12-12)

- `/orders` and `/buylist` are placeholder pages ("En construcción").
- Buylist API: `GET /buylist/quote/{card_id}` (store buy price × condition multiplier), `POST /trade-ins`, `GET /trade-ins`. One trade-in recorded.
- Order API: create (customer), list, my orders, get, `PATCH /{id}/status` with free-text status.
- No CSV inventory import (`POST /cards/import` is a Riftbound catalog import, now unused).
- Backups: `scripts/backup_db.py` (manual) and automatic copies before migrations (E0 task 2). Nothing scheduled, nothing off the main disk.
- Docker Compose with `restart: unless-stopped`; no host service that starts Docker on boot is documented.

## Requirements

### R1. Online orders page

1. Staff SHALL see online orders in tabs by status (`pending`, `confirmed`, `ready`, `picked_up`, `cancelled`) with customer, pickup date, items and total, newest first, with a count badge in the sidebar for `pending`.
2. Staff SHALL move an order through `pending → confirmed → ready → picked_up`, or cancel it from any status before pickup; invalid transitions SHALL be refused.
3. THE order detail SHALL show a pick list: each line with where the copies are (E5 locations when available) and a checkbox per line.
4. Marking an order `picked_up` SHALL open the POS with the order's lines, completing a sale linked to the order (E1 R12.1); cancelling SHALL release the reservation (E1 R12.2).
5. Status changes SHALL email the customer (`confirmed`, `ready`, `cancelled`) through the E0 sender.
6. Orders not picked up by a setting (default 3 days after the pickup date) SHALL be listed as overdue.

### R2. Buylist and trade-ins

**User story:** As staff, I want to price a pile of cards a customer brings in, agree a total, pay cash or store credit, and have the cards go into stock.

1. Staff SHALL build a trade-in by searching cards (or scanning them through E5 when available), choosing condition, language, finish and quantity per line.
2. Each line SHALL show the market price (E4 effective price) and the store's offer: market × the buy multiplier of the matching pricing rule × a condition multiplier (defaults NM 100 %, LP 85 %, MP 70 %, HP 50 %, DMG 25 %, settings).
3. THE trade-in SHALL show two totals: cash offer and store-credit offer, where the credit offer is the cash offer × a credit bonus (default 130 %, setting; D4 says the bonus is decided at the counter, so staff MAY change the total).
4. Staff SHALL edit any line offer and the final total before accepting.
5. Accepting a trade-in SHALL, in one transaction: pay cash (shift cash-out, E1 R9.2) or post store credit (E2), add each line to stock as a single SKU with the offer as unit cost (E1 receive), and record the trade-in with customer, staff and lines.
6. Cards over a setting (default $200 MXN offer) SHALL be flagged for the staff to check authenticity and condition before accepting.
7. A trade-in SHALL be printable as a receipt for the customer.
8. Staff SHALL mark cards "not buying" (setting per game or per card) so they show $0 offer with a reason.

### R3. CSV inventory import

1. Staff SHALL upload a CSV of singles with columns for game, set, collector number or card name, condition, language, finish, quantity, price (optional) and cost (optional); common exports (ManaBox, TCGplayer, Moxfield, Delver Lens) SHALL be recognized by their headers.
2. THE import SHALL show a preview: each row matched to a card, ambiguous rows with candidates to pick, and unmatched rows, before anything changes.
3. Confirming SHALL add the matched rows to stock through the inventory service (one movement per row, reason `import`), in one transaction, and download a CSV of rows that were skipped.
4. Sealed and other SKUs SHALL be importable by barcode or SKU code with quantity and cost.

### R4. Stock count

1. Staff SHALL start a count for a scope (a category, a game, a set, or an E5 location), enter or scan the counted quantity per SKU, and see differences against the system.
2. Closing a count SHALL adjust stock to the counted quantities through the inventory service (reason `adjust_count`), after confirmation, and keep the count with its differences for later review.
3. SKUs not counted in the scope SHALL be listed and left unchanged unless staff mark them as zero.
4. A count SHALL survive page reloads and can be continued by another staff member.

### R5. Nightly backups

1. A scheduled job SHALL back up the database every night (default 04:00 local) with SQLite's online backup API, compress it, and write it to a backup folder that can be on another disk (`TCG_BACKUP_DIR`).
2. THE same job SHALL copy new image originals (E7) and TCGCSV archive zips to the backup folder, adding only new files, using the E7 manifest.
3. Retention SHALL keep the last 14 daily, 8 weekly and 12 monthly database backups (settings).
4. Each backup SHALL be verified (open the copy and run `PRAGMA integrity_check`), and a failed or missing backup SHALL raise a dashboard alert.
5. THE README SHALL document restoring from a backup, step by step, and the restore SHALL be tested in CI on a small database.
6. An optional off-site copy SHALL be supported by running `rclone` to a configured remote after the local backup (off by default).

### R6. Auto-start and updates

1. THE deployment SHALL start automatically when the server boots and restart after crashes: a documented `systemd` unit that runs `docker compose up` (and the Cloudflare Tunnel connector), with logs in the journal.
2. An update procedure SHALL be documented: pull, build, run migrations (which back up first), restart, check health, and roll back to the previous image and backup if the check fails.

### R7. Health page

1. Staff SHALL see a System page with: app version (git commit), database size, free disk space for data and backup folders, last backup and its result, last run of each job, TCGCSV data date, image mirror progress, and the number of failed items.
2. `/health` SHALL return 200 only when the database is reachable, and a detailed check SHALL be available to staff.

### R8. Activity log viewer

1. Owners SHALL browse the audit log (who changed what and when) with filters by staff, entity type and date.

## Out of scope

Multi-store sync, cloud hosting, marketplace listing sync (CardMarket, TCGplayer seller tools), purchase orders to distributors, payroll/time clock, automatic buylist publishing online.
