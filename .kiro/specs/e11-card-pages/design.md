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

Migration backfills `print_group` for existing cards (MTG from `external_ids.scryfall` → needs oracle_id, filled on the next Scryfall sync; until then MTG falls back to the name key).

## Sources

- **Scryfall sync** (E4 task 8 code): read `oracle_id`, `frame_effects`, `border_color`, `full_art`, `promo_types`, `promo` and set `icon_svg_uri` (sets endpoint, once per new set). Treatment mapping: `showcase`→Showcase, `extendedart`→Extended Art, `border_color=borderless`→Borderless, `textured` in promo_types→Textured Foil, `serialized`→Serialized, `inverted`/`etched`… shown as text.
- **TCGCSV apply**: after `clean_name`, split trailing parentheses: `Name (Showcase) (Foil Etched)` → name «Name», words «Showcase», «Foil Etched». Known words per game in `app/catalog/treatments.py`; finish words (Foil, Holofoil) are dropped because finish comes from `subTypeName`. The rest become `treatment`.

## API

- `GET /public/shop/card?id=&finish=`: adds `finish` (chosen), `finishes` (list with price, stock, sold_out), `treatment`, `set: {code, name, icon_url}`, `other_printings: [{card_id, finish, set, number, treatment, price, in_stock, image}]` ordered in-stock first then by price, `counts: {available, total}`, and `jsonld` (R7).
- `GET /public/shop/cards` (list): one item per in-stock variant (card + finish) instead of per card; adds `finish`, `treatment`, `foil` (bool) for the chip and sheen; filter `treatment=`.
- Alerts: `GET/POST/DELETE /public/me/alerts` (customer), `GET /api/v1/alerts/demand` (staff).
- Set icons: served from `/set-icons/<set>.svg` by the frontend web server (static, cached).

## Stock-alert trigger

`inventory.apply` already sees every stock change. After commit of a change that takes a SKU from 0 to >0, enqueue `(card_id, finish)`; the `stock_alerts` job (every 10 min) matches alerts (variant, or print_group with price and premium rules), emails with the `stock_alert` template, and sets `notified_at`. Batching keeps a scan batch of 100 cards from sending 100 separate emails to one person (one email per customer per run listing all matches).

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
