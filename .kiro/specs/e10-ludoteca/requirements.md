# E10 Ludoteca — Requirements

## Introduction

The ludoteca is Sector Seven's **library of board games customers can borrow to play in the store**, the same service El Duende offers: pay an access fee, pick a game from the shelf, play at a table, return it. E10 covers the public page that shows which games we have (with the filters that help a group choose), the access fee charged through the POS, tracking which copy is at which table, and caring for the copies (missing pieces, retirement).

Library copies are **store assets, not stock for sale**: they never count as inventory and never appear in the shop as buyable. Each library game can link to the same game's sale SKU ("¿Te gustó? Llévatelo").

Decisions referenced: D1 (SKUs), D3 (tax), D10 in `../DECISIONS.md`.

## Dependencies

| Needs | From |
|---|---|
| Site shell and `/ludoteca` paths | E8 |
| POS, `service` SKU category, receipts | E1 (done) |
| Customer accounts (optional, for history) | E0, E2 |
| Board game catalog data | this epic (BoardGameGeek or manual) |

## Current state (verified 2026-12-29)

- No library concept. Board games exist only as `sku` rows with category `board_game` (for sale).
- `service` SKU category exists (POS-only, never online).
- No board game metadata (players, duration, age, weight) in the catalog.

## Competitor reference (elduende.com.mx/ludoteca)

- Access fee: **$70 per person**, all day, any game in the library.
- 400+ games; filters: search by name/edition/language; players (2, 3–4, 5+); duration (short <30 min); language of the copy; how much text the game has ("sirve para saber si un juego en inglés se puede jugar"); in Spanish.
- Staff ("duendecillos") recommend and explain rules; food and drinks; "if you liked it, you can take it home".
- **7 house rules:** access fee; one game at a time; take care of the games; respect the space; clean your space (return every component); and others.

## Glossary

- **Library game:** a title in the ludoteca (e.g. *Azul*), with its metadata.
- **Copy:** a physical box of a library game, with a short code label (`L042`).
- **Loan:** a copy taken to a table during a visit.
- **Visit:** one or more people who paid the access fee for the day.

## Requirements

### R1. Library catalog

1. Staff SHALL add library games with: title, cover image, short description, players min–max, best player count, play time min–max, minimum age, complexity (1–5), text dependence (`none`, `some`, `heavy`), mechanics and themes (tags), and a link to the sale SKU when we also sell it.
2. Staff SHALL add copies per game with: code, language (`es`, `en`, `multi`, other), edition, condition, location (shelf), and status (`available`, `on_loan`, `missing_pieces`, `in_repair`, `retired`).
3. Metadata SHOULD be filled from BoardGameGeek by searching a title (when an API token is configured), and SHALL always be editable by hand.

### R2. Public ludoteca page

1. `/ludoteca` SHALL explain the service in the Sector Seven style: access fee, hours, what's included, the house rules (collapsible), and a "Ver los juegos" call to action.
2. THE page SHALL list library games with search (title, edition) and filters: players (exact number or 2 / 3–4 / 5+), play time (<30, 30–60, 60–120, 120+), language of the copy (Español, Inglés, Multi), text dependence ("sin texto" = playable in any language), complexity, and age.
3. Each game SHALL show cover, title, players, time, age, complexity, languages available, and whether a copy is free right now ("disponible", "en mesa", "fuera de servicio"), refreshed when the page loads.
4. `/ludoteca/:gameId` SHALL show the description, metadata, copies by language, and the sale link when we sell it.
5. Games with no copy available to lend (all retired) SHALL not be listed.

### R3. Access fee through the POS

1. THE access fee SHALL be a `service` SKU ("Acceso ludoteca", per person per day, $70 MXN IVA included by default) priced by the owner; staff sell it at the POS like any item, with the tax of its category.
4. Each access SHALL include one drink from a configured drink SKU (default: Calpis). Selling the access at the POS SHALL add that drink to the ticket at $0 so its stock goes down; staff MAY swap it for another drink in the "incluido" list, or remove it if the customer doesn't want it.
2. Optional settings SHALL allow: a time-limited fee (e.g. per 3 hours) instead of all day, and free access with a purchase above an amount or for members (E2, later).
3. A visit SHALL record the people count, the sale, and the table, so staff know who has paid today.

### R4. Loans at the counter

1. Staff SHALL lend a copy by scanning or typing its code and choosing the visit/table; the copy becomes `on_loan`.
2. THE system SHALL enforce "un juego a la vez" per visit, with a staff override.
3. Staff SHALL return a copy with a quick check: complete, or "faltan piezas" with a note (the copy becomes `missing_pieces`).
4. `/tienda/ludoteca` SHALL show copies on loan right now with table and time since checkout, and the day's visits.
5. At closing, copies still on loan SHALL be flagged.

### R5. Care and statistics

1. Staff SHALL see a copy's history (loans, returns, notes) and move it to `in_repair`, back to `available`, or `retired`.
2. THE system SHALL report the most played games and the never-played ones (last 30/90 days), to decide what to buy, retire or put on sale.
3. A library copy SHALL never count as sale inventory or in stock valuation; retiring a copy to sell it SHALL be done by creating a sale SKU (used board game) by hand.

## Open questions

1. ~~In-store only, or also take-home rental?~~ **Resolved 2026-12-29: in-store only.** No deposits, due dates or late fees.
2. ~~Fee~~ **Resolved 2026-12-29: $70 MXN per person (IVA included), and it includes one free Calpis drink.** Duration (all day vs hours) defaults to all day until decided; free-access rules (with purchase, members) stay optional settings, off.
3. **BoardGameGeek:** BGG's XML API now needs a registered application token. Register one for Sector Seven, or enter metadata by hand?
4. **Initial library:** how many games and copies at launch? A CSV import (title, language, copies) would save time if there are more than ~30.
