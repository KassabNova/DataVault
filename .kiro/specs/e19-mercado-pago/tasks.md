# E19 Online payment with Mercado Pago — Tasks (Checkout Pro on Orders)

- [x] 1. Test app credentials in `backend/.env`; settings (max months, cash on/off, days to pay); `payment` table
  (ff67b8c9d000, ff78c9d0e100); `app/payments/mercadopago.py` (`order_body`, `Client`, `start_payment`, `apply`);
  `app.cli mp-check` (test account only); tests with mocked HTTP. Live: test order paid with the APRO card →
  `processed/accredited`. _R1.1, R1.5, R3_
- [x] 2. Webhook `POST /api/v1/public/payments/mp/webhook`: x-signature HMAC (manifest `id:…;request-id:…;ts:…;`, taken
  from the MIT-licensed official SDK 3.7.0), rejected without `TCG_MP_WEBHOOK_SECRET`; every event stored in
  `payment_event` (ff89d0e1f200); 200 at once, then background GET + `service.sync`; last attempt wins; a later failure
  never un-pays; `mp_reconcile` every 30 min (missed webhooks + cancel unpaid orders past `expires_at`, stock back,
  email); `order_paid` email. Tests replay signed events against a fake MP; a live replay against the test account
  was accepted (good signature) and rejected (bad). _R1.2–R1.3_
  - [ ] 2b. Owner: configure the webhook URL (topic «Order») in the MP panel once the site has HTTPS, and put the
    secret signature in `TCG_MP_WEBHOOK_SECRET`. Until then the order page and the job keep orders in step.
- [x] 3. Checkout «¿Cómo pagas?» (Pagar ahora con Mercado Pago / Pagar al recoger) → `checkout_url`; order page states
  (pagado, confirmando con sondeo cada 5 s, pendiente OXXO/SPEI con ficha, rechazado con motivo e «Intentar de nuevo»,
  «Pagar con Mercado Pago» for pay-at-pickup orders); «Pagado» chips in Mis pedidos and staff Pedidos.
  Setting `mp_binary_mode` (default on): cards are approved or declined at once. Live on the test account: APRO →
  paid; OTHE and CONT → declined («tu banco rechazó el pago»), retry with APRO → paid. Without binary mode OTHE and
  CONT stayed `processing / in_process` (MP: «en unas horas te avisaremos»).
- [x] 4. Orders and Caja: paid orders show «Entregar (ya pagado)» (no charge, no open till needed); the sale records payment method
  `mercadopago` with the MP payment id (allowed only from orders.pickup, never the POS); staff can't cancel a paid order
  (refund first, task 5); refunded/charged-back orders can't be delivered. _R1.4_
- [x] 5. Refunds and cancellations: «Cancelar y reembolsar» on paid orders (customer chooses card via MP total refund, or
  store credit); returns of MP-paid sales refund part of the payment through MP (or credit); MP-paid sales can't be
  voided; 180-day limit; `payment.refunded_cents` (ff9ae1f20300); cancelling or expiring an unpaid online order cancels
  its MP order; owners emailed on chargeback or payment after cancel (`payment_alert`). _R2_
  - [x] 5b. MP fees: `fetch_fee` reads `fee_details` (collector) from GET /v1/payments/{reference_id} when a payment is
    approved; `mp_reconcile` fills missing ones. Reportes → «Pagos en línea (Mercado Pago)»: approved, fees, refunded, net.
    Chosen over the release (settlement) report: same numbers per payment, immediately, no CSV download.
  - Owner decision 2027-01-02: refunds of MP-paid orders/sales are **owner only** (fees); customers ask staff.
