# E18 CFDI invoicing (facturación) — Requirements

Owner (2027-01-02): "a weekly or daily CFDI for what we sold in the day". In Mexico, sales to the public without
an individual invoice go into a **factura global** (CFDI 4.0, receptor «PÚBLICO EN GENERAL», RFC XAXX010101000,
with `InformacionGlobal`: periodicidad diaria / semanal / mensual). Customers who ask for their own invoice get one
and that sale leaves the global. Stamping goes through a PAC (e.g. Facturama, SW Sapien, Finkok).

## R1. Global invoice
1. A job SHALL build the factura global for each period (`cfdi_global_period`: daily or weekly; default daily) from
   completed sales and picked-up online orders paid in that period, excluding sales already invoiced individually
   and excluding store credit redemptions as payment (they are not income).
2. Concepts: one per ticket (the SAT rule for global invoices: each sale's folio as `NoIdentificacion`, clave
   01010101 «No existe en el catálogo», unit ACT), with IVA 16 % broken out from the tax-included price; tax
   categories with 0 % or exempt follow their setting.
3. Staff SHALL review the draft (totals by payment method, IVA, number of tickets) and press «Timbrar», or it is
   stamped automatically at `cfdi_auto_hour` if set. The stamped XML and PDF are kept and downloadable.
4. Returns after stamping SHALL create a CFDI de egreso (nota de crédito) related to the global, not edit it.

## R2. Individual invoice on request
1. On the ticket (printed QR / link) and in «Mis pedidos», a customer SHALL request an invoice within the same month:
   RFC, razón social, régimen fiscal, código postal, uso CFDI, email. Saved on the customer for next time.
2. Staff SHALL also issue one from Ventas. If the period's global was already stamped, the sale is removed from it
   by the rules SAT allows (cancel and re-issue the global, or keep and note it; see open question 3).

## R3. Cancellation and records
1. Cancel with motive (01–04) through the PAC; status tracked. 2. Monthly report of all CFDI (XML zip) for the
   accountant. 3. PAC credentials and the CSD (.cer/.key + password) SHALL be secrets (env or encrypted), never in
   the database in plain text, never in logs.

## Open questions (owner / accountant)
1. Your RFC, régimen fiscal and lugar de expedición (CP); which PAC (or whether your accountant already uses one).
2. Daily or weekly global? (spec default daily; weekly is allowed for RESICO/some regimes—confirm with accountant)
3. When a customer asks for an invoice after the global is stamped: cancel/re-issue the global, or refuse after the
   period closes?
4. Do event entries, ludoteca access and 3D-printing services use different SAT product keys?
