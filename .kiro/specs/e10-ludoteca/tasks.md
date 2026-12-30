# E10 Ludoteca — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Tasks 1–3 need only E8 task 2 (shell).

- [x] 1. Schema and library service
  - `library_game`, `library_copy`, `library_visit`, `library_loan`; `app/services/library.py` (lend, give back, availability, stats) with tests.
  - _R1, R4.2, R5.3_
  - Done 2026-12-30: `app/models/library.py`, `app/services/library.py`, migration b5d8e9fa0800; tests in `tests/test_library.py`.

- [x] 2. Library admin
  - `/tienda/ludoteca` Juegos and Copias tabs: create/edit games and copies, status changes, copy history; CSV import of titles and copies.
  - _R1, R5.1_
  - Done 2026-12-30: `/tienda/ludoteca` Juegos (editor + CSV import) and Copias (auto codes L001…, status, history).

- [x] 3. Public ludoteca pages
  - Public API with filters and availability; `/ludoteca` (info, rules, filters, grid) and `/ludoteca/:slug`; header and home links.
  - _R2_
  - Done 2026-12-30: `/ludoteca` (fee from the access SKU, Calpis, hours, rules accordion, filter chips, availability dot) and `/ludoteca/:slug`; header link and Juegos de mesa folder entry.

- [x] 4. Access fee and visits
  - Access SKU setting, POS "Ludoteca" quick button that opens a visit (people, table); Visitas de hoy tab.
  - _R3_
  - Done 2026-12-30: Access SKU created on first use ($70, setting `ludoteca_access_sku_id`), included drink setting (Calpis id to set), POS «🎲 Ludoteca» button adds access × people + drink at 100 % discount and opens the visit when the sale goes through; Visitas de hoy tab.

- [x] 5. Loans at the counter
  - En mesa tab: lend by code (scan or type), one-game rule with override, return with complete / missing pieces, closing-time flag.
  - _R4_
  - Done 2026-12-30: En mesa tab: lend by code, one game per table with override, return complete / faltan piezas, overdue flag after closing (events_open_hours) or from another day.

- [x] 6. BoardGameGeek fill (needs Q3)
  - XML API2 adapter with token, recorded fixtures, search-and-fill in the game editor.
  - _R1.3_
  - Done 2026-12-30: `app/library/bgg.py` (Bearer token, recorded XML fixtures), search-and-fill in the editor. Works once the owner registers a BGG app token (setting `bgg_api_token`); Q3 still open.

- [x] 7. Statistics
  - Most played, never played (30/90 days) in the staff tab.
  - _R5.2_
  - Done 2026-12-30: Estadísticas tab: most played / never played, 30 or 90 days, visits and people.

## Order

1 → 2 → 3 (public page live with the library), then 4 → 5 (running it at the counter), 6 and 7 any time after 2.
