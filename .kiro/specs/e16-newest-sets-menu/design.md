# E16 Newest sets in the TCG menu — Design

- `app/catalog/newest_sets.py`: `main_set(set, card_count, sealed_count)` (R1.2 rule, patterns in one list),
  `pick(db, game, today)` → upcoming (R1.3) + newest 3 main sets, applying pins/hides.
- Cached result in setting `menu_newest_sets` (JSON per game) written by job `menu_newest_sets` (daily, after the
  TCGCSV and Scryfall syncs) and on pin/hide changes. Pins/hides in setting `menu_set_overrides`
  (`{"mtg": {"pin": ["mtg:tdm"], "hide": []}}`).
- Card and sealed counts from `card` and `catalog_product` grouped by `set_id`; «in stock» for preorders from SKUs.
- `GET /public/shop/home` (already feeds the folder menu through `ShopDataProvider`) gains `newest_sets: {game: [{slug, name, icon, badge}]}`.
- Owner UI: Configuración → Tienda online: per game, the current picks with «Fijar» / «Ocultar», and a search to pin
  another set.
- Frontend: `FolderNav.tsx` TCG entries render the list; mobile drawer the same.
- Tests: the rule on a fixture of real set names per game (the live examples in R1.2), upcoming with and without
  stock, pins and hides.
