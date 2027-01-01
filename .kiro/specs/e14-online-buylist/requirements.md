# E14 Online buylist — Requirements

Owner idea (2027-01-01): customers get a quote for their cards on the site and bring them to the store. Builds on E6
(buylist pricing, «No compramos», trade-ins at the counter) and E2 (customer accounts, store credit).

Owner answers (2027-01-01): bring the cards to the store only (no shipping); an account is required to send a list
(anyone can see offers); quotes are valid 3 days; at most 10 copies of one card per quote; the «Buscamos» list now;
online offers are the same as at the counter (100 %).

## R1. See what we pay
1. `/vende` SHALL explain how selling works (bring your cards, we check them at the counter, cash or store credit) and
   link the condition guide (E15).
2. On `/vende`, a search (same search as the catalog, R2c syntax) SHALL show, per card and finish, **our offer in
   cash and in store credit** for the condition the customer picks (default NM). No market or TCGplayer price is ever
   shown (owner rule); only our offers.
3. Cards on «No compramos» (E6) SHALL show the reason and no offer. Games not enabled SHALL not appear.
4. Offers at or over the review threshold (`buylist_flag_cents`) SHALL say «Precio final al revisar la carta».
5. The card page (E11) SHALL show «Te la compramos en $X» with a link to add it to the list, when we'd buy it.

## R2. The list
1. A customer SHALL build a list: card, finish, condition, language, quantity. The list shows each line's offer and
   the cash and credit totals, updating as lines change.
2. Without an account the list lives in the browser; saving or sending needs an account (sign in keeps the list).
3. «Enviar a la tienda» SHALL create a quote the store sees, with a number and a validity (`buylist_quote_days`,
   default 3). The customer gets an email with the list, the totals, the validity and «tráelas a la tienda».
4. Quantity per card SHALL be capped by `buylist_max_per_card` (default 10) and the store's wanted quantity if set
   (R4). Over the cap the line says how many we'd take.
5. A sent quote SHALL be read-only for the customer; they can cancel it or start a new one. «Mis ventas» on
   `/cuenta` lists their quotes and past trade-ins.

## R3. At the counter
1. Staff SHALL find a quote by number, customer or email in **Compras**, and open it as a trade-in draft (E6) with
   the lines and the quoted offers filled in.
2. While the quote is valid, staff SHALL see the quoted offer next to today's offer for each line, and the quoted
   offer is kept unless staff changes it (condition checked at the counter, missing cards, etc.). After the validity
   date, today's offers apply.
3. Accepting the trade-in closes the quote; cancelling it puts the quote back to «enviada» until it expires.
4. Expired quotes SHALL close by themselves (daily job); nothing is deleted.

## R4. What the store wants («Buscamos», in this epic)
1. The owner MAY mark cards or sets as «Buscamos» with a bonus (%) and an optional wanted quantity. They appear first
   on `/vende` with a «Buscamos» badge.
2. The owner MAY pause the online buylist (setting `buylist_online_enabled`); `/vende` then says so and offers are
   hidden.

## R5. Safety
1. Sending SHALL be rate-limited per account (e.g. 5 quotes a day) and lists capped at 200 lines.
2. Quotes SHALL never promise payment: the copy says offers depend on checking the cards.
3. The activity log SHALL record quotes opened and changed by staff.

## Owner answers (2027-01-01)
1. Bring to the store only; no shipping.
2. Account required to send a list.
3. Quotes valid 3 days.
4. Up to 10 copies per card per quote (or the wanted quantity when it's set).
5. «Buscamos» list now (R4).
6. Online offers = counter offers (`buylist_online_pct` 100).
