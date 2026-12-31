# E11 Card pages — Design

Implements `requirements.md`. Builds on the D13 catalog (TCGCSV + Scryfall) and the E4 finishes.

## Data

| Change | Detail |
|---|---|
| `card.treatment` (str, null) | Display text, e.g. «Showcase», «Borderless», «Showcase · Textured Foil». Stored, not computed per request |
| `card.treatment_tags` (JSON list) | Normalised tags for filters: `showcase`, `borderless`, `extended`, `textured`, `serialized`, `alt_art`, `full_art`, `promo`… |
| `card.print_group` (str, indexed) | Key that groups other printings (R4.4): `mtg:<oracle_id>`, `<game>:<normalised name>`, Pokémon `pokemon:<name>:<sha1(rules text)[:8]>` |
| `card_set.icon_path` | Local path of the cached SVG (`data/set-icons/<set>.svg`), MTG only |
| `stock_alert` | `id, customer_id, card_id, finish (null = any printing), print_group (for any), max_price_cents, include_premium, created_at, notified_at, removed_at` |

Migration `e7a8b9c0d100` adds the columns only (plain ADD COLUMN, no rebuild). `python -m scripts.refresh_print_groups` fills the TCGCSV games from the stored name and metadata; the Scryfall sync fills MTG (oracle_id). Both syncs keep them current. `card_set.icon_path` is the symbol file name, shared by sets that share a symbol (DMU, PDMU → `dmu`).

## Sources

- **Scryfall sync** (E4 task 8 code): read `oracle_id`, `frame_effects`, `border_color`, `full_art`, `promo_types`, `promo` and set `icon_svg_uri` (sets endpoint, once per new set). Treatment mapping: `showcase`→Showcase, `extendedart`→Extended Art, `border_color=borderless`→Borderless, `textured` in promo_types→Textured Foil, `serialized`→Serialized, `inverted`/`etched`… shown as text.
- **TCGCSV apply**: after `clean_name`, split trailing parentheses: `Name (Showcase) (Foil Etched)` → name «Name», words «Showcase», «Foil Etched». Known words per game in `app/catalog/treatments.py`; finish words (Foil, Holofoil) are dropped because finish comes from `subTypeName`. **Unknown parentheses stay part of the name** (and so of the group key): for some games they are the card (FaB pitch «(Red)», One Piece character names, Pokémon «(Delta Species)»). This errs towards not grouping rather than merging different cards.

## API

- `GET /public/shop/card?id=&finish=`: adds `finish` (chosen), `finishes` (list with price, stock, sold_out), `treatment`, `set: {code, name, icon_url}`, `other_printings: [{card_id, finish, set, number, treatment, price, in_stock, image}]` ordered in-stock first then by price, `counts: {available, total}`, and `jsonld` (R7).
- `GET /public/shop/cards` (list): one item per in-stock variant (card + finish) instead of per card; adds `finish`, `treatment`, `foil` (bool) for the chip and sheen; filter `treatment=`.
- Alerts: `GET/POST/DELETE /public/me/alerts` (customer), `GET /api/v1/alerts/demand` (staff).
- Set icons: `GET /api/v1/public/catalog/set-icons/<icon_path>.svg` (name checked against `^[a-z0-9_-]{1,40}$`, served with `Content-Security-Policy: default-src 'none'; sandbox`, cached a week). Downloaded by the Scryfall job from `/sets` (only missing files; one request a day after the first run).

## Stock-alert trigger

As built (`app/services/stock_alerts.py`, job `stock_alerts` every 10 min): no hook in `inventory.apply`. Each open
alert stores `seen`, the matching variants in stock online at the last check (at creation: what's already in stock,
so it doesn't fire at once). The job recomputes the matches and emails when a variant appears that wasn't in `seen`;
that covers receiving, scan batches, returns and online-quantity changes alike. One email per customer per run lists
every match (template `stock_alert`), then those alerts are closed (`notified_at`) until the customer asks again.
«Any printing» drops serialized variants and those above `stock_alert_premium_multiplier` (default 3) × the
cheapest match; `max_price_cents` applies to our price. Each line has a signed «ya no me avises» link
(`/avisos/quitar?t=`, `POST /api/v1/public/stock-alerts/remove`). Customer endpoints: `GET/POST /public/me/alerts`,
`DELETE /public/me/alerts/{id}`; staff: `GET /api/v1/customers/stock-alerts/demand` (Dashboard «Más buscadas»).

## Frontend

- `ShopCard.tsx`: title with `SetSymbol`, treatment/finish badge, finish switcher (links), sold-out state, «Otras impresiones» list (`PrintingRow`), collapsed group, «Avísame» buttons with a small explainer (`<details>`), JSON-LD `<script>` from the API.
- `CardImage` gets `foil` prop → sheen layers (`.s7-foil::before/::after` gradients with `mix-blend-mode: color-dodge`, pointer position via CSS variables, `@media (prefers-reduced-motion)` disables movement).
- Shop list tiles: finish and treatment chips; foil tiles get the sheen.
- Mi cuenta: «Mis alertas». Staff: «Más buscadas» card in Productos or Dashboard.

## Testing

Unit: treatment parsing per game on real names; print_group keys (Pokémon same-name different-card); alert matching (variant, any printing, premium cut, max price, once only). API: card page payload (finishes, other printings order, counts, JSON-LD). Browser: card page with foil vs normal, collapsed list, phone layout, reduced motion.

## Risks

| Risk | Mitigation |
|---|---|
| TCGCSV treatment words vary | Known-word list per game; unknown kept verbatim; review list on the games panel |
| Name grouping merges different cards | Rules-text fingerprint for Pokémon; MTG uses oracle_id; spot-check reports |
| Alert emails look like spam | Explicit opt-in per alert, one email per run, remove link, respects opt-out |
| One tile per variant multiplies the list | Only in-stock variants are listed; sort and filters unchanged |
