# E14 Online buylist — Requirements

Owner idea (2027-01-01): customers get a quote for their cards on the site and bring them to the store. Builds on E6
(buylist pricing, «No compramos», trade-ins at the counter) and E2 (customer accounts, store credit).

Assumed until the owner answers (see «Open questions»): quote only, no shipping; cards are checked and paid at the
counter; anyone can see offers, an account is needed to save a list.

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
   default 7). The customer gets an email with the list, the totals, the validity and «tráelas a la tienda».
4. Quantity per card SHALL be capped by `buylist_max_per_card` (default 8) and the store's wanted quantity if set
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

## R4. What the store wants (optional, owner)
1. The owner MAY mark cards or sets as «Buscamos» with a bonus (%) and an optional wanted quantity. They appear first
   on `/vende` with a «Buscamos» badge.
2. The owner MAY pause the online buylist (setting `buylist_online_enabled`); `/vende` then says so and offers are
   hidden.

## R5. Safety
1. Sending SHALL be rate-limited per account (e.g. 5 quotes a day) and lists capped at 200 lines.
2. Quotes SHALL never promise payment: the copy says offers depend on checking the cards.
3. The activity log SHALL record quotes opened and changed by staff.

## Open questions (owner)
1. Bring to the store only, or also ship cards in (with a shipping label and payout after checking)?
2. Account required to send a list? (assumed yes)
3. Quote validity in days? (assumed 7)
4. Cap per card? (assumed 8, and the wanted quantity when set)
5. Do you want the «Buscamos» list (R4) now or later?
6. Should online quotes use the same offers as the counter, or a lower «online» percentage?
