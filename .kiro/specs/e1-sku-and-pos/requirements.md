# E1 SKU and POS — Requirements

## Introduction

E1 replaces the two stock tables (`inventory_item` for singles, `product` for sealed) with one `sku` table (D1), so the POS, online orders, stock counts, loyalty (E2), tournaments (E3) and chaos stacks (E5) all sell and count the same thing. It also turns the POS into a real counter checkout: every kind of item, tax per category (D3), discounts, split payments, returns, receipts and a cash drawer.

Decisions referenced: D1, D2, D3 in `../DECISIONS.md`.

## Current state (verified 2026-12-12 on the real DB)

| Area | Today |
|---|---|
| Singles stock | `inventory_item`: 19 rows, 37 copies (MTG 9, Riftbound 10), conditions NM/LP, all English, no foils; 6 with a listed price; float money |
| Sealed stock | `product`: 30,547 rows imported from TCGTracking, only **1** with stock (Bloomburrow Booster Box ×5, $2,200); superseded by E4's `catalog_product` for the catalog |
| POS | `POST /sales` only accepts `inventory_item` lines, one payment method, discount as a flat amount, tax hardcoded to 0; void marks `notes` with `[VOIDED]` |
| Sales history | 1 sale, 1 line |
| Online orders | 1 order with 1 product line; lines point at `inventory_item_id` **or** `product_id` |
| Pricing | `listed_price` set by hand; pricing rules (1 rule: MTG ×1.15 sell, ×0.55 buy) only used for display |
| Money | Float everywhere in these tables (E0 R5 not done yet) |

## Glossary

- **SKU:** one thing the store sells and counts. A single is card + condition + language + finish. A product is a sealed item, board game, accessory, drink, snack, food item or service.
- **Category:** what kind of SKU it is (`single`, `sealed`, `board_game`, `accessory`, `drink`, `snack`, `food`, `service`, `event`). Drives tax, loyalty earn rates (E2) and reports.
- **Tax category:** a named tax rule (rate, and whether shelf prices include it).
- **Shelf price:** the price on the label and on screen, what the customer pays per unit before discounts.
- **Ticket:** one POS sale.
- **Shift:** one cash drawer session from opening float to closing count.
- **Stock movement:** one change to a SKU's quantity, with a reason and a reference.

## Requirements

### R1. One SKU table

1. THE system SHALL store every sellable item as a SKU with: category, name, shelf price (cents), cost (cents, optional), tax category, quantity, reserved quantity, barcodes, image, active flag, online availability and online quantity.
2. A single SKU SHALL reference a card and have condition (`NM`, `LP`, `MP`, `HP`, `DMG`), language and finish (`normal`, `foil`, `etched`); (card, condition, language, finish) SHALL be unique.
3. A sealed SKU MAY reference an E4 catalog product, from which it takes name, image, UPC and suggested price.
4. A SKU SHALL be able to be untracked (services, event entries, made-to-order food), meaning it can always be sold and has no stock count.
5. Quantity SHALL only change through the inventory service, which records a stock movement (reason, delta, reference, staff, time) for every change.
6. Reserved quantity SHALL never exceed quantity; sellable quantity = quantity − reserved.

### R2. Migration

1. THE migration SHALL convert the 19 `inventory_item` rows into single SKUs and the stocked `product` row into a sealed SKU linked to its catalog product, keeping quantities, prices and costs, converted to cents.
2. Sales, sale lines, orders, order lines and trade-in lines SHALL be migrated to reference SKUs; totals SHALL be identical before and after.
3. `product` rows with no stock, no sales and no orders (TCGTracking imports) SHALL be dropped after a backup; E4 `catalog_product` replaces them.
4. A check script SHALL compare row counts, stock totals and money totals on a copy of the real DB before the migration runs on it.

### R3. Tax categories

1. THE system SHALL have tax categories with a rate in basis points and a price mode: `add` (tax is added on top of the pre-tax price) or `included` (the entered price already includes tax).
2. Defaults: `IVA 16 %` (`add`) for singles, sealed, board games, accessories, services and events; `IVA 16 % incluido` (`included`) for drinks, snacks and food; `Tasa 0 %`; `Exento`. Rates and assignments SHALL be editable by the owner (the store's contador decides the real ones).
3. Each category SHALL have a default tax category; a SKU MAY override it.
4. Every sale line SHALL store the rate, net, tax and total it was sold with, so later rate changes never alter past sales.

### R4. Shelf price and tax display

1. For `add` SKUs, THE system SHALL compute the tax-included shelf price from the pre-tax price; for `included` SKUs, the entered price is the shelf price and THE system SHALL derive net and tax from it.
2. Labels, catalog, shop, kiosk and the POS SHALL show the tax-included shelf price as the main price.
3. Suggested prices for singles and sealed SHALL be effective market price (E4) × the matching pricing rule × (1 + tax), rounded by the rounding setting (default: up to the next $5 MXN), with a floor (default $5 MXN). Staff accept suggestions; prices never change by themselves (E4 R9).

### R5. POS cart

**User story:** As staff, I want to ring up singles, sealed, board games, drinks and snacks in one ticket, fast.

1. Staff SHALL add items by card search, product search, barcode scan, or a quick-button grid (drinks, snacks, common items).
2. Staff SHALL add a custom line (description, price, category) for anything not in the system; custom lines are untracked.
3. Each line SHALL allow changing quantity and unit price; a price change below cost or more than 30 % below shelf SHALL ask for confirmation.
4. Discounts SHALL be per line or per ticket, as an amount or a percent; a ticket discount is spread over lines in proportion to their totals so tax stays correct per line.
5. THE cart SHALL show subtotal, discount, tax and total, and never allow selling more than the sellable quantity of a tracked SKU.
6. Singles SHALL show condition, language, finish and, when E5 exists, where the copy is.
7. The cart SHALL survive a page reload (kept in the browser until the sale completes or is cleared).
8. Keyboard: existing shortcuts (F2 search, F8 complete, Esc clear) SHALL keep working; barcode scanner input SHALL add the item.

### R6. Payments

1. A ticket SHALL accept one or more payments; methods: cash, card (terminal), transfer, and, in E2, store credit. (E2 redeems points as a ticket discount, not a payment.)
2. Cash payments SHALL record the amount tendered and the change given.
3. A ticket SHALL complete only when payments equal the total; card and transfer payments MAY carry a reference (last 4 digits, transfer ID).
4. Completing a sale SHALL, in one transaction: create the sale, its lines and payments, decrease stock through the inventory service, and record stock movements.

### R7. Receipts

1. After a sale, THE system SHALL show a printable receipt for 80 mm thermal paper and A4/letter: store name, address and RFC (settings), ticket number, date, staff, lines, discounts, tax breakdown per rate, total, payments, change, and a return-policy line (setting).
2. A receipt SHALL be reprintable from sale history.
3. Electronic invoices (CFDI) are out of scope; the receipt SHALL be able to show "Solicite su factura en …" text from a setting.

### R8. Voids and returns

1. A sale SHALL be voidable in full by the owner, or by any staff on the same shift, restoring stock and marking the sale `voided` with who and why.
2. A return SHALL take back some or all lines of a past sale (within a setting, default 30 days), restore stock unless marked damaged, and refund through a chosen method (cash, card, or store credit once E2 exists).
3. Returns SHALL be their own records referencing the original sale, so daily reports show sales and returns separately.

### R9. Cash drawer shifts

1. Staff SHALL open a shift with a starting cash float before taking cash payments.
2. Cash paid in or out (e.g. buying a collection with cash, paying a supplier) SHALL be recorded as movements with a reason.
3. Closing a shift SHALL ask for the counted cash, show expected cash (float + cash sales − cash refunds ± movements) and the difference, and lock the shift.
4. Shift reports SHALL show totals by payment method and category.

### R10. Products page

1. Staff SHALL list, search, filter (category, game, low stock, active) and edit SKUs other than singles.
2. Staff SHALL create a sealed SKU from the E4 sealed catalog (one click, prefilled), and create board games, accessories, drinks, snacks, food and services from scratch.
3. Food, drinks and snacks SHALL be entered with their tax-included customer price (D3).
4. Each SKU SHALL have a low-stock threshold; the dashboard SHALL list SKUs at or below it.
5. Staff SHALL print barcode labels for SKUs that have no manufacturer barcode (internal code, name, shelf price).

### R11. Receiving stock and adjustments

1. Staff SHALL receive stock for one or more SKUs with quantity and unit cost; the SKU's cost SHALL become the weighted average cost.
2. Staff SHALL adjust stock with a reason (`count`, `damaged`, `lost`, `found`, `personal use`), recorded as stock movements.
3. Singles added through the existing "add card" flow and scanner intake SHALL create or increase single SKUs.

### R12. Online orders on SKUs

1. Online order lines SHALL reference SKUs; placing an order SHALL reserve the units, and picking it up SHALL turn the reservation into a sale with the order as reference.
2. Cancelling an order SHALL release its reservation.

### R13. Reports

1. Daily and date-range reports SHALL show sales, returns, net sales, tax by rate, totals by payment method, by category and by game, and gross margin where cost is known.
2. Reports SHALL be exportable as CSV.

## Out of scope

CFDI electronic invoices, payment terminal integration (the card amount is typed), customer accounts on tickets, store credit and points (E2), tournament entries as SKUs (E3 uses the `event` category defined here), stock locations (E5), multi-store, purchase orders to suppliers.
