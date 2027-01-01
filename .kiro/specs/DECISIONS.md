# Design Decision Log

Decisions agreed before writing the epic specs. Every spec under `.kiro/specs/` refers to these by ID (D1–D10). Change a decision here first, then update the specs that depend on it.

Research behind some decisions:
- `docs/research/loyalty-programs.md`
- `docs/research/price-sources.md`

## Scope

A simplified BinderPOS-style system for one physical TCG and board game store in Mexico (MXN). It runs on a local server in the store, with customer-facing pages reachable on a public domain.

## Epics

| ID | Epic | Depends on |
|---|---|---|
| E0 | Foundation: accounts and roles, route protection, money in cents, jobs and scheduler, settings, test harness, Pokémon import fix | — |
| E1 | SKU table, POS for every item type, tax per category, split payments, returns, receipts, cash drawer shifts | E0 (tasks 1–3) |
| E2 | Customers, store credit and loyalty points, re-engagement emails, liability report | E0 (tasks 5–7), E1 |
| E3 | Event calendar, registration, Swiss pairings with tiebreakers, top cut, fees through the POS, store screen, prize credit and attendance points | E1, E2 |
| E4 | Pricing and catalog sync: Scryfall for MTG singles, TCGCSV for sealed and other games, TCGCSV as Riftbound catalog, game enable page (Riftbound first) | E0; E1 for repricing |
| E5 | Card recognition, scanner intake, drawers and chaos stacks, binder tiers | E0, E7 (recognition); E1, E4 (intake, stacks, tiers) |
| E6 | Orders page, buylist/trade-ins, CSV import, stock count, nightly backups, auto-start, system page | E0 (backups, auto-start), E1, E2 |
| E7 | Image mirror | E0, E4 |
| E8 | Site and navigation: one site at the root, role-aware header, one login page, public pages (Visítanos, legal, product page), brand variants | E0 (tasks 6–7) |
| E9 | Eventos: public calendar for every kind of event, admin calendar, recurring series, private-event requests, import from Wizards and Play! Pokémon | E8, E3, E0 |
| E10 | Ludoteca: library of board games to play in the store, access fee through the POS, loans per table, copy care | E8, E1 |

## D1. One SKU table

Everything the store sells is a row in one `sku` table: price, stock, barcode, category, tax category. A single is a SKU pointing to card + condition + language + finish. A product (sealed, board game, accessory, drink, snack, food, service) is a SKU with category metadata. POS, online orders, loyalty, stock counts and reports use only SKUs.

## D2. Money in integer cents

All money is stored and sent over the API as integer centavos (`*_cents`), never floats. The frontend formats for display. Exchange rates and multipliers are not money and use exact decimal strings or basis points.

## D3. Tax per category

Each SKU category has a tax rate setting (IVA 16% by default; the store's contador sets the real rates, including 0% or IEPS where they apply).
- TCG products and other goods: shelf price = market price × pricing rule, then tax is added.
- Food catalog: staff enter the tax-inclusive customer price; the system derives the net amount and tax.
- Every label and screen shows the tax-included shelf price (Mexican consumer law, LFPC Art. 7 Bis). Legacy stock, sales, orders, trade-ins, the 4 test tournaments and the test customer are proof-of-concept data and are deleted at the E1 switch-over, not migrated.
- POS payment methods: cash, card terminal, transfer (store credit and points come with E2). One cash drawer for the store.

## D4. Store credit and loyalty points

- **Store credit:** granted by staff when accepting trade-ins (and refunds). Any bonus for taking credit instead of cash is decided manually at the counter. Pays up to 100% of a sale. Earns no points when spent.
- **Points:** 1 point = $1 MXN. Earn rate per category (from research: board games, accessories, food 5%; sealed TCG 2%; singles 1%), +10 per tournament attended, plus an extra bonus rate on the **cash portion** of a payment (default +2%, configurable). No points on spend paid with credit or points. Redeem up to 50% of a ticket.
- **Nothing expires.** Neither credit nor points.
- **Re-engagement emails** at 60, 120 and 180 days of inactivity (changed 2026-12-12 from the 6m/3m/1m/1w/1d expiry countdown), only to customers who opted in to marketing, with an unsubscribe link (LFPDPPP).
- Outstanding credit and points are reported as a liability.
- (E2) Points are redeemed as a ticket discount, not a payment, so IVA is charged on the reduced amount (LIVA Art. 7); store credit is a payment method. Tournament prize credit is store credit with its own reason, not a separate balance. Points are earned on tax-included amounts; 50 birthday points; 500-point cap per ticket; redemptions above 500 points need a one-time code emailed to the customer.

## D5. Prices, catalogs and images

- **MTG singles:** card data, images and prices from Scryfall.
- **Riftbound catalog:** TCGCSV is the card catalog source (sets, cards, numbers, rarity, images), replacing the TCGTracking-based adapter, whose catalog was missing Radiance, Legacy and most of Vendetta. Cards are keyed by TCGplayer product ID; existing card IDs are kept.
- **Sealed (all games) and other games' prices:** TCGCSV. Its per-set files mix singles and sealed, so all set files of an enabled game are downloaded.
- **Game support page:** enabling a game queues a one-time full download; disabling hides it and stops syncs but keeps the data.
- **Daily sync:** starts about 21:00 UTC (TCGCSV publishes about 20:00 UTC), checks `last-updated.txt` first, spreads requests over about one hour, retries failed files with backoff, keeps the last good prices for files that fail, and shows the failed file list with a retry action.
- **Price tables hold current prices only**, with 8 values per row: low, mid, high, market, and the previous value of each. Each day's raw files are zipped into an archive folder for later jobs; they are not queried by the app.
- **Image mirror (E7):** local copies are the source of truth, content-addressed by sha256 and never overwritten (a changed image is a new version). MTG from Scryfall `png` (745×1040, ~1.6 MB), other games' singles from the publisher source their adapter uses, sealed from TCGplayer `_in_1000x1000` (largest it serves); singles also get a TCGplayer copy as a backup source. WebP variants generated locally. ~205 GB total, under 2 days with per-host rate limits and a 5 MB/s bandwidth cap. Weekly ETag re-checks of a rotating slice.

## D6. Scanner intake, drawers and chaos stacks

- (2026-12-29) Each drawer/stack has a staff-chosen external label on the furniture plus a system internal code; staff choose the drawer when placing and can reassign when full. Labels print on the store's Brother QL-1110NWB.

- The fi-8170 scanner feed is the only intake input.
- Physical layout: drawers hold chaos stacks of about 100 cards from one game. Drawers and stacks have unique labeled IDs.
- Each SKU has a total count, and a per-stack count says how many copies are in which stack. Cards inside a stack are not ordered; staff search the stack by hand.
- Intake fills stacks below 50 cards first, then opens new stacks. Rebalancing keeps the stack ID and maps the newly added cards to it.
- Condition is set per card during batch review (default NM).
- A batch that fails checks (page count mismatch, double-feed) goes to the exception tray as a whole to be rescanned.
- Stack audits: rescan a stack, review differences, accept corrections.
- Binder tiers by TCG **market** price in MXN, falling back to mid when there is no market price: > $200 → special binder; > $1000 → super binder. A weekly report lists cards to move in either direction. (Changed from mid on 2026-12-12: on Riftbound, mid is set by one or two listings for rare cards, e.g. Kai'Sa Metal mid $10,000 vs market $2,739.)
- Online orders reserve the unit so it can't be sold at the counter while being pulled.
- **Card recognition (option B):** detect and straighten the card (OpenCV), search by image embedding (DINOv2-small, ONNX, runs locally on CPU), read the printed set code and collector number (RapidOCR) to pick the exact printing, and auto-accept only above thresholds calibrated on labeled real scans (target: ≥ 99.5% accepted precision). One endpoint serves the scanner intake and the webcam page. Chosen over improving pHash (0/8 correct on real scans) and over a paid cloud API (vendor and internet dependency).

## D7. Accounts and deployment

- Every account has a password. Customers register themselves, or staff create the account and the customer receives a one-time set-password link by email. Google sign-in is added later through a separate login-method table (E0 task 6c). Two-step login is not used for now (owner decision 2026-12-29).
- Staff accounts have roles: owner, employee.
- (E6) Trade-in credit bonus defaults to 130 % of the cash offer (setting). Backups go to a dedicated SATA HDD in the store server; local only, no off-site copy.
- (E3) Tournaments use MTR tiebreakers for every game; guest players allowed (no points or credit); placings paid in store credit by default.
- Email goes through an abstract sender; production uses Brevo's free tier via SMTP relay, swappable by configuration.
- The in-store kiosk uses public routes (card search, price lookup) and needs no login.
- Deployment for the MVP: local server with a Cloudflare Tunnel on `sectorseven.mx`; the tunnel forwards the whole app (frontend and API on the same host). Store devices use the server's local address so the POS works without internet. (Changed 2026-12-29, see D8: routes are gated by role, not by network.) The POS must keep working when the internet is down.

## D8. One site, role-aware navigation

- The site is one app at the root: everybody lands on the Sector Seven home page. Staff tools live under `/tienda/`, owner tools under `/tienda/admin/`, customer pages under `/cuenta/`; paths are Spanish. No page depends on knowing its URL; old paths redirect.
- The header shows only what the visitor may use (guest, customer, employee, owner); the API enforces it. One login page (`/entrar`) for staff and customers.
- Staff pages use the same shell and theme as the public site (the sidebar goes away).
- Brand: purple (`#5d00ff`) is the action colour; the lime logo variant (`#ceff05`) is a secondary accent for promotions, "nuevo" and event highlights. Mascot poses by mood (welcome, success, pack opening, table flip for errors).
- **Access is gated by user, not by network (2026-12-29).** Staff and owner pages work from anywhere with a staff login; every route has a role and the API enforces it. To make up for the exposure: staff sessions last 12 hours, login is rate-limited, and the audit log records the staff user and IP. Owner-only API routes live under `/api/v1/admin/` so an extra edge lock (e.g. Cloudflare Access) can be added later without code changes; not used for now.
- One address for everything: `sectorseven.mx`, staff area at `/tienda` (2026-12-29).
- Taller is in scope: the store sells 3D-printed inserts and parts (E8 R7).
- A per-action "in-store only" flag stays possible for specific actions (e.g. cash drawer), off by default.

## D9. Events calendar

- Every kind of event (tournaments, prereleases, casual nights, learn-to-play, ludoteca nights, private events) lives in one `event` table with an optional E3 tournament attached. E9 owns the calendar, series and pages; E3 owns play.
- MTG events are imported read-only from the Wizards Store & Event Locator data and Play! Pokémon events from the Pokémon event locator, matched by external id, every 6 hours. Neither publishes a supported API: adapters validate the response shape and stop on changes instead of guessing; manual entry is always possible.
- Public iCal feed of public events.

## D10. Ludoteca

- In-store board game library like El Duende's: an access fee per person (a `service` SKU sold at the POS), one game at a time per visit, copies tracked by code. Library copies are assets, never sale stock.
- Board game metadata from BoardGameGeek when a token is configured, otherwise by hand.
- In-store only (no take-home rentals). Access is $70 MXN per person and includes one free Calpis drink, added to the ticket at $0 so drink stock stays right (2026-12-29).

## D11. Staff emails and the Pokémon dev store (2026-12-29)

- Staff log in with a store-issued email; their customer account, if any, uses a personal email. No staff/customer switch on one login (E8 open question 2).
- Play! Pokémon import is developed against Kids Stop La Perla, `LocationGuid=2bb07894-ed89-2d9b-7824-108aeb86fbd9` (E9 open question 2). Wizards stays on Deathstar Games 13279.

## D12. Events setup (2026-12-29)

- Weekly events: seed two made-up example series (e.g. Riftbound Friday night, Commander Wednesday); the owner adds and edits the real ones in the admin calendar.
- Private events are accepted from launch, for the whole store. Bookable spaces: play area part A (8 seats), part B (16 seats), and the whole play area (24).
- Organized play for Riftbound, One Piece, Lorcana and SWU: imported later where an API exists; entered by hand until then.


## D13. One catalog source: TCGCSV for every game except MTG (2026-12-30)

**Decision (owner):** every game except Magic takes its catalog, sealed products, images, TCGplayer links and
prices from TCGCSV, the way Riftbound already does ("option A"). Magic stays on Scryfall (catalog, TCGplayer
ids and market prices; TCGCSV adds secondary prices and sealed, E4 task 8).

**Why:** maintainability. The alternative kept one adapter per game (pokemontcg.io, lorcanajson.org,
the-fab-cube on GitHub, YGOPRODeck, swu-db.com, Bandai TCG+) plus TCGCSV for prices: seven services with their
own formats and limits, and a matching layer between each catalog and TCGCSV products that would never be
perfect. pokemontcg.io had already broken (E0 task 9). TCGCSV publishes TCGplayer product ids, prices, images
and product URLs for free, has been stable, and our job already validates files, keeps the last good prices,
archives them and alerts. One source means card and price always come from the same product: nothing to match.

**Accepted costs:** less card detail for some games (TCGCSV's `ext…` columns are kept in `card.metadata.ext`);
TCGplayer's numbering, not always the printed code; one unofficial project for all non-MTG data (prices
already depended on it). Extra metadata from a game's own service may be added later for one field and one
game when a real need shows up, never as a second catalog.

**Rollout:** game by game. Pokémon first (2026-12-30, also replaces E0 task 9). Stock in the other games is
test data (owner 2026-12-30) and may be deleted when each game switches. The old adapters' catalog import and
TCGTracking are removed with E4 task 11 once every game is on TCGCSV.

## D14. Scryfall images kept as WebP 90; TCGCSV «Emparejar» review (2027-01-01)

**Decision (owner):** "Yes, store Scryfall images as WebP 90". The image mirror (E7) no longer keeps Scryfall's PNG
byte for byte: each download is re-encoded once as WebP quality 90 at the same size (745×1040, transparency kept),
and the PNG is not stored. Measured on 60 live originals: 928 KB PNG → 124 KB WebP, so the MTG mirror goes from
~100 GB to ~13.5 GB. TCGplayer JPGs (~63 KB) are kept as sent. The file is still named by the sha256 of what
Scryfall sent (re-checks, placeholders and dedup are unchanged); `image_version.stored_sha256` is the hash of the
kept file, used by `image_mirror_verify`, and `source_bytes` the downloaded size. PNGs kept before this change are
converted by the `image_variants` task. This amends E7 R4.4 ("never overwrite or delete an original") for Scryfall:
the WebP is the original from now on. The exact PNG can always be downloaded again.

**Decision (owner):** an «Emparejar» page (`/tienda/emparejar`, owner) lists MTG TCGCSV singles that no catalog card
holds the TCGplayer id of, so their TCGCSV price goes nowhere. Art cards, tokens/emblems, Jumpstart theme and minigame cards
and products without a number (~10,200 of ~13,400 on 2027-01-01) are sorted out by `kind` and hidden by default: "mostly art cards and
tokens, so we can ignore those". The games panel counts only the rest. A match gives the card the id (or the
etched id), the Scryfall sync keeps a manual id when Scryfall has none, and "Deshacer" removes it. Expected to be
used rarely; it exists to review whether any of them is worth fixing.

## D15. Buylist rates (2027-01-01)

**Decision (owner):** "We buy at 70% cash and 80 to 85% TCGplayer in store credit, except for the ones we post as we
pay full market", and the credit bonus is 15 % (not 30 %). So: cash offer 70 % of market (`buylist_default_buy_pct`
70 and the MTG pricing rule's buy multiplier 70 %), store credit = cash × 115 % (≈ 80.5 % of market). «Buscamos»
cards can be posted at **precio completo**: 100 % of market in cash (condition and language % still apply), and
credit equal to cash. The smaller «Buscamos» bonus % stays for other cards.

## D16. Price history in its own file (2027-01-01)

**Decision (owner):** the price history lives in its own SQLite file `data/history.db` next to `store.db` (attached to
every connection as `hist`), with numbered series instead of text keys: measured 15 bytes per point vs 106. It is not
in the nightly backup: a weekly copy on Sundays to the backup disk, newest 8 kept. Scryfall prices (which have no
history anywhere) are saved daily as `data/scryfall/archive/<day>.csv.gz` (copied nightly), so the history can be
rebuilt from files (TCGCSV day zips + Scryfall files). The TCGCSV day zips are kept forever: TCGCSV removed its own
archive, so ours is the only raw history.
