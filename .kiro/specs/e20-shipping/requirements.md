# E20 Shipping — Requirements

Owner (2027-01-02): "we will use the brother QL1110 to print the labels, but we need to figure out how to ship them".
The Brother QL-1110NWB prints 4×6 in (102 × 152 mm) labels on DK-1241/1247 rolls, the standard size of carrier labels.

## R1. Rates and carrier (to decide; see open questions)
Recommended: an aggregator with an API (Skydropx or Envía.com) that quotes several carriers (Estafeta, DHL, FedEx,
Paquetexpress, 99minutos, J&T) at once and returns a 4×6 PDF label. Alternatives: a single carrier account
(Estafeta/DHL business) or local delivery in GDL (own courier / Uber/Rappi flex) for same-day.
1. At checkout, for shippable items, the customer SHALL enter the address and see rates (carrier, days, price),
   plus «Recoger en tienda» (free). Shipping requires paying online (E19).
2. Packages: the store defines box presets (toploader envelope, small box, booster box, display) with weight and size;
   each SKU category maps to a default, staff can change it when packing.
3. Singles under `ship_letter_max_cents` MAY go as a cheaper envelope option if the owner wants (open question 3).

## R2. Fulfilment
1. Staff page «Envíos»: paid orders to ship → choose box → «Comprar guía» → label PDF printed on the QL-1110 (4×6,
   through the browser print dialog; optional direct printing later), packing slip with the order lines.
2. Tracking number and link SHALL be emailed (and WhatsApp, E24) to the customer; status updates from the aggregator
   webhook shown in «Mis pedidos».
3. Shipping cost is charged to the customer as a line in the order (and in the CFDI, E18).

## Open questions
1. Aggregator (Skydropx / Envía) or a direct carrier account? 2. Ship nationwide, or start with GDL metro + local
delivery? 3. Cheap option for singles (sobre con toploader by «Estafeta Día Siguiente Terrestre» or similar)?
4. Free shipping over an amount?
