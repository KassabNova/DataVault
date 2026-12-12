# E2 Customers, Store Credit and Points — Requirements

## Introduction

E2 adds customers to the counter: staff find or create a customer at the POS, the sale is linked to them, they earn points, and they can pay with store credit or redeem points. Store credit comes from trade-ins, refunds and tournament prizes. Customers who stop coming in get re-engagement emails if they opted in. The owner sees what the store owes in credit and points.

Decisions referenced: D2, D3, D4, D7 in `../DECISIONS.md`. Research: `docs/research/loyalty-programs.md` (section 4 is the base design the owner accepted).

## Dependencies

| Needs | From |
|---|---|
| Customer accounts, login methods, set-password links, email sending, staff identity | E0 tasks 5–7 |
| SKU categories, POS sale lines and payments, returns, shifts | E1 |
| Tournament attendance and prizes (calls E2's award and credit APIs) | E3 |
| Buylist / trade-in screen (calls E2's credit grant) | E6 |

## Current state (verified 2026-12-12)

- `customer`: 1 row (Juan García, created by the shop flow), fields email, hashed password, name, phone, active. Used only by the online shop.
- Sales, trade-ins and tournament players have no link to customers. `trade_in.payment_method` is a free string; the one trade-in was paid in cash.
- No balances, ledger, or marketing consent anywhere.

## Glossary

- **Store credit:** money the store owes a customer, usable like cash at the POS. Sources: trade-ins, refunds, tournament prizes, owner adjustments.
- **Points:** loyalty reward; 1 point = $1 MXN when redeemed. Stored in hundredths so 1 % of $45 (0.45 points) isn't lost.
- **Ledger entry:** one change to a customer's credit or points, with reason, reference and who made it. Balances are the sum of entries.
- **Activity:** a sale, return, trade-in, tournament attendance or redemption by the customer. Logging in or opening an email isn't activity.
- **Earning base:** the part of a ticket line paid with cash, card or transfer, tax included.

## Requirements

### R1. Customer profiles

1. A customer SHALL have: name, email (required, unique), phone (optional, unique when set), birthday month and day (optional), preferred language, marketing opt-in (default off), privacy notice accepted at (time), customer code, notes (staff only), active flag.
2. THE customer code SHALL be a short unique code (e.g. `C7K2Q`) shown as text and QR code on the customer's account page, so staff can scan it from the customer's phone.
3. Staff SHALL create a customer at the POS with name and email (phone optional); THE system SHALL send the set-password link (E0 R2.2). Accepting the privacy notice is recorded when the customer sets the password or registers online.
4. Staff SHALL edit profiles; changing email SHALL send a new set-password link to the new address.
5. THE existing customer row SHALL be kept and get a customer code.

### R2. Finding customers at the POS

1. Staff SHALL find a customer by phone, email, name or customer code (typed or scanned) from one search box in under a second.
2. THE POS SHALL show the selected customer's name, store credit balance and points balance.
3. A ticket MAY be completed without a customer (walk-in); points are then not earned.

### R3. Ledger and balances

1. Every change to store credit or points SHALL be a ledger entry with: customer, account (`credit` \| `points`), amount (cents, positive or negative), balance after, reason, reference (sale, return, trade-in, tournament, adjustment), staff, time and note.
2. Balances SHALL equal the sum of ledger entries; a test SHALL check this after every operation.
3. Store credit SHALL never go below zero.
4. Points MAY go below zero only when a return reverses points already spent; a negative points balance can't be redeemed until it is positive again.
5. Ledger entries SHALL never be edited or deleted; corrections are new entries.
6. Nothing expires (D4): there is no expiry job and no expiry date on any entry.

### R4. Store credit

1. Staff SHALL grant store credit for a trade-in, recording the cards taken in (E6 builds the full buylist screen; E2 provides the credit side and a simple trade-in form).
2. A return MAY refund to store credit (E1 R8.2).
3. E3 SHALL be able to grant credit as a tournament prize.
4. Manual credit adjustments SHALL require a reason; adjustments above a setting (default $500 MXN) SHALL be owner-only.
5. At the POS, store credit SHALL be a payment method usable for up to 100 % of a ticket.

### R5. Earning points

1. Points SHALL be earned on completed sales linked to a customer, per line: earning base × the line category's earn rate. Defaults (settings per category): board games, accessories, drinks, snacks, food 5 %; sealed 2 %; singles 1 %; services and events 0 %.
2. THE part of a ticket paid with store credit SHALL NOT earn points (D4); it is spread over the lines in proportion to their totals.
3. Cash bonus (D4): the part of a ticket paid in cash SHALL earn an extra rate (default 2 %, setting) on top of the category rate.
4. Points earned per ticket SHALL be capped (default 500 points, setting).
5. Points SHALL be credited when the sale completes and shown on the receipt with the new balance.
6. A tournament attendance SHALL award a flat amount (default 10 points, setting) through an API E3 calls.
7. A birthday award (default 50 points, setting, 0 = off) SHALL be granted once per year in the customer's birthday month, at their first activity in that month.

### R6. Redeeming points

1. Points SHALL be redeemed at the POS as a **discount on the ticket**, not as a payment, so the tax base is reduced (LIVA Art. 7; research Q5).
2. Redemption SHALL be in multiples of a setting (default 50 points), up to 50 % of the ticket total (setting), and never more than the positive balance.
3. A ticket that redeems points SHALL still earn points on the part paid with cash, card or transfer.
4. Redemption SHALL be staff-confirmed; above a setting (default 500 points) THE system SHALL ask for the customer's PIN or a one-time code sent to their email (research open question 9).

### R7. Returns and voids

1. Voiding a sale SHALL reverse every ledger entry it created (points earned, points redeemed, credit paid).
2. A partial return SHALL reverse points earned on the returned lines in proportion, and give back redeemed points and store credit in proportion to the refunded amount, according to the refund method.

### R8. Customer view

1. A logged-in customer SHALL see their credit and points balances, ledger history (date, reason, amount) and customer code / QR on the shop's account page.
2. Staff SHALL see the same on the customer detail page, plus purchase history and notes.

### R9. Re-engagement emails

1. A daily job SHALL email customers who opted in to marketing when the days since their last activity reach each step of the schedule: 182, 273, 335, 358 and 364 days (the "6 months, 3 months, 1 month, 1 week, 1 day" schedule of D4, counted toward one year of inactivity). After the last step no more re-engagement emails are sent until the customer has activity again.
2. Each email SHALL show the customer's credit and points balances and SHALL include a one-click unsubscribe link that turns off the marketing opt-in.
3. The same step SHALL never be sent twice for the same period of inactivity; activity resets the schedule.
4. Customers with no balance SHALL still get the emails if opted in (setting to require a balance, default off).
5. Emails SHALL go through the E0 email sender (Brevo SMTP in production) and appear in the email outbox.

### R10. Liability report

1. THE owner SHALL see total outstanding store credit and total outstanding points (valued at $1 MXN each), with the number of customers holding each.
2. A monthly rollforward SHALL show, for credit and for points: opening balance, issued (by reason), used (by reason), adjustments, closing balance. Exportable as CSV.

### R11. Privacy and terms

1. Registration and the set-password page SHALL show the privacy notice (aviso de privacidad) and the program terms (earn rates, redemption rules, no expiry, right to change with notice) from owner-editable text, and record acceptance.
2. A customer SHALL be able to request deletion; staff SHALL anonymize the profile (name, email, phone, birthday removed) while keeping ledger totals and sales for accounting. Accounts with a positive balance SHALL warn staff first.
3. Changes to earn and redemption settings SHALL be written to the audit log.

## Out of scope

Tiers, referrals, gift cards, prize walls, cashback in cash, SMS/WhatsApp messages, CFDI handling of discounts (the receipt shows redemption as a discount line; invoicing is for the contador), loyalty in the online shop checkout (customers see balances online but redeem at the counter in E2).
