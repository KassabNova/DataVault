# E17 Card price analytics — Tasks

- [x] 1. Check TCGCSV's historical daily archives (format, how far back, size) and write the result here. _R2.2_
  - 2027-01-01: the FAQ still documents daily `prices-YYYY-MM-DD.ppmd.7z` from 2024-02-08, but every URL answers 403 with «The price archive has been removed due to rising server costs… until a subscription service». So no outside backfill; history starts from our own TCGCSV day zips on disk (18 days, since 2026-12-12) and, for MTG Scryfall prices, today.
- [x] 2. Tables, migration, daily update inside the TCGCSV and Scryfall jobs, prune job, sizes in Sistema; tests with
  two synthetic days and a week rollover. _R1, R4_
- [x] 3. Backfill job from the archive zips on disk (and from TCGCSV history if task 1 says yes). _R2_
- [x] 4. Staff APIs: history, movers, stock watch; route classification (staff only). _R3, R4.1_
- [x] 5. `PriceChart` in the staff card view; `/tienda/mercado` with Suben / Bajan / Mi stock. _R3.1–R3.3_
- [ ] 6. Trend badges in Repreciar, Inventario and Compras. _R3.4_

Order: 1 → 2 → 3 → 4 → 5 → 6. No owner answers needed.

Notes (2027-01-01, task 2): migration ff34e5f6a700; `app/pricing/history.py` (update, prune, sizes); called at the end of the TCGCSV job (per data date) and after the Scryfall bulk; job `price_history_prune` (Mondays); setting `price_history_weeks` 52. Sizes: row counts in the job summary (a Sistema panel comes with task 5).

Notes (2027-01-01, D16): history moved to `data/history.db` (schema `hist`: series, point, week, trend; days as integers since 2000-01-01); main-DB tables dropped (ff45f6a7b800). Job `price_history_backfill` replays the TCGCSV zips on disk; Scryfall daily file `data/scryfall/archive/<day>.csv.gz`; weekly backup in `nightly_backup` on Sundays (keep 8).
