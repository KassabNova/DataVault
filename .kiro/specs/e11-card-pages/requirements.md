# E11 Card pages: printings, treatments, foil effect and stock alerts — Requirements

## Introduction

Customers should see each printing of a card the way they'd look for it: normal and foil as separate items
with their own price and stock, the treatment (Showcase, Borderless, Textured Foil…), the set symbol, and every
other printing of the same card, cheapest first. When a printing is sold out they can ask to be told when it
comes back. Reference: TCG Wolf (tcgwolf.com) card pages, analysed 2026-12-31 from a page the owner pasted.

Decisions referenced: D13 (TCGCSV for every game except MTG; Scryfall for MTG).

## Dependencies

| Needs | From | Used for |
|---|---|---|
| Cards, sets, `current_price` per finish, SKUs per (card, condition, language, finish) | E1, E4 | Prices and stock per printing and finish |
| Scryfall sync, TCGCSV sync | E4 tasks 8, 9 | Treatment data and set icons |
| Customer accounts and email | E0, E2 | Stock alerts |
| Shop pages, `CardImage`, design tokens | E8 | Layout and look |

## Glossary

- **Printing:** one card in one set with one collector number (our `card` row).
- **Finish:** normal, foil, cold, reverse, first… (E4, 11 values); priced and stocked separately.
- **Variant:** printing + finish. The unit a customer buys.
- **Treatment:** how the printing looks: Showcase, Borderless, Extended Art, Textured Foil, Phyrexian, Alternate Art, Full Art, Serialized…
- **Other printings:** the same card (same game, same rules) in other sets or treatments.

## Requirements

### R1. One page and one tile per variant

1. Each variant SHALL have its own URL (`/carta?id=<card>&finish=<finish>`; without `finish` the cheapest available finish, else normal) that can be shared.
2. The card page SHALL show the title as «Nombre 〔símbolo del set〕 (número)», a badge with treatment and finish («Showcase / Foil»), the price of the shown finish, stock by condition, and buttons to switch to the card's other finishes (each with its price, greyed out when sold out).
3. The shop list SHALL show one tile per variant in stock, with a finish chip (Foil, Cold Foil, Reverse Holo, 1st Edition…) and a treatment chip when there is one.
4. A sold-out variant SHALL show «Agotado», a disabled buy button and the note «Esta versión no está disponible. Abajo puedes ver si hay otras.»

### R2. Treatments

1. MTG treatments SHALL come from Scryfall (`frame_effects`, `border_color`, `full_art`, `promo_types`, `finishes`) and be stored on the card.
2. TCGCSV games' treatments SHALL be read from the product name's parentheses (e.g. «(Alternate Art)», «(Showcase)», «(Signature)», «(Overnumbered)») with a per-game list of known words; unknown words stay part of the name, not guessed as a treatment.
3. Treatment SHALL be a filter in the shop list.

### R3. Set symbols

1. MTG sets SHALL show Scryfall's set icon (SVG), cached locally (no hot-linking at page view).
2. Sets without an icon (TCGCSV games) SHALL show the set code in a small badge instead.

### R4. Other printings

1. The card page SHALL list «Otras impresiones»: the same card in every other printing and finish of the same game, cheapest first, with thumbnail, set symbol, number, treatment, finish, price and «Agotado» when there's no stock.
2. Variants in stock SHALL be listed first; sold-out ones SHALL be collapsed behind «Mostrar N no disponibles» with greyscale thumbnails.
3. A summary SHALL say «Hay X disponibles de Y».
4. «Same card» SHALL be: MTG by Scryfall `oracle_id`; Riftbound, Lorcana, One Piece, SWU, FaB and Yu-Gi-Oh by game + normalised name; Pokémon by game + name + rules-text fingerprint (several different Pokémon cards share a name).

### R5. Foil effect

1. Foil finishes SHALL show a light sheen over the card image (big image and thumbnails); non-foil SHALL show none.
2. The sheen MAY follow the pointer or device tilt; it SHALL be off when the user prefers reduced motion, and it SHALL NOT need a second image.

### R6. Stock alerts («Avísame»)

1. A logged-in customer SHALL be able to ask for an alert on one variant, or on «cualquier impresión» of the card, optionally with a maximum price.
2. «Cualquier impresión» SHALL leave out premium printings (serialized, very expensive: above a setting, default 3× the cheapest) unless the customer adds them one by one.
3. WHEN stock of a watched variant goes from 0 to more than 0 (receiving, scan intake, returns), THE system SHALL email the customer once, and SHALL not email again until they renew the alert.
4. Customers SHALL see and remove their alerts in Mi cuenta; staff SHALL see the most wanted cards (a demand list) in the staff area.
5. Alerts SHALL respect the customer's email opt-out; an alert is an explicit request, so it's sent even without marketing consent, and each email has a link to remove the alert.

### R7. Search engines

1. Card and product pages SHALL include a schema.org `Product` block with name, image, price in MXN, availability and condition, rendered on the page so crawlers see it.

## Out of scope

Card-level rulings and legality, deck building, price history charts (E4 R5 later), shipping (the store is pickup only), Japanese Pokémon.
