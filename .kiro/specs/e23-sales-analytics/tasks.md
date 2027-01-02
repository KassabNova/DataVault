# E23 Sales analytics — Tasks

- [x] 1. Sales & margin by period/game/category/channel + CSV. _R1.1, R1.7_
- [x] 2. Dead stock and stock value snapshot job. _R1.2–R1.3_
- [x] 3. Buylist turnover and profit. _R1.4_
- [x] 4. Customers and payment methods. _R1.5–R1.6_
- [x] 5. Resumen comparison cards. _R2_

Order: as listed. 

Notes (2027-01-02): `app/services/analytics.py` + `/api/v1/admin/reports/analytics/{top,dead-stock,stock-value,buylist,customers,compare}` (owner, CSV via `format=csv`); migration ff56a7b8c900 `stock_value_daily`, job `stock_value_daily` (01:30); Reportes → «Análisis» tabs; Resumen comparison cards (owner). Payment-method fees wait for E19. Tests `tests/test_analytics.py`.
