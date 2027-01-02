# E21 Decklist to cart — Requirements

Owner (2027-01-02): "Decklist to cart would be awesome".

## R1. Paste a list
1. `/mazo` SHALL accept a pasted list in the common formats: `4 Lightning Bolt`, `4x Lightning Bolt (M10) 146`,
   MTG Arena/MTGO exports (with `Deck` / `Sideboard` / `Commander` sections), Moxfield/Archidekt text export, and
   Riftbound / Pokémon PTCGL / Lorcana exports (`2 Name SET 123`). A Moxfield or Archidekt public URL MAY be pasted
   too (their public JSON).
2. Each line SHALL be matched to our catalog: exact set+number when given, else the card name in the selected game.
3. The result SHALL show, per line: what we have (cheapest in-stock printing that satisfies it, or the exact one when
   the list named it), how many, price, what's missing; totals «en existencia» and «faltan N cartas».
4. Options per line: «cualquier impresión» vs «esta impresión», minimum condition (NM/LP…), foil or not.
5. «Agregar todo al carrito» adds the available copies; missing cards get «Avísame» (E11) in one click.

## R2. Staff
Caja SHALL accept the same paste to build a ticket quickly. Never show market prices to customers; only our prices.
