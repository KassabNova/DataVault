# E2 Customers, Store Credit and Points — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`. Needs E0 tasks 5–7 and E1 tasks 2–8.

- [x] 1. Points arithmetic
  - `app/loyalty/points.py`: credit share, earn per line, cash bonus, cap, redemption limits; shared vectors JSON with the worked example; TypeScript twin for the POS display.
  - _R5.1–R5.4, R6.2_
  - Notes (2026-12-29): `app/loyalty/points.py` + `frontend/src/services/points.ts`, both tested against `tests/fixtures/points_vectors.json` (the design's worked example gives 45.38 points), plus redemption limit and proportional reversal.

- [x] 2. Schema and ledger service
  - Customer columns (code, birthday, privacy, balances, activity, re-engagement), `ledger_entry`, `marketing_send`; codes for existing customers; `app/services/ledger.py` with conditional balance updates and reversals; property test.
  - _R1.1, R1.2, R1.5, R3_
  - Notes (2026-12-29): migration f6b3d4e5a900 (customer code/birthday/privacy/notes/balances with credit ≥ 0 CHECK/activity/re-engagement/anonymized, unique code and phone; `ledger_entry`, `marketing_send`; sale and sale_line points). `services/ledger.py` with a conditional UPDATE so credit can't go negative under concurrency; `reverse()` with fractions; randomized invariant test (300 ops). Phones normalized to 10 digits (+52/521/044 stripped).

- [x] 3. Customer API and search
  - Search by phone/email/name/code, create, edit (email change → new link), ledger, adjustments with owner limit, anonymize.
  - _R1.3, R1.4, R2.1, R4.4, R11.2_
  - Notes (2026-12-29): `/api/v1/customers` search (code, phone, email, name), create (moved from staff_users; sends set-password link), detail with purchases, edit (email change sends a new link and ends sessions), ledger, credit/points adjustments (credit above $500 owner-only), anonymize (warns on balance). E2 settings in Configuración → Lealtad. `/api/v1/loyalty/rules` for the POS.

- [x] 4. POS integration
  - Sales accept customer, points redemption as ticket discount (with one-time code above threshold) and store-credit payments; earn on completion; receipt lines; void and return reversals.
  - Frontend: customer box, quick create, redeem dialog, credit payment, receipt.
  - _R2.2, R2.3, R4.2, R4.5, R5.5, R6, R7_
  - Notes (2026-12-29): `services/loyalty.py`. Sales take `customer_id`, `points_redeem_cents` (ticket discount before tax, step 50, ≤ 50 %, emailed 6-digit code above 500 points, held in process memory 10 min) and `store_credit` payments; earn per line stored on `sale_line.points_earned_cents`; void reverses all entries; returns take back points per line, give back redeemed points pro rata and can refund to store credit. Frontend: `components/CustomerPicker.tsx` (search + quick create), customer box, redeem dialog, "Gana ≈ N puntos" (estimate before payment, ignores credit), Crédito tienda in the payment dialog, receipt lines, store-credit refunds in Devolución.

- [x] 5. Trade-in for credit
  - Trade-in with customer and payout method; credit entry or shift cash-out; simple trade-in form.
  - _R4.1_
  - Notes (2026-12-29): done on the E6 Compras page: customer picker, "Crédito tienda" payout posts a `trade_in` credit entry at the credit offer (130 %); unit costs use the cash equivalent; receipt says TOTAL EN CRÉDITO.

- [x] 6. Other awards
  - Tournament attendance API (for E3), tournament prize credit API, birthday award on first activity in the month.
  - _R4.3, R5.6, R5.7_
  - Notes (2026-12-29): `loyalty.maybe_birthday` runs on any activity entry (and point-less sales) in the birthday month, once per year (`customer.last_birthday_award_year`). `POST /api/v1/loyalty/tournament-attendance` (once per tournament per customer) and `/tournament-prize` (credit) for E3.

- [x] 7. Customer pages
  - Staff Customers list and detail; shop "Mi cuenta" with balances, history and QR; privacy notice and terms on registration and set-password with acceptance.
  - _R8, R11.1_
  - Notes (2026-12-29): staff `pages/customers/`. Shop `/shop/cuenta` (`pages/shop/MyAccount.tsx`): credit, points, history (staff notes hidden), code + QR (segno, server-rendered SVG; the QR holds only the code so the counter scanner types it into the customer search), marketing opt-in, birthday (customers set it once; changes in store). Privacy notice and terms are owner-editable settings with a version; Mi cuenta asks to accept when the version changes (`PATCH /public/me/loyalty accept_terms`). Not done: showing the texts on the register and set-password forms themselves.


- [x] 8. Re-engagement emails
  - Daily job, step selection, unique sends, templates (ES/EN), unsubscribe link and page.
  - _R9_
  - Notes (2026-12-29): `app/loyalty/reengagement.py`, job `reengagement_emails` daily 16:00 UTC (10:00 CDMX). Sends only the latest step due (no backlog), unique per (customer, step, activity_since); activity resets. Settings `reengagement_steps_days` ("60,120,180", empty = off), `reengagement_require_balance`. ES/EN template with balances and an HMAC unsubscribe link → `/baja` page → `POST /api/v1/public/unsubscribe`.

- [x] 9. Settings and reports
  - Lealtad settings section with audit; liability totals and monthly rollforward with CSV.
  - _R10, R11.3_
  - Notes (2026-12-29): Lealtad settings already audited by the settings API. `GET /api/v1/admin/reports/liability`, `/liability/rollforward?month=AAAA-MM` (+ `.csv`): opening, issued and used by reason, adjustments, closing, store-local months. Panel at the bottom of Reportes.

## Order

1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9. Task 1 can start before E0 tasks 5–7.
