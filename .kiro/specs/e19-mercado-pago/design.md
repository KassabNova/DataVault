# E19 Online payment with Mercado Pago — Design

- `payment` (order_id, provider, provider_id, status, amount, fee, raw), states pending/approved/rejected/refunded.
- `app/payments/mercadopago.py` (create preference with external_reference = order id, back URLs, notification_url),
  webhook route `/api/v1/public/payments/mp/webhook`, job that expires stale pending payments.
- Frontend: checkout choice, return page that polls the order status.
