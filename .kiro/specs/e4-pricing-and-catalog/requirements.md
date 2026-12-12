# E4 Pricing, Catalog Sync and Game Support — Requirements

## Introduction

E4 replaces the current price sync with a daily TCGCSV sync, keeps Scryfall for MTG singles (D5), makes TCGCSV the Riftbound card catalog, stores only current prices (8 values per row), archives each day's raw files, and adds a page to turn game support on or off. Riftbound is delivered first; the other games follow on the same machinery.

Decisions referenced: D2, D5, D6 in `../DECISIONS.md`.

## Measured facts (2026-12-12)

- TCGCSV publishes once a day (last update seen `2026-12-11T20:06:12Z`). Endpoints: `/tcgplayer/{categoryId}/Groups.csv` and `/tcgplayer/{categoryId}/{groupId}/ProductsAndPrices.csv`; `last-updated.txt` at the root.
- Each product file mixes singles (rows with `extNumber`) and sealed (rows without). Foil and normal are separate rows of the same `productId`, distinguished by `subTypeName`.
- **Riftbound (category 89):** 16 groups, 2,509 rows: 1,812 single products (2,421 price rows; 1,640 Foil, 815 Normal) and 88 sealed rows. All files together are 1.1 MB.
- Our Riftbound catalog has 1,198 cards from TCGTracking. Radiance and Legacy are missing and Vendetta has 6 cards, against 352 rows on TCGCSV. Every existing Riftbound card already stores its TCGplayer product ID (`external_ids.tcg_product_id`).
- Three inventory items and 592 price rows use old Riftbound IDs (`riftbound:ogn:160`) that match no card.
- Group counts: MTG 459, Pokémon 222, FaB 111, Lorcana 21, Yu-Gi-Oh 662, One Piece 92, SWU 35. All enabled games together are about 1,600 files a day.
- Mid is unreliable for rare cards: Riftbound Kai'Sa (Metal) mid $10,000 vs market $2,739; Galio (T1 Worlds) mid $14,000 with no market.

## Glossary

- **Category / group / product:** TCGplayer's game / set / item. `productId` is the stable TCGplayer key.
- **Finish:** `normal`, `foil` or `etched`, from `subTypeName` (TCGCSV) or the price field (Scryfall).
- **Price row:** current prices for one (subject, finish, source): low, mid, high, market, and the previous value of each.
- **Effective price:** the price used for repricing and binder tiers: market, falling back to mid.
- **Daily snapshot:** the raw TCGCSV files for one game and one day.

## Requirements

### R1. Game support page

**User story:** As the owner, I want to turn support for a game on or off, so that the store only downloads and shows games it sells.

1. THE system SHALL list each game with: enabled, catalog source, price source, last successful sync, counts (sets, cards, sealed products, priced rows), and failed files from the last run.
2. WHEN an owner enables a game, THE system SHALL queue a one-time full download of its catalog, sealed products and prices, spread out like the daily sync, and show progress.
3. WHEN an owner disables a game, THE system SHALL stop its syncs, hide it from the catalog, shop, POS search and scanner filters, and keep all its data; WHEN re-enabled, the next run updates it without a full re-download of unchanged files.
4. Enabled games SHALL be the only ones included in daily syncs and the image mirror (E7).

### R2. TCGCSV daily sync

1. THE sync SHALL start at a configurable UTC time (default 21:00) and first fetch `last-updated.txt`; IF it is not newer than the last successful run, THEN the run SHALL end as `skipped` with no other requests.
2. For each enabled game, THE sync SHALL fetch `Groups.csv`, then every group's `ProductsAndPrices.csv`.
3. Requests SHALL be spread evenly over a configurable window (default 60 minutes), never faster than one request every 100 ms, never more than 2 at a time, and with the User-Agent `tcg-store-sync/1.0 (+contact: ckassabandre@gmail.com)`.
4. THE run SHALL stop issuing requests and alert IF it would exceed 5,000 requests in 24 hours (TCGCSV bans above 10,000).
5. Each file SHALL be a job item (E0) with retries and backoff; a run resumes after a restart with the files not yet done.
6. IF a file still fails after retries, THEN THE system SHALL keep the previous prices for that group, mark them `stale`, and list the failed file (game, set, URL, HTTP status, error) in the dashboard alert with a "retry these" action.
7. IF a downloaded file has a header that doesn't match the expected columns, or fewer than 50% of the rows of yesterday's file, THEN THE system SHALL treat it as failed and not apply it.
8. WHEN TCGCSV has not published a new update for 3 days, THE system SHALL raise an alert.

### R3. Raw daily archive

1. THE system SHALL keep the latest successfully downloaded file of every group in a `current` folder.
2. WHEN a new day's run starts, THE system SHALL zip the previous day's files into `archive/<game>/<YYYY-MM-DD>.zip` before replacing them.
3. Archives SHALL not be read by the app; they exist for later jobs. Retention SHALL be a setting (default: keep forever).
4. THE system SHALL report the archive's disk usage on the game support page.

### R4. Current prices only

1. THE database SHALL hold one price row per (subject, finish, source), with 8 values: low, mid, high, market, and previous low, mid, high, market. Prices are USD and stored as integer cents.
2. WHEN a new value is applied, the old value SHALL move to the matching `previous_*` field, and the row SHALL record when each was fetched.
3. THE system SHALL NOT keep a price history table; the archive (R3) is the history.
4. THE old `price_record` table and the TCGTracking sync SHALL be removed after the new sync has run successfully for every enabled game, with a backup taken first.
5. Subjects SHALL be cards (singles) and catalog products (sealed).

### R5. Effective price and exchange rate

1. THE effective price of a single SHALL be, for its finish: Scryfall market for MTG singles, TCGCSV market for every other game; IF there is no market price, THEN TCGCSV mid; ELSE none (`unpriced`).
2. THE effective price of a sealed product SHALL be TCGCSV market, falling back to mid.
3. Prices in MXN SHALL use the `usd_to_mxn` setting, which is set by hand. An admin settings view SHALL show the current rate, when and by whom it was last changed, and let it be changed; every change is written to the audit log. There is no automatic exchange-rate download.
4. Binder tiers (E5 R11) and repricing (R9) SHALL use the effective price.

### R6. Riftbound catalog from TCGCSV

**User story:** As the owner, I want every Riftbound set and card, including the newest, without waiting for a community data file.

1. THE Riftbound catalog SHALL come from TCGCSV: one set per group, including promo groups (Judge, Organized Play, Worlds and championship bundles), one card per single product, with name, collector number, rarity, card type, domain, energy/power/might costs, rules text, flavor text and image URL.
2. Cards SHALL be matched to existing rows by TCGplayer product ID, and existing card IDs SHALL NOT change.
3. New cards SHALL get the ID `riftbound:<set abbreviation, lowercase>:<collector number>` (e.g. `riftbound:ven:001/221`); IF that ID is taken, THEN the product ID is appended.
4. THE migration SHALL remap the 3 orphan inventory items using old IDs (`riftbound:ogn:<n>`) to the matching card by set abbreviation and number, and list any it can't match.
5. WHEN TCGCSV changes a product's name, number or image, THE next sync SHALL update the card; WHEN a product disappears, the card SHALL be kept and marked `delisted`.
6. THE search index SHALL be updated for added and changed cards.

### R7. Sealed product catalog

1. THE system SHALL store every sealed row of an enabled game as a catalog product with: TCGplayer product ID, game, set, name, image URL, UPC when present, and its prices.
2. THE system SHALL classify each sealed product into a type (booster pack, booster box/display, case, bundle, starter/precon deck, event kit, other) by name rules per game, with an unclassified list for the owner to fix.
3. Catalog products SHALL be browsable and searchable by staff with their effective price, so they can be added to stock (E1).

### R8. MTG card mapping

1. THE Scryfall sync SHALL store `tcgplayer_id` and `tcgplayer_etched_id` on MTG cards.
2. TCGCSV single rows for MTG SHALL be stored as secondary prices for those cards (used for mid fallback and comparison), and their sealed rows as catalog products.
3. THE system SHALL report MTG cards without a TCGplayer ID, grouped by layout (tokens, art series, others).
4. Other games' catalogs (Pokémon, Lorcana, FaB, Yu-Gi-Oh, One Piece, SWU) SHALL be mapped to TCGplayer product IDs by set and collector number, with an unmatched report. Riftbound needs no mapping.

### R9. Repricing suggestions (needs E1)

1. THE system SHALL compute a suggested shelf price for each stocked SKU: effective price × the matching pricing rule's sell multiplier, in MXN, then rounded by a rounding rule (default: up to the nearest $5 MXN), never below a floor setting (default $5 MXN).
2. WHEN the suggested price differs from the shelf price by more than a threshold (default 10% and $10 MXN), THE system SHALL list the SKU on a repricing page with old and new price and the market change since yesterday.
3. Staff SHALL accept changes one by one or in bulk; accepted changes SHALL be written to the audit log. Prices SHALL never change without staff action.
4. Tax is not added here; the POS adds it per category (D3, E1).

### R10. Price display

1. The catalog, card detail, shop and kiosk SHALL show the effective price for each finish in MXN, with the change since the previous value.
2. Prices marked `stale` SHALL show their age.

### R11. Card images

1. WHEN TCGCSV reports `imageCount = 0` for a product, THE system SHALL store no image URL for it (TCGplayer's CDN answers 403 for every size of those products).
2. WHEN a card has no image or its image fails to load, THE UI SHALL show the game's card back: an uploaded image at `/card-backs/<game>.webp|png|jpg` if present, otherwise a drawn back with the card name.

### R12. Popular cards view (follow-up)

**User story:** As staff and customers, I want the most traded cards first, so the catalog opens on what people actually buy.

1. THE catalog SHALL offer a "Popular" sort that ranks cards by a popularity score per game.
2. THE score SHALL be computed daily by a job and stored per card with the date and the signals used.
3. Signals, in order of preference once available: (a) market sales volume from a source that publishes it, (b) the store's own sales, searches and detail views over the last 30 days, (c) market-price movement from the daily archive (cards whose market price changed most often in the last 14 days are being sold).
4. THE UI SHALL say which signals the ranking is based on.

Open question for R12: TCGCSV publishes no sales volume (its columns are prices only). TCGplayer's sales history is only available through its partner API (access closed to new developers) or unofficial endpoints, which would break its terms. Until a volume source is chosen, R12 uses signals (b) and (c).

## Out of scope

Automatic exchange-rate download, price history charts (a later job over the archive), CardMarket, TCGplayer API, applying prices to stock automatically, Pokémon Japanese, buylist prices (E6).
