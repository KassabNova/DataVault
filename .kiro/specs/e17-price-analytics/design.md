# E17 Card price analytics — Design

## Tables
- `price_point` (subject_type, subject_id, finish, source, day DATE, market_cents INT) PK (subject_type, subject_id,
  finish, source, day), `WITHOUT ROWID`. Daily change-only rows for 84 days.
- `price_week` same key with `week` (ISO Monday) instead of `day`. One row per series per week.
- `price_trend` PK (subject_type, subject_id, finish, source): market_cents, d7_cents, d28_cents, d84_cents,
  chg7_pct, chg28_pct, chg84_pct, min84_cents, max84_cents, changed_on. Indexes on (source, chg7_pct),
  (source, chg28_pct), (source, chg84_pct) for the movers lists (joined to `card` for game/set/rarity).

## Daily update (after each sync writes `current_price`)
One SQL pass per source:
1. `INSERT INTO price_point SELECT … FROM current_price cp LEFT JOIN (latest point) WHERE latest IS NULL OR
   latest.market_cents != cp.market_cents` for today's `data_date`.
2. Upsert `price_week` for the current week with today's price (last price of the week wins).
3. Recompute `price_trend` for changed series and for series whose 7/28/84-day reference day moved: the reference
   price is the last point on or before that day (`MAX(day) <= ref`).
Prune (weekly job `price_history_prune`): delete `price_point` older than 84 days, `price_week` older than
`price_history_weeks`, and weekly rows of series below US$1 not in stock or on «Buscamos».

## Backfill
`price_history_backfill` job reads `data/tcgcsv/archive/<game>/<date>.zip` in date order and feeds the same update
with that date. Task 1 checks TCGCSV's historical archive format (tcgcsv.com daily archives) before using it.

## API (staff)
- `GET /api/v1/prices/history/{subject_type}/{subject_id}?finish=` → daily + weekly series, trend row.
- `GET /api/v1/prices/movers?game=&window=7|28|84&dir=up|down&min_cents=&set=&rarity=&in_stock=&wanted=&page=`.
- `GET /api/v1/prices/stock-watch?window=`.
- Trend fields added to Repreciar, Inventario and Compras rows.

## Frontend
- `components/PriceChart.tsx` (SVG line, no chart library), staff card drawer / Catálogo detail.
- `/tienda/mercado` page (group inventario): tabs «Suben», «Bajan», «Mi stock».
- `TrendBadge` (▲ 12 % 4 sem) in the three staff tables.

## Sizes to verify after task 2
Sistema shows row counts and bytes of the three tables (`dbstat`).
