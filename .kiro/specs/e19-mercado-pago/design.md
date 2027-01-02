# E19 Online payment with Mercado Pago — Design

Checkout Pro on the Orders API (owner decision 2027-01-02; see requirements «Findings: Checkout Pro on Orders»).

- Env (`backend/.env`): `TCG_MP_ACCESS_TOKEN`, `TCG_MP_PUBLIC_KEY` (only for Wallet Brick, optional),
  `TCG_MP_WEBHOOK_SECRET`; test and production apps have different credentials, both `APP_USR-…`.
- Settings (Configuración → Pagos en línea): `mp_max_installments` (1), `mp_allow_cash` (on), `mp_pending_days` (3).
- `payment` table: order_id, provider, idempotency_key, method (`checkout_pro`, then MP's payment type), amount,
  mp_order_id, mp_payment_id, status + status_detail (MP values), fee, expires_at, checkout_url, ticket_url,
  reference, error, live_mode, raw JSON.
- `app/payments/mercadopago.py`: `order_body` (items, return URLs → `/mis-pedidos/<id>`, max installments, cash on/off,
  due date), `Client.create_order/get_order/is_test_account` (httpx, retry 429/5xx honoring Retry-After, idempotency
  key), `start_payment(db, order, email)`, `apply(payment, mp_order)`.
- Flow: order placed with «Pagar ahora» → `start_payment` → browser goes to `checkout_url` → MP page → back to the
  order page, which shows «Confirmando pago…» and polls our API. Paid state only from webhook / GET.
- Webhook `POST /api/v1/public/payments/mp/webhook` (task 2): verify x-signature, store the event, answer 200 at once,
  then GET /v1/orders/{id} and map: processed → order «Pagado»; action_required → keep hold until `expires_at`;
  canceled/expired/failed → release stock; refunded/charged_back → owner alert. Idempotent by (mp_order_id, status).
- Job `mp_reconcile` every 30 min: GET open payments (missed webhooks, expirations).
- `app.cli mp-check` creates/reads orders on the test account only (refuses a token without the `test_user` tag).
