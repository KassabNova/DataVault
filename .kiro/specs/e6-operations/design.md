# E6 Remaining Staff UI and Operations — Design

Implements `requirements.md`.

## Orders (R1)

- `order.status` becomes an enum with an allowed-transition table in `app/services/orders.py`:

  | From | To |
  |---|---|
  | pending | confirmed, cancelled |
  | confirmed | ready, cancelled |
  | ready | picked_up (only through a POS sale), cancelled |

- `order_status_change(order_id, from, to, staff_user_id, at, note)` keeps the history; emails use templates `order_confirmed`, `order_ready`, `order_cancelled`.
- Pick list: lines with SKU, quantity and, from E5, `sku_location` rows; a `picked` flag per line stored on `order_line`.
- "Entregar" opens the POS with the order loaded (`/sales?order=<id>`): the cart is the order's lines at the order's prices, the customer is preselected, and completing the sale turns the reservation into a sale (E1 inventory service `order_pickup`).
- Overdue: `pickup_date + order_overdue_days < today` and status in (`confirmed`, `ready`).

## Buylist (R2)

**Offer calculation** (`app/buylist/offers.py`, integer cents, reusing E1 rounding):

```
market_mxn = effective price (E4) for card + finish, in MXN
offer = market_mxn × rule.buy_multiplier (pricing rule match, default 0.55)
              × condition_multiplier[condition]
rounded down to the buylist rounding step (default $1)
credit_offer_total = round(cash_offer_total × credit_bonus_bp / 10000)
```

`buylist_exclusion(game_id | card_id, reason)` gives a $0 offer with the reason. Language multipliers (non-English) are a setting per game, default 100 %.

**Data model**

- `trade_in` (E1/E2 shape): add `status` (`draft` \| `accepted` \| `cancelled`), `cash_offer_cents`, `credit_offer_cents`, `final_cents`, `payout_method`, `customer_id`, `staff_user_id`, `accepted_at`.
- `trade_in_item`: `card_id`, `condition`, `language`, `finish`, `quantity`, `market_cents`, `offer_cents` (per unit, editable), `sku_id` (set on accept), `flagged`.

Drafts are saved as the staff works, so a long pile survives a reload. Accepting runs one transaction: payout (ledger `trade_in` credit or shift cash-out), inventory `receive` per line with `unit_cost = offer` (credit payouts use the cash offer as cost, so margins aren't distorted by the bonus), status `accepted`.

**UI** (`/buylist`): left, card search (and "scan" when E5 exists); middle, lines with condition/finish selectors, market, offer, flag; right, customer, totals (cash vs credit), payout choice, accept. Keyboard flow like the POS.

## CSV import (R3)

`app/imports/csv_inventory.py`:

1. Detect the format from the header row:

   | Format | Key columns |
   |---|---|
   | ManaBox | `Name, Set code, Collector number, Foil, Quantity, Condition, Language, Purchase price` |
   | TCGplayer | `Product Line, Set Name, Product Name, Number, Condition, Printing, Quantity, TCG Marketplace Price` |
   | Moxfield | `Count, Name, Edition, Condition, Language, Foil, Collector Number` |
   | Delver Lens | `Name, Edition, Collector's number, Foil, Quantity, Condition, Language` |
   | Store template | `game, set, number, name, condition, language, finish, quantity, price, cost` |

2. Normalize conditions (`Near Mint`, `NM`, `M` → NM; `Lightly Played`, `LP`, `SP`, `EX` → LP; …), finishes, languages.
3. Match: (game, set code/name, collector number) first; then (game, set, name); then name only (ambiguous → candidates). TCGplayer rows with a product ID match by `tcgplayer_id`.
4. Preview stored as `import_batch(id, filename, format, rows JSON, status)` with per-row `match`, `candidates`, `error`; staff resolve ambiguous rows; confirm applies all matched rows in one transaction with inventory movements `reason = import`, `ref = import_batch`.

## Stock count (R4)

`stock_count(id, scope JSON, status, started_by, closed_by, started_at, closed_at)` and `stock_count_line(count_id, sku_id, expected_qty, counted_qty, counted_by, counted_at)`. `expected_qty` is captured when the line is first counted (not when the count starts), and closing recomputes differences against the live quantity minus sales made during the count, so selling during a count doesn't create false differences. Closing calls the inventory service with `adjust_count` per line with a difference.

## Backups (R5)

Job `nightly_backup` (E0 job, daily 10:00 UTC = 04:00 CDMX), items: `database`, `images`, `tcgcsv_archive`, `rclone` (optional).

```
$TCG_BACKUP_DIR/
  db/daily/store-YYYYMMDD.db.gz
  db/weekly/…   db/monthly/…          # hard links / copies selected by retention
  images/originals/…                  # mirror of $TCG_DATA_DIR/images/originals, append-only
  tcgcsv/archive/…                    # append-only
  manifest-YYYYMMDD.tsv               # what was copied
  LAST_BACKUP.json                    # status, sizes, durations, integrity result
```

- Database: `backup_database()` (E0) into a temp file → `PRAGMA integrity_check` on the copy → gzip → atomic rename. Retention: keep 14 daily; promote the Sunday copy to weekly (8) and the first of the month to monthly (12).
- Files: walk the E7 manifest and the archive folder; copy files missing in the backup (compare size and, for E7, sha256 in the file name). Never delete from the backup.
- `TCG_BACKUP_DIR` must be a mounted directory (`os.path.ismount` on it or a parent mount point other than `/`) on a different device than `TCG_DATA_DIR` (`os.stat().st_dev`); otherwise the job fails with an alert rather than filling the main disk. A `.tcg-backup-disk` marker file written at setup guards against the folder existing while the disk isn't mounted.
- Restore (`scripts/restore_db.py <backup>`): stop the app, back up the current DB, decompress, integrity check, replace, `alembic upgrade head`, start. CI test: create DB → backup → corrupt original → restore → data matches.
- Off-site: if `TCG_RCLONE_REMOTE` is set, run `rclone copy $TCG_BACKUP_DIR <remote>` as the last item; failure only alerts.

## Auto-start (R6)

`deploy/tcg-store.service`:

```ini
[Unit]
Description=TCG Store (docker compose)
After=docker.service network-online.target
Requires=docker.service
[Service]
WorkingDirectory=/opt/tcg-store
ExecStart=/usr/bin/docker compose up --remove-orphans
ExecStop=/usr/bin/docker compose down
Restart=always
RestartSec=10
[Install]
WantedBy=multi-user.target
```

Plus the Cloudflare Tunnel connector as its own service (`cloudflared service install`). `deploy/update.sh`: record current image IDs, `git pull`, `docker compose build`, `docker compose up -d` (migrations run with their own backup), poll `/health` for 60 s, and on failure restore the previous images and print the restore command for the pre-migration backup.

## Health and system page (R7, R8)

- `/health`: `SELECT 1` on the DB; 503 otherwise.
- `GET /api/v1/system/status` (staff): version from `GIT_COMMIT` build arg, DB file size, `shutil.disk_usage` for data and backup dirs, `LAST_BACKUP.json`, job last runs (E0), TCGCSV data date (E4), mirror counts (E7), open alerts count.
- `GET /api/v1/audit-log?staff=&entity=&from=&to=` (owner) with pagination; page under Settings → Actividad.

## Testing

| Level | What |
|---|---|
| Unit | Order transitions; offer math (rules, condition, rounding, exclusions, credit bonus); CSV format detection and normalization for each sample export; count difference with sales during the count; backup retention selection |
| Integration | Order pickup through the POS; cancel releases; trade-in accept for cash and for credit (stock, ledger, shift); import preview → resolve → confirm; count close adjusts stock; backup job creates a verified copy and copies only new files; restore test; same-device warning |
| Manual | systemd unit on the store server survives a reboot; update script rollback |

## Resolved questions (2026-12-12)

1. **Credit bonus:** 130 % default, editable on the Settings page (`buylist_credit_bonus_pct`, already added). Staff can still change a trade-in total at the counter.
2. **Backup disk:** a dedicated SATA HDD in the store server, mounted (e.g. `/mnt/backup`, `ext4`, by UUID in `/etc/fstab` with `nofail`) and passed as `TCG_BACKUP_DIR`. The job checks it is mounted and on a different device than `TCG_DATA_DIR`; if it isn't, the backup fails with an alert instead of writing to the main disk. The README gets the mount steps.

## Open questions

1. **Off-site copy:** do you want one (e.g. Google Drive or Backblaze via rclone), or local only?
