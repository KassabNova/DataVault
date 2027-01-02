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
