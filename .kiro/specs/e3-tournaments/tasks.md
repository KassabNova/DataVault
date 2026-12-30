# E3 Tournaments — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`. Tasks 1–2 have no dependencies; the rest need E1 and E2.

- [x] 1. Swiss engine
  - `app/tournaments/swiss.py`: standings with tiebreak profiles (`mtr`, `pokemon`), Swiss pairing (seeded round 1, score groups, rematch avoidance with DFS and fallback, bye rules), suggested rounds, bracket seeding, final places, prize split.
  - Tests: hand-worked standings, exhaustive small-case pairing checks, random events 8–64 players.
  - _R4, R5.3, R5.4, R6, R8.4_
  - Notes (2026-12-29): `app/tournaments/swiss.py`: exact-Fraction MTR standings (byes out of opponent averages, dropped players still opponents, double loss), `pokemon` profile (25 % floor, OOMW), seeded round 1, bye to lowest-ranked with fewest byes, DFS pairing that adds rematches only when no rematch-free pairing exists (capped at 200k steps per level), suggested rounds, seed order/bye brackets, final places, exact prize split. 15 tests incl. random 8–64 player events and 8 players × 7 rounds (finds the round-robin).

- [x] 2. Schema (together with E9 task 1: `event` table, `tournament.event_id`; `event_series` lives in E9)
  - `event_series`, rebuilt `tournament` / `tournament_player` / `tournament_round`, new `tournament_match`, `prize_rule`, `tournament_prize` (old rows already deleted at the E1 switch-over).
  - Rewire the current staff page to the new tables so it keeps working.
  - _R11_
  - Notes (2026-12-29): migration a7c4e5f6b100 (one migration for both epics). New `event_space` (with `parent_id` for parts: Zona completa 24 = A 8 + B 16, seeded), `event_series` (two example series seeded, D12), `event`, `event_signup`, `external_event`, `private_event_request`; `tournament` rebuilt with `event_id` (required), `kind`, rounds config, `public_code`; `tournament_player` (status, payment, customer), `tournament_round`, `tournament_match`, `prize_rule`, `tournament_prize`; `sale_line.tournament_player_id`. The migration refuses to run if the old tournament tables have rows (they were emptied at the E1 switch-over). `routers/tournaments.py` rewired onto the new tables with the Swiss engine, same response shape, so the current staff page works; creating a tournament creates its event. Shop home lists upcoming public events (next 21 days) from `event`.

- [x] 3. Event management API
  - Create/edit/cancel events and series, registration (customer or guest), check-in, drop, late registration rule, waiting list; series generation job.
  - _R1.1, R1.2, R1.4, R2_
  - Done 2026-12-29: online sign-up for `signup_mode=tournament` events (tournament created on first sign-up or by staff `POST /tournaments/for-event/{eid}`), statuses registered/checked_in/waitlist/cancelled/dropped, waiting list promotion on cancel or larger cap, check-in, late registration, `PATCH /tournaments/{id}` settings, cancel. Event/series CRUD lives in E9 (`/events`, `/event-series`).

- [x] 4. Rounds and results API
  - Pair next round (Swiss or bracket), swap, undo pairing, results entry and edit lock, standings with CSV, timer, complete with final places.
  - _R4, R5, R6, R10.2_
  - Done 2026-12-29: Swiss, Swiss + top cut (power-of-two cut, bracket seeded from standings, no draws) and single elimination; swap two players, undo the current pairing, timer (start/pause/resume/add/reset, `GET /timer`), standings CSV, complete with final places from the bracket.

- [x] 5. Fees through the POS
  - Entry SKU per event, `sale_line.tournament_player_id`, charge endpoint, paid/unpaid on sale, void and return; waive with reason; fee summary.
  - _R3_
  - Done 2026-12-30: app/tournaments/fees.py (entry SKU per event created on first use and kept at the fee; check_lines refuses paid/waived/duplicate/wrong-SKU; paid on sale, unpaid on void and on return of that line). `GET /tournaments/entries/unpaid`, `GET /tournaments/{id}/fees`, `POST /tournaments/{id}/players/{pid}/waive` (reason, null undoes; audit). POS «🏆 Inscripciones» dialog (also `/tienda/caja?torneo=ID`), torneo page: pago column with exentar, «Cobrar inscripciones», fee summary.

- [x] 6. Prizes and attendance points
  - Prize plan and preview, pay as E2 ledger entries (once), guests handling; attendance points on completion (once per player).
  - _R8, R9_
  - Done 2026-12-30: app/tournaments/prizes.py. Rules per place range: fixed credit or `pct_of_fees` (share of collected entries per place, largest remainder), plus product text; overlaps and >100 % refused. `GET /tournaments/{id}/prizes`, `PUT …/prizes/rules`, `POST …/prizes/pay` (once; guests must be linked via `POST …/players/{pid}/link` or skipped = recorded without credit; E2 ledger `tournament_prize`, audit). Attendance points on complete (played ≥1 round, linked customer, once per player via attendance_awarded_at) and on linking after completion. UI: Premios tab. Prize templates per series not done.

- [x] 7. Staff UI
  - Torneos page rewrite: calendar list, create (single/recurring), event tabs (players, rounds with keyboard results, standings, prizes).
  - _R1–R6, R8_
  - Done 2026-12-30: `pages/tournaments/TournamentsPage.tsx` at `/tienda/torneos` replaces `pages/Tournaments.tsx`: calendar tournament events (Preparar/Abrir), torneo de hoy, live and finished lists; runner with Jugadores (counter sign-up, check-in, retirar, ajustes), Ronda (keyboard results Q/W/E/R/D, undo, swap players, deshacer emparejamiento, round history, timer with pause/+5/reset), Posiciones, CSV. Recurring creation is the calendar's series dialog. Prizes tab waits for task 6.

- [x] 8. Store screen and public pages
  - Full-screen pairings/timer/standings with QR; public player page by event code; shop calendar with sign-up and waitlist; cancellation emails.
  - _R1.3, R7, R2.1_
  - Done 2026-12-30: `GET /api/v1/public/tournaments/{code}` (short public names «Ana G.», current round pairings, timer with server time, standings / final places). `/torneo/:code` player page (find my table, saved name) and `/torneo/:code/pantalla` TV screen (big local countdown, pairings by player in 1–3 columns, QR to the player page, standings between rounds; polls 5 s). Links: Pantalla / Página pública on the staff torneo page, «Ver emparejamientos» on the event page. Waiting-list promotion in a tournament now emails `event_spot`. Shop calendar, sign-up and waitlist were already done in E9.

- [x] 9. Player history
  - Events on customer detail and "Mi cuenta".
  - _R10.1_
  - Done 2026-12-30: app/tournaments/history.py; `GET /customers/{id}/tournaments` (staff) and `GET /public/me/tournaments` (customer); shared TournamentHistoryTable (date, place «1.º de 8», record, prize credit + product, totals) on the staff customer profile and in Mi cuenta → «Mis torneos». CSV export (R10.2) was done in task 4.

## Order

1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9. Task 1 can start any time.
