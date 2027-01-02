# E20 Shipping — Design

- `shipment` (order, provider, carrier, service, rate, tracking, label_path, status), `box_preset`.
- `app/shipping/<provider>.py` adapter: `quote(from, to, parcel)`, `buy(rate_id)`, `track(id)`; webhook route.
- Label page sized `@page { size: 102mm 152mm }` for the QL-1110; address form with CP validation (SEPOMEX list).
