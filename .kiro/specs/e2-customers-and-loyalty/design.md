# E2 Customers, Store Credit and Points — Design

Implements `requirements.md`. Decisions: D2, D3, D4, D7.

## Data model

```mermaid
erDiagram
  customer ||--o{ ledger_entry : has
  customer ||--o{ sale : "buys"
  customer ||--o{ trade_in : "sells"
  customer ||--o{ marketing_send : "receives"
  sale ||--o{ ledger_entry : creates
  trade_in ||--o{ ledger_entry : creates
```

**`customer`** (E0 adds `locale`, `marketing_opt_in`, `token_version`, `email_verified_at`; E2 adds):

| Column | Notes |
|---|---|
| code | unique, 5 chars from `23456789ABCDEFGHJKMNPQRSTUVWXYZ` (no 0/O/1/I/L) |
| birthday_month, birthday_day | nullable |
| privacy_accepted_at, terms_version_accepted | |
| notes | staff only |
| credit_balance_cents, points_balance_cents | cached; `CHECK (credit_balance_cents >= 0)` |
| last_activity_at | updated by the ledger service and sales |
| reengagement_step, reengagement_since | last step sent and the activity time it was counted from |
| anonymized_at | |

`phone` gets a partial unique index (normalized to digits, `+52` prefix stripped).

**`ledger_entry`**: `id`, `customer_id`, `account` (`credit` \| `points`), `delta_cents`, `balance_after_cents`, `reason`, `ref_type`, `ref_id`, `reverses_entry_id`, `staff_user_id`, `note`, `created_at`. Index (`customer_id`, `account`, `id`).

Reasons: `credit`: `trade_in`, `refund`, `tournament_prize`, `sale_payment` (negative), `void_reversal`, `return`, `adjustment`, `migration`. `points`: `sale_earn`, `cash_bonus`, `redeem` (negative), `tournament_attendance`, `birthday`, `void_reversal`, `return`, `adjustment`.

**`sale`** (E1) gains `customer_id`, `points_earned_cents`, `points_redeemed_cents`. Redemption is stored as a ticket-level discount with `discount_source = points`, separate from staff discounts, so reports can tell them apart.

**`trade_in`** gains `customer_id`, `payout_method` (`cash` \| `credit`), `staff_user_id`; money already in cents from E1.

**`marketing_send`**: `id`, `customer_id`, `kind` (`reengagement`), `step_days`, `activity_since`, `outbox_id`, `created_at`. Unique (`customer_id`, `kind`, `step_days`, `activity_since`) prevents sending a step twice (R9.3).

**`unsubscribe_token`**: signed token (HMAC of customer id + purpose with `TCG_SECRET_KEY`), not stored; the link works without login and only turns off `marketing_opt_in`.

Points are stored in hundredths (`*_cents`), because 1 point = $1 MXN = 100 cents. Display is whole points, rounded down.

## Ledger service

`app/services/ledger.py` is the only writer of `ledger_entry` and the cached balances (same pattern as E1's inventory service):

```python
async def post(db, customer_id, account, delta_cents, reason, *, ref=None, staff=None,
               note=None, allow_negative=False, reverses=None) -> LedgerEntry
```

- Updates the cached balance with a conditional `UPDATE … WHERE credit_balance_cents + :d >= 0` and raises `InsufficientCredit` when no row changes.
- Writes the entry with `balance_after_cents`.
- Sets `last_activity_at` for reasons that count as activity (everything except `adjustment` and `migration`).
- `reverse(entry_id)` posts the opposite amount with `reverses_entry_id`.

Property test: random sequences of posts and reversals keep `balance = Σ entries` and credit ≥ 0.

## Points arithmetic

All integer cents, reusing E1's `spread` and `percent_of` (largest remainder, half-up).

For a ticket with lines `L` (tax-included totals after line and ticket discounts, from E1) and payments `P`:

1. `noncash_credit = Σ P[credit]` — spread over lines by line total → `credit_share[i]`.
2. `earn_base[i] = total[i] − credit_share[i]` (cash, card and transfer portions).
3. `earn[i] = percent_of(earn_base[i], rate_bp[category(i)])`.
4. `cash_bonus = percent_of(Σ P[cash] − change, cash_bonus_bp)`; cash is assumed to cover lines in proportion, so the bonus applies to the cash amount actually kept.
5. `points = min(Σ earn[i] + cash_bonus, cap)`.

Points redemption happens before step 1: it is a ticket discount (E1 R5.4 path, `discount_source = points`), so the line totals above are already net of it and tax is computed on the reduced amount. Redeemed amount must be a multiple of the redemption step, ≤ 50 % of the ticket total before redemption, ≤ positive balance.

Worked example (default rates): sealed box $2,200 + coke $25; customer redeems 100 points ($100); pays $1,000 credit and $1,125 cash.

| | Box | Coke |
|---|---|---|
| Total after $100 points discount | $2,101.12 | $23.88 |
| Credit share of $1,000 | $988.76 | $11.24 |
| Earn base | $1,112.36 | $12.64 |
| Rate | 2 % | 5 % |
| Earned | 22.25 pts | 0.63 pts |

Cash bonus: 2 % of $1,125 = 22.50 pts. Total 45.38 pts (shown as 45). The same function is unit-tested with this example and shared with the TypeScript cart display, like E1's tax vectors.

**Returns:** for a returned fraction `f = refunded / original line total` per line, post `−f × earn[i]` points (allow negative), and give back `f`-share of redeemed points and of credit paid when the refund method is the original method. Voids reverse all entries of the sale.

## POS changes (E1 screens)

- Customer box at the top of the cart: search (phone/email/name/code), scan QR, "Nuevo cliente" quick form (name, email, phone). Selected customer shows credit and points.
- **Canjear puntos** button: amount picker in steps of 50 up to the allowed maximum; above 500 points it asks for the customer's PIN or sends a 6-digit code to their email (valid 10 minutes).
- **Store credit** payment button in the payments panel, prefilled with min(balance, remaining).
- Receipt: customer name, points redeemed (discount line), points earned, new points and credit balances.

## Trade-in (minimal, until E6)

`POST /api/v1/trade-ins` gains `customer_id` and `payout_method`. With `credit`, it posts a `trade_in` credit entry for the total; with `cash`, it records a cash-out movement on the open shift (E1 R9.2). The full buylist screen (search, quotes, condition per card, stock intake into SKUs) is E6.

## Re-engagement job

`reengagement_emails` (E0 job, daily 16:00 UTC = 10:00 CDMX):

```
steps = [182, 273, 335, 358, 364]   # setting
for customer in opted-in, active, not anonymized, with last_activity_at:
    days = today - last_activity_at.date()
    due = largest step ≤ days
    if due and (customer.reengagement_since != last_activity_at or customer.reengagement_step < due):
        insert marketing_send (unique) → if inserted: queue email, update step and since
```

A customer with no activity ever (only registered) counts from `created_at`. One job item per customer batch of 200. If the job didn't run for a few days, the customer gets only the latest due step, not every missed one.

Email: subject and body per locale with name, balances, last visit date, store address and hours (settings), unsubscribe link `/public/unsubscribe?t=<token>`.

## Settings (E0 registry)

| Key | Default |
|---|---|
| `points_rate_bp.<category>` | single 100, sealed 200, board_game/accessory/drink/snack/food 500, service/event 0 |
| `points_cash_bonus_bp` | 200 |
| `points_cap_per_ticket` | 500 |
| `points_redeem_step` | 50 |
| `points_redeem_max_pct` | 50 |
| `points_redeem_confirm_above` | 500 |
| `points_tournament_attendance` | 10 |
| `points_birthday` | 50 |
| `credit_adjust_owner_above_cents` | 50000 |
| `reengagement_steps_days` | `182,273,335,358,364` |
| `reengagement_require_balance` | false |
| `privacy_notice_text`, `loyalty_terms_text`, `loyalty_terms_version` | placeholders for the owner |

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/customers?q=` | Search (phone, email, name, code) |
| POST | `/api/v1/customers` | Create (E0 task 6 adds set-password link) |
| GET / PATCH | `/api/v1/customers/{id}` | Detail with balances; edit |
| GET | `/api/v1/customers/{id}/ledger` | Entries |
| POST | `/api/v1/customers/{id}/credit-adjustments`, `/points-adjustments` | Manual adjustments |
| POST | `/api/v1/customers/{id}/redeem-code` | Send one-time redemption code |
| POST | `/api/v1/customers/{id}/anonymize` | Privacy deletion |
| GET | `/api/v1/reports/liability`, `/liability/rollforward?month=` (+ `.csv`) | R10 |
| GET | `/api/v1/public/me/loyalty` | Customer balances, history, code |
| GET | `/api/v1/public/unsubscribe?t=` | One-click unsubscribe |
| POST | `/api/v1/loyalty/tournament-attendance` | For E3 |

`POST /api/v1/sales` (E1) accepts `customer_id`, `points_redeem_cents`, `redeem_code`, and `store_credit` payments.

## Frontend

| Page | Change |
|---|---|
| POS | Customer box, redeem points, store credit payment, receipt lines |
| Customers (new) | List with search and balances; detail with profile, ledger, purchases, adjustments, anonymize |
| Shop → Mi cuenta | Balances, history, QR code of the customer code |
| Settings → Lealtad | Earn rates per category, cash bonus, cap, redemption rules, birthday, re-engagement steps, privacy and terms text |
| Reports → Pasivos | Liability totals and monthly rollforward |
| Trade-in (simple form) | Customer, cards, total, cash or credit |

## Testing

| Level | What |
|---|---|
| Unit | Points arithmetic vectors (worked example, credit share, cash bonus, cap, rounding), redemption limits, customer code generation, phone normalization, re-engagement step selection |
| Property | Ledger invariants (balance = Σ, credit ≥ 0) over random operations |
| Integration | Sale with customer earns points; credit payment reduces balance and earns nothing on that share; redemption reduces tax; void reverses everything; partial return reverses proportionally; trade-in for credit; manual adjustment owner limit; birthday once a year; re-engagement sends each step once and resets on activity; unsubscribe link; anonymize keeps totals |

## Risks

| Risk | Mitigation |
|---|---|
| Never-expiring balances grow without bound | Liability report and rollforward; terms allow changing rates with notice |
| Staff fraud (granting credit, redeeming for others) | Every entry records staff and reason; owner-only large adjustments; customer code or one-time code above threshold |
| Disagreement between cart display and server points | Shared vectors in Python and TypeScript |
| Marketing email without consent | Opt-in default off, unsubscribe link, sends recorded |

## Open questions

1. **Tax base for points:** points are earned on tax-included amounts (what the customer pays). OK, or on the pre-tax amount?
2. **Birthday bonus and per-ticket cap:** the research recommends 50 birthday points and a 500-point cap per ticket; D4 didn't mention them. Keep both (defaults above), or turn them off?
3. **Re-engagement schedule:** with nothing expiring, the design reads "6 months, 3 months, 1 month, 1 week, 1 day" as days of inactivity 182, 273, 335, 358 and 364, then stops. Is that what you meant, or do you prefer something like 60, 120 and 180 days?
4. **Redemption above 500 points:** ask for a one-time code sent to the customer's email, or just staff confirmation?
