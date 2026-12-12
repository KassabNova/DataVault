# E1 SKU and POS — Design

Implements `requirements.md`. Decisions: D1, D2, D3 in `../DECISIONS.md`.

## Shape

```mermaid
erDiagram
  sku_category ||--o{ sku : groups
  tax_category ||--o{ sku_category : "default tax"
  tax_category ||--o{ sku : "override"
  card ||--o{ sku : "single of"
  catalog_product ||--o{ sku : "sealed of"
  sku ||--o{ sku_barcode : has
  sku ||--o{ stock_movement : changes
  sale ||--o{ sale_line : has
  sale ||--o{ sale_payment : "paid by"
  sale_line }o--o| sku : sells
  sale ||--o{ sale_return : "returned in"
  sale_return ||--o{ sale_return_line : has
  shift ||--o{ sale : "rung in"
  shift ||--o{ cash_movement : has
  order ||--o{ order_line : has
  order_line }o--|| sku : reserves
```

All money columns are integer cents (`*_cents`); rates are basis points (`*_bp`, 1600 = 16 %).

## Data model

**`tax_category`**: `id`, `name`, `rate_bp`, `price_mode` (`add` \| `included`), `active`. Seeded: `iva16` (1600, add), `iva16_incl` (1600, included), `tasa0` (0, add), `exento` (0, add).

**`sku_category`**: `id` (`single`, `sealed`, `board_game`, `accessory`, `drink`, `snack`, `food`, `service`, `event`), `name`, `default_tax_category_id`, `tracked_default`, `sort`. Seeded; owner-editable names and default tax.

**`sku`**

| Column | Notes |
|---|---|
| id | int PK |
| code | short internal code, unique, e.g. `S000123`, printed on labels |
| category_id | FK |
| name | denormalized for singles (`Blazing Scorcher · NM · EN`) so search and receipts don't join |
| game_id | null for board games, drinks… |
| card_id, condition, language, finish | singles only; unique together (partial unique index where `card_id` not null) |
| catalog_product_id | sealed linked to E4 |
| tax_category_id | null = category default |
| price_cents | the amount staff entered: pre-tax for `add`, tax-included for `included` |
| shelf_price_cents | stored, recomputed on save: what the customer pays; indexed for display |
| cost_cents | weighted average cost, null when unknown |
| quantity, reserved_quantity | `CHECK (reserved_quantity <= quantity AND reserved_quantity >= 0)`; untracked SKUs keep 0 |
| tracked | bool |
| low_stock_threshold | null = no alert |
| available_online, online_quantity | as today |
| image_url | null = use card / catalog image |
| active | inactive SKUs can't be added to a cart |
| quick_button, quick_sort | shown on the POS quick grid, in this order |
| notes, created_at, updated_at | |

Storing both `price_cents` and `shelf_price_cents` keeps D3 exact: an `add` SKU priced at $86.21 net shows $100.00; an `included` drink entered at $25.00 shows $25.00. `shelf_price_cents` is the single number every screen shows.

**`sku_barcode`**: `(barcode PK, sku_id)`. A SKU can have several (UPC, EAN, old label). Lookup tries barcode, then `sku.code`.

**`stock_movement`**: `id`, `sku_id`, `delta`, `quantity_after`, `reason` (`sale`, `return`, `void`, `receive`, `adjust_count`, `adjust_damaged`, `adjust_lost`, `adjust_found`, `adjust_personal`, `order_reserve`, `order_release`, `order_pickup`, `migration`, `intake`), `ref_type`, `ref_id`, `unit_cost_cents`, `staff_user_id`, `note`, `created_at`. Reservation moves change `reserved_quantity`, not `quantity`; they're recorded with `delta = 0` and a `reserved_delta` column.

**`shift`**: `id`, `opened_at`, `opened_by`, `opening_cash_cents`, `closed_at`, `closed_by`, `counted_cash_cents`, `expected_cash_cents`, `difference_cents`, `notes`, `status` (`open` \| `closed`). At most one open shift (partial unique index).

**`cash_movement`**: `id`, `shift_id`, `amount_cents` (+in / −out), `reason`, `staff_user_id`, `created_at`.

**`sale`** (rebuilt): `id`, `number` (sequential per year, `2026-000123`, shown on receipts), `status` (`completed` \| `voided`), `shift_id`, `staff_user_id`, `customer_id` (null until E2), `order_id` (pickup), `subtotal_cents` (sum of shelf prices × qty), `discount_cents`, `net_cents`, `tax_cents`, `total_cents`, `change_cents`, `voided_at`, `voided_by`, `void_reason`, `notes`, `created_at`.

**`sale_line`**: `id`, `sale_id`, `seq`, `sku_id` (null for custom lines), `description`, `category_id`, `game_id`, `quantity`, `unit_shelf_cents` (price per unit as charged, tax included), `line_discount_cents`, `ticket_discount_cents` (its share of the ticket discount), `total_cents`, `tax_rate_bp`, `net_cents`, `tax_cents`, `unit_cost_cents` (snapshot for margin), `card_id`, `condition`, `finish` (snapshot for singles).

**`sale_payment`**: `id`, `sale_id`, `method` (`cash`, `card`, `transfer`; E2 adds `store_credit`, `points`), `amount_cents`, `tendered_cents` (cash), `reference`, `created_at`.

**`sale_return`** / **`sale_return_line`**: return header (`sale_id`, `shift_id`, `staff`, `refund_method`, `refund_cents`, `reason`, `created_at`) and lines (`sale_line_id`, `quantity`, `restock` bool, `total_cents`, `net_cents`, `tax_cents`), amounts pro-rated from the original line.

**`order`** / **`order_line`** (rebuilt): order money to cents; `order_line.sku_id` replaces `inventory_item_id`/`product_id`; `order.sale_id` set at pickup.

`trade_in_item` (buylist) keeps `card_id` + condition and gains `sku_id` (the SKU it was stocked into); its money moves to cents. Buylist flow itself stays for E6.

## Tax arithmetic

All in integer cents, half-up rounding (`app/money.py`).

- Shelf price from an `add` price: `shelf = round(price × (10000 + rate_bp) / 10000)`.
- Line total: `total = unit_shelf × qty − line_discount − ticket_discount_share`.
- Line tax (both modes): `net = round(total × 10000 / (10000 + rate_bp))`, `tax = total − net`. Computing tax back from the tax-included total means the customer always pays exactly the displayed price and net + tax always equals total.
- Ticket discount share: spread in proportion to `unit_shelf × qty − line_discount`, largest-remainder method, so shares add up exactly to the ticket discount.
- Ticket: `total = Σ line total`, `tax = Σ line tax` (receipt groups tax by rate).

Example: Booster box `add`, price $1,896.55 → shelf $2,200.00. Coke `included` $25.00 → net $21.55, tax $3.45. Ticket total $2,225.00, tax $306.90.

The same function computes the cart on the client (for display) and on the server (authoritative); the server rejects a sale whose submitted totals don't match by even one cent.

## Inventory service

`app/services/inventory.py` is the only code that changes `sku.quantity` or `sku.reserved_quantity` (E5's location moves extend it):

```python
async def apply(db, sku_id, delta, reason, *, ref=None, unit_cost=None, staff=None, reserved_delta=0) -> Sku
```

It locks by doing the update and the check in one statement (`UPDATE sku SET quantity = quantity + :d WHERE id = :id AND quantity + :d >= reserved_quantity …`), raises `InsufficientStock` when the row isn't updated, writes the movement, and recomputes average cost on `receive`. A property test applies random operation sequences and checks `quantity = Σ deltas` and `0 ≤ reserved ≤ quantity`.

## POS flow

```mermaid
sequenceDiagram
  participant St as Staff
  participant UI as POS page
  participant API
  St->>UI: scan / search / quick button / custom line
  UI->>API: GET /skus/lookup?barcode= or /skus/search
  API-->>UI: sku with shelf price, tax rate, sellable qty
  UI->>UI: cart (localStorage), totals with the shared tax function
  St->>UI: payments (cash tendered, card ref)
  UI->>API: POST /sales {lines, ticket_discount, payments, expected totals}
  API->>API: one transaction: recompute, check stock, sale + lines + payments, inventory.apply(-qty, sale)
  API-->>UI: sale with number
  UI->>St: receipt (print)
```

- Cash payment requires an open shift; the POS shows "Abrir caja" when there's none.
- **Quick buttons:** SKUs flagged `quick_button` with a sort order (drinks, snacks, event entries) shown as a grid on the POS.
- **Search** in the POS: one box that matches single SKUs in stock (by card name, set number), other SKUs (name, code), and, when nothing is in stock, catalog cards (to sell a single not yet entered: creates the SKU on the fly with condition chosen in a popup).

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/skus` | List / filter (category, game, low stock, online, active, q) |
| POST | `/api/v1/skus` | Create (from scratch, from catalog product, from card) |
| GET / PATCH | `/api/v1/skus/{id}` | Detail with movements; edit |
| GET | `/api/v1/skus/lookup?barcode=` | Barcode or code lookup |
| GET | `/api/v1/skus/search?q=` | POS search |
| POST | `/api/v1/skus/{id}/receive` | Receive with cost |
| POST | `/api/v1/skus/{id}/adjust` | Adjust with reason |
| GET | `/api/v1/skus/{id}/price-suggestion` | Market × rule × tax, rounded |
| GET / PATCH | `/api/v1/tax-categories`, `/api/v1/sku-categories` | Owner settings |
| POST | `/api/v1/sales` | Complete a sale |
| GET | `/api/v1/sales`, `/api/v1/sales/{id}` | History, detail |
| GET | `/api/v1/sales/{id}/receipt` | Receipt data |
| POST | `/api/v1/sales/{id}/void` | Void |
| POST | `/api/v1/sales/{id}/returns` | Return lines |
| POST | `/api/v1/shifts`, `/api/v1/shifts/current/close`, `/api/v1/shifts/current/cash-movements` | Drawer |
| GET | `/api/v1/shifts/{id}` | Shift report |
| GET | `/api/v1/reports/sales?from=&to=` (+ `.csv`) | Reports |

`/api/v1/inventory` endpoints become thin wrappers over single SKUs during the transition and are removed at the end (task 11). The inventory valuation and CSV export move to SKUs.

## Migration (one Alembic revision plus a check script)

1. Create the new tables and seed categories and tax categories.
2. `inventory_item` → `sku` (category `single`, `finish = foil` if `is_foil`, price from `listed_price`, cost from `purchase_price`, both to cents). Existing listed prices are treated as **tax-included shelf prices** (that's what was charged), so `price_cents` is derived back from them for `add` SKUs. One `stock_movement` (`migration`) per SKU.
3. `product` rows with stock, sales or orders → sealed SKUs, linked to `catalog_product` by `tcg-<id>` in `product.sku` when it exists; the MTG Bloomburrow box (`MTG-BLB-BOX`) has no TCGplayer ID and becomes an unlinked sealed SKU.
4. Sales, lines, orders, lines, trade-in lines rewritten to the new shape with an `old_id → sku_id` map; voided sales detected from the `[VOIDED]` prefix. Old sales' tax is recorded as 0 (it was never charged) and marked `legacy`.
5. Remaining `product` rows (30,546 TCGTracking imports with no stock or references) are dropped; the pre-migration backup keeps them.
6. Old tables are dropped after the copy. `scripts/check_e1_migration.py` runs the migration on a copy of `store.db` and compares: stock per card/condition, number of sales/orders, sale and order totals in cents, then prints the diff.

This migration also converts these tables' money to cents, which covers most of E0 task 4; E0 task 4 is reduced to `trade_in` and `tournament`.

## Frontend

| Page | Change |
|---|---|
| POS (`Sales.tsx`) | Rewritten: unified search + barcode, quick-button grid, custom line, line edit (qty, price, discount), ticket discount, tax breakdown, payments panel (split, cash change), shift banner, receipt modal with print, persistent cart |
| Products (new, replaces placeholder) | SKU list with filters, create from sealed catalog / from scratch, edit, receive, adjust, movements, labels |
| Inventory | Same page, backed by single SKUs; shows finish; edit price shows suggestion |
| Sales history | List with void and return actions, reprint |
| Caja (new) | Open / close shift, cash in/out, shift report |
| Settings | Tax categories, category defaults, store data for receipts (name, address, RFC, footer, return policy), rounding rule |
| Catalog / shop / kiosk | Show `shelf_price_cents` where stock exists |

Receipt printing uses a dedicated print stylesheet (`@media print`, 80 mm width option), printed with `window.print()`; works with any thermal printer installed as a system printer.

## Testing

| Level | What |
|---|---|
| Unit | Tax function (both modes, discounts, largest-remainder spread, net + tax = total, examples above); shelf price from add price; suggested price rounding and floor; sale number sequence |
| Property | Inventory service invariants over random operations; tax spread sums |
| Integration | Mixed ticket (single + sealed + drink + custom) with split payment; oversell rejected; client/server total mismatch rejected; void restores stock; partial return with restock and without; shift expected cash with sales, refunds and movements; online order reserve → pickup → sale; cancel releases; receipt data; reports by method/category/game |
| Migration | On a copy of the real DB: counts and totals unchanged; Bloomburrow box stock 5; 19 singles kept |

## Risks

| Risk | Mitigation |
|---|---|
| Migration loses or changes data | Backup, check script on a copy, totals compared to the cent |
| Tax totals off by a cent between client and server | One shared algorithm with the same test vectors in Python and TypeScript |
| Two terminals selling the last copy | Conditional UPDATE in the inventory service; second sale fails with a clear message |
| Shelf price law (prices must be shown with tax) | Every display uses the tax-included `shelf_price_cents` |

## Open questions

1. **Shelf prices with IVA:** Mexican consumer law (LFPC Art. 7 Bis) requires showing the total price including taxes. The design keeps D3 (tax is applied on top of the market-based price) but every label and screen shows the tax-included price. OK?
2. **Payment methods:** cash, card terminal and transfer. Also MercadoPago QR or other wallets?
3. **Cash drawer shifts:** one drawer for the whole store, or one per staff member?
4. **Existing listed prices:** the 6 singles and the booster box have prices that were charged as-is. Treat them as tax-included (design default) or as pre-tax?
