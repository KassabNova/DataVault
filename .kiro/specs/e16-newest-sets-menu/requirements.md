# E16 Newest sets in the TCG menu — Requirements

Owner idea (2027-01-01): show each game's 3 newest sets in the header TCG menu. Concern: "this will require constant
work to keep up with releases". It SHALL not: the list is picked automatically from the set data the daily syncs
already bring in (Scryfall for MTG, TCGCSV for the rest), and the owner only steps in when the rule picks something
wrong.

## R1. Which sets
1. Per enabled game, the menu SHALL show the 3 newest **main sets** released on or before today (store time).
2. A main set is one with at least 100 cards in the catalog and at least one sealed product, whose name is not a side
   product. Side products by name (case-insensitive): tokens, promos, commander, bundle(s), deck, starter, kit,
   collection, celebration, miscellaneous, quest, release event, exclusives, judge, art series, minigame, jumpstart,
   secret lair.
   - Checked against the live catalog on 2027-01-01: MTG → Star Trek, Reality Fracture, …; Riftbound → Radiance,
     Vendetta, Unleashed; Pokémon → ME06 Delta Reign, ME05 Pitch Black, …; One Piece → OP18, EB05, OP17; Lorcana →
     Hyperia City, Attack of the Vine!, Wilds Unknown.
3. Upcoming: a main set released within the next `menu_upcoming_days` (default 30) SHALL appear first with
   «Preventa» when the store has a sealed product of it in stock; otherwise it's hidden until release day.
4. The owner MAY pin or hide a set per game in Configuración (e.g. pin a Commander set, hide a set the store doesn't
   carry). Pins and hides are the only manual part; a new release needs no action.
5. The list SHALL refresh daily after the syncs (and when the owner pins or hides), not on every page view.

## R2. Menu
1. Each game entry in the TCG menu SHALL list its sets under Sets / Cartas / Sellado: set symbol, name, and
   «Preventa» / «Nuevo» (released in the last 30 days).
2. Each set links to `/carta/<game>/<set>?in_stock=1` (E13), with a small «Sellado» link to `/sellado/<game>/<set>`.
3. Mobile: the same list inside the game's section of the menu drawer.
4. The home page's games area MAY reuse the same list («Lo más nuevo»).
