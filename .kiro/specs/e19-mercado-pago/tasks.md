# E19 Online payment with Mercado Pago — Tasks

- [ ] 1. MP test app and test users, env vars, payment model; create an Orders API order from our order (card token, OXXO, SPEI). _R1.1, R3_
- [ ] 2. Webhook with x-signature check (confirm manifest format), fast 200 + background GET, idempotent status mapping, stock hold following MP expiration, reconcile job. _R1.2–R1.3_
- [ ] 3. Checkout UI: MercadoPago.js card fields (3DS), OXXO/SPEI instructions page.
- [ ] 4. Orders and Caja: paid orders skip payment at pickup; sale with MP method. _R1.4_
- [ ] 5. Refunds (total/partial, 180 days), cancel, chargeback alerts, fees in reports. _R2_

Order: as listed. 
