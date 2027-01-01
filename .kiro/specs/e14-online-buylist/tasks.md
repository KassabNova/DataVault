# E14 Online buylist — Tasks

Owner answers recorded 2027-01-01 (requirements.md); ready to build.

- [x] 1. Quote model, settings, public offers endpoint without market fields (test that it never leaks them). _R1, R5_
- [x] 2. `/vende` page: explainer, search with offers, condition picker, browser list with totals. _R1, R2.1–2.2_
- [x] 3. Send a quote: account, caps, rate limit, email, «Mis ventas», cancel; expiry job. _R2.3–2.5, R3.4, R5_
- [x] 4. Staff: quotes tab in Compras, open as trade-in draft with quoted vs today's offer, accept/cancel closes or
  reopens the quote, activity log. _R3_
- [x] 5. Card page «Te la compramos en $X». _R1.5_
- [x] 6. «Buscamos» list with bonus and wanted quantity (owner: now). _R4_

Order: 1 → 2 → 3 → 4, then 5 and 6.

Notes (2027-01-01): all tasks done. Migration fde9f0a1b200 (`buylist_quote`, `buylist_quote_item`, `buylist_wanted`,
`trade_in.quote_id`); `app/buylist/online.py` (offers = counter × `buylist_online_pct`, finishes normal/foil/etched
like trade-ins, search with «Buscamos» first, quotes, caps, rate limit, open at the counter, expiry);
«Buscamos» bonus applied inside `offers.quote`, so the counter pays it too; `routers/online_buylist.py` (public
`/public/buylist/*`, staff `/buylist/quotes`, `/buylist/wanted` owner edits); job `buylist_quote_expire` (02:00);
email `buylist_quote`; frontend `/vende`, «Mis ventas» on /cuenta, card page «Te la compramos», Compras →
«Cotizaciones en línea» and «Buscamos», «Vende» in the header. Tests `tests/test_online_buylist.py` (public JSON never
has market fields).
