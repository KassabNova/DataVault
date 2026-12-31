# E13 Browse by URL — Tasks

- [x] 1. Set and product slugs (migration, fill script, syncs and product create/rename keep them), `/producto/<slug>` with old-id redirect. _R4_
- [x] 2a. Game attributes: `card.cost` (migration, MTG cmc + TCGCSV ext, backfill), `app/catalog/attributes.py` with the per-game labels. _R2b_
- [x] 2b. Search syntax: Scryfall fields into `card.metadata`/`card.cost`, `app/catalog/query.py` parser and compiler, per-game keyword table, «¿Cómo buscar?» page. Tests per keyword, negation, `or`, parentheses, unknown keywords. _R2c_
- [ ] 2. Browse API for singles (incl. `in_stock`, whole-set mode, color/cost/type) (games, sets, set page with filters and facets, not-found suggestions); `/catalogo` shares the filters. _R1, R2_
- [ ] 3. `/carta`, `/carta/<game>`, `/carta/<game>/<set>` pages with filter sidebar, chips, paging; links from breadcrumbs, set names and `/catalogo`. _R1, R2, R5_
- [ ] 4. Sealed tree `/sellado/…`. _R3_
- [ ] 5. SEO head tags and sitemap for the new pages. _R5.3_

Order: 1 → 2 → 3, then 4 and 5.

Notes (2026-12-31): 1, 2a, 2b done. Migration edf4a5b6c700 (card_set.slug, sku.slug, card.cost); `scripts.fill_card_slugs` fills card/set/product slugs and TCGCSV costs; syncs keep them. Product slugs: sealed from the catalog `<game>/<set>/<name>`, others `<category>/<name>`; kept on rename. Yu-Gi-Oh has no cost (TCGCSV gives no level). The syntax already drives `/public/shop/cards?q=` (catalog search box) and returns `unknown`; help page `/ayuda/busqueda` (es/en).
