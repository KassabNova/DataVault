# E19 Online payment with Mercado Pago — Tasks

- [ ] 1. MP test app and test users, env vars, payment model; create an Orders API order from our order (card token, OXXO, SPEI). _R1.1, R3_
  - [x] 1a. Code (2027-01-02): `TCG_MP_*` settings, `payment` table (ff67b8c9d000), `app/payments/mercadopago.py`
    (`order_body`, `Client.create_order/get_order` with 429/5xx retry and idempotency key, `start_payment`),
    `app.cli mp-check` (sandbox only, refuses a non-TEST token), tests with mocked HTTP.
  - [ ] 1b. Owner: create the app in the MP developer panel (Checkout API, Orders) and test buyer/seller users; put
    the TEST- credentials in `backend/.env`; run `mp-check --method oxxo` and `--method spei` against the sandbox.
- [ ] 2. Webhook with x-signature check (confirm manifest format), fast 200 + background GET, idempotent status mapping, stock hold following MP expiration, reconcile job. _R1.2–R1.3_
- [ ] 3. Checkout UI: MercadoPago.js card fields (3DS), OXXO/SPEI instructions page.
- [ ] 4. Orders and Caja: paid orders skip payment at pickup; sale with MP method. _R1.4_
- [ ] 5. Refunds (total/partial, 180 days), cancel, chargeback alerts, fees in reports. _R2_

Order: as listed. 
