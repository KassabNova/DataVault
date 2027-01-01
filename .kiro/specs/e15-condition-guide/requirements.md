# E15 Card condition guide — Requirements

Owner idea (2027-01-01): a public page that explains NM, LP, MP, HP and DMG the way the store grades, so buyers know
what they get and sellers (E14) know what we'll pay. Uses the five conditions already in the system.

## R1. The page `/condiciones`
1. For each condition (NM, LP, MP, HP, DMG): its Spanish name (Casi nueva, Poco jugada, Jugada, Muy jugada, Dañada),
   the English code, a short description, what's allowed (edges, corners, surface, scratches, creases, bends,
   water damage, writing, stickers) and what's not, and 1–3 photos.
2. A comparison table: rows = kind of wear, columns = conditions, cells ✓ / «un poco» / ✗.
3. Special cases: foils (curling, foil scratches), sleeves and penny sleeves, misprints (not damage), signed or altered
   cards (graded as DMG unless the card says otherwise), Japanese and other-language cards (same scale), graded
   slabs (we sell the slab's grade, not ours).
4. «¿Cómo afecta el precio?»: at the store, lower condition = lower price; and for selling to us, the percentage of the
   NM offer for each condition, read from the buylist settings (`buylist_condition_*_pct`) so it never goes out of
   date. No market prices (owner rule).
5. «¿No estás de acuerdo?»: how a customer can ask for a second look at the counter, and the return policy for online
   orders (links to Términos / Apartados).

## R2. Editable by the owner
1. Texts and photos SHALL be editable in Configuración (one block per condition plus the special cases), with the
   text above as the default; photos uploaded like product photos (E1).
2. Until photos are uploaded, each condition shows an illustration placeholder, not a broken image.

## R3. Linked where condition matters
1. Condition labels on tiles and the card page (price rows per condition, E11) SHALL link or tooltip to the guide
   (`/condiciones#lp`).
2. `/vende` (E14), the checkout and order emails SHALL link it. The staff scan intake and trade-in screens SHALL show
   the same short descriptions as a reminder.
3. SEO: title, description and a `FAQPage`-style structured block; listed in the sitemap.

## Open questions (owner)
1. Do the default descriptions match how you grade? (written from common TCGplayer / Cardmarket practice)
2. Photos: will you take them (one card per condition, front and a close-up), or start with drawings?
3. Signed cards: DMG, or graded by physical condition with a «firmada» note?
