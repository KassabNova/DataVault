# E9 Eventos — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Tasks 1–4 need only E8 task 2 (shell); sign-ups with accounts need E0 task 6; fees need E1 (done) and E3 task 5.

- [x] 1. Schema (with E3 task 2)
  - `event`, `event_series`, `event_signup`, `event_space`, `external_event`, `private_event_request`; E3 `tournament` gets `event_id`. Current tournaments get an event each.
  - _R1, R2_
  - Notes (2026-12-29): migration a7c4e5f6b100 (one migration for both epics). New `event_space` (with `parent_id` for parts: Zona completa 24 = A 8 + B 16, seeded), `event_series` (two example series seeded, D12), `event`, `event_signup`, `external_event`, `private_event_request`; `tournament` rebuilt with `event_id` (required), `kind`, rounds config, `public_code`; `tournament_player` (status, payment, customer), `tournament_round`, `tournament_match`, `prize_rule`, `tournament_prize`; `sale_line.tournament_player_id`. The migration refuses to run if the old tournament tables have rows (they were emptied at the E1 switch-over). `routers/tournaments.py` rewired onto the new tables with the Swiss engine, same response shape, so the current staff page works; creating a tournament creates its event. Shop home lists upcoming public events (next 21 days) from `event`.

- [x] 2. Recurrence and series job
  - `instances()` pure function with DST tests; `event_series_generate` daily job; "solo este" / "este y los siguientes".
  - _R2_
  - Notes (2026-12-29, partial): `services/events.py` `instances()` (weekly, every_n_weeks, monthly_nth_weekday; store-local wall time) and `generate()`, run on series create/edit and by the daily `event_series_generate` job (09:00 UTC). Editing an instance sets `edited_by_hand` and protects it. Still open: "este y los siguientes" edits.

- [x] 3. Events API
  - Public list/detail/ics with visibility rules; staff CRUD for events, series and spaces; cancel/reschedule with notifications (file sender until E0 task 5).
  - _R1, R3.5_
  - Notes (2026-12-29): `routers/events.py`. Public: `/public/events` (public, not cancelled, ≤120 days), `/public/events/{id}` (public or unlisted), `/public/events/calendar.ics`, `/public/events/spaces`. Staff: `/events` CRUD (cancel = status), `/event-series` create/edit (deactivating cancels future untouched events), `/event-spaces`. Signed-up counts include tournament players. Not done: cancel/reschedule notifications (no sign-ups exist until task 6).

- [x] 4. Public calendar pages
  - `/eventos` list + month view + filters, `/eventos/:id`, home "Próximos eventos" with dates, header link.
  - _R3_
  - Notes (2026-12-29): `pages/shop/Events.tsx`: `/eventos` list by day with date tiles, month grid, game/type filters, "Celebra aquí" with the bookable spaces, iCal link; `/eventos/:id` detail. Home section "Próximos eventos" with dates links to them; header and footer links.

- [x] 5. Admin calendar
  - `/tienda/eventos` week/month grid, create by click, drag to move, side editor, series dialog, conflict flags.
  - _R4_
  - Done: `pages/events/StaffCalendar.tsx` (week/month, click to create, drag to move, side editor, series dialog, «solo este / este y los siguientes» via `POST /events/{id}/following`, conflicts for overlapping/containing spaces and `events_open_hours`). Sign-up lists and check-in wait for task 6; import chips and private-request inbox come with tasks 7–9.

- [x] 6. Sign-ups for non-tournament events (needs E0 task 6)
  - List sign-up, waitlist, cancel, attended; "Mis eventos" in `/cuenta`; reminder email the day before.
  - Done: `services/signups.py`, public `POST/DELETE /public/events/{id}/signup`, `GET /public/events/mine`, staff `/events/{id}/signups` + `/event-signups/{id}`; freed seats go to the first person waiting (email `event_spot`); cancelling an event emails who was on it; job `event_reminders` 16:00 UTC. Tournament events (`signup_mode=tournament`) still sign up in store until E3.
  - _R1.2, R8.1_

- [x] 7. Wizards import
  - Adapter + recorded fixtures + contract test; `events_import` job; settings; locked fields and "desvincular"; jobs panel status.
  - _R5_
  - Done 2026-12-30: `app/events_import/wizards.py` decodes the locator page's turbo-stream data (`loaderData → ($lang).search → selectedStoreEvents`; exact UTC start, capacity, format, fee, description), `SourceChanged` on any shape change; `events_import/sync.py` (create linked public events with title/starts_at/ends_at/format/entry_fee_cents locked, update on hash change, cancel after 2 missing runs if not started, unlinked events are never recreated); job `events_import` every 6 h, skipped while setting `wizards_store_id` is empty; `POST /events/{id}/unlink`; PATCH refuses locked-field changes; staff calendar shows «de Wizards», locks those inputs, link to the locator, «desvincular». Contract test on the recorded page; live fetch of store 13279 parsed 13 events. Live setting left empty: Sector Seven has no Wizards id yet (13279 is Deathstar Games). End time = start + 4 h (the locator has none). D&D events import with no game.

- [x] 8. Play! Pokémon import
  - Confirm the locator data source; adapter or paste-URL fallback; same job and locking.
  - _R6_

  - Done 2026-12-30 with the R6.2 fallback: events.pokemon.com answers automated requests with an Incapsula bot-protection challenge (checked 2026-12-30), so no automatic import; we don't work around it. Staff paste the event page's text/URL in «Play! Pokémon» (staff calendar): `app/events_import/pokemon.py` parses tournament id (YY-MM-NNNNNN), date (English/Spanish/numeric), time, category (League Challenge/Cup, Prerelease…), format, fee, max players → pre-filled new event linked as source `pokemon` + `external_id` (duplicates refused). «Oficial Play! Pokémon» badge in the staff editor and the public calendar. Parser tested on made-up page text, not a real copied page.
- [x] 9. Private events
  - Spaces and "Celebra en Sector Seven" section; request form; staff inbox with accept/propose/decline and emails; private events in admin calendar only.
  - _R7_
  - Done 2026-12-30: `services/private_events.py`; public `GET /public/events/private/info` (spaces + texts from settings `private_events_included/prices/rules`), `POST /public/events/private` (logged-in customers, ≥1 day ahead, capacity of the zone, max 3 pending), `/private/mine`, `/private/{id}/accept-proposal`, `/private/{id}/cancel`; staff `GET/POST /private-event-requests[/{id}]` accept (creates a `private` event; refuses clashes in the same zone or its parent/child zone unless forced) / propose / decline; emails private_received/accepted/proposed/declined. UI: «Celebra aquí» section with form on /eventos, «Mis eventos privados» in Mi cuenta, staff page Eventos → «Eventos privados», Dashboard pending count. Browser-tested on a demo container. Space photos: field exists, no upload UI yet.

- [x] 10. Staff daily summary
  - Dashboard card: today's events, sign-ups, pending private requests.
  - _R8.2_
  - Done 2026-12-30: `services/daily_summary.py`, `events_today` in `GET /dashboard`; «Eventos de hoy» card: time, title, space, sign-ups/capacity, waiting list, tournaments with present players and unpaid entries, link to the torneo; next event on an empty day; tomorrow's count. Pending private requests: none until task 9 (field returns null).

## Order

1 → 2 → 3 → 4 → 5 (calendar usable without accounts), then 7 → 8 (imports), 6 and 9 after E0 task 6, 10 any time after 3.
