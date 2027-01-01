# E17 Card price analytics — Requirements

Owner (2027-01-01): "show analytics on cards … 1 week, 4 week, 12 week tracking of prices". Decisions: **staff only**
(the no-market-prices-to-customers rule stands), **market price only**, storage **option C** (daily for 12 weeks,
weekly after). Builds on `current_price` (E4), the daily TCGCSV and Scryfall syncs, and the TCGCSV day archives.

Measured 2027-01-01: ~465k price series (300k TCGCSV cards, 150k Scryfall MTG, 9k sealed); ~20 % of TCGCSV prices
change from one day to the next; 173k series are ≥ US$1. Database 659 MB. TCGCSV day zips: ~26 MB/day, 18 days kept.

## R1. What is kept
1. A **daily point** per series (subject, finish, source) SHALL be stored only when the market price changed since
   the last stored point (plus the first point of each series). Daily points older than 84 days SHALL be removed.
2. A **weekly point** per series (the last price of each ISO week) SHALL be kept for series ≥ US$1 or in stock or on
   «Buscamos», for `price_history_weeks` (default 52; 0 = forever).
3. A **summary row** per series SHALL hold: current price, price 7, 28 and 84 days ago, change % for each, 84-day
   minimum and maximum, and the date of the last change. It is updated in the same step as each daily sync.
4. Expected size: ~250 MB daily (84 days), ~270 MB/year weekly, ~40 MB summary. `current_price` is not changed.

## R2. Filling the past
1. A one-time job SHALL backfill daily points from the TCGCSV archive zips on disk (non-MTG and MTG secondary prices).
2. If TCGCSV publishes older daily archives (to verify, task 1), the same job MAY backfill up to 84 days + weekly
   points from them. Scryfall has no history; MTG primary prices start on the day this ships.

## R3. Staff views (never on customer pages or public APIs)
1. **Card view (staff):** a chart of the last 12 weeks (daily) and the weekly line after it, per finish, with the
   1/4/12-week change and the 12-week min/max.
2. **Movers:** per game, top risers and fallers over 1, 4 or 12 weeks, filterable by minimum price, set, rarity,
   "in stock" and "on Buscamos". Each row links to the card and to Repreciar.
3. **Stock watch:** cards in stock whose market fell more than `price_drop_alert_pct` (default 15 %) in 1 or 4 weeks,
   and their shelf price vs suggested.
4. Repreciar, Compras and Inventario rows SHALL show a small 4-week trend (▲/▼ %) next to the market price.

## R4. Limits and safety
1. History endpoints SHALL be staff-only (route classification test).
2. The daily update SHALL run inside the existing sync jobs in bulk SQL, adding at most ~30 s to each run.
3. A maintenance job SHALL prune old daily points weekly and report the table sizes in Sistema.

## Open (later, not in this epic)
- Buylist offers that follow the trend; customer-facing history of our own shelf prices.
