# E2 Customers, Store Credit and Points — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`. Needs E0 tasks 5–7 and E1 tasks 2–8.

- [ ] 1. Points arithmetic
  - `app/loyalty/points.py`: credit share, earn per line, cash bonus, cap, redemption limits; shared vectors JSON with the worked example; TypeScript twin for the POS display.
  - _R5.1–R5.4, R6.2_

- [ ] 2. Schema and ledger service
  - Customer columns (code, birthday, privacy, balances, activity, re-engagement), `ledger_entry`, `marketing_send`; codes for existing customers; `app/services/ledger.py` with conditional balance updates and reversals; property test.
  - _R1.1, R1.2, R1.5, R3_

- [ ] 3. Customer API and search
  - Search by phone/email/name/code, create, edit (email change → new link), ledger, adjustments with owner limit, anonymize.
  - _R1.3, R1.4, R2.1, R4.4, R11.2_

- [ ] 4. POS integration
  - Sales accept customer, points redemption as ticket discount (with one-time code above threshold) and store-credit payments; earn on completion; receipt lines; void and return reversals.
  - Frontend: customer box, quick create, redeem dialog, credit payment, receipt.
  - _R2.2, R2.3, R4.2, R4.5, R5.5, R6, R7_

- [ ] 5. Trade-in for credit
  - Trade-in with customer and payout method; credit entry or shift cash-out; simple trade-in form.
  - _R4.1_

- [ ] 6. Other awards
  - Tournament attendance API (for E3), tournament prize credit API, birthday award on first activity in the month.
  - _R4.3, R5.6, R5.7_

- [ ] 7. Customer pages
  - Staff Customers list and detail; shop "Mi cuenta" with balances, history and QR; privacy notice and terms on registration and set-password with acceptance.
  - _R8, R11.1_

- [ ] 8. Re-engagement emails
  - Daily job, step selection, unique sends, templates (ES/EN), unsubscribe link and page.
  - _R9_

- [ ] 9. Settings and reports
  - Lealtad settings section with audit; liability totals and monthly rollforward with CSV.
  - _R10, R11.3_

## Order

1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9. Task 1 can start before E0 tasks 5–7.
