# E1 SKU and POS — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`. Needs E0 tasks 1–3 (done); staff attribution fields stay null until E0 task 6.

- [ ] 1. Tax and money core
  - `app/pos/tax.py`: shelf price from add price, line tax from tax-included total, ticket-discount spread (largest remainder), ticket totals; TypeScript twin in `frontend/src/services/tax.ts` with the same test vectors (JSON fixture shared by both test suites).
  - Suggested price: effective market × rule × tax, rounding rules, floor.
  - _R3.4, R4.1, R4.3, R5.4_

- [ ] 2. Schema and migration
  - New tables (tax and SKU categories seeded, `sku`, `sku_barcode`, `stock_movement`, `shift`, `cash_movement`, rebuilt `sale`/`sale_line`/`sale_payment`, `sale_return*`, rebuilt `order`/`order_line`; `trade_in*` to cents with `sku_id`).
  - Data migration as in the design; `scripts/check_e1_migration.py`; run it on a copy of the real DB and record the comparison in the task notes before touching the real DB.
  - _R1.1–R1.4, R2, R3.1–R3.3_

- [ ] 3. Inventory service
  - `app/services/inventory.py` with conditional updates, movements, reservations, average cost; property test.
  - _R1.5, R1.6, R11.1_

- [ ] 4. SKU API
  - List/filter, create (scratch, from catalog product, from card), edit, lookup by barcode/code, POS search, receive, adjust, movements, price suggestion; tax and SKU category settings endpoints.
  - Switch `/inventory` endpoints, add-card modal, valuation and CSV export to single SKUs; scanner intake confirm creates/increases single SKUs.
  - _R1, R10.2, R11, R4.3_

- [ ] 5. Sales API
  - Complete sale (recompute, stock check, totals match, payments sum, one transaction), sale numbers, history, detail, receipt data, void.
  - _R5.5, R6, R7.1, R7.2, R8.1_

- [ ] 6. Returns
  - Return lines with pro-rated amounts, restock flag, refund method, return window setting.
  - _R8.2, R8.3_

- [ ] 7. Shifts
  - Open / close with count, cash movements, expected cash, one open shift, cash payments require a shift; shift report.
  - _R9_

- [ ] 8. POS page
  - Rewrite `Sales.tsx`: unified search + barcode, quick buttons, custom line, line edits with below-cost/30 % confirmation, ticket discount, tax breakdown, split payments with change, shift banner, persistent cart, shortcuts, receipt modal and print stylesheet (80 mm and letter).
  - _R5, R6.1–R6.3, R7_

- [ ] 9. Products page and labels
  - SKU list with filters and low-stock view, create from sealed catalog or scratch (food/drinks with tax-included price), edit, receive, adjust, movement history; barcode label print for SKUs without a manufacturer code; dashboard low-stock list.
  - _R10, R11.2_

- [ ] 10. Online orders, sales history, caja and settings pages
  - Orders on SKUs with reserve / pickup-to-sale / cancel-release; sales history with void, return, reprint; Caja page; Settings: tax categories, category defaults, receipt store data, rounding.
  - _R12, R8, R9, R3.2_

- [ ] 11. Reports and cleanup
  - Sales report (sales, returns, net, tax by rate, by method/category/game, margin) with CSV; catalog/shop/kiosk show shelf prices for stocked SKUs; remove the transitional `/inventory` wrappers and old models.
  - _R13, R4.2_

## Order

1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11. Task 1 has no dependencies and can start now; 6 and 7 can be swapped.
