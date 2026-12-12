# E4 Pricing, Catalog Sync and Game Support — Design

Implements `requirements.md`. Decisions: D2, D5, D6 in `../DECISIONS.md`. Riftbound is delivered first (Part A), then the general machinery and other games (Part B).

## Current state (verified in code and data)

| Area | Today |
|---|---|
| Price storage | `price_record`: 1,217,634 rows, one per fetch (Scryfall 1,069,789; TCGTracking 147,845), float USD, no finish column |
| Price sync | `workers/price_sync.py` every 6 h: MTG from the Scryfall bulk file, others from `services/tcgtracking.py` |
| Riftbound catalog | `adapters/riftbound.py` reads TCGTracking sets; 1,198 cards; every card has `external_ids.tcg_product_id` |
| Sealed | `product`: 30,547 rows imported from TCGTracking (`sku` = `tcg-<productId>` for most), types mostly wrong, 1 row with stock, 28,424 with a listed price |
| Sets | `card_set(id, game_id, code, name, released_at, card_count, icon_url)` |
| Exchange rate | `settings.usd_to_mxn = 17.5` fixed |

## Architecture

```mermaid
flowchart LR
  subgraph TCGCSV
    LU[last-updated.txt]
    GR[Groups.csv]
    PP[ProductsAndPrices.csv × groups]
  end
  SF[Scryfall bulk<br/>default_cards.jsonl.gz]
  J[tcgcsv_sync job<br/>items = files, spread over 60 min] --> LU & GR & PP
  J --> FS[(data/tcgcsv/current<br/>+ archive zips)]
  J --> AP[apply file<br/>one transaction]
  AP --> CAT[(card_set / card<br/>catalog_product)]
  AP --> CP[(current_price)]
  SJ[scryfall_sync job] --> SF
  SJ --> CAT & CP
  CP --> EP[effective_price()]
  EP --> UI[Catalog · shop · kiosk · POS]
  EP --> E5[E5 binder tiers]
  EP --> RP[Repricing page<br/>needs E1]
```

## Data model

### Changed tables

**`game`**: add `tcgcsv_category_id` (int null), `catalog_source` (`scryfall` \| `tcgcsv` \| `adapter`), `price_source` (`scryfall` \| `tcgcsv`), `enabled_at`, `full_download_run_id`. Seeded values:

| game | category | catalog | singles price |
|---|---|---|---|
| mtg | 1 | scryfall | scryfall |
| riftbound | 89 | **tcgcsv** | tcgcsv |
| pokemon | 3 | adapter | tcgcsv |
| fab | 62 | adapter | tcgcsv |
| lorcana | 71 | adapter | tcgcsv |
| yugioh | 2 | adapter | tcgcsv |
| onepiece | 68 | adapter | tcgcsv |
| swu | 79 | adapter | tcgcsv |

**`card_set`**: add `tcgcsv_group_id` (unique per game), `abbreviation`, `published_on`, `is_supplemental`.

**`card`**: add `tcgplayer_id` (int, indexed, unique per game when set), `tcgplayer_etched_id` (MTG), `delisted_at`. Backfilled for Riftbound from `external_ids.tcg_product_id`.

### New tables

**`catalog_product`**: the sealed catalog, one row per TCGplayer sealed product.

| Column | Notes |
|---|---|
| id | `tcg:<productId>` |
| tcgplayer_id | unique |
| game_id, set_id | |
| name, clean_name | |
| product_type | `pack` \| `box` \| `case` \| `bundle` \| `deck` \| `event_kit` \| `other` \| `unclassified` |
| upc | `extUPC` when present |
| image_url | TCGCSV `imageUrl` (E7 mirrors it) |
| tcgplayer_url, modified_on, delisted_at | |

The existing `product` table is left as is in E4. E1 turns stocked items into SKUs linked to `catalog_product` by `tcgplayer_id` (parsed from `product.sku = tcg-<id>`), and the TCGTracking-imported rows without stock are dropped there.

**`current_price`**: one row per subject, finish and source.

| Column | Notes |
|---|---|
| subject_type, subject_id | `card` + card id, or `product` + catalog product id |
| finish | `normal` \| `foil` \| `etched` \| `none` (sealed) |
| source | `tcgcsv` \| `scryfall` |
| low_cents, mid_cents, high_cents, market_cents | current, USD cents, null when the source has no value |
| prev_low_cents, prev_mid_cents, prev_high_cents, prev_market_cents | value before the last update |
| fetched_at, prev_fetched_at | |
| tcgcsv_group_id | to mark a whole failed group stale |
| stale | true when the latest run couldn't refresh this row |

PK (`subject_type`, `subject_id`, `finish`, `source`). Size: MTG ~100K Scryfall rows + ~150K TCGCSV rows; all games well under 500K rows.

Scryfall provides only `market` (`usd`, `usd_foil`, `usd_etched`); its low, mid and high stay null.

**`tcgcsv_file`**: state per downloaded file.

| Column | Notes |
|---|---|
| game_id, group_id | `group_id = 0` for `Groups.csv` |
| url | |
| last_status | `ok` \| `failed` \| `rejected` (validation) |
| last_ok_at, last_ok_sha256, last_ok_rows, last_ok_bytes | rows used for the 50% check (R2.7) |
| last_error, last_http_status | |
| data_date | TCGCSV `last-updated` date of the file's contents |

## Files on disk

```
$TCG_DATA_DIR/tcgcsv/
  current/<game>/Groups.csv
  current/<game>/<groupId>.csv
  current/<game>/DATA_DATE              # e.g. 2026-12-11
  archive/<game>/<YYYY-MM-DD>.zip       # previous days, by data date
  tmp/
```

**Rotation (R3.2):** at the start of a run that will download new data (new `last-updated`), for each enabled game whose `current/<game>/DATA_DATE` is older than the new date: zip `current/<game>/*.csv` into `archive/<game>/<old date>.zip` (written to `tmp/`, then renamed), then start downloading. Downloads go to `tmp/` and are renamed into `current/` only after validation, so `current/` always holds the last good file of each group. A failed group's old file stays in `current/` and is included in the next day's zip, so every archive is a complete set of last-good files for that day. Size estimate: Riftbound 1.1 MB/day raw (~0.2 MB zipped); all games together roughly 40–80 MB/day raw, ~10–15 MB zipped, ~5 GB/year.

## Sync job

`tcgcsv_sync` (E0 handler, resumable, one item per file):

1. **plan:** fetch `last-updated.txt`; if not newer than the last successful run → run `skipped`. Otherwise rotate archives, then for each enabled game fetch `Groups.csv` (processed inline, with retries) and create one item per group. Riftbound and the games in `inventory` first.
2. **pacing:** delay between items = `max(0.1 s, window / item_count)`, default window 60 min. ~1,600 files → one every ~2.2 s. Concurrency 1 by default (setting, max 2).
3. **request budget (R2.4):** a counter of requests in the last 24 h in the job's state; at 5,000 the run stops with an alert.
4. **process item:** download to tmp (User-Agent, timeouts 10 s / 60 s), validate (header columns, ≥ 50% of last-good rows, parse every row), rename into `current/`, then **apply** in one DB transaction. Failures retry with backoff (30 s × 2ⁿ, max 5 attempts, still inside the window when possible).
5. **finalize:** groups whose item failed → `UPDATE current_price SET stale = 1 WHERE tcgcsv_group_id IN (…)`; run status `partial` with the failed file list (E0 alert with "retry these"). A later retry run that succeeds clears `stale`.
6. **freshness alert (R2.8):** if `last-updated` hasn't advanced in 3 days, raise an alert.

**Full download on enable** uses the same handler with `games=[that game]` and no `last-updated` skip, so enabling a game is just a manual run.

### Applying a file

```mermaid
flowchart TD
  R[row] --> S{extNumber?}
  S -- yes --> SI[single]
  S -- no --> SE[sealed]
  SI --> G{game catalog source}
  G -- tcgcsv (Riftbound) --> UC[upsert card by tcgplayer_id]
  G -- scryfall/adapter --> MC[find card by tcgplayer_id]
  UC --> PR[upsert current_price<br/>card, finish, tcgcsv]
  MC -->|found| PR
  MC -->|not found| UM[unmatched report]
  SE --> UP[upsert catalog_product<br/>classify type]
  UP --> PP[upsert current_price<br/>product, none, tcgcsv]
```

**Price upsert:** `prev_* ← current`, `current ← new`, `prev_fetched_at ← fetched_at`, `fetched_at ← now`, `stale ← 0`. Values parse with `Decimal` and convert to cents (`app/money.py`, E0 task 4); empty → null. If the row doesn't exist yet, `prev_*` stay null.

**Finish:** `subTypeName` `Normal` → `normal`, `Foil` / `Holofoil` / `Cold Foil` / `Rainbow Foil` → `foil` (raw value kept in a `finish_label` column for display), `1st Edition …` kept as its own finish label under `normal`/`foil` for Yu-Gi-Oh in Part B. Sealed rows (`subTypeName` empty or `Normal`) → `none`.

**Products that disappear** from a group file get `delisted_at`; their prices are kept and marked `stale`.

## Riftbound catalog (R6)

`app/catalog/tcgcsv_riftbound.py`, called from apply when `game.catalog_source = tcgcsv`:

| TCGCSV column | card field |
|---|---|
| `productId` | `tcgplayer_id` |
| `name` | `name_en` (suffixes like "(Metal)" kept; `cleanName` stored in metadata) |
| `extNumber` | `collector_number` (e.g. `001/298`, `T1S 003/005`) |
| `extRarity` | `rarity` |
| `extCardType`, `extTag`, `extDomain` | `card_type`, `subtypes`, `colors` (JSON) |
| `extEnergyCost`, `extPowerCost`, `extMight` | `metadata` |
| `extDescription`, `extFlavorText` | `metadata` (rules text, flavor) |
| `imageUrl` (`_200w`) | `image_url_small`; `_400w` → `normal`; `_in_1000x1000` → `large` |

**Sets:** each group maps to a `card_set`. Existing sets are matched by exact name (TCGTracking used TCGplayer's set names, so all 9 existing Riftbound sets match; e.g. group 24344 `OGN` ↔ `riftbound:origins`), then by `tcgcsv_group_id` on later runs; they get `tcgcsv_group_id` and `abbreviation`. New groups create `riftbound:<abbr>` where the abbreviation is lowercased and non-alphanumerics become `-` (`RXK/DA` → `riftbound:rxk-da`). Groups with only sealed products (e.g. `RFTB`) create a set with no cards.

**Card IDs:** matched by `tcgplayer_id`, so all 1,198 existing IDs are kept. New cards: `<set id>:<extNumber>` (e.g. `riftbound:rad:001/221` in a new set, `riftbound:origins:299/298` in an existing one); a number already used in the set becomes `<number>#<productId>`. Rows with a rarity but no number (tokens like Buff) are singles numbered by product ID. A card whose product moved set or was renumbered follows TCGCSV unless the target number is taken; its ID never changes.

**Sealed stored as cards:** the old adapter stored 96 Riftbound products as cards, 49 of them sealed ("Origins - Booster Display"…); those card rows get `delisted_at` and the products become `catalog_product` rows. None were in inventory.

**Delisting (R6.5)** happens only at the end of a run in which every file succeeded, for cards whose product appeared in none of the files, so a failed download never delists anything.

**Orphan remap (R6.4):** a one-time migration step maps `riftbound:ogn:<n>` to the card in group `OGN` whose number starts with `<n zero-padded to 3>/`. It updates the 3 `inventory_item` rows; the 592 `price_record` orphans are dropped with `price_record` (R4.4). Unmatched IDs are printed and left for the owner.

**Search index:** after each Riftbound apply, rows for added or changed cards are upserted into the FTS table.

The old `adapters/riftbound.py` sync is disabled for Riftbound (`catalog_source = tcgcsv`) and removed in task 11.

## Sealed classification (R7.2)

Ordered regex rules per game in `app/catalog/sealed_rules.py`, first match wins, e.g. for Riftbound:

| Pattern (case-insensitive) | Type |
|---|---|
| `display case\|booster case\|bundle case` | case |
| `booster display\|booster box` | box |
| `booster pack\|booster$` | pack |
| `pre-rift event kit\|event kit` | event_kit |
| `bundle\|vault\|collection` | bundle |
| `starter\|champion deck\|proving grounds deck` | deck |

Unmatched → `unclassified`, listed on the game support page with a dropdown to set the type, stored as an override by `tcgplayer_id`.

## MTG (Part B)

- **Scryfall sync** (`scryfall_sync`, daily): download `default_cards` bulk (now gzipped JSONL, per the price-source research; the current adapter expects one JSON array, so the reader handles both), upsert cards with `tcgplayer_id` and `tcgplayer_etched_id`, and write `current_price` rows with `source = scryfall` from `usd`, `usd_foil`, `usd_etched`.
- **TCGCSV MTG files:** singles matched by `tcgplayer_id` (or `tcgplayer_etched_id` → finish `etched`) give secondary `tcgcsv` prices; unmatched singles go to the report; sealed rows go to `catalog_product`.
- **Unmapped report (R8.3):** cards without `tcgplayer_id` by layout; expected mostly tokens and art series (~97–98% of regular prints have an ID per the research).

## Other games (Part B)

Their catalogs stay on their adapters. Mapping to `tcgplayer_id`: match `(set, collector number)` using a per-game set alias table (TCGCSV `abbreviation` ↔ our `card_set.code`), then `cleanName` as a tie-breaker. Matches are stored on `card.tcgplayer_id`; ambiguous and missing ones go to the unmatched report. Pokémon catalog comes from E0 task 9 first.

## Effective price

`app/pricing/effective.py`:

```python
def effective_price(game, subject, finish) -> Price | None:
    rows = current_price rows for (subject, finish)
    primary = rows["scryfall"] if game.price_source == "scryfall" and subject is a card else rows["tcgcsv"]
    for value in (primary.market, rows["tcgcsv"].market, rows["tcgcsv"].mid):
        if value is not None:
            return Price(usd_cents=value, basis=..., stale=..., fetched_at=...)
    return None
```

`to_mxn(usd_cents)` uses the `usd_to_mxn` setting with half-up rounding to the cent. A single SQL view `v_effective_price` mirrors this for list queries (catalog, binder report), so pages don't run per-row Python.

**Exchange rate (R5.3):** manual only. The `usd_to_mxn` setting (E0 settings store) is edited on the admin Settings page, which shows the value, last change time and who changed it; changes go to the audit log.

## Game support page (R1)

`Settings → Games`, owner only:

| Column | |
|---|---|
| Game, enabled toggle | Enabling asks for confirmation and starts the full download |
| Catalog / price source | Read-only |
| Sets · cards · sealed · priced rows | Counts |
| Last sync | Time, status, files ok / failed; "retry failed" |
| Unclassified sealed · unmatched singles | Links to fix lists |
| Archive size | |

API: `GET /api/v1/games/admin`, `POST /api/v1/games/{id}/enable`, `POST /api/v1/games/{id}/disable`, `GET /api/v1/games/{id}/unmatched`, `PATCH /api/v1/catalog-products/{id}` (type override). Public `GET /api/v1/public/catalog/games` returns enabled games only.

## Price display (R10)

- `GET /api/v1/public/catalog/cards/{id}/prices` → per finish: effective MXN and USD, basis (`market`/`mid`), change vs previous, stale age.
- `GET /api/v1/catalog-products?game=&type=&q=` (staff) → sealed browser with effective price.
- Catalog and card search results include the effective normal and foil price.
- Catalog page shows Normal / Foil prices with a ▲▼ change; a new **Sealed** tab lists catalog products by set and type.

## Repricing (R9, Part C, after E1)

`pricing_rule` gains `rounding` (`none` \| `up_5` \| `up_10` \| `nearest_5`…) and uses basis points for multipliers instead of floats. A nightly job computes suggestions for stocked SKUs into `reprice_suggestion(sku_id, old_cents, new_cents, basis, market_change_pct, created_at)`; the Repricing page lists those over the threshold with accept / accept all.

## Testing

| Level | What |
|---|---|
| Unit | CSV parsing per column set; finish mapping; Decimal → cents; sealed classification rules; set matching by product IDs; ID generation and collision; orphan remap; effective price fallbacks; pacing math; request budget |
| Integration (MockTransport + the committed Riftbound sample files) | Full Riftbound run creates the missing sets and cards, keeps existing IDs, fills 8-value prices, classifies sealed; second day moves values to `prev_*`; failed group keeps prices and marks them stale; truncated file rejected; `last-updated` unchanged → skipped; archive zip created on the next day; restart resumes remaining files |
| Fixtures | `tests/fixtures/tcgcsv/89/` with the real 2026-12-11 Riftbound files (1.1 MB) |
| Manual | Run against the real DB copy; record counts; check the catalog page |

## Risks

| Risk | Mitigation |
|---|---|
| TCGCSV down or banned | Pacing, budget, skip when not updated; last good prices kept and marked stale; freshness alert |
| TCGCSV column changes | Header validation rejects the file instead of applying wrong data |
| Riftbound ID collisions or renames | Match by product ID, never by name; collisions suffixed; renames update the card, not its ID |
| Mid outliers | Effective price uses market first (D6) |
| Big MTG apply transactions | Per-file transactions; MTG files are at most a few thousand rows |

## Resolved questions

1. **Exchange rate:** manual, set in the admin Settings page; no download job. (2026-12-12)
2. **Riftbound promos:** promo groups are included as normal sets and singles. (2026-12-12)
