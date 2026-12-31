# E11 Card pages — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`.

- [x] 1. Treatments, print groups and set icons (data)
  - Migration: `card.treatment`, `card.treatment_tags`, `card.print_group` (index), `card_set.icon_path`; backfill print_group.
  - Scryfall sync: oracle_id → print_group, treatment from frame_effects/border/promo types, set icons cached to `data/set-icons/`.
  - TCGCSV apply: parenthesis parsing with `app/catalog/treatments.py`; Pokémon rules-text fingerprint.
  - Tests on real names per game. Record coverage (cards with a treatment, groups with >1 printing) in the notes.
  - _R2, R3, R4.4_
  - Done 2026-12-31 (21fb504 + fix). Live after `refresh_print_groups` and a Scryfall run: MTG 108,885 cards, 23,754 with a treatment, 36,121 groups (572 cards Scryfall doesn't list keep no group); Pokémon 3,417 treated / 3,508 groups with reprints; Yu-Gi-Oh 6,951 / 10,004; SWU 5,338 / 2,566; One Piece 1,568 / 1,499; Lorcana 403 / 702; Riftbound 382 / 366; FaB 765 / 2,538. 963 MTG sets linked to 341 symbol files. Sheoldred, the Apocalypse groups all 9 printings (DMU, PDMU, SDS).

- [x] 2. Card page: variants and other printings
  - `/public/shop/card` payload (finish, finishes, treatment, set, other_printings, counts); `ShopCard.tsx` title with symbol, badge, finish switcher, sold-out state, «Otras impresiones» with collapsed sold-out list.
  - _R1.1, R1.2, R1.4, R3, R4_

- [x] 3. Shop list per variant with chips and foil effect
  - `/public/shop/cards` one item per in-stock variant; finish and treatment chips; treatment filter; `CardImage` sheen for foil (reduced motion respected).
  - _R1.3, R2.3, R5_

- [x] 4. Stock alerts («Avísame»)
  - `stock_alert` table, customer endpoints, Mi cuenta «Mis alertas», trigger from inventory changes, `stock_alerts` job with one email per customer per run, premium cut setting, staff demand list.
  - _R6_

- [x] 5. schema.org Product blocks
  - JSON-LD on card and product pages; check with Google's Rich Results test.
  - _R7_
  - As built: nginx server-side include in `index.html` asks `GET /api/v1/public/seo/head/<path>` for title, description, canonical, Open Graph and JSON-LD (`Product` on cards and products, `Store` on the home), so crawlers that don't run JavaScript see them too; `/sitemap.xml` (in-stock variants and products), `robots.txt`. URLs use `TCG_PUBLIC_BASE_URL`: set it to https://sectorseven.mx before go-live, then run Google's Rich Results Test on a card page.

## Order

1 → 2 → 3, then 4 and 5 in any order.
