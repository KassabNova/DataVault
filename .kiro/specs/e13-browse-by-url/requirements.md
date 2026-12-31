# E13 Browse by URL — Requirements

Owner idea (2026-12-31): "manually edit the url to show all the cards that match that category … use the url to
travel". Decisions: only what's in stock; English query parameters (like `/catalogo`); sealed and readable product
URLs included. `/carta` lists the games (assumed; the owner didn't answer that question). Follow-up the same day:
"if someone manually removes the in stock query param, it should show the whole set, grayed out by the cards we
dont have", and per-game filters by color, cost and type with a shared middle ground.

Builds on the readable card URLs (`card.slug`, `/carta/<game>/<set>/<number>-<name>[/<finish>]`).

## R1. Singles tree
1. `/carta` SHALL list the enabled games that have singles in stock, with counts.
2. `/carta/<game>` SHALL list that game's sets with singles in stock (newest first): symbol, name, year, variants in stock; plus the game's popular cards.
3. `/carta/<game>/<set>` SHALL list the set's cards (same tiles as the catalog: one per card + finish, a price row per condition).
   - With `in_stock=1`, only variants in stock. Every link the site generates includes `in_stock=1`.
   - Without it (someone removes it by hand), the whole set in collector order; cards we don't have are grayed out with «Agotado» and «Avísame» (E11), and show no price.
4. A segment that matches nothing SHALL show «No encontramos ese juego/set» with the closest matches, not an empty page.
5. Existing card and finish URLs stay as they are.

## R2. Filters in the query (English, combinable, shareable)
| Param | Values |
|---|---|
| `finish` | foil, cold, reverse, … (`normal` too) |
| `treatment` | tags: showcase, borderless, alternate_art, … |
| `rarity` | as stored per game |
| `condition` | NM, LP, MP, HP, DMG (copies in that condition) |
| `price` | `100-500`, `-500`, `100-` (pesos) |
| `q` | text within the page's scope |
| `sort` | `number` (set default), `name`, `price_asc`, `price_desc`, `popular`, `new` |
| `page` | 1, 2, … (48 per page) |
| `in_stock` | `1` = only what we have (see R1.3) |
| `color` | comma list, e.g. `u,r`; card has all of them. `colorless`, `multicolor` too |
| `color_mode` | `exact` = exactly those colors (MTG «Izzet» = `color=u,r&color_mode=exact`) |
| `cost` | `3`, `2-4`, `6-` (6 or more) |
| `type` | comma list of the game's types, e.g. `creature,instant` |
1. Unknown values SHALL be ignored, not errors. Filters SHALL update the URL as they're clicked.
2. The page SHALL show the active filters as removable chips and the result count.

## R2b. Game attributes: one shared model, per-game names
1. Every game SHALL expose the same three filters, named the way its players say them:

| Game | `color` = | `cost` = | `type` = |
|---|---|---|---|
| Magic | Color (W U B R G; Blanco, Azul, Negro, Rojo, Verde) | Valor de maná (Scryfall `cmc`) | Tipo (Creature, Instant, …) |
| Riftbound | Dominio (Fury, Calm, Mind, Body, Chaos, Order) | Energía | Tipo (Unit, Champion Unit, Spell, Gear, …) |
| Pokémon | Tipo de energía (Fire, Water, …) | — (not offered) | Etapa / clase (Basic, Stage 1, Supporter, …) |
| Lorcana | Tinta (Amber, Amethyst, …) | Costo de tinta | Tipo (Character, Action, Item, Location) |
| One Piece | Color | Costo | Tipo (Character, Event, Leader, Stage, DON!!) |
| Star Wars: Unlimited | Aspecto (Vigilance, Heroism, …) | Costo | Tipo (Unit, Event, Leader, Upgrade, Base) |
| Yu-Gi-Oh! | Atributo (DARK, LIGHT, …; Spell / Trap) | Nivel / Rango | Tipo (Effect Monster, Normal Spell, …) |
2. Values SHALL come from the stored catalog (`card.colors`, `card.card_type`, a new numeric `card.cost`), shown with the counts of the current page scope; a game without cost hides that filter.
3. Adding a game SHALL mean one entry in the attributes table (labels, value names, where cost comes from).

## R3. Sealed tree
1. `/sellado`, `/sellado/<game>`, `/sellado/<game>/<set>` SHALL work like R1 for sealed products in stock, with `q`, `type` (booster box, bundle, …), `price`, `sort`, `page`.

## R4. Readable product URLs
1. Catalog-based products (sealed): `/producto/<game>/<set>/<name>`, e.g. `/producto/mtg/dmu/play-booster-display`.
2. Other products (accessories, hobby, board games, Taller): `/producto/<category>/<name>`, e.g. `/producto/accesorios/playmat-s7`.
3. Stored, unique slugs (collisions get `-2`); the old `/producto/<id>` keeps working and redirects.

## R5. Moving around
1. Card and product pages: the breadcrumb is links (Inicio / Magic / Dominaria United / #369); the set name and symbol link to the set.
2. `/catalogo?game=<g>` links to `/carta/<g>` («Explorar por set»); the header TCG folder can list games pointing to `/carta/<g>`.
3. Canonical URLs, sitemap and SEO head tags cover the new pages (game and set pages get their own titles).

## Out of scope
Cards not in stock (owner: only in stock), cross-set «all printings» page (the card page has it), English page copy.
