# E13 Browse by URL — Design

## Routing
Frontend routes: `carta/*` (one component decides by segment count: 0 games, 1 game, 2 set, 3 card, 4 card+finish),
`sellado/*`, `producto/*` (one numeric segment = old id → redirect; else slug). Backend resolves, the frontend
never guesses.

## Data
- `card_set.slug` (`<game>/<set code part>`, unique) filled by the syncs and a script, like `card.slug`.
- `catalog_product.slug` (`<game>/<set part>/<name part>`), `sku.slug` for non-catalog products
  (`<category label part>/<name part>`), unique, `-2` on collision; filled on create/rename and by a script.

- `card.cost` (int, nullable, indexed with game): MTG `cmc` from the Scryfall bulk; TCGCSV `ext` EnergyCost (Riftbound),
  CostInk (Lorcana), Cost (One Piece, SWU), Level/Rank (Yu-Gi-Oh). Filled by both syncs and a backfill script.
- `app/catalog/attributes.py`: per game `{color: {label, values: {stored: display}}, cost: {label, source} | None,
  type: {label}}`. MTG colors are letters; others are stored words. `multicolor` = 2+ colors, `colorless` = none.
- Color match on the JSON `colors` column: "has all" = one `LIKE '%"U"%'` per color; `exact` adds `json_array_length = n`.

- Search syntax (R2c): `app/catalog/query.py`, a small tokenizer + recursive-descent parser (terms, `-`, `or`,
  parentheses, quotes) into a tree, compiled to SQLAlchemy conditions over `card` (+ `sku` for store extras). Keyword
  table per game decides what each key maps to. Needs from the Scryfall bulk (stored in `card.metadata`): `oracle_text`,
  `keywords`, `color_identity`, `power`, `toughness`, `loyalty`, `legalities` (only `legal`/`restricted` formats),
  `layout` (already); `cmc` → `card.cost`. Text and name matching use `LIKE` inside the page scope (a set or the
  in-stock list is small); whole-catalog `o:` uses the existing FTS table where possible.
- Color nicknames: the 10 guilds, 5 shards, 5 wedges, 5 colleges and 5 four-color names, as in Scryfall.

## API
- `GET /public/shop/browse/cards?game=&set=&in_stock=&color=&color_mode=&cost=&type=&finish=&treatment=&rarity=&condition=&price=&q=&sort=&page=` → tiles (reuses
  `_variant_tiles`), `total`, `facets` (finishes, treatments, rarities, conditions, colors, costs, types with counts and the game's labels);
  without `in_stock` the tiles include sold-out cards (`available: 0`, no price), `scope` (game/set
  names, symbol), or `{"not_found": …, "suggestions": [...]}`.
- `GET /public/shop/browse/sets?game=` → sets with in-stock counts; `GET /public/shop/browse/games`.
- Same three for sealed under `/browse/sealed…`. `GET /public/shop/products/by-slug?slug=`.
- `browse_cards` in `/public/shop/cards` gets `set`, `rarity`, `condition`, `price` so `/catalogo` can share it.

## Frontend
`BrowseCards.tsx` (game list, set list, set page with filter sidebar and chips; URL is the state), `BrowseSealed.tsx`,
`ProductPage` by slug; breadcrumbs with links; `cardPath`/`productPath` helpers.

## SEO
Head tags for `/carta/<g>`, `/carta/<g>/<s>`, `/sellado/…` (title «Dominaria United · Magic · Sector Seven», count
in the description); sitemap adds game and set pages that have stock.

## Testing
Path resolution per segment count, not-found suggestions, every filter alone and combined, page boundaries,
slug collisions for sets/products, old product id redirect, SEO head per new page.
