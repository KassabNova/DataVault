# E22 Preventas (sealed preorders) — Requirements

Owner (2027-01-02): "Preventas would also be a really cool idea". Builds on E16's «Preventa» menu badges.

## R1. Preorder products
1. Staff SHALL mark a sealed SKU as preventa with: release date, price, optional deposit (amount or %), optional
   limit per customer, total allocation (how many boxes the distributor confirmed), and «cierra» date.
2. The product page, `/preventas` and the menu SHALL show the release date, price, deposit and how many are left.

## R2. Customers
1. A customer SHALL reserve with an account; with a deposit it's paid online (E19) or at the store; without a deposit
   it's a free reservation with a pickup window after release.
2. Reservations beyond the allocation go to a waitlist, filled in order if allocation grows or someone cancels.
3. Emails/WhatsApp: confirmation, «ya llegó» on release with the pickup deadline (`preorder_pickup_days`, default 7),
   reminder before the deadline. Unclaimed reservations are released (deposit policy: open question).

## R3. Staff
Preventas page: reservations per product, deposits collected, waitlist, «Llegó el producto» (stock in → reservations
become pickups). Caja applies the deposit at pickup. Allocation changes (distributor shorts) re-sort the list.
