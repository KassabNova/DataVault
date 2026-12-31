# E11 Card pages — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`.

- [x] 1. Treatments, print groups and set icons (data)
  - Migration: `card.treatment`, `card.treatment_tags`, `card.print_group` (index), `card_set.icon_path`; backfill print_group.
  - Scryfall sync: oracle_id → print_group, treatment from frame_effects/border/promo types, set icons cached to `data/set-icons/`.
  - TCGCSV apply: parenthesis parsing with `app/catalog/treatments.py`; Pokémon rules-text fingerprint.
  - Tests on real names per game. Record coverage (cards with a treatment, groups with >1 printing) in the notes.
  - _R2, R3, R4.4_

- [ ] 2. Card page: variants and other printings
  - `/public/shop/card` payload (finish, finishes, treatment, set, other_printings, counts); `ShopCard.tsx` title with symbol, badge, finish switcher, sold-out state, «Otras impresiones» with collapsed sold-out list.
  - _R1.1, R1.2, R1.4, R3, R4_

- [ ] 3. Shop list per variant with chips and foil effect
  - `/public/shop/cards` one item per in-stock variant; finish and treatment chips; treatment filter; `CardImage` sheen for foil (reduced motion respected).
  - _R1.3, R2.3, R5_

- [ ] 4. Stock alerts («Avísame»)
  - `stock_alert` table, customer endpoints, Mi cuenta «Mis alertas», trigger from inventory changes, `stock_alerts` job with one email per customer per run, premium cut setting, staff demand list.
  - _R6_

- [ ] 5. schema.org Product blocks
  - JSON-LD on card and product pages; check with Google's Rich Results test.
  - _R7_

## Order

1 → 2 → 3, then 4 and 5 in any order.
