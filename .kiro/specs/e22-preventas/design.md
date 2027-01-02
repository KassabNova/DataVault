# E22 Preventas (sealed preorders) — Design

- `preorder` (sku, release, price, deposit, per_customer, allocation, closes_at), `preorder_reservation` (customer,
  qty, status reserved/waitlist/ready/picked/cancelled/expired, deposit payment).
- Deposits as store-credit-like holds or order payments (E19); pickup converts to a sale with the deposit applied.
