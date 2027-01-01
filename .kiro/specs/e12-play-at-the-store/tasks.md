# E12 — Tasks

- [x] 1. «Voy a ir»: `visit_plan` (migration eac1d2e3f400), `services/visits.py`, `GET /public/visits`, `POST/DELETE /public/me/visits`, `components/shop/VoyAIr.tsx` on Ludoteca and Eventos, Dashboard line. Test: tests/test_visits.py. _R1_
- [x] 2. Table reservations. Owner answers (2027-01-01): everyone for now; a heads-up, not a guarantee; held 15 min (`table_hold_minutes`); all tables the same; linked to the ludoteca visit for metrics. `table_reservation` (migration efa5b6c7d800), `services/tables.py`, public `/public/library/tables`, staff `/library/tables` (+ arrive, no-show, stats), «Aparta una mesa» on /ludoteca, staff Ludoteca → «Mesas apartadas». _R2_
