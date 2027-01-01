# E14 Online buylist — Design

## Data
- `buylist_quote`: id, customer_id, status (`sent | opened | accepted | cancelled | expired`), valid_until,
  cash_total_cents, credit_total_cents, trade_in_id (when opened at the counter), created_at, updated_at.
- `buylist_quote_item`: quote_id, card_id, finish, condition, language, quantity, offer_cents (per unit, cash, at
  send time), seq.
- `buylist_wanted` (R4): card_id or set_id, bonus_pct, wanted_qty, note.
- Settings: `buylist_online_enabled` (true), `buylist_quote_days` (3), `buylist_max_per_card` (10),
  `buylist_online_pct` (100, % of the counter offer; owner: same as the counter).

## Offers
One function for both places: `offers.quote(db, card_id, condition, language, finish)` (E6) plus the online
percentage and the «Buscamos» bonus. The public endpoint returns only `offer_cents`, `credit_offer_cents`, `flagged`
and `excluded_reason`; `market_cents` and `basis` are stripped server-side (owner rule: no market prices to
customers). A test asserts the public JSON has no market field.

## API
- Public: `GET /public/buylist/offers?q=&game=&condition=&page=` (search + offers), `GET /public/buylist/offer/{card}`.
- Customer: `GET/POST /public/buylist/quotes`, `GET /public/buylist/quotes/{id}`, `POST .../{id}/cancel`.
- Staff: `GET /buylist/quotes?q=&status=`, `POST /buylist/quotes/{id}/open` → trade-in draft (lines copied, each
  line keeps `quoted_offer_cents`), shown side by side with today's offer in Compras.
- Job `buylist_quote_expire` (daily).

## Frontend
- `/vende` page (shop layout): explainer, search, result tiles with a condition picker and «Agregar», the list in a
  side panel (drawer on mobile), totals in cash and credit, «Enviar a la tienda».
- Browser list in `localStorage` (`s7_buylist`), merged into the account on sign-in.
- Card page: «Te la compramos en $X» line.
- `/cuenta` → «Mis ventas».
- Staff Compras: «Cotizaciones en línea» tab and «Abrir en caja».
- Email template `buylist_quote` (es/en).

## Not in scope
Shipping-in, payouts before checking, automatic grading from photos.
