# E10 Ludoteca — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Tasks 1–3 need only E8 task 2 (shell).

- [ ] 1. Schema and library service
  - `library_game`, `library_copy`, `library_visit`, `library_loan`; `app/services/library.py` (lend, give back, availability, stats) with tests.
  - _R1, R4.2, R5.3_

- [ ] 2. Library admin
  - `/tienda/ludoteca` Juegos and Copias tabs: create/edit games and copies, status changes, copy history; CSV import of titles and copies.
  - _R1, R5.1_

- [ ] 3. Public ludoteca pages
  - Public API with filters and availability; `/ludoteca` (info, rules, filters, grid) and `/ludoteca/:slug`; header and home links.
  - _R2_

- [ ] 4. Access fee and visits
  - Access SKU setting, POS "Ludoteca" quick button that opens a visit (people, table); Visitas de hoy tab.
  - _R3_

- [ ] 5. Loans at the counter
  - En mesa tab: lend by code (scan or type), one-game rule with override, return with complete / missing pieces, closing-time flag.
  - _R4_

- [ ] 6. BoardGameGeek fill (needs Q3)
  - XML API2 adapter with token, recorded fixtures, search-and-fill in the game editor.
  - _R1.3_

- [ ] 7. Statistics
  - Most played, never played (30/90 days) in the staff tab.
  - _R5.2_

## Order

1 → 2 → 3 (public page live with the library), then 4 → 5 (running it at the counter), 6 and 7 any time after 2.
