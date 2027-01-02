# E18 CFDI invoicing (facturación) — Design

- `cfdi_document` (type I/E, period, uuid, status, totals, xml_path, pdf_path, pac_response), `cfdi_concept`
  (document, sale_id or order_id, amounts), `customer_fiscal` (rfc, name, regime, cp, uso).
- `app/cfdi/` with a PAC adapter interface (`stamp(xml) → uuid/xml`, `cancel(uuid, motive)`) and one implementation
  after the owner picks the PAC; XML built with the SAT 4.0 schema; tests against the PAC sandbox.
- Jobs `cfdi_global_build` (after the day closes, store time) and optional auto-stamp.
- Staff page Facturación (drafts, stamped, cancel, monthly zip); customer form on /factura/<ticket token>.
