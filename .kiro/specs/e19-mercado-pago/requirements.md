# E19 Online payment with Mercado Pago — Requirements

Owner (2027-01-02): "we will integrate with mercado pago". Today online orders are reserved and paid at pickup.

## R1. Pay online
1. At checkout the customer SHALL choose «Pagar ahora» (Mercado Pago Checkout Pro: card, OXXO, SPEI, Mercado Pago
   balance) or «Pagar al recoger» (current flow; owner can turn it off per category).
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

### Recommendation (replaces the Checkout Pro assumption above)
Use **Checkout API with Orders, automatic mode**: card form via MercadoPago.js Secure Fields (3DS on) plus OXXO and SPEI
as «paga después» options showing the ticket/CLABE. It keeps the customer on sectorseven.mx as the owner's link
suggests. Add Checkout Pro later only if Meses sin Tarjeta or MP balance are wanted. Open question 1 is answered by
this unless the owner prefers the simpler redirect.
