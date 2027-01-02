# E19 Online payment with Mercado Pago — Tasks (Checkout Pro on Orders)

- [x] 1. Test app credentials in `backend/.env`; settings (max months, cash on/off, days to pay); `payment` table
  (ff67b8c9d000, ff78c9d0e100); `app/payments/mercadopago.py` (`order_body`, `Client`, `start_payment`, `apply`);
  `app.cli mp-check` (test account only); tests with mocked HTTP. Live: test order paid with the APRO card →
  `processed/accredited`. _R1.1, R1.5, R3_
- [ ] 2. Webhook with x-signature check (confirm manifest format), fast 200 + background GET, idempotent status mapping,
  stock hold until `expires_at`, `mp_reconcile` job. Needs a public URL for MP to reach (tunnel) or tests with
  replayed events. _R1.2–R1.3_
- [ ] 3. Checkout: «Pagar ahora / Pagar al recoger» choice, redirect to `checkout_url`, order page «Confirmando
  pago…» with polling, retry link for a failed payment.
- [ ] 4. Orders and Caja: paid orders skip payment at pickup; sale with method «Mercado Pago» and the MP payment id. _R1.4_
- [ ] 5. Refunds (total/partial, 180 days), cancel, chargeback alerts, MP fees in reports. _R2_
