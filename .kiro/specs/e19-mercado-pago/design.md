# E19 Online payment with Mercado Pago — Design

- Checkout API + Orders API (see requirements «Findings»). Env: `TCG_MP_ACCESS_TOKEN` (backend only), `TCG_MP_PUBLIC_KEY`
  (frontend), `TCG_MP_WEBHOOK_SECRET`; test and production credentials differ.
- `payment` table: order_id, provider `mercadopago`, mp_order_id, mp_payment_id, method (card/oxxo/paycash/spei/…),
  status + status_detail (MP values), amount, fee, expires_at, ticket_url, raw JSON, idempotency_key.
- `app/payments/mercadopago.py`: `create_order(order, method, token|None)` → POST /v1/orders (automatic, idempotency key
  = our payment row id), `get_order(id)`, `refund(id, amount|None)`, `cancel(id)`; httpx with retry on 429/5xx honoring
  Retry-After.
- Webhook `POST /api/v1/public/payments/mp/webhook`: verify x-signature, store the event, answer 200 immediately, then a
  background task does GET /v1/orders/{id} and maps status → our order (paid → «Pagado»; expired/failed → release
  stock; charged_back → alert owner). Idempotent by (mp_order_id, status).
- Checkout UI: MercadoPago.js card fields (3DS), or OXXO/SPEI → «instrucciones de pago» page with ticket_url,
  reference and the deadline; order page polls our API, never trusts the browser redirect.
- Job `mp_reconcile` every 30 min: GET pending orders past a few minutes (missed webhooks).
