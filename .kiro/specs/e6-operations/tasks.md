# E6 Remaining Staff UI and Operations — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`. Tasks 7–9 only need E0 and can be done early; the rest need E1 and E2.

- [x] 1. Orders service and API (done in E1 task 10)
  - Status enum and transitions, status history, emails, overdue query, pick flags, pickup through the POS.
  - _R1.2, R1.4–R1.6_

- [x] 2. Orders page (done in E1 task 10)
  - Tabs by status, sidebar badge, detail with pick list, "Entregar" opening the POS with the order.
  - _R1.1, R1.3_

- [x] 3. Buylist offers and trade-in API
  - Offer math with condition and language multipliers, exclusions, credit bonus; draft trade-ins; accept in one transaction (payout + receive into SKUs); flags; trade-in receipt.
  - _R2_
  - Notes (2026-12-29): `app/buylist/offers.py` (market × rule buy % (default 55 %) × condition % × non-English %, rounded down to $1; credit = cash × 130 %), `services/trade_ins.py`, migration d4f1b2c3e700 (draft/accepted/cancelled, offers, flags, `buylist_exclusion`). Drafts autosave (POST/PUT `/trade-ins`); accept pays cash out of the open shift (cash movement "Compra de cartas #id") or by transfer with a reference; flagged lines (offer ≥ $200) need `flags_checked`; changed totals scale unit costs; stock comes in with reason `trade_in` at weighted cost (fixed: inventory now averages cost for trade_in/import/intake, not only receive). **Store credit is refused until E2.** Exclusions per game or card (owner). Receipt `/trade-ins/{id}/receipt`. Settings → Compras: condition %, default buy %, non-English %, rounding, flag threshold.

- [x] 4. Buylist page
  - Search, lines, totals cash vs credit, customer, accept; keyboard flow.
  - _R2.1, R2.4_
  - Notes (2026-12-29): `pages/buylist/` at /buylist: search + Enter adds (same card merges), per-line condition/finish/language/qty/offer with "sugerida" reset, market column, flags, $0 exclusions, totals cash vs credit, seller name/notes, pay dialog (cash/transfer, editable total, flag check), printable seller receipt with signature line, history. Draft survives a reload. No exclusions UI yet (API only). Seller is a name field until E2 customers.

- [x] 5. CSV import
  - Format detection (ManaBox, TCGplayer, Moxfield, Delver Lens, store template), normalization, matching, preview batch, resolve, confirm, skipped-rows CSV; sealed by barcode. Sample files of each format as fixtures.
  - _R3_
  - Notes (2026-12-29): `app/imports/csv_inventory.py` (header detection, condition/finish/language normalization; match by TCGplayer id, then set code/name + number (also `001/298` style), then name in set, then name; ambiguous rows carry candidates). `import_batch` (migration e5a2c3d4f800). API `/imports` upload → preview → PATCH row (pick card, skip, qty) → confirm in one transaction (reason `import`, weighted cost) → `skipped.csv`; templates for cards and for sealed by barcode. USD purchase prices from apps are ignored; only the store template's MXN price/cost is used; new SKUs get the suggested price. Fixtures for all six formats. Page /inventory/import.

- [x] 6. Stock count
  - Count model, scopes, scan/enter counts, differences net of sales, close with adjustments, continue across reloads and staff.
  - _R4_
  - Notes (2026-12-29): `stock_count`/`stock_count_line`; scope by category, game, card set (E5 locations later). Expected qty captured when a line is counted, so sales during the count aren't false losses; a typed count re-captures it, scans add 1. Close adjusts with `adjust_count` ("Conteo #id"), optional zero for uncounted; count survives reloads and other staff. Page /inventory/counts.

- [x] 7. Nightly backup and restore
  - `nightly_backup` job (database with integrity check and retention, images and archives append-only, optional rclone), `LAST_BACKUP.json`, alerts, same-device warning; `scripts/restore_db.py`; CI restore test; README restore steps.
  - _R5_
  - Notes (2026-12-29): `app/backup.py` (target checks: configured, exists, `.tcg-backup-disk` marker, different device, mounted; online backup → integrity_check → gzip → atomic rename; 14/8/12 retention; append-only mirror with manifest; optional rclone; restore with safety copy). Job `nightly_backup` daily 10:00 UTC (items database, tcgcsv_archive, images, rclone), `LAST_BACKUP.json`. Alerts: failed/partial runs plus a 36 h "no good backup" alert even if the job never ran. `scripts/restore_db.py` (--list, --yes, migrates after). Retention in Settings → Respaldos. Compose mounts `TCG_BACKUP_HOST_DIR` at /backup. Restore round-trip test runs in CI with the suite. Docker on the 262 MB DB: backup 10.7 s, 59 MB gzipped; the same-disk check refused the dev volume as expected.

- [x] 8. Auto-start and update scripts
  - `deploy/tcg-store.service`, Cloudflare Tunnel notes, `deploy/update.sh` with health check and rollback; README.
  - _R6_
  - Notes (2026-12-29): `deploy/tcg-store.service` + `deploy/install-service.sh` (fills the repo path, enables at boot; tunnel via `COMPOSE_PROFILES=tunnel`). `deploy/update.sh`: clean-tree guard, DB backup + alembic revision, rollback tags from the running containers, pull --ff-only, build with `GIT_COMMIT`, wait for `/health` to report the new commit, else restore images (and the DB if the revision changed). `/health` now does `SELECT 1`, returns 503 on failure and the commit; compose healthcheck. Verified on the dev Docker: a normal update, and `--simulate-failure` rolled back to the previous image (found and fixed: `docker compose images -q <svc>` ignores the service in Compose 2.29, so images are read from the running containers). Not verified here: a reboot with the unit (no sudo on this machine), and the DB-restore branch of the rollback end to end (restore itself is tested).

- [x] 9. System page and audit log viewer
  - `/health` DB check, system status API and page, audit log API and page.
  - _R7, R8_
  - Notes (2026-12-29): `/health` (task 8). `GET /api/v1/system/status` (staff): version, DB size/revision/SQLite, free space on data and backup disks, backup disk check + LAST_BACKUP.json + 36 h overdue, every job's last run, unacknowledged failed items, TCGCSV data date per enabled game; image mirror is null until E7. `GET /api/v1/admin/audit-log` (owner): filters staff, entity, action, store-local date range, text; pagination. Pages /system (all staff, refreshes every 30 s, green/amber/red cards; disk warns under 20 GB free, alarm under 5 GB) and /activity (owner).

## Order

7 → 8 → 9 can run any time after E0. Then 1 → 2 → 3 → 4 → 5 → 6.
