# E4 Pricing, Catalog Sync and Game Support — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`.

**Part A (tasks 1–5): Riftbound end to end, run by hand.** Needs only E0 tasks 1–2, plus `app/money.py` from E0 task 4 (task 1 here can add it if task 4 hasn't run yet). Ends with Riftbound singles, sealed and prices visible in the UI.
**Part B (tasks 6–11):** scheduling, game page, MTG and other games, cleanup. Needs E0 tasks 3, 7 and 8.
**Part C (task 12):** repricing. Needs E1.

## Part A: Riftbound first

- [x] 1. Schema
  - Migration: `game` columns and seeded categories/sources; `card_set` and `card` columns; `catalog_product`, `current_price`, `tcgcsv_file`; backfill `card.tcgplayer_id` from `external_ids.tcg_product_id` for Riftbound.
  - Tests: migration on a fresh DB and on a copy shape with Riftbound rows; backfill count.
  - Notes: on a copy of the real DB, 1,198 of 1,198 Riftbound cards got `tcgplayer_id`. 96 existing Riftbound "cards" are really sealed products (e.g. "Origins - Booster Display") imported by the old adapter; none are in inventory. Task 3 delists them as cards and task 4 creates them as catalog products.
  - _R4.1, R4.5, R6.2_

- [x] 2. TCGCSV client, file store and archive
  - `app/tcgcsv/client.py` (User-Agent, timeouts, `last-updated.txt`), CSV validation (header, row ratio), tmp → `current/` rename, daily zip rotation, `tcgcsv_file` state.
  - `python -m scripts.tcgcsv_sync --game riftbound` runs plan + all files sequentially with pacing (no scheduler yet).
  - Commit the 2026-12-11 Riftbound files as test fixtures.
  - Tests: validation rejects bad header and truncated file; rotation zips the previous day only once; skipped when `last-updated` is unchanged.
  - _R2.1–R2.3, R2.7, R3_

- [x] 3. Riftbound catalog import
  - Apply step for `catalog_source = tcgcsv`: set matching by product IDs, new sets, card upsert by `tcgplayer_id`, ID generation, `delisted_at`, FTS update; disable the old Riftbound adapter sync.
  - Orphan remap of the 3 inventory items.
  - Run on a copy of the real DB; record set and card counts (expected ≈ 16 sets, ≈ 1,812 cards) in the task notes.
  - Tests: existing IDs unchanged; new IDs follow the rule and handle collisions; renamed product updates the card; disappeared product delisted.
  - Notes (copy of the real DB, 2026-12-11 files): 16 sets (7 new: Radiance, Legacy, Secret Garden, T1 2025, K/DA, Gift of the Rift, Riftbound Bundles), 665 cards added, 1,149 updated, 1,814 live Riftbound cards, 49 old sealed-as-card rows delisted, 3 orphan inventory items remapped (`riftbound:ogn:160` → `riftbound:origins:160/298` etc.), 0 unmatched. Re-run without `--force`: 1 request, skipped. Forced same-day re-run: no changes.
  - _R6_

- [x] 4. Prices and sealed catalog
  - Price upsert with `prev_*` and finish mapping; sealed rows to `catalog_product` with Riftbound classification rules and overrides; failed group → stale.
  - `app/pricing/effective.py` and `v_effective_price`; `usd_to_mxn` from the setting (or config until E0 task 3).
  - Tests: two-day sequence moves values to `prev_*`; foil and normal kept apart; stale on failure; effective price fallbacks (market → mid → none); classification of all 88 Riftbound sealed rows (unclassified listed).
  - Notes: 2,509 price rows (1,640 foil, 784 normal, 85 sealed). Sealed types: box 16, bundle 17, case 12, deck 13, event kit 10, pack 16, other 1 (Bulk Runes), 0 unclassified. Applying one file uses a fixed number of bulk queries; the full Riftbound run takes ~1 s locally.
  - _R4.2, R4.3, R5.1, R5.2, R7_

- [x] 5. Riftbound in the UI
  - Card search and catalog return effective normal/foil prices in MXN with change; card prices endpoint; Sealed tab (staff) with type and set filters; kiosk and shop show the new prices.
  - Check by hand on the dev stack with the real DB copy; note anything that looks wrong.
  - Notes: endpoints `/sets`, `/cards/browse` (by set, sorted by price/number/name), `/cards/{id}/prices` (8 values per finish in MXN), `/catalog-products` and `/catalog-products/types`; card search returns effective prices and hides delisted cards; `/prices/lookup` (kiosk, store sell/buy) uses the effective price. Catalog page: Riftbound default, set and sort selectors, Normal/Foil price on tiles, price table in the detail, Sealed tab. Shop listings still use stock prices (E1). Applied to the real `store.db` and the Docker volume from tcgcsv.com on 2026-12-12 (data of 2026-12-11). Waiting on the owner's visual check.
  - _R10, R7.3_

## Part B: scheduling, game page, other games

- [x] 6. Scheduled sync job
  - `tcgcsv_sync` as an E0 resumable handler: one item per file, pacing over the window, concurrency setting, 24 h request budget, retries, stale marking, partial-run alert with "retry these", freshness alert; replaces the manual script loop (script stays as `run-job`).
  - Tests: pacing; budget stop; resume after interruption; retry-failed run contains only failed files.
  - Notes: `tcgcsv_sync` job, daily 21:00 UTC, one item per group file, 5 attempts with backoff; games from the `tcgcsv_sync_games` setting (default `riftbound`) until the game page (task 7); window from `tcgcsv_sync_window_minutes` (default 60). Delisting only runs at the end of a complete run in one process (not on retry/resume runs). Dashboard banner lists failed files with URL, HTTP status and error, with "Reintentar fallidos"; Settings page shows both jobs with "Ejecutar ahora" / "Forzar". Live check in Docker: manual run skipped with 1 request (TCGCSV still on 2026-12-11 data).
  - _R2.4–R2.6, R2.8_

- [x] 7. Game support page
  - Enable (full download run) / disable (hide, stop syncs, keep data); admin list with counts, last sync, failures, unclassified and unmatched links, archive size; public games list returns enabled games only.
  - Tests: disabled game hidden from search, shop and POS; enabling queues a run; owner-only.
  - Notes: Settings → Juegos table (sources, sets, cards, priced cards, sealed, last sync and data date, failed files, unclassified sealed, unmatched singles, archive size) with Activar/Desactivar. Enable starts a forced `tcgcsv_sync` for that game (or is picked up by the next run if one is running). Disabled games are hidden from `/games`, card search (all paths incl. FTS), sets/browse/sealed, shop, and the game chips in catalog, POS, add-card, scanner, intake and tournaments; inventory of a disabled game stays visible. The daily job now syncs every enabled game with a TCGCSV category, Riftbound first; the interim `tcgcsv_sync_games` setting is removed. Owner kept all 8 games enabled, so tonight's run downloads ~1,600 files over the hour; until tasks 8–9, other games get sealed products and their singles count as unmatched.
  - _R1_

- [x] 8. MTG: Scryfall ids and prices, TCGCSV secondary and sealed
  - Scryfall sync reads gzipped JSONL and JSON arrays; stores `tcgplayer_id` / `tcgplayer_etched_id`; writes Scryfall `current_price`. TCGCSV MTG singles as secondary prices, sealed as catalog products, MTG classification rules; unmapped report.
  - Record mapping coverage in the task notes.
  - _R5.1, R8.1–R8.3_
  - Done 2026-12-30: `app/catalog/scryfall_sync.py` + daily job `scryfall_sync` (09:30 UTC): downloads `default_cards`, adds new printings, sets `tcgplayer_id`/`tcgplayer_etched_id` (first printing keeps an id Scryfall shares; ids freed before reassigning, unique index), upserts `current_price` source scryfall (usd/usd_foil/usd_etched; previous kept on a new day; stale after 3 days). TCGCSV: etched products matched by `tcgplayer_etched_id` → finish etched; MTG sealed rules. Games panel shows coverage. **Coverage (live run 2026-12-30): 108,313 MTG cards, 103,219 with a TCGplayer id (95.3 %), 1,225 etched ids, 1,203 shared ids, 150,772 Scryfall prices; missing mostly normal-layout promos/oddities (~2.2k) and tokens (~2.2k).** TCGCSV MTG secondary prices and sealed come with the next daily tcgcsv_sync. Legacy price_sync still runs until task 11.

- [x] 9. Other games on TCGCSV catalogs (D13)
  - Rewritten 2026-12-30 (D13): instead of matching each adapter's catalog to TCGCSV, switch each game to `catalog_source = tcgcsv`, one game at a time, as Riftbound and Pokémon.
  - Per game: game-specific `ext…` mapping in `_card_fields` (card type, colours/ink/aspects; the rest stays in `metadata.ext`), product-name cleanup if TCGCSV appends the number, finish labels; migration that switches the game, deletes its test stock (owner 2026-12-30: all stock is test data) and the adapter's cards and sets; enable the full download; code-reader lookup for its numbering if it's scanned.
  - Order: Pokémon (done 2026-12-30, see E0 task 9) → Lorcana → One Piece → Yu-Gi-Oh → FaB → SWU.
  - Check kiosk/catalog filters for each game against what TCGCSV provides.
  - _R5.1, R8_
  - Done 2026-12-30: migration d5f6a7b8c900 switched Lorcana, One Piece, Yu-Gi-Oh, FaB and SWU (deleted the adapters' cards with their names, search rows, hashes, old prices; aborts if a SKU uses one; none did). Common ext mapping (type, colour/ink/aspect/attribute, subtypes/traits/class), new finish `first` (Yu-Gi-Oh 1st Edition). Live run 117, 0 failures: Lorcana 3,823 cards · One Piece 7,671 · SWU 9,788 · FaB 11,054 (game disabled, so hidden) · Yu-Gi-Oh 47,143; all priced. Known limits: Lorcana Holofoil vs Cold Foil and FaB Rainbow vs Cold Foil share the `foil` price (last row wins); kiosk filters per game not re-checked.
- [x] 10. Exchange rate admin view
  - Settings page section for `usd_to_mxn`: current value, last change and author, edit with validation; audit log entry. (Built early with E0 task 3; this task adds the author once staff accounts exist.)
  - _R5.3_
  - Done 2026-12-30: ExchangeRatePanel in Configuración → Precios (current rate, last change and author, history from the audit log via `GET /admin/settings/usd_to_mxn/history`, «Ver efecto» via `/usd_to_mxn/impact` before «Guardar»: % change, flagged Sugerido count before/after, binder level changes; warning at ≥10 %). Saving triggers the price_check job.

- [x] 11. Remove the old price pipeline
  - After every enabled game has synced successfully: backup, drop `price_record`, remove `services/tcgtracking.py`, `workers/price_sync.py` and TCGTracking adapter code; point remaining readers at `current_price`.
  - _R4.4_
  - D13: do it after task 9 has moved every game to TCGCSV; also removes the adapters' catalog import (keep search helpers only if still used).
  - Done 2026-12-30 (758261c): migration d6a7b8c9d000 drops `price_record` (backup taken by the migration env), disables the `price_sync` job; removed `services/tcgtracking.py`, `jobs/handlers/price_sync.py`, the Pokémon/Lorcana/FaB/Yu-Gi-Oh/SWU/One Piece/Riftbound adapters (registry keeps only mtg for scryfall_sync), `POST /cards/import` (Riftbound CSV via the old adapter) and `GET /prices/history`; `/prices/lookup` and `calculate_store_prices` read only `current_price`. Also split finishes (finish_of): cold, rainbow, limited, first, first_foil, first_cold, first_rainbow; TCGCSV card prices for Lorcana/FaB/Pokémon/Yu-Gi-Oh cleared and re-synced (run 120, 0 failures): e.g. Lorcana normal 3,208 · cold 2,932 · foil 535; FaB normal · rainbow · cold · 1st Ed. variants; Yu-Gi-Oh first 36,926 · normal 21,357 · limited 2,589.

- [x] 5b. Missing images and catalog readability
  - Store no image URL when `imageCount = 0`; `CardImage` component with card-back fallback (uploaded per game or drawn); catalog tiles with the price always visible (Normal / ✦ Foil, `mid` marker when market is missing), larger grid, list view with Normal and Foil columns.
  - Notes: 119 Riftbound cards and 16 sealed products have no TCGplayer image (e.g. Galio T1 Serial Numbered, Akali Metal Prize Wall).
  - _R11_

- [x] 5c. Popular cards view (follow-up)
  - `card_popularity(card_id, date, score, signals JSON)`; daily job computing signals (b) store sales/searches/views and (c) market-price change frequency from the archive; "Popular" sort in the catalog with a note naming the signals. Add (a) when a volume source is chosen.
  - Needs: view/search logging (small table), at least 14 days of archive for (c).
  - Done 2026-12-31: `card_popularity` (score, sales_30d, views_30d, moves_14d, 14-bit `moves_mask`, `data_date`) and `card_view_day` (shop card page and kiosk lookups; bots and link previews skipped). Job `card_popularity` daily 22:30 UTC; score = 10×units sold + views + 3×days the market price moved ≥2 %. The market signal is folded in one data day per run from `current_price` (prev vs market), so no archive re-read; it fills up over 14 days. «Populares» sort in staff Catalog (with the signals note) and shop list. First live run: 209,012 cards, 748 with a score (only one data day so far). Searches aren't a signal yet (free-text queries don't name a card).
  - _R12_

## Part C: repricing (after E1)

- [x] 12. Repricing suggestions
  - Pricing rules with basis-point multipliers and rounding; nightly suggestion job; Repricing page with accept / accept all; audit log.
  - _R9_
  - Done 2026-12-31. Most pieces already existed from E1 (rules in basis points, `price_rounding`, `price_floor_cents`, nightly `price_check` job filling `price_alert`, `price_breakdown`). Added: `price_alert_min_cents` (default $10) on top of `price_alert_pct`; `/skus/repricing` (rows with old/new, difference, market change since the previous data day), `/accept` (applies the stored suggestion, one audit entry per SKU with old→new, skips SKUs whose price no longer matches the row), `/dismiss` (hidden until the next night); page Inventario → Repreciar; Dashboard card links there. No `reprice_suggestion` table: `price_alert` already is it.

## Order

1 → 2 → 3 → 4 → 5 (Riftbound visible), then 6 → 7 → 8 → 9 → 10 → 11, and 12 after E1.
