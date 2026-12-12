# Price sources: TCGCSV vs Scryfall for the daily price sync

Researched 2026-12-12 from public sites only. Every claim below cites the page it came from. Numbers from live pages (category list, Scryfall search counts, sample prices) are a snapshot from that date and will drift.

## Question

The store app (FastAPI + SQLite) gets its MTG catalog from Scryfall bulk data. Should the daily price sync:

- **Option A:** use TCGCSV for every game, MTG included, or
- **Option B:** keep MTG prices on Scryfall and use TCGCSV only for the other games (Pokémon, Riftbound, Lorcana, Flesh and Blood, Yu-Gi-Oh, One Piece, Star Wars: Unlimited)?

## Short answer

Use **TCGCSV for all prices, MTG included (Option A)**, and keep Scryfall as the MTG catalog and image source. Join Scryfall cards to TCGCSV products by `tcgplayer_id` and `tcgplayer_etched_id`. Store Scryfall's `prices.usd*` as a fallback for MTG cards that have no TCGplayer ID. The reasoning is in [section 4](#4-recommendation).

---

## 1. TCGCSV

### Data source

TCGCSV is a hobby project run by one person (CptSpaceToaster). It republishes cached responses from TCGplayer's API: categories, groups, products and prices, as JSON and CSV ([home](https://tcgcsv.com/), [FAQ "What is the best way to contact someone"](https://tcgcsv.com/faq)). The FAQ says the JSON "should match exactly what you would get from their API directly", but may be about 24 hours old ([FAQ "Is it easy to migrate from TCGCSV to TCGplayer's API?"](https://tcgcsv.com/faq)). Source code and infrastructure are on GitHub: <https://github.com/CptSpaceToaster/tcgcsv>.

There is no Cardmarket (EUR) data. The maintainer has asked Cardmarket for API access and has had no reply ([FAQ "Is there any data from Cardmarket?"](https://tcgcsv.com/faq)).

### Update schedule

- "All content updates everyday around 20:00:00 UTC" ([home](https://tcgcsv.com/)).
- "TCGCSV is updated exactly once per day. There is no benefit to polling the files more frequently" ([docs, Usage Guidelines](https://tcgcsv.com/docs)).
- <https://tcgcsv.com/last-updated.txt> holds the timestamp of the latest build. On 2026-12-12 it read `2026-12-11T20:06:12+0000`. The docs ask clients to check it first and only run a full sync when it is newer than their last successful pull.

For a store in Mexico (UTC-6), 20:00 UTC is 14:00 local time, so a sync scheduled after about 21:00 UTC picks up that day's build.

### Endpoint structure

All URLs come from the [docs](https://tcgcsv.com/docs). Responses are wrapped as `{totalItems, success, errors, results}`. The prices endpoint omits `totalItems`.

| Level | URL | Notes |
|---|---|---|
| Categories (one per game) | `https://tcgcsv.com/tcgplayer/categories` (CSV: `/tcgplayer/Categories.csv`) | `categoryId`, `name`, `displayName`, `sealedLabel`, `nonSealedLabel`, `isScannable`, `isDirect`, … |
| Groups (roughly a set) | `https://tcgcsv.com/tcgplayer/{categoryId}/groups` (CSV: `/tcgplayer/{categoryId}/Groups.csv`) | `groupId`, `name`, `abbreviation`, `isSupplemental` ("probably best ignored"), `publishedOn`, `modifiedOn` |
| Products | `https://tcgcsv.com/tcgplayer/{categoryId}/{groupId}/products` | `productId`, `name`, `cleanName`, `imageUrl`, `url`, `presaleInfo`, `extendedData[]` (card number, rarity, text, UPC; keys differ per game) |
| Prices | `https://tcgcsv.com/tcgplayer/{categoryId}/{groupId}/prices` | Many price rows per product, one per `subTypeName` |
| Combined CSV per group | `https://tcgcsv.com/tcgplayer/{categoryId}/{groupId}/ProductsAndPrices.csv` | Products already joined to prices. `extendedData` is flattened to `ext*` columns, e.g. `extNumber`, `extRarity`, `extUPC`. Seen live for MTG Foundations: <https://tcgcsv.com/tcgplayer/1/23556/ProductsAndPrices.csv> |

TCGplayer SKUs (product + language + printing + condition) are **not** published. You cannot get prices per condition ([home](https://tcgcsv.com/)).

### Price row fields

From the [docs, Market Prices Collection](https://tcgcsv.com/docs). All prices are in USD.

| Field | Meaning (per docs) |
|---|---|
| `productId` | Not unique. The key is `(productId, subTypeName)`. |
| `lowPrice` | Lowest listing of any condition, without shipping. |
| `midPrice` | Median listing price. |
| `highPrice` | Highest listing. Mostly useless because sellers "price park" cards at absurd prices ([FAQ](https://tcgcsv.com/faq)). |
| `marketPrice` (nullable) | TCGplayer Market Price, based on recent sales. For new cards it sits near NM/LP sales "but not always". Older cards settle on whatever is actually selling, HP copies included. It is `null` or slow to move when sales volume is very low. |
| `directLowPrice` (nullable) | Lowest price through TCGplayer Direct. |
| `subTypeName` | The printing, e.g. `Normal`, `Foil` (MTG), `Holofoil`, `Reverse Holofoil` (Pokémon). |

Live MTG example from Foundations: Llanowar Elves (product 557921) has two rows. `Foil` has market 0.84 and `Normal` has market 0.34 ([CSV](https://tcgcsv.com/tcgplayer/1/23556/ProductsAndPrices.csv)). Borderless and extended-art versions are **separate products**, e.g. "Omniscience (Borderless) (Mana Foil)" is product 557924.

### Sealed product

Sealed product is included. The docs say "Products can be sealed boxes, packs, or individual cards" ([home](https://tcgcsv.com/)). Live examples carry prices, with `subTypeName = Normal` and the UPC in `extUPC`:

- "Magic: The Gathering Foundations - Play Booster Pack", product 562116 ([CSV](https://tcgcsv.com/tcgplayer/1/23556/ProductsAndPrices.csv))
- Assassin's Creed Beyond Booster Display, product 541220, market 150.29 ([CSV](https://tcgcsv.com/tcgplayer/1/23446/ProductsAndPrices.csv))

Some products have no price at all. The Assassin's Creed Collector Booster Display Master Case (541227) has empty price fields. The docs suggest telling cards from sealed product by checking whether `extendedData` contains `Rarity` or `Number`.

### Historical prices

TCGplayer offers no price history. TCGCSV keeps a daily price archive starting **2024-02-08** at `https://tcgcsv.com/archive/tcgplayer/prices-YYYY-MM-DD.ppmd.7z`. The files are 7-Zip, about 2–4 MB per day and about 1 GB in total, and never change after they are written ([FAQ "Are there any past prices available?"](https://tcgcsv.com/faq), [docs](https://tcgcsv.com/docs)). Each archive holds every category. Inside, the layout is `YYYY-MM-DD/{categoryId}/{groupId}/prices`.

### Rate limits and terms

From the [docs, Usage Guidelines](https://tcgcsv.com/docs):

- Sync **once every 24 hours**, store the data locally, and serve the app from your own copy. Do not call TCGCSV from user-facing code.
- Set a custom `User-Agent`, e.g. `TcgStore/1.0.0`. Requests with a generic or missing User-Agent may be blocked.
- Sleep about 100 ms between requests. Going over a reasonable request rate gets your IP throttled for 10 minutes.
- An MTG-only sync should take about 1,000 requests. A full sync of every category should take at most about 10,000. **Making more than 10,000 requests in 24 hours may get you banned.**
- Download the archive once. Downloading archives again day after day may get you banned. Do not use archives in place of the daily per-group price requests unless you need every category.
- CORS is restrictive, so the data must be fetched server-side. That fits a FastAPI backend.
- Skip the empty categories 9, 10, 12, 14, 21, 55, 69 and 70 ([FAQ](https://tcgcsv.com/faq)).

Permission and attribution: "Permission is implicit". There are no attribution rules, though a thank-you link is appreciated ([FAQ](https://tcgcsv.com/faq)). The FAQ also links publisher terms for card images, for example [Flesh and Blood](https://fabtcg.com/resources/terms-use-licensed-assets/) and [Riot Games](https://www.riotgames.com/en/legal).

### Category IDs

Verified against the live <https://tcgcsv.com/tcgplayer/Categories.csv> on 2026-12-12.

| Game | categoryId | TCGplayer `name` |
|---|---|---|
| Magic: The Gathering | **1** | Magic |
| Yu-Gi-Oh | **2** | YuGiOh |
| Pokémon (English) | **3** | Pokemon |
| Pokémon (Japanese) | **85** | Pokemon Japan |
| Flesh and Blood | **62** | Flesh & Blood TCG |
| One Piece Card Game | **68** | One Piece Card Game |
| Disney Lorcana | **71** | Lorcana TCG |
| Star Wars: Unlimited | **79** | Star Wars Unlimited |
| Riftbound: League of Legends TCG | **89** | Riftbound League of Legends Trading Card Game |

Do not confuse SWU with category 26, "Star Wars Destiny", which is a different, retired game.

---

## 2. Scryfall

### Where the prices come from

"Scryfall syncs prices from each of our affiliates every 24 hours." For TCGplayer it uses **TCGplayer market price**, not low, mid or high. For Cardmarket it uses "the Trend Price, one-day average, seven-day average, average price, or suggested price, whichever is available." In search results it shows the lowest price it knows of in each currency ([FAQ: Where do Scryfall prices come from?](https://scryfall.com/docs/faqs/where-do-scryfall-prices-come-from-7)).

The card object has `prices.usd`, `usd_foil`, `usd_etched`, `eur`, `eur_foil`, `eur_etched` and `tix`, all as strings ([Card Objects](https://scryfall.com/docs/api/cards)). Etched pricing arrived in 2021, along with `tcgplayer_etched_id` "to indicate if the etched pricing for a card was pulled from a different product ID" ([Scryfall blog, 2021-09-02](https://scryfall.com/blog/upcoming-api-changes-for-etched-foils-and-glossy-cards-223)). `tix` is the Magic Online price. Scryfall's pages say only that prices come from its "affiliates" (footer on every page). The source of `tix` is not named on the pages fetched; this report did not verify it.

So for paper USD, Scryfall's `usd`/`usd_foil`/`usd_etched` come from the same TCGplayer market price that TCGCSV exposes as `marketPrice`. Scryfall only gives you that one number per finish. You do not get low, mid or direct-low.

### Update frequency and freshness caveats

- "We only update prices for cards once per day. Fetching card data more frequently than 24 hours will not yield new prices" ([Rate Limits](https://scryfall.com/docs/api/rate-limits)).
- "Bulk data is only collected once every 12-24 hours" ([Bulk Data](https://scryfall.com/docs/api/bulk-data)).
- The strongest caveat comes from the [Bulk Data](https://scryfall.com/docs/api/bulk-data) page: "prices should be considered dangerously stale after 24 hours. Only use bulk price information to track trends or provide a general estimate of card value. **Prices are not updated frequently enough to power a storefront or sales system.** You consume price information at your own risk."
- Bulk files are now gzipped JSONL (`*.jsonl.gz`). Get the URL from the `jsonl_download_uri` field of `GET https://api.scryfall.com/bulk-data`, because file names change each day. On 2026-12-11 the Default Cards file was 77.6 MB and updated at 22:06 UTC ([Bulk Data](https://scryfall.com/docs/api/bulk-data)). **Check whether the app's current Scryfall sync still parses a JSON array.** If it does, it needs to switch to line-by-line JSONL parsing.
- `*.scryfall.io` file downloads have no rate limit. `api.scryfall.com` allows 10 requests/s, 2 requests/s for search/named/random/collection, and 10/min for `/cards/manifest`. Every request needs `User-Agent` and `Accept` headers ([Rate Limits](https://scryfall.com/docs/api/rate-limits), [API overview](https://scryfall.com/docs/api)).

### Sealed product

Scryfall has **no sealed product**. Its index explicitly excludes "Magic booster packaging, boxes, posters…" ([FAQ: What kind of cards does Scryfall index?](https://scryfall.com/docs/faqs/what-kind-of-cards-does-scryfall-index-16)). Sealed MTG prices therefore have to come from TCGCSV either way.

### TCGplayer ID fields

From [Card Objects](https://scryfall.com/docs/api/cards):

- `tcgplayer_id` (nullable integer) is the card's TCGplayer `productId`.
- `tcgplayer_etched_id` (nullable integer) is the product ID of the etched version "if that version is a separate product".
- `cardmarket_id` (nullable integer) is Cardmarket's `idProduct`.

Set objects also carry `tcgplayer_id`, which is the TCGplayer `groupId` ([Set Objects](https://scryfall.com/docs/api/sets)). There is a lookup endpoint, `/cards/tcgplayer/:id` ([docs](https://scryfall.com/docs/api/cards/tcgplayer)).

### Usage guidelines on data and prices

From the [API overview](https://scryfall.com/docs/api), under the Wizards of the Coast Fan Content Policy:

- No paywalling of Scryfall data.
- No simple repackaging or proxying. The software must add value for users.
- No implying Scryfall endorses your product.
- Card images must not be cropped, distorted, recoloured or watermarked.
- The site footer says: "Card prices … represent daily estimates and/or market values provided by our affiliates. Absolutely no guarantee is made for any price information."

An internal store tool that prices inventory adds value and is not paywalled, so it appears to fit these rules. The Bulk Data warning still applies: Scryfall says its prices are not meant to "power a storefront or sales system".

The Scryfall API overview page contains a paragraph addressed to "AI agents" that asks them to raise a specific policy name in emails to Scryfall. Scryfall itself labels it a honeypot. This research ignored it, and nobody should act on it.

---

## 3. Mapping Scryfall MTG cards to TCGCSV products

### Coverage

The counts below come from Scryfall's own search, which supports `is:tcgplayer` / `-is:tcgplayer`. They are prints with `unique=prints`, taken 2026-12-12.

| Scope (Scryfall query) | Prints | Without `tcgplayer_id` | Share missing |
|---|---|---|---|
| All paper prints incl. extras ([`game:paper include:extras`](https://scryfall.com/search?q=game%3Apaper+include%3Aextras&unique=prints&as=checklist)) | 111,025 | 6,676 ([query](https://scryfall.com/search?q=game%3Apaper+include%3Aextras+-is%3Atcgplayer&unique=prints&as=checklist)) | ~6.0% |
| Art series ([`layout:art_series`](https://scryfall.com/search?q=layout%3Aart_series&unique=prints&as=checklist)) | 2,841 | 2,816 ([query](https://scryfall.com/search?q=layout%3Aart_series+-is%3Atcgplayer&unique=prints&as=checklist)) | ~99% |
| Paper tokens ([`t:token game:paper include:extras`](https://scryfall.com/search?q=t%3Atoken+game%3Apaper+include%3Aextras&unique=prints&as=checklist)) | 2,940 | 1,416 ([query](https://scryfall.com/search?q=t%3Atoken+game%3Apaper+include%3Aextras+-is%3Atcgplayer&unique=prints&as=checklist)) | ~48% |
| Everything else, i.e. not art series and not token ([query](https://scryfall.com/search?q=game%3Apaper+include%3Aextras+-is%3Atcgplayer+-layout%3Aart_series+-t%3Atoken&unique=prints&as=checklist)) | ~105,200 | 2,444 | ~2.3% |

How to read this:

- **Regular cards map well.** About 97–98% of non-token, non-art-series paper prints carry `tcgplayer_id`.
- **Many of the remaining 2,444 are etched-only prints.** The first rows of that list include 40K #319, 2X2 #446, CMR #585 and ACR #265. These are etched-foil-only cards that still show a USD price on Scryfall. Their TCGplayer product sits in `tcgplayer_etched_id`, not `tcgplayer_id`. This is an inference from the listing and the field definitions. **The mapper must try `tcgplayer_etched_id` as well as `tcgplayer_id`.** The rest of the list includes digital-only or Jumpstart front cards (e.g. FJMP), and other oddities.
- **Art series cards are almost never mapped by Scryfall**, although TCGplayer sells them in their own groups. Examples are "Art Series: Foundations" (group 23816) and "Art Series: Star Trek" (24924) in [Groups.csv](https://tcgcsv.com/tcgplayer/1/Groups.csv). To price them you would need a fallback match on group + collector number (`extNumber`) + name. They are low-value cards, so leaving them unpriced or manually priced is reasonable.
- **About half of paper tokens lack an ID.** The same name/number fallback applies, or the store can price them manually. Tokens are mostly bulk.

### Finishes and variants

- MTG prices on TCGCSV come as one row per `subTypeName` for a product, seen live as `Normal` and `Foil`. Map Scryfall `finishes: nonfoil → Normal` and `foil → Foil`.
- **Etched:** Scryfall has one card object per print, with `finishes` possibly including `etched`. When TCGplayer lists the etched version as a separate product, its ID is in `tcgplayer_etched_id` ([Card Objects](https://scryfall.com/docs/api/cards), [blog](https://scryfall.com/blog/upcoming-api-changes-for-etched-foils-and-glossy-cards-223)). This research did not confirm what `subTypeName` TCGCSV uses on etched products. Store whatever rows come back under that product ID, and treat the etched product's foil row as the etched price. Verify this against one known etched card during implementation.
- **Treatments are separate products on both sides.** Borderless, extended art, showcase and serialized cards have their own Scryfall print and their own TCGplayer product (e.g. 557924, "Omniscience (Borderless) (Mana Foil)"). The 1:1 `tcgplayer_id` link handles them without special logic.
- **Languages:** TCGCSV has no language dimension because it has no SKUs. A non-English Scryfall print can share a `tcgplayer_id` with the English print or have none. Price non-English stock from the English product and apply a store multiplier.
- **Condition:** neither source prices by condition. Apply the store's own condition multipliers (NM/LP/MP/HP/DMG) on top of `marketPrice`.

### Join keys for the app

- Card table: `scryfall_id`, `tcgplayer_id`, `tcgplayer_etched_id`.
- Price table: `(product_id, sub_type_name, date)` with `low`, `mid`, `market`, `direct_low` (and `high` only if wanted).
- Scryfall set `tcgplayer_id` equals the TCGCSV `groupId`. That lets the sync fetch only the groups the store needs, and supports the fallback match by number and name.

---

## 4. Recommendation

**Use TCGCSV for all games including MTG (Option A). Keep Scryfall for the MTG catalog and images, plus a fallback price.**

Reasons:

1. **MTG sealed needs TCGCSV regardless.** Scryfall has no sealed product, so Option B would still need TCGCSV for MTG sealed. Option B therefore runs two MTG price pipelines.
2. **The same source number, with more of it.** Scryfall's `usd` is TCGplayer market price. TCGCSV gives that market price plus low, mid and direct-low, which a store needs for buylist and undercut logic. TCGCSV's own docs point out that `marketPrice` lags or is null on thin volume, so having `lowPrice`/`midPrice` as a fallback matters.
3. **One schema and one job for seven-plus games.** Every game uses the same category → group → product → price shape and the same `(productId, subTypeName)` key. Pricing rules, history tables and reports stay game-agnostic.
4. **History.** TCGCSV's archive goes back to 2024-02-08. Scryfall offers no price history.
5. **Freshness is about equal.** Both update once a day. TCGCSV lands around 20:00 UTC. Scryfall bulk landed around 22:00 UTC on the day checked, and Scryfall says bulk prices are collected every 12–24 hours. Scryfall explicitly says its bulk prices should not power a sales system. TCGCSV's data is a cached TCGplayer API export, about 24 hours old at most.
6. **Mapping is good enough.** About 97–98% of real MTG cards carry `tcgplayer_id` or `tcgplayer_etched_id`. The main gaps are art series and tokens, which are low-value. Keep Scryfall `usd*` on those cards as a fallback.

Trade-offs and risks:

- **Single point of failure.** TCGCSV is a one-person hobby site with no SLA. Mitigations:
  - Keep the last good prices when a sync fails.
  - Alert when `last-updated.txt` is older than about 36 hours.
  - Keep Scryfall `usd*` from the weekly catalog sync as an MTG fallback.
- **No EUR.** If you ever want Cardmarket pricing, only Scryfall's `eur*` provides it here. This does not matter for a USD/MXN store.
- **Request budget.** MTG is about 1,000 requests a day by TCGCSV's own estimate. Fetching only the eight target categories stays well under the 10,000/day ban threshold. Cut it further with `ProductsAndPrices.csv` (one request per group instead of two), or with `/prices` only on days when products have not changed. Sleep at least 100 ms between requests and set a real User-Agent.
- **USD only.** Both sources quote USD. The app already converts with `TCG_USD_TO_MXN`.
- **No condition or language prices.** This is the same for both sources. Store multipliers stay necessary.

### Suggested sync design

1. At about 21:30 UTC, read `last-updated.txt`. Exit if it is not newer than the last successful sync.
2. For each category ID in {1, 2, 3, 62, 68, 71, 79, 89} (and 85 if you stock Japanese Pokémon), fetch groups. Then fetch `ProductsAndPrices.csv`, or products + prices, for each group. Sleep 100 ms between requests and send `User-Agent: TcgStore/x.y.z`.
3. Upsert products and append a dated price snapshot keyed by `(productId, subTypeName)`.
4. Resolve MTG cards through `tcgplayer_id`, then `tcgplayer_etched_id`, then a fallback on group + `extNumber` + name. Otherwise use Scryfall `usd*`.
5. Optional, once only: backfill history from the archive files. Never download an archive twice.
6. Keep the Scryfall catalog sync weekly or after each set release, as Scryfall's docs suggest ([Rate Limits](https://scryfall.com/docs/api/rate-limits)), and switch it to JSONL if needed.
