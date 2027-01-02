# E19 Online payment with Mercado Pago — Requirements

Owner (2027-01-02): "we will integrate with mercado pago". Today online orders are reserved and paid at pickup.
**Decision (owner, 2027-01-02): Checkout Pro** — the customer pays on Mercado Pago's page, which handles card data,
3DS, OXXO, SPEI, MP balance and months. Built on the Orders API (`processing_mode: manual`, `checkout_url`).

## R1. Pay online
1. At checkout the customer SHALL choose «Pagar ahora» (Mercado Pago Checkout Pro: card, OXXO, SPEI, Mercado Pago
   balance) or «Pagar al recoger» (current flow; owner can turn it off per category).
5. Months (installments): the owner sets the maximum (setting `mp_max_installments`, default 1). OXXO / cash
   (`mp_allow_cash`) and SPEI (`mp_allow_spei`) are **off by default** (owner, 2027-01-02): online payment is card or
   MP balance only, approved or declined at once; cash customers pay at pickup. Days to pay offline `mp_pending_days`.
2. Stock is held as today while the payment is pending; OXXO/SPEI pending payments hold stock for
   `mp_pending_hours` (default 48), then the order expires and stock returns.
3. Payment state SHALL come only from Mercado Pago webhooks verified with the signature secret (and a GET to the MP
   API to confirm), never from the browser redirect.
4. Paid orders show «Pagado» in Pedidos; pickup needs no payment at Caja; the sale is recorded with payment method
   «Mercado Pago» and the MP payment id, and counts for CFDI (E18) on the payment date.

## R2. Refunds and fees
1. Cancelling a paid order or returning items SHALL refund through the MP API (full or partial) and log it.
2. MP fees SHALL be stored per payment for the sales report (E23).

## R3. Security
Access token and webhook secret in `backend/.env`; webhook endpoint public but rejects bad signatures; idempotent by
payment id. Sandbox credentials for tests.

## Open questions
1. Checkout Pro (redirect to MP) or Bricks (card form inside the site)? Spec assumes Checkout Pro (least PCI work).
2. Allow «Pagar al recoger» to stay? 3. Will shipping (E20) require paying online? (assumed yes)

## Findings from the Mercado Pago docs (2027-01-02)
Read: Checkout API (Orders) overview, integration model, notifications, order status, refunds/cancellations,
«otros medios de pago» (OXXO etc.) and SPEI pages on mercadopago.com.mx/developers.

- **Three products, one account.** *Checkout Pro* redirects to Mercado Pago (least work; adds MP balance and Meses sin
  Tarjeta). *Checkout Bricks* are ready-made forms inside our site. *Checkout API* (the page the owner linked) is fully
  custom inside our site. Checkout API methods in MX: credit/debit card, SPEI, OXXO, PayCash, Banamex, Santander,
  BBVA Bancomer; MP balance and Meses sin Tarjeta only via Pro/Bricks.
- **Orders API is the current way.** `POST /v1/orders` (header `X-Idempotency-Key`, Bearer access token) replaces the
  legacy Payments API; one order can hold several transactions and returns every validation error at once.
  `processing_mode`: `automatic` (create and process in one call) or `manual` (create, then process/capture later;
  orders not finished by `expiration_time`, default `P1D`, close by themselves and notify us).
- **Cards never touch our server.** Card data is tokenized in the browser with MercadoPago.js (public key); the backend
  sends only the `token` in `transactions.payments[].payment_method`. Keeps us out of PCI scope beyond SAQ-A-like.
  3DS 2.0 is supported and should be on.
- **Cash and transfer are asynchronous.** OXXO/PayCash (`type: ticket`) return `status: action_required`,
  `status_detail: waiting_payment` with a `ticket_url`, `barcode_content` and `reference` to show the customer;
  SPEI (`id: clabe`, `type: bank_transfer`) returns `waiting_transfer` and a `ticket_url` with the CLABE. A per-payment
  `expiration_time` (e.g. `P3D`) sets how long they can pay. ⇒ our stock hold (R1.2) must follow that expiration.
- **Order statuses to handle:** created; processing/in_process; action_required (waiting_payment, waiting_transfer,
  waiting_capture); processed/accredited (paid) and processed/partially_refunded; refunded; canceled (canceled,
  expired); failed (failed, expired); charged_back (in_process, settled, reimbursed).
- **Webhooks:** configured in the MP developer panel (topic «Order»), separate URLs for test and production; MP POSTs
  JSON with `action` (e.g. `order.processed`) and `data` (id, status, status_detail, external_reference,
  transactions), query `?data.id=…&type=order`. Verify the `x-signature` header (`ts=…,v1=<HMAC>`) with the app's
  secret signature and `x-request-id` (the official Python SDK has `WebhookSignatureValidator`; the no-SDK manifest
  format still to confirm in task 2). Answer 200/201 within 22 s or MP retries every 15 min, then less often, but
  keeps sending ⇒ handler must be fast and idempotent; do the work after answering, then `GET /v1/orders/{id}` as
  the source of truth.
- **Refunds:** `POST /v1/orders/{id}/refund` — `{}` for total, `{"transactions":[{"id": "<PAY…>", "amount": "10.00"}]}`
  for partial; within **180 days**; needs enough balance in our MP account; same idempotency key returns the original
  response, `409 idempotency_key_already_used` means check `transactions.refunds`. Cancel (`/cancel`) only for orders
  not yet processed. Chargebacks have their own notifications.
- **Other:** `external_reference` = our order id; rate limits answer 429 with `Retry-After`; test users and test cards
  exist per country; MP has an «integration quality» check before production and release/transaction reports
  (fees, payouts) we can reconcile in E23.

### Recommendation at the time (superseded by the owner's decision for Checkout Pro)
Use **Checkout API with Orders, automatic mode**: card form via MercadoPago.js Secure Fields (3DS on) plus OXXO and SPEI
as «paga después» options showing the ticket/CLABE. It keeps the customer on sectorseven.mx as the owner's link
suggests. Add Checkout Pro later only if Meses sin Tarjeta or MP balance are wanted. Open question 1 is answered by
this unless the owner prefers the simpler redirect.

## Findings: Checkout Pro on Orders (2027-01-02, docs «checkout-pro-orders» + live test account)
- Create: `POST /v1/orders` with `processing_mode: manual`, `items` (must add up to `total_amount`), `payer.email`;
  response has `id` (test ids start with `ORDTST`), `status: created`, `checkout_url`, `client_token` (Wallet Brick).
- Return URLs in `config.online` (`success_url`, `pending_url`, `failure_url`, `auto_return: approved|all`); the
  redirect carries payment_id/status/order_id but MUST be confirmed with GET /v1/orders/{id} or the webhook.
- `config.payment_method`: `not_allowed_types` (e.g. `ticket`), `not_allowed_ids` (card brands), `max_installments`.
  **There is no way to offer only some month options (e.g. 3 and 6 but not 9); only a maximum.**
- `config.default_payment_due_date` (P3D recommended; offline payments clear up to 2 business hours later; paid after
  the due date = refunded to the payer's MP account). `expiration_time` = how long the order can be paid.
- `capture_mode: automatic` = binary mode (no pending; lowers approval). Refunds `/v1/orders/{id}/refund`, 180 days.
- Test credentials also start with `APP_USR-`; the test seller's `/users/me` has tag `test_user`. Test cards:
  holder name sets the result (APRO approved, OTHE rejected, CONT pending, FUND insufficient funds…); no test buyer
  account needed (pay as guest).
- Live test (2027-01-02): order ORDTST01MBAFKCF4…, Mastercard 5474…0366 «APRO», 1 payment of $464 → GET shows
  `processed / accredited`, payment PAY01…, type credit_card. With `max_installments: 3` the page offered only 1 and 3
  months; 3 months cost the buyer $500.70 (interest ~7.9 % charged to the buyer, not to us). `/v1/payment_methods/
  installments` on this account: 3 → 7.91 %, 6 → 12.33 %, 9 → 16.84 %, 12 → 21.83 %, 18 → 30.51 % buyer interest.
  Whether the store pays instead depends on offering «meses sin intereses» in the MP account (not checked).
- The checkout page refuses a headless-browser user agent («Hubo un error accediendo a esta página»); a normal
  browser UA works.
